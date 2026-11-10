"""Bounded public/job maintenance request history with once-only receipt claims."""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0022_maintenance_requests"
down_revision = "0021_evaluation_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "maintenance_request_claims",
        sa.Column(
            "id", sa.String(32), sa.ForeignKey("alert_previews.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("family", sa.String(16), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("witness", sa.String(64), nullable=False),
    )
    op.create_table(
        "maintenance_requests",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("family", sa.String(16), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.create_index(
        "ix_maintenance_requests_owner",
        "maintenance_requests",
        ["portal", "actor_key", "family", "requested_at"],
    )


def refuse_duties(bind) -> None:
    import_module("migrations.versions.0021_evaluation_requests").refuse_duties(bind)
    for name in ("maintenance_requests", "maintenance_request_claims"):
        if bind.execute(sa.select(sa.func.count()).select_from(sa.table(name))).scalar_one():
            raise RuntimeError("A downgrade must not discard maintenance request duties.")


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Maintenance request duties require an inspected online downgrade.")
    refuse_duties(op.get_bind())
    op.drop_index("ix_maintenance_requests_owner", table_name="maintenance_requests")
    op.drop_table("maintenance_requests")
    op.drop_table("maintenance_request_claims")
