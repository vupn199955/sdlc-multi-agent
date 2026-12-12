import logging
from contextlib import contextmanager

from fastapi import HTTPException
from openai_codex import ApprovalMode, Codex, CodexConfig, CodexError, Sandbox, Thread
from openai_codex.models import ItemCompletedNotification
from openai_codex.types import TurnCompletedNotification, TurnStatus
from pydantic import ValidationError

from .constants import CODEX_BLOCKED_ENV_KEYS, CODEX_CONFIG_OVERRIDES, TURN_INSTRUCTIONS
from .schemas import ChatMessage, CompletionReport

logger = logging.getLogger(__name__)


def completion_report(text: str) -> CompletionReport | None:
    try:
        report = CompletionReport.model_validate_json(text)
    except ValidationError:
        return None
    if report.reply.strip() and report.summary.strip() and all(check.name.strip() for check in report.checks):
        return report
    return None


@contextmanager
def codex_client(cwd: str):
    config = CodexConfig(
        cwd=cwd,
        # The SDK overlays these values on its inherited environment.
        env={key: "" for key in CODEX_BLOCKED_ENV_KEYS},
        config_overrides=CODEX_CONFIG_OVERRIDES,
    )
    try:
        with Codex(config) as codex:
            yield codex
    except (CodexError, OSError, RuntimeError) as error:
        logger.exception("Codex failed in checkout %s", cwd)
        raise HTTPException(502, "Could not complete the Codex request. Check the backend logs.") from error


def read_chat(thread: Thread, *, structured: bool) -> list[ChatMessage]:
    messages = []
    for turn in thread.read(include_turns=True).thread.turns:
        reply = None
        for entry in turn.items:
            item = entry.root
            if item.type == "userMessage":
                text = "\n".join(part.root.text for part in item.content if part.root.type == "text")
                if text:
                    messages.append(ChatMessage(id=item.id, role="user", text=text))
            elif item.type == "agentMessage" and item.text:
                if item.phase is None or item.phase.value == "final_answer":
                    report = completion_report(item.text) if structured else None
                    reply = ChatMessage(id=item.id, role="assistant", text=report.chat_reply() if report else item.text)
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
    turn = thread.turn(message, output_schema=CompletionReport.model_json_schema())
    final_text = None
    fallback_text = None
    for event in turn.stream():
        payload = event.payload
        if isinstance(payload, ItemCompletedNotification) and payload.turn_id == turn.id:
            item = payload.item.root
            if item.type == "agentMessage" and item.text:
                if item.phase is None:
                    fallback_text = item.text
                elif item.phase.value == "final_answer":
                    final_text = item.text
        if isinstance(payload, TurnCompletedNotification) and payload.turn.id == turn.id:
            if payload.turn.status == TurnStatus.completed and payload.turn.error is None:
                return True, completion_report(final_text or fallback_text or "")
            return False, None
    return False, None



def read_saved_chat(cwd: str, thread_id: str, *, structured: bool) -> list[ChatMessage]:
    with codex_client(cwd) as codex:
        thread = codex.thread_resume(
            thread_id, cwd=cwd, sandbox=Sandbox.read_only,
            approval_mode=ApprovalMode.deny_all, include_turns=False,
        )
        return read_chat(thread, structured=structured)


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
