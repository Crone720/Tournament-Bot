from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7f2b91c4d0e1"
down_revision: str | None = "9c4e2a1f8b03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "guild_settings",
        sa.Column("google_service_account_email", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "guild_settings",
        sa.Column("google_service_account_json_enc", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("guild_settings", "google_service_account_json_enc")
    op.drop_column("guild_settings", "google_service_account_email")
