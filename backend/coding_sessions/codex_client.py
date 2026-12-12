from fastapi import HTTPException
from openai_codex import ApprovalMode, Codex, Sandbox, Thread
from openai_codex.types import Turn, TurnStatus
from pydantic import ValidationError

from codex_runtime import codex_client, completed_turn_text, read_thread_turns

from .constants import TURN_INSTRUCTIONS
from .schemas import ChatMessage, CompletionReport


def completion_report(text: str) -> CompletionReport | None:
    try:
        report = CompletionReport.model_validate_json(text)
    except ValidationError:
        return None
    if report.reply.strip() and report.summary.strip() and all(check.name.strip() for check in report.checks):
        return report
    return None


def _format_chat(turns: list[Turn], *, structured: bool) -> list[ChatMessage]:
    messages = []
    for turn in turns:
        reply = None
        for entry in turn.items:
            item = entry.root
            if item.type == "userMessage":
                text = "\n".join(part.root.text for part in item.content if part.root.type == "text")
                if text:
                    messages.append(ChatMessage(id=item.id, role="user", text=text))
            elif item.type == "agentMessage" and item.text:
                if item.phase is None or item.phase.value == "final_answer":
                    if structured:
                        report = completion_report(item.text)
                        if report is None:
                            reply = ChatMessage(id=item.id, role="status", text="Codex returned an invalid completion report.")
                            continue
                        text = report.chat_reply()
                    else:
                        text = item.text
                    reply = ChatMessage(id=item.id, role="assistant", text=text)
        if reply is not None:
            messages.append(reply)
        if turn.status in {TurnStatus.failed, TurnStatus.interrupted}:
            messages.append(ChatMessage(
                id=f"{turn.id}-status",
                role="status",
                text="Codex did not finish this turn. You can send a follow-up.",
            ))
        elif turn.status == TurnStatus.completed and reply is None:
            messages.append(ChatMessage(id=f"{turn.id}-status", role="status", text="Codex finished this turn."))
    return messages


def run_turn(thread: Thread, message: str) -> tuple[bool, CompletionReport | None]:
    completed, text = completed_turn_text(thread.turn(message, output_schema=CompletionReport.model_json_schema()))
    return completed, completion_report(text or "") if completed else None


def read_saved_chat(cwd: str, thread_id: str, *, structured: bool) -> list[ChatMessage]:
    return _format_chat(read_thread_turns(cwd, thread_id), structured=structured)


def open_task_thread(codex: Codex, cwd: str, thread_id: str | None) -> Thread:
    account = codex.account()
    if account.requires_openai_auth and account.account is None:
        raise HTTPException(503, "Sign in with `codex login` on the backend machine, then try again.")

    options = dict(
        cwd=cwd, sandbox=Sandbox.workspace_write, approval_mode=ApprovalMode.deny_all,
        developer_instructions=TURN_INSTRUCTIONS,
    )
    if thread_id is not None:
        return codex.thread_resume(thread_id, include_turns=False, **options)
    return codex.thread_start(ephemeral=False, **options)
