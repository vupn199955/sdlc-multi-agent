import logging
import os
import re
import shutil
import signal
import subprocess
import tempfile
from contextlib import suppress
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import column, create_engine, select, table
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from settings import database_url, projects_clone_root

logger = logging.getLogger(__name__)
router = APIRouter()
CLONE_TIMEOUT_SECONDS = 120
SSH_URL_PATTERN = re.compile(
    r"(?:git@github\.com:|ssh://git@github\.com/)"
    r"(?P<owner>[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,37}[a-zA-Z0-9])?)/"
    r"(?P<name>[a-zA-Z0-9_.-]{1,100})\.git",
    re.ASCII,
)
projects = table(
    "projects",
    column("id"),
    column("owner"),
    column("name"),
    column("ssh_url"),
    column("clone_path"),
    column("created_at"),
    schema="public",
)


class ProjectCreate(BaseModel):
    ssh_url: str


class ProjectResponse(BaseModel):
    id: int
    owner: str
    name: str
    ssh_url: str
    created_at: datetime


@lru_cache
def project_engine():
    return create_engine(
        database_url(),
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
        hide_parameters=True,
    )


@router.get("/projects")
def list_projects() -> list[ProjectResponse]:
    try:
        with project_engine().connect() as connection:
            rows = connection.execute(select(projects).order_by(projects.c.owner, projects.c.name))
            return [ProjectResponse.model_validate(row) for row in rows.mappings()]
    except (RuntimeError, SQLAlchemyError, ValueError) as error:
        logger.exception("Could not list projects")
        raise HTTPException(500, "Could not load projects. Check the backend logs.") from error


def clone_repository(ssh_url: str, destination: Path) -> None:
    environment = {
        **os.environ,
        "GIT_ALLOW_PROTOCOL": "ssh",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o StrictHostKeyChecking=yes",
    }
    with subprocess.Popen(
        ["git", "clone", "--", ssh_url, str(destination)],
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as process:
        try:
            exit_code = process.wait(timeout=CLONE_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired as error:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            raise HTTPException(504, "The clone timed out. Try again.") from error

    if exit_code:
        logger.warning("Git clone exited with code %s for %s", exit_code, ssh_url)
        raise HTTPException(
            502, "Git could not clone this repository. Check the URL and your GitHub SSH access."
        )


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate) -> ProjectResponse:
    match = SSH_URL_PATTERN.fullmatch(payload.ssh_url.strip())
    if match is None or match["name"] in {".", ".."}:
        raise HTTPException(422, "Enter a GitHub SSH URL such as git@github.com:owner/repo.git.")

    owner, name = match["owner"].lower(), match["name"].lower()
    ssh_url = f"git@github.com:{owner}/{name}.git"
    find_project = select(projects).where(projects.c.ssh_url == ssh_url)
    duplicate_message = "This repository is already onboarded."
    destination = None
    keep_clone = False

    try:
        engine = project_engine()
        with engine.connect() as connection:
            if connection.execute(find_project).first() is not None:
                raise HTTPException(409, duplicate_message)

        clone_root = projects_clone_root()
        clone_root.mkdir(parents=True, exist_ok=True)
        destination = Path(tempfile.mkdtemp(prefix=f"{owner}-{name}-", dir=clone_root))
        clone_repository(ssh_url, destination)

        statement = (
            insert(projects)
            .values(owner=owner, name=name, ssh_url=ssh_url, clone_path=str(destination))
            .on_conflict_do_nothing(index_elements=[projects.c.ssh_url])
            .returning(*projects.c)
        )
        try:
            with engine.connect() as connection:
                project = connection.execute(statement).mappings().one_or_none()
                if project is None:
                    raise HTTPException(409, duplicate_message)
                keep_clone = True
                connection.commit()
        except SQLAlchemyError:
            if not keep_clone:
                raise

            # A lost connection can hide a successful commit. Keep the clone
            # if a fresh connection cannot establish what happened.
            with engine.connect() as connection:
                project = connection.execute(find_project).mappings().one_or_none()
            if project is None:
                raise
            if project["clone_path"] != str(destination):
                keep_clone = False
                raise HTTPException(409, duplicate_message) from None

        return ProjectResponse.model_validate(project)
    except (OSError, RuntimeError, SQLAlchemyError, ValueError) as error:
        logger.exception("Project onboarding failed for %s (clone directory %s)", ssh_url, destination)
        raise HTTPException(500, "Could not save this project. Check the backend logs.") from error
    finally:
        if destination is not None and not keep_clone:
            try:
                shutil.rmtree(destination)
            except OSError:
                logger.exception("Could not remove the clone directory %s", destination)
