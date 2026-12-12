from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from agent_runs.router import router as agent_runs_router
from agent_runs.worker import lifespan
from coding_sessions.router import router as coding_sessions_router
from projects.router import router as projects_router
from requirements.router import router as requirements_router
from settings import cors_allowed_origins
from tasks.router import router as tasks_router
from technical_lead.router import router as technical_lead_router

app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_allowed_origins(),
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "Last-Event-ID"],
    allow_credentials=False,
)
app.include_router(agent_runs_router)
app.include_router(projects_router)
app.include_router(coding_sessions_router)
app.include_router(requirements_router)
app.include_router(tasks_router)
app.include_router(technical_lead_router)


@app.get("/")
def main():
    return {"message": "Hello World"}
