from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import check_db_connection, get_db, init_db
from app.models import ImportJob
from app.services.chesscom import (
    ChessComNotFoundError,
    create_import_job,
    fetch_player_summary,
    ingest_archives,
    upsert_player,
)

app = FastAPI(title="Chess Gap Analyzer API", version="0.2.0")

origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def on_startup() -> None:
    await init_db()


@app.get("/api/health")
async def health() -> dict[str, str | bool]:
    db_ok = await check_db_connection()
    return {
        "status": "ok" if db_ok else "degraded",
        "database_connected": db_ok,
    }


@app.get("/api/chesscom/{username}/summary")
async def chesscom_summary(username: str) -> dict:
    try:
        profile, archives = await fetch_player_summary(username)
    except ChessComNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Chess.com username not found") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Failed to reach Chess.com API") from exc

    return {
        "username": username,
        "player_id": profile.get("player_id"),
        "url": profile.get("url"),
        "followers": profile.get("followers"),
        "country": profile.get("country"),
        "joined": profile.get("joined"),
        "last_online": profile.get("last_online"),
        "archive_count": len(archives),
        "latest_archive": archives[-1] if archives else None,
    }


@app.post("/api/chesscom/{username}/import")
async def import_chesscom_games(
    username: str,
    months: int | None = Query(default=12, ge=1, le=120),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        profile, archives = await fetch_player_summary(username)
    except ChessComNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Chess.com username not found") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Failed to reach Chess.com API") from exc

    selected_archives = archives[-months:] if months is not None else archives

    player = await upsert_player(db, username, profile)
    import_job = await create_import_job(db, player.id, len(selected_archives))
    await db.commit()

    try:
        stats = await ingest_archives(db, username, player, import_job, selected_archives)
        import_job.status = "completed"
        import_job.completed_at = datetime.now(timezone.utc)
        await db.commit()
    except Exception as exc:
        await db.rollback()
        failed_job = await db.get(ImportJob, import_job.id)
        if failed_job is not None:
            failed_job.status = "failed"
            failed_job.error = str(exc)
            failed_job.completed_at = datetime.now(timezone.utc)
            await db.commit()
        raise HTTPException(status_code=500, detail="Import failed") from exc

    return {
        "import_id": import_job.id,
        "username": player.chesscom_username,
        "archive_count": stats.archive_count,
        "processed_archives": stats.processed_archives,
        "inserted_games": stats.inserted_games,
        "updated_games": stats.updated_games,
        "status": "completed",
    }


@app.get("/api/imports/{import_id}")
async def get_import_status(import_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    result = await db.execute(select(ImportJob).where(ImportJob.id == import_id))
    job = result.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail="Import not found")

    return {
        "id": job.id,
        "player_id": job.player_id,
        "status": job.status,
        "archive_count": job.archive_count,
        "processed_archives": job.processed_archives,
        "inserted_games": job.inserted_games,
        "updated_games": job.updated_games,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "error": job.error,
    }