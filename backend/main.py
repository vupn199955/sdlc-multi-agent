from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from coding_sessions.router import router as coding_sessions_router
from projects.router import router as projects_router
from settings import cors_allowed_origins

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_allowed_origins(),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    allow_credentials=False,
)
app.include_router(projects_router)
app.include_router(coding_sessions_router)


@app.get("/")
def main():
    return {"message": "Hello World"}
