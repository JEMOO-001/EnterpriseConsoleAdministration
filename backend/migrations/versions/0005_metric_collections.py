"""Private native database and Windows/IIS snapshots.

Revision ID: 0005_metric_collections
Revises: 0004_usage_history
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_metric_collections"
down_revision = "0004_usage_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("INSERT INTO admission_gates (name) VALUES ('metrics')"))
    op.create_table(
        "metric_collections",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("source", sa.String(48), nullable=False),
        sa.Column("source_fingerprint", sa.String(64), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("oldest_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("report", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_metric_collections"),
    )
    op.create_index(
        "ix_metric_collections_owner_source_collected",
        "metric_collections",
        ["portal", "actor_key", "kind", "source", "source_fingerprint", "collected_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_metric_collections_owner_source_collected", table_name="metric_collections")
    op.drop_table("metric_collections")
    op.execute(sa.text("DELETE FROM admission_gates WHERE name = 'metrics'"))
