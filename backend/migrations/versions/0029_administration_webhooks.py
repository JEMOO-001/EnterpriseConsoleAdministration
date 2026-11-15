"""Durable Console-side webhook definitions and dry-run delivery records.

Webhooks never send anything in this revision: a test records only the payload that
would be sent. The secret itself is never stored, only its SHA-256 digest.
"""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0029_administration_webhooks"
down_revision = "0028_group_sharing_actions"
branch_labels = None
depends_on = None


def _owner():
    return (
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
    )


def refuse_duties(bind) -> None:
    """Inspect all existing duties before any later revision starts downgrade DDL."""
    import_module("migrations.versions.0027_notice_archives").refuse_duties(bind)
    for name in (
        "group_sharing_previews",
        "group_sharing_actions",
        "group_sharing_item_fences",
        "webhooks",
        "webhook_deliveries",
    ):
        if bind.execute(sa.select(sa.func.count()).select_from(sa.table(name))).scalar_one():
            raise RuntimeError("A downgrade must not discard sharing recovery duties or webhook records.")


def upgrade() -> None:
    op.create_table(
        "webhooks",
        sa.Column("id", sa.String(32), primary_key=True),
        *_owner(),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("events", sa.Text(), nullable=False),
        sa.Column("secret_digest", sa.String(64)),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_webhooks_owner", "webhooks", ["portal", "actor_key"])
    op.create_table(
        "webhook_deliveries",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "webhook_id", sa.String(32), sa.ForeignKey("webhooks.id", ondelete="CASCADE"), nullable=False
        ),
        *_owner(),
        sa.Column("event", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_webhook_deliveries_owner", "webhook_deliveries", ["portal", "actor_key", "created_at"]
    )
    op.create_index("ix_webhook_deliveries_webhook", "webhook_deliveries", ["webhook_id", "created_at"])


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Webhook duties require an inspected online downgrade.")
    bind = op.get_bind()
    refuse_duties(bind)
    op.drop_index("ix_webhook_deliveries_webhook", table_name="webhook_deliveries")
    op.drop_index("ix_webhook_deliveries_owner", table_name="webhook_deliveries")
    op.drop_table("webhook_deliveries")
    op.drop_index("ix_webhooks_owner", table_name="webhooks")
    op.drop_table("webhooks")
