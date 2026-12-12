"""Short owned storage units; no native dispatch, background recovery or public API."""

import re
from collections.abc import Callable
from datetime import timedelta

from app.core.clock import Clock
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_identity import LogDebugInspection
from app.monitoring.logs.log_debug_reconciliation import LogDebugRecheck
from app.monitoring.logs.log_debug_records import LogDebugDispatchReceipt, LogDebugRecord
from app.monitoring.logs.log_debug_repository import LogDebugRepository
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor, new_id
from app.storage.database import Database, shielded

PREVIEW_SECONDS = 120


def _actor(actor: Actor) -> Actor:
    try:
        portal = TrustedTarget(actor.portal).base_url
        if (
            len(portal) > 512
            or not 1 <= len(actor.username) <= 128
            or not actor.username.isprintable()
            or actor.username != actor.username.strip()
        ):
            raise ValueError("Invalid verified actor.")
        return Actor(portal, actor.username)
    except (ValueError, AttributeError, TypeError):
        raise OperationsError(
            403, "LOG_DEBUG_NOT_AUTHORIZED", "A valid verified operator is required."
        ) from None


def _session_ref(value: str) -> str:
    # Supplied only by a future backend admission service, never taken from browser input.
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise OperationsError(
            422, "LOG_DEBUG_SESSION_CONTEXT_INVALID", "Original backend session context is required."
        )
    return value


def _action_id(value: str) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{32}", value) is None:
        raise not_found()
    return value


class LogDebugStore:
    """Private durable logging state and admitted recheck foundation only.

    The caller must admit current Console grants, original session, native source
    and separately configured restoration setup. confirm repeats that admission
    around storage. A reservation records a possible recovery duty before dispatch;
    it proves neither a native change nor automatic restoration. Only a fresh
    baseline confirmation releases a dispatched action's lock. An expired reservation
    with proven zero intent can instead complete as not_applied. Never persist a browser credential.
    """

    def __init__(self, database: Database, *, clock: Clock | None = None):
        self._database, self._clock = database, clock or Clock()
        self._repository = LogDebugRepository()

    async def create_preview(
        self, actor: Actor, session_ref: str, inspection: LogDebugInspection, *, confirm: Callable[[], None]
    ) -> LogDebugRecord:
        confirm()
        actor, session_ref = _actor(actor), _session_ref(session_ref)
        if inspection.baseline.level == "FINE":
            raise OperationsError(
                409, "LOG_DEBUG_ALREADY_FINE", "FINE logging is already enabled on this source."
            )
        now = self._clock.now()
        record = LogDebugRecord(
            id=new_id(),
            portal=actor.portal,
            username=actor.username,
            session_ref=session_ref,
            source=inspection.baseline.source,
            baseline=inspection.baseline.snapshot(),
            identity=inspection.identity,
            captured_at=inspection.checked_at,
            created_at=now,
            expires_at=now + timedelta(seconds=PREVIEW_SECONDS),
            updated_at=now,
            state="preview",
            version=0,
        )

        async def write() -> LogDebugRecord:
            async with self._database.transaction() as session:
                confirm()
                await self._repository.create(session, record, self._clock.now)
                confirm()
            return record

        result = await shielded(write())
        confirm()
        return result

    async def reserve(
        self,
        actor: Actor,
        action_id: str,
        session_ref: str,
        inspection: LogDebugInspection,
        *,
        confirm: Callable[[], None],
    ) -> LogDebugRecord:
        confirm()
        actor, action_id, session_ref = _actor(actor), _action_id(action_id), _session_ref(session_ref)

        async def write() -> LogDebugRecord:
            async with self._database.transaction() as session:
                confirm()
                result = await self._repository.reserve(
                    session, actor, action_id, session_ref, inspection, self._clock.now
                )
                confirm()
            return result

        result = await shielded(write())
        confirm()
        return result

    async def owned(self, actor: Actor, action_id: str, *, confirm: Callable[[], None]) -> LogDebugRecord:
        confirm()
        actor, action_id = _actor(actor), _action_id(action_id)
        async with self._database.transaction() as session:
            result = await self._repository.owned(session, actor, action_id)
            confirm()
        if result is None:
            raise not_found()
        confirm()
        return result

    async def abandon_reservation(self, expected: LogDebugRecord, *, portal: str) -> LogDebugRecord:
        """Private local cleanup; neither native proof nor a browser mutation capability.

        The caller supplies its configured canonical tenant and previously loaded
        record. No expired browser credential is needed to prove zero dispatch intent.
        This must not be exposed as an unauthenticated public endpoint.
        """
        if not isinstance(expected, LogDebugRecord):
            raise not_found()
        try:
            if TrustedTarget(portal).base_url != portal or expected.portal != portal:
                raise ValueError("Different recovery tenant.")
        except (ValueError, TypeError, AttributeError):
            raise not_found() from None
        actor = _actor(Actor(expected.portal, expected.username))

        async def write() -> LogDebugRecord:
            async with self._database.transaction() as session:
                return await self._repository.abandon_reservation(session, actor, expected, self._clock.now)

        return await shielded(write())

    async def expired_reservations(self, portal: str, *, limit: int = 4) -> tuple[LogDebugRecord, ...]:
        """Read one small cleanup page; successful cleanup removes it from selection.

        Selection confers no permission to release a lock. Abandonment independently
        revalidates exact current facts after SQL admission, including expiry.
        """
        try:
            if TrustedTarget(portal).base_url != portal or type(limit) is not int or not 1 <= limit <= 4:
                raise ValueError("Invalid cleanup query.")
        except (ValueError, TypeError, AttributeError):
            raise OperationsError(
                422, "LOG_DEBUG_RECOVERY_QUERY_INVALID", "Use a valid bounded recovery query."
            ) from None
        async with self._database.transaction() as session:
            return await self._repository.expired_reservations(session, portal, limit, self._clock.now)

    async def begin_dispatch(
        self,
        actor: Actor,
        action_id: str,
        session_ref: str,
        inspection: LogDebugInspection,
        *,
        confirm: Callable[[], None],
    ) -> LogDebugDispatchReceipt:
        """Persist single-attempt intent after fresh admission; this method sends nothing."""
        confirm()
        actor, action_id, session_ref = _actor(actor), _action_id(action_id), _session_ref(session_ref)

        async def write() -> LogDebugRecord:
            async with self._database.transaction() as session:
                confirm()
                result = await self._repository.begin_dispatch(
                    session, actor, action_id, session_ref, inspection, self._clock.now
                )
                confirm()
            return result

        result = await shielded(write())
        confirm()
        return LogDebugDispatchReceipt(
            action_id=result.id,
            portal=result.portal,
            username=result.username,
            session_ref=result.session_ref,
            physical_key=result.identity.physical_key,
            dispatch_version=result.version,
        )

    async def record_dispatch(self, receipt: LogDebugDispatchReceipt, outcome: str) -> LogDebugRecord:
        """Private audit-only completion, even after browser admission ends.

        A future backend transport supplies the original private dispatch receipt
        and a fixed outcome. This grants no native authority and must never be exposed as
        a browser endpoint. A fresh read must still prove application/restoration;
        neither a reported success nor a refusal releases the physical-target lock.
        """
        if outcome not in ("reported", "refused", "unknown"):
            raise OperationsError(422, "LOG_DEBUG_INVALID_OUTCOME", "Choose a recognized dispatch outcome.")
        if not isinstance(receipt, LogDebugDispatchReceipt):
            raise not_found()
        actor = _actor(Actor(receipt.portal, receipt.username))

        async def write() -> LogDebugRecord:
            async with self._database.transaction() as session:
                return await self._repository.record_dispatch(
                    session, actor, receipt, outcome, self._clock.now
                )

        return await shielded(write())

    async def reconcile(
        self,
        actor: Actor,
        action_id: str,
        expected_version: int,
        inspection: LogDebugInspection,
        *,
        confirm: Callable[[], None],
    ) -> LogDebugRecheck:
        """Record a newly admitted read, after loading the action and before any recovery write.

        A current settings read is evidence, never native write authority. The caller
        must retain original source/session or separately configured recovery admission.
        In-flight dispatch cannot be reconciled through this method. Version and fresh
        read time fence concurrent changes; conflict leaves the recovery lock intact.
        """
        confirm()
        actor, action_id = _actor(actor), _action_id(action_id)
        if type(expected_version) is not int or expected_version < 0:
            raise not_found()

        async def write() -> LogDebugRecheck:
            async with self._database.transaction() as session:
                confirm()
                result = await self._repository.reconcile(
                    session, actor, action_id, expected_version, inspection, self._clock.now
                )
                confirm()
            return result

        result = await shielded(write())
        confirm()
        return result
