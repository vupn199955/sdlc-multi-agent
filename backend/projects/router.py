from fastapi import APIRouter, status

from . import service
from .schemas import ProjectCreate, ProjectResponse

router = APIRouter()


@router.get("/projects")
def list_projects() -> list[ProjectResponse]:
    return service.list_projects()


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate) -> ProjectResponse:
    return service.create_project(payload.ssh_url)
