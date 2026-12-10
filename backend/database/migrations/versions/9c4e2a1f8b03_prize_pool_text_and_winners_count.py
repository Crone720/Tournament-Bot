from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9c4e2a1f8b03"
down_revision: str | None = "bb5d7a5bcd16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tournament_settings",
        sa.Column("winners_count", sa.Integer(), nullable=False, server_default="1"),
    )
    op.alter_column(
        "tournaments",
        "prize_pool",
        existing_type=sa.String(length=255),
        type_=sa.Text(),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "tournaments",
        "prize_pool",
        existing_type=sa.Text(),
        type_=sa.String(length=255),
        existing_nullable=False,
    )
    op.drop_column("tournament_settings", "winners_count")
