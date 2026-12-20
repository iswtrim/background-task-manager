from uuid import uuid4

from fastapi import status, APIRouter

from app.schemas.task import TaskCreate, TaskAccepted

router = APIRouter(prefix='/tasks', tags=['tasks'])


@router.get('/{task_id}')
async def get_task(task_id: int, include_result: bool = False):
    return {'task_id': task_id, 'include_result': include_result}


@router.get('')
async def list_tasks(status: str | None = None, limit: int = 10):
    return {'status': status, 'limit': limit}


@router.post('', status_code=status.HTTP_202_ACCEPTED, response_model=TaskAccepted)
async def create_task(task: TaskCreate):
    return TaskAccepted(
        task_id=uuid4(),
        task_type=task.task_type,
        status="pending"
    )
