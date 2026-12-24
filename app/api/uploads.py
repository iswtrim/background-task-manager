import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

import anyio
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_pagination, PaginationParams
from app.db.session import get_session
from app.models import UploadedFile
from app.schemas import UploadedFileResponse

router = APIRouter(prefix="/uploads", tags=["uploads"])

CHUNK_SIZE = 1024 * 1024
MAX_FILE_SIZE = 20 * 1024 * 1024

STORAGE_DIR = Path(__file__).resolve().parents[2] / "storage" / "uploads"


@router.get("/{file_id}", response_model=UploadedFileResponse)
async def get_uploaded_file(
        file_id: UUID,
        session: Annotated[AsyncSession, Depends(get_session)]
) -> UploadedFile:
    uploaded_file = await session.get(UploadedFile, file_id)

    if uploaded_file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Uploaded file not found')

    return uploaded_file


@router.get('', response_model=list[UploadedFileResponse])
async def list_uploaded_files(
        filters: Annotated[PaginationParams, Depends(get_pagination)],
        session: Annotated[AsyncSession, Depends(get_session)],
) -> Sequence[UploadedFile]:
    stmt = (
        select(UploadedFile)
        .order_by(UploadedFile.created_at.desc())
        .limit(filters['limit'])
        .offset(filters['offset'])
    )

    result = await session.execute(stmt)
    uploaded_files = result.scalars().all()

    return uploaded_files


@router.post("", status_code=status.HTTP_201_CREATED, response_model=UploadedFileResponse)
async def upload_file(
        file: Annotated[UploadFile, File()],
        session: Annotated[AsyncSession, Depends(get_session)],
) -> UploadedFile:
    destination: Path | None = None

    try:
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Filename is required.",
            )

        original_filename = file.filename.replace("\\", "/").rsplit("/", 1)[-1]

        if not original_filename or Path(original_filename).suffix.lower() != ".csv":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only CSV files are allowed.",
            )

        if len(original_filename) > 255:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Filename is too long.",
            )

        if file.size is not None and file.size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File is too large.",
            )

        STORAGE_DIR.mkdir(parents=True, exist_ok=True)

        storage_key = f"{uuid4().hex}.csv"
        destination = STORAGE_DIR / storage_key

        hasher = hashlib.sha256()
        size = 0

        async with await anyio.open_file(destination, "wb") as output:
            while chunk := await file.read(CHUNK_SIZE):
                size += len(chunk)

                if size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="File is too large.",
                    )

                hasher.update(chunk)
                await output.write(chunk)

        if size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Empty files are not allowed.",
            )

        uploaded_file = UploadedFile(
            original_filename=original_filename,
            storage_key=storage_key,
            size_bytes=size,
            sha256=hasher.hexdigest(),
        )

        session.add(uploaded_file)
        await session.commit()

        return uploaded_file

    except HTTPException:
        if destination is not None:
            destination.unlink(missing_ok=True)
        raise

    except Exception as exc:
        await session.rollback()

        if destination is not None:
            destination.unlink(missing_ok=True)

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save uploaded file.",
        ) from exc

    finally:
        await file.close()
