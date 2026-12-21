from typing import Annotated

from fastapi import Depends


def get_pagination(limit: int = 10, offset: int = 0) -> dict[str, int]:
    return {'limit': limit, 'offset': offset}


def get_task_filters(
        pagination: Annotated[dict[str, int], Depends(get_pagination)],
        status: str | None = None
) -> dict[str, str | None | int]:
    return {'status': status, **pagination}
