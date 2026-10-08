"""Canonical private native usage and retained UTC buckets.

Revision ID: 0004_usage_history
Revises: 0003_monitoring_collections
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_usage_history"
down_revision = "0003_monitoring_collections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "usage_history_series",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("source", sa.String(48), nullable=False),
        sa.Column("source_ref", sa.String(64), nullable=False),
        sa.Column("report_ref", sa.String(23), nullable=False),
        sa.Column("resource_ref", sa.String(25), nullable=False),
        sa.Column("metric", sa.String(32), nullable=False),
        sa.Column("unit", sa.String(16), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_usage_history_series"),
        sa.UniqueConstraint(
            "portal",
            "actor_key",
            "source",
            "source_ref",
            "report_ref",
            "resource_ref",
            "metric",
            name=op.f(
                "uq_usage_history_series_portal_actor_key_source_source_ref_report_ref_resource_ref_metric"
            ),
        ),
    )
    op.create_index(
        "ix_usage_history_series_owner_observed",
        "usage_history_series",
        ["portal", "actor_key", "observed_at"],
    )
    op.create_table(
        "usage_native_slices",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("series_id", sa.String(32), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_usage_native_slices"),
        sa.ForeignKeyConstraint(
            ["series_id"],
            ["usage_history_series.id"],
            ondelete="CASCADE",
            name="fk_usage_native_slices_series_id_usage_history_series",
        ),
        sa.UniqueConstraint("series_id", "end_at", name="uq_usage_native_slices_series_id_end_at"),
    )
    op.create_index("ix_usage_native_slices_end", "usage_native_slices", ["end_at"])
    op.create_table(
        "usage_history_buckets",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("series_id", sa.String(32), nullable=False),
        sa.Column("resolution", sa.String(16), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_usage_history_buckets"),
        sa.ForeignKeyConstraint(
            ["series_id"],
            ["usage_history_series.id"],
            ondelete="CASCADE",
            name="fk_usage_history_buckets_series_id_usage_history_series",
        ),
        sa.UniqueConstraint(
            "series_id", "resolution", "end_at", name="uq_usage_history_buckets_series_id_resolution_end_at"
        ),
    )
    op.create_index("ix_usage_history_buckets_end", "usage_history_buckets", ["end_at"])


def downgrade() -> None:
    op.drop_index("ix_usage_history_buckets_end", table_name="usage_history_buckets")
    op.drop_table("usage_history_buckets")
    op.drop_index("ix_usage_native_slices_end", table_name="usage_native_slices")
    op.drop_table("usage_native_slices")
    op.drop_index("ix_usage_history_series_owner_observed", table_name="usage_history_series")
    op.drop_table("usage_history_series")
