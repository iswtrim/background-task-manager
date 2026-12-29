from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ColumnMapping(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        str_min_length=1,
        extra='forbid'
    )

    sku: str
    name: str
    price: str
    stock: str


class PrepareImportOptions(BaseModel):
    model_config = ConfigDict(extra='forbid')

    delimiter: Literal[',', ';', '\t', '|'] = ';'
    encoding: Literal['utf-8', 'utf-8-sig', 'cp1251'] = 'utf-8-sig'
    column_mapping: ColumnMapping


class ImportTaskCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')

    uploaded_file_id: UUID
    options: PrepareImportOptions


class ImportTaskAccepted(BaseModel):
    task_id: UUID
    status: Literal['pending']


class ImportTaskItem(BaseModel):
    id: UUID
    uploaded_file_id: UUID
    status: str
    created_at: datetime
    total_rows: int
    processed_rows: int


class ImportArtifactItem(BaseModel):
    id: UUID
    artifact_type: Literal["normalized_csv", "errors_csv"]
    filename: str
    size_bytes: int
    created_at: datetime


class ImportTaskResult(BaseModel):
    task_id: UUID
    status: str
    total_rows: int
    processed_rows: int
    result_summary: dict[str, int] | None
    error_message: str | None
    artifacts: list[ImportArtifactItem] = Field(default_factory=list)
