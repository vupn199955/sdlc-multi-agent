from fastapi import FastAPI

from projects import router as projects_router

app = FastAPI()
app.include_router(projects_router)


@app.get("/")
def main():
    return {"message": "Hello World"}
