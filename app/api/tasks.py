from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, status

from app.api.dependencies import get_task_filters
from app.schemas.task import TaskCreate, TaskAccepted

router = APIRouter(prefix='/tasks', tags=['tasks'])


@router.get('/{task_id}')
async def get_task(task_id: int, include_result: bool = False) -> dict[str, int | bool]:
    return {'task_id': task_id, 'include_result': include_result}


@router.get('')
async def list_tasks(
        filters: Annotated[dict[str, str | None | int], Depends(get_task_filters)]
) -> dict[str, str | None | int]:
    return filters


@router.post('', status_code=status.HTTP_202_ACCEPTED, response_model=TaskAccepted)
async def create_task(task: TaskCreate) -> TaskAccepted:
    return TaskAccepted(
        task_id=uuid4(),
        task_type=task.task_type,
        status="pending"
    )
