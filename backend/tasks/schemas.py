from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

Status = Literal["analyzing", "backlog", "todo", "in_progress", "done"]
TicketType = Literal["story", "task", "bug"]
TaskLayer = Literal["frontend", "backend"]
ReviewOutcome = Literal["blocked", "ready"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Markdown = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24000)]


class StatusInput(BaseModel):
    status: Status
    expected_revision: int = Field(gt=0, strict=True)


class TaskSummary(BaseModel):
    id: int
    title: str
    status: Status
    ticket_type: TicketType
    parent_task_id: int | None = None
    layer: TaskLayer | None = None

    @model_validator(mode="before")
    @classmethod
    def classify_legacy_snapshot(cls, value: object) -> object:
        if isinstance(value, dict) and "ticket_type" not in value:
            return {**value, "ticket_type": "task" if value.get("parent_task_id") is not None else "story"}
        return value


class TaskComment(BaseModel):
    id: int
    outcome: ReviewOutcome
    body_markdown: str
    created_at: datetime


class Task(TaskSummary):
    body_markdown: str
    revision: int
    created_at: datetime
    updated_at: datetime
    comments: list[TaskComment] = Field(default_factory=list)
    children: list[TaskSummary] = Field(default_factory=list)
