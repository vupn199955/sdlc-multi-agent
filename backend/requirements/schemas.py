from datetime import datetime
from typing import Annotated, Literal

from agent_runs.models import Run, RunRequest
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Status = Literal["analyzing", "backlog", "todo", "in_progress", "done"]
TicketType = Literal["story", "task", "bug"]
TaskLayer = Literal["frontend", "backend"]
ReviewOutcome = Literal["blocked", "ready"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Markdown = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24000)]


class ProposalDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    operation: Literal["create", "update"]
    title: Title
    body_markdown: Markdown
    status: Status
    ticket_type: TicketType | None


class AgentReply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    reply_markdown: Markdown
    proposal: ProposalDraft | None


class MessageInput(RunRequest):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)]
    selected_task_id: int | None = Field(default=None, gt=0)


class StatusInput(BaseModel):
    status: Status
    expected_revision: int = Field(gt=0, strict=True)


class Session(BaseModel):
    id: int
    title: str
    created_at: datetime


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


class Proposal(ProposalDraft):
    ticket_type: TicketType | None = None
    task_id: int | None
    state: Literal["pending", "superseded", "applied"]
    applied_task_id: int | None


class Turn(BaseModel):
    id: int
    message: str
    reply_markdown: str | None
    error: str | None
    proposal: Proposal | None


class Chat(BaseModel):
    latest_run: Run | None = None
    session: Session
    turns: list[Turn]
