"""Private temporary logging previews, physical-target locks and recovery obligations.

Revision ID: 0007_log_debug_obligations
Revises: 0006_performance_probes
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_log_debug_obligations"
down_revision = "0006_performance_probes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "log_debug_actions",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("session_ref", sa.String(64), nullable=False),
        sa.Column("source", sa.String(48), nullable=False),
        sa.Column("physical_key", sa.String(64), nullable=False),
        sa.Column("baseline", sa.Text(), nullable=False),
        sa.Column("identity", sa.Text(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("restore_due_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name="pk_log_debug_actions"),
    )
    op.create_index(
        "ix_log_debug_actions_owner_created", "log_debug_actions", ["portal", "actor_key", "created_at"]
    )
    op.create_index("ix_log_debug_actions_state_expiry", "log_debug_actions", ["state", "expires_at"])
    op.create_index(
        "ix_log_debug_actions_state_restore_due", "log_debug_actions", ["state", "restore_due_at"]
    )
    op.create_table(
        "log_debug_locks",
        sa.Column("physical_key", sa.String(64), nullable=False),
        sa.Column("action_id", sa.String(32), nullable=False),
        sa.ForeignKeyConstraint(
            ["action_id"],
            ["log_debug_actions.id"],
            name="fk_log_debug_locks_action_id_log_debug_actions",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("physical_key", name="pk_log_debug_locks"),
        sa.UniqueConstraint("action_id", name="uq_log_debug_locks_action_id"),
    )
    op.create_table(
        "log_debug_events",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("action_id", sa.String(32), nullable=False),
        sa.Column("stage", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["action_id"],
            ["log_debug_actions.id"],
            name="fk_log_debug_events_action_id_log_debug_actions",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_log_debug_events"),
    )
    op.create_index("ix_log_debug_events_action_created", "log_debug_events", ["action_id", "created_at"])


def downgrade() -> None:
    # A schema rollback must not forget a possible native change and its recovery duty.
    if op.get_context().as_sql:
        raise RuntimeError("Temporary logging obligations must be inspected before an online downgrade.")
    bind = op.get_bind()
    # Serialize the safety check and DDL with every preview/reservation admission.
    gate = sa.table("admission_gates", sa.column("name"))
    bind.execute(sa.select(gate.c.name).where(gate.c.name == "work").with_for_update()).scalar_one()
    locks = sa.table("log_debug_locks", sa.column("physical_key"))
    actions = sa.table("log_debug_actions", sa.column("state"))
    if bind.scalar(sa.select(sa.func.count()).select_from(locks)) or bind.scalar(
        sa.select(sa.func.count())
        .select_from(actions)
        .where(actions.c.state.not_in(("preview", "restored", "not_applied")))
    ):
        raise RuntimeError("Resolve every temporary logging obligation before downgrading storage.")
    op.drop_table("log_debug_events")
    op.drop_table("log_debug_locks")
    op.drop_table("log_debug_actions")
