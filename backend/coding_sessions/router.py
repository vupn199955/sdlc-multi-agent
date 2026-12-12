from fastapi import APIRouter, Depends

from agent_runs.schemas import Run, RunRequest
from agent_runs.service import submit
from browser_origin import check_browser_origin

from . import service
from .schemas import ChatInput, ChatResponse, SessionResponse, SessionInput

router = APIRouter(prefix="/projects/{project_id}/coding-sessions", tags=["coding agent"])


@router.get("")
def list_sessions(project_id: int) -> list[SessionResponse]:
    return service.list_sessions(project_id)


@router.post("", status_code=201, dependencies=[Depends(check_browser_origin)])
def create_session(project_id: int, payload: SessionInput | None = None) -> SessionResponse:
    return service.create_session(project_id, payload.ticket_id if payload else None)


@router.get("/{session_id}")
def get_session(project_id: int, session_id: int) -> ChatResponse:
    return service.get_session(project_id, session_id)


@router.post("/{session_id}/messages", status_code=202, dependencies=[Depends(check_browser_origin)])
def send_message(project_id: int, session_id: int, payload: ChatInput) -> Run:
    return submit(project_id, "coding", session_id, payload.request_id, "message", payload.message)


@router.post("/{session_id}/retry-publishing", status_code=202, dependencies=[Depends(check_browser_origin)])
def retry_publishing(project_id: int, session_id: int, payload: RunRequest | None = None) -> Run:
    return submit(project_id, "coding", session_id, (payload or RunRequest()).request_id, "publish", "Retry publishing")
