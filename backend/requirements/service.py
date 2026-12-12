from fastapi import HTTPException

from agent_runs.schemas import ACTIVE_RUN_STATUSES, Run
from agent_runs.repository import latest
from database import session_operation
from projects.service import find_project, local_checkout
from tasks import repository as tasks
from tasks.schemas import Task
from tasks.service import task_detail

from . import codex_client, repository as repo
from .schemas import AgentReply, Chat, Proposal, Session, Turn


def load_chat(conn, session) -> Chat:
    turns = []
    for row in repo.list_turns(conn, session["id"]):
        proposal = None
        if row["proposal"] is not None:
            applied = row["applied_task"]
            state = "applied" if applied else "superseded" if row["superseded"] else "pending"
            draft = dict(row["proposal"])
            if draft["operation"] == "create" and draft.get("ticket_type") is None:
                draft["ticket_type"] = "story"
            proposal = Proposal(
                **draft, task_id=row["target_task_id"], state=state,
                applied_task_id=applied["id"] if applied else None,
            )
        turns.append(Turn(
            id=row["id"], message=row["message"], reply_markdown=row["reply_markdown"],
            error=row["error"], proposal=proposal,
        ))
    return Chat(session=Session.model_validate(session), turns=turns)


def list_sessions(project_id: int) -> list[Session]:
    with repo.connection() as conn:
        find_project(conn, project_id)
        return [Session.model_validate(row) for row in repo.list_sessions(conn, project_id)]


def create_session(project_id: int) -> Session:
    with repo.connection() as conn:
        find_project(conn, project_id)
        return Session.model_validate(repo.create_session(conn, project_id))


def get_session(project_id: int, session_id: int) -> Chat:
    with repo.connection() as conn:
        session = repo.find_session(conn, project_id, session_id)
        run = latest(conn, project_id, session_id)
        chat = load_chat(conn, session)
        if run:
            chat.latest_run = Run.model_validate(run)
            if run["status"] in ACTIVE_RUN_STATUSES:
                chat.turns = [turn for turn in chat.turns if turn.id != run["turn_id"]]
        return chat


def record_reply(conn, session_id: int, turn_id: int, reply: AgentReply, task: Task | None):
    values = {"reply_markdown": reply.reply_markdown}
    draft = reply.proposal
    if draft is not None:
        target = task if draft.operation == "update" else None
        values.update(
            proposal={
                **draft.model_dump(mode="json"),
                "status": draft.status if target else "analyzing",
                "ticket_type": draft.ticket_type or (target.ticket_type if target else "story"),
            },
            target_task_id=target.id if target else None,
            target_revision=target.revision if target else None,
        )
        repo.supersede_proposals(conn, session_id, values["target_task_id"])
    repo.save_turn(conn, turn_id, **values)


def execute_turn(project_id, session_id, turn_id, message, context):
    with session_operation(session_id) as conn:
        session = repo.find_session(conn, project_id, session_id)
        cwd = local_checkout(find_project(conn, project_id)["clone_path"])
        task = Task.model_validate(context) if context is not None else None
        conn.commit()
        with codex_client.codex_client(cwd) as codex:
            thread = codex_client.open_thread(codex, cwd, session["thread_id"])
            if session["thread_id"] is None:
                repo.save_session(conn, session_id, thread_id=thread.id)
                conn.commit()
            reply = codex_client.run_turn(thread, message, task)

        # Serialize proposal supersession with Apply for this session.
        repo.find_session(conn, project_id, session_id, lock=True)
        record_reply(conn, session_id, turn_id, reply, task)
        conn.commit()


def apply_proposal(project_id: int, session_id: int, turn_id: int) -> Task:
    with repo.connection() as conn:
        repo.find_session(conn, project_id, session_id, lock=True)
        turn = repo.find_proposal(conn, session_id, turn_id)
        if turn["applied_task"] is not None:
            return Task.model_validate(turn["applied_task"])
        if turn["superseded"]:
            raise HTTPException(409, "A newer proposal replaced this draft. Reopen the session to see it.")

        values = {key: turn["proposal"][key] for key in ("title", "body_markdown", "status")}
        task_id = turn["target_task_id"]
        ticket_type = turn["proposal"].get("ticket_type")
        if task_id is None:
            row = tasks.create_task(conn, project_id, ticket_type=ticket_type or "story", **values)
        else:
            if ticket_type is not None:
                values["ticket_type"] = ticket_type
            row = tasks.update_task(conn, project_id, task_id, turn["target_revision"], **values)
        saved = task_detail(conn, row)
        repo.save_turn(conn, turn_id, applied_task=saved.model_dump(mode="json"))
        return saved
