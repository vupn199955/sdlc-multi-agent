import logging
from contextlib import contextmanager

from fastapi import HTTPException
from sqlalchemy import column, func, insert, select, table, update
from sqlalchemy.exc import SQLAlchemyError

import database

logger = logging.getLogger(__name__)

tasks = table(
    "requirements_tasks", column("id"), column("project_id"), column("title"), column("body_markdown"),
    column("status"), column("ticket_type"), column("revision"), column("created_at"), column("updated_at"),
    column("parent_task_id"), column("layer"), schema="public",
)
comments = table(
    "technical_lead_comments", column("id"), column("project_id"), column("story_id"),
    column("outcome"), column("body_markdown"), column("created_at"), schema="public",
)


@contextmanager
def connection():
    try:
        with database.get_engine().begin() as conn:
            yield conn
    except (RuntimeError, SQLAlchemyError) as error:
        logger.exception("Could not access project tasks")
        raise HTTPException(500, "Could not access the Requirements Agent database.") from error


def list_tasks(conn, project_id: int):
    statement = select(
        tasks.c.id, tasks.c.title, tasks.c.status, tasks.c.ticket_type, tasks.c.parent_task_id, tasks.c.layer,
    ).where(
        tasks.c.project_id == project_id,
    ).order_by(tasks.c.id.desc())
    return conn.execute(statement).mappings()


def find_task(conn, project_id: int, task_id: int, *, lock: bool = False):
    statement = select(tasks).where(tasks.c.project_id == project_id, tasks.c.id == task_id)
    row = conn.execute(statement.with_for_update() if lock else statement).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Task not found for this project.")
    return row


def list_children(conn, project_id: int, story_id: int):
    statement = select(tasks).where(tasks.c.project_id == project_id, tasks.c.parent_task_id == story_id)
    return conn.execute(statement.order_by(tasks.c.id)).mappings()


def list_comments(conn, project_id: int, story_id: int):
    statement = select(comments).where(comments.c.project_id == project_id, comments.c.story_id == story_id)
    return conn.execute(statement.order_by(comments.c.created_at, comments.c.id)).mappings()


def create_comment(conn, **values):
    return conn.execute(insert(comments).values(**values).returning(*comments.c)).mappings().one()


def create_task(conn, project_id: int, **values):
    statement = insert(tasks).values(project_id=project_id, **values).returning(*tasks.c)
    return conn.execute(statement).mappings().one()


def update_task(conn, project_id: int, task_id: int, expected_revision: int, **values):
    statement = update(tasks).where(
        tasks.c.project_id == project_id, tasks.c.id == task_id, tasks.c.revision == expected_revision,
    ).values(
        **values, revision=tasks.c.revision + 1, updated_at=func.now(),
    ).returning(*tasks.c)
    row = conn.execute(statement).mappings().one_or_none()
    if row is None:
        find_task(conn, project_id, task_id)
        raise HTTPException(409, "This task has changed. Reload it before making changes or asking for a fresh proposal.")
    return row
