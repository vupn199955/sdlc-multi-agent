import logging
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from openai_codex import ApprovalMode, Codex, CodexConfig, CodexError, Sandbox, Thread
from openai_codex.types import TurnCompletedNotification, TurnStatus
from pydantic import BaseModel, StringConstraints
from sqlalchemy import column, insert, select, table, update
from sqlalchemy.engine import Connection, RowMapping
from sqlalchemy.exc import SQLAlchemyError

from projects import project_engine, projects
from settings import cors_allowed_origins

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/projects/{project_id}/coding-sessions", tags=["coding agent"])
sessions = table(
    "coding_sessions",
    column("id"),
    column("project_id"),
    column("thread_id"),
    column("title"),
    column("created_at"),
    schema="public",
)


class SessionResponse(BaseModel):
    id: int
    title: str
    created_at: datetime


class ChatMessage(BaseModel):
    id: str
    role: Literal["user", "assistant", "status"]
    text: str


class ChatResponse(BaseModel):
    session: SessionResponse
    messages: list[ChatMessage]


class ChatInput(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)]


def check_browser_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin not in cors_allowed_origins():
        raise HTTPException(403, "This browser origin cannot run the coding agent.")


@contextmanager
def database_connection():
    try:
        with project_engine().begin() as connection:
            yield connection
    except (RuntimeError, SQLAlchemyError, ValueError) as error:
        if getattr(getattr(error, "orig", None), "sqlstate", None) == "55P03":
            raise HTTPException(409, "Codex is already working on this project.") from error
        logger.exception("Could not access coding sessions")
        raise HTTPException(500, "Could not access coding sessions. Check the backend logs.") from error


def project_path(connection: Connection, project_id: int, *, lock: bool = False) -> str:
    statement = select(projects.c.clone_path).where(projects.c.id == project_id)
    if lock:
        # Prevent simultaneous edits by different sessions sharing this checkout.
        statement = statement.with_for_update(nowait=True, key_share=True)
    clone_path = connection.execute(statement).scalar_one_or_none()
    if clone_path is None:
        raise HTTPException(404, "Project not found.")
    return clone_path


def local_checkout(clone_path: str) -> str:
    path = Path(clone_path)
    try:
        if path.resolve(strict=True) == path and (path / ".git").is_dir():
            return str(path)
    except OSError:
        pass
    raise HTTPException(409, "The local checkout is unavailable. Restore the project folder to continue.")


def find_session(connection: Connection, project_id: int, session_id: int) -> RowMapping:
    statement = select(sessions).where(sessions.c.project_id == project_id, sessions.c.id == session_id)
    session = connection.execute(statement).mappings().one_or_none()
    if session is None:
        raise HTTPException(404, "Coding session not found for this project.")
    return session


@contextmanager
def codex_client(cwd: str):
    config = CodexConfig(
        cwd=cwd,
        config_overrides=(
            "sandbox_workspace_write.network_access=false",
            "sandbox_workspace_write.writable_roots=[]",
            'shell_environment_policy.include_only=["PATH", "HOME", "LANG", "LC_*", "TMPDIR", "TERM"]',
        ),
    )
    try:
        with Codex(config) as codex:
            yield codex
    except (CodexError, OSError, RuntimeError) as error:
        logger.exception("Codex failed in checkout %s", cwd)
        raise HTTPException(502, "Could not complete the Codex request. Check the backend logs.") from error


def read_chat(thread: Thread) -> list[ChatMessage]:
    messages = []
    for turn in thread.read(include_turns=True).thread.turns:
        reply = None
        for entry in turn.items:
            item = entry.root
            if item.type == "userMessage":
                text = "\n".join(part.root.text for part in item.content if part.root.type == "text")
                if text:
                    messages.append(ChatMessage(id=item.id, role="user", text=text))
            elif item.type == "agentMessage" and item.text:
                if item.phase is None or item.phase.value == "final_answer":
                    reply = ChatMessage(id=item.id, role="assistant", text=item.text)
        if reply is not None:
            messages.append(reply)
        if turn.status in {TurnStatus.failed, TurnStatus.interrupted}:
            messages.append(ChatMessage(
                id=f"{turn.id}-status",
                role="status",
                text="Codex did not finish this turn. You can send a follow-up.",
            ))
        elif turn.status == TurnStatus.completed and reply is None:
            messages.append(ChatMessage(id=f"{turn.id}-status", role="status", text="Codex finished this turn."))
    return messages


@router.get("")
def list_sessions(project_id: int) -> list[SessionResponse]:
    with database_connection() as connection:
        project_path(connection, project_id)
        statement = select(sessions).where(sessions.c.project_id == project_id).order_by(sessions.c.id.desc())
        rows = connection.execute(statement).mappings()
        return [SessionResponse.model_validate(row) for row in rows]


@router.post("", status_code=201, dependencies=[Depends(check_browser_origin)])
def create_session(project_id: int) -> SessionResponse:
    with database_connection() as connection:
        local_checkout(project_path(connection, project_id))
        statement = insert(sessions).values(project_id=project_id, title="New session").returning(*sessions.c)
        return SessionResponse.model_validate(connection.execute(statement).mappings().one())


@router.get("/{session_id}")
def get_session(project_id: int, session_id: int) -> ChatResponse:
    with database_connection() as connection:
        session = find_session(connection, project_id, session_id)
        clone_path = project_path(connection, project_id)
    messages = []
    if session["thread_id"] is not None:
        cwd = local_checkout(clone_path)
        with codex_client(cwd) as codex:
            thread = codex.thread_resume(
                session["thread_id"], cwd=cwd, sandbox=Sandbox.workspace_write,
                approval_mode=ApprovalMode.deny_all, include_turns=False,
            )
            messages = read_chat(thread)
    return ChatResponse(session=SessionResponse.model_validate(session), messages=messages)


@router.post("/{session_id}/messages", dependencies=[Depends(check_browser_origin)])
def send_message(project_id: int, session_id: int, payload: ChatInput) -> ChatResponse:
    with database_connection() as connection:
        cwd = local_checkout(project_path(connection, project_id, lock=True))
        session = find_session(connection, project_id, session_id)
        options = dict(cwd=cwd, sandbox=Sandbox.workspace_write, approval_mode=ApprovalMode.deny_all)

        with codex_client(cwd) as codex:
            account = codex.account()
            if account.requires_openai_auth and account.account is None:
                raise HTTPException(503, "Sign in with `codex login` on the backend machine, then try again.")

            thread = (
                codex.thread_resume(session["thread_id"], include_turns=False, **options)
                if session["thread_id"] is not None
                else codex.thread_start(ephemeral=False, **options)
            )
            for event in thread.turn(payload.message).stream():
                if isinstance(event.payload, TurnCompletedNotification) and event.payload.turn.error:
                    logger.warning("Codex turn failed for session %s: %s", session_id, event.payload.turn.error.message)

            if session["thread_id"] is None:
                title = " ".join(payload.message.split())
                if len(title) > 80:
                    title = f"{title[:79].rstrip()}…"
                statement = (
                    update(sessions).where(sessions.c.id == session_id)
                    .values(thread_id=thread.id, title=title).returning(*sessions.c)
                )
                session = connection.execute(statement).mappings().one()

            # Save the thread link even if loading its transcript later fails.
            connection.commit()
            return ChatResponse(session=SessionResponse.model_validate(session), messages=read_chat(thread))
