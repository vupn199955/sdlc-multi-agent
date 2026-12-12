import logging
from contextlib import contextmanager

from fastapi import HTTPException
from openai_codex import ApprovalMode, Codex, CodexConfig, CodexError, Sandbox, Thread, TurnHandle
from openai_codex.client import CodexClient
from openai_codex.models import ItemCompletedNotification
from openai_codex.types import Turn, TurnCompletedNotification, TurnStatus

from agent_runs.progress import ReplyStream

logger = logging.getLogger(__name__)

CODEX_BLOCKED_ENV_KEYS = {
    "GH_CONFIG_DIR", "GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "SSH_AUTH_SOCK",
}
CODEX_CONFIG_OVERRIDES = (
    "sandbox_workspace_write.network_access=false",
    "sandbox_workspace_write.writable_roots=[]",
    'shell_environment_policy.include_only=["PATH", "HOME", "LANG", "LC_*", "TMPDIR", "TERM"]',
)


@contextmanager
def _runtime_config(cwd: str, overrides: tuple[str, ...] = ()):
    config = CodexConfig(
        cwd=cwd,
        # The SDK overlays these values on its inherited environment.
        env={key: "" for key in CODEX_BLOCKED_ENV_KEYS},
        config_overrides=(*CODEX_CONFIG_OVERRIDES, *overrides),
    )
    try:
        yield config
    except (CodexError, OSError, RuntimeError) as error:
        logger.exception("Codex failed in checkout %s", cwd)
        raise HTTPException(502, "Could not complete the Codex request. Check the backend logs.") from error


@contextmanager
def codex_client(cwd: str, *, overrides: tuple[str, ...] = ()):
    with _runtime_config(cwd, overrides) as config, Codex(config) as codex:
        yield codex


def read_thread_turns(cwd: str, thread_id: str) -> list[Turn]:
    with _runtime_config(cwd) as config, CodexClient(config) as client:
        client.initialize()
        return client.thread_read(thread_id, include_turns=True).thread.turns


def read_only_client(cwd: str):
    return codex_client(cwd, overrides=(
        'web_search="disabled"',
        "features.apps=false",
        "mcp_servers={}",
    ))


def open_read_only_thread(codex: Codex, cwd: str, thread_id: str | None, instructions: str) -> Thread:
    account = codex.account()
    if account.requires_openai_auth and account.account is None:
        raise HTTPException(503, "Sign in with `codex login` on the backend machine, then try again.")

    options = dict(
        cwd=cwd, sandbox=Sandbox.read_only, approval_mode=ApprovalMode.deny_all,
        developer_instructions=instructions,
    )
    if thread_id is not None:
        return codex.thread_resume(thread_id, include_turns=False, **options)
    return codex.thread_start(ephemeral=False, **options)


def completed_turn_text(turn: TurnHandle) -> tuple[bool, str | None]:
    final_text = None
    fallback_text = None
    stream = ReplyStream()
    for event in turn.stream():
        payload = event.payload
        stream.observe(payload, turn.id)
        if isinstance(payload, ItemCompletedNotification) and payload.turn_id == turn.id:
            item = payload.item.root
            if item.type == "agentMessage" and item.text:
                if item.phase is None:
                    fallback_text = item.text
                elif item.phase.value == "final_answer":
                    final_text = item.text
        if isinstance(payload, TurnCompletedNotification) and payload.turn.id == turn.id:
            if payload.turn.status == TurnStatus.completed and payload.turn.error is None:
                return True, final_text or fallback_text
            return False, None
    return False, None
