from fastapi import HTTPException
from sqlalchemy import update

from .models import Decision, Meeting, Participant, Summary, Task, Transcript, utcnow
from .schemas import DecisionEdit, TaskEdit


def lookup(session, model, identifier):
    row = session.get(model, identifier)
    if row is None:
        raise HTTPException(404, "Élément introuvable.")
    return row


def evidence(row, schema):
    return {**schema.model_validate(row).model_dump(), "source": row.source,
            "confidence": row.confidence, "origin": row.origin}


def view(meeting):
    return dict(id=meeting.id, title=meeting.title, meeting_date=meeting.meeting_date,
                created_at=meeting.created_at, status=meeting.status, task_count=len(meeting.tasks),
                version=meeting.version, language=meeting.language, models=meeting.models,
                filename=meeting.transcript.filename, transcript=meeting.transcript.content,
                summary=meeting.summary.content, summary_origin=meeting.summary.origin,
                participants=[person.name for person in meeting.participants], sections=meeting.sections,
                decisions=[evidence(d, DecisionEdit) for d in meeting.decisions],
                tasks=[evidence(t, TaskEdit) for t in meeting.tasks], validated_at=meeting.validated_at)


def create(session, payload, analysis):
    meeting = Meeting(
        title=payload.title, meeting_date=payload.meeting_date, language=payload.language,
        transcript=Transcript(content=payload.transcript, filename=payload.filename),
        summary=Summary(content=analysis["summary"]), sections=analysis["sections"], models=analysis["models"],
        participants=[Participant(name=name, position=i) for i, name in enumerate(analysis["participants"])],
        decisions=[Decision(position=i, **item) for i, item in enumerate(analysis["decisions"])],
        tasks=[Task(position=i, **item) for i, item in enumerate(analysis["actions"])],
    )
    session.add(meeting)
    session.flush()
    return meeting


def claim(session, meeting, version, validate=False, preserve_state=False):
    values = {"version": version + 1}
    if not preserve_state:
        values.update(status="validated" if validate else "draft",
                      validated_at=utcnow() if validate else None)
    result = session.execute(
        update(Meeting).where(Meeting.id == meeting.id, Meeting.version == version).values(**values)
    )
    if result.rowcount != 1:
        raise HTTPException(409, "Ce compte rendu a changé. Rechargez-le avant de poursuivre.")
    session.refresh(meeting)


def apply_fields(row, fields):
    differences = {name for name, value in fields.items() if getattr(row, name) != value}
    if isinstance(row, Task):
        from .collaboration import set_status
        from .collaboration_models import TaskDetails
        from sqlalchemy.orm import object_session
        session = object_session(row)
        details = session.get(TaskDetails, row.id) if session else None
        if "status" in fields:
            fields = dict(fields)
            set_status(row, details, fields.pop("status"))
    if differences - {"status"}:
        row.confidence = None
    if differences and row.origin == "generated":
        row.origin = "edited"
    for name, value in fields.items():
        setattr(row, name, value)


def reconcile(current, edits, model):
    existing = {row.id: row for row in current}
    updated = []
    for position, edit in enumerate(edits):
        fields = edit.model_dump(exclude={"id"})
        if edit.id is None:
            if model is Task and fields.get("status") == "Waiting":
                fields["status"] = "Pending"
            row = model(origin="manual", position=position, **fields)
        else:
            row = existing.pop(edit.id, None)
            if row is None:
                raise HTTPException(422, "Identifiant dupliqué ou étranger à la réunion.")
            apply_fields(row, fields)
            row.position = position
        updated.append(row)
    return updated


def revise(session, meeting, payload):
    claim(session, meeting, payload.version, payload.validate_report)
    meeting.title = payload.title
    meeting.meeting_date = payload.meeting_date
    meeting.sections = payload.sections.model_dump()
    if meeting.summary.content != payload.summary:
        meeting.summary.content = payload.summary
        meeting.summary.origin = "edited"
    names = list(dict.fromkeys(payload.participants))
    current = meeting.participants
    for person, name in zip(current, names):
        person.name = name
    meeting.participants = current[:len(names)] + [
        Participant(name=name, position=i) for i, name in enumerate(names[len(current):], len(current))
    ]
    meeting.decisions = reconcile(meeting.decisions, payload.decisions, Decision)
    meeting.tasks = reconcile(meeting.tasks, payload.tasks, Task)
    session.flush()
    return meeting
