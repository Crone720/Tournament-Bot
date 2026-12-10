from __future__ import annotations

from sqlalchemy import JSON, BigInteger, Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.constants import DEFAULT_INVITATION_EXPIRE_HOURS, DEFAULT_PAGE_SIZE
from database.base import Base, TimestampMixin


class Guild(TimestampMixin, Base):


    __tablename__ = "guilds"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)

    settings: Mapped[GuildSettings] = relationship(
        back_populates="guild",
        uselist=False,
        cascade="all, delete-orphan",
    )
    tournaments: Mapped[list[Tournament]] = relationship(
        back_populates="guild",
        cascade="all, delete-orphan",
    )


class GuildSettings(TimestampMixin, Base):


    __tablename__ = "guild_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guild_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("guilds.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    tournaments_per_page: Mapped[int] = mapped_column(
        Integer, default=DEFAULT_PAGE_SIZE, nullable=False
    )
    default_timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    log_channel_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    google_spreadsheet_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    google_service_account_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    google_service_account_json_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    invitations_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    invitation_expire_hours: Mapped[int] = mapped_column(
        Integer, default=DEFAULT_INVITATION_EXPIRE_HOURS, nullable=False
    )
    allow_team_leave: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_sync_sheets: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    time_display_format: Mapped[str] = mapped_column(String(16), default="F", nullable=False)
    access_mode: Mapped[str] = mapped_column(String(32), default="admins", nullable=False)
    allowed_user_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)

    guild: Mapped[Guild] = relationship(back_populates="settings")


from database.models.tournament import Tournament
