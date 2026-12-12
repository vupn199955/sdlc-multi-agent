from projects.service import find_project

from . import repository as repo
from .schemas import StatusInput, Task, TaskComment, TaskSummary


def list_tasks(project_id: int) -> list[TaskSummary]:
    with repo.connection() as conn:
        find_project(conn, project_id)
        return [TaskSummary.model_validate(row) for row in repo.list_tasks(conn, project_id)]


def get_task(project_id: int, task_id: int) -> Task:
    with repo.connection() as conn:
        return task_detail(conn, repo.find_task(conn, project_id, task_id))


def task_detail(conn, row) -> Task:
    task = Task.model_validate(row)
    if task.parent_task_id is None:
        task.children = [TaskSummary.model_validate(child) for child in repo.list_children(conn, row["project_id"], task.id)]
        task.comments = [TaskComment.model_validate(comment) for comment in repo.list_comments(conn, row["project_id"], task.id)]
    return task


def set_status(project_id: int, task_id: int, payload: StatusInput) -> Task:
    with repo.connection() as conn:
        row = repo.update_task(conn, project_id, task_id, payload.expected_revision, status=payload.status)
        return task_detail(conn, row)
