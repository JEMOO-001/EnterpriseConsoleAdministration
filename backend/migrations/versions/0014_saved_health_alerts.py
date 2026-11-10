"""Private saved-health alert state, evidence, inbox events and preview receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0014_saved_health_alerts"
down_revision = "0013_reverse_reference_index"
branch_labels = None
depends_on = None


def owner():
    return [
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "alert_heads",
        *owner(),
        sa.Column("probe", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("active_alert", sa.String(32)),
        sa.Column("active_since", sa.DateTime(timezone=True)),
        sa.Column("active_evidence", sa.Text()),
        sa.Column("last_evaluation", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("portal", "actor_key", "probe", name="pk_alert_heads"),
    )
    op.create_table(
        "alert_events",
        sa.Column("id", sa.String(32), nullable=False),
        *owner(),
        sa.Column("probe", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_alert_events"),
        sa.UniqueConstraint(
            "portal", "actor_key", "probe", "revision", name="uq_alert_events_portal_actor_key_probe_revision"
        ),
    )
    op.create_index("ix_alert_events_owner_time", "alert_events", ["portal", "actor_key", "evaluated_at"])
    op.create_table(
        "alert_previews",
        sa.Column("id", sa.String(32), nullable=False),
        *owner(),
        sa.Column("session_ref", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("witness", sa.String(64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("result", sa.Text()),
        sa.PrimaryKeyConstraint("id", name="pk_alert_previews"),
    )
    op.create_index("ix_alert_previews_created", "alert_previews", ["created_at"])


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Active private alerts must be inspected before an online downgrade.")
    bind = op.get_bind()
    heads = sa.table("alert_heads", sa.column("active_alert"))
    if bind.execute(
        sa.select(sa.func.count()).select_from(heads).where(heads.c.active_alert.is_not(None))
    ).scalar_one():
        raise RuntimeError("A downgrade must not discard active private alerts.")
    op.drop_index("ix_alert_previews_created", table_name="alert_previews")
    op.drop_table("alert_previews")
    op.drop_index("ix_alert_events_owner_time", table_name="alert_events")
    op.drop_table("alert_events")
    op.drop_table("alert_heads")
