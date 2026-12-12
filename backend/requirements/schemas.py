from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Status = Literal["analyzing", "backlog", "todo", "in_progress", "done"]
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


class AgentReply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    reply_markdown: Markdown
    proposal: ProposalDraft | None


class MessageInput(BaseModel):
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
    parent_task_id: int | None = None
    layer: TaskLayer | None = None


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
    session: Session
    turns: list[Turn]
