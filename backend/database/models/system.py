from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, Enum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.constants import (
    ScheduledTaskStatus,
    ScheduledTaskType,
    SyncTaskStatus,
    SyncTaskType,
)
from database.base import Base, TimestampMixin


class AuditLog(TimestampMixin, Base):


    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_tournament_created", "tournament_id", "created_at"),
        Index("ix_audit_logs_action", "action"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guild_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    tournament_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("tournaments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    actor_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    old_value: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    new_value: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class ScheduledTask(TimestampMixin, Base):


    __tablename__ = "scheduled_tasks"
    __table_args__ = (Index("ix_scheduled_tasks_due", "status", "run_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    task_type: Mapped[ScheduledTaskType] = mapped_column(
        Enum(ScheduledTaskType, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[ScheduledTaskStatus] = mapped_column(
        Enum(ScheduledTaskStatus, values_callable=lambda x: [e.value for e in x]),
        default=ScheduledTaskStatus.PENDING,
        nullable=False,
    )
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SpreadsheetSyncTask(TimestampMixin, Base):


    __tablename__ = "spreadsheet_sync_tasks"
    __table_args__ = (Index("ix_sync_tasks_pending", "status", "next_retry_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    task_type: Mapped[SyncTaskType] = mapped_column(
        Enum(SyncTaskType, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    status: Mapped[SyncTaskStatus] = mapped_column(
        Enum(SyncTaskStatus, values_callable=lambda x: [e.value for e in x]),
        default=SyncTaskStatus.PENDING,
        nullable=False,
    )
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
