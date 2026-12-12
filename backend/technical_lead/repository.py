import logging
from contextlib import contextmanager

from fastapi import HTTPException
from sqlalchemy import JSON, column, insert, select, table, update
from sqlalchemy.exc import SQLAlchemyError

import database

logger = logging.getLogger(__name__)

sessions = table(
    "technical_lead_sessions", column("id"), column("project_id"), column("story_id"),
    column("thread_id"), column("created_at"), schema="public",
)
turns = table(
    "technical_lead_turns", column("id"), column("session_id"), column("message"),
    column("reply_markdown"), column("error"), column("review", JSON(none_as_null=True)),
    column("story_revision"), column("superseded"), column("applied", JSON(none_as_null=True)), schema="public",
)


@contextmanager
def connection():
    try:
        with database.project_engine().begin() as conn:
            yield conn
    except (RuntimeError, SQLAlchemyError) as error:
        logger.exception("Could not access the Technical Lead Agent database")
        raise HTTPException(500, "Could not access the Technical Lead Agent database.") from error


def list_sessions(conn, project_id: int):
    statement = select(sessions).where(sessions.c.project_id == project_id).order_by(sessions.c.id.desc())
    return conn.execute(statement).mappings()


def create_session(conn, project_id: int):
    statement = insert(sessions).values(project_id=project_id).returning(*sessions.c)
    return conn.execute(statement).mappings().one()


def find_session(conn, project_id: int, session_id: int, *, lock: bool = False):
    statement = select(sessions).where(sessions.c.project_id == project_id, sessions.c.id == session_id)
    row = conn.execute(statement.with_for_update() if lock else statement).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Technical Lead session not found for this project.")
    return row


def save_session(conn, session_id: int, **values):
    statement = update(sessions).where(sessions.c.id == session_id).values(**values).returning(*sessions.c)
    return conn.execute(statement).mappings().one()


def list_turns(conn, session_id: int):
    return conn.execute(select(turns).where(turns.c.session_id == session_id).order_by(turns.c.id)).mappings()


def has_turns(conn, session_id: int) -> bool:
    statement = select(turns.c.id).where(turns.c.session_id == session_id).exists()
    return conn.execute(select(statement)).scalar_one()


def begin_turn(conn, session_id: int, message: str, story_revision: int) -> int:
    conn.execute(update(turns).where(
        turns.c.session_id == session_id, turns.c.reply_markdown.is_(None), turns.c.error.is_(None),
    ).values(error="The previous turn was interrupted. You can try again."))
    statement = insert(turns).values(
        session_id=session_id, message=message, story_revision=story_revision,
    ).returning(turns.c.id)
    return conn.execute(statement).scalar_one()


def save_turn(conn, turn_id: int, **values):
    conn.execute(update(turns).where(turns.c.id == turn_id).values(**values))


def supersede_reviews(conn, session_id: int):
    conn.execute(update(turns).where(
        turns.c.session_id == session_id, turns.c.review.is_not(None),
        turns.c.applied.is_(None), turns.c.superseded.is_(False),
    ).values(superseded=True))


def find_review(conn, session_id: int, turn_id: int):
    statement = select(turns).where(turns.c.session_id == session_id, turns.c.id == turn_id, turns.c.review.is_not(None))
    row = conn.execute(statement).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Review draft not found for this session.")
    return row
