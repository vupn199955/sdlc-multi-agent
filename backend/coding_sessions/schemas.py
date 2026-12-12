from datetime import datetime
from typing import Annotated, Literal

from agent_runs.schemas import Run, RunRequest
from pydantic import BaseModel, ConfigDict, StringConstraints

from .constants import NO_UNIT_TESTS


class SessionResponse(BaseModel):
    id: int
    title: str
    created_at: datetime
    ticket_id: int | None = None
    task_branch: str | None
    delivery_status: str
    delivery_message: str | None
    pr_url: str | None
    read_only: bool
    can_retry_publishing: bool


class ValidationCheck(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str
    result: Literal["passed", "failed", "not_run"]


class CompletionReport(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    reply: str
    summary: str
    complete: bool
    checks: list[ValidationCheck]

    def chat_reply(self) -> str:
        if self.complete and not self.checks:
            return f"{self.reply.rstrip()}\n\n{NO_UNIT_TESTS}"
        return self.reply

    def pr_body(self) -> str:
        # Keep raw user requests, control text, and account mentions out of generated metadata.
        summary = self.summary.strip().replace("@", "@\u200b")
        results = "\n".join(
            f"- {check.name.strip().replace('@', '@\u200b')} ({check.result.replace('_', ' ')})"
            for check in self.checks
        )
        return f"## Summary\n\n{summary}\n\n## Unit tests\n\n{results or NO_UNIT_TESTS}"


class ChatMessage(BaseModel):
    id: str
    role: Literal["user", "assistant", "status"]
    text: str


class ChatResponse(BaseModel):
    latest_run: Run | None = None
    session: SessionResponse
    messages: list[ChatMessage]


class ChatInput(RunRequest):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50000)]


class SessionInput(BaseModel):
    ticket_id: int | None = None
