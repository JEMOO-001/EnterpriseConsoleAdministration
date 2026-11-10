"""Durable private recovery claims and separately admitted executor audit.

Revision ID: 0008_log_debug_recovery
Revises: 0007_log_debug_obligations
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_log_debug_recovery"
down_revision = "0007_log_debug_obligations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("log_debug_events", sa.Column("executor", sa.String(128)))
    op.create_table(
        "log_debug_recovery",
        sa.Column("action_id", sa.String(32), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("owner", sa.String(32), nullable=False),
        sa.Column("executor", sa.String(128), nullable=False),
        sa.Column("action_version", sa.Integer(), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["action_id"],
            ["log_debug_actions.id"],
            name="fk_log_debug_recovery_action_id_log_debug_actions",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("action_id", name="pk_log_debug_recovery"),
    )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Temporary logging recovery must be inspected before an online downgrade.")
    bind = op.get_bind()
    gate = sa.table("admission_gates", sa.column("name"))
    bind.execute(sa.select(gate.c.name).where(gate.c.name == "work").with_for_update()).scalar_one()
    locks = sa.table("log_debug_locks", sa.column("physical_key"))
    actions = sa.table("log_debug_actions", sa.column("state"))
    recovery = sa.table("log_debug_recovery", sa.column("state"))
    if (
        bind.scalar(sa.select(sa.func.count()).select_from(locks))
        or bind.scalar(
            sa.select(sa.func.count())
            .select_from(actions)
            .where(actions.c.state.not_in(("preview", "restored", "not_applied")))
        )
        or bind.scalar(sa.select(sa.func.count()).select_from(recovery).where(recovery.c.state != "complete"))
    ):
        raise RuntimeError("Resolve every temporary logging obligation before downgrading storage.")
    op.drop_table("log_debug_recovery")
    op.drop_column("log_debug_events", "executor")
