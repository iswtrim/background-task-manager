from typing import Annotated
from collections.abc import Sequence
from uuid import UUID

from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_task_filters, TaskFilters
from app.db.session import get_session
from app.models import UploadedFile, ImportTask
from app.schemas import ImportTaskCreate, ImportTaskAccepted, ImportTaskItem

router = APIRouter(prefix='/import-tasks', tags=['import-tasks'])


@router.get('/{task_id}', response_model=ImportTaskItem)
async def get_task(task_id: UUID, session: Annotated[AsyncSession, Depends(get_session)]) -> ImportTask:
    task = await session.get(ImportTask, task_id)

    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Task not found')

    return task


@router.get('', response_model=list[ImportTaskItem])
async def list_tasks(
        filters: Annotated[TaskFilters, Depends(get_task_filters)],
        session: Annotated[AsyncSession, Depends(get_session)],
) -> Sequence[ImportTask]:
    status_filter = filters['status']

    stmt = select(ImportTask)

    if status_filter is not None:
        stmt = stmt.where(ImportTask.status == status_filter)

    stmt = (
        stmt
        .order_by(ImportTask.created_at.desc())
        .limit(filters['limit'])
        .offset(filters['offset'])
    )

    result = await session.execute(stmt)
    tasks = result.scalars().all()

    return tasks


@router.post('', status_code=status.HTTP_202_ACCEPTED, response_model=ImportTaskAccepted)
async def create_task(
        task: ImportTaskCreate,
        session: Annotated[AsyncSession, Depends(get_session)]
) -> ImportTaskAccepted:
    uploaded_file = await session.get(UploadedFile, task.uploaded_file_id)

    if uploaded_file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Uploaded file not found')

    import_task = ImportTask(
        options=task.options.model_dump(),
        uploaded_file=uploaded_file
    )

    session.add(import_task)
    await session.commit()

    return ImportTaskAccepted(
        task_id=import_task.id,
        status='pending'
    )
