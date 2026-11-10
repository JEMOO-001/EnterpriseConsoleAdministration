"""Bounded evaluation request history and receipt-lifetime once-only claims."""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0021_evaluation_requests"
down_revision = "0020_job_notice_attempts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evaluation_request_claims",
        sa.Column(
            "id", sa.String(32), sa.ForeignKey("alert_previews.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("witness", sa.String(64), nullable=False),
    )
    op.create_table(
        "evaluation_requests",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.create_index(
        "ix_evaluation_requests_owner", "evaluation_requests", ["portal", "actor_key", "requested_at"]
    )


def refuse_duties(bind) -> None:
    import_module("migrations.versions.0020_job_notice_attempts").refuse_duties(bind)
    for name in ("evaluation_requests", "evaluation_request_claims"):
        if bind.execute(sa.select(sa.func.count()).select_from(sa.table(name))).scalar_one():
            raise RuntimeError("A downgrade must not discard evaluation request duties.")


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Evaluation request duties require an inspected online downgrade.")
    refuse_duties(op.get_bind())
    op.drop_index("ix_evaluation_requests_owner", table_name="evaluation_requests")
    op.drop_table("evaluation_requests")
    op.drop_table("evaluation_request_claims")
