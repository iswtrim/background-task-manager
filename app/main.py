from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.tasks import router as tasks_router

app = FastAPI(title="Background Task Manager")

app.include_router(health_router)
app.include_router(tasks_router)
