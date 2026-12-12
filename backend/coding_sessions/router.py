from fastapi import APIRouter, Depends, HTTPException, Request

from settings import cors_allowed_origins

from . import service
from .schemas import ChatInput, ChatResponse, SessionResponse

router = APIRouter(prefix="/projects/{project_id}/coding-sessions", tags=["coding agent"])


def check_browser_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin not in cors_allowed_origins():
        raise HTTPException(403, "This browser origin cannot run the coding agent.")



@router.get("")
def list_sessions(project_id: int) -> list[SessionResponse]:
    return service.list_sessions(project_id)


@router.post("", status_code=201, dependencies=[Depends(check_browser_origin)])
def create_session(project_id: int) -> SessionResponse:
    return service.create_session(project_id)


@router.get("/{session_id}")
def get_session(project_id: int, session_id: int) -> ChatResponse:
    return service.get_session(project_id, session_id)


@router.post("/{session_id}/messages", dependencies=[Depends(check_browser_origin)])
def send_message(project_id: int, session_id: int, payload: ChatInput) -> ChatResponse:
    return service.send_message(project_id, session_id, payload.message)


@router.post("/{session_id}/retry-publishing", dependencies=[Depends(check_browser_origin)])
def retry_publishing(project_id: int, session_id: int) -> SessionResponse:
    return service.retry_publishing(project_id, session_id)
