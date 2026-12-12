from fastapi import HTTPException, Request

from settings import cors_allowed_origins


def check_browser_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin not in cors_allowed_origins():
        raise HTTPException(403, "This browser origin cannot use the agent workspace.")
