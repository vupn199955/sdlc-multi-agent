import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(WORKSPACE_ROOT / ".env", interpolate=False)


def cors_allowed_origins() -> list[str]:
    configured_origins = os.getenv("CORS_ALLOWED_ORIGINS")
    if configured_origins is None:
        return [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
        ]

    origins = [origin for entry in configured_origins.split(",") if (origin := entry.strip())]
    if "*" in origins:
        raise ValueError("CORS_ALLOWED_ORIGINS must list exact frontend origins.")

    return origins


def database_url() -> URL:
    required = ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")
    missing = [variable for variable in required if not os.getenv(variable)]
    if missing:
        raise RuntimeError(
            f"Set {', '.join(missing)} in the project root .env or shell environment."
        )

    return URL.create(
        "postgresql+psycopg",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host="127.0.0.1",
        port=int(os.getenv("POSTGRES_PORT") or "5432"),
        database=os.environ["POSTGRES_DB"],
    )


def projects_clone_root() -> Path:
    configured_path = os.getenv("PROJECTS_CLONE_ROOT") or "./.local/projects"
    return (WORKSPACE_ROOT / Path(configured_path).expanduser()).resolve()
