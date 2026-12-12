"""Recurring UTC quiet-hours rules and recorded (dry-run) notification deliveries."""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0030_alert_quiet_hours_notifications"
down_revision = "0029_administration_webhooks"
branch_labels = None
depends_on = None


def _owner():
    return (
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
    )


def upgrade() -> None:
    op.create_table(
        "alert_quiet_hours",
        sa.Column("portal", sa.String(512), primary_key=True),
        sa.Column("actor_key", sa.String(128), primary_key=True),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("probe", sa.String(16), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.create_index("ix_alert_quiet_hours_owner", "alert_quiet_hours", ["portal", "actor_key", "updated_at"])
    op.create_table(
        "alert_notification_deliveries",
        sa.Column("id", sa.String(32), primary_key=True),
        *_owner(),
        sa.Column("evaluation_id", sa.String(32), nullable=False),
        sa.Column("probe", sa.String(16), nullable=False),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("alert_id", sa.String(32)),
        sa.Column("dedupe_key", sa.String(64)),
        sa.Column("adapter", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.UniqueConstraint("portal", "actor_key", "evaluation_id"),
    )
    op.create_index(
        "ix_alert_notification_deliveries_owner",
        "alert_notification_deliveries",
        ["portal", "actor_key", "recorded_at"],
    )


def refuse_duties(bind) -> None:
    """Inspect all existing duties before any later revision starts downgrade DDL."""
    import_module("migrations.versions.0027_notice_archives").refuse_duties(bind)
    for name in ("group_sharing_previews", "group_sharing_actions", "group_sharing_item_fences"):
        if bind.execute(sa.select(sa.func.count()).select_from(sa.table(name))).scalar_one():
            raise RuntimeError("A downgrade must not discard governed sharing recovery duties.")
    for name in ("alert_quiet_hours", "alert_notification_deliveries"):
        if bind.execute(sa.select(sa.func.count()).select_from(sa.table(name))).scalar_one():
            raise RuntimeError("A downgrade must not discard alert quiet-hours or notification duties.")
    previews = sa.table("alert_previews", sa.column("kind"))
    if bind.execute(
        sa.select(sa.func.count()).select_from(previews).where(previews.c.kind == "quiet_hours")
    ).scalar_one():
        raise RuntimeError("A downgrade must not discard alert quiet-hours receipts.")


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Alert quiet-hours and notification duties require an inspected online downgrade.")
    refuse_duties(op.get_bind())
    op.drop_index("ix_alert_notification_deliveries_owner", table_name="alert_notification_deliveries")
    op.drop_table("alert_notification_deliveries")
    op.drop_index("ix_alert_quiet_hours_owner", table_name="alert_quiet_hours")
    op.drop_table("alert_quiet_hours")
