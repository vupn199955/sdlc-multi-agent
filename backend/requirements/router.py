from fastapi import APIRouter, Depends

from agent_runs.schemas import Run
from agent_runs.service import submit
from browser_origin import check_browser_origin
from tasks.schemas import Task

from . import service
from .schemas import Chat, MessageInput, Session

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
