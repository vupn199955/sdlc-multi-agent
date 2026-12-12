import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from openai_codex import ApprovalMode, Sandbox
from openai_codex.models import ItemCompletedNotification
from openai_codex.types import TurnCompletedNotification, TurnStatus
from sqlalchemy import create_engine, delete, insert

from run_helpers import await_run
from main import app
from projects import repository as projects
from requirements import repository as requirements
from requirements.schemas import AgentReply


class RequirementsOutputTests(unittest.TestCase):
    def test_rejects_unknown_fields_and_blank_markdown(self):
        for output in [
            {"reply_markdown": " ", "proposal": None},
            {"reply_markdown": "Draft", "proposal": None, "approved": True},
            {"reply_markdown": "Draft", "proposal": {
                "operation": "update", "title": "Search", "body_markdown": "# Search",
                "status": "queued", "ticket_type": None,
            }},
            {"reply_markdown": "Draft", "proposal": {
                "operation": "create", "title": "Search", "body_markdown": "# Search",
                "status": "analyzing", "ticket_type": "epic",
            }},
        ]:
            with self.subTest(output=output), self.assertRaises(ValueError):
                AgentReply.model_validate(output)


@unittest.skipUnless(os.getenv("REQUIREMENTS_TEST_DSN"), "Set REQUIREMENTS_TEST_DSN to a migrated disposable PostgreSQL database")
class RequirementsWorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.checkout = Path(temp).resolve()
        (self.checkout / ".git").mkdir()
        self.engine = create_engine(os.environ["REQUIREMENTS_TEST_DSN"], hide_parameters=True)
        self.addCleanup(self.engine.dispose)
        self.project_id = self.create_project()
        self.other_project_id = self.create_project()
        self.enterContext(patch("database.get_engine", return_value=self.engine))
        self.enterContext(patch("requirements.codex_client.codex_client", self.fake_codex))
        self.client = self.enterContext(TestClient(app))
        self.sessions = f"/projects/{self.project_id}/requirements-sessions"
        self.tasks = f"/projects/{self.project_id}/requirements-tasks"
        self.session = self.new_session()
        self.other_session = self.new_session()
        self.next_reply = ""
        self.turn_wait = None
        self.selected = None
        self.started = []
        self.resumed = []

    def create_project(self):
        statement = insert(projects.projects).values(
            owner="test", name="requirements", ssh_url=f"git@github.com:test/{uuid4().hex}.git",
            clone_path=str(self.checkout),
        ).returning(projects.projects.c.id)
        with self.engine.begin() as conn:
            project_id = conn.execute(statement).scalar_one()

        def remove_project():
            with self.engine.begin() as conn:
                conn.execute(delete(projects.projects).where(projects.projects.c.id == project_id))

        self.addCleanup(remove_project)
        return project_id

    def new_session(self):
        result = self.client.post(self.sessions)
        self.assertEqual(result.status_code, 201, result.text)
        return f"{self.sessions}/{result.json()['id']}"

    @contextmanager
    def fake_codex(self, cwd):
        self.assertEqual(cwd, str(self.checkout))

        def thread(thread_id, options):
            self.assertEqual(options["cwd"], cwd)
            self.assertEqual(options["sandbox"], Sandbox.read_only)
            self.assertEqual(options["approval_mode"], ApprovalMode.deny_all)
            self.assertIn("user reviews proposals", options["developer_instructions"])
            return SimpleNamespace(id=thread_id, turn=self.fake_turn)

        def start(**options):
            thread_id = uuid4().hex
            self.started.append(thread_id)
            return thread(thread_id, options)

        def resume(thread_id, **options):
            self.resumed.append(thread_id)
            return thread(thread_id, options)

        yield SimpleNamespace(
            account=lambda: SimpleNamespace(requires_openai_auth=False),
            thread_start=start, thread_resume=resume,
        )

    def fake_turn(self, inputs, *, output_schema):
        self.assertEqual(set(output_schema["required"]), {"proposal", "reply_markdown"})
        self.selected = json.loads(inputs[0].text.split("\n", 1)[1])
        if self.turn_wait is not None:
            entered, release = self.turn_wait
            entered.set()
            self.assertTrue(release.wait(8))
        turn_id = uuid4().hex
        item = SimpleNamespace(root=SimpleNamespace(
            type="agentMessage", text=self.next_reply, phase=SimpleNamespace(value="final_answer"),
        ))
        done = SimpleNamespace(id=turn_id, status=TurnStatus.completed, error=None)
        events = [
            ItemCompletedNotification.model_construct(item=item, turn_id=turn_id),
            TurnCompletedNotification.model_construct(turn=done),
        ]
        return SimpleNamespace(id=turn_id, stream=lambda: (SimpleNamespace(payload=event) for event in events))

    def send(self, *, name="Search", operation="create", task_id=None, status="analyzing", ticket_type=None, session=None):
        self.next_reply = json.dumps({
            "reply_markdown": "Here is the draft.",
            "proposal": {
                "operation": operation, "title": name, "body_markdown": f"## Goal\n\n- {name}", "status": status,
                "ticket_type": ticket_type,
            },
        })
        result = self.client.post(
            f"{session or self.session}/messages", json={"message": f"Draft {name}", "selected_task_id": task_id},
        )
        url = session or self.session
        self.assertEqual(await_run(self.client, url, result)["status"], "completed")
        return self.client.get(url).json()["turns"][-1]

    def apply(self, turn, *, session=None):
        return self.client.post(f"{session or self.session}/proposals/{turn['id']}/apply")

    def test_review_apply_and_reopen_across_sessions(self):
        first = self.send()
        self.assertEqual(self.client.get(self.tasks).json(), [])
        self.assertEqual(self.client.get(self.session).json()["turns"][-1], first)
        revised = self.send(name="Filter results", status="done")
        self.assertEqual(self.started, self.resumed)
        self.assertEqual(self.apply(first).status_code, 409)
        self.assertEqual(revised["proposal"]["status"], "analyzing")
        result = self.apply(revised)
        self.assertEqual(result.status_code, 200, result.text)
        task = result.json()
        self.assertEqual(task["body_markdown"], "## Goal\n\n- Filter results")
        self.assertEqual(self.apply(revised).json(), task)
        self.assertEqual(len(self.client.get(self.tasks).json()), 1)
        update = self.send(name="Filter past results", operation="update", status="todo", task_id=task["id"], session=self.other_session)
        self.assertEqual(self.selected["body_markdown"], task["body_markdown"])
        self.assertEqual(self.selected["status"], "analyzing")
        self.assertEqual(self.client.get(f"{self.tasks}/{task['id']}").json(), task)
        edited = self.apply(update, session=self.other_session).json()
        self.assertEqual((edited["id"], edited["title"], edited["status"], edited["revision"]),
                         (task["id"], "Filter past results", "todo", 2))
        self.assertEqual(self.apply(revised).json(), task)
        self.assertEqual(self.client.get(self.session).json()["turns"][-1]["proposal"]["state"], "applied")

    def test_ticket_type_is_previewed_and_preserved_until_reclassified(self):
        name = "Fix search results"
        create = self.send(name=name, ticket_type="bug")
        self.assertEqual(create["proposal"]["ticket_type"], "bug")
        bug = self.apply(create).json()
        self.assertEqual(bug["ticket_type"], "bug")

        update = self.send(name=name, operation="update", task_id=bug["id"])
        self.assertEqual(self.selected["ticket_type"], "bug")
        self.assertEqual(update["proposal"]["ticket_type"], "bug")
        self.assertEqual(self.apply(update).json()["ticket_type"], "bug")

        reclassified = self.send(name=name, operation="update", task_id=bug["id"], ticket_type="task")
        self.assertEqual(reclassified["proposal"]["ticket_type"], "task")
        updated = self.apply(reclassified).json()
        self.assertEqual((updated["id"], updated["status"], updated["ticket_type"]), (bug["id"], bug["status"], "task"))
        self.assertEqual(self.client.get(self.tasks).json()[0]["ticket_type"], "task")

    def test_legacy_drafts_and_applied_snapshots_without_ticket_type(self):
        def remove_proposed_type(turn):
            proposal = {key: turn["proposal"][key] for key in ("operation", "title", "body_markdown", "status")}
            with self.engine.begin() as conn:
                requirements.save_turn(conn, turn["id"], proposal=proposal)

        create = self.send()
        remove_proposed_type(create)
        self.assertEqual(self.client.get(self.session).json()["turns"][-1]["proposal"]["ticket_type"], "story")
        task = self.apply(create).json()
        self.assertEqual(task["ticket_type"], "story")
        old_snapshot = {key: value for key, value in task.items() if key != "ticket_type"}
        with self.engine.begin() as conn:
            requirements.save_turn(conn, create["id"], applied_task=old_snapshot)
        self.assertEqual(self.apply(create).json(), task)

        bug = self.apply(self.send(ticket_type="bug")).json()
        update = self.send(name="Revise bug details", operation="update", task_id=bug["id"])
        remove_proposed_type(update)
        self.assertIsNone(self.client.get(self.session).json()["turns"][-1]["proposal"]["ticket_type"])
        self.assertEqual(self.apply(update).json()["ticket_type"], "bug")

    def test_status_changes_make_older_drafts_stale(self):
        task = self.apply(self.send()).json()
        task_url = f"{self.tasks}/{task['id']}"
        draft = self.send(name="First edit", operation="update", task_id=task["id"])
        newer_draft = self.send(name="Second edit", operation="update", task_id=task["id"])
        result = self.client.patch(task_url, json={"status": "backlog", "expected_revision": 1})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["status"], "backlog")
        self.assertEqual(self.apply(draft).status_code, 409)
        self.assertIn("newer proposal", self.apply(draft).json()["detail"])
        self.assertIn("has changed", self.apply(newer_draft).json()["detail"])
        self.assertEqual(self.client.patch(task_url, json={"status": "done", "expected_revision": 1}).status_code, 409)
        self.assertEqual(self.client.get(task_url).json(), result.json())

    def test_project_scope_and_browser_origin(self):
        proposal = self.send()
        task = self.apply(proposal).json()
        wrong_task_path = f"/projects/{self.other_project_id}/requirements-tasks/{task['id']}"
        wrong_session = self.session.replace(f"/projects/{self.project_id}/", f"/projects/{self.other_project_id}/", 1)
        self.assertEqual(self.client.get(wrong_task_path).status_code, 404)
        self.assertEqual(self.client.patch(wrong_task_path, json={"status": "done", "expected_revision": 1}).status_code, 404)
        self.assertEqual(self.client.get(wrong_session).status_code, 404)
        self.assertEqual(self.apply(proposal, session=wrong_session).status_code, 404)
        self.assertEqual(self.apply(proposal, session=self.other_session).status_code, 404)
        other_session = self.client.post(f"/projects/{self.other_project_id}/requirements-sessions").json()
        url = f"/projects/{self.other_project_id}/requirements-sessions/{other_session['id']}/messages"
        self.assertEqual(self.client.post(url, json={"message": "Review", "selected_task_id": task["id"]}).status_code, 404)
        self.assertEqual(self.client.post(self.sessions, headers={"Origin": "https://example.net"}).status_code, 403)

    def test_invalid_output_and_unavailable_checkout_keep_records_readable(self):
        proposal = self.send()
        self.next_reply = "invalid output"
        bad = self.client.post(f"{self.session}/messages", json={"message": "Try another idea"})
        self.assertEqual(await_run(self.client, self.session, bad)["status"], "failed")
        history = self.client.get(self.session).json()["turns"]
        self.assertIn("invalid draft", history[-1]["error"])
        self.assertEqual(history[0]["proposal"]["state"], "pending")
        self.assertEqual(self.client.get(self.tasks).json(), [])
        task = self.apply(proposal).json()
        (self.checkout / ".git").rmdir()
        unavailable = self.client.post(f"{self.session}/messages", json={"message": "Review"})
        self.assertEqual(unavailable.status_code, 409)
        self.assertEqual(self.client.get(self.session).status_code, 200)
        self.assertEqual(self.client.get(f"{self.tasks}/{task['id']}").json(), task)

    def test_concurrent_send_is_rejected_and_concurrent_apply_saves_once(self):
        self.turn_wait = (Event(), Event())
        entered, release = self.turn_wait
        with ThreadPoolExecutor(max_workers=2) as workers:
            future = workers.submit(self.send)
            try:
                self.assertTrue(entered.wait(5))
                result = self.client.post(f"{self.session}/messages", json={"message": "Parallel message"})
                self.assertEqual(result.status_code, 409)
            finally:
                release.set()
            proposal = future.result()
            first_apply = workers.submit(self.apply, proposal)
            second_apply = workers.submit(self.apply, proposal)
            first, second = first_apply.result(), second_apply.result()
        self.assertEqual((first.status_code, second.status_code), (200, 200))
        self.assertEqual(first.json(), second.json())
        self.assertEqual(len(self.client.get(self.tasks).json()), 1)
