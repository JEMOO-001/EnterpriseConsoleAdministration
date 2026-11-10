"""Nonblocking optional job request history with once-only receipt-lifetime claims."""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0026_job_request_claims"
down_revision = "0025_certificate_notices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "job_notice_claims",
        sa.Column(
            "id", sa.String(32), sa.ForeignKey("alert_previews.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("witness", sa.String(64), nullable=False),
    )


def refuse_duties(bind) -> None:
    import_module("migrations.versions.0025_certificate_notices").refuse_duties(bind)
    if bind.execute(sa.select(sa.func.count()).select_from(sa.table("job_notice_claims"))).scalar_one():
        raise RuntimeError("A downgrade must not discard consumed job request claims.")


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Job request claims require an inspected online downgrade.")
    refuse_duties(op.get_bind())
    op.drop_table("job_notice_claims")
