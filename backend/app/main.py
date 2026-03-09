from datetime import datetime, timezone
import logging
import time

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import case, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import check_db_connection, get_db, init_db
from app.models import EngineAnalysis, Game, ImportJob, Move, Player
from app.services.analyzer import AnalysisError, AnalysisPlayerNotFoundError, analyze_player_moves
from app.services.chesscom import (
    ChessComNotFoundError,
    create_import_job,
    fetch_player_summary,
    ingest_archives,
    upsert_player,
)
from app.services.parser import PlayerNotFoundError, parse_games_for_player

logger = logging.getLogger("uvicorn.error")

app = FastAPI(title="Chess Gap Analyzer API", version="0.4.0")

origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.monotonic()
    logger.info("HTTP start %s %s", request.method, request.url.path)
    response = await call_next(request)
    elapsed_ms = int((time.monotonic() - start) * 1000)
    logger.info(
        "HTTP end %s %s -> %s (%d ms)",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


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


@app.get("/api/players/{username}/snapshot")
async def player_snapshot(username: str, db: AsyncSession = Depends(get_db)) -> dict:
    normalized = username.lower()
    player_result = await db.execute(select(Player).where(Player.chesscom_username == normalized))
    player = player_result.scalar_one_or_none()
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found in database")

    game_count_result = await db.execute(select(func.count(Game.id)).where(Game.player_id == player.id))
    game_count = game_count_result.scalar_one() or 0

    latest_game_result = await db.execute(
        select(Game.played_at).where(Game.player_id == player.id).order_by(desc(Game.played_at)).limit(1)
    )
    latest_game_played_at = latest_game_result.scalar_one_or_none()

    last_import_result = await db.execute(
        select(ImportJob).where(ImportJob.player_id == player.id).order_by(desc(ImportJob.id)).limit(1)
    )
    last_import = last_import_result.scalar_one_or_none()

    parse_counts_result = await db.execute(
        select(Game.parse_status, func.count(Game.id)).where(Game.player_id == player.id).group_by(Game.parse_status)
    )
    parse_counts = {status or "unknown": count for status, count in parse_counts_result.all()}

    total_moves_result = await db.execute(
        select(func.count(Move.id)).join(Game, Move.game_id == Game.id).where(Game.player_id == player.id)
    )
    total_moves = total_moves_result.scalar_one() or 0

    analysis_counts_result = await db.execute(
        select(Move.analysis_status, func.count(Move.id))
        .join(Game, Move.game_id == Game.id)
        .where(Game.player_id == player.id)
        .group_by(Move.analysis_status)
    )
    analysis_counts = {status or "unknown": count for status, count in analysis_counts_result.all()}

    classification_result = await db.execute(
        select(EngineAnalysis.classification, func.count(EngineAnalysis.id))
        .join(Move, EngineAnalysis.move_id == Move.id)
        .join(Game, Move.game_id == Game.id)
        .where(Game.player_id == player.id)
        .group_by(EngineAnalysis.classification)
    )
    classification_counts = {name: count for name, count in classification_result.all()}

    avg_cpl_result = await db.execute(
        select(func.avg(EngineAnalysis.centipawn_loss))
        .join(Move, EngineAnalysis.move_id == Move.id)
        .join(Game, Move.game_id == Game.id)
        .where(Game.player_id == player.id)
    )
    avg_cpl = avg_cpl_result.scalar_one()

    return {
        "summary": {
            "username": player.chesscom_username,
            "url": player.profile_url,
            "followers": player.followers,
            "country": player.country,
            "joined": player.joined_at_unix,
            "last_online": player.last_online_unix,
            "archive_count": game_count,
            "latest_archive": latest_game_played_at.isoformat() if latest_game_played_at else None,
        },
        "import_result": {
            "import_id": last_import.id,
            "archive_count": last_import.archive_count,
            "processed_archives": last_import.processed_archives,
            "inserted_games": last_import.inserted_games,
            "updated_games": last_import.updated_games,
            "status": last_import.status,
        }
        if last_import
        else None,
        "parse_result": {
            "total_games": sum(parse_counts.values()),
            "parsed_games": parse_counts.get("completed", 0),
            "failed_games": parse_counts.get("failed", 0),
            "total_moves": total_moves,
        },
        "parse_summary": {
            "username": player.chesscom_username,
            "parse_counts": parse_counts,
            "total_moves": total_moves,
        },
        "analysis_result": {
            "total_moves": total_moves,
            "analyzed_moves": analysis_counts.get("completed", 0),
            "failed_moves": analysis_counts.get("failed", 0),
            "skipped_moves": analysis_counts.get("skipped", 0),
            "depth": settings.stockfish_depth,
        },
        "analysis_summary": {
            "username": player.chesscom_username,
            "analysis_counts": analysis_counts,
            "classification_counts": classification_counts,
            "average_centipawn_loss": float(avg_cpl) if avg_cpl is not None else None,
        },
    }


@app.post("/api/players/{username}/parse")
async def parse_player_games(
    username: str,
    limit: int = Query(default=250, ge=1, le=5000),
    force_reparse: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        stats = await parse_games_for_player(db, username, limit, force_reparse)
    except PlayerNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Player not found. Import games first.") from exc

    return {
        "username": username.lower(),
        "total_games": stats.total_games,
        "parsed_games": stats.parsed_games,
        "failed_games": stats.failed_games,
        "total_moves": stats.total_moves,
    }


@app.get("/api/players/{username}/parse-summary")
async def parse_summary(username: str, db: AsyncSession = Depends(get_db)) -> dict:
    normalized = username.lower()
    player_result = await db.execute(select(Player).where(Player.chesscom_username == normalized))
    player = player_result.scalar_one_or_none()
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found. Import games first.")

    games_result = await db.execute(
        select(Game.parse_status, func.count(Game.id)).where(Game.player_id == player.id).group_by(Game.parse_status)
    )
    parse_counts = {status or "unknown": count for status, count in games_result.all()}

    move_result = await db.execute(
        select(func.count(Move.id)).join(Game, Move.game_id == Game.id).where(Game.player_id == player.id)
    )
    total_moves = move_result.scalar_one() or 0

    return {
        "username": normalized,
        "parse_counts": parse_counts,
        "total_moves": total_moves,
    }


@app.post("/api/players/{username}/analyze")
async def analyze_player(
    username: str,
    limit_games: int = Query(default=50, ge=1, le=1000),
    force_reanalyze: bool = Query(default=False),
    depth: int | None = Query(default=None, ge=8, le=24),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        stats = await analyze_player_moves(db, username, limit_games, force_reanalyze, depth)
    except AnalysisPlayerNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Player not found. Import and parse games first.") from exc
    except AnalysisError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "username": username.lower(),
        "total_moves": stats.total_moves,
        "analyzed_moves": stats.analyzed_moves,
        "failed_moves": stats.failed_moves,
        "skipped_moves": stats.skipped_moves,
        "depth": depth or settings.stockfish_depth,
    }


@app.get("/api/players/{username}/analysis-summary")
async def analysis_summary(username: str, db: AsyncSession = Depends(get_db)) -> dict:
    normalized = username.lower()
    player_result = await db.execute(select(Player).where(Player.chesscom_username == normalized))
    player = player_result.scalar_one_or_none()
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found. Import and parse games first.")

    status_result = await db.execute(
        select(Move.analysis_status, func.count(Move.id))
        .join(Game, Move.game_id == Game.id)
        .where(Game.player_id == player.id)
        .group_by(Move.analysis_status)
    )
    analysis_counts = {status or "unknown": count for status, count in status_result.all()}

    class_result = await db.execute(
        select(EngineAnalysis.classification, func.count(EngineAnalysis.id))
        .join(Move, EngineAnalysis.move_id == Move.id)
        .join(Game, Move.game_id == Game.id)
        .where(Game.player_id == player.id)
        .group_by(EngineAnalysis.classification)
    )
    classification_counts = {name: count for name, count in class_result.all()}

    avg_cpl_result = await db.execute(
        select(func.avg(EngineAnalysis.centipawn_loss))
        .join(Move, EngineAnalysis.move_id == Move.id)
        .join(Game, Move.game_id == Game.id)
        .where(Game.player_id == player.id)
    )
    avg_cpl = avg_cpl_result.scalar_one()

    return {
        "username": normalized,
        "analysis_counts": analysis_counts,
        "classification_counts": classification_counts,
        "average_centipawn_loss": float(avg_cpl) if avg_cpl is not None else None,
    }
@app.get("/api/players/{username}/overview")
async def player_overview(username: str, db: AsyncSession = Depends(get_db)) -> dict:
    normalized = username.lower()
    player_result = await db.execute(select(Player).where(Player.chesscom_username == normalized))
    player = player_result.scalar_one_or_none()
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found. Import and parse games first.")

    games_count_result = await db.execute(select(func.count(Game.id)).where(Game.player_id == player.id))
    games_count = games_count_result.scalar_one() or 0

    analyzed_moves_result = await db.execute(
        select(func.count(EngineAnalysis.id))
        .join(Move, EngineAnalysis.move_id == Move.id)
        .join(Game, Move.game_id == Game.id)
        .where(Game.player_id == player.id)
    )
    analyzed_moves = analyzed_moves_result.scalar_one() or 0

    avg_cpl_result = await db.execute(
        select(func.avg(EngineAnalysis.centipawn_loss))
        .join(Move, EngineAnalysis.move_id == Move.id)
        .join(Game, Move.game_id == Game.id)
        .where(Game.player_id == player.id)
    )
    avg_cpl = avg_cpl_result.scalar_one()

    by_phase_result = await db.execute(
        select(Move.phase, func.count(EngineAnalysis.id), func.avg(EngineAnalysis.centipawn_loss))
        .join(EngineAnalysis, EngineAnalysis.move_id == Move.id)
        .join(Game, Move.game_id == Game.id)
        .where(Game.player_id == player.id)
        .group_by(Move.phase)
    )
    phase_stats = [
        {
            "phase": phase,
            "moves": count,
            "average_cpl": float(phase_avg) if phase_avg is not None else None,
        }
        for phase, count, phase_avg in by_phase_result.all()
    ]

    by_color_result = await db.execute(
        select(Game.player_color, func.count(Game.id))
        .where(Game.player_id == player.id)
        .group_by(Game.player_color)
    )
    color_counts = {color or "unknown": count for color, count in by_color_result.all()}

    class_result = await db.execute(
        select(EngineAnalysis.classification, func.count(EngineAnalysis.id))
        .join(Move, EngineAnalysis.move_id == Move.id)
        .join(Game, Move.game_id == Game.id)
        .where(Game.player_id == player.id)
        .group_by(EngineAnalysis.classification)
    )
    classification_counts = {name: count for name, count in class_result.all()}

    return {
        "username": normalized,
        "games": games_count,
        "analyzed_moves": analyzed_moves,
        "average_cpl": float(avg_cpl) if avg_cpl is not None else None,
        "color_counts": color_counts,
        "classification_counts": classification_counts,
        "phase_stats": phase_stats,
    }


@app.get("/api/players/{username}/openings")
async def player_openings(
    username: str,
    min_games: int = Query(default=5, ge=1, le=200),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> dict:
    normalized = username.lower()
    player_result = await db.execute(select(Player).where(Player.chesscom_username == normalized))
    player = player_result.scalar_one_or_none()
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found. Import and parse games first.")

    opening_result = await db.execute(
        select(
            Game.eco,
            Game.player_color,
            func.count(func.distinct(Game.id)).label("games"),
            func.avg(EngineAnalysis.centipawn_loss).label("avg_cpl"),
            func.sum(case((EngineAnalysis.classification == "blunder", 1), else_=0)).label("blunders"),
        )
        .join(Move, Move.game_id == Game.id)
        .join(EngineAnalysis, EngineAnalysis.move_id == Move.id)
        .where(Game.player_id == player.id)
        .group_by(Game.eco, Game.player_color)
        .having(func.count(func.distinct(Game.id)) >= min_games)
        .order_by(desc(func.avg(EngineAnalysis.centipawn_loss)))
        .limit(limit)
    )

    rows = []
    for eco, color, games, avg_cpl, blunders in opening_result.all():
        rows.append(
            {
                "eco": eco or "Unknown",
                "color": color or "unknown",
                "games": games,
                "average_cpl": float(avg_cpl) if avg_cpl is not None else None,
                "blunders": int(blunders or 0),
            }
        )

    return {
        "username": normalized,
        "min_games": min_games,
        "openings": rows,
    }


@app.get("/api/players/{username}/trends")
async def player_trends(
    username: str,
    limit_games: int = Query(default=100, ge=10, le=500),
    db: AsyncSession = Depends(get_db),
) -> dict:
    normalized = username.lower()
    player_result = await db.execute(select(Player).where(Player.chesscom_username == normalized))
    player = player_result.scalar_one_or_none()
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found. Import and parse games first.")

    games_result = await db.execute(
        select(Game.id, Game.played_at, Game.time_class, Game.player_result, Game.eco)
        .where(Game.player_id == player.id)
        .order_by(desc(Game.played_at).nullslast(), desc(Game.id))
        .limit(limit_games)
    )
    games = games_result.all()

    trend_rows = []
    for game_id, played_at, time_class, player_result_value, eco in reversed(games):
        metrics_result = await db.execute(
            select(
                func.count(EngineAnalysis.id),
                func.avg(EngineAnalysis.centipawn_loss),
                func.sum(case((EngineAnalysis.classification == "blunder", 1), else_=0)),
            )
            .join(Move, EngineAnalysis.move_id == Move.id)
            .where(Move.game_id == game_id)
        )
        analyzed_moves, avg_cpl, blunders = metrics_result.one()
        trend_rows.append(
            {
                "game_id": game_id,
                "played_at": played_at.isoformat() if played_at else None,
                "time_class": time_class,
                "result": player_result_value,
                "eco": eco,
                "analyzed_moves": int(analyzed_moves or 0),
                "average_cpl": float(avg_cpl) if avg_cpl is not None else None,
                "blunders": int(blunders or 0),
            }
        )

    return {
        "username": normalized,
        "games": trend_rows,
    }


@app.get("/api/players/{username}/blunders")
async def player_blunders(
    username: str,
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> dict:
    normalized = username.lower()
    player_result = await db.execute(select(Player).where(Player.chesscom_username == normalized))
    player = player_result.scalar_one_or_none()
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found. Import and parse games first.")

    blunder_result = await db.execute(
        select(
            Game.id,
            Game.played_at,
            Game.eco,
            Move.ply,
            Move.san,
            Move.phase,
            EngineAnalysis.centipawn_loss,
            EngineAnalysis.best_uci,
            EngineAnalysis.played_uci,
        )
        .join(Move, Move.game_id == Game.id)
        .join(EngineAnalysis, EngineAnalysis.move_id == Move.id)
        .where(Game.player_id == player.id, EngineAnalysis.classification == "blunder")
        .order_by(desc(Game.played_at).nullslast(), desc(Move.ply))
        .limit(limit)
    )

    blunders = [
        {
            "game_id": game_id,
            "played_at": played_at.isoformat() if played_at else None,
            "eco": eco,
            "ply": ply,
            "san": san,
            "phase": phase,
            "centipawn_loss": cpl,
            "best_uci": best_uci,
            "played_uci": played_uci,
        }
        for game_id, played_at, eco, ply, san, phase, cpl, best_uci, played_uci in blunder_result.all()
    ]

    phase_result = await db.execute(
        select(Move.phase, func.count(EngineAnalysis.id))
        .join(EngineAnalysis, EngineAnalysis.move_id == Move.id)
        .join(Game, Move.game_id == Game.id)
        .where(Game.player_id == player.id, EngineAnalysis.classification == "blunder")
        .group_by(Move.phase)
        .order_by(desc(func.count(EngineAnalysis.id)))
    )
    blunders_by_phase = [{"phase": phase, "count": count} for phase, count in phase_result.all()]

    return {
        "username": normalized,
        "blunders_by_phase": blunders_by_phase,
        "recent_blunders": blunders,
    }
