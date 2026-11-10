"""Preserve exact committed evaluation proposals after short-lived receipt cleanup."""

import sqlalchemy as sa
from alembic import op

revision = "0018_alert_outcome_recovery"
down_revision = "0017_private_incidents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("alert_events", sa.Column("preview_id", sa.String(32), nullable=True))
    op.add_column("alert_events", sa.Column("preview_payload", sa.Text(), nullable=True))
    op.create_index("uq_alert_events_preview_id", "alert_events", ["preview_id"], unique=True)


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Saved outcome correlations require an inspected online downgrade.")
    bind = op.get_bind()
    events = sa.table(
        "alert_events", sa.column("preview_id"), sa.column("preview_payload"), sa.column("archive_id")
    )
    # Preflight older duties before the first DDL of a chained SQLite downgrade.
    for name in (
        "incident_heads",
        "incident_events",
        "alert_maintenance_heads",
        "alert_maintenance_events",
        "alert_archives",
    ):
        table = sa.table(name, sa.column("probe" if name == "alert_maintenance_heads" else "id"))
        if bind.execute(sa.select(sa.func.count()).select_from(table)).scalar_one():
            raise RuntimeError(
                "A downgrade must not discard private incident, maintenance or archive duties."
            )
    heads = sa.table("alert_heads", sa.column("active_alert"))
    previews = sa.table("alert_previews", sa.column("kind"))
    if (
        bind.execute(
            sa.select(sa.func.count()).select_from(heads).where(heads.c.active_alert.is_not(None))
        ).scalar_one()
        or bind.execute(
            sa.select(sa.func.count()).select_from(events).where(events.c.archive_id.is_not(None))
        ).scalar_one()
        or bind.execute(
            sa.select(sa.func.count())
            .select_from(previews)
            .where(previews.c.kind.in_(("incident", "maintenance", "archive")))
        ).scalar_one()
    ):
        raise RuntimeError(
            "A downgrade must not discard active private alerts or archive duties or private receipts."
        )
    if bind.execute(
        sa.select(sa.func.count())
        .select_from(events)
        .where(sa.or_(events.c.preview_id.is_not(None), events.c.preview_payload.is_not(None)))
    ).scalar_one():
        raise RuntimeError("A downgrade must not discard durable evaluation outcome correlations.")
    op.drop_index("uq_alert_events_preview_id", table_name="alert_events")
    op.drop_column("alert_events", "preview_payload")
    op.drop_column("alert_events", "preview_id")
