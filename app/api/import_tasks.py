from typing import Annotated, Literal
from collections.abc import Sequence
from uuid import UUID

from fastapi import APIRouter, Depends, status, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import get_task_filters, TaskFilters
from app.celery_app import celery_app
from app.core.storage import ARTIFACTS_DIR, STORAGE_DIR
from app.db.session import get_session
from app.models import UploadedFile, ImportTask, ImportArtifact
from app.schemas import ImportTaskCreate, ImportTaskAccepted, ImportTaskItem, ImportArtifactItem, ImportTaskResult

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

    await run_in_threadpool(
        celery_app.send_task,
        'app.tasks.import_tasks.prepare_import',
        args=[str(import_task.id)],
    )

    return ImportTaskAccepted(task_id=import_task.id, status='pending')


@router.get('/{task_id}/result', response_model=ImportTaskResult)
async def get_task_result(
        task_id: UUID,
        session: Annotated[AsyncSession, Depends(get_session)]
) -> ImportTaskResult:
    import_task = await session.get(ImportTask, task_id)

    if import_task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Task not found.')

    artifacts: list[ImportArtifactItem] = []

    if import_task.status in {'completed', 'completed_with_errors'}:
        stmt = (
            select(ImportArtifact)
            .where(ImportArtifact.import_task_id == task_id)
            .order_by(ImportArtifact.artifact_type)
        )

        result = await session.execute(stmt)
        artifact_records = result.scalars().all()

        artifacts = [
            ImportArtifactItem(
                id=artifact.id,
                artifact_type=artifact.artifact_type,
                filename=artifact.filename,
                size_bytes=artifact.size_bytes,
                created_at=artifact.created_at,
            )
            for artifact in artifact_records
        ]

    return ImportTaskResult(
        task_id=import_task.id,
        status=import_task.status,
        total_rows=import_task.total_rows,
        processed_rows=import_task.processed_rows,
        result_summary=import_task.result_summary,
        error_message=import_task.error_message,
        artifacts=artifacts,
    )


@router.get('/{task_id}/artifacts/{artifact_type}', response_class=FileResponse)
async def download_artifact(
        task_id: UUID,
        artifact_type: Literal['normalized_csv', 'errors_csv'],
        session: Annotated[AsyncSession, Depends(get_session)]
) -> FileResponse:
    import_task = await session.get(ImportTask, task_id)

    if import_task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Task not found.')

    if import_task.status not in {'completed', 'completed_with_errors'}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f'Artifacts are not available. Task status: {import_task.status}.',
        )

    stmt = select(ImportArtifact).where(
        ImportArtifact.import_task_id == task_id,
        ImportArtifact.artifact_type == artifact_type,
    )

    result = await session.execute(stmt)
    artifact = result.scalar_one_or_none()

    if artifact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Artifact not found.')

    storage_root = STORAGE_DIR.resolve()
    artifacts_root = (ARTIFACTS_DIR / str(task_id)).resolve()

    file_path = (storage_root / artifact.storage_key).resolve()

    if not file_path.is_relative_to(artifacts_root):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Artifact file not found.')

    if not file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Artifact file not found.')

    return FileResponse(
        path=file_path,
        filename=artifact.filename,
        media_type='text/csv',
    )
