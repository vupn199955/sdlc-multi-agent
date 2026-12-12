from fastapi import HTTPException
from sqlalchemy import insert, select

import database
from coding_sessions import repository as coding, service as coding_service
from projects.service import find_project, local_checkout
from requirements import repository as requirements
from tasks import repository as tasks
from tasks.schemas import Task
from technical_lead import repository as lead

from .schemas import ACTIVE_RUN_STATUSES, Run
from .repository import append, latest, runs


def submit(project_id, agent, session_id, request_id, operation, message, ticket_id=None) -> Run:
    tables = {"coding": coding.sessions, "requirements": requirements.sessions, "technicalLead": lead.sessions}
    sessions = tables[agent]
    with database.get_engine().begin() as conn:
        session = conn.execute(select(sessions).where(
            sessions.c.project_id == project_id, sessions.c.id == session_id,
        ).with_for_update()).mappings().first()
        if session is None:
            raise HTTPException(404, "Session not found for this project.")

        existing = conn.execute(select(runs).where(
            runs.c.session_id == session_id, runs.c.request_id == request_id,
        )).mappings().first()
        if existing:
            if (existing["operation"] != operation or existing["message"] != message
                    or (agent == "requirements" and existing["ticket_id"] != ticket_id)):
                raise HTTPException(409, "This request ID was used for different work.")
            return Run.model_validate(existing)
        previous = latest(conn, project_id, session_id)
        if previous and previous["status"] in ACTIVE_RUN_STATUSES:
            raise HTTPException(409, "An agent is already working in this chat.")

        context = None
        turn_id = None
        local_checkout(find_project(conn, project_id)["clone_path"])
        if agent == "coding":
            response = coding_service.session_response(session)
            if response.read_only or (operation == "message" and response.can_retry_publishing):
                raise HTTPException(409, response.delivery_message)
            ticket_id = session["ticket_id"]
            if ticket_id is None and len(message) > 12000:
                raise HTTPException(422, "Enter a message of up to 12,000 characters.")
        elif agent == "technicalLead":
            ticket_id = session["story_id"]
            if ticket_id is None:
                raise HTTPException(409, "Load a story before starting the discussion or review.")
            story = Task.model_validate(tasks.find_task(conn, project_id, ticket_id))
            children = tasks.list_children(conn, project_id, ticket_id)
            context = {"story": story.model_dump(mode="json"),
                       "children": [Task.model_validate(row).model_dump(mode="json") for row in children]}
            turn_id = lead.begin_turn(conn, session_id, message, story.revision)
        else:
            if ticket_id is not None:
                context = Task.model_validate(tasks.find_task(conn, project_id, ticket_id)).model_dump(mode="json")
            turn_id = requirements.begin_turn(conn, session_id, message)
            if session["title"] == "New session":
                title = " ".join(message.split())
                requirements.save_session(conn, session_id, title=title if len(title) <= 80 else f"{title[:79].rstrip()}…")

        row = conn.execute(insert(runs).values(
            project_id=project_id, agent=agent, session_id=session_id, operation=operation, message=message,
            ticket_id=ticket_id, request_id=request_id, context=context, turn_id=turn_id,
        ).returning(*runs.c)).mappings().one()
        append(conn, row["id"], "status", "queued")
        return Run.model_validate(row)
