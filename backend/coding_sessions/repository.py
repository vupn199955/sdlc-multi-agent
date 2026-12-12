import logging
from contextlib import contextmanager

from fastapi import HTTPException
from sqlalchemy import column, func, insert, select, table, update
from sqlalchemy.engine import Connection, MappingResult, RowMapping
from sqlalchemy.exc import SQLAlchemyError

import database

logger = logging.getLogger(__name__)

sessions = table(
    "coding_sessions",
    column("id"),
    column("project_id"),
    column("thread_id"),
    column("title"),
    column("created_at"),
    column("worktree_path"),
    column("task_branch"),
    column("base_branch"),
    column("base_commit"),
    column("delivery_status"),
    column("delivery_message"),
    column("delivery_commit"),
    column("pending_commit"),
    column("pending_pushed"),
    column("delivery_body"),
    column("pr_url"),
    schema="public",
)


@contextmanager
def database_connection():
    try:
        with database.project_engine().begin() as connection:
            yield connection
    except (RuntimeError, SQLAlchemyError, ValueError) as error:
        logger.exception("Could not access coding sessions")
        raise HTTPException(500, "Could not access coding sessions. Check the backend logs.") from error


@contextmanager
def project_operation(project_id: int):
    try:
        with database.project_engine().connect() as connection:
            acquired = connection.scalar(select(func.pg_try_advisory_lock(project_id)))
            try:
                connection.commit()
                if not acquired:
                    raise HTTPException(409, "Codex is already working on this project.")
                yield connection
            finally:
                if acquired:
                    # A session-level lock spans the commits that checkpoint external Git operations.
                    try:
                        connection.rollback()
                        connection.execute(select(func.pg_advisory_unlock(project_id)))
                        connection.commit()
                    except SQLAlchemyError:
                        connection.invalidate()
                        raise
    except (RuntimeError, SQLAlchemyError, ValueError) as error:
        logger.exception("Could not save the coding task")
        raise HTTPException(500, "Could not save the coding task. Check the backend logs.") from error


def list_for_project(connection: Connection, project_id: int) -> MappingResult:
    statement = select(sessions).where(sessions.c.project_id == project_id).order_by(sessions.c.id.desc())
    return connection.execute(statement).mappings()


def insert_session(connection: Connection, project_id: int) -> RowMapping:
    statement = insert(sessions).values(project_id=project_id, title="New session").returning(*sessions.c)
    return connection.execute(statement).mappings().one()


def find_session(connection: Connection, project_id: int, session_id: int) -> RowMapping:
    statement = select(sessions).where(sessions.c.project_id == project_id, sessions.c.id == session_id)
    session = connection.execute(statement).mappings().one_or_none()
    if session is None:
        raise HTTPException(404, "Coding session not found for this project.")
    return session


def save_session(connection: Connection, session: RowMapping, **values) -> RowMapping:
    statement = update(sessions).where(sessions.c.id == session["id"]).values(**values).returning(*sessions.c)
    saved = connection.execute(statement).mappings().one()
    connection.commit()
    return saved
