from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Player(Base):
    __tablename__ = "players"

    id: Mapped[int] = mapped_column(primary_key=True)
    chesscom_username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    chesscom_player_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    profile_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    country: Mapped[str | None] = mapped_column(String(255), nullable=True)
    followers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    joined_at_unix: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_online_unix: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    imports: Mapped[list["ImportJob"]] = relationship(back_populates="player", cascade="all, delete-orphan")
    games: Mapped[list["Game"]] = relationship(back_populates="player", cascade="all, delete-orphan")


class ImportJob(Base):
    __tablename__ = "import_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    archive_count: Mapped[int] = mapped_column(Integer, default=0)
    processed_archives: Mapped[int] = mapped_column(Integer, default=0)
    inserted_games: Mapped[int] = mapped_column(Integer, default=0)
    updated_games: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    player: Mapped[Player] = relationship(back_populates="imports")


class Game(Base):
    __tablename__ = "games"
    __table_args__ = (
        UniqueConstraint("chesscom_url", name="uq_games_chesscom_url"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), index=True)
    chesscom_url: Mapped[str] = mapped_column(String(255), index=True)
    pgn: Mapped[str | None] = mapped_column(Text, nullable=True)
    played_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    time_class: Mapped[str | None] = mapped_column(String(32), nullable=True)
    time_control: Mapped[str | None] = mapped_column(String(32), nullable=True)
    rules: Mapped[str | None] = mapped_column(String(32), nullable=True)
    rated: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    eco: Mapped[str | None] = mapped_column(String(255), nullable=True)
    initial_fen: Mapped[str | None] = mapped_column(Text, nullable=True)
    player_color: Mapped[str | None] = mapped_column(String(8), nullable=True)
    player_result: Mapped[str | None] = mapped_column(String(32), nullable=True)
    player_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    opponent_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    opponent_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    parse_status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    parse_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    player: Mapped[Player] = relationship(back_populates="games")
    moves: Mapped[list["Move"]] = relationship(back_populates="game", cascade="all, delete-orphan")


class Move(Base):
    __tablename__ = "moves"
    __table_args__ = (
        UniqueConstraint("game_id", "ply", name="uq_moves_game_ply"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    ply: Mapped[int] = mapped_column(Integer, index=True)
    move_number: Mapped[int] = mapped_column(Integer, index=True)
    turn: Mapped[str] = mapped_column(String(5))
    san: Mapped[str] = mapped_column(String(32))
    uci: Mapped[str] = mapped_column(String(16))
    fen_before: Mapped[str] = mapped_column(Text)
    fen_after: Mapped[str] = mapped_column(Text)
    clock_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    phase: Mapped[str] = mapped_column(String(16), index=True)
    analysis_status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    analysis_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    game: Mapped[Game] = relationship(back_populates="moves")
    engine_analysis: Mapped["EngineAnalysis | None"] = relationship(
        back_populates="move",
        cascade="all, delete-orphan",
        uselist=False,
    )


class EngineAnalysis(Base):
    __tablename__ = "engine_analysis"

    id: Mapped[int] = mapped_column(primary_key=True)
    move_id: Mapped[int] = mapped_column(ForeignKey("moves.id", ondelete="CASCADE"), unique=True, index=True)
    best_uci: Mapped[str | None] = mapped_column(String(16), nullable=True)
    played_uci: Mapped[str] = mapped_column(String(16))
    eval_before_cp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    eval_after_cp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    centipawn_loss: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    classification: Mapped[str] = mapped_column(String(16), index=True)
    depth: Mapped[int] = mapped_column(Integer)
    analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    move: Mapped[Move] = relationship(back_populates="engine_analysis")
