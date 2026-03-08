from dataclasses import dataclass
from datetime import datetime, timezone

import chess
import chess.engine
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import EngineAnalysis, Game, Move, Player


class AnalysisError(Exception):
    pass


class AnalysisPlayerNotFoundError(Exception):
    pass


@dataclass
class AnalysisStats:
    total_moves: int
    analyzed_moves: int = 0
    failed_moves: int = 0
    skipped_moves: int = 0


def _classification(cpl: int | None) -> str:
    if cpl is None:
        return "unknown"
    if cpl >= 200:
        return "blunder"
    if cpl >= 100:
        return "mistake"
    if cpl >= 50:
        return "inaccuracy"
    return "good"


def _score_cp(info: dict, pov_color: bool) -> int | None:
    score = info.get("score")
    if score is None:
        return None

    try:
        return score.pov(pov_color).score(mate_score=100000)
    except Exception:
        return None


async def analyze_player_moves(
    db: AsyncSession,
    username: str,
    limit_games: int,
    force_reanalyze: bool,
    depth: int | None,
) -> AnalysisStats:
    normalized = username.lower()
    player_result = await db.execute(select(Player).where(Player.chesscom_username == normalized))
    player = player_result.scalar_one_or_none()
    if player is None:
        raise AnalysisPlayerNotFoundError

    query = select(Game).where(Game.player_id == player.id, Game.parse_status == "completed")
    query = query.order_by(Game.played_at.desc().nullslast(), Game.id.desc()).limit(limit_games)
    games_result = await db.execute(query)
    games = list(games_result.scalars().all())

    move_ids: list[int] = []
    for game in games:
        moves_result = await db.execute(select(Move.id).where(Move.game_id == game.id).order_by(Move.ply))
        move_ids.extend(moves_result.scalars().all())

    if not move_ids:
        return AnalysisStats(total_moves=0)

    stats = AnalysisStats(total_moves=len(move_ids))
    depth_to_use = depth or settings.stockfish_depth

    try:
        _, engine = await chess.engine.popen_uci(settings.stockfish_path)
    except Exception as exc:
        raise AnalysisError(f"Unable to start Stockfish at {settings.stockfish_path}: {exc}") from exc

    try:
        for move_id in move_ids:
            move = await db.get(Move, move_id)
            if move is None:
                stats.skipped_moves += 1
                continue

            if move.analysis_status == "completed" and not force_reanalyze:
                stats.skipped_moves += 1
                continue

            try:
                board_before = chess.Board(move.fen_before)
                board_after = chess.Board(move.fen_after)

                mover_color = chess.WHITE if move.turn == "white" else chess.BLACK
                before_info = await engine.analyse(board_before, chess.engine.Limit(depth=depth_to_use))
                after_info = await engine.analyse(board_after, chess.engine.Limit(depth=depth_to_use))

                best_move = None
                pv = before_info.get("pv")
                if pv:
                    best_move = pv[0].uci()

                eval_before_cp = _score_cp(before_info, mover_color)
                eval_after_cp = _score_cp(after_info, mover_color)
                cpl = None
                if eval_before_cp is not None and eval_after_cp is not None:
                    cpl = max(0, eval_before_cp - eval_after_cp)

                classification = _classification(cpl)

                existing_result = await db.execute(select(EngineAnalysis).where(EngineAnalysis.move_id == move.id))
                record = existing_result.scalar_one_or_none()
                if record is None:
                    record = EngineAnalysis(
                        move_id=move.id,
                        best_uci=best_move,
                        played_uci=move.uci,
                        eval_before_cp=eval_before_cp,
                        eval_after_cp=eval_after_cp,
                        centipawn_loss=cpl,
                        classification=classification,
                        depth=depth_to_use,
                        analyzed_at=datetime.now(timezone.utc),
                    )
                    db.add(record)
                else:
                    record.best_uci = best_move
                    record.played_uci = move.uci
                    record.eval_before_cp = eval_before_cp
                    record.eval_after_cp = eval_after_cp
                    record.centipawn_loss = cpl
                    record.classification = classification
                    record.depth = depth_to_use
                    record.analyzed_at = datetime.now(timezone.utc)

                move.analysis_status = "completed"
                move.analysis_error = None
                move.analyzed_at = datetime.now(timezone.utc)
                stats.analyzed_moves += 1
            except Exception as exc:
                move.analysis_status = "failed"
                move.analysis_error = str(exc)
                move.analyzed_at = datetime.now(timezone.utc)
                stats.failed_moves += 1

            await db.flush()

        await db.commit()
    finally:
        await engine.quit()

    return stats