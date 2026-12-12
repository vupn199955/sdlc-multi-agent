from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

Agent = Literal["coding", "requirements", "technicalLead"]
Status = Literal["queued", "running", "publishing", "completed", "failed", "interrupted"]
ACTIVE_RUN_STATUSES = ("queued", "running", "publishing")


class RunRequest(BaseModel):
    request_id: UUID = Field(default_factory=uuid4)


class ActiveChat(BaseModel):
    agent: Agent
    session_id: int
    ticket_id: int | None
    status: Status
    id: int


class Run(ActiveChat):
    operation: Literal["message", "review", "publish"]
    message: str
    turn_id: int | None
    error: str | None
