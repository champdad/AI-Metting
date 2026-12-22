from datetime import date, datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Meeting(Base):
    __tablename__ = "meetings"
    __table_args__ = (CheckConstraint("status IN ('draft', 'validated')", name="ck_meeting_status"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(180), index=True)
    meeting_date: Mapped[date] = mapped_column(index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(12), default="draft", index=True)
    version: Mapped[int] = mapped_column(default=1)
    language: Mapped[str] = mapped_column(String(2))
    sections: Mapped[dict] = mapped_column(JSON)
    models: Mapped[dict] = mapped_column(JSON)
    transcript: Mapped["Transcript"] = relationship(cascade="all, delete-orphan", lazy="selectin")
    summary: Mapped["Summary"] = relationship(cascade="all, delete-orphan", lazy="selectin")
    participants: Mapped[list["Participant"]] = relationship(cascade="all, delete-orphan", lazy="selectin", order_by="Participant.position")
    decisions: Mapped[list["Decision"]] = relationship(cascade="all, delete-orphan", lazy="selectin", order_by="Decision.position")
    tasks: Mapped[list["Task"]] = relationship(cascade="all, delete-orphan", lazy="selectin", order_by="Task.position")


class Transcript(Base):
    __tablename__ = "transcripts"
    meeting_id: Mapped[UUID] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True)
    content: Mapped[str] = mapped_column(Text)
    filename: Mapped[str | None] = mapped_column(String(180))


class Summary(Base):
    __tablename__ = "summaries"
    meeting_id: Mapped[UUID] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True)
    content: Mapped[str] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(10), default="generated")


class Participant(Base):
    __tablename__ = "participants"
    meeting_id: Mapped[UUID] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(180))


class Evidence:
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    meeting_id: Mapped[UUID] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    source: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None]
    origin: Mapped[str] = mapped_column(String(10), default="generated")


class Decision(Evidence, Base):
    __tablename__ = "decisions"
    text: Mapped[str] = mapped_column(Text)
    context: Mapped[str | None] = mapped_column(Text)
    participants: Mapped[list] = mapped_column(JSON)


class Task(Evidence, Base):
    __tablename__ = "action_items"
    __table_args__ = (
        CheckConstraint("priority IN ('High', 'Medium', 'Low')", name="ck_task_priority"),
        CheckConstraint("status IN ('Pending', 'In Progress', 'Completed')", name="ck_task_status"),
    )
    description: Mapped[str] = mapped_column(Text)
    owner: Mapped[str | None] = mapped_column(String(180))
    deadline: Mapped[str | None] = mapped_column(String(180))
    priority: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16), default="Pending", index=True)
