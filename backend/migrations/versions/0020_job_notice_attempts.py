"""Permanent owned original job-notice apply requests."""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0020_job_notice_attempts"
down_revision = "0019_job_failure_notices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "job_notice_attempts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.create_index(
        "ix_job_notice_attempts_owner", "job_notice_attempts", ["portal", "actor_key", "requested_at"]
    )


def refuse_duties(bind) -> None:
    import_module("migrations.versions.0019_job_failure_notices").refuse_duties(bind)
    if bind.execute(sa.select(sa.func.count()).select_from(sa.table("job_notice_attempts"))).scalar_one():
        raise RuntimeError("A downgrade must not discard permanent job request duties.")


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Permanent job request duties require an inspected online downgrade.")
    refuse_duties(op.get_bind())
    op.drop_index("ix_job_notice_attempts_owner", table_name="job_notice_attempts")
    op.drop_table("job_notice_attempts")
