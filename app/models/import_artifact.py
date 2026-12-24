from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, String, func, BigInteger
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models import ImportTask


class ImportArtifact(Base):
    __tablename__ = 'import_artifacts'

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    artifact_type: Mapped[str] = mapped_column(String(32))
    filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(512), unique=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    import_task_id: Mapped[UUID] = mapped_column(ForeignKey('import_tasks.id'))

    import_task: Mapped['ImportTask'] = relationship(back_populates='import_artifacts')
