import asyncio
import json

from fastapi import APIRouter, Header, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

import database
from projects.service import find_project

from . import repository as repo
from .models import ACTIVE, ActiveChat, Run

router = APIRouter(prefix="/projects/{project_id}", tags=["agent runs"])


@router.get("/activity")
def activity(project_id: int) -> list[ActiveChat]:
    with database.project_engine().connect() as conn:
        find_project(conn, project_id)
        return repo.project_activity(conn, project_id)


@router.get("/runs/{run_id}")
def get_run(project_id: int, run_id: int) -> Run:
    with database.project_engine().connect() as conn:
        return Run.model_validate(repo.get(conn, project_id, run_id))


def read_batch(project_id, run_id, cursor):
    with database.project_engine().connect() as conn:
        run = repo.get(conn, project_id, run_id)
        events = conn.execute(select(repo.events).where(
            repo.events.c.run_id == run_id, repo.events.c.id > cursor,
        ).order_by(repo.events.c.id).limit(256)).mappings().all()
        return run["status"] not in ACTIVE, events


@router.get("/runs/{run_id}/events")
def stream(project_id: int, run_id: int, after: int = Query(0, ge=0),
           last_event_id: int = Header(0, alias="Last-Event-ID", ge=0)):
    get_run(project_id, run_id)

    async def generate():
        cursor = max(after, last_event_id)
        silent_polls = 0
        while True:
            done, events = await run_in_threadpool(read_batch, project_id, run_id, cursor)
            for event in events:
                cursor = event["id"]
                data = json.dumps({"kind": event["kind"], "value": event["value"]})
                yield f"id: {cursor}\ndata: {data}\n\n"
            if len(events) == 256:
                continue
            if done:
                return
            if events:
                silent_polls = 0
            elif silent_polls >= 30:
                yield ": heartbeat\n\n"
                silent_polls = 0
            silent_polls += 1
            await asyncio.sleep(0.35)

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
