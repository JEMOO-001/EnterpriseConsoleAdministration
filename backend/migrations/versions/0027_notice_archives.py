"""Immutable notice archive membership, audit and nonblocking request recovery."""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0027_notice_archives"
down_revision = "0026_job_request_claims"
branch_labels = None
depends_on = None


def owner_columns():
    return (
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
    )


def upgrade() -> None:
    op.create_table(
        "notice_archives",
        sa.Column("id", sa.String(32), primary_key=True),
        *owner_columns(),
        sa.Column("family", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.UniqueConstraint("portal", "actor_key", "family", "revision"),
    )
    op.create_index(
        "ix_notice_archives_owner", "notice_archives", ["portal", "actor_key", "family", "archived_at"]
    )
    for name, source in (
        ("job_notice_archive_members", "job_failure_notices"),
        ("certificate_notice_archive_members", "certificate_notices"),
    ):
        op.create_table(
            name,
            sa.Column("notice_id", sa.String(32), sa.ForeignKey(source + ".id"), primary_key=True),
            sa.Column("archive_id", sa.String(32), sa.ForeignKey("notice_archives.id"), nullable=False),
        )
    op.create_table(
        "notice_archive_claims",
        sa.Column(
            "id", sa.String(32), sa.ForeignKey("alert_previews.id", ondelete="CASCADE"), primary_key=True
        ),
        *owner_columns(),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("witness", sa.String(64), nullable=False),
    )
    op.create_table(
        "notice_archive_requests",
        sa.Column("id", sa.String(32), primary_key=True),
        *owner_columns(),
        sa.Column("family", sa.String(16), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.create_index(
        "ix_notice_archive_requests_owner",
        "notice_archive_requests",
        ["portal", "actor_key", "family", "requested_at"],
    )


def refuse_duties(bind) -> None:
    """Inspect all existing duties before any later revision starts downgrade DDL."""
    import_module("migrations.versions.0026_job_request_claims").refuse_duties(bind)
    for name in (
        "notice_archives",
        "job_notice_archive_members",
        "certificate_notice_archive_members",
        "notice_archive_claims",
        "notice_archive_requests",
    ):
        if bind.execute(sa.select(sa.func.count()).select_from(sa.table(name))).scalar_one():
            raise RuntimeError("A downgrade must not discard private notice archive duties.")
    previews = sa.table("alert_previews", sa.column("kind"))
    if bind.execute(
        sa.select(sa.func.count()).select_from(previews).where(previews.c.kind == "notice_archive")
    ).scalar_one():
        raise RuntimeError("A downgrade must not discard private notice archive receipts.")


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Notice archive duties require an inspected online downgrade.")
    refuse_duties(op.get_bind())
    op.drop_index("ix_notice_archive_requests_owner", table_name="notice_archive_requests")
    op.drop_table("notice_archive_requests")
    op.drop_table("notice_archive_claims")
    op.drop_table("certificate_notice_archive_members")
    op.drop_table("job_notice_archive_members")
    op.drop_index("ix_notice_archives_owner", table_name="notice_archives")
    op.drop_table("notice_archives")
