import json
import os
import subprocess
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from uuid import uuid4
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from openai_codex import InvalidRequestError
from openai_codex.models import ItemCompletedNotification
from openai_codex.types import TurnCompletedNotification, TurnStatus
from sqlalchemy import create_engine, insert, delete, text
from sqlalchemy.pool import StaticPool
from coding_sessions.task_git import TaskGitError, run_command
from main import app
from agent_runs.worker import recover, work_once
from agent_runs.progress import report
from requirements.repository import create_task
from coding_sessions import codex_client
from projects.repository import projects
from run_helpers import await_run


class TaskDeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.remote = self.root / "remote.git"
        self.clone = self.root / "checkout"
        self.clone.mkdir()
        self.git(self.remote.parent, "init", "--bare", "--initial-branch=trunk", str(self.remote))
        self.git(self.clone, "init", "--initial-branch=trunk")
        self.git(self.clone, "config", "user.name", "Delivery Test")
        self.git(self.clone, "config", "user.email", "delivery@example.test")
        (self.clone / "base.txt").write_text("initial\n")
        self.git(self.clone, "add", "base.txt")
        self.git(self.clone, "commit", "-m", "Initial commit")
        self.git(self.clone, "push", str(self.remote), "trunk")
        self.base_commit = self.git(self.clone, "rev-parse", "HEAD")
        (self.clone / "base.txt").write_text("dirty original checkout\n")

        self.dsn = os.getenv("REQUIREMENTS_TEST_DSN")
        if self.dsn:
            engine = create_engine(self.dsn)
            self.addCleanup(engine.dispose)
            with engine.begin() as conn:
                self.project = conn.scalar(insert(projects).values(
                    owner="example", name="project", ssh_url=str(self.remote), clone_path=str(self.clone),
                ).returning(projects.c.id))
            def cleanup_project():
                with engine.begin() as conn:
                    conn.execute(delete(projects).where(projects.c.id == self.project))
            self.addCleanup(cleanup_project)
        else:
            self.project = 1
            # Exercise the route and checkpoint SQL without requiring a running PostgreSQL service.
            engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
            self.addCleanup(engine.dispose)
            with engine.begin() as connection:
                connection.connection.driver_connection.create_function("pg_try_advisory_lock", 1, lambda _: True)
                connection.connection.driver_connection.create_function("pg_advisory_unlock", 1, lambda _: True)
                connection.connection.driver_connection.create_function("pg_advisory_lock", 1, lambda _: True)
                connection.exec_driver_sql("ATTACH DATABASE ':memory:' AS public")
                connection.exec_driver_sql(
                    "CREATE TABLE public.projects (id INTEGER PRIMARY KEY, owner TEXT, name TEXT, ssh_url TEXT,"
                    "clone_path TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
                )
                connection.exec_driver_sql(
                    "CREATE TABLE public.coding_sessions (id INTEGER PRIMARY KEY, project_id INTEGER, title TEXT,"
                    "created_at TEXT DEFAULT CURRENT_TIMESTAMP, thread_id TEXT, worktree_path TEXT, task_branch TEXT,"
                    "base_branch TEXT, base_commit TEXT, delivery_status TEXT DEFAULT 'idle', delivery_message TEXT,"
                    "delivery_commit TEXT, pending_commit TEXT, pending_pushed BOOLEAN DEFAULT FALSE,"
                    "delivery_body TEXT, pr_url TEXT, ticket_id INTEGER)"
                )
                connection.exec_driver_sql(
                    "CREATE TABLE public.agent_runs (id INTEGER PRIMARY KEY, project_id INTEGER, agent TEXT, "
                    "session_id INTEGER, request_id TEXT, operation TEXT, message TEXT, ticket_id INTEGER, "
                    "turn_id INTEGER, context JSON, prior_messages JSON, status TEXT DEFAULT 'queued', error TEXT)"
                )
                connection.exec_driver_sql(
                    "CREATE TABLE public.agent_run_events (id INTEGER PRIMARY KEY, run_id INTEGER, kind TEXT, value TEXT)"
                )
                connection.exec_driver_sql(
                    "INSERT INTO public.projects (id, owner, name, ssh_url, clone_path) VALUES (?, ?, ?, ?, ?)",
                    (1, "example", "project", str(self.remote), str(self.clone)),
                )
        self.engine = engine
        self.enterContext(patch("database.project_engine", return_value=engine))
        self.enterContext(patch("coding_sessions.codex_client.codex_client", self.codex_client))
        self.enterContext(patch("codex_runtime.CodexClient", self.history_client))
        self.enterContext(patch("coding_sessions.task_git.run_command", self.run_task_command))
        self.client = self.enterContext(TestClient(app)) if self.dsn else TestClient(app)
        self.cwd_seen = []
        self.threads = {}
        self.prs = {}
        self.pr_bodies = {}
        self.posts = 0
        self.pushes = 0
        self.fail_push = False
        self.lose_pr_response = False

    def git(self, cwd, *args, data=None, prefix=("git",)):
        sandbox_env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
                       "GIT_ALLOW_PROTOCOL": "file"}
        result = subprocess.run(
            [*prefix, *args], cwd=cwd, input=data, env=sandbox_env, capture_output=True, text=True, check=True,
        )
        return result.stdout.strip()

    def run_task_command(self, args, *, error, cwd=None, data=None, github=False):
        if github:
            if "GET" in args:
                branch = next(arg.split(":", 1)[1] for arg in args if arg.startswith("head="))
                return json.dumps([self.prs[branch]] if branch in self.prs else [])
            request = json.loads(data)
            self.assertEqual(request["base"], "trunk")
            self.assertIs(request["draft"], False)
            self.assertIn("## Unit tests", request["body"])
            self.pr_bodies[request["head"]] = request["body"]
            self.posts += 1
            pr = {"number": self.posts, "state": "open"}
            self.prs[request["head"]] = pr
            if self.lose_pr_response:
                self.lose_pr_response = False
                raise TaskGitError(error)
            return json.dumps(pr)
        if args[5] == "push":
            self.pushes += 1
            if self.fail_push:
                raise TaskGitError(error)
        try:
            if args[5] in ("fetch", "ls-remote", "push"):
                return self.git(cwd, *args[5:], data=data, prefix=tuple(args[:5]))
            return run_command(args, error=error, cwd=cwd, data=data)
        except subprocess.CalledProcessError as exc:
            self.fail(f"Fixture Git command failed: {exc.stderr}")

    @contextmanager
    def codex_client(self, cwd):
        def check_unit_test_instructions(options):
            instructions = options["developer_instructions"]
            self.assertIn("run only unit tests relevant to the changes", instructions)
            self.assertIn("Skip integration, end-to-end, database-backed, and real-socket tests", instructions)
            self.assertIn("For a request to publish existing edits", instructions)

        def start(**options):
            self.assertEqual(options["cwd"], cwd)
            check_unit_test_instructions(options)
            thread = FakeThread(uuid4().hex, cwd, self.cwd_seen)
            self.threads[thread.id] = thread
            return thread

        def resume(thread_id, **options):
            self.assertEqual(options["cwd"], cwd)
            if options["sandbox"].value == "workspace-write":
                check_unit_test_instructions(options)
            return self.threads[thread_id]

        yield SimpleNamespace(
            account=lambda: SimpleNamespace(requires_openai_auth=False),
            thread_start=start, thread_resume=resume,
        )

    @contextmanager
    def history_client(self, _config):
        def read(thread_id, *, include_turns):
            return self.threads[thread_id].read(include_turns=include_turns)

        yield SimpleNamespace(initialize=lambda: None, thread_read=read)

    def new_session(self):
        response = self.client.post(f"/projects/{self.project}/coding-sessions")
        self.assertEqual(response.status_code, 201)
        return f"/projects/{self.project}/coding-sessions/{response.json()['id']}"

    def finish_run(self, session, response):
        self.assertEqual(response.status_code, 202, response.text)
        if not self.dsn:
            with self.engine.connect() as conn:
                self.assertTrue(work_once(conn))
        return await_run(self.client, session, response)

    def send(self, session, message):
        response = self.client.post(f"{session}/messages", json={"message": message})
        self.finish_run(session, response)
        return self.client.get(session).json()

    def retry(self, session):
        response = self.client.post(f"{session}/retry-publishing")
        self.finish_run(session, response)
        return self.client.get(session).json()["session"]

    def test_worktree_isolation_and_followup_updates_the_same_pr(self):
        first = self.new_session()
        second = self.new_session()
        one = self.send(first, "First change")
        two = self.send(second, "Second change")
        branch = one["session"]["task_branch"]
        self.assertNotEqual(branch, two["session"]["task_branch"])
        self.assertNotEqual(self.cwd_seen[0], self.cwd_seen[1])
        self.assertEqual(self.git(self.remote, "rev-parse", f"{branch}^"), self.base_commit)
        self.assertEqual(self.git(self.remote, "rev-parse", "trunk"), self.base_commit)
        self.assertEqual(self.git(self.clone, "branch", "--show-current"), "trunk")
        self.assertEqual((self.clone / "base.txt").read_text(), "dirty original checkout\n")
        self.assertEqual(one["messages"][-1]["text"], "Task report")
        self.assertIn("Relevant unit tests (passed)", self.pr_bodies[branch])
        followup = self.send(first, "Follow-up change")["session"]
        self.assertEqual(self.cwd_seen[0], self.cwd_seen[2])
        self.assertEqual(followup["pr_url"], one["session"]["pr_url"])
        self.assertEqual(self.posts, 2)
        self.assertEqual(self.git(self.remote, "rev-list", "--count", f"trunk..{branch}"), "2")
        self.prs[branch]["state"] = "closed"
        closed = self.send(first, "Another change")["session"]
        self.assertTrue(closed["read_only"])
        self.assertEqual(closed["delivery_status"], "closed")
        self.assertEqual(len(self.cwd_seen), 3)

    @unittest.skipUnless(os.getenv("REQUIREMENTS_TEST_DSN"), "Requires PostgreSQL locks")
    def test_parallel_tickets_stay_independent_and_submissions_are_idempotent(self):
        with self.engine.begin() as conn:
            tickets = [create_task(conn, self.project, title=title, body_markdown=title, status="todo")["id"]
                       for title in ("First", "Second")]
        base = f"/projects/{self.project}/coding-sessions"
        sessions = [f"{base}/{self.client.post(base, json={'ticket_id': ticket}).json()['id']}"
                    for ticket in [*tickets, tickets[0], None]]
        entered = [Event() for _ in sessions]
        release = [Event() for _ in sessions]
        execute = codex_client.run_turn
        def wait_for_release(thread, prompt):
            index = int(prompt)
            report("activity", f"Checking ticket {index}")
            entered[index].set()
            self.assertTrue(release[index].wait(10))
            return execute(thread, prompt)

        activity = f"/projects/{self.project}/activity"
        with patch.object(codex_client, "run_turn", wait_for_release):
            try:
                submissions = []
                for i, session in enumerate(sessions):
                    payload = {"message": str(i), "request_id": str(uuid4())}
                    sent = self.client.post(f"{session}/messages", json=payload)
                    self.assertEqual(sent.status_code, 202, sent.text)
                    duplicate = self.client.post(f"{session}/messages", json=payload)
                    self.assertEqual(duplicate.json()["id"], sent.json()["id"])
                    submissions.append(sent)
                for event in entered[:3]:
                    self.assertTrue(event.wait(5), "Three independent worktrees should reach Codex concurrently")
                self.assertFalse(entered[3].is_set())
                with self.engine.begin() as conn:
                    recover(conn)
                active = self.client.get(activity).json()
                self.assertEqual([r["ticket_id"] for r in active], [*tickets, tickets[0], None])
                self.assertEqual(active[-1]["status"], "queued")
                self.assertEqual(self.client.post(f"{sessions[0]}/messages", json={"message": "Overlap"}).status_code, 409)
                for i, session in enumerate(sessions):
                    chat = self.client.get(session).json()
                    self.assertEqual(chat["messages"], [])
                    self.assertEqual(chat["latest_run"]["id"], submissions[i].json()["id"])
                release[0].set()
                self.assertEqual(await_run(self.client, sessions[0], submissions[0])["status"], "completed")
                self.assertTrue(entered[3].wait(5))
                self.assertEqual(len(self.client.get(activity).json()), 3)
            finally:
                for event in release:
                    event.set()
            for session, sent in zip(sessions, submissions):
                self.assertEqual(await_run(self.client, session, sent)["status"], "completed")
            self.assertEqual(len(set(self.cwd_seen)), 4)
            self.assertEqual(self.client.get(activity).json(), [])
            for i, sent in enumerate(submissions):
                stream = self.client.get(f"/projects/{self.project}/runs/{sent.json()['id']}/events").text
                self.assertIn(f"Checking ticket {i}", stream)
                self.assertNotIn(f"Checking ticket {(i + 1) % 4}", stream)
                self.assertIn('"value": "publishing"', stream)
            replay = self.client.post(f"{sessions[-1]}/messages", json=payload)
            self.assertEqual(replay.json()["id"], submissions[-1].json()["id"])
            self.assertEqual(replay.json()["status"], "completed")

    def test_retry_recovers_from_push_failure_and_lost_pr_response(self):
        session = self.new_session()
        self.fail_push = True
        failed = self.send(session, "Publish me")["session"]
        branch = failed["task_branch"]
        self.assertTrue(failed["can_retry_publishing"])
        commit = self.git(self.cwd_seen[0], "rev-parse", "HEAD")
        self.assertEqual(self.posts, 0)
        self.fail_push = False
        self.lose_pr_response = True
        self.assertTrue(self.retry(session)["can_retry_publishing"])
        self.assertEqual(self.git(self.remote, "rev-parse", branch), commit)

        published = self.retry(session)
        self.assertEqual(published["delivery_status"], "published")
        self.assertEqual(published["pr_url"], "https://github.com/example/project/pull/1")
        self.assertEqual(self.retry(session), published)
        self.assertEqual((self.posts, self.pushes, len(self.cwd_seen)), (1, 2, 1))
        self.assertEqual(self.git(self.cwd_seen[0], "rev-parse", "HEAD"), commit)

    def test_first_message_fetches_the_current_remote_default(self):
        upstream = self.root / "upstream"
        self.git(self.root, "clone", str(self.remote), str(upstream))
        self.git(upstream, "config", "user.name", "Upstream Test")
        self.git(upstream, "config", "user.email", "upstream@example.test")
        self.git(upstream, "commit", "--allow-empty", "-m", "Advance default branch")
        self.git(upstream, "push", "origin", "trunk")
        new_base = self.git(upstream, "rev-parse", "HEAD")
        branch = self.send(self.new_session(), "Build on latest")["session"]["task_branch"]
        self.assertEqual(self.git(self.remote, "rev-parse", f"{branch}^"), new_base)
        self.assertEqual(self.git(self.clone, "rev-parse", "HEAD"), self.base_commit)

    def test_unfinished_turns_preserve_edits_and_do_not_publish(self):
        for prompt, status in [
            ("no-change", "no_changes"), ("failed-check", "unpublished"), ("incomplete", "unpublished"),
            ("invalid-report", "unpublished"), ("interrupted", "interrupted"), ("failed-turn", "interrupted"),
        ]:
            with self.subTest(prompt=prompt):
                session = self.new_session()
                response = self.send(session, prompt)["session"]
                self.assertEqual(response["delivery_status"], status)
                self.assertFalse(response["can_retry_publishing"])
                self.assertIsNone(response["pr_url"])
                if prompt == "failed-check":
                    self.assertIn("unit test failed", response["delivery_message"])
                self.assertEqual(self.git(self.cwd_seen[-1], "rev-parse", "HEAD"), self.base_commit)
                if prompt != "no-change":
                    self.assertEqual((self.cwd_seen[-1] / "change.txt").read_text(), prompt)
        self.assertEqual((self.pushes, self.posts), (0, 0))

    def test_followup_publishes_existing_edits_after_unit_tests_pass(self):
        session = self.new_session()
        blocked = self.send(session, "failed-check")["session"]
        published = self.send(session, "publish existing edits")["session"]
        self.assertEqual(published["delivery_status"], "published")
        self.assertEqual(published["task_branch"], blocked["task_branch"])
        self.assertEqual(self.git(self.remote, "show", f"{published['task_branch']}:change.txt"), "failed-check")

    def test_completion_without_applicable_unit_tests_is_disclosed(self):
        response = self.send(self.new_session(), "no-applicable-tests")
        session = response["session"]
        self.assertEqual(session["delivery_status"], "published")
        self.assertIn("No applicable unit tests were found.", response["messages"][-1]["text"])
        self.assertIn("No applicable unit tests were found.", self.pr_bodies[session["task_branch"]])

    def test_archived_chat_loads_without_resuming_thread(self):
        session = self.new_session()
        sent = self.send(session, "Archived conversation")

        with patch("coding_sessions.codex_client.codex_client") as client:
            resume = client.return_value.__enter__.return_value.thread_resume
            resume.side_effect = InvalidRequestError(-32600, "session is archived")
            response = self.client.get(session)

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), sent)
        resume.assert_not_called()

    def test_existing_chat_is_readable_and_cannot_edit_shared_clone(self):
        session = self.new_session()
        session_id = int(session.rsplit("/", 1)[1])
        with self.engine.begin() as connection:
            connection.execute(
                text("UPDATE public.coding_sessions SET thread_id = :thread WHERE id = :id"), {"thread": "legacy", "id": session_id},
            )
        self.threads["legacy"] = FakeThread("legacy", str(self.clone), self.cwd_seen)
        self.threads["legacy"].stored_turns.append(SimpleNamespace(
            id="prior", status=TurnStatus.completed,
            items=[SimpleNamespace(root=SimpleNamespace(
                id="legacy-reply", type="agentMessage", text="A legacy response", phase=None,
            ))],
        ))
        saved = self.client.get(session).json()
        self.assertTrue(saved["session"]["read_only"])
        self.assertEqual(saved["messages"][0]["text"], "A legacy response")
        self.assertEqual(self.client.post(f"{session}/messages", json={"message": "Edit"}).status_code, 409)
        self.assertEqual(self.cwd_seen, [])


class FakeThread:
    def __init__(self, thread_id, cwd, cwd_seen):
        self.id = thread_id
        self.cwd = Path(cwd)
        self.cwd_seen = cwd_seen
        self.stored_turns = []

    def turn(self, prompt, *, output_schema):
        assert "complete" in output_schema["required"]
        self.cwd_seen.append(self.cwd)
        if prompt not in {"no-change", "publish existing edits"}:
            (self.cwd / "change.txt").write_text(prompt)
        turn_id = f"turn-{len(self.stored_turns)}"
        check = "failed" if prompt == "failed-check" else "passed"
        text = "Unstructured response" if prompt == "invalid-report" else json.dumps({
            "reply": "Task report", "summary": "Made the requested change.", "complete": prompt != "incomplete",
            "checks": [] if prompt == "no-applicable-tests" else [{"name": "Relevant unit tests", "result": check}],
        })
        item = SimpleNamespace(root=SimpleNamespace(
            id=turn_id + "-reply", type="agentMessage", text=text, phase=SimpleNamespace(value="final_answer"),
        ))
        status = {
            "interrupted": TurnStatus.interrupted, "failed-turn": TurnStatus.failed,
        }.get(prompt, TurnStatus.completed)
        finished = SimpleNamespace(id=turn_id, status=status, error=None, items=[item])
        self.stored_turns.append(finished)
        events = [
            ItemCompletedNotification.model_construct(item=item, turn_id=turn_id),
            TurnCompletedNotification.model_construct(turn=finished),
        ]
        return SimpleNamespace(id=turn_id, stream=lambda: (SimpleNamespace(payload=event) for event in events))

    def read(self, *, include_turns):
        assert include_turns
        return SimpleNamespace(thread=SimpleNamespace(turns=self.stored_turns))
