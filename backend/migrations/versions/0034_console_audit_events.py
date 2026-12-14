"""Console activity record: who changed what, and how it ended (2026-12-14).

Append-only rows for changes made through the Console (people, groups, roles, settings).
They hold names and short outcome labels, never passwords, tokens or raw Portal replies.
"""

import sqlalchemy as sa
from alembic import op

revision = "0034_console_audit_events"
down_revision = "0033_group_sharing_approvals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "console_audit_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("area", sa.String(16), nullable=False),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("target", sa.String(256), nullable=False),
        sa.Column("outcome", sa.String(8), nullable=False),
        sa.Column("detail", sa.String(400), nullable=False),
    )
    op.create_index("ix_console_audit_events_time", "console_audit_events", ["occurred_at"])
    op.create_index("ix_console_audit_events_area", "console_audit_events", ["area", "occurred_at"])


def downgrade() -> None:
    # The record is evidence, not a recovery duty: dropping it loses history only.
    op.drop_index("ix_console_audit_events_area", table_name="console_audit_events")
    op.drop_index("ix_console_audit_events_time", table_name="console_audit_events")
    op.drop_table("console_audit_events")
