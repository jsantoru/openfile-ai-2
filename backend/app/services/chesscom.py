from dataclasses import dataclass
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Game, ImportJob, Player


class ChessComNotFoundError(Exception):
    pass


@dataclass
class ImportStats:
    archive_count: int
    processed_archives: int = 0
    inserted_games: int = 0
    updated_games: int = 0


def _extract_game_payload(game: dict, username: str) -> dict:
    normalized_username = username.lower()
    white = game.get("white", {})
    black = game.get("black", {})

    white_name = (white.get("username") or "").lower()
    black_name = (black.get("username") or "").lower()

    player_color = None
    player_result = None
    player_rating = None
    opponent_username = None
    opponent_rating = None

    if white_name == normalized_username:
        player_color = "white"
        player_result = white.get("result")
        player_rating = white.get("rating")
        opponent_username = black.get("username")
        opponent_rating = black.get("rating")
    elif black_name == normalized_username:
        player_color = "black"
        player_result = black.get("result")
        player_rating = black.get("rating")
        opponent_username = white.get("username")
        opponent_rating = white.get("rating")

    end_time = game.get("end_time")
    played_at = datetime.fromtimestamp(end_time, tz=timezone.utc) if end_time else None

    return {
        "chesscom_url": game.get("url"),
        "pgn": game.get("pgn"),
        "played_at": played_at,
        "time_class": game.get("time_class"),
        "time_control": game.get("time_control"),
        "rules": game.get("rules"),
        "rated": game.get("rated"),
        "eco": game.get("eco"),
        "initial_fen": game.get("fen"),
        "player_color": player_color,
        "player_result": player_result,
        "player_rating": player_rating,
        "opponent_username": opponent_username,
        "opponent_rating": opponent_rating,
        "parse_status": "pending",
        "parse_error": None,
        "parsed_at": None,
    }


async def fetch_player_summary(username: str) -> tuple[dict, list[str]]:
    profile_url = f"https://api.chess.com/pub/player/{username}"
    archives_url = f"https://api.chess.com/pub/player/{username}/games/archives"

    async with httpx.AsyncClient(timeout=20) as client:
        profile_response = await client.get(profile_url)
        if profile_response.status_code == 404:
            raise ChessComNotFoundError
        profile_response.raise_for_status()

        archives_response = await client.get(archives_url)
        archives_response.raise_for_status()

    profile = profile_response.json()
    archives = archives_response.json().get("archives", [])
    return profile, archives


async def upsert_player(db: AsyncSession, username: str, profile: dict) -> Player:
    normalized = username.lower()
    result = await db.execute(select(Player).where(Player.chesscom_username == normalized))
    player = result.scalar_one_or_none()

    if not player:
        player = Player(chesscom_username=normalized)
        db.add(player)

    player.chesscom_player_id = profile.get("player_id")
    player.profile_url = profile.get("url")
    player.country = profile.get("country")
    player.followers = profile.get("followers")
    player.joined_at_unix = profile.get("joined")
    player.last_online_unix = profile.get("last_online")

    await db.flush()
    return player


async def create_import_job(db: AsyncSession, player_id: int, archive_count: int) -> ImportJob:
    job = ImportJob(
        player_id=player_id,
        status="running",
        archive_count=archive_count,
    )
    db.add(job)
    await db.flush()
    return job


async def ingest_archives(
    db: AsyncSession,
    username: str,
    player: Player,
    import_job: ImportJob,
    archives: list[str],
) -> ImportStats:
    stats = ImportStats(archive_count=len(archives))

    async with httpx.AsyncClient(timeout=30) as client:
        for archive_url in archives:
            monthly_response = await client.get(archive_url)
            monthly_response.raise_for_status()
            games = monthly_response.json().get("games", [])

            for game in games:
                chesscom_url = game.get("url")
                if not chesscom_url:
                    continue

                existing_result = await db.execute(select(Game).where(Game.chesscom_url == chesscom_url))
                existing_game = existing_result.scalar_one_or_none()

                payload = _extract_game_payload(game, username)
                if existing_game is None:
                    db.add(Game(player_id=player.id, **payload))
                    stats.inserted_games += 1
                else:
                    for key, value in payload.items():
                        setattr(existing_game, key, value)
                    existing_game.player_id = player.id
                    stats.updated_games += 1

            stats.processed_archives += 1
            import_job.processed_archives = stats.processed_archives
            import_job.inserted_games = stats.inserted_games
            import_job.updated_games = stats.updated_games
            await db.flush()

    return stats