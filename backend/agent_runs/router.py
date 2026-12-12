import asyncio
import json

from fastapi import APIRouter, Header, Query
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

import database
from projects.service import find_project

from . import repository as repo
from .schemas import ACTIVE_RUN_STATUSES, ActiveChat, Run

router = APIRouter(prefix="/projects/{project_id}", tags=["agent runs"])
EVENT_BATCH_SIZE = 256


@router.get("/activity")
def activity(project_id: int) -> list[ActiveChat]:
    with database.get_engine().connect() as conn:
        find_project(conn, project_id)
        return repo.project_activity(conn, project_id)


@router.get("/runs/{run_id}")
def get_run(project_id: int, run_id: int) -> Run:
    with database.get_engine().connect() as conn:
        return Run.model_validate(repo.get(conn, project_id, run_id))


def read_batch(project_id, run_id, cursor):
    with database.get_engine().connect() as conn:
        run = repo.get(conn, project_id, run_id)
        events = repo.list_events_after(conn, run_id, cursor, limit=EVENT_BATCH_SIZE)
        return run["status"] not in ACTIVE_RUN_STATUSES, events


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
            if len(events) == EVENT_BATCH_SIZE:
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
