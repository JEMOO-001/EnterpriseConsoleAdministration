"""Webhook signing secrets are never stored: keep only a has-secret flag."""

import sqlalchemy as sa
from alembic import op

revision = "0032_webhook_secret_not_stored"
down_revision = "0031_config_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("webhooks", sa.Column("has_secret", sa.Boolean(), nullable=True))
    op.execute(sa.text("UPDATE webhooks SET has_secret = (secret_digest IS NOT NULL)"))
    with op.batch_alter_table("webhooks") as batch:
        batch.alter_column("has_secret", nullable=False)
        batch.drop_column("secret_digest")


def downgrade() -> None:
    # The digests are unrecoverable by design: re-adding the column restores
    # NULL digests only, and the has-secret flags are lost with the column.
    # Webhooks keep working as dry-run definitions; a secret must be supplied
    # again if sending is ever implemented.
    op.add_column("webhooks", sa.Column("secret_digest", sa.String(64), nullable=True))
    with op.batch_alter_table("webhooks") as batch:
        batch.drop_column("has_secret")
