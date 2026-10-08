"""Private, projected Enterprise inventory snapshots.

Revision ID: 0002_inventory_snapshots
Revises: 0001_operation_records
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_inventory_snapshots"
down_revision = "0001_operation_records"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("INSERT INTO admission_gates (name) VALUES ('inventory')"))
    op.create_table(
        "inventory_snapshots",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("report", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_inventory_snapshots"),
    )
    op.create_index(
        "ix_inventory_snapshots_owner_checked", "inventory_snapshots", ["portal", "actor_key", "checked_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_inventory_snapshots_owner_checked", table_name="inventory_snapshots")
    op.drop_table("inventory_snapshots")
    op.execute(sa.text("DELETE FROM admission_gates WHERE name = 'inventory'"))
