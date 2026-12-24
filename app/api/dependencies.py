from typing import Annotated, TypedDict

from fastapi import Depends, Query


class PaginationParams(TypedDict):
    limit: int
    offset: int


class TaskFilters(PaginationParams):
    status: str | None


def get_pagination(
        limit: int = Query(default=10, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
) -> PaginationParams:
    return {'limit': limit, 'offset': offset}


def get_task_filters(
        pagination: Annotated[PaginationParams, Depends(get_pagination)],
        status: str | None = None,
) -> TaskFilters:
    return {'status': status, **pagination}
