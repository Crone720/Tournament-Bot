from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.constants import (
    DEFAULT_ACCENT_COLOR,
    BracketType,
    MatchFormat,
    SeedingMode,
    TournamentStatus,
    TournamentType,
)
from database.base import Base, TimestampMixin


class Tournament(TimestampMixin, Base):


    __tablename__ = "tournaments"
    __table_args__ = (
        Index("ix_tournaments_guild_created", "guild_id", "created_at"),
        Index("ix_tournaments_guild_status", "guild_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    public_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    guild_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("guilds.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    author_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    author_name: Mapped[str] = mapped_column(String(128), nullable=False)

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    rules: Mapped[str] = mapped_column(Text, nullable=False)
    prize_pool: Mapped[str] = mapped_column(Text, nullable=False)

    top_image_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    bottom_image_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    embed_color: Mapped[int] = mapped_column(Integer, default=DEFAULT_ACCENT_COLOR, nullable=False)

    tournament_type: Mapped[TournamentType] = mapped_column(
        Enum(TournamentType, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    team_size: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    substitutes_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    match_format: Mapped[MatchFormat] = mapped_column(
        Enum(MatchFormat, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    bracket_type: Mapped[BracketType] = mapped_column(
        Enum(BracketType, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    status: Mapped[TournamentStatus] = mapped_column(
        Enum(TournamentStatus, values_callable=lambda x: [e.value for e in x]),
        default=TournamentStatus.DRAFT,
        nullable=False,
        index=True,
    )

    registration_end_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    published_channel_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    published_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    guild: Mapped[Guild] = relationship(back_populates="tournaments")
    settings: Mapped[TournamentSettings] = relationship(
        back_populates="tournament",
        uselist=False,
        cascade="all, delete-orphan",
    )
    teams: Mapped[list[Team]] = relationship(
        back_populates="tournament",
        cascade="all, delete-orphan",
    )
    registrations: Mapped[list[Registration]] = relationship(
        back_populates="tournament",
        cascade="all, delete-orphan",
    )
    participants: Mapped[list[TournamentParticipant]] = relationship(
        back_populates="tournament",
        cascade="all, delete-orphan",
    )
    brackets: Mapped[list[Bracket]] = relationship(
        back_populates="tournament",
        cascade="all, delete-orphan",
    )
    matches: Mapped[list[Match]] = relationship(
        back_populates="tournament",
        cascade="all, delete-orphan",
    )


class TournamentSettings(TimestampMixin, Base):


    __tablename__ = "tournament_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    max_registrations: Mapped[int | None] = mapped_column(Integer, nullable=True)
    seeding_mode: Mapped[SeedingMode] = mapped_column(
        Enum(SeedingMode, values_callable=lambda x: [e.value for e in x]),
        default=SeedingMode.RANDOM,
        nullable=False,
    )
    group_count: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    playoff_advancers_per_group: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    winners_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    allow_team_leave: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    invitation_expire_hours: Mapped[int] = mapped_column(Integer, default=24, nullable=False)
    auto_accept_registrations: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    google_spreadsheet_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    extra_config: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    tournament: Mapped[Tournament] = relationship(back_populates="settings")


from database.models.bracket import Bracket, Match
from database.models.guild import Guild
from database.models.participant import (
    Registration,
    Team,
    TournamentParticipant,
)
