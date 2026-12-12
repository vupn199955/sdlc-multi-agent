from fastapi import HTTPException

from database import session_operation
from projects.service import find_project, local_checkout
from requirements import repository as tasks
from requirements.schemas import Task, TaskComment, TaskSummary
from requirements.service import task_detail

from . import codex_client, repository as repo
from .schemas import AppliedReview, Chat, Review, ReviewDraft, Session, Turn


def load_chat(conn, session) -> Chat:
    story = None
    if session["story_id"] is not None:
        story = task_detail(conn, tasks.find_task(conn, session["project_id"], session["story_id"]))
    turns = []
    for row in repo.list_turns(conn, session["id"]):
        review = None
        if row["review"] is not None:
            applied = row["applied"]
            state = "applied" if applied is not None else "superseded" if row["superseded"] else "pending"
            review = Review(**row["review"], applied=applied, state=state)
        turns.append(Turn(
            id=row["id"], message=row["message"], reply_markdown=row["reply_markdown"], error=row["error"], review=review,
        ))
    return Chat(session=Session.model_validate(session), story=story, turns=turns)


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


def select_story(project_id: int, session_id: int, story_id: int) -> Chat:
    with repo.connection() as conn:
        session = repo.find_session(conn, project_id, session_id, lock=True)
        story = tasks.find_task(conn, project_id, story_id)
        if story["parent_task_id"] is not None:
            raise HTTPException(409, "Select a story to review from the project task list.")
        if session["story_id"] != story_id:
            if repo.has_turns(conn, session_id):
                raise HTTPException(409, "Start a new session to review a different story.")
            session = repo.save_session(conn, session_id, story_id=story_id)
        return load_chat(conn, session)


def send_message(project_id: int, session_id: int, message: str, *, review_requested: bool = False) -> Chat:
    with repo.connection() as conn:
        repo.find_session(conn, project_id, session_id)

    with session_operation(session_id) as conn:
        # Hold the session row until the first turn binds its story selection.
        session = repo.find_session(conn, project_id, session_id, lock=True)
        story_id = session["story_id"]
        if story_id is None:
            raise HTTPException(409, "Load a story before starting the discussion or review.")
        cwd = local_checkout(find_project(conn, project_id)["clone_path"])
        story = Task.model_validate(tasks.find_task(conn, project_id, story_id))
        children = [Task.model_validate(row) for row in tasks.list_children(conn, project_id, story_id)]
        turn_id = repo.begin_turn(conn, session_id, message, story.revision)
        conn.commit()

        try:
            with codex_client.codex_client(cwd) as codex:
                thread = codex_client.open_thread(codex, cwd, session["thread_id"])
                if session["thread_id"] is None:
                    repo.save_session(conn, session_id, thread_id=thread.id)
                    conn.commit()
                reply = codex_client.run_turn(thread, message, story, children, review_requested=review_requested)
        except HTTPException as error:
            repo.save_turn(conn, turn_id, error=str(error.detail))
            conn.commit()
            raise

        session = repo.find_session(conn, project_id, session_id, lock=True)
        if reply.review is not None:
            repo.supersede_reviews(conn, session_id)
        repo.save_turn(
            conn, turn_id, reply_markdown=reply.reply_markdown,
            review=reply.review.model_dump(mode="json") if reply.review is not None else None,
        )
        conn.commit()
        return load_chat(conn, session)


def apply_review(project_id: int, session_id: int, turn_id: int) -> AppliedReview:
    with repo.connection() as conn:
        session = repo.find_session(conn, project_id, session_id, lock=True)
        turn = repo.find_review(conn, session_id, turn_id)
        if turn["applied"] is not None:
            return AppliedReview.model_validate(turn["applied"])
        if turn["superseded"]:
            raise HTTPException(409, "A newer review replaced this draft.")

        story_id = session["story_id"]
        # Lock the shared story to serialize applies across sessions and check for edits since the review.
        story = tasks.find_task(conn, project_id, story_id, lock=True)
        if story["revision"] != turn["story_revision"]:
            raise HTTPException(409, "This story changed since the draft was created. Run a fresh technical review.")
        draft = ReviewDraft.model_validate(turn["review"])
        existing = [TaskSummary.model_validate(row) for row in tasks.list_children(conn, project_id, story_id)]
        existing_layers = {ticket.layer for ticket in existing}
        if any(ticket.layer in existing_layers for ticket in draft.tickets):
            raise HTTPException(409, "An implementation ticket already exists for a proposed layer. Run a fresh technical review.")

        comment = tasks.create_comment(
            conn, id=turn_id, project_id=project_id, story_id=story_id, outcome=draft.outcome,
            body_markdown=draft.comment_markdown,
        )
        created = [
            TaskSummary.model_validate(tasks.create_task(
                conn, project_id, parent_task_id=story_id, status="todo", ticket_type="task", **ticket.model_dump(),
            ))
            for ticket in draft.tickets
        ]
        saved = AppliedReview(comment=TaskComment.model_validate(comment), tickets=created, existing_tickets=existing)
        repo.save_turn(conn, turn_id, applied=saved.model_dump(mode="json"))
        return saved
