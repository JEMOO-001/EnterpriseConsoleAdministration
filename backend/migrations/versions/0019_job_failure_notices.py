"""Immutable private job failure notices, independent of source retention."""

import sqlalchemy as sa
from alembic import op

revision = "0019_job_failure_notices"
down_revision = "0018_alert_outcome_recovery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "job_failure_notices",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("job_id", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "portal", "actor_key", "job_id", name="uq_job_failure_notices_portal_actor_key_job_id"
        ),
    )
    op.create_index(
        "ix_job_failure_notices_owner", "job_failure_notices", ["portal", "actor_key", "evaluated_at"]
    )


def refuse_duties(bind) -> None:
    # Older chained SQLite refusal checks must all precede the first DDL here.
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
    events = sa.table(
        "alert_events", sa.column("archive_id"), sa.column("preview_id"), sa.column("preview_payload")
    )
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
    notices = sa.table("job_failure_notices")
    if (
        bind.execute(sa.select(sa.func.count()).select_from(notices)).scalar_one()
        or bind.execute(
            sa.select(sa.func.count())
            .select_from(previews)
            .where(previews.c.kind.in_(("job_notice", "job_maintenance")))
        ).scalar_one()
    ):
        raise RuntimeError("A downgrade must not discard private job notice duties.")


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Private job notice duties require an inspected online downgrade.")
    refuse_duties(op.get_bind())
    op.drop_index("ix_job_failure_notices_owner", table_name="job_failure_notices")
    op.drop_table("job_failure_notices")
