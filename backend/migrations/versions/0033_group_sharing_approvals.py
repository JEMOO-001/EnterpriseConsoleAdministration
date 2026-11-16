"""In-Console approvals for governed group sharing (2026-11-16).

One row is the in-Console equivalent of one .env grant line: the signed-in
operator's recorded approval for one exact (portal, username, item, group,
operation) change. Approvals authorize the grant check only; they never bypass
evidence, ownership, or the per-item fence. Revoking a row blocks further
previews/applies for its tuple and never touches Portal sharing state.
"""

import sqlalchemy as sa
from alembic import op

revision = "0033_group_sharing_approvals"
down_revision = "0032_webhook_secret_not_stored"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "group_sharing_approvals",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("portal", sa.String(512), nullable=False),
        sa.Column("actor_key", sa.String(128), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("item_id", sa.String(32), nullable=False),
        sa.Column("group_id", sa.String(32), nullable=False),
        sa.Column("operation", sa.String(16), nullable=False),
        sa.Column("item_title", sa.String(256)),
        sa.Column("group_title", sa.String(256)),
        sa.Column("preview_id", sa.String(32)),
        sa.Column("request_id", sa.String(32)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_group_sharing_approvals_owner", "group_sharing_approvals", ["portal", "actor_key"])


def downgrade() -> None:
    # Approvals are permissions, not recovery duties: dropping the table only
    # removes the in-Console grant equivalent, so future previews fall back to
    # .env grants. Saved sharing originals, fences, and receipts are untouched.
    op.drop_index("ix_group_sharing_approvals_owner", table_name="group_sharing_approvals")
    op.drop_table("group_sharing_approvals")
