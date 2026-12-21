from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session

router = APIRouter(tags=['health'])


@router.get('/health')
async def check_health():
    return {'status': 'ok'}


@router.get("/health/db")
async def check_database(
        session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, str]:
    result = await session.execute(text("SELECT 1"))
    result.scalar_one()

    return {"database": "ok"}
