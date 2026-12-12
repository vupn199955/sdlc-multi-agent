# backend

A project created with FastAPI CLI.

## Quick Start

### Initialize the local database

The project-root `.env` contains the local PostgreSQL credentials. If it is
missing, copy `.env.example` to `.env`, run `chmod 600 .env`, and replace
`POSTGRES_PASSWORD` with the output of `openssl rand -hex 32`.

From the project root, start PostgreSQL and apply the migrations.

```bash
docker compose up -d --wait
cd backend
uv run alembic upgrade head
```

The migrations create the shared ID sequence, projects, and storage for the agent workspaces.
PostgreSQL listens on `127.0.0.1:5432` by default. Set `POSTGRES_PORT` in
the root `.env` to use a different host port.

From `backend/`, run `uv run alembic current` to check the applied revision or
`uv run alembic downgrade -1` to roll back the latest revision. From the project
root, run `docker compose down` to stop PostgreSQL and keep its data volume.

### Start the development server

```bash
uv run fastapi dev --host 127.0.0.1 --port 8000
```

FastAPI allows browser requests from `localhost` and `127.0.0.1` on ports
`3000` and `3001` by default. To use a different frontend origin, set
`CORS_ALLOWED_ORIGINS` in the project-root `.env` to a comma-separated list of
exact origins, including the scheme and port when applicable. This list
replaces the defaults. Restart FastAPI after making changes.

### Onboard a GitHub project

Set `PROJECTS_CLONE_ROOT=./.local/projects` in the project-root `.env` or
set it to an absolute directory of your choice. Relative paths start at the
workspace root. Restart the backend after changing this setting.

Run the backend under the local user whose SSH key can access the repository.
Git and SSH must be available on the host, GitHub must be in the user's SSH
known hosts, and a passphrase-protected key should be loaded in the SSH agent.
Use `ssh -T git@github.com` to check your GitHub SSH setup.

From `frontend/`, copy `.env.example` to `.env.local`, then run
`npm run dev -- --hostname 127.0.0.1` and open the URL Next.js prints.
Paste the repository's SSH clone URL and submit the form. The backend waits
up to two minutes for Git and records the project after the clone succeeds.
The onboarding endpoint is intended for local use.

### Follow agent work

Apply the Alembic migrations before starting FastAPI. Each API process starts
three background workers. A message, technical review, or publication retry
returns HTTP 202 with a run ID once PostgreSQL accepts it. The client sends
a UUID in `request_id` and can reuse that ID to recover from a lost response.
Each session accepts one active run. Additional sessions can work independently.

Follow the reply and activity in chat or switch to another project. The board
shows each agent's active chats and distinct ticket count. **Start coding chat**
opens a ticket-linked session with its brief in the composer. A free-form chat
also appears as active work.

The chat URL reopens the selected session after a refresh. The run's
`GET /projects/{project_id}/runs/{run_id}/events` stream replays ordered
events and supports `Last-Event-ID` on reconnect. Closing the browser leaves
accepted work running. After a backend interruption, workers pick up queued
runs and mark abandoned runs interrupted. Open the chat to inspect the result
or retry a pending publication.

### Use the coding agent

Run `codex login` as the same local user that runs FastAPI. The Python SDK
installs its own matching runtime and uses that user's Codex credentials.

On the Coding Agent page, choose an onboarded project, select **New session**,
and send a coding request. The first message fetches the repository's default
branch and creates a dedicated Git worktree and `codex/` branch under
`.worktrees` inside the configured clone root. Follow-ups reuse that worktree.
Each session has its own worktree and branch. Separate sessions can run and publish concurrently. Keep the API
bound to `127.0.0.1` for this local workflow.

Apply `uv run alembic upgrade head` from `backend/` before starting the updated
service. The backend user needs a Git author name and email, GitHub SSH write
access, and the GitHub CLI authenticated with pull-request access to the
onboarded repository. Run `gh auth status --hostname github.com` as that user to
check the login. Codex works with workspace write permissions local to the task
checkout. The backend runs the publish commands.

Codex validates changes with focused unit tests. In mixed suites it selects
unit-test classes or cases and skips integration, end-to-end, database-backed,
and real-socket tests. The conversation and PR record when no unit tests apply.

When Codex reports that the task is complete and no attempted unit tests failed,
the backend commits the changes, pushes the task branch, and opens a
ready-for-review pull request. The session shows the PR link and publishing
status. Use **Retry publishing** to resume a failed delivery after fixing its
cause. Follow-ups update the existing open PR. Start a new session for work
after a PR is closed or merged. The app keeps worktrees and partial edits for
follow-ups. Conversations created before worktree support are read-only.

### Use the Requirements Agent

Apply `uv run alembic upgrade head` from `backend/` and use the same Codex
login as the Coding Agent. Select an onboarded project, open **Requirements
Agent**, and create a session. Ask Codex to draft a task or select a saved
task before asking for a review or edit. Codex reads the local checkout with
a read-only sandbox. Review the Markdown proposal and select **Apply** to
save it to the project’s task list.

New tasks start in **Analyzing**. Change the task’s status in its detail
view or through a chat proposal. The detail view also copies the raw Markdown.
Saved tasks are available to every Requirements Agent session in the project.

### Use the Technical Lead Agent

Apply `uv run alembic upgrade head` and use the same Codex login as the other
agents. Open **Technical Lead Agent**, create a session, and load a saved
story. The discussion uses the local checkout in a read-only sandbox. Once a
discussion or review starts, use a new session to review a different story.

Select **Run technical review** to preview a story comment and any proposed
frontend or backend tickets. Select **Apply review** to save the comment and
the tickets together. Select **Start coding chat** on the project board to implement a linked ticket,
or use **Copy implementation brief** in either task workspace.

To run the task and review persistence tests, set `REQUIREMENTS_TEST_DSN` to a SQLAlchemy
PostgreSQL URL for a disposable database migrated to head and run
`uv run python -m unittest discover -s tests -v` from `backend/`.

## Project Structure

- `main.py` configures FastAPI and registers the feature routers.
- `projects/` handles project listing and GitHub repository onboarding.
- `coding_sessions/` handles project-scoped sessions. `codex_client.py` wraps the
  Codex SDK, `publishing.py` coordinates delivery, and `task_git.py` runs Git and
  GitHub commands.
- `requirements/` handles Requirements Agent sessions, turns, and Markdown proposals. Applying
  a proposal writes the task and records the result in the same transaction.
- `tasks/` owns project tasks, child tickets, and review comments. Its router serves
  the existing `/projects/{project_id}/requirements-tasks` endpoints. Agents use its
  repository with their current database connection.
- `technical_lead/` handles Technical Lead Agent sessions and review drafts.
- `agent_runs/` handles the shared run queue. `service.py` accepts submissions,
  `worker.py` executes runs and recovers interrupted work, and `router.py` streams
  events in the order returned by `repository.py`.
- `settings.py` loads environment configuration, `database.py` creates the
  shared SQLAlchemy engine, and `alembic/` contains the migrations.

Each feature keeps HTTP endpoints in `router.py`, request and response models
in `schemas.py`, application workflows in `service.py`, SQL queries in
`repository.py`, and feature constants in `constants.py`.

## Learn More

- [FastAPI Documentation](https://fastapi.tiangolo.com)
- [FastAPI Cloud](https://fastapicloud.com)
