from datetime import datetime
from typing import Annotated, Literal, Self

from agent_runs.models import Run, RunRequest
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from requirements.schemas import Markdown, ReviewOutcome, Task, TaskComment, TaskLayer, TaskSummary, Title


class TicketDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    layer: TaskLayer
    title: Title
    body_markdown: Markdown

    @model_validator(mode="after")
    def fit_coding_message(self) -> Self:
        # Leave space for the copied title and parent story heading within the Coding Agent composer limit.
        brief = f"# {self.title}\n\nParent story #9223372036854775807\n\n{self.body_markdown}"
        if len(brief.encode("utf-16-le")) // 2 > 12000:
            raise ValueError("The implementation brief must fit in one Coding Agent message.")
        return self


class ReviewDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    outcome: ReviewOutcome
    comment_markdown: Markdown
    tickets: list[TicketDraft] = Field(max_length=2)

    @model_validator(mode="after")
    def validate_tickets(self) -> Self:
        if self.outcome == "blocked" and self.tickets:
            raise ValueError("A blocked review cannot propose implementation tickets.")
        if len(self.tickets) != len({ticket.layer for ticket in self.tickets}):
            raise ValueError("Propose at most one ticket per layer.")
        return self


class AgentReply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    reply_markdown: Markdown
    review: ReviewDraft | None


class StoryInput(BaseModel):
    story_id: int = Field(gt=0, strict=True)


class MessageInput(RunRequest):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)]


class Session(BaseModel):
    id: int
    story_id: int | None
    created_at: datetime


class AppliedReview(BaseModel):
    comment: TaskComment
    tickets: list[TaskSummary]
    existing_tickets: list[TaskSummary]


class Review(ReviewDraft):
    state: Literal["pending", "superseded", "applied"]
    applied: AppliedReview | None


class Turn(BaseModel):
    id: int
    message: str
    reply_markdown: str | None
    error: str | None
    review: Review | None


class Chat(BaseModel):
    latest_run: Run | None = None
    session: Session
    story: Task | None
    turns: list[Turn]
