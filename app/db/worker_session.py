from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

worker_engine = create_engine(
    url=settings.worker_database_url,
    echo=settings.db_echo,
    pool_pre_ping=True
)

worker_session_maker = sessionmaker(
    bind=worker_engine,
    class_=Session,
    expire_on_commit=False
)
