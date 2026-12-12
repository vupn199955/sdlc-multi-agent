from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.engine import Connection, RowMapping

from projects import repository as project_repository

from . import codex_client
from .constants import (
    CLOSED_MESSAGE,
    DELIVERY_CLOSED,
    DELIVERY_INTERRUPTED,
    DELIVERY_PENDING,
    DELIVERY_UNPUBLISHED,
    LEGACY_MESSAGE,
    RETRYABLE,
)
from .publishing import delivery_state, publish, task_worktree
from .repository import database_connection, find_session, insert_session, list_for_project, project_operation, save_session
from .schemas import ChatResponse, SessionResponse
from .task_git import TaskGitError, TaskRepository, head_commit


def session_response(row: RowMapping) -> SessionResponse:
    legacy = row["thread_id"] is not None and row["worktree_path"] is None
    return SessionResponse.model_validate({
        **row,
        "delivery_message": LEGACY_MESSAGE if legacy else row["delivery_message"],
        "read_only": legacy or row["delivery_status"] == DELIVERY_CLOSED,
        "can_retry_publishing": row["delivery_status"] in RETRYABLE,
    })


def find_project(connection: Connection, project_id: int) -> RowMapping:
    project = project_repository.find_project(connection, project_id)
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


def task_repository(project: RowMapping) -> TaskRepository:
    return TaskRepository(
        Path(local_checkout(project["clone_path"])), project["ssh_url"], project["owner"], project["name"],
    )


def load_chat(session: RowMapping, project: RowMapping) -> ChatResponse:
    messages = []
    if session["thread_id"] is not None:
        # The recorded path preserves legacy transcripts and lets users read a session even if its worktree was removed.
        cwd = session["worktree_path"] or project["clone_path"]
        if not Path(cwd).is_dir():
            cwd = local_checkout(project["clone_path"])
        messages = codex_client.read_saved_chat(
            cwd, session["thread_id"], structured=session["worktree_path"] is not None,
        )
    return ChatResponse(session=session_response(session), messages=messages)


def list_sessions(project_id: int) -> list[SessionResponse]:
    with database_connection() as connection:
        find_project(connection, project_id)
        return [session_response(row) for row in list_for_project(connection, project_id)]


def create_session(project_id: int) -> SessionResponse:
    with database_connection() as connection:
        local_checkout(find_project(connection, project_id)["clone_path"])
        return session_response(insert_session(connection, project_id))


def get_session(project_id: int, session_id: int) -> ChatResponse:
    with database_connection() as connection:
        session = find_session(connection, project_id, session_id)
        project = find_project(connection, project_id)
    return load_chat(session, project)


def send_message(project_id: int, session_id: int, prompt: str) -> ChatResponse:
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
                    session = delivery_state(connection, session, DELIVERY_CLOSED, CLOSED_MESSAGE)
                    return load_chat(session, project)
            if session["worktree_path"] is None:
                title = " ".join(prompt.split())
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

        with codex_client.codex_client(str(cwd)) as codex:
            thread = codex_client.open_task_thread(codex, str(cwd), session["thread_id"])
            session = delivery_state(
                connection, session, DELIVERY_INTERRUPTED, "No completed turn was recorded. You can send a follow-up.",
                thread_id=thread.id,
            )
            completed, report = codex_client.run_turn(thread, prompt)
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
                    session = delivery_state(connection, session, DELIVERY_UNPUBLISHED, message)
                else:
                    session = delivery_state(
                        connection, session, DELIVERY_PENDING, "Publishing is pending. Retry to continue.",
                        delivery_body=report.pr_body(),
                    )
                    session = publish(connection, repository, session)

            return ChatResponse(
                session=session_response(session), messages=codex_client.read_chat(thread, structured=True),
            )


def retry_publishing(project_id: int, session_id: int) -> SessionResponse:
    with project_operation(project_id) as connection:
        project = find_project(connection, project_id)
        session = find_session(connection, project_id, session_id)
        if session["delivery_status"] in RETRYABLE:
            session = publish(connection, task_repository(project), session)
        return session_response(session)
