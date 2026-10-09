"""Private fixed performance probe observations.

Revision ID: 0006_performance_probes
Revises: 0005_metric_collections
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_performance_probes"
down_revision = "0005_metric_collections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "performance_probe_results",
        sa.Column("trace_id", sa.String(32), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["trace_id"],
            ["traces.id"],
            name="fk_performance_probe_results_trace_id_traces",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("trace_id", name="pk_performance_probe_results"),
    )


def downgrade() -> None:
    op.drop_table("performance_probe_results")
