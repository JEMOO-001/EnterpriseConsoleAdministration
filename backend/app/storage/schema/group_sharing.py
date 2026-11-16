"""Operation-record tables for group sharing."""

from sqlalchemy import (
    Column,
    ForeignKey,
    Index,
    String,
    Table,
    Text,
)

from app.storage.schema.common import (
    ID_LENGTH,
    PORTAL_LENGTH,
    UTCDateTime,
    _owner_columns,
    metadata,
)

# Independent of receipt cleanup: consumed sharing originals and item fences never expire.
group_sharing_previews = Table(
    "group_sharing_previews",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("session_ref", String(64), nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("expires_at", UTCDateTime(), nullable=False),
    Column("original_ref", String(64), nullable=False),
    Column("payload", Text, nullable=False),
    Index("ix_group_sharing_previews_owner", "portal", "actor_key"),
)

group_sharing_actions = Table(
    "group_sharing_actions",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("item_id", String(32), nullable=False),
    Column("group_id", String(32), nullable=False),
    Column("recovery_of", String(ID_LENGTH), ForeignKey("group_sharing_actions.id"), unique=True),
    Column("preview_id", String(ID_LENGTH), unique=True),
    Column("session_ref", String(64)),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("expires_at", UTCDateTime()),
    Column("original_ref", String(64)),
    Column("payload", Text),
    Column("state", String(16), nullable=False),
    Column("claimed_at", UTCDateTime()),
    Column("intent_at", UTCDateTime()),
    Column("completed_at", UTCDateTime()),
    Column("receipt", String(16)),
    Index("ix_group_sharing_actions_owner", "portal", "actor_key", "created_at"),
)

group_sharing_item_fences = Table(
    "group_sharing_item_fences",
    metadata,
    Column("portal", String(PORTAL_LENGTH), primary_key=True),
    Column("item_id", String(32), primary_key=True),
    Column(
        "action_id", String(ID_LENGTH), ForeignKey("group_sharing_actions.id"), nullable=False, unique=True
    ),
)

# In-Console approvals (2026-11-16): the signed-in operator's recorded approval
# for one exact (portal, username, item, group, operation) sharing change. An
# approval is the in-Console equivalent of one .env grant line: it authorizes
# the grant check, never evidence, ownership, or the fence. Revoking sets
# revoked_at; the row stays as the audit record and never touches Portal state.
group_sharing_approvals = Table(
    "group_sharing_approvals",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("item_id", String(32), nullable=False),
    Column("group_id", String(32), nullable=False),
    Column("operation", String(16), nullable=False),
    Column("item_title", String(256)),
    Column("group_title", String(256)),
    Column("preview_id", String(ID_LENGTH)),
    Column("request_id", String(ID_LENGTH)),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("revoked_at", UTCDateTime()),
    Index("ix_group_sharing_approvals_owner", "portal", "actor_key"),
)
