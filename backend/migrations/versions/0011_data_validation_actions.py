"""Forward private Data Store validation actions.

Revision ID: 0011_data_validation_actions
Revises: 0010_service_query_cohorts
"""

from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from alembic import op

revision = "0011_data_validation_actions"
down_revision = "0010_service_query_cohorts"
branch_labels = None
depends_on = None

# Matches the Console's own claim and intent observation bounds.
ACTIVE_SECONDS = 120


def upgrade() -> None:
    op.create_table(
        "data_validation_actions",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("session_ref", sa.String(64), nullable=False),
        sa.Column("operation", sa.String(16), nullable=False),
        sa.Column("source", sa.String(48), nullable=False),
        sa.Column("selector", sa.String(48)),
        sa.Column("kind", sa.String(16)),
        sa.Column("physical_ref", sa.String(64), nullable=False),
        sa.Column("admission_ref", sa.String(64), nullable=False),
        sa.Column("preview_trace", sa.String(32)),
        sa.Column("apply_trace", sa.String(32)),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claimed_at", sa.DateTime(timezone=True)),
        sa.Column("claim_until", sa.DateTime(timezone=True)),
        sa.Column("intent_at", sa.DateTime(timezone=True)),
        sa.Column("settled_at", sa.DateTime(timezone=True)),
        sa.Column("observed_at", sa.DateTime(timezone=True)),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("abandon_reason", sa.String(24)),
        sa.Column("send_fence", sa.String(12)),
        sa.Column("outcome", sa.String(24)),
        sa.Column("unknown_reason", sa.String(24)),
        sa.Column("native_code", sa.Integer()),
        sa.Column("http_status", sa.Integer()),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("facts", sa.Text()),
        sa.PrimaryKeyConstraint("id", name="pk_data_validation_actions"),
    )
    op.create_index(
        "ix_data_validation_actions_owner_created",
        "data_validation_actions",
        ["portal", "actor_key", "created_at"],
    )
    op.create_index(
        "ix_data_validation_actions_physical_state", "data_validation_actions", ["physical_ref", "state"]
    )
    op.create_index(
        "ix_data_validation_actions_state_expiry", "data_validation_actions", ["state", "expires_at"]
    )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Data Store validation actions must be inspected before an online downgrade.")
    bind = op.get_bind()
    gate = sa.table("admission_gates", sa.column("name"))
    bind.execute(sa.select(gate.c.name).where(gate.c.name == "work").with_for_update()).scalar_one()
    actions = sa.table(
        "data_validation_actions",
        sa.column("state"),
        sa.column("claim_until", sa.DateTime(timezone=True)),
        sa.column("intent_at", sa.DateTime(timezone=True)),
    )
    # Only rows inside the Console's own bounded claim/observation window block a downgrade. Old
    # unresolved rows do not deadlock it; dropping them deletes saved evidence and establishes
    # nothing about remote completion.
    now = datetime.now(UTC)
    if bind.dialect.name == "sqlite":
        now = now.replace(tzinfo=None)  # Stored as naive UTC, as the application type does.
    active = bind.scalar(
        sa.select(sa.func.count())
        .select_from(actions)
        .where(
            sa.or_(
                sa.and_(actions.c.state == "claimed", actions.c.claim_until > now),
                sa.and_(
                    actions.c.state == "intent_recorded",
                    actions.c.intent_at > now - timedelta(seconds=ACTIVE_SECONDS),
                ),
            )
        )
    )
    if active:
        raise RuntimeError("Wait for active Data Store validation actions before downgrading storage.")
    op.drop_index("ix_data_validation_actions_state_expiry", table_name="data_validation_actions")
    op.drop_index("ix_data_validation_actions_physical_state", table_name="data_validation_actions")
    op.drop_index("ix_data_validation_actions_owner_created", table_name="data_validation_actions")
    op.drop_table("data_validation_actions")
