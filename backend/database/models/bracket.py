from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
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

from core.constants import BracketSection, BracketType, MatchStatus
from database.base import Base, TimestampMixin


class Bracket(TimestampMixin, Base):


    __tablename__ = "brackets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    bracket_type: Mapped[BracketType] = mapped_column(
        Enum(BracketType, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    winner_participant_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("tournament_participants.id", ondelete="SET NULL"),
        nullable=True,
    )
    runner_up_participant_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("tournament_participants.id", ondelete="SET NULL"),
        nullable=True,
    )

    tournament: Mapped[Tournament] = relationship(back_populates="brackets")
    rounds: Mapped[list[BracketRound]] = relationship(
        back_populates="bracket",
        cascade="all, delete-orphan",
        order_by="(BracketRound.section, BracketRound.round_number)",
    )
    bracket_matches: Mapped[list[BracketMatch]] = relationship(
        back_populates="bracket",
        cascade="all, delete-orphan",
    )


class BracketRound(TimestampMixin, Base):


    __tablename__ = "bracket_rounds"
    __table_args__ = (Index("ix_bracket_rounds_bracket_sec", "bracket_id", "section"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bracket_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("brackets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    section: Mapped[BracketSection] = mapped_column(
        Enum(BracketSection, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    group_label: Mapped[str | None] = mapped_column(String(16), nullable=True)

    bracket: Mapped[Bracket] = relationship(back_populates="rounds")
    bracket_matches: Mapped[list[BracketMatch]] = relationship(
        back_populates="bracket_round",
        cascade="all, delete-orphan",
        order_by="BracketMatch.position",
    )


class Match(TimestampMixin, Base):


    __tablename__ = "matches"
    __table_args__ = (
        Index("ix_matches_tournament_status", "tournament_id", "status"),
        Index("ix_matches_tournament_round", "tournament_id", "round_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    match_number: Mapped[int] = mapped_column(Integer, nullable=False)
    section: Mapped[BracketSection] = mapped_column(
        Enum(BracketSection, values_callable=lambda x: [e.value for e in x]),
        default=BracketSection.WINNERS,
        nullable=False,
    )
    group_label: Mapped[str | None] = mapped_column(String(16), nullable=True)

    participant1_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("tournament_participants.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    participant2_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("tournament_participants.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    winner_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("tournament_participants.id", ondelete="SET NULL"),
        nullable=True,
    )
    loser_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("tournament_participants.id", ondelete="SET NULL"),
        nullable=True,
    )

    score_p1: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score_p2: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_bye: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    status: Mapped[MatchStatus] = mapped_column(
        Enum(MatchStatus, values_callable=lambda x: [e.value for e in x]),
        default=MatchStatus.SCHEDULED,
        nullable=False,
        index=True,
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    tournament: Mapped[Tournament] = relationship(back_populates="matches")
    participant1: Mapped[TournamentParticipant | None] = relationship(
        foreign_keys=[participant1_id]
    )
    participant2: Mapped[TournamentParticipant | None] = relationship(
        foreign_keys=[participant2_id]
    )
    winner: Mapped[TournamentParticipant | None] = relationship(foreign_keys=[winner_id])
    bracket_match: Mapped[BracketMatch | None] = relationship(
        back_populates="match",
        foreign_keys="[BracketMatch.match_id]",
        uselist=False,
        cascade="all, delete-orphan",
    )
    results: Mapped[list[MatchResult]] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        order_by="MatchResult.created_at",
    )


class BracketMatch(TimestampMixin, Base):


    __tablename__ = "bracket_matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bracket_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("brackets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    round_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("bracket_rounds.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    match_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("matches.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    next_winner_match_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("matches.id", ondelete="SET NULL"),
        nullable=True,
    )
    next_winner_slot: Mapped[int | None] = mapped_column(Integer, nullable=True)

    next_loser_match_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("matches.id", ondelete="SET NULL"),
        nullable=True,
    )
    next_loser_slot: Mapped[int | None] = mapped_column(Integer, nullable=True)

    bracket: Mapped[Bracket] = relationship(back_populates="bracket_matches")
    bracket_round: Mapped[BracketRound] = relationship(back_populates="bracket_matches")
    match: Mapped[Match] = relationship(back_populates="bracket_match", foreign_keys=[match_id])


class MatchResult(TimestampMixin, Base):


    __tablename__ = "match_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reported_by_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    confirmed_by_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    winner_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("tournament_participants.id", ondelete="SET NULL"),
        nullable=True,
    )
    score_p1: Mapped[int] = mapped_column(Integer, nullable=False)
    score_p2: Mapped[int] = mapped_column(Integer, nullable=False)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    match: Mapped[Match] = relationship(back_populates="results")


from database.models.participant import TournamentParticipant
from database.models.tournament import Tournament
