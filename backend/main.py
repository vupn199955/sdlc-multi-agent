from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from coding_agent import router as coding_agent_router
from projects import router as projects_router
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
app.include_router(coding_agent_router)


@app.get("/")
def main():
    return {"message": "Hello World"}
