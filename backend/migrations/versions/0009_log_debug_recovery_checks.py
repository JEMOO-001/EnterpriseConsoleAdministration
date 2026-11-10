"""Durable bounded recovery check backoff without native authority.

Revision ID: 0009_log_debug_recovery_checks
Revises: 0008_log_debug_recovery
"""

import sqlalchemy as sa
from alembic import op

revision = "0009_log_debug_recovery_checks"
down_revision = "0008_log_debug_recovery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "log_debug_recovery_checks",
        sa.Column("action_id", sa.String(32), nullable=False),
        sa.Column("failure_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_check_at", sa.DateTime(timezone=True)),
        sa.Column("block_reason", sa.String(24)),
        sa.Column("action_version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["action_id"],
            ["log_debug_actions.id"],
            name="fk_log_debug_recovery_checks_action_id_log_debug_actions",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("action_id", name="pk_log_debug_recovery_checks"),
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
    op.drop_table("log_debug_recovery_checks")
