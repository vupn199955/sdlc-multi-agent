import logging
import os
import shutil
import signal
import subprocess
import tempfile
from contextlib import suppress
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy.engine import Connection, RowMapping
from sqlalchemy.exc import SQLAlchemyError

import database
from settings import projects_clone_root

from . import repository
from .constants import CLONE_TIMEOUT_SECONDS, DUPLICATE_MESSAGE, SSH_URL_PATTERN
from .schemas import ProjectResponse

logger = logging.getLogger(__name__)


def find_project(connection: Connection, project_id: int) -> RowMapping:
    project = repository.find_project(connection, project_id)
    if project is None:
        raise HTTPException(404, "Project not found.")
    return project


def local_checkout(clone_path: str) -> str:
    path = Path(clone_path)
    try:
        if path.resolve(strict=True) == path and (path / ".git").is_dir():
            return str(path)
    except OSError:
        pass
    raise HTTPException(409, "The local checkout is unavailable. Restore the project folder to continue.")


def list_projects() -> list[ProjectResponse]:
    try:
        with database.project_engine().connect() as connection:
            return [ProjectResponse.model_validate(row) for row in repository.list_projects(connection)]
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


def create_project(ssh_url: str) -> ProjectResponse:
    match = SSH_URL_PATTERN.fullmatch(ssh_url.strip())
    if match is None or match["name"] in {".", ".."}:
        raise HTTPException(422, "Enter a GitHub SSH URL such as git@github.com:owner/repo.git.")

    owner, name = match["owner"].lower(), match["name"].lower()
    ssh_url = f"git@github.com:{owner}/{name}.git"
    destination = None
    keep_clone = False

    try:
        engine = database.project_engine()
        with engine.connect() as connection:
            if repository.find_by_ssh_url(connection, ssh_url) is not None:
                raise HTTPException(409, DUPLICATE_MESSAGE)

        clone_root = projects_clone_root()
        clone_root.mkdir(parents=True, exist_ok=True)
        destination = Path(tempfile.mkdtemp(prefix=f"{owner}-{name}-", dir=clone_root))
        clone_repository(ssh_url, destination)

        try:
            with engine.connect() as connection:
                project = repository.insert_project(
                    connection, owner=owner, name=name, ssh_url=ssh_url, clone_path=str(destination),
                )
                if project is None:
                    raise HTTPException(409, DUPLICATE_MESSAGE)
                keep_clone = True
                connection.commit()
        except SQLAlchemyError:
            if not keep_clone:
                raise

            # A lost connection can hide a successful commit. Keep the clone
            # if a fresh connection cannot establish what happened.
            with engine.connect() as connection:
                project = repository.find_by_ssh_url(connection, ssh_url)
            if project is None:
                raise
            if project["clone_path"] != str(destination):
                keep_clone = False
                raise HTTPException(409, DUPLICATE_MESSAGE) from None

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
