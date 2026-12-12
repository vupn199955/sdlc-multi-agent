from pathlib import Path

from sqlalchemy.engine import Connection, RowMapping

from .constants import CLOSED_MESSAGE, DELIVERY_CLOSED, DELIVERY_FAILED, DELIVERY_NO_CHANGES, DELIVERY_PUBLISHED
from .repository import save_session
from .task_git import TaskGitError, TaskRepository, head_commit, install_commit, prepare_commit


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
                return delivery_state(connection, session, DELIVERY_NO_CHANGES, "This turn left no changes to publish.")
            # Record the exact commit before advancing the ref so a restart can retry it safely.
            session = save_session(connection, session, pending_commit=commit)
        install_commit(cwd, branch, commit, parent)
        pr = None
        if session["pr_url"]:
            pr = repository.pull_request(branch)
            if pr is None or pr.url != session["pr_url"]:
                raise TaskGitError("Could not find the linked pull request. Check repository access before retrying.")
            if pr.closed:
                return delivery_state(connection, session, DELIVERY_CLOSED, CLOSED_MESSAGE)

        if not session["pending_pushed"]:
            repository.push(commit, branch)
            session = save_session(connection, session, pending_pushed=True)
        if pr is None:
            pr = repository.pull_request(branch)
        if pr and pr.closed:
            return delivery_state(connection, session, DELIVERY_CLOSED, CLOSED_MESSAGE, pr_url=pr.url)
        if pr is None:
            pr = repository.open_pull_request(branch, base, session["title"], session["delivery_body"])
        return delivery_state(
            connection, session, DELIVERY_PUBLISHED, "Changes pushed and available in the pull request.",
            delivery_commit=commit, pending_commit=None, pending_pushed=False, pr_url=pr.url, delivery_body=None,
        )
    except TaskGitError as error:
        return delivery_state(connection, session, DELIVERY_FAILED, str(error))
