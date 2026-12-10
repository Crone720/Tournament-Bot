from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3a8d12f6e5c9"
down_revision: str | None = "7f2b91c4d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "guild_settings",
        sa.Column("access_mode", sa.String(length=32), nullable=False, server_default="admins"),
    )
    op.add_column("guild_settings", sa.Column("allowed_user_ids", sa.JSON(), nullable=True))
    op.add_column(
        "tournaments",
        sa.Column("substitutes_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("teams", sa.Column("avatar_url", sa.String(length=1000), nullable=True))
    op.add_column(
        "team_members",
        sa.Column("is_substitute", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("team_members", sa.Column("role_tag", sa.String(length=64), nullable=True))
    op.add_column(
        "team_members",
        sa.Column(
            "member_status",
            sa.Enum(
                "pending",
                "accepted",
                "rejected",
                "withdrawn",
                "disqualified",
                name="registrationstatus",
            ),
            nullable=False,
            server_default="pending",
        ),
    )
    op.add_column(
        "registrations",
        sa.Column("pending_fix_field", sa.String(length=64), nullable=True),
    )
    op.add_column("registrations", sa.Column("pending_fix_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("registrations", "pending_fix_reason")
    op.drop_column("registrations", "pending_fix_field")
    op.drop_column("team_members", "member_status")
    op.drop_column("team_members", "role_tag")
    op.drop_column("team_members", "is_substitute")
    op.drop_column("teams", "avatar_url")
    op.drop_column("tournaments", "substitutes_count")
    op.drop_column("guild_settings", "allowed_user_ids")
    op.drop_column("guild_settings", "access_mode")
