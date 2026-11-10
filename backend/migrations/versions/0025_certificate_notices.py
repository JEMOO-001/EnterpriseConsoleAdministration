"""Private certificate notices and bounded nonblocking original request recovery."""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0025_certificate_notices"
down_revision = "0024_incident_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "certificate_notices",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("dedupe_key", sa.String(64), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.UniqueConstraint("portal", "actor_key", "dedupe_key"),
    )
    op.create_index(
        "ix_certificate_notices_owner", "certificate_notices", ["portal", "actor_key", "evaluated_at"]
    )
    op.create_table(
        "certificate_notice_claims",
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
        "certificate_notice_requests",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.create_index(
        "ix_certificate_notice_requests_owner",
        "certificate_notice_requests",
        ["portal", "actor_key", "requested_at"],
    )


def refuse_duties(bind) -> None:
    import_module("migrations.versions.0024_incident_requests").refuse_duties(bind)
    for name in ("certificate_notices", "certificate_notice_requests", "certificate_notice_claims"):
        if bind.execute(sa.select(sa.func.count()).select_from(sa.table(name))).scalar_one():
            raise RuntimeError("A downgrade must not discard certificate notice duties.")


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Certificate notice duties require an inspected online downgrade.")
    refuse_duties(op.get_bind())
    op.drop_index("ix_certificate_notice_requests_owner", table_name="certificate_notice_requests")
    op.drop_table("certificate_notice_requests")
    op.drop_table("certificate_notice_claims")
    op.drop_index("ix_certificate_notices_owner", table_name="certificate_notices")
    op.drop_table("certificate_notices")
