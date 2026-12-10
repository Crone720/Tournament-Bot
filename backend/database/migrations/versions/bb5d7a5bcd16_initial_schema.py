from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "bb5d7a5bcd16"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    op.create_table(
        "guilds",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_guilds")),
    )
    op.create_table(
        "guild_settings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("guild_id", sa.BigInteger(), nullable=False),
        sa.Column("tournaments_per_page", sa.Integer(), nullable=False),
        sa.Column("default_timezone", sa.String(length=64), nullable=False),
        sa.Column("log_channel_id", sa.BigInteger(), nullable=True),
        sa.Column("google_spreadsheet_id", sa.String(length=255), nullable=True),
        sa.Column("notifications_enabled", sa.Boolean(), nullable=False),
        sa.Column("invitations_enabled", sa.Boolean(), nullable=False),
        sa.Column("invitation_expire_hours", sa.Integer(), nullable=False),
        sa.Column("allow_team_leave", sa.Boolean(), nullable=False),
        sa.Column("auto_sync_sheets", sa.Boolean(), nullable=False),
        sa.Column("time_display_format", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["guild_id"],
            ["guilds.id"],
            name=op.f("fk_guild_settings_guild_id_guilds"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_guild_settings")),
    )
    op.create_index(op.f("ix_guild_settings_guild_id"), "guild_settings", ["guild_id"], unique=True)
    op.create_table(
        "tournaments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("public_code", sa.String(length=32), nullable=False),
        sa.Column("guild_id", sa.BigInteger(), nullable=False),
        sa.Column("author_id", sa.BigInteger(), nullable=False),
        sa.Column("author_name", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("rules", sa.Text(), nullable=False),
        sa.Column("prize_pool", sa.String(length=255), nullable=False),
        sa.Column("top_image_url", sa.String(length=1000), nullable=True),
        sa.Column("bottom_image_url", sa.String(length=1000), nullable=True),
        sa.Column("thumbnail_url", sa.String(length=1000), nullable=True),
        sa.Column("embed_color", sa.Integer(), nullable=False),
        sa.Column(
            "tournament_type", sa.Enum("solo", "group", name="tournamenttype"), nullable=False
        ),
        sa.Column("team_size", sa.Integer(), nullable=False),
        sa.Column(
            "match_format", sa.Enum("bo1", "bo2", "bo3", "bo5", name="matchformat"), nullable=False
        ),
        sa.Column(
            "bracket_type",
            sa.Enum(
                "single_elimination", "double_elimination", "group_playoffs", name="brackettype"
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "draft",
                "registration_scheduled",
                "registration_open",
                "registration_closed",
                "ready",
                "in_progress",
                "completed",
                "cancelled",
                name="tournamentstatus",
            ),
            nullable=False,
        ),
        sa.Column("registration_end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_channel_id", sa.BigInteger(), nullable=True),
        sa.Column("published_message_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["guild_id"],
            ["guilds.id"],
            name=op.f("fk_tournaments_guild_id_guilds"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tournaments")),
    )
    op.create_index(op.f("ix_tournaments_author_id"), "tournaments", ["author_id"], unique=False)
    op.create_index(
        "ix_tournaments_guild_created", "tournaments", ["guild_id", "created_at"], unique=False
    )
    op.create_index(op.f("ix_tournaments_guild_id"), "tournaments", ["guild_id"], unique=False)
    op.create_index(
        "ix_tournaments_guild_status", "tournaments", ["guild_id", "status"], unique=False
    )
    op.create_index(op.f("ix_tournaments_public_code"), "tournaments", ["public_code"], unique=True)
    op.create_index(op.f("ix_tournaments_status"), "tournaments", ["status"], unique=False)
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("guild_id", sa.BigInteger(), nullable=True),
        sa.Column("tournament_id", sa.Integer(), nullable=True),
        sa.Column("actor_user_id", sa.BigInteger(), nullable=False),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("old_value", sa.JSON(), nullable=True),
        sa.Column("new_value", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_audit_logs_tournament_id_tournaments"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"], unique=False)
    op.create_index(
        op.f("ix_audit_logs_actor_user_id"), "audit_logs", ["actor_user_id"], unique=False
    )
    op.create_index(op.f("ix_audit_logs_guild_id"), "audit_logs", ["guild_id"], unique=False)
    op.create_index(
        "ix_audit_logs_tournament_created",
        "audit_logs",
        ["tournament_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_audit_logs_tournament_id"), "audit_logs", ["tournament_id"], unique=False
    )
    op.create_table(
        "scheduled_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=True),
        sa.Column(
            "task_type",
            sa.Enum(
                "open_registration",
                "close_registration",
                "start_tournament",
                "expire_invitation",
                name="scheduledtasktype",
            ),
            nullable=False,
        ),
        sa.Column("run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending", "running", "completed", "failed", "cancelled", name="scheduledtaskstatus"
            ),
            nullable=False,
        ),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_scheduled_tasks_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scheduled_tasks")),
    )
    op.create_index("ix_scheduled_tasks_due", "scheduled_tasks", ["status", "run_at"], unique=False)
    op.create_index(
        op.f("ix_scheduled_tasks_tournament_id"), "scheduled_tasks", ["tournament_id"], unique=False
    )
    op.create_table(
        "spreadsheet_sync_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column(
            "task_type",
            sa.Enum(
                "full_sync",
                "sync_applications",
                "sync_participants",
                "sync_bracket",
                name="synctasktype",
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("pending", "processing", "completed", "failed", name="synctaskstatus"),
            nullable=False,
        ),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_spreadsheet_sync_tasks_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_spreadsheet_sync_tasks")),
    )
    op.create_index(
        op.f("ix_spreadsheet_sync_tasks_tournament_id"),
        "spreadsheet_sync_tasks",
        ["tournament_id"],
        unique=False,
    )
    op.create_index(
        "ix_sync_tasks_pending", "spreadsheet_sync_tasks", ["status", "next_retry_at"], unique=False
    )
    op.create_table(
        "teams",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("captain_user_id", sa.BigInteger(), nullable=False),
        sa.Column("captain_username", sa.String(length=128), nullable=False),
        sa.Column("max_members", sa.Integer(), nullable=False),
        sa.Column("team_message_channel_id", sa.BigInteger(), nullable=True),
        sa.Column("team_message_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_teams_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teams")),
        sa.UniqueConstraint("tournament_id", "name", name="uq_teams_tournament_name"),
    )
    op.create_index(
        "ix_teams_tournament_captain", "teams", ["tournament_id", "captain_user_id"], unique=False
    )
    op.create_index(op.f("ix_teams_tournament_id"), "teams", ["tournament_id"], unique=False)
    op.create_table(
        "tournament_settings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column("max_registrations", sa.Integer(), nullable=True),
        sa.Column(
            "seeding_mode",
            sa.Enum("random", "manual", "rating", name="seedingmode"),
            nullable=False,
        ),
        sa.Column("group_count", sa.Integer(), nullable=False),
        sa.Column("playoff_advancers_per_group", sa.Integer(), nullable=False),
        sa.Column("allow_team_leave", sa.Boolean(), nullable=False),
        sa.Column("invitation_expire_hours", sa.Integer(), nullable=False),
        sa.Column("auto_accept_registrations", sa.Boolean(), nullable=False),
        sa.Column("google_spreadsheet_id", sa.String(length=255), nullable=True),
        sa.Column("extra_config", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_tournament_settings_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tournament_settings")),
    )
    op.create_index(
        op.f("ix_tournament_settings_tournament_id"),
        "tournament_settings",
        ["tournament_id"],
        unique=True,
    )
    op.create_table(
        "registrations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(length=128), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=True),
        sa.Column("full_name", sa.String(length=128), nullable=False),
        sa.Column("age", sa.Integer(), nullable=False),
        sa.Column("game_nick", sa.String(length=128), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("profile_url", sa.String(length=1000), nullable=False),
        sa.Column("rank_mmr", sa.String(length=128), nullable=False),
        sa.Column("agreed_to_rules", sa.Boolean(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "accepted",
                "rejected",
                "withdrawn",
                "disqualified",
                name="registrationstatus",
            ),
            nullable=False,
        ),
        sa.Column("admin_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name=op.f("fk_registrations_team_id_teams"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_registrations_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_registrations")),
    )
    op.create_index(op.f("ix_registrations_status"), "registrations", ["status"], unique=False)
    op.create_index(op.f("ix_registrations_team_id"), "registrations", ["team_id"], unique=True)
    op.create_index(
        op.f("ix_registrations_tournament_id"), "registrations", ["tournament_id"], unique=False
    )
    op.create_index(
        "ix_registrations_tournament_status",
        "registrations",
        ["tournament_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_registrations_tournament_user",
        "registrations",
        ["tournament_id", "user_id"],
        unique=False,
    )
    op.create_index(op.f("ix_registrations_user_id"), "registrations", ["user_id"], unique=False)
    op.create_table(
        "team_invitations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("inviter_user_id", sa.BigInteger(), nullable=False),
        sa.Column("invitee_user_id", sa.BigInteger(), nullable=False),
        sa.Column("invitee_username", sa.String(length=128), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending", "accepted", "declined", "cancelled", "expired", name="invitationstatus"
            ),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dm_channel_id", sa.BigInteger(), nullable=True),
        sa.Column("dm_message_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name=op.f("fk_team_invitations_team_id_teams"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_team_invitations_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_team_invitations")),
    )
    op.create_index(
        "ix_team_invitations_invitee_status",
        "team_invitations",
        ["invitee_user_id", "status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_team_invitations_status"), "team_invitations", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_team_invitations_team_id"), "team_invitations", ["team_id"], unique=False
    )
    op.create_index(
        "ix_team_invitations_team_status", "team_invitations", ["team_id", "status"], unique=False
    )
    op.create_index(
        op.f("ix_team_invitations_tournament_id"),
        "team_invitations",
        ["tournament_id"],
        unique=False,
    )
    op.create_table(
        "team_members",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(length=128), nullable=False),
        sa.Column("is_captain", sa.Boolean(), nullable=False),
        sa.Column("full_name", sa.String(length=128), nullable=False),
        sa.Column("age", sa.Integer(), nullable=False),
        sa.Column("game_nick", sa.String(length=128), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("profile_url", sa.String(length=1000), nullable=False),
        sa.Column("rank_mmr", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name=op.f("fk_team_members_team_id_teams"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_team_members_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_team_members")),
        sa.UniqueConstraint("team_id", "user_id", name="uq_team_members_team_user"),
        sa.UniqueConstraint("tournament_id", "user_id", name="uq_team_members_tournament_user"),
    )
    op.create_index(op.f("ix_team_members_team_id"), "team_members", ["team_id"], unique=False)
    op.create_index(
        op.f("ix_team_members_tournament_id"), "team_members", ["tournament_id"], unique=False
    )
    op.create_index(op.f("ix_team_members_user_id"), "team_members", ["user_id"], unique=False)
    op.create_table(
        "tournament_participants",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column("registration_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("team_id", sa.Integer(), nullable=True),
        sa.Column("display_name", sa.String(length=150), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=True),
        sa.Column("rating_value", sa.Float(), nullable=False),
        sa.Column("is_disqualified", sa.Boolean(), nullable=False),
        sa.Column("group_label", sa.String(length=16), nullable=True),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.Column("wins", sa.Integer(), nullable=False),
        sa.Column("losses", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["registration_id"],
            ["registrations.id"],
            name=op.f("fk_tournament_participants_registration_id_registrations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name=op.f("fk_tournament_participants_team_id_teams"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_tournament_participants_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tournament_participants")),
        sa.UniqueConstraint("tournament_id", "registration_id", name="uq_participants_tourn_reg"),
    )
    op.create_index(
        "ix_participants_tournament_seed",
        "tournament_participants",
        ["tournament_id", "seed"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tournament_participants_registration_id"),
        "tournament_participants",
        ["registration_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tournament_participants_team_id"),
        "tournament_participants",
        ["team_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tournament_participants_tournament_id"),
        "tournament_participants",
        ["tournament_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tournament_participants_user_id"),
        "tournament_participants",
        ["user_id"],
        unique=False,
    )
    op.create_table(
        "brackets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column(
            "bracket_type",
            sa.Enum(
                "single_elimination", "double_elimination", "group_playoffs", name="brackettype"
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("winner_participant_id", sa.Integer(), nullable=True),
        sa.Column("runner_up_participant_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["runner_up_participant_id"],
            ["tournament_participants.id"],
            name=op.f("fk_brackets_runner_up_participant_id_tournament_participants"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_brackets_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["winner_participant_id"],
            ["tournament_participants.id"],
            name=op.f("fk_brackets_winner_participant_id_tournament_participants"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brackets")),
    )
    op.create_index(op.f("ix_brackets_tournament_id"), "brackets", ["tournament_id"], unique=False)
    op.create_table(
        "matches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.Integer(), nullable=False),
        sa.Column("round_number", sa.Integer(), nullable=False),
        sa.Column("match_number", sa.Integer(), nullable=False),
        sa.Column(
            "section",
            sa.Enum("winners", "losers", "grand_final", "group", "playoffs", name="bracketsection"),
            nullable=False,
        ),
        sa.Column("group_label", sa.String(length=16), nullable=True),
        sa.Column("participant1_id", sa.Integer(), nullable=True),
        sa.Column("participant2_id", sa.Integer(), nullable=True),
        sa.Column("winner_id", sa.Integer(), nullable=True),
        sa.Column("loser_id", sa.Integer(), nullable=True),
        sa.Column("score_p1", sa.Integer(), nullable=False),
        sa.Column("score_p2", sa.Integer(), nullable=False),
        sa.Column("is_bye", sa.Boolean(), nullable=False),
        sa.Column("is_paused", sa.Boolean(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "scheduled",
                "in_progress",
                "pending_result",
                "completed",
                "disputed",
                "cancelled",
                name="matchstatus",
            ),
            nullable=False,
        ),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["loser_id"],
            ["tournament_participants.id"],
            name=op.f("fk_matches_loser_id_tournament_participants"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["participant1_id"],
            ["tournament_participants.id"],
            name=op.f("fk_matches_participant1_id_tournament_participants"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["participant2_id"],
            ["tournament_participants.id"],
            name=op.f("fk_matches_participant2_id_tournament_participants"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_matches_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["winner_id"],
            ["tournament_participants.id"],
            name=op.f("fk_matches_winner_id_tournament_participants"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_matches")),
    )
    op.create_index(
        op.f("ix_matches_participant1_id"), "matches", ["participant1_id"], unique=False
    )
    op.create_index(
        op.f("ix_matches_participant2_id"), "matches", ["participant2_id"], unique=False
    )
    op.create_index(op.f("ix_matches_status"), "matches", ["status"], unique=False)
    op.create_index(op.f("ix_matches_tournament_id"), "matches", ["tournament_id"], unique=False)
    op.create_index(
        "ix_matches_tournament_round", "matches", ["tournament_id", "round_number"], unique=False
    )
    op.create_index(
        "ix_matches_tournament_status", "matches", ["tournament_id", "status"], unique=False
    )
    op.create_table(
        "bracket_rounds",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("bracket_id", sa.Integer(), nullable=False),
        sa.Column(
            "section",
            sa.Enum("winners", "losers", "grand_final", "group", "playoffs", name="bracketsection"),
            nullable=False,
        ),
        sa.Column("round_number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("group_label", sa.String(length=16), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["bracket_id"],
            ["brackets.id"],
            name=op.f("fk_bracket_rounds_bracket_id_brackets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bracket_rounds")),
    )
    op.create_index(
        op.f("ix_bracket_rounds_bracket_id"), "bracket_rounds", ["bracket_id"], unique=False
    )
    op.create_index(
        "ix_bracket_rounds_bracket_sec", "bracket_rounds", ["bracket_id", "section"], unique=False
    )
    op.create_table(
        "match_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.Integer(), nullable=False),
        sa.Column("reported_by_user_id", sa.BigInteger(), nullable=False),
        sa.Column("confirmed_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("winner_id", sa.Integer(), nullable=True),
        sa.Column("score_p1", sa.Integer(), nullable=False),
        sa.Column("score_p2", sa.Integer(), nullable=False),
        sa.Column("is_confirmed", sa.Boolean(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=op.f("fk_match_results_match_id_matches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["winner_id"],
            ["tournament_participants.id"],
            name=op.f("fk_match_results_winner_id_tournament_participants"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_match_results")),
    )
    op.create_index(op.f("ix_match_results_match_id"), "match_results", ["match_id"], unique=False)
    op.create_table(
        "bracket_matches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("bracket_id", sa.Integer(), nullable=False),
        sa.Column("round_id", sa.Integer(), nullable=False),
        sa.Column("match_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("next_winner_match_id", sa.Integer(), nullable=True),
        sa.Column("next_winner_slot", sa.Integer(), nullable=True),
        sa.Column("next_loser_match_id", sa.Integer(), nullable=True),
        sa.Column("next_loser_slot", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["bracket_id"],
            ["brackets.id"],
            name=op.f("fk_bracket_matches_bracket_id_brackets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=op.f("fk_bracket_matches_match_id_matches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["next_loser_match_id"],
            ["matches.id"],
            name=op.f("fk_bracket_matches_next_loser_match_id_matches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["next_winner_match_id"],
            ["matches.id"],
            name=op.f("fk_bracket_matches_next_winner_match_id_matches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["round_id"],
            ["bracket_rounds.id"],
            name=op.f("fk_bracket_matches_round_id_bracket_rounds"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bracket_matches")),
    )
    op.create_index(
        op.f("ix_bracket_matches_bracket_id"), "bracket_matches", ["bracket_id"], unique=False
    )
    op.create_index(
        op.f("ix_bracket_matches_match_id"), "bracket_matches", ["match_id"], unique=True
    )
    op.create_index(
        op.f("ix_bracket_matches_round_id"), "bracket_matches", ["round_id"], unique=False
    )


def downgrade() -> None:

    op.drop_index(op.f("ix_bracket_matches_round_id"), table_name="bracket_matches")
    op.drop_index(op.f("ix_bracket_matches_match_id"), table_name="bracket_matches")
    op.drop_index(op.f("ix_bracket_matches_bracket_id"), table_name="bracket_matches")
    op.drop_table("bracket_matches")
    op.drop_index(op.f("ix_match_results_match_id"), table_name="match_results")
    op.drop_table("match_results")
    op.drop_index("ix_bracket_rounds_bracket_sec", table_name="bracket_rounds")
    op.drop_index(op.f("ix_bracket_rounds_bracket_id"), table_name="bracket_rounds")
    op.drop_table("bracket_rounds")
    op.drop_index("ix_matches_tournament_status", table_name="matches")
    op.drop_index("ix_matches_tournament_round", table_name="matches")
    op.drop_index(op.f("ix_matches_tournament_id"), table_name="matches")
    op.drop_index(op.f("ix_matches_status"), table_name="matches")
    op.drop_index(op.f("ix_matches_participant2_id"), table_name="matches")
    op.drop_index(op.f("ix_matches_participant1_id"), table_name="matches")
    op.drop_table("matches")
    op.drop_index(op.f("ix_brackets_tournament_id"), table_name="brackets")
    op.drop_table("brackets")
    op.drop_index(op.f("ix_tournament_participants_user_id"), table_name="tournament_participants")
    op.drop_index(
        op.f("ix_tournament_participants_tournament_id"), table_name="tournament_participants"
    )
    op.drop_index(op.f("ix_tournament_participants_team_id"), table_name="tournament_participants")
    op.drop_index(
        op.f("ix_tournament_participants_registration_id"), table_name="tournament_participants"
    )
    op.drop_index("ix_participants_tournament_seed", table_name="tournament_participants")
    op.drop_table("tournament_participants")
    op.drop_index(op.f("ix_team_members_user_id"), table_name="team_members")
    op.drop_index(op.f("ix_team_members_tournament_id"), table_name="team_members")
    op.drop_index(op.f("ix_team_members_team_id"), table_name="team_members")
    op.drop_table("team_members")
    op.drop_index(op.f("ix_team_invitations_tournament_id"), table_name="team_invitations")
    op.drop_index("ix_team_invitations_team_status", table_name="team_invitations")
    op.drop_index(op.f("ix_team_invitations_team_id"), table_name="team_invitations")
    op.drop_index(op.f("ix_team_invitations_status"), table_name="team_invitations")
    op.drop_index("ix_team_invitations_invitee_status", table_name="team_invitations")
    op.drop_table("team_invitations")
    op.drop_index(op.f("ix_registrations_user_id"), table_name="registrations")
    op.drop_index("ix_registrations_tournament_user", table_name="registrations")
    op.drop_index("ix_registrations_tournament_status", table_name="registrations")
    op.drop_index(op.f("ix_registrations_tournament_id"), table_name="registrations")
    op.drop_index(op.f("ix_registrations_team_id"), table_name="registrations")
    op.drop_index(op.f("ix_registrations_status"), table_name="registrations")
    op.drop_table("registrations")
    op.drop_index(op.f("ix_tournament_settings_tournament_id"), table_name="tournament_settings")
    op.drop_table("tournament_settings")
    op.drop_index(op.f("ix_teams_tournament_id"), table_name="teams")
    op.drop_index("ix_teams_tournament_captain", table_name="teams")
    op.drop_table("teams")
    op.drop_index("ix_sync_tasks_pending", table_name="spreadsheet_sync_tasks")
    op.drop_index(
        op.f("ix_spreadsheet_sync_tasks_tournament_id"), table_name="spreadsheet_sync_tasks"
    )
    op.drop_table("spreadsheet_sync_tasks")
    op.drop_index(op.f("ix_scheduled_tasks_tournament_id"), table_name="scheduled_tasks")
    op.drop_index("ix_scheduled_tasks_due", table_name="scheduled_tasks")
    op.drop_table("scheduled_tasks")
    op.drop_index(op.f("ix_audit_logs_tournament_id"), table_name="audit_logs")
    op.drop_index("ix_audit_logs_tournament_created", table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_guild_id"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_actor_user_id"), table_name="audit_logs")
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index(op.f("ix_tournaments_status"), table_name="tournaments")
    op.drop_index(op.f("ix_tournaments_public_code"), table_name="tournaments")
    op.drop_index("ix_tournaments_guild_status", table_name="tournaments")
    op.drop_index(op.f("ix_tournaments_guild_id"), table_name="tournaments")
    op.drop_index("ix_tournaments_guild_created", table_name="tournaments")
    op.drop_index(op.f("ix_tournaments_author_id"), table_name="tournaments")
    op.drop_table("tournaments")
    op.drop_index(op.f("ix_guild_settings_guild_id"), table_name="guild_settings")
    op.drop_table("guild_settings")
    op.drop_table("guilds")
