"""Durable sharing originals, reserved recovery slots and permanent item fences."""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0028_group_sharing_actions"
down_revision = "0027_notice_archives"
branch_labels = None
depends_on = None


def _owner():
    return (
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
    )


def upgrade() -> None:
    op.create_table(
        "group_sharing_previews",
        sa.Column("id", sa.String(32), primary_key=True),
        *_owner(),
        sa.Column("session_ref", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("original_ref", sa.String(64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.create_index("ix_group_sharing_previews_owner", "group_sharing_previews", ["portal", "actor_key"])
    op.create_table(
        "group_sharing_actions",
        sa.Column("id", sa.String(32), primary_key=True),
        *_owner(),
        sa.Column("item_id", sa.String(32), nullable=False),
        sa.Column("group_id", sa.String(32), nullable=False),
        sa.Column("recovery_of", sa.String(32), sa.ForeignKey("group_sharing_actions.id"), unique=True),
        sa.Column("preview_id", sa.String(32), unique=True),
        sa.Column("session_ref", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("original_ref", sa.String(64)),
        sa.Column("payload", sa.Text()),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("claimed_at", sa.DateTime(timezone=True)),
        sa.Column("intent_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("receipt", sa.String(16)),
    )
    op.create_index(
        "ix_group_sharing_actions_owner", "group_sharing_actions", ["portal", "actor_key", "created_at"]
    )
    op.create_table(
        "group_sharing_item_fences",
        sa.Column("portal", sa.String(512), primary_key=True),
        sa.Column("item_id", sa.String(32), primary_key=True),
        sa.Column(
            "action_id", sa.String(32), sa.ForeignKey("group_sharing_actions.id"), nullable=False, unique=True
        ),
    )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Sharing recovery duties require an inspected online downgrade.")
    bind = op.get_bind()
    import_module("migrations.versions.0027_notice_archives").refuse_duties(bind)
    for name in ("group_sharing_previews", "group_sharing_actions", "group_sharing_item_fences"):
        if bind.execute(sa.select(sa.func.count()).select_from(sa.table(name))).scalar_one():
            raise RuntimeError("A downgrade must not discard governed sharing recovery duties.")
    op.drop_table("group_sharing_item_fences")
    op.drop_index("ix_group_sharing_actions_owner", table_name="group_sharing_actions")
    op.drop_table("group_sharing_actions")
    op.drop_index("ix_group_sharing_previews_owner", table_name="group_sharing_previews")
    op.drop_table("group_sharing_previews")
