"""Private projected log and raw usage collection snapshots.

Revision ID: 0003_monitoring_collections
Revises: 0002_inventory_snapshots
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_monitoring_collections"
down_revision = "0002_inventory_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("INSERT INTO admission_gates (name) VALUES ('monitoring')"))
    op.create_table(
        "monitoring_collections",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("source", sa.String(48), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("oldest_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("report", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_monitoring_collections"),
    )
    op.create_index(
        "ix_monitoring_collections_owner_source_checked",
        "monitoring_collections",
        ["portal", "actor_key", "kind", "source", "checked_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_monitoring_collections_owner_source_checked", table_name="monitoring_collections")
    op.drop_table("monitoring_collections")
    op.execute(sa.text("DELETE FROM admission_gates WHERE name = 'monitoring'"))
