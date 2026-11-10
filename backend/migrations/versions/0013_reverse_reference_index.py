"""Private item-ID reverse-reference index and its admission gate.

Rows hold item IDs, closed codes, Portal created/modified integers, times and counts only.
Downgrade drops the private index; it records no obligation, so nothing else is lost.

Revision ID: 0013_reverse_reference_index
Revises: 0012_data_validation_labels
"""

import sqlalchemy as sa
from alembic import op

revision = "0013_reverse_reference_index"
down_revision = "0012_data_validation_labels"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reference_runs",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("blocked_reason", sa.String(16)),
        sa.Column("cursor_created_ms", sa.BigInteger(), nullable=False),
        sa.Column("cursor_offset", sa.Integer(), nullable=False),
        sa.Column("tie_uncertain", sa.Boolean(), nullable=False),
        sa.Column("pages_completed", sa.Integer(), nullable=False),
        sa.Column("parsed_sources", sa.Integer(), nullable=False),
        sa.Column("limited_sources", sa.Integer(), nullable=False),
        sa.Column("unsupported_sources", sa.Integer(), nullable=False),
        sa.Column("unreadable_sources", sa.Integer(), nullable=False),
        sa.Column("edge_count", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name="pk_reference_runs"),
        sa.UniqueConstraint("portal", "actor_key", name="uq_reference_runs_portal_actor_key"),
    )
    op.create_index("ix_reference_runs_updated", "reference_runs", ["updated_at"])
    op.create_table(
        "reference_sources",
        sa.Column("run_id", sa.String(32), nullable=False),
        sa.Column("source_id", sa.String(32), nullable=False),
        sa.Column("type_code", sa.String(24), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("created_ms", sa.BigInteger(), nullable=False),
        sa.Column("modified_ms", sa.BigInteger()),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["reference_runs.id"],
            name="fk_reference_sources_run_id_reference_runs",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "source_id", name="pk_reference_sources"),
    )
    op.create_table(
        "reference_edges",
        sa.Column("run_id", sa.String(32), nullable=False),
        sa.Column("source_id", sa.String(32), nullable=False),
        sa.Column("target_id", sa.String(32), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["reference_runs.id"],
            name="fk_reference_edges_run_id_reference_runs",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "source_id", "target_id", name="pk_reference_edges"),
    )
    op.create_index("ix_reference_edges_target", "reference_edges", ["run_id", "target_id", "source_id"])
    op.execute(sa.text("INSERT INTO admission_gates (name) VALUES ('references')"))


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM admission_gates WHERE name = 'references'"))
    op.drop_index("ix_reference_edges_target", table_name="reference_edges")
    op.drop_table("reference_edges")
    op.drop_table("reference_sources")
    op.drop_index("ix_reference_runs_updated", table_name="reference_runs")
    op.drop_table("reference_runs")
