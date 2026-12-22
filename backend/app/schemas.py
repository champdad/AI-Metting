from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
Priority = Literal["High", "Medium", "Low"]
TaskStatus = Literal["Pending", "In Progress", "Waiting", "Completed"]
MeetingStatus = Literal["draft", "validated"]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True, str_strip_whitespace=True, str_min_length=1)


class TranscriptInput(Schema):
    transcript: str = Field(max_length=150_000)
    language: Literal["fr", "en"] = "fr"


class Analyze(TranscriptInput):
    title: Short
    meeting_date: date
    filename: Short | None = None
    team_id: UUID | None = None


class ShareMeeting(Schema):
    team_id: UUID
    version: int = Field(ge=1)


class TaskFields(Schema):
    description: Line
    owner: Short | None = None
    deadline: Short | None = None
    priority: Priority = "Medium"
    status: TaskStatus = "Pending"


class TaskEdit(TaskFields):
    id: UUID | None = None


class TaskUpdate(TaskFields):
    version: int = Field(ge=1)


class DecisionEdit(Schema):
    id: UUID | None = None
    text: Line
    context: Line | None = None
    participants: list[Short] = Field(default_factory=list, max_length=100)


class Sections(Schema):
    topics: list[Short] = Field(max_length=300)
    key_points: list[Line] = Field(max_length=300)
    blockers: list[Line] = Field(max_length=300)
    questions: list[Line] = Field(max_length=300)


class MeetingEdit(Schema):
    version: int = Field(ge=1)
    title: Short
    meeting_date: date
    summary: str = Field(max_length=150_000)
    participants: list[Short] = Field(max_length=300)
    sections: Sections
    decisions: list[DecisionEdit] = Field(max_length=300)
    tasks: list[TaskEdit] = Field(max_length=300)
    validate_report: bool = False
