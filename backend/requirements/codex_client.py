import json

from fastapi import HTTPException
from openai_codex import Codex, TextInput, Thread
from pydantic import ValidationError

from codex_runtime import completed_turn_text, open_read_only_thread, read_only_client as codex_client
from tasks.schemas import Task

from .constants import TURN_INSTRUCTIONS
from .schemas import AgentReply


def open_thread(codex: Codex, cwd: str, thread_id: str | None) -> Thread:
    return open_read_only_thread(codex, cwd, thread_id, TURN_INSTRUCTIONS)


def run_turn(thread: Thread, message: str, task: Task | None) -> AgentReply:
    context = task.model_dump(include={"id", "title", "body_markdown", "status", "ticket_type"}) if task else None
    inputs = [
        TextInput(text=f"App context for this turn (selected task JSON):\n{json.dumps(context, ensure_ascii=False)}"),
        TextInput(text=message),
    ]
    completed, text = completed_turn_text(thread.turn(inputs, output_schema=AgentReply.model_json_schema()))
    if not completed:
        raise HTTPException(502, "Codex did not finish the turn. Try sending your message again.")
    try:
        reply = AgentReply.model_validate_json(text or "")
    except ValidationError as error:
        raise HTTPException(502, "Codex returned an invalid draft. Try sending your message again.") from error
    if reply.proposal and reply.proposal.operation == "update" and task is None:
        raise HTTPException(502, "Codex proposed an update without a selected task. Select a task and try again.")
    return reply
