import logging
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from openai_codex import ApprovalMode, Codex, CodexConfig, CodexError, Sandbox, Thread
from openai_codex.models import ItemCompletedNotification
from openai_codex.types import TurnCompletedNotification, TurnStatus
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError
from sqlalchemy import column, func, insert, select, table, update
from sqlalchemy.engine import Connection, RowMapping
from sqlalchemy.exc import SQLAlchemyError

from projects import project_engine, projects
from settings import cors_allowed_origins
from task_git import GITHUB_ENV_KEYS, TaskGitError, TaskRepository, head_commit, install_commit, prepare_commit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/projects/{project_id}/coding-sessions", tags=["coding agent"])
sessions = table(
    "coding_sessions",
    column("id"),
    column("project_id"),
    column("thread_id"),
    column("title"),
    column("created_at"),
    column("worktree_path"),
    column("task_branch"),
    column("base_branch"),
    column("base_commit"),
    column("delivery_status"),
    column("delivery_message"),
    column("delivery_commit"),
    column("pending_commit"),
    column("pending_pushed"),
    column("delivery_body"),
    column("pr_url"),
    schema="public",
)
RETRYABLE = {"pending", "failed"}
CLOSED_MESSAGE = "This pull request is closed or merged. Start a new session for further edits."
NO_UNIT_TESTS = "No applicable unit tests were found."
TURN_INSTRUCTIONS = (
    "Work on the user's task in this worktree. The service manages Git commits, pushes, and pull requests. "
    "Leave your edits in the worktree. Do not commit, push, or change branches. "
    "For validation, run only unit tests relevant to the changes. Use the repository's unit-test command "
    "when it covers those tests. For a mixed suite, select specific unit-test classes or cases. "
    "Skip integration, end-to-end, database-backed, and real-socket tests. Avoid full-suite discovery "
    "when it would run any of those tests. "
    "Provide a readable reply, a summary of the changes, and unit-test results. Report unit-test failures "
    "as failed and applicable unit tests you could not run as not_run, with the reason in your reply. "
    "Return an empty checks list when no unit tests apply. "
    "Set complete to true once the requested work is finished. For a request to publish existing edits, "
    "validate the edits already in this worktree and mark the task complete when the edits and unit-test "
    "validation are ready. Returning the completion report hands off publishing to the service. "
    "Do not wait for a commit, push, or pull request before marking the work complete."
)


class SessionResponse(BaseModel):
    id: int
    title: str
    created_at: datetime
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


def completion_report(text: str) -> CompletionReport | None:
    try:
        report = CompletionReport.model_validate_json(text)
    except ValidationError:
        return None
    if report.reply.strip() and report.summary.strip() and all(check.name.strip() for check in report.checks):
        return report
    return None


def session_response(row: RowMapping) -> SessionResponse:
    legacy = row["thread_id"] is not None and row["worktree_path"] is None
    return SessionResponse.model_validate({
        **row,
        "delivery_message": (
            "This conversation used the shared checkout. Start a new session for further edits."
            if legacy else row["delivery_message"]
        ),
        "read_only": legacy or row["delivery_status"] == "closed",
        "can_retry_publishing": row["delivery_status"] in RETRYABLE,
    })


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
        logger.exception("Could not access coding sessions")
        raise HTTPException(500, "Could not access coding sessions. Check the backend logs.") from error


@contextmanager
def project_operation(project_id: int):
    try:
        with project_engine().connect() as connection:
            acquired = connection.scalar(select(func.pg_try_advisory_lock(project_id)))
            try:
                connection.commit()
                if not acquired:
                    raise HTTPException(409, "Codex is already working on this project.")
                yield connection
            finally:
                if acquired:
                    # A session-level lock spans the commits that checkpoint external Git operations.
                    try:
                        connection.rollback()
                        connection.execute(select(func.pg_advisory_unlock(project_id)))
                        connection.commit()
                    except SQLAlchemyError:
                        connection.invalidate()
                        raise
    except (RuntimeError, SQLAlchemyError, ValueError) as error:
        logger.exception("Could not save the coding task")
        raise HTTPException(500, "Could not save the coding task. Check the backend logs.") from error


def find_project(connection: Connection, project_id: int) -> RowMapping:
    statement = select(projects).where(projects.c.id == project_id)
    project = connection.execute(statement).mappings().one_or_none()
    if project is None:
        raise HTTPException(404, "Project not found.")
    return project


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


def save_session(connection: Connection, session: RowMapping, **values) -> RowMapping:
    statement = update(sessions).where(sessions.c.id == session["id"]).values(**values).returning(*sessions.c)
    saved = connection.execute(statement).mappings().one()
    connection.commit()
    return saved


def task_repository(project: RowMapping) -> TaskRepository:
    return TaskRepository(
        Path(local_checkout(project["clone_path"])), project["ssh_url"], project["owner"], project["name"],
    )


def task_worktree(repository: TaskRepository, session: RowMapping, *, create: bool = False) -> Path:
    cwd = Path(session["worktree_path"])
    repository.ensure_worktree(cwd, session["task_branch"], session["base_commit"], create=create)
    return cwd


def delivery_state(connection: Connection, session: RowMapping, status: str, message: str, **values) -> RowMapping:
    return save_session(connection, session, delivery_status=status, delivery_message=message, **values)


def publish(connection: Connection, repository: TaskRepository, session: RowMapping) -> RowMapping:
    branch = session["task_branch"]
    base = session["base_branch"]
    parent = session["delivery_commit"] or session["base_commit"]
    try:
        cwd = task_worktree(repository, session)
        commit = session["pending_commit"]
        if commit is None:
            if head_commit(cwd) != parent:
                raise TaskGitError("The task branch changed outside the app. Restore its expected commit before retrying.")
            commit = prepare_commit(cwd, parent, f"Implement {session['title']}")
            if commit is None:
                return delivery_state(connection, session, "no_changes", "This turn left no changes to publish.")
            # Record the exact commit before advancing the ref so a restart can retry it safely.
            session = save_session(connection, session, pending_commit=commit)
        install_commit(cwd, branch, commit, parent)
        pr = None
        if session["pr_url"]:
            pr = repository.pull_request(branch)
            if pr is None or pr.url != session["pr_url"]:
                raise TaskGitError("Could not find the linked pull request. Check repository access before retrying.")
            if pr.closed:
                return delivery_state(connection, session, "closed", CLOSED_MESSAGE)

        if not session["pending_pushed"]:
            repository.push(commit, branch)
            session = save_session(connection, session, pending_pushed=True)
        if pr is None:
            pr = repository.pull_request(branch)
        if pr and pr.closed:
            return delivery_state(connection, session, "closed", CLOSED_MESSAGE, pr_url=pr.url)
        if pr is None:
            pr = repository.open_pull_request(branch, base, session["title"], session["delivery_body"])
        return delivery_state(
            connection, session, "published", "Changes pushed and available in the pull request.",
            delivery_commit=commit, pending_commit=None, pending_pushed=False, pr_url=pr.url, delivery_body=None,
        )
    except TaskGitError as error:
        return delivery_state(connection, session, "failed", str(error))


@contextmanager
def codex_client(cwd: str):
    config = CodexConfig(
        cwd=cwd,
        # The SDK overlays these values on its inherited environment.
        env={key: "" for key in GITHUB_ENV_KEYS | {"GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "SSH_AUTH_SOCK"}},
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


def read_chat(thread: Thread, *, structured: bool) -> list[ChatMessage]:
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
                    report = completion_report(item.text) if structured else None
                    reply = ChatMessage(id=item.id, role="assistant", text=report.chat_reply() if report else item.text)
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


def run_turn(thread: Thread, message: str) -> tuple[bool, CompletionReport | None]:
    turn = thread.turn(message, output_schema=CompletionReport.model_json_schema())
    final_text = None
    fallback_text = None
    for event in turn.stream():
        payload = event.payload
        if isinstance(payload, ItemCompletedNotification) and payload.turn_id == turn.id:
            item = payload.item.root
            if item.type == "agentMessage" and item.text:
                if item.phase is None:
                    fallback_text = item.text
                elif item.phase.value == "final_answer":
                    final_text = item.text
        if isinstance(payload, TurnCompletedNotification) and payload.turn.id == turn.id:
            if payload.turn.status == TurnStatus.completed and payload.turn.error is None:
                return True, completion_report(final_text or fallback_text or "")
            return False, None
    return False, None


def load_chat(session: RowMapping, project: RowMapping) -> ChatResponse:
    messages = []
    if session["thread_id"] is not None:
        # The recorded path preserves legacy transcripts and lets users read a session even if its worktree was removed.
        cwd = session["worktree_path"] or project["clone_path"]
        if not Path(cwd).is_dir():
            cwd = local_checkout(project["clone_path"])
        with codex_client(cwd) as codex:
            thread = codex.thread_resume(
                session["thread_id"], cwd=cwd, sandbox=Sandbox.read_only,
                approval_mode=ApprovalMode.deny_all, include_turns=False,
            )
            messages = read_chat(thread, structured=session["worktree_path"] is not None)
    return ChatResponse(session=session_response(session), messages=messages)


@router.get("")
def list_sessions(project_id: int) -> list[SessionResponse]:
    with database_connection() as connection:
        find_project(connection, project_id)
        statement = select(sessions).where(sessions.c.project_id == project_id).order_by(sessions.c.id.desc())
        rows = connection.execute(statement).mappings()
        return [session_response(row) for row in rows]


@router.post("", status_code=201, dependencies=[Depends(check_browser_origin)])
def create_session(project_id: int) -> SessionResponse:
    with database_connection() as connection:
        local_checkout(find_project(connection, project_id)["clone_path"])
        statement = insert(sessions).values(project_id=project_id, title="New session").returning(*sessions.c)
        return session_response(connection.execute(statement).mappings().one())


@router.get("/{session_id}")
def get_session(project_id: int, session_id: int) -> ChatResponse:
    with database_connection() as connection:
        session = find_session(connection, project_id, session_id)
        project = find_project(connection, project_id)
    return load_chat(session, project)


@router.post("/{session_id}/messages", dependencies=[Depends(check_browser_origin)])
def send_message(project_id: int, session_id: int, payload: ChatInput) -> ChatResponse:
    with project_operation(project_id) as connection:
        project = find_project(connection, project_id)
        session = find_session(connection, project_id, session_id)
        response = session_response(session)
        if response.read_only:
            raise HTTPException(409, response.delivery_message)
        if response.can_retry_publishing:
            raise HTTPException(409, "Retry publishing the previous turn before sending a follow-up.")
        repository = task_repository(project)

        try:
            if session["pr_url"]:
                pr = repository.pull_request(session["task_branch"])
                if pr is None or pr.url != session["pr_url"]:
                    raise TaskGitError("Could not find the linked pull request. Check repository access and try again.")
                if pr.closed:
                    session = delivery_state(connection, session, "closed", CLOSED_MESSAGE)
                    return load_chat(session, project)
            if session["worktree_path"] is None:
                title = " ".join(payload.message.split())
                if len(title) > 80:
                    title = f"{title[:79].rstrip()}…"
                base, base_commit = repository.fetch_default_branch()
                branch = f"codex/task-{session_id}-{uuid4().hex[:12]}"
                session = save_session(
                    connection, session, title=title, base_branch=base, base_commit=base_commit,
                    task_branch=branch, worktree_path=str(repository.worktree_path(branch)),
                )
            cwd = task_worktree(repository, session, create=session["thread_id"] is None)
            if head_commit(cwd) != (session["delivery_commit"] or session["base_commit"]):
                raise TaskGitError("The task branch changed outside the app. Restore its expected commit to continue.")
        except TaskGitError as error:
            raise HTTPException(409, str(error)) from error

        options = dict(cwd=str(cwd), sandbox=Sandbox.workspace_write, approval_mode=ApprovalMode.deny_all,
                       developer_instructions=TURN_INSTRUCTIONS)
        with codex_client(str(cwd)) as codex:
            account = codex.account()
            if account.requires_openai_auth and account.account is None:
                raise HTTPException(503, "Sign in with `codex login` on the backend machine, then try again.")

            thread = (
                codex.thread_resume(session["thread_id"], include_turns=False, **options)
                if session["thread_id"] is not None
                else codex.thread_start(ephemeral=False, **options)
            )
            session = delivery_state(
                connection, session, "interrupted", "No completed turn was recorded. You can send a follow-up.",
                thread_id=thread.id,
            )
            completed, report = run_turn(thread, payload.message)
            if completed:
                if report is None:
                    message = "Codex did not provide a valid completion report. Send a follow-up before publishing."
                elif any(check.result == "failed" for check in report.checks):
                    message = "A reported unit test failed. Changes are saved in the worktree for follow-up."
                elif not report.complete:
                    message = "The task is incomplete. Any changes are saved in the worktree for follow-up."
                else:
                    message = None
                if message:
                    session = delivery_state(connection, session, "unpublished", message)
                else:
                    session = delivery_state(
                        connection, session, "pending", "Publishing is pending. Retry to continue.",
                        delivery_body=report.pr_body(),
                    )
                    session = publish(connection, repository, session)

            return ChatResponse(
                session=session_response(session), messages=read_chat(thread, structured=True),
            )


@router.post("/{session_id}/retry-publishing", dependencies=[Depends(check_browser_origin)])
def retry_publishing(project_id: int, session_id: int) -> SessionResponse:
    with project_operation(project_id) as connection:
        project = find_project(connection, project_id)
        session = find_session(connection, project_id, session_id)
        if session["delivery_status"] in RETRYABLE:
            session = publish(connection, task_repository(project), session)
        return session_response(session)
