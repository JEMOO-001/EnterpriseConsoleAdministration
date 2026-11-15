"""Durable hash-only configuration snapshots for drift checks."""

import sqlalchemy as sa
from alembic import op

revision = "0031_config_snapshots"
down_revision = "0030_alert_quiet_hours_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "config_snapshots",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
    )
    op.create_index("ix_config_snapshots_owner", "config_snapshots", ["portal", "actor_key", "created_at"])


def downgrade() -> None:
    # Snapshots are diagnostics: they carry no duties and no values, so dropping them is safe.
    op.drop_index("ix_config_snapshots_owner", table_name="config_snapshots")
    op.drop_table("config_snapshots")
