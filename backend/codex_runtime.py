import logging
from contextlib import contextmanager

from fastapi import HTTPException
from openai_codex import Codex, CodexConfig, CodexError, TurnHandle
from openai_codex.models import ItemCompletedNotification
from openai_codex.types import TurnCompletedNotification, TurnStatus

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
def codex_client(cwd: str, *, overrides: tuple[str, ...] = ()):
    config = CodexConfig(
        cwd=cwd,
        # The SDK overlays these values on its inherited environment.
        env={key: "" for key in CODEX_BLOCKED_ENV_KEYS},
        config_overrides=(*CODEX_CONFIG_OVERRIDES, *overrides),
    )
    try:
        with Codex(config) as codex:
            yield codex
    except (CodexError, OSError, RuntimeError) as error:
        logger.exception("Codex failed in checkout %s", cwd)
        raise HTTPException(502, "Could not complete the Codex request. Check the backend logs.") from error


def completed_turn_text(turn: TurnHandle) -> tuple[bool, str | None]:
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
                return True, final_text or fallback_text
            return False, None
    return False, None
