from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.engine import RowMapping

from agent_runs.schemas import ACTIVE_RUN_STATUSES, Run
from agent_runs.repository import latest
from agent_runs.progress import report as report_progress
from database import session_operation
from projects.service import find_project, local_checkout
from tasks.repository import find_task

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


def create_session(project_id: int, ticket_id: int | None = None) -> SessionResponse:
    with database_connection() as connection:
        local_checkout(find_project(connection, project_id)["clone_path"])
        if ticket_id is not None:
            find_task(connection, project_id, ticket_id)
        return session_response(insert_session(connection, project_id, ticket_id))


def get_session(project_id: int, session_id: int) -> ChatResponse:
    with database_connection() as connection:
        session = find_session(connection, project_id, session_id)
        project = find_project(connection, project_id)
        run = latest(connection, project_id, session_id, lock=True)
        if run and run["prior_messages"] is not None and run["status"] in ACTIVE_RUN_STATUSES:
            chat = ChatResponse(session=session_response(session), messages=run["prior_messages"])
        else:
            # Hold a share lock through this read so setup cannot start the SDK
            # turn before capturing the transcript displayed alongside its stream.
            chat = load_chat(session, project)
        if run:
            chat.latest_run = Run.model_validate(run)
        return chat


def execute_turn(project_id: int, session_id: int, prompt: str) -> SessionResponse:
    with session_operation(session_id) as connection:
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
                    return session_response(session)
            if session["thread_id"] is None:
                with project_operation(project_id):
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
                    cwd = task_worktree(repository, session, create=True)
            else:
                cwd = task_worktree(repository, session)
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
                    report_progress("status", "publishing")
                    session = publish(connection, repository, session)

            return session_response(session)


def retry_publishing(project_id: int, session_id: int) -> SessionResponse:
    with session_operation(session_id) as connection:
        project = find_project(connection, project_id)
        session = find_session(connection, project_id, session_id)
        if session["delivery_status"] in RETRYABLE:
            session = publish(connection, task_repository(project), session)
        return session_response(session)
