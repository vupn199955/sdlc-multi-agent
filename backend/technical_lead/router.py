from fastapi import APIRouter, Depends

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


@router.post("/{session_id}/messages", dependencies=write_dependencies)
def send_message(project_id: int, session_id: int, payload: MessageInput) -> Chat:
    return service.send_message(project_id, session_id, payload.message)


@router.post("/{session_id}/reviews", dependencies=write_dependencies)
def run_review(project_id: int, session_id: int) -> Chat:
    return service.send_message(project_id, session_id, "Run technical review", review_requested=True)


@router.post("/{session_id}/reviews/{turn_id}/apply", dependencies=write_dependencies)
def apply_review(project_id: int, session_id: int, turn_id: int) -> AppliedReview:
    return service.apply_review(project_id, session_id, turn_id)
