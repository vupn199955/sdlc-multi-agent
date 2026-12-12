import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from openai_codex.models import AgentMessageDeltaNotification, ItemStartedNotification
from sqlalchemy import create_engine, delete, insert

from agent_runs import repository as runs
from agent_runs.progress import ReplyStream, report_event
from main import app
from projects.repository import projects
from run_helpers import await_run


class ReplyTests(unittest.TestCase):
    def test_partial_json_only_streams_visible_reply_for_its_turn_and_item(self):
        stream = ReplyStream()
        events = []
        token = report_event.set(lambda kind, value: events.append((kind, value)))
        self.addCleanup(report_event.reset, token)
        item = SimpleNamespace(type="agentMessage", phase=None, id="reply")
        stream.observe(ItemStartedNotification.model_construct(
            turn_id="turn", item=SimpleNamespace(root=item)), "turn")
        def delta(text, *, turn="turn", item="reply"):
            stream.observe(AgentMessageDeltaNotification.model_construct(
                turn_id=turn, item_id=item, delta=text), "turn")
        delta("unrelated", turn="elsewhere")
        delta("commentary", item="commentary")
        delta('{"reply_markdown":"Hello')
        self.assertEqual(events, [("delta", "Hello")])
        delta(r'\n\uD83D')
        delta(r'\uDE00", "proposal":{"title":"private draft"}}')
        self.assertEqual("".join(value for _, value in events), "Hello\n😀")


@unittest.skipUnless(os.getenv("REQUIREMENTS_TEST_DSN"), "Requires disposable PostgreSQL")
class RecoveryTests(unittest.TestCase):
    def test_startup_interrupts_orphan_and_consumes_previously_queued_turn(self):
        engine = create_engine(os.environ["REQUIREMENTS_TEST_DSN"])
        self.addCleanup(engine.dispose)
        self.enterContext(patch("database.project_engine", return_value=engine))
        checkout = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (checkout / ".git").mkdir()
        with engine.begin() as conn:
            project = conn.scalar(insert(projects).values(owner="demo", name="recovery", ssh_url=uuid4().hex,
                                                         clone_path=str(checkout)).returning(projects.c.id))
        def cleanup():
            with engine.begin() as conn:
                conn.execute(delete(projects).where(projects.c.id == project))
        self.addCleanup(cleanup)
        client = TestClient(app)
        base = f"/projects/{project}/requirements-sessions"
        sessions = [f"{base}/{client.post(base).json()['id']}" for _ in range(2)]
        submissions = [client.post(f"{session}/messages", json={"message": "Draft a ticket"}) for session in sessions]
        orphan = submissions[0].json()["id"]
        with engine.begin() as conn:
            runs.change_status(conn, orphan, "running")
        # Use the real worker lifecycle with a deterministic runtime failure.
        from fastapi import HTTPException
        with patch("requirements.codex_client.codex_client", side_effect=HTTPException(503, "Runtime unavailable")):
            with TestClient(app) as restarted:
                first, second = [await_run(restarted, session, sent) for session, sent in zip(sessions, submissions)]
                self.assertEqual([first["status"], second["status"]], ["interrupted", "failed"])
                self.assertEqual(restarted.get(f"/projects/{project}/activity").json(), [])
                for session, run in zip(sessions, [first, second]):
                    history = restarted.get(session).json()
                    self.assertEqual(history["latest_run"]["id"], run["id"])
                    self.assertEqual(history["turns"][0]["error"], run["error"])
                event_url = f"/projects/{project}/runs/{orphan}/events"
                stream = restarted.get(event_url)
                self.assertTrue(stream.headers["content-type"].startswith("text/event-stream"))
                frames = stream.text.strip().split("\n\n")
                ids = [frame.splitlines()[0].removeprefix("id: ") for frame in frames]
                statuses = [json.loads(frame.splitlines()[1][6:])["value"] for frame in frames]
                self.assertEqual(statuses, ["queued", "running", "interrupted"])
                replay = restarted.get(event_url, headers={"Last-Event-ID": ids[1]})
                self.assertEqual(replay.text.strip(), frames[-1])
                self.assertEqual(restarted.get(event_url.replace(f"/{project}/", "/0/", 1)).status_code, 404)
