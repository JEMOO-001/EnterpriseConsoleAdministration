"""Bounded private operator incidents and immutable timeline; preserve older duties."""

import sqlalchemy as sa
from alembic import op

revision = "0017_private_incidents"
down_revision = "0016_alert_maintenance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "incident_heads",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("member_ids", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_incident_heads_owner", "incident_heads", ["portal", "actor_key", "updated_at"])
    op.create_table(
        "incident_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("incident_id", sa.String(32), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.UniqueConstraint("incident_id", "revision", name="uq_incident_events_incident_id_revision"),
    )
    op.create_index(
        "ix_incident_events_owner", "incident_events", ["portal", "actor_key", "incident_id", "revision"]
    )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Private incident duties require an inspected online downgrade.")
    bind = op.get_bind()
    # Preflight every older refusal before any DDL in a chained SQLite downgrade.
    for name in (
        "incident_heads",
        "incident_events",
        "alert_maintenance_heads",
        "alert_maintenance_events",
        "alert_archives",
    ):
        table = sa.table(name, sa.column("id" if name not in ("alert_maintenance_heads",) else "probe"))
        if bind.execute(sa.select(sa.func.count()).select_from(table)).scalar_one():
            raise RuntimeError(
                "A downgrade must not discard private incident, maintenance or archive duties."
            )
    heads = sa.table("alert_heads", sa.column("active_alert"))
    events = sa.table("alert_events", sa.column("archive_id"))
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
    op.drop_index("ix_incident_events_owner", table_name="incident_events")
    op.drop_table("incident_events")
    op.drop_index("ix_incident_heads_owner", table_name="incident_heads")
    op.drop_table("incident_heads")
