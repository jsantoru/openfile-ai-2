import io
import re
from dataclasses import dataclass
from datetime import datetime, timezone

import chess
import chess.pgn
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Game, Move, Player

CLOCK_RE = re.compile(r"\[%clk\s+([0-9]+:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?)\]")


class PlayerNotFoundError(Exception):
    pass


@dataclass
class ParseStats:
    total_games: int
    parsed_games: int = 0
    failed_games: int = 0
    total_moves: int = 0


def _clock_to_ms(value: str) -> int | None:
    try:
        parts = value.split(":")
        if len(parts) != 3:
            return None

        hours = int(parts[0])
        minutes = int(parts[1])
        seconds = float(parts[2])
        return int((hours * 3600 + minutes * 60 + seconds) * 1000)
    except Exception:
        return None


def _extract_clock_ms(comment: str) -> int | None:
    if not comment:
        return None

    match = CLOCK_RE.search(comment)
    if match is None:
        return None

    return _clock_to_ms(match.group(1))


def _infer_phase(board: chess.Board, ply: int) -> str:
    if ply <= 20:
        return "opening"

    major_minor_pieces = len(board.pieces(chess.QUEEN, chess.WHITE))
    major_minor_pieces += len(board.pieces(chess.QUEEN, chess.BLACK))
    major_minor_pieces += len(board.pieces(chess.ROOK, chess.WHITE))
    major_minor_pieces += len(board.pieces(chess.ROOK, chess.BLACK))
    major_minor_pieces += len(board.pieces(chess.BISHOP, chess.WHITE))
    major_minor_pieces += len(board.pieces(chess.BISHOP, chess.BLACK))
    major_minor_pieces += len(board.pieces(chess.KNIGHT, chess.WHITE))
    major_minor_pieces += len(board.pieces(chess.KNIGHT, chess.BLACK))

    if major_minor_pieces <= 6 or ply > 60:
        return "endgame"

    return "middlegame"


async def parse_games_for_player(
    db: AsyncSession,
    username: str,
    limit: int,
    force_reparse: bool,
) -> ParseStats:
    normalized = username.lower()
    player_result = await db.execute(select(Player).where(Player.chesscom_username == normalized))
    player = player_result.scalar_one_or_none()
    if player is None:
        raise PlayerNotFoundError

    query = select(Game).where(Game.player_id == player.id)
    if not force_reparse:
        query = query.where(Game.parse_status != "completed")

    query = query.order_by(Game.played_at.desc().nullslast(), Game.id.desc()).limit(limit)
    game_result = await db.execute(query)
    games = list(game_result.scalars().all())

    stats = ParseStats(total_games=len(games))

    for game in games:
        try:
            if not game.pgn:
                raise ValueError("Missing PGN")

            parsed_game = chess.pgn.read_game(io.StringIO(game.pgn))
            if parsed_game is None:
                raise ValueError("Unable to parse PGN")

            await db.execute(delete(Move).where(Move.game_id == game.id))

            board = parsed_game.board()
            node = parsed_game
            ply = 0

            while node.variations:
                next_node = node.variations[0]
                move = next_node.move
                fen_before = board.fen()
                san = board.san(move)
                uci = move.uci()

                board.push(move)
                ply += 1
                fen_after = board.fen()

                db.add(
                    Move(
                        game_id=game.id,
                        ply=ply,
                        move_number=(ply + 1) // 2,
                        turn="white" if ply % 2 == 1 else "black",
                        san=san,
                        uci=uci,
                        fen_before=fen_before,
                        fen_after=fen_after,
                        clock_ms=_extract_clock_ms(next_node.comment),
                        phase=_infer_phase(board, ply),
                    )
                )

                node = next_node

            game.parse_status = "completed"
            game.parse_error = None
            game.parsed_at = datetime.now(timezone.utc)
            stats.parsed_games += 1
            stats.total_moves += ply
        except Exception as exc:
            game.parse_status = "failed"
            game.parse_error = str(exc)
            game.parsed_at = datetime.now(timezone.utc)
            stats.failed_games += 1

        await db.flush()

    await db.commit()
    return stats