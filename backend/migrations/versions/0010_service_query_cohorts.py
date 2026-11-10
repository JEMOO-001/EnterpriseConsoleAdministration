"""Forward private service-query attempts and observed marker segments.

Revision ID: 0010_service_query_cohorts
Revises: 0009_log_debug_recovery_checks
"""

import sqlalchemy as sa
from alembic import op

revision = "0010_service_query_cohorts"
down_revision = "0009_log_debug_recovery_checks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "service_query_cohort_attempts",
        sa.Column("trace_id", sa.String(32), nullable=False),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("probe", sa.String(48), nullable=False),
        sa.Column("source", sa.String(48), nullable=False),
        sa.Column("version", sa.String(48), nullable=False),
        sa.Column("predecessor_ref", sa.String(32)),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("sealed", sa.Boolean(), nullable=False),
        sa.Column("overlap", sa.Boolean(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(32), nullable=False),
        sa.Column("before_digest", sa.String(64)),
        sa.Column("after_digest", sa.String(64)),
        sa.Column("segment", sa.String(32)),
        sa.Column("query_duration_ms", sa.BigInteger()),
        sa.Column("payload", sa.Text()),
        sa.ForeignKeyConstraint(
            ["trace_id"],
            ["traces.id"],
            name="fk_service_query_cohort_attempts_trace_id_traces",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("trace_id", name="pk_service_query_cohort_attempts"),
    )
    op.create_index(
        "ix_service_query_cohorts_owner_probe",
        "service_query_cohort_attempts",
        ["portal", "actor_key", "probe", "version", "started_at"],
    )
    op.create_table(
        "service_query_cohort_heads",
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("probe", sa.String(48), nullable=False),
        sa.Column("version", sa.String(48), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("latest_attempt", sa.String(32), nullable=False),
        sa.Column("segment", sa.String(32)),
        sa.Column("highwater", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["latest_attempt"],
            ["service_query_cohort_attempts.trace_id"],
            name=op.f("fk_service_query_cohort_heads_latest_attempt_service_query_cohort_attempts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "portal", "actor_key", "probe", "version", name="pk_service_query_cohort_heads"
        ),
    )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Service-query attempts must be inspected before an online downgrade.")
    bind = op.get_bind()
    gate = sa.table("admission_gates", sa.column("name"))
    bind.execute(sa.select(gate.c.name).where(gate.c.name == "work").with_for_update()).scalar_one()
    attempts = sa.table("service_query_cohort_attempts", sa.column("sealed"))
    if bind.scalar(sa.select(sa.func.count()).select_from(attempts).where(attempts.c.sealed.is_(False))):
        raise RuntimeError("Finish or reconcile every service-query attempt before downgrading storage.")
    op.drop_table("service_query_cohort_heads")
    op.drop_index("ix_service_query_cohorts_owner_probe", table_name="service_query_cohort_attempts")
    op.drop_table("service_query_cohort_attempts")
