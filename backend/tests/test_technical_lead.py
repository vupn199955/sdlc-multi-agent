import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from openai_codex import ApprovalMode, Sandbox
from openai_codex.models import ItemCompletedNotification
from openai_codex.types import TurnCompletedNotification, TurnStatus
from sqlalchemy import create_engine, delete, insert

from run_helpers import await_run
from main import app
from projects import repository as projects
from requirements import repository as tasks
from technical_lead import repository as reviews
from technical_lead.schemas import AgentReply


def review_output(*layers, outcome="ready", comment="Use the existing search flow."):
    return {
        "reply_markdown": "The technical review is ready to preview.",
        "review": {
            "outcome": outcome,
            "comment_markdown": comment,
            "tickets": [{
                "layer": layer, "title": f"Implement {layer} search",
                "body_markdown": "## Scope\nUpdate search.\n\n## Acceptance criteria\nSearch matches saved records.",
            } for layer in layers],
        },
    }


class TechnicalReviewOutputTests(unittest.TestCase):
    def test_rejects_invalid_reviews(self):
        for output in [
            review_output("frontend", outcome="blocked"),
            review_output("frontend", "frontend"),
            review_output("database"),
            review_output(comment="  "),
        ]:
            with self.subTest(output=output), self.assertRaises(ValueError):
                AgentReply.model_validate(output)

    def test_brief_fits_the_coding_agent_composer(self):
        output = review_output("frontend")
        output["review"]["tickets"][0]["body_markdown"] = "🧪" * 6000
        with self.assertRaises(ValueError):
            AgentReply.model_validate(output)


@unittest.skipUnless(os.getenv("REQUIREMENTS_TEST_DSN"), "Set REQUIREMENTS_TEST_DSN to a migrated disposable PostgreSQL database")
class TechnicalLeadWorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.checkout = Path(temp).resolve()
        (self.checkout / ".git").mkdir()
        self.engine = create_engine(os.environ["REQUIREMENTS_TEST_DSN"], hide_parameters=True)
        self.addCleanup(self.engine.dispose)
        self.project = self.create_project()
        self.other_project = self.create_project()
        self.enterContext(patch("database.project_engine", return_value=self.engine))
        self.enterContext(patch("technical_lead.codex_client.codex_client", self.fake_codex))
        self.client = self.enterContext(TestClient(app))
        self.sessions = f"/projects/{self.project}/technical-lead-sessions"
        self.tasks = f"/projects/{self.project}/requirements-tasks"
        self.story = self.create_story(self.project)
        self.output = None
        self.contexts = []
        self.started = []
        self.resumed = []

    def create_project(self):
        with self.engine.begin() as conn:
            project_id = conn.execute(insert(projects.projects).values(
                owner="test", name="technical-lead", ssh_url=f"git@github.com:test/{uuid4().hex}.git",
                clone_path=str(self.checkout),
            ).returning(projects.projects.c.id)).scalar_one()

        def cleanup():
            with self.engine.begin() as conn:
                conn.execute(delete(projects.projects).where(projects.projects.c.id == project_id))

        self.addCleanup(cleanup)
        return project_id

    def create_story(self, project):
        with self.engine.begin() as conn:
            return tasks.create_task(conn, project, title="Search", body_markdown="Search saved records.", status="analyzing")["id"]

    def new_session(self, story=None):
        result = self.client.post(self.sessions)
        self.assertEqual(result.status_code, 201, result.text)
        url = f"{self.sessions}/{result.json()['id']}"
        if story is not None:
            self.assertEqual(self.select_story(url, story).status_code, 200)
        return url

    def select_story(self, session, story):
        return self.client.patch(f"{session}/story", json={"story_id": story})

    def review(self, session, *layers, outcome="ready", comment="Use the existing search flow."):
        self.output = review_output(*layers, outcome=outcome, comment=comment)
        result = self.client.post(f"{session}/reviews")
        self.assertEqual(await_run(self.client, session, result)["status"], "completed")
        return self.client.get(session).json()["turns"][-1]

    def apply(self, session, turn):
        return self.client.post(f"{session}/reviews/{turn['id']}/apply")

    def get_story(self, story=None):
        result = self.client.get(f"{self.tasks}/{story or self.story}")
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    @contextmanager
    def fake_codex(self, cwd):
        self.assertEqual(cwd, str(self.checkout))

        def thread(thread_id, options):
            self.assertEqual(options["sandbox"], Sandbox.read_only)
            self.assertEqual(options["approval_mode"], ApprovalMode.deny_all)
            return SimpleNamespace(id=thread_id, turn=self.fake_turn)

        def start(**options):
            thread_id = uuid4().hex
            self.started.append(thread_id)
            return thread(thread_id, options)

        def resume(thread_id, **options):
            self.resumed.append(thread_id)
            return thread(thread_id, options)

        yield SimpleNamespace(account=lambda: SimpleNamespace(requires_openai_auth=False), thread_start=start, thread_resume=resume)

    def fake_turn(self, inputs, *, output_schema):
        self.assertEqual(set(output_schema["required"]), {"reply_markdown", "review"})
        self.contexts.append(json.loads(inputs[0].text.split("\n", 1)[1]))
        turn_id = uuid4().hex
        text = self.output if isinstance(self.output, str) else json.dumps(self.output)
        item = SimpleNamespace(root=SimpleNamespace(type="agentMessage", text=text, phase=SimpleNamespace(value="final_answer")))
        done = SimpleNamespace(id=turn_id, status=TurnStatus.completed, error=None)
        events = [
            ItemCompletedNotification.model_construct(item=item, turn_id=turn_id),
            TurnCompletedNotification.model_construct(turn=done),
        ]
        return SimpleNamespace(id=turn_id, stream=lambda: (SimpleNamespace(payload=event) for event in events))

    def test_review_preview_apply_and_idempotency_by_layer(self):
        for layers in [(), ("frontend",), ("backend",), ("frontend", "backend")]:
            with self.subTest(layers=layers):
                story = self.create_story(self.project)
                session = self.new_session(story)
                outcome = "ready" if layers else "blocked"
                turn = self.review(session, *layers, outcome=outcome)
                self.assertEqual(turn["review"]["state"], "pending")
                self.assertEqual(self.get_story(story)["comments"], [])
                self.assertEqual(self.get_story(story)["children"], [])
                reopened = self.client.get(session).json()
                self.assertEqual(reopened["story"]["id"], story)
                self.assertEqual(reopened["turns"], [turn])
                result = self.apply(session, turn)
                self.assertEqual(result.status_code, 200, result.text)
                saved = result.json()
                self.assertEqual(self.apply(session, turn).json(), saved)
                parent = self.get_story(story)
                self.assertEqual(parent["comments"], [saved["comment"]])
                self.assertEqual(parent["children"], saved["tickets"])
                self.assertEqual((parent["status"], parent["revision"]), ("analyzing", 1))
                self.assertEqual([ticket["layer"] for ticket in saved["tickets"]], list(layers))
                self.assertEqual(self.client.get(session).json()["turns"][0]["review"]["state"], "applied")
                for ticket in parent["children"]:
                    detail = self.get_story(ticket["id"])
                    self.assertEqual((detail["parent_task_id"], detail["status"]), (story, "todo"))
                    self.assertEqual(detail["ticket_type"], "task")
                    self.assertIn("## Acceptance criteria", detail["body_markdown"])
                    self.assertEqual(self.select_story(self.new_session(), ticket["id"]).status_code, 409)

    def test_applied_review_reopens_legacy_ticket_snapshots(self):
        session = self.new_session(self.story)
        turn = self.review(session, "frontend")
        applied = self.apply(session, turn).json()
        legacy_tickets = [{key: value for key, value in ticket.items() if key != "ticket_type"} for ticket in applied["tickets"]]
        with self.engine.begin() as conn:
            reviews.save_turn(conn, turn["id"], applied={**applied, "tickets": legacy_tickets})

        reopened = self.client.get(session)
        self.assertEqual(reopened.status_code, 200, reopened.text)
        self.assertEqual(reopened.json()["turns"][-1]["review"]["applied"], applied)
        self.assertEqual(self.apply(session, turn).json(), applied)

    def test_discussion_binds_story_and_repeat_reviews_add_only_missing_layers(self):
        session = self.new_session()
        self.assertEqual(self.client.post(f"{session}/reviews").status_code, 409)
        self.assertEqual(self.select_story(session, self.create_story(self.project)).status_code, 200)
        self.assertEqual(self.select_story(session, self.story).status_code, 200)
        self.output = {"reply_markdown": "Search is handled in the repository.", "review": None}
        result = self.client.post(f"{session}/messages", json={"message": "Where does search run?"})
        self.assertEqual(await_run(self.client, session, result)["status"], "completed")
        result = self.client.get(session)
        self.assertFalse(self.contexts[-1]["review_requested"])
        self.assertEqual(self.contexts[-1]["story"]["id"], self.story)
        self.assertIsNone(result.json()["turns"][-1]["review"])
        self.assertEqual(self.select_story(session, self.create_story(self.project)).status_code, 409)

        first = self.review(session, "frontend")
        frontend = self.apply(session, first).json()["tickets"][0]
        backend = self.review(session, "backend")
        self.assertEqual(self.contexts[-1]["existing_tickets"][0]["id"], frontend["id"])
        self.assertTrue(self.contexts[-1]["review_requested"])
        self.assertEqual(self.apply(session, backend).status_code, 200)
        covered = self.review(session, comment="The existing frontend and backend tickets cover this story.")
        covered_result = self.apply(session, covered).json()
        self.assertEqual(covered_result["tickets"], [])
        self.assertEqual(covered_result["existing_tickets"], self.get_story()["children"])
        self.assertEqual(len(covered_result["existing_tickets"]), 2)
        self.assertEqual(len(self.get_story()["comments"]), 3)
        self.assertEqual(self.resumed, self.started * 3)

    def test_superseded_review_and_stale_story_are_rejected(self):
        session = self.new_session(self.story)
        first = self.review(session, "frontend")
        second = self.review(session, "frontend")
        self.assertEqual(self.apply(session, first).status_code, 409)
        status = self.client.patch(f"{self.tasks}/{self.story}", json={"status": "backlog", "expected_revision": 1})
        self.assertEqual(status.status_code, 200, status.text)
        result = self.apply(session, second)
        self.assertEqual(result.status_code, 409, result.text)
        self.assertIn("story changed", result.json()["detail"])
        self.assertEqual(self.get_story()["comments"], [])

    def test_concurrent_applies_across_sessions_do_not_duplicate_a_layer(self):
        first = self.new_session(self.story)
        second = self.new_session(self.story)
        a = self.review(first, "frontend")
        b = self.review(second, "frontend", "backend")
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = [future.result() for future in (workers.submit(self.apply, first, a), workers.submit(self.apply, second, b))]
        self.assertEqual(sorted(result.status_code for result in results), [200, 409])
        saved = next(result.json() for result in results if result.status_code == 200)
        self.assertEqual(self.get_story()["comments"], [saved["comment"]])
        self.assertEqual(self.get_story()["children"], saved["tickets"])

    def test_partial_apply_rolls_back_and_can_retry(self):
        session = self.new_session(self.story)
        turn = self.review(session, "frontend", "backend")
        create_task = tasks.create_task

        def fail_second(conn, project_id, **values):
            if values["layer"] == "backend":
                raise HTTPException(500, "Simulated insertion failure")
            return create_task(conn, project_id, **values)

        with patch.object(tasks, "create_task", fail_second):
            self.assertEqual(self.apply(session, turn).status_code, 500)
        self.assertEqual(self.get_story()["comments"], [])
        self.assertEqual(self.get_story()["children"], [])
        self.assertEqual(self.apply(session, turn).status_code, 200)

    def test_project_scope_origin_and_recoverable_errors(self):
        session = self.new_session(self.story)
        self.assertEqual(self.select_story(session, self.create_story(self.other_project)).status_code, 404)
        wrong_url = session.replace(f"/projects/{self.project}/", f"/projects/{self.other_project}/", 1)
        self.assertEqual(self.client.get(wrong_url).status_code, 404)
        self.assertEqual(self.client.post(f"{wrong_url}/reviews").status_code, 404)
        self.assertEqual(self.client.post(f"{session}/reviews", headers={"Origin": "https://example.net"}).status_code, 403)
        self.output = "invalid JSON"
        self.assertEqual(await_run(self.client, session, self.client.post(f"{session}/reviews"))["status"], "failed")
        self.assertIn("invalid technical review", self.client.get(session).json()["turns"][-1]["error"])
        valid = self.review(session, "frontend")
        other_session = self.new_session(self.story)
        self.assertEqual(self.apply(other_session, valid).status_code, 404)
        (self.checkout / ".git").rmdir()
        self.assertEqual(self.client.post(f"{session}/reviews").status_code, 409)
        self.assertEqual(self.client.get(session).status_code, 200)
        self.assertEqual(self.get_story()["comments"], [])
