from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.constants import InvitationStatus, RegistrationStatus
from database.base import Base, TimestampMixin


class Team(TimestampMixin, Base):


    __tablename__ = "teams"
    __table_args__ = (
        UniqueConstraint("tournament_id", "name", name="uq_teams_tournament_name"),
        Index("ix_teams_tournament_captain", "tournament_id", "captain_user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    captain_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    captain_username: Mapped[str] = mapped_column(String(128), nullable=False)
    max_members: Mapped[int] = mapped_column(Integer, nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    team_message_channel_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    team_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    tournament: Mapped[Tournament] = relationship(back_populates="teams")
    members: Mapped[list[TeamMember]] = relationship(
        back_populates="team",
        cascade="all, delete-orphan",
        order_by="TeamMember.id",
    )
    invitations: Mapped[list[TeamInvitation]] = relationship(
        back_populates="team",
        cascade="all, delete-orphan",
        order_by="TeamInvitation.id",
    )
    registration: Mapped[Registration | None] = relationship(
        back_populates="team",
        uselist=False,
    )


class TeamMember(TimestampMixin, Base):


    __tablename__ = "team_members"
    __table_args__ = (
        UniqueConstraint("team_id", "user_id", name="uq_team_members_team_user"),
        UniqueConstraint("tournament_id", "user_id", name="uq_team_members_tournament_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("teams.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tournament_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    username: Mapped[str] = mapped_column(String(128), nullable=False)
    is_captain: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_substitute: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    role_tag: Mapped[str | None] = mapped_column(String(64), nullable=True)
    member_status: Mapped[RegistrationStatus] = mapped_column(
        Enum(RegistrationStatus, values_callable=lambda x: [e.value for e in x]),
        default=RegistrationStatus.PENDING,
        nullable=False,
    )

    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    game_nick: Mapped[str] = mapped_column(String(128), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    rank_mmr: Mapped[str] = mapped_column(String(128), nullable=False)

    team: Mapped[Team] = relationship(back_populates="members")


class TeamInvitation(TimestampMixin, Base):


    __tablename__ = "team_invitations"
    __table_args__ = (
        Index("ix_team_invitations_invitee_status", "invitee_user_id", "status"),
        Index("ix_team_invitations_team_status", "team_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    team_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("teams.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    inviter_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    invitee_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    invitee_username: Mapped[str] = mapped_column(String(128), nullable=False)

    status: Mapped[InvitationStatus] = mapped_column(
        Enum(InvitationStatus, values_callable=lambda x: [e.value for e in x]),
        default=InvitationStatus.PENDING,
        nullable=False,
        index=True,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dm_channel_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    dm_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    team: Mapped[Team] = relationship(back_populates="invitations")


class Registration(TimestampMixin, Base):


    __tablename__ = "registrations"
    __table_args__ = (
        Index("ix_registrations_tournament_status", "tournament_id", "status"),
        Index("ix_registrations_tournament_user", "tournament_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    username: Mapped[str] = mapped_column(String(128), nullable=False)
    team_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("teams.id", ondelete="CASCADE"),
        unique=True,
        nullable=True,
        index=True,
    )

    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    game_nick: Mapped[str] = mapped_column(String(128), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    rank_mmr: Mapped[str] = mapped_column(String(128), nullable=False)
    agreed_to_rules: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    status: Mapped[RegistrationStatus] = mapped_column(
        Enum(RegistrationStatus, values_callable=lambda x: [e.value for e in x]),
        default=RegistrationStatus.PENDING,
        nullable=False,
        index=True,
    )
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    pending_fix_field: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pending_fix_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    tournament: Mapped[Tournament] = relationship(back_populates="registrations")
    team: Mapped[Team | None] = relationship(back_populates="registration")
    participant: Mapped[TournamentParticipant | None] = relationship(
        back_populates="registration",
        uselist=False,
        cascade="all, delete-orphan",
    )


class TournamentParticipant(TimestampMixin, Base):


    __tablename__ = "tournament_participants"
    __table_args__ = (
        UniqueConstraint("tournament_id", "registration_id", name="uq_participants_tourn_reg"),
        Index("ix_participants_tournament_seed", "tournament_id", "seed"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    registration_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("registrations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    team_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("teams.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rating_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_disqualified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    group_label: Mapped[str | None] = mapped_column(String(16), nullable=True)
    points: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    losses: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    tournament: Mapped[Tournament] = relationship(back_populates="participants")
    registration: Mapped[Registration] = relationship(back_populates="participant")
    team: Mapped[Team | None] = relationship()


from database.models.tournament import Tournament
