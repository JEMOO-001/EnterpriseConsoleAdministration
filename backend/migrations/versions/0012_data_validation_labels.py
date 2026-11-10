"""Additive configured display labels for Data Store validation actions.

Rows saved before this revision keep NULL labels and are shown with their recorded alias;
labels are never backfilled from current configuration.

Revision ID: 0012_data_validation_labels
Revises: 0011_data_validation_actions
"""

import sqlalchemy as sa
from alembic import op

revision = "0012_data_validation_labels"
down_revision = "0011_data_validation_actions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("data_validation_actions", sa.Column("source_label", sa.String(80)))
    op.add_column("data_validation_actions", sa.Column("selector_label", sa.String(80)))


def downgrade() -> None:
    # Dropping labels loses only display text; every action, claim and intent row is kept.
    with op.batch_alter_table("data_validation_actions") as batch:
        batch.drop_column("selector_label")
        batch.drop_column("source_label")
