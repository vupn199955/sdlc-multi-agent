import logging
from contextlib import asynccontextmanager
from threading import Event, Thread
from time import monotonic

from fastapi import HTTPException
from sqlalchemy import func, select, update

import database
from coding_sessions import service as coding
from requirements import repository as requirements_repo, service as requirements
from technical_lead import repository as lead_repo, service as lead

from . import repository as repo
from .progress import report_event

logger = logging.getLogger(__name__)


def finish(conn, run, status, error=None):
    if error and run["turn_id"]:
        turns = requirements_repo.turns if run["agent"] == "requirements" else lead_repo.turns
        conn.execute(update(turns).where(
            turns.c.id == run["turn_id"], turns.c.reply_markdown.is_(None), turns.c.error.is_(None),
        ).values(error=error))
    repo.change_status(conn, run["id"], status, error)


def recover(conn):
    # Negative keys distinguish worker ownership from project and session locks.
    rows = conn.execute(select(repo.runs).where(
        repo.runs.c.status.in_(("running", "publishing")),
    ).with_for_update(skip_locked=True)).mappings().all()
    for row in rows:
        if conn.scalar(select(func.pg_try_advisory_xact_lock(-row["id"]))):
            finish(conn, row, "interrupted", "The worker stopped before finishing. Check this chat before retrying.")
    conn.commit()


def execute(conn, run):
    project, session = run["project_id"], run["session_id"]

    def emit(kind, value):
        if kind == "status":
            repo.change_status(conn, run["id"], value)
        else:
            repo.append(conn, run["id"], kind, value)
        conn.commit()

    token = report_event.set(emit)
    try:
        if run["agent"] == "coding":
            if run["operation"] == "publish":
                emit("status", "publishing")
                saved = coding.retry_publishing(project, session)
            else:
                # Readers can reopen the chat without asking the SDK to read a live thread.
                history = coding.get_session(project, session).messages
                conn.execute(update(repo.runs).where(repo.runs.c.id == run["id"]).values(
                    prior_messages=[msg.model_dump() for msg in history],
                ))
                conn.commit()
                saved = coding.execute_turn(project, session, run["message"])
            if saved.delivery_status in ("failed", "interrupted"):
                finish(conn, run, saved.delivery_status, saved.delivery_message)
                return
        else:
            args = (project, session, run["turn_id"], run["message"], run["context"])
            if run["agent"] == "requirements":
                requirements.execute_turn(*args)
            else:
                lead.execute_turn(*args, review_requested=run["operation"] == "review")
        finish(conn, run, "completed")
    except Exception as exc:
        conn.rollback()
        logger.exception("Agent run %s failed", run["id"])
        message = str(exc.detail) if isinstance(exc, HTTPException) else "The agent run failed. Check the backend logs."
        finish(conn, run, "failed", message)
    finally:
        report_event.reset(token)


def work_once(conn):
    run = conn.execute(select(repo.runs).where(repo.runs.c.status == "queued").order_by(
        repo.runs.c.id,
    ).limit(1).with_for_update(skip_locked=True)).mappings().first()
    if run is None:
        conn.commit()
        return False
    key = -run["id"]
    conn.execute(select(func.pg_advisory_lock(key)))
    try:
        repo.change_status(conn, run["id"], "running")
        conn.commit()
        execute(conn, run)
        conn.commit()
    finally:
        try:
            conn.rollback()
            conn.execute(select(func.pg_advisory_unlock(key)))
            conn.commit()
        except Exception:
            conn.invalidate()
            raise
    return True


def worker(stop, sweep):
    next_recovery = 0
    while not stop.is_set():
        try:
            with database.project_engine().connect() as conn:
                if sweep and monotonic() >= next_recovery:
                    recover(conn)
                    next_recovery = monotonic() + 5
                if work_once(conn):
                    continue
            stop.wait(0.4)
        except Exception:
            logger.exception("Could not process the agent queue")
            stop.wait(3)


@asynccontextmanager
async def lifespan(_app):
    stop = Event()
    workers = [Thread(target=worker, args=(stop, i == 0), name=f"agent-worker-{i}", daemon=True) for i in range(3)]
    for thread in workers:
        thread.start()
    try:
        yield
    finally:
        stop.set()
        for thread in workers:
            thread.join()
