"""Durable in-Console sharing approvals: one exact scope per row, revocable.

An approval is the in-Console equivalent of one .env grant line. Recording one
never authorizes a change by itself: the grant check reads live approvals
alongside .env grants, and evidence, ownership, and the per-item fence still
apply. Revoking sets revoked_at; the row stays as the audit record.
"""

from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy import Table, and_, case, func, insert, select, update
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import BooleanClauseList

from app.content.sharing_approval_models import ApprovalKey, SharingApprovalRecord
from app.content.sharing_evidence import selected_id, text
from app.core.config_models import SharingOperation
from app.inventory.targets import TrustedTarget
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor, new_id
from app.storage.database import Database, StorageUnavailable, shielded
from app.storage.schema import group_sharing_approvals as approvals

MAX_APPROVALS_OWNER = 256
MAX_APPROVALS_GLOBAL = 2048
PAGE_SIZE = 100


def _actor(actor: Actor) -> None:
    if (
        not isinstance(actor, Actor)
        or TrustedTarget(actor.portal).base_url != actor.portal
        or len(actor.portal) > 512
    ):
        raise ValueError("A canonical verified actor is required.")
    text(actor.username, 128)


def _owner(table: Table, actor: Actor) -> BooleanClauseList:
    return and_(table.c.portal == actor.portal, table.c.actor_key == actor.key)


def _scope(item_id: str, group_id: str, operation: str) -> None:
    selected_id(item_id)
    selected_id(group_id)
    if operation not in ("share", "unshare"):
        raise ValueError("An approval covers one exact share or unshare operation.")


def _titles(item_title: str | None, group_title: str | None) -> tuple[str | None, str | None]:
    return (
        text(item_title, 256) if item_title is not None else None,
        text(group_title, 256) if group_title is not None else None,
    )


def _record(row: Row) -> SharingApprovalRecord:
    try:
        selected_id(row.id)
        _actor(Actor(row.portal, row.actor))
        _scope(row.item_id, row.group_id, row.operation)
        if row.actor_key != row.actor or row.created_at.tzinfo is None:
            raise ValueError("Invalid owner or time.")
        if row.revoked_at is not None and (row.revoked_at.tzinfo is None or row.revoked_at < row.created_at):
            raise ValueError("Invalid revocation time.")
        item_title, group_title = _titles(row.item_title, row.group_title)
        preview_id = selected_id(row.preview_id) if row.preview_id is not None else None
        request_id = selected_id(row.request_id) if row.request_id is not None else None
        return SharingApprovalRecord(
            row.id,
            row.portal,
            row.actor,
            row.item_id,
            row.group_id,
            row.operation,
            item_title,
            group_title,
            preview_id,
            request_id,
            row.created_at,
            row.revoked_at,
        )
    except (ValueError, TypeError, AttributeError, ValidationError, OverflowError, RecursionError):
        raise StorageUnavailable() from None


class GroupSharingApprovalStore:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def record(
        self,
        actor: Actor,
        item_id: str,
        group_id: str,
        operation: SharingOperation,
        *,
        item_title: str | None = None,
        group_title: str | None = None,
        preview_id: str | None = None,
        request_id: str | None = None,
    ) -> SharingApprovalRecord:
        """Record one exact approval, idempotently: a live row is returned, not duplicated."""
        _actor(actor)
        _scope(item_id, group_id, operation)
        item_title, group_title = _titles(item_title, group_title)
        if preview_id is not None:
            selected_id(preview_id)
        if request_id is not None:
            selected_id(request_id)

        async def write() -> SharingApprovalRecord:
            async with self._database.transaction() as session:
                await lock_admission(session)
                live = await self._live(session, actor, item_id, group_id, operation)
                if live is not None:
                    await self._fill_links(session, live, item_title, group_title, preview_id, request_id)
                    row = await self._by_id(session, live.id)
                    return _record(row)
                await self._check_capacity(session, actor)
                identifier, now = new_id(), self._now()
                await session.execute(
                    insert(approvals).values(
                        id=identifier,
                        portal=actor.portal,
                        actor=actor.username,
                        actor_key=actor.key,
                        item_id=item_id,
                        group_id=group_id,
                        operation=operation,
                        item_title=item_title,
                        group_title=group_title,
                        preview_id=preview_id,
                        request_id=request_id,
                        created_at=now,
                        revoked_at=None,
                    )
                )
                return SharingApprovalRecord(
                    identifier,
                    actor.portal,
                    actor.username,
                    item_id,
                    group_id,
                    operation,
                    item_title,
                    group_title,
                    preview_id,
                    request_id,
                    now,
                    None,
                )

        return await shielded(write())

    def _now(self) -> datetime:
        return datetime.now(UTC)

    async def _live(
        self, session: AsyncSession, actor: Actor, item_id: str, group_id: str, operation: SharingOperation
    ) -> Row | None:
        return (
            await session.execute(
                select(approvals).where(
                    _owner(approvals, actor),
                    approvals.c.item_id == item_id,
                    approvals.c.group_id == group_id,
                    approvals.c.operation == operation,
                    approvals.c.revoked_at.is_(None),
                )
            )
        ).first()

    async def _by_id(self, session: AsyncSession, identifier: str) -> Row | None:
        return (await session.execute(select(approvals).where(approvals.c.id == identifier))).first()

    async def _fill_links(
        self,
        session: AsyncSession,
        row: Row,
        item_title: str | None,
        group_title: str | None,
        preview_id: str | None,
        request_id: str | None,
    ) -> None:
        values = {}
        for name, value in (
            ("item_title", item_title),
            ("group_title", group_title),
            ("preview_id", preview_id),
            ("request_id", request_id),
        ):
            if value is not None and getattr(row, name) is None:
                values[name] = value
        if values:
            await session.execute(update(approvals).where(approvals.c.id == row.id).values(**values))

    async def _check_capacity(self, session: AsyncSession, actor: Actor) -> None:
        # One aggregate query: the owner count is a conditional sum over live
        # rows, the global count is a count of live rows.
        owner_live, global_live = (
            await session.execute(
                select(
                    func.coalesce(func.sum(case((_owner(approvals, actor), 1), else_=0)), 0),
                    func.count(),
                )
                .select_from(approvals)
                .where(approvals.c.revoked_at.is_(None))
            )
        ).one()
        for count, limit in ((owner_live, MAX_APPROVALS_OWNER), (global_live, MAX_APPROVALS_GLOBAL)):
            if count >= limit:
                raise OperationsError(
                    429,
                    "GROUP_SHARING_APPROVAL_CAPACITY",
                    "Too many sharing approvals are recorded.",
                )

    async def approved_keys(self, actor: Actor) -> frozenset[ApprovalKey]:
        """Live approval scopes for one actor: the grant check reads these."""
        _actor(actor)
        async with self._database.transaction() as session:
            rows = (
                await session.execute(
                    select(approvals.c.item_id, approvals.c.group_id, approvals.c.operation).where(
                        _owner(approvals, actor),
                        approvals.c.revoked_at.is_(None),
                    )
                )
            ).all()
        return frozenset(
            (actor.portal, actor.username, row.item_id, row.group_id, row.operation) for row in rows
        )

    async def list_for_actor(self, actor: Actor) -> tuple[tuple[SharingApprovalRecord, ...], bool]:
        """All approvals for one actor, newest first, including revoked rows."""
        _actor(actor)
        async with self._database.transaction() as session:
            rows = (
                await session.execute(
                    select(approvals)
                    .where(_owner(approvals, actor))
                    .order_by(approvals.c.created_at.desc(), approvals.c.id.desc())
                    .limit(PAGE_SIZE + 1)
                )
            ).all()
        limited = len(rows) > PAGE_SIZE
        return tuple(_record(row) for row in rows[:PAGE_SIZE]), limited

    async def revoke(self, actor: Actor, identifier: str) -> SharingApprovalRecord:
        """Revoke one approval: further previews/applies for its tuple are refused."""
        _actor(actor)
        selected_id(identifier)

        async def write() -> SharingApprovalRecord:
            async with self._database.transaction() as session:
                await lock_admission(session)
                row = (
                    await session.execute(
                        select(approvals).where(
                            approvals.c.id == identifier,
                            _owner(approvals, actor),
                        )
                    )
                ).first()
                if row is None:
                    raise not_found()
                record = _record(row)
                if record.revoked:
                    return record
                now = self._now()
                await session.execute(
                    update(approvals)
                    .where(approvals.c.id == identifier, approvals.c.revoked_at.is_(None))
                    .values(revoked_at=now)
                )
                return SharingApprovalRecord(
                    record.id,
                    record.portal,
                    record.actor,
                    record.item_id,
                    record.group_id,
                    record.operation,
                    record.item_title,
                    record.group_title,
                    record.preview_id,
                    record.request_id,
                    record.created_at,
                    now,
                )

        return await shielded(write())

    async def attach(
        self,
        actor: Actor,
        item_id: str,
        group_id: str,
        operation: SharingOperation,
        *,
        preview_id: str | None = None,
        request_id: str | None = None,
    ) -> None:
        """Attach a preview/request id to the live approval for one exact scope, if any."""
        _actor(actor)
        _scope(item_id, group_id, operation)

        async def write() -> None:
            async with self._database.transaction() as session:
                await lock_admission(session)
                live = await self._live(session, actor, item_id, group_id, operation)
                if live is not None:
                    await self._fill_links(session, live, None, None, preview_id, request_id)

        await shielded(write())

    async def record_pair(
        self,
        actor: Actor,
        item_id: str,
        group_id: str,
        *,
        item_title: str | None = None,
        group_title: str | None = None,
    ) -> tuple[SharingApprovalRecord, SharingApprovalRecord]:
        """Record the share AND unshare approvals for one item and group.

        A governed preview has always required both legs (the unshare leg is
        the recovery capacity for the share), and the .env workflow always
        wrote the pair. The Console tick records the same pair as two separate
        per-operation records; each can be revoked independently.
        """
        share = await self.record(
            actor, item_id, group_id, "share", item_title=item_title, group_title=group_title
        )
        unshare = await self.record(
            actor, item_id, group_id, "unshare", item_title=item_title, group_title=group_title
        )
        return share, unshare
