import re
from collections.abc import Callable
from contextvars import ContextVar

from openai_codex.models import AgentMessageDeltaNotification, ItemCompletedNotification, ItemStartedNotification
from pydantic_core import from_json

# The SDK iterator and the owning worker run synchronously in the same thread.
report_event: ContextVar[Callable[[str, str], None] | None] = ContextVar("report_event", default=None)


def report(kind, value):
    sink = report_event.get()
    if sink:
        sink(kind, value)


class ReplyStream:
    """Only expose the user-facing field of the structured final message."""

    def __init__(self):
        self.item_id = None
        self.buffer = ""
        self.sent = ""

    def observe(self, payload, turn_id):
        if getattr(payload, "turn_id", None) != turn_id:
            return
        if isinstance(payload, ItemStartedNotification):
            item = payload.item.root
            if item.type == "agentMessage" and (item.phase is None or item.phase.value == "final_answer"):
                self.item_id = item.id
                self.buffer = ""
            elif item.type == "fileChange":
                report("activity", "Editing files")
            elif item.type == "commandExecution":
                actions = {action.root.type for action in item.command_actions}
                if actions & {"read", "listFiles", "search"}:
                    report("activity", "Reading project files")
                elif re.search(r"\b(pytest|unittest|vitest|jest|test|lint|typecheck|tsc)\b", item.command):
                    report("activity", "Running checks")
                else:
                    report("activity", "Running a command")
        elif isinstance(payload, AgentMessageDeltaNotification) and payload.item_id == self.item_id:
            self.buffer += payload.delta
            self.extract(self.buffer)
        elif isinstance(payload, ItemCompletedNotification):
            item = payload.item.root
            if item.type == "agentMessage" and (item.phase is None or item.phase.value == "final_answer"):
                self.extract(item.text)

    def extract(self, text):
        try:
            data = from_json(text, allow_partial="trailing-strings")
        except ValueError:
            return
        if not isinstance(data, dict):
            return
        reply = data.get("reply_markdown", data.get("reply"))
        if isinstance(reply, str) and reply.startswith(self.sent) and len(reply) > len(self.sent):
            report("delta", reply[len(self.sent):])
            self.sent = reply
