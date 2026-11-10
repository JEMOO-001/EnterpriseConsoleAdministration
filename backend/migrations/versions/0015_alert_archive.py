"""Preserve evaluation payloads with explicit archive membership and owned audit."""

import sqlalchemy as sa
from alembic import op

revision = "0015_alert_archive"
down_revision = "0014_saved_health_alerts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("alert_events", sa.Column("archive_id", sa.String(32)))
    op.create_index(
        "ix_alert_events_archive", "alert_events", ["portal", "actor_key", "probe", "archive_id", "revision"]
    )
    op.add_column(
        "alert_previews", sa.Column("kind", sa.String(16), nullable=False, server_default="evaluation")
    )
    op.create_table(
        "alert_archives",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("probe", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_alert_archives"),
        sa.UniqueConstraint(
            "portal",
            "actor_key",
            "probe",
            "revision",
            name="uq_alert_archives_portal_actor_key_probe_revision",
        ),
    )
    op.create_index("ix_alert_archives_owner", "alert_archives", ["portal", "actor_key", "archived_at"])


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Archive duties require an inspected online downgrade.")
    bind = op.get_bind()
    archives = sa.table("alert_archives", sa.column("id"))
    events = sa.table("alert_events", sa.column("archive_id"))
    previews = sa.table("alert_previews", sa.column("kind"))
    heads = sa.table("alert_heads", sa.column("active_alert"))
    if (
        bind.execute(
            sa.select(sa.func.count()).select_from(heads).where(heads.c.active_alert.is_not(None))
        ).scalar_one()
        or bind.execute(sa.select(sa.func.count()).select_from(archives)).scalar_one()
        or bind.execute(
            sa.select(sa.func.count()).select_from(events).where(events.c.archive_id.is_not(None))
        ).scalar_one()
        or bind.execute(
            sa.select(sa.func.count()).select_from(previews).where(previews.c.kind == "archive")
        ).scalar_one()
    ):
        raise RuntimeError("A downgrade must not discard active private alerts, archive state or receipts.")
    op.drop_index("ix_alert_archives_owner", table_name="alert_archives")
    op.drop_table("alert_archives")
    op.drop_column("alert_previews", "kind")
    op.drop_index("ix_alert_events_archive", table_name="alert_events")
    op.drop_column("alert_events", "archive_id")
