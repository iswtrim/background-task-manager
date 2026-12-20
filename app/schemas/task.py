from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

TaskType = Literal["generate_report"]


class ReportPayload(BaseModel):
    account_id: int = Field(gt=0)
    period: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")


class TaskCreate(BaseModel):
    task_type: TaskType
    payload: ReportPayload
    priority: int = Field(default=1, ge=1, le=5, strict=True)


class TaskAccepted(BaseModel):
    task_id: UUID
    task_type: TaskType
    status: Literal['pending']
