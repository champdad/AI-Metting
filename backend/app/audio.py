"""Private audio storage and a local, asynchronous Faster-Whisper worker."""

import logging
import os
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import Field
from sqlalchemy import or_, select, update

from . import collaboration as collab
from . import store
from .collaboration_models import AudioRecording, MeetingAccess, Team, TeamMember
from .models import utcnow
from .schemas import Analyze, Schema, Short

logger = logging.getLogger(__name__)
MAX_SIZE = 100 * 1024 * 1024
MAX_DURATION = 7200
FORMATS = {
    ".wav": ("audio/wav", {"wav"}),
    ".mp3": ("audio/mpeg", {"mp3"}),
    ".m4a": ("audio/mp4", {"mov", "mp4", "m4a"}),
    ".webm": ("audio/webm", {"webm", "matroska"}),
}


class TranscribeInput(Schema):
    language: Literal["auto", "fr", "en", "ar"] = "auto"


class Segment(Schema):
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    text: str = Field(max_length=150000)
    speaker: Short | None = None


class TranscriptionEdit(Schema):
    transcript: str = Field(max_length=150000)
    segments: list[Segment] = Field(max_length=25000)
    validate_transcript: bool = False


class AudioAnalysis(Schema):
    title: Short
    meeting_date: date
    language: Literal["fr", "en"]


def duration_of(path, extension):
    if extension == ".wav":
        with path.open("rb") as source:
            header = source.read(12)
        if header[:4] not in {b"RIFF", b"RIFX", b"RF64"} or header[8:12] != b"WAVE":
            raise HTTPException(422, "Le fichier WAV est invalide.")
        try:
            with wave.open(str(path), "rb") as audio:
                duration = audio.getnframes() / audio.getframerate()
                if not 0 < duration <= MAX_DURATION:
                    return duration
                read = 0
                while chunk := audio.readframes(65536):
                    read += len(chunk)
                if read != audio.getnframes() * audio.getsampwidth() * audio.getnchannels():
                    raise HTTPException(422, "Le fichier WAV est incomplet.")
                return duration
        except (wave.Error, EOFError, ZeroDivisionError):
            pass
    try:
        import av
    except ImportError as exc:
        raise HTTPException(503, "Installez les dépendances audio pour lire ce format.") from exc
    try:
        with av.open(str(path)) as container:
            if not (set(container.format.name.split(",")) & FORMATS[extension][1]) or not container.streams.audio:
                raise ValueError("Format audio invalide.")
            stream = container.streams.audio[0]
            # MediaRecorder WebM does not always include a duration in its container header.
            duration = 0.0
            for frame in container.decode(stream):
                duration += frame.samples / frame.sample_rate
                if duration > MAX_DURATION:
                    break
            return duration
    except Exception as exc:
        raise HTTPException(422, "Le fichier audio est illisible ou son format est incorrect.") from exc


class WhisperTranscriber:
    def __init__(self):
        self.model = None

    def __call__(self, path, language, progress):
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError("Faster-Whisper est absent. Installez les dépendances audio.") from exc
        if self.model is None:
            self.model = WhisperModel(os.getenv("WHISPER_MODEL", "base"), device="cpu", compute_type="int8",
                                      cpu_threads=max(1, min(4, os.cpu_count() or 1)))
        segments, info = self.model.transcribe(str(path), language=None if language == "auto" else language,
                                               beam_size=3, vad_filter=True)
        result = []
        for segment in segments:
            if segment.text.strip():
                result.append(dict(start=segment.start, end=segment.end, text=segment.text.strip(), speaker=None))
            progress(min(99, int(segment.end / max(info.duration, 1) * 100)))
        return info.language, result


class AudioService:
    def __init__(self, sessions, directory, transcriber=None):
        self.sessions = sessions
        self.directory = Path(directory).resolve()
        self.transcriber = transcriber or WhisperTranscriber()
        self.executor = None
        self.retention_days = max(1, int(os.getenv("AUDIO_RETENTION_DAYS", "30")))

    def start(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        with self.sessions() as session:
            session.execute(update(AudioRecording).where(AudioRecording.status.in_(["queued", "transcribing"]))
                            .values(status="failed", error="Transcription interrompue. Relancez le traitement."))
            session.commit()
            self.cleanup(session)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="whisper")

    def stop(self):
        if self.executor:
            self.executor.shutdown(wait=True)

    def path(self, audio):
        return self.directory / audio.storage_name

    def cleanup(self, session):
        for audio in session.scalars(select(AudioRecording).where(
                AudioRecording.deleted.is_(False), AudioRecording.expires_at <= utcnow(),
                AudioRecording.status.not_in(["queued", "transcribing"]))):
            try:
                self.path(audio).unlink(missing_ok=True)
                audio.deleted = True
            except OSError:
                logger.warning("Expired audio %s could not be removed; will retry", audio.id)
        session.commit()

    def cleanup_expired(self):
        with self.sessions() as session:
            self.cleanup(session)

    def run(self, audio_id, language):
        try:
            with self.sessions() as session:
                audio = session.get(AudioRecording, audio_id)
                audio.status = "transcribing"
                audio.progress = 1
                session.commit()
                path = self.path(audio)

            def progress(value):
                with self.sessions() as session:
                    session.execute(update(AudioRecording).where(AudioRecording.id == audio_id,
                                    AudioRecording.progress < value).values(progress=value))
                    session.commit()

            detected, segments = self.transcriber(path, language, progress)
            transcript = "\n".join(segment["text"] for segment in segments).strip()
            if not transcript:
                raise RuntimeError("Aucune parole exploitable n’a été détectée.")
            if len(transcript) > 150000:
                raise RuntimeError("Transcription trop longue pour le modèle d’analyse. Divisez la réunion.")
            with self.sessions() as session:
                audio = session.get(AudioRecording, audio_id)
                audio.language, audio.segments, audio.transcript = detected, segments, transcript
                audio.status, audio.progress, audio.error = "transcribed", 100, None
                session.commit()
        except Exception as exc:
            logger.exception("Audio transcription failed for %s", audio_id)
            with self.sessions() as session:
                audio = session.get(AudioRecording, audio_id)
                if audio:
                    audio.status = "failed"
                    audio.error = str(exc)[:300] if isinstance(exc, RuntimeError) else "Échec de la transcription. Vérifiez le modèle et le fichier."
                    session.commit()


def register_audio(app, db, current_user, service, analyze_meeting, meeting_view):
    api = "/api/v1/audio"

    def access(session, user, audio_id, manage=False):
        audio = store.lookup(session, AudioRecording, audio_id)
        if audio.team_id:
            member = collab.membership(session, user, audio.team_id, collab.MANAGERS if manage else None)
            if member.role == "member" and not audio.meeting_id:
                raise HTTPException(404, "Enregistrement introuvable.")
        elif audio.owner_id != user.id:
            raise HTTPException(404, "Enregistrement introuvable.")
        return audio

    def view(audio, user, session):
        return dict(id=audio.id, filename=audio.filename, size=audio.size, duration=audio.duration,
                    created_at=audio.created_at, expires_at=audio.expires_at, deleted=audio.deleted,
                    consent_confirmed_at=audio.consent_confirmed_at,
                    team_id=audio.team_id, meeting_id=audio.meeting_id, status=audio.status,
                    progress=audio.progress, language=audio.language, segments=audio.segments,
                    transcript=audio.transcript, error=audio.error, validated_at=audio.validated_at,
                    can_manage=not audio.team_id or collab.membership(session, user, audio.team_id).role in collab.MANAGERS)

    @app.get(api)
    def recordings(user=Depends(current_user), session=Depends(db)):
        service.cleanup(session)
        teams = select(TeamMember.team_id).join(Team).where(TeamMember.user_id == user.id,
                                                            Team.archived.is_(False))
        managers = select(TeamMember.team_id).join(Team).where(TeamMember.user_id == user.id,
                        TeamMember.role.in_(collab.MANAGERS), Team.archived.is_(False))
        rows = session.scalars(select(AudioRecording).where(or_(
            (AudioRecording.team_id.is_(None) & (AudioRecording.owner_id == user.id)),
            AudioRecording.team_id.in_(managers),
            (AudioRecording.team_id.in_(teams) & AudioRecording.meeting_id.is_not(None))
        )).order_by(AudioRecording.created_at.desc()))
        return [view(row, user, session) for row in rows]

    @app.post(api + "/upload", status_code=201)
    def upload(file: UploadFile = File(...), consent: bool = Form(...), team_id: UUID | None = Form(None),
               user=Depends(current_user), session=Depends(db)):
        if not consent:
            raise HTTPException(422, "Confirmez le consentement des participants.")
        if team_id:
            collab.membership(session, user, team_id, collab.MANAGERS)
        service.cleanup(session)
        filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
        extension = Path(filename).suffix.lower()
        if extension not in FORMATS or len(filename) > 180:
            raise HTTPException(422, "Formats autorisés : WAV, MP3, M4A et WEBM.")
        storage_name = uuid4().hex + extension
        path = service.directory / storage_name
        size = 0
        try:
            with path.open("xb") as output:
                while chunk := file.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_SIZE:
                        raise HTTPException(413, "Le fichier dépasse 100 Mio.")
                    output.write(chunk)
            duration = duration_of(path, extension)
            if not 0 < duration <= MAX_DURATION:
                raise HTTPException(422, "La durée doit être comprise entre 0 et 120 minutes.")
            audio = AudioRecording(owner_id=user.id, team_id=team_id, filename=filename,
                                   storage_name=storage_name, size=size, duration=duration,
                                   expires_at=utcnow() + timedelta(days=service.retention_days))
            session.add(audio)
            session.commit()
        except Exception:
            path.unlink(missing_ok=True)
            raise
        finally:
            file.file.close()
        return view(audio, user, session)

    @app.get(api + "/{audio_id}")
    def get_recording(audio_id: UUID, user=Depends(current_user), session=Depends(db)):
        service.cleanup(session)
        return view(access(session, user, audio_id), user, session)

    @app.get(api + "/{audio_id}/file")
    def file(audio_id: UUID, user=Depends(current_user), session=Depends(db)):
        service.cleanup(session)
        audio = access(session, user, audio_id)
        if audio.deleted or collab.aware(audio.expires_at) <= utcnow() or not service.path(audio).is_file():
            raise HTTPException(410, "Le fichier audio a été supprimé.")
        return FileResponse(service.path(audio), media_type=FORMATS[Path(audio.storage_name).suffix][0],
                            headers={"Cache-Control": "private, no-store"})

    @app.post(api + "/{audio_id}/transcribe", status_code=202)
    def transcribe(audio_id: UUID, payload: TranscribeInput, user=Depends(current_user), session=Depends(db)):
        service.cleanup(session)
        audio = access(session, user, audio_id, manage=True)
        if audio.deleted or collab.aware(audio.expires_at) <= utcnow() or not service.path(audio).is_file():
            raise HTTPException(410, "Le fichier audio a été supprimé.")
        changed = session.execute(update(AudioRecording).where(AudioRecording.id == audio_id,
            AudioRecording.status.in_(["uploaded", "failed", "transcribed"]), AudioRecording.deleted.is_(False))
            .values(status="queued", progress=0, error=None, validated_at=None, transcript=None, segments=[]))
        if changed.rowcount != 1:
            raise HTTPException(409, "Ce fichier est déjà en traitement ou validé.")
        session.commit()
        service.executor.submit(service.run, audio_id, payload.language)
        session.refresh(audio)
        return view(audio, user, session)

    @app.put(api + "/{audio_id}/transcription")
    def edit_transcription(audio_id: UUID, payload: TranscriptionEdit, user=Depends(current_user), session=Depends(db)):
        audio = access(session, user, audio_id, manage=True)
        if audio.status not in {"transcribed", "validated"}:
            raise HTTPException(409, "La transcription n’est pas modifiable.")
        if any(s.end < s.start or s.end > audio.duration + 2 for s in payload.segments):
            raise HTTPException(422, "Horodatages invalides.")
        audio.transcript = payload.transcript
        audio.segments = [s.model_dump() for s in payload.segments]
        audio.status = "validated" if payload.validate_transcript else "transcribed"
        audio.validated_at = utcnow() if payload.validate_transcript else None
        session.commit()
        return view(audio, user, session)

    @app.post(api + "/{audio_id}/analyze", status_code=201)
    def analyze(audio_id: UUID, payload: AudioAnalysis, user=Depends(current_user), session=Depends(db)):
        audio = access(session, user, audio_id, manage=True)
        if not audio.transcript or audio.status != "validated":
            raise HTTPException(409, "Validez d’abord la transcription.")
        changed = session.execute(update(AudioRecording).where(AudioRecording.id == audio_id,
            AudioRecording.status == "validated", AudioRecording.meeting_id.is_(None)).values(status="analyzed"))
        if changed.rowcount != 1:
            raise HTTPException(409, "Cette transcription a déjà été analysée.")
        meeting = analyze_meeting(Analyze(**payload.model_dump(), transcript=audio.transcript,
                                          filename=audio.filename, team_id=audio.team_id), session, user)
        audio.meeting_id = meeting.id
        session.commit()
        return meeting_view(session, meeting, user)

    @app.delete(api + "/{audio_id}", status_code=204)
    def delete_audio(audio_id: UUID, user=Depends(current_user), session=Depends(db)):
        audio = access(session, user, audio_id, manage=True)
        if audio.status in {"queued", "transcribing"}:
            raise HTTPException(409, "Attendez la fin de la transcription.")
        try:
            service.path(audio).unlink(missing_ok=True)
        except OSError as exc:
            raise HTTPException(409, "Le fichier est utilisé. Fermez le lecteur et réessayez.") from exc
        audio.deleted = True
        session.commit()
        return Response(status_code=204)
