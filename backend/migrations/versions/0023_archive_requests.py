"""Bounded archive request history and receipt-lifetime once-only claims."""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0023_archive_requests"
down_revision = "0022_maintenance_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "archive_request_claims",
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
        "archive_requests",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.create_index("ix_archive_requests_owner", "archive_requests", ["portal", "actor_key", "requested_at"])


def refuse_duties(bind) -> None:
    import_module("migrations.versions.0022_maintenance_requests").refuse_duties(bind)
    for name in ("archive_requests", "archive_request_claims"):
        if bind.execute(sa.select(sa.func.count()).select_from(sa.table(name))).scalar_one():
            raise RuntimeError("A downgrade must not discard archive request duties.")


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Archive request duties require an inspected online downgrade.")
    refuse_duties(op.get_bind())
    op.drop_index("ix_archive_requests_owner", table_name="archive_requests")
    op.drop_table("archive_requests")
    op.drop_table("archive_request_claims")
