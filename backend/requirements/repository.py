import logging
from contextlib import contextmanager

from fastapi import HTTPException
from sqlalchemy import JSON, column, insert, select, table, update
from sqlalchemy.exc import SQLAlchemyError

import database

logger = logging.getLogger(__name__)

sessions = table(
    "requirements_sessions",
    column("id"), column("project_id"), column("thread_id"), column("title"), column("created_at"),
    schema="public",
)
turns = table(
    "requirements_turns", column("id"), column("session_id"), column("message"), column("reply_markdown"),
    column("error"), column("proposal", JSON(none_as_null=True)), column("target_task_id"),
    column("target_revision"), column("superseded"), column("applied_task", JSON(none_as_null=True)),
    schema="public",
)


@contextmanager
def connection():
    try:
        with database.get_engine().begin() as conn:
            yield conn
    except (RuntimeError, SQLAlchemyError) as error:
        logger.exception("Could not access the Requirements Agent database")
        raise HTTPException(500, "Could not access the Requirements Agent database.") from error


def find_session(conn, project_id: int, session_id: int, *, lock: bool = False):
    statement = select(sessions).where(sessions.c.project_id == project_id, sessions.c.id == session_id)
    row = conn.execute(statement.with_for_update() if lock else statement).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Requirements session not found for this project.")
    return row


def list_sessions(conn, project_id: int):
    statement = select(sessions).where(sessions.c.project_id == project_id).order_by(sessions.c.id.desc())
    return conn.execute(statement).mappings()


def create_session(conn, project_id: int):
    statement = insert(sessions).values(project_id=project_id, title="New session")
    return conn.execute(statement.returning(*sessions.c)).mappings().one()


def save_session(conn, session_id: int, **values):
    conn.execute(update(sessions).where(sessions.c.id == session_id).values(**values))


def list_turns(conn, session_id: int):
    statement = select(turns).where(turns.c.session_id == session_id).order_by(turns.c.id)
    return conn.execute(statement).mappings()


def begin_turn(conn, session_id: int, message: str) -> int:
    conn.execute(
        update(turns).where(
            turns.c.session_id == session_id, turns.c.reply_markdown.is_(None), turns.c.error.is_(None),
        ).values(error="The previous turn was interrupted. You can send the message again.")
    )
    statement = insert(turns).values(session_id=session_id, message=message).returning(turns.c.id)
    return conn.execute(statement).scalar_one()


def save_turn(conn, turn_id: int, **values):
    conn.execute(update(turns).where(turns.c.id == turn_id).values(**values))


def supersede_proposals(conn, session_id: int, task_id: int | None):
    conn.execute(
        update(turns).where(
            turns.c.session_id == session_id, turns.c.target_task_id.is_not_distinct_from(task_id),
            turns.c.proposal.is_not(None), turns.c.applied_task.is_(None), turns.c.superseded.is_(False),
        ).values(superseded=True)
    )


def find_proposal(conn, session_id: int, turn_id: int):
    statement = select(turns).where(
        turns.c.session_id == session_id, turns.c.id == turn_id, turns.c.proposal.is_not(None),
    )
    row = conn.execute(statement).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Proposal not found for this session.")
    return row
