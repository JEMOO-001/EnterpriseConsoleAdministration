"""Private bounded maintenance configuration and immutable change audit."""

import sqlalchemy as sa
from alembic import op

revision = "0016_alert_maintenance"
down_revision = "0015_alert_archive"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alert_maintenance_heads",
        sa.Column("portal", sa.String(512), primary_key=True),
        sa.Column("actor_key", sa.String(128), primary_key=True),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("probe", sa.String(16), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window", sa.Text(), nullable=False),
    )
    op.create_table(
        "alert_maintenance_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("probe", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "portal",
            "actor_key",
            "probe",
            "revision",
            name="uq_alert_maintenance_events_portal_actor_key_probe_revision",
        ),
    )
    op.create_index(
        "ix_alert_maintenance_owner", "alert_maintenance_events", ["portal", "actor_key", "probe", "action"]
    )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Maintenance duties require an inspected online downgrade.")
    bind = op.get_bind()
    for name in ("alert_maintenance_heads", "alert_maintenance_events"):
        table = sa.table(name, sa.column("probe"))
        if bind.execute(sa.select(sa.func.count()).select_from(table)).scalar_one():
            raise RuntimeError("A downgrade must not discard maintenance configuration or audit.")
    # Refuse before the first DDL even when a later migration in a downgrade chain
    # would reject old active/archive duties. SQLite DDL must not leave a partial chain.
    heads = sa.table("alert_heads", sa.column("active_alert"))
    archives = sa.table("alert_archives", sa.column("id"))
    events = sa.table("alert_events", sa.column("archive_id"))
    if (
        bind.execute(
            sa.select(sa.func.count()).select_from(heads).where(heads.c.active_alert.is_not(None))
        ).scalar_one()
        or bind.execute(sa.select(sa.func.count()).select_from(archives)).scalar_one()
        or bind.execute(
            sa.select(sa.func.count()).select_from(events).where(events.c.archive_id.is_not(None))
        ).scalar_one()
    ):
        raise RuntimeError("A downgrade must not discard active private alerts or archive duties.")
    previews = sa.table("alert_previews", sa.column("kind"))
    if bind.execute(
        sa.select(sa.func.count())
        .select_from(previews)
        .where(previews.c.kind.in_(("maintenance", "archive")))
    ).scalar_one():
        raise RuntimeError("A downgrade must not discard maintenance receipts.")
    op.drop_index("ix_alert_maintenance_owner", table_name="alert_maintenance_events")
    op.drop_table("alert_maintenance_events")
    op.drop_table("alert_maintenance_heads")
