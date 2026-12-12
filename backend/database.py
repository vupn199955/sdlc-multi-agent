import logging
from contextlib import contextmanager
from functools import lru_cache

from fastapi import HTTPException
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import SQLAlchemyError

from settings import database_url

logger = logging.getLogger(__name__)


@lru_cache
def project_engine():
    return create_engine(
        database_url(),
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
        hide_parameters=True,
    )


@contextmanager
def session_operation(session_id: int):
    # Shared application IDs allow agents to serialize work without holding a transaction during the SDK turn.
    try:
        with project_engine().connect() as conn:
            locked = conn.scalar(select(func.pg_try_advisory_lock(session_id)))
            try:
                conn.commit()
                if not locked:
                    raise HTTPException(409, "Codex is already working in this session.")
                yield conn
            finally:
                if locked:
                    try:
                        conn.rollback()
                        conn.execute(select(func.pg_advisory_unlock(session_id)))
                        conn.commit()
                    except SQLAlchemyError:
                        conn.invalidate()
                        raise
    except (RuntimeError, SQLAlchemyError) as error:
        logger.exception("Could not save the agent turn")
        raise HTTPException(500, "Could not save the agent turn.") from error
