import json

from fastapi import HTTPException
from openai_codex import ApprovalMode, Codex, Sandbox, TextInput, Thread
from pydantic import ValidationError

from codex_runtime import codex_client as runtime_client, completed_turn_text

from .constants import TURN_INSTRUCTIONS
from .schemas import AgentReply, Task


def codex_client(cwd: str):
    return runtime_client(cwd, overrides=(
        'web_search="disabled"',
        "features.apps=false",
        "mcp_servers={}",
    ))


def open_thread(codex: Codex, cwd: str, thread_id: str | None) -> Thread:
    account = codex.account()
    if account.requires_openai_auth and account.account is None:
        raise HTTPException(503, "Sign in with `codex login` on the backend machine, then try again.")

    options = dict(
        cwd=cwd, sandbox=Sandbox.read_only, approval_mode=ApprovalMode.deny_all,
        developer_instructions=TURN_INSTRUCTIONS,
    )
    if thread_id is not None:
        return codex.thread_resume(thread_id, include_turns=False, **options)
    return codex.thread_start(ephemeral=False, **options)


def run_turn(thread: Thread, message: str, task: Task | None) -> AgentReply:
    context = task.model_dump(include={"id", "title", "body_markdown", "status"}) if task else None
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
