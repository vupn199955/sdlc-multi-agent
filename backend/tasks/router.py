from fastapi import APIRouter, Depends

from browser_origin import check_browser_origin

from . import service
from .schemas import StatusInput, Task, TaskSummary

router = APIRouter(prefix="/projects/{project_id}/requirements-tasks", tags=["requirements agent"])


@router.get("")
def list_tasks(project_id: int) -> list[TaskSummary]:
    return service.list_tasks(project_id)


@router.get("/{task_id}")
def get_task(project_id: int, task_id: int) -> Task:
    return service.get_task(project_id, task_id)


@router.patch("/{task_id}", dependencies=[Depends(check_browser_origin)])
def set_status(project_id: int, task_id: int, payload: StatusInput) -> Task:
    return service.set_status(project_id, task_id, payload)
