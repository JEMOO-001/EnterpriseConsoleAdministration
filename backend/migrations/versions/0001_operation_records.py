"""Operation records: traces, ordered steps, schedules, jobs, the admission gate, and retention runs.

Revision ID: 0001_operation_records
Revises:
Create Date: 2026-10-08
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_operation_records"
down_revision = None
branch_labels = None
depends_on = None


def timestamp(name: str, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def owner() -> list[sa.Column]:
    return [
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "traces",
        sa.Column("id", sa.String(32), nullable=False),
        *owner(),
        sa.Column("operation", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        timestamp("started_at", nullable=False),
        timestamp("finished_at"),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("step_count", sa.Integer(), nullable=False),
        sa.Column("failed_steps", sa.Integer(), nullable=False),
        sa.Column("omitted_steps", sa.Integer(), nullable=False),
        sa.Column("summary", sa.String(400), nullable=False),
        sa.Column("error_class", sa.String(32)),
        sa.Column("job_id", sa.String(32)),
        timestamp("lease_expires_at"),
        sa.PrimaryKeyConstraint("id", name="pk_traces"),
    )
    op.create_index("ix_traces_owner_started", "traces", ["portal", "actor_key", "started_at"])
    op.create_index("ix_traces_status_lease", "traces", ["status", "lease_expires_at"])
    op.create_index("ix_traces_job_id", "traces", ["job_id"])

    op.create_table(
        "trace_steps",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("trace_id", sa.String(32), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        timestamp("started_at"),
        timestamp("finished_at"),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("method", sa.String(8)),
        sa.Column("endpoint", sa.String(96)),
        sa.Column("target", sa.String(32)),
        sa.Column("http_status", sa.Integer()),
        sa.Column("arcgis_code", sa.Integer()),
        sa.Column("error_class", sa.String(32)),
        sa.Column("retries", sa.Integer(), nullable=False),
        sa.Column("message", sa.String(400), nullable=False),
        sa.Column("recovery", sa.String(400)),
        sa.PrimaryKeyConstraint("id", name="pk_trace_steps"),
        sa.ForeignKeyConstraint(
            ["trace_id"], ["traces.id"], name="fk_trace_steps_trace_id_traces", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("trace_id", "number", name="uq_trace_steps_trace_id_number"),
    )

    op.create_table(
        "schedules",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        *owner(),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        timestamp("created_at", nullable=False),
        timestamp("updated_at", nullable=False),
        timestamp("next_run_at"),
        sa.Column("last_job_id", sa.String(32)),
        timestamp("last_run_at"),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_schedules"),
    )
    op.create_index("ix_schedules_due", "schedules", ["enabled", "next_run_at"])
    op.create_index("ix_schedules_owner", "schedules", ["portal", "actor_key", "created_at"])

    op.create_table(
        "jobs",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        *owner(),
        sa.Column("status", sa.String(16), nullable=False),
        timestamp("created_at", nullable=False),
        timestamp("started_at"),
        timestamp("finished_at"),
        timestamp("updated_at", nullable=False),
        sa.Column("trace_id", sa.String(32)),
        sa.Column("schedule_id", sa.String(32)),
        timestamp("scheduled_for"),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("retry_of", sa.String(32)),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False),
        sa.Column("message", sa.String(400), nullable=False),
        sa.Column("error_class", sa.String(32)),
        sa.Column("result", sa.Text()),
        sa.Column("lease_owner", sa.String(32)),
        timestamp("lease_expires_at"),
        timestamp("heartbeat_at"),
        sa.PrimaryKeyConstraint("id", name="pk_jobs"),
        sa.ForeignKeyConstraint(
            ["schedule_id"], ["schedules.id"], name="fk_jobs_schedule_id_schedules", ondelete="SET NULL"
        ),
        sa.UniqueConstraint("schedule_id", "scheduled_for", name="uq_jobs_schedule_id_scheduled_for"),
    )
    op.create_index("ix_jobs_status_created", "jobs", ["status", "created_at"])
    op.create_index("ix_jobs_owner_created", "jobs", ["portal", "actor_key", "created_at"])
    op.create_index("ix_jobs_status_lease", "jobs", ["status", "lease_expires_at"])

    gates = op.create_table(
        "admission_gates",
        sa.Column("name", sa.String(32), nullable=False),
        sa.PrimaryKeyConstraint("name", name="pk_admission_gates"),
    )
    # The row that job and schedule admission lock before counting and inserting.
    op.bulk_insert(gates, [{"name": "work"}])

    op.create_table(
        "retention_runs",
        sa.Column("id", sa.String(32), nullable=False),
        timestamp("ran_at", nullable=False),
        sa.Column("policy", sa.String(400), nullable=False),
        sa.Column("traces_deleted", sa.Integer(), nullable=False),
        sa.Column("jobs_deleted", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_retention_runs"),
    )
    op.create_index("ix_retention_runs_ran_at", "retention_runs", ["ran_at"])


def downgrade() -> None:
    op.drop_table("retention_runs")
    op.drop_table("admission_gates")
    op.drop_table("jobs")
    op.drop_table("schedules")
    op.drop_table("trace_steps")
    op.drop_table("traces")
