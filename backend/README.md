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

The migrations create `public.app_id_seq`, `public.projects`, and `public.coding_sessions`.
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

### Use the coding agent

Run `codex login` as the same local user that runs FastAPI. The Python SDK
installs its own matching runtime and uses that user's Codex credentials.

On the Coding Agent page, choose an onboarded project, select **New session**,
and send a coding request. Codex runs in that project's clone with workspace
write access. Keep the API bound to `127.0.0.1` for this local workflow.

PostgreSQL remembers which sessions belong to each project. Codex stores the
conversation under the backend user's Codex home. Select an existing session
to reopen the conversation and continue from its previous turns.

## Project Structure

- `main.py` - Your FastAPI application
- `coding_agent.py` - Project-scoped sessions and the Codex Python SDK integration
- `pyproject.toml` - Project dependencies

## Learn More

- [FastAPI Documentation](https://fastapi.tiangolo.com)
- [FastAPI Cloud](https://fastapicloud.com)
