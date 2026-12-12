from fastapi import APIRouter, Depends

from agent_runs.models import Run
from agent_runs.service import submit
from browser_origin import check_browser_origin

from . import service
from .schemas import Chat, MessageInput, Session, StatusInput, Task, TaskSummary

router = APIRouter(prefix="/projects/{project_id}", tags=["requirements agent"])
write_dependencies = [Depends(check_browser_origin)]


@router.get("/requirements-sessions")
def list_sessions(project_id: int) -> list[Session]:
    return service.list_sessions(project_id)


@router.post("/requirements-sessions", status_code=201, dependencies=write_dependencies)
def create_session(project_id: int) -> Session:
    return service.create_session(project_id)


@router.get("/requirements-sessions/{session_id}")
def get_session(project_id: int, session_id: int) -> Chat:
    return service.get_session(project_id, session_id)


@router.post("/requirements-sessions/{session_id}/messages", status_code=202, dependencies=write_dependencies)
def send_message(project_id: int, session_id: int, payload: MessageInput) -> Run:
    return submit(project_id, "requirements", session_id, payload.request_id, "message", payload.message, payload.selected_task_id)


@router.post("/requirements-sessions/{session_id}/proposals/{turn_id}/apply", dependencies=write_dependencies)
def apply_proposal(project_id: int, session_id: int, turn_id: int) -> Task:
    return service.apply_proposal(project_id, session_id, turn_id)


@router.get("/requirements-tasks")
def list_tasks(project_id: int) -> list[TaskSummary]:
    return service.list_tasks(project_id)


@router.get("/requirements-tasks/{task_id}")
def get_task(project_id: int, task_id: int) -> Task:
    return service.get_task(project_id, task_id)


@router.patch("/requirements-tasks/{task_id}", dependencies=write_dependencies)
def set_status(project_id: int, task_id: int, payload: StatusInput) -> Task:
    return service.set_status(project_id, task_id, payload)
