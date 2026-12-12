from datetime import datetime

from pydantic import BaseModel


class ProjectCreate(BaseModel):
    ssh_url: str


class ProjectResponse(BaseModel):
    id: int
    owner: str
    name: str
    ssh_url: str
    created_at: datetime
