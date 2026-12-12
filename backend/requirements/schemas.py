from datetime import datetime
from typing import Annotated, Literal

from agent_runs.schemas import Run, RunRequest
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from tasks.schemas import Markdown, Status, TicketType, Title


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


class Session(BaseModel):
    id: int
    title: str
    created_at: datetime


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
