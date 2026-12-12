from fastapi import HTTPException
from sqlalchemy import JSON, Uuid, column, insert, select, table, update

from .schemas import ACTIVE_RUN_STATUSES, ActiveChat, Run

runs = table("agent_runs", *(column(name) for name in (
    "id", "project_id", "agent", "session_id", "operation", "message", "ticket_id", "turn_id",
    "status", "error",
)), column("request_id", Uuid), column("context", JSON(none_as_null=True)), column("prior_messages", JSON(none_as_null=True)), schema="public")
events = table("agent_run_events", *(column(name) for name in ("id", "run_id", "kind", "value")), schema="public")

public_fields = [runs.c[name] for name in Run.model_fields]


def latest(conn, project_id, session_id, *, lock=False):
    query = select(runs).where(
        runs.c.project_id == project_id, runs.c.session_id == session_id,
    ).order_by(runs.c.id.desc()).limit(1)
    return conn.execute(query.with_for_update(read=True) if lock else query).mappings().first()


def get(conn, project_id, run_id):
    row = conn.execute(select(*public_fields).where(runs.c.project_id == project_id, runs.c.id == run_id)).mappings().first()
    if row is None:
        raise HTTPException(404, "Run not found for this project.")
    return row


def append(conn, run_id, kind, value):
    conn.execute(insert(events).values(run_id=run_id, kind=kind, value=value))


def list_events_after(conn, run_id: int, cursor: int, *, limit: int):
    query = select(events).where(
        events.c.run_id == run_id, events.c.id > cursor,
    ).order_by(events.c.id).limit(limit)
    return conn.execute(query).mappings().all()


def change_status(conn, run_id, status, error=None):
    values = {"status": status, "error": error}
    if status not in ACTIVE_RUN_STATUSES:
        values.update(context=None, prior_messages=None)
    conn.execute(update(runs).where(runs.c.id == run_id).values(**values))
    append(conn, run_id, "status", status)


def project_activity(conn, project_id):
    fields = [runs.c[name] for name in ActiveChat.model_fields]
    rows = conn.execute(select(*fields).where(
        runs.c.project_id == project_id, runs.c.status.in_(ACTIVE_RUN_STATUSES),
    ).order_by(runs.c.id)).mappings()
    return [ActiveChat.model_validate(row) for row in rows]
