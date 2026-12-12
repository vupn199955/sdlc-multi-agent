from fastapi import HTTPException

from database import session_operation
from projects.service import find_project, local_checkout

from . import codex_client, repository as repo
from .schemas import AgentReply, Chat, MessageInput, Proposal, Session, StatusInput, Task, TaskComment, TaskSummary, Turn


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
        return load_chat(conn, repo.find_session(conn, project_id, session_id))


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


def send_message(project_id: int, session_id: int, payload: MessageInput) -> Chat:
    # Scope the session before taking a lock for its ID.
    with repo.connection() as conn:
        repo.find_session(conn, project_id, session_id)

    with session_operation(session_id) as conn:
        session = repo.find_session(conn, project_id, session_id)
        cwd = local_checkout(find_project(conn, project_id)["clone_path"])
        task = None
        if payload.selected_task_id is not None:
            task = Task.model_validate(repo.find_task(conn, project_id, payload.selected_task_id))
        turn_id = repo.begin_turn(conn, session_id, payload.message)
        if session["title"] == "New session":
            title = " ".join(payload.message.split())
            repo.save_session(conn, session_id, title=title if len(title) <= 80 else f"{title[:79].rstrip()}…")
        conn.commit()

        try:
            with codex_client.codex_client(cwd) as codex:
                thread = codex_client.open_thread(codex, cwd, session["thread_id"])
                if session["thread_id"] is None:
                    repo.save_session(conn, session_id, thread_id=thread.id)
                    conn.commit()
                reply = codex_client.run_turn(thread, payload.message, task)
        except HTTPException as error:
            repo.save_turn(conn, turn_id, error=str(error.detail))
            conn.commit()
            raise

        # Serialize proposal supersession with Apply for this session.
        session = repo.find_session(conn, project_id, session_id, lock=True)
        record_reply(conn, session_id, turn_id, reply, task)
        conn.commit()
        return load_chat(conn, session)


def list_tasks(project_id: int) -> list[TaskSummary]:
    with repo.connection() as conn:
        find_project(conn, project_id)
        return [TaskSummary.model_validate(row) for row in repo.list_tasks(conn, project_id)]


def get_task(project_id: int, task_id: int) -> Task:
    with repo.connection() as conn:
        return task_detail(conn, repo.find_task(conn, project_id, task_id))


def task_detail(conn, row) -> Task:
    task = Task.model_validate(row)
    if task.parent_task_id is None:
        task.children = [TaskSummary.model_validate(child) for child in repo.list_children(conn, row["project_id"], task.id)]
        task.comments = [TaskComment.model_validate(comment) for comment in repo.list_comments(conn, row["project_id"], task.id)]
    return task


def set_status(project_id: int, task_id: int, payload: StatusInput) -> Task:
    with repo.connection() as conn:
        row = repo.update_task(conn, project_id, task_id, payload.expected_revision, status=payload.status)
        return task_detail(conn, row)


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
            row = repo.create_task(conn, project_id, ticket_type=ticket_type or "story", **values)
        else:
            if ticket_type is not None:
                values["ticket_type"] = ticket_type
            row = repo.update_task(conn, project_id, task_id, turn["target_revision"], **values)
        saved = task_detail(conn, row)
        repo.save_turn(conn, turn_id, applied_task=saved.model_dump(mode="json"))
        return saved
