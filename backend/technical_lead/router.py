from fastapi import APIRouter, Depends

from agent_runs.schemas import Run, RunRequest
from agent_runs.service import submit
from browser_origin import check_browser_origin

from . import service
from .schemas import AppliedReview, Chat, MessageInput, Session, StoryInput

router = APIRouter(prefix="/projects/{project_id}/technical-lead-sessions", tags=["technical lead agent"])
write_dependencies = [Depends(check_browser_origin)]


@router.get("")
def list_sessions(project_id: int) -> list[Session]:
    return service.list_sessions(project_id)


@router.post("", status_code=201, dependencies=write_dependencies)
def create_session(project_id: int) -> Session:
    return service.create_session(project_id)


@router.get("/{session_id}")
def get_session(project_id: int, session_id: int) -> Chat:
    return service.get_session(project_id, session_id)


@router.patch("/{session_id}/story", dependencies=write_dependencies)
def select_story(project_id: int, session_id: int, payload: StoryInput) -> Chat:
    return service.select_story(project_id, session_id, payload.story_id)


@router.post("/{session_id}/messages", status_code=202, dependencies=write_dependencies)
def send_message(project_id: int, session_id: int, payload: MessageInput) -> Run:
    return submit(project_id, "technicalLead", session_id, payload.request_id, "message", payload.message)


@router.post("/{session_id}/reviews", status_code=202, dependencies=write_dependencies)
def run_review(project_id: int, session_id: int, payload: RunRequest | None = None) -> Run:
    return submit(project_id, "technicalLead", session_id, (payload or RunRequest()).request_id, "review", "Run technical review")


@router.post("/{session_id}/reviews/{turn_id}/apply", dependencies=write_dependencies)
def apply_review(project_id: int, session_id: int, turn_id: int) -> AppliedReview:
    return service.apply_review(project_id, session_id, turn_id)
