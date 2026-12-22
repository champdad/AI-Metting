import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager, suppress
from datetime import date
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import Body, Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response
from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError

from ml.linear_model import ACTIONS_FILE, SUMMARY_FILE
from ml.pipeline import Pipeline
from . import documents, store
from . import collaboration as collab
from .audio import AudioService, register_audio
from .collaboration_models import AudioRecording, MeetingAccess, TaskDetails
from .database import create_database
from .models import Base, Meeting, Task
from .schemas import Analyze, MeetingEdit, MeetingStatus, Priority, ShareMeeting, TaskEdit, TaskStatus, TaskUpdate, TranscriptInput

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]


def checkpoint(variable, bundled):
    return os.getenv(variable) or (bundled if bundled.is_file() else None)


def create_app(database_url=None, pipeline=None, audio_directory=None, transcriber=None):
    engine, sessions = create_database(database_url)
    audio_service = AudioService(sessions, audio_directory or os.getenv("AUDIO_DIRECTORY", str(ROOT / "private_audio")),
                                 transcriber)

    async def maintain_audio():
        while True:
            await asyncio.sleep(3600)
            try:
                await asyncio.to_thread(audio_service.cleanup_expired)
            except (OSError, SQLAlchemyError):
                logger.exception("Audio retention cleanup failed")

    @asynccontextmanager
    async def lifespan(app):
        Base.metadata.create_all(engine)
        app.state.pipeline = pipeline or Pipeline(
            checkpoint("SUMMARY_CHECKPOINT", SUMMARY_FILE), checkpoint("ACTIONS_CHECKPOINT", ACTIONS_FILE)
        )
        audio_service.start()
        retention = asyncio.create_task(maintain_audio())
        logger.info("Inference methods: %s", app.state.pipeline.methods)
        try:
            yield
        finally:
            retention.cancel()
            with suppress(asyncio.CancelledError):
                await retention
            audio_service.stop()
            engine.dispose()

    app = FastAPI(title="AI Meeting Assistant", version="1.0.0", lifespan=lifespan)
    api = "/api/v1"

    def db():
        with sessions() as session:
            yield session

    def inference():
        return app.state.pipeline

    current_user = collab.register_collaboration(app, db)

    def meeting_view(session, meeting, user):
        result = store.view(meeting)
        access = session.get(MeetingAccess, meeting.id)
        result.update(team_id=access.team_id, can_manage=collab.meeting_role(session, user, meeting.id) in collab.MANAGERS)
        audio = session.scalar(select(AudioRecording).where(AudioRecording.meeting_id == meeting.id))
        result["audio_id"] = audio.id if audio and (audio.owner_id == user.id or audio.team_id == access.team_id and audio.team_id) else None
        for item, task in zip(result["tasks"], meeting.tasks):
            item.update(collab.task_info(session, task))
        return result

    def analyze_meeting(payload, session, user):
        if payload.team_id:
            collab.membership(session, user, payload.team_id, collab.MANAGERS)
        result = inference().analyze(payload.transcript, payload.language)
        if not result["summary"].strip():
            raise HTTPException(422, "La transcription doit contenir du texte exploitable.")
        meeting = store.create(session, payload, result)
        session.add(MeetingAccess(meeting_id=meeting.id, owner_id=user.id, team_id=payload.team_id))
        collab.initialize_tasks(session, meeting, payload.team_id)
        return meeting

    @app.get(api + "/health")
    def health(session=Depends(db)):
        try:
            session.execute(select(Meeting.id).limit(1))
        except SQLAlchemyError as exc:
            logger.error("Database health probe failed: %s", type(exc).__name__)
            raise HTTPException(503, "Base de données ou schéma indisponible.") from exc
        return {"status": "ok", "database": engine.dialect.name, "models": inference().methods}

    @app.post(api + "/meetings/upload")
    def upload(file: UploadFile = File(...), user=Depends(current_user)):
        filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
        if not filename or len(filename) > 180:
            raise HTTPException(422, "Nom de fichier invalide.")
        data = file.file.read(documents.MAX_UPLOAD + 1)
        if len(data) > documents.MAX_UPLOAD:
            raise HTTPException(413, "Le fichier dépasse 8 Mio.")
        try:
            return dict(transcript=documents.file_text(filename, data), filename=filename, size=len(data))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post(api + "/meetings/analyze", status_code=201)
    def analyze(payload: Analyze, session=Depends(db), user=Depends(current_user)):
        meeting = analyze_meeting(payload, session, user)
        session.commit()
        return meeting_view(session, meeting, user)

    @app.post(api + "/meetings/summarize")
    def summarize(payload: TranscriptInput, user=Depends(current_user)):
        return inference().summarize(payload.transcript, payload.language)

    @app.post(api + "/meetings/extract-actions")
    def extract_actions(payload: TranscriptInput, user=Depends(current_user)):
        return inference().analyze(payload.transcript, payload.language, include_summary=False)

    @app.get(api + "/meetings")
    def meetings(q: str = Query("", max_length=180), status: MeetingStatus | None = None,
                 start: date | None = None, end: date | None = None,
                 offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
                 session=Depends(db), user=Depends(current_user), team_id: UUID | None = None):
        if start and end and start > end:
            raise HTTPException(422, "La date de début dépasse la date de fin.")
        result = select(Meeting.id, Meeting.title, Meeting.meeting_date, Meeting.created_at, Meeting.status,
                        select(func.count(Task.id)).where(Task.meeting_id == Meeting.id).scalar_subquery().label("task_count"))
        result = result.where(Meeting.id.in_(collab.visible_meetings(session, user)))
        if team_id:
            collab.membership(session, user, team_id)
            result = result.join(MeetingAccess).where(MeetingAccess.team_id == team_id)
        if q.strip():
            result = result.where(Meeting.title.icontains(q.strip(), autoescape=True))
        if status:
            result = result.where(Meeting.status == status)
        if start:
            result = result.where(Meeting.meeting_date >= start)
        if end:
            result = result.where(Meeting.meeting_date <= end)
        result = result.order_by(Meeting.meeting_date.desc(), Meeting.created_at.desc(), Meeting.id)
        return [dict(row) for row in session.execute(result.offset(offset).limit(limit)).mappings()]

    @app.get(api + "/dashboard")
    def dashboard(session=Depends(db), user=Depends(current_user)):
        visible = collab.visible_meetings(session, user)
        totals = {}
        for task in session.scalars(collab.visible_tasks(session, user)):
            details = session.get(TaskDetails, task.id)
            if details and details.review == "rejected":
                continue
            status = collab.task_info(session, task).get("status", task.status)
            totals[status] = totals.get(status, 0) + 1
        decisions = session.execute(
            select(store.Decision.text, Meeting.id.label("meeting_id"), Meeting.title)
            .join(Meeting, Meeting.id == store.Decision.meeting_id)
            .where(Meeting.id.in_(visible))
            .order_by(Meeting.meeting_date.desc(), Meeting.created_at.desc(), store.Decision.position).limit(5)
        ).mappings()
        return dict(total=session.scalar(select(func.count(Meeting.id)).where(Meeting.id.in_(visible))), statuses=totals,
                    recent=meetings(q="", offset=0, limit=5, session=session, user=user), decisions=[dict(row) for row in decisions])

    @app.get(api + "/meetings/{meeting_id}")
    def get_meeting(meeting_id: UUID, session=Depends(db), user=Depends(current_user)):
        collab.meeting_role(session, user, meeting_id)
        return meeting_view(session, store.lookup(session, Meeting, meeting_id), user)

    @app.post(api + "/meetings/{meeting_id}/share")
    def share_meeting(meeting_id: UUID, payload: ShareMeeting, session=Depends(db), user=Depends(current_user)):
        collab.meeting_role(session, user, meeting_id, manage=True)
        collab.membership(session, user, payload.team_id, collab.MANAGERS)
        access = session.get(MeetingAccess, meeting_id)
        if access.team_id:
            raise HTTPException(409, "Cette réunion appartient déjà à une équipe.")
        meeting = store.lookup(session, Meeting, meeting_id)
        store.claim(session, meeting, payload.version, preserve_state=True)
        access.team_id = payload.team_id
        people = collab.meeting_members(session, payload.team_id)
        collab.initialize_tasks(session, meeting, payload.team_id)
        for task in meeting.tasks:
            details = session.get(TaskDetails, task.id)
            details.review = "proposed"
            details.suggested_id, details.suggestion_reason = collab.suggest(task, people)
        session.commit()
        return meeting_view(session, meeting, user)

    @app.put(api + "/meetings/{meeting_id}")
    def update_meeting(meeting_id: UUID, payload: MeetingEdit, session=Depends(db), user=Depends(current_user)):
        collab.meeting_role(session, user, meeting_id, manage=True)
        meeting = store.lookup(session, Meeting, meeting_id)
        previous = {task.id: (task.owner, task.deadline, task.description) for task in meeting.tasks}
        previous_date = meeting.meeting_date
        meeting = store.revise(session, meeting, payload)
        access = session.get(MeetingAccess, meeting.id)
        collab.initialize_tasks(session, meeting, access.team_id)
        people = collab.meeting_members(session, access.team_id)
        for task, edit in zip(meeting.tasks, payload.tasks):
            details = session.get(TaskDetails, task.id)
            collab.set_status(task, details, edit.status)
            if task.id in previous and previous[task.id][0] != task.owner and access.team_id:
                details.assignee_id = None
                details.review = "proposed"
                details.suggested_id, details.suggestion_reason = collab.suggest(task, people)
            if task.id in previous:
                _, old_deadline, old_description = previous[task.id]
                if old_deadline != task.deadline or previous_date != meeting.meeting_date:
                    details.due_date = collab.parse_due(task.deadline, meeting.meeting_date)
                if details.title == old_description[:180]:
                    details.title = task.description[:180]
        session.commit()
        return meeting_view(session, meeting, user)

    @app.delete(api + "/meetings/{meeting_id}", status_code=204)
    def delete_meeting(meeting_id: UUID, session=Depends(db), user=Depends(current_user)):
        collab.meeting_role(session, user, meeting_id, manage=True)
        session.execute(update(AudioRecording).where(AudioRecording.meeting_id == meeting_id)
                        .values(meeting_id=None, status="validated"))
        session.delete(store.lookup(session, Meeting, meeting_id))
        session.commit()
        return Response(status_code=204)

    @app.get(api + "/meetings/{meeting_id}/export")
    def export_meeting(meeting_id: UUID, format: Literal["pdf", "docx", "md", "json"] = "pdf",
                       session=Depends(db), user=Depends(current_user)):
        collab.meeting_role(session, user, meeting_id)
        meeting = meeting_view(session, store.lookup(session, Meeting, meeting_id), user)
        content, content_type = documents.export_report(jsonable_encoder(meeting), format)
        return Response(content, media_type=content_type,
                        headers={"Content-Disposition": f'attachment; filename="compte-rendu-{meeting_id}.{format}"'})

    @app.get(api + "/tasks")
    def tasks(status: TaskStatus | None = None, priority: Priority | None = None,
              owner: str = Query("", max_length=180), offset: int = Query(0, ge=0),
              limit: int = Query(50, ge=1, le=100), session=Depends(db), user=Depends(current_user),
              team_id: UUID | None = None, assignee_id: UUID | None = None,
              due_before: date | None = None, overdue: bool = False):
        from sqlalchemy import or_
        result = collab.visible_tasks(session, user).join(Meeting, Meeting.id == Task.meeting_id).add_columns(
            Meeting.title, Meeting.version, Meeting.status, MeetingAccess.team_id)
        if team_id:
            collab.membership(session, user, team_id)
            result = result.where(MeetingAccess.team_id == team_id)
        if assignee_id:
            result = result.where(TaskDetails.assignee_id == assignee_id)
        if status:
            if status == "Waiting":
                result = result.where(TaskDetails.waiting.is_(True))
            else:
                result = result.where(Task.status == status, or_(TaskDetails.waiting.is_(False), TaskDetails.task_id.is_(None)))
        if priority:
            result = result.where(Task.priority == priority)
        if owner.strip():
            result = result.where(Task.owner.icontains(owner.strip(), autoescape=True))
        if due_before:
            result = result.where(TaskDetails.due_date <= due_before)
        if overdue:
            result = result.where(TaskDetails.due_date < date.today(), Task.status != "Completed",
                                  TaskDetails.review == "accepted")
        result = result.order_by(Meeting.meeting_date.desc(), Meeting.id, Task.position)
        return [{**store.evidence(t, TaskEdit), **collab.task_info(session, t), "meeting_id": t.meeting_id,
                 "meeting_title": title, "version": version, "meeting_status": state, "team_id": team,
                 "can_manage": collab.meeting_role(session, user, t.meeting_id) in collab.MANAGERS}
                for t, title, version, state, team in session.execute(result.offset(offset).limit(limit))]

    @app.get(api + "/tasks/progress")
    def task_progress(team_id: UUID | None = None, session=Depends(db), user=Depends(current_user)):
        result = collab.visible_tasks(session, user)
        if team_id:
            collab.membership(session, user, team_id)
            result = result.where(MeetingAccess.team_id == team_id)
        counts = {"accepted": 0, "completed": 0, "proposed": 0, "rejected": 0, "overdue": 0}
        for task in session.scalars(result):
            details = session.get(TaskDetails, task.id)
            review = details.review if details else "accepted"
            counts[review] += 1
            if review == "accepted":
                if task.status == "Completed":
                    counts["completed"] += 1
                elif details and details.due_date and details.due_date < date.today():
                    counts["overdue"] += 1
        return counts

    @app.put(api + "/tasks/{task_id}")
    def update_task(task_id: UUID, payload: TaskUpdate, session=Depends(db), user=Depends(current_user)):
        task, details = collab.task_access(session, user, task_id, manage=True)
        old_owner, old_description = task.owner, task.description
        meeting = store.lookup(session, Meeting, task.meeting_id)
        store.claim(session, meeting, payload.version)
        store.apply_fields(task, payload.model_dump(exclude={"version"}))
        if details:
            details.due_date = collab.parse_due(task.deadline, meeting.meeting_date)
            if details.title == old_description[:180]:
                details.title = task.description[:180]
            access = session.get(MeetingAccess, meeting.id)
            if access.team_id and task.owner != old_owner:
                details.assignee_id = None
                details.review = "proposed"
                details.suggested_id, details.suggestion_reason = collab.suggest(task, collab.meeting_members(session, access.team_id))
        session.commit()
        return {**store.evidence(task, TaskEdit), **collab.task_info(session, task), "meeting_id": meeting.id,
                "meeting_title": meeting.title, "version": meeting.version, "meeting_status": meeting.status}

    @app.get(api + "/samples/{language}")
    def sample(language: Literal["fr", "en"]):
        return {"transcript": (ROOT / "sample_data" / f"{language}.txt").read_text(encoding="utf-8").strip()}

    @app.get(api + "/models")
    def models():
        reports = []
        for file in sorted((ROOT / "ml" / "experiments").glob("*/report.json")):
            try:
                reports.append(json.loads(file.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                logger.warning("Experiment report unavailable: %s", file.parent.name)
        return {"active": inference().methods, "experiments": reports}

    register_audio(app, db, current_user, audio_service, analyze_meeting, meeting_view)
    return app


app = create_app()
