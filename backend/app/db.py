from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

engine = create_async_engine(settings.database_url, future=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session


async def check_db_connection() -> bool:
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def init_db() -> None:
    from app.models import EngineAnalysis, Game, ImportJob, Move, Player  # noqa: F401

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

        # Temporary bootstrap migrations before Alembic is introduced.
        await connection.execute(text("ALTER TABLE games ADD COLUMN IF NOT EXISTS parse_status VARCHAR(24)"))
        await connection.execute(text("ALTER TABLE games ADD COLUMN IF NOT EXISTS parse_error TEXT"))
        await connection.execute(text("ALTER TABLE games ADD COLUMN IF NOT EXISTS parsed_at TIMESTAMPTZ"))
        await connection.execute(text("UPDATE games SET parse_status = 'pending' WHERE parse_status IS NULL"))
        await connection.execute(text("CREATE INDEX IF NOT EXISTS ix_games_parse_status ON games(parse_status)"))

        await connection.execute(text("ALTER TABLE moves ADD COLUMN IF NOT EXISTS analysis_status VARCHAR(24)"))
        await connection.execute(text("ALTER TABLE moves ADD COLUMN IF NOT EXISTS analysis_error TEXT"))
        await connection.execute(text("ALTER TABLE moves ADD COLUMN IF NOT EXISTS analyzed_at TIMESTAMPTZ"))
        await connection.execute(text("UPDATE moves SET analysis_status = 'pending' WHERE analysis_status IS NULL"))
        await connection.execute(text("CREATE INDEX IF NOT EXISTS ix_moves_analysis_status ON moves(analysis_status)"))