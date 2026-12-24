from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.import_tasks import router as import_tasks_router
from app.api.uploads import router as uploads_router
from app.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(title="Background Task Manager", lifespan=lifespan)

app.include_router(health_router)
app.include_router(import_tasks_router)
app.include_router(uploads_router)
