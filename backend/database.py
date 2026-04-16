import os
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import declarative_base, sessionmaker
from backend.config import DATABASE_POOL_SIZE, DATABASE_MAX_OVERFLOW

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://pyprophet_user:pyprophet_password@db:5432/pyprophet_db"
)

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    pool_size=DATABASE_POOL_SIZE,
    max_overflow=DATABASE_MAX_OVERFLOW,
    pool_pre_ping=True,
)

AsyncSessionLocal = sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)

Base = declarative_base()


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
