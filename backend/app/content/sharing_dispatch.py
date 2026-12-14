"""Governed group-sharing apply: one literal confirmation, one fixed native POST, receipt and recheck.

A saved preview is consumed exactly once. Confirmation claims it, a committed
intent is recorded before any native byte, a synchronous final fence runs
immediately before the single owner POST, and the projected native receipt is
settled privately. A fresh group-list recheck follows an accepted receipt only.
No request is ever retried or replayed. An accepted share whose recheck
verified releases the item fence, so an additive share can follow; an
unresolved, refused, or unverified attempt leaves the item fenced and visible
as unknown. Recovery is a new explicit unshare preview built from a completed accepted
share, not guaranteed rollback after external edits.
"""

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from hashlib import sha256

from app.clients.sharing import PortalAuthenticationError
from app.content.sharing import ItemSharingService
from app.content.sharing_action_models import SharingActionOriginal, SharingStoredRecord
from app.content.sharing_action_store import GroupSharingActionStore, SharingIntent
from app.content.sharing_approval_models import ApprovalKey
from app.content.sharing_approval_store import GroupSharingApprovalStore
from app.content.sharing_authority import SharingEvidenceReader
from app.content.sharing_impact import GroupSharingImpactService, GroupSharingInspection
from app.content.sharing_permissions import GroupSharingPolicy, SharingOperation
from app.content.sharing_preview_models import (
    RecheckReason,
    SharingApplyView,
    SharingRequestView,
    public_record,
    require_subject_is_actor,
)
from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.client import InventoryClient, InventoryRequestError
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import StorageUnavailable

log = logging.getLogger("enterprise_console.content")


def _changed() -> OperationsError:
    return OperationsError(
        409,
        "GROUP_SHARING_CONFIGURATION_CHANGED",
        "Current sharing configuration changed. Read a new preview.",
    )


def _conflict(code: str, message: str) -> OperationsError:
    return OperationsError(409, code, message)


class GroupSharingDispatchService:
    def __init__(
        self,
        store: GroupSharingActionStore,
        actor: Actor,
        session_ref: str,
        impact: GroupSharingImpactService,
        item_sharing: ItemSharingService,
        owner: Callable[[], Settings],
        *,
        clock: Clock | None = None,
        approvals: GroupSharingApprovalStore | None = None,
    ):
        self._store, self._actor, self._session_ref = store, actor, session_ref
        self._impact, self._item_sharing, self._owner = impact, item_sharing, owner
        self._clock = clock or Clock()
        self._approvals = approvals

    async def _approved_keys(self) -> frozenset[ApprovalKey]:
        if self._approvals is None:
            return frozenset()
        return await self._approvals.approved_keys(self._actor)

    def _policy(
        self,
        operation: SharingOperation,
        item_id: str,
        group_id: str,
        approved: frozenset[ApprovalKey],
    ) -> GroupSharingPolicy:
        settings = self._owner()
        try:
            policy = GroupSharingPolicy(
                settings.group_sharing_enabled,
                settings.group_sharing_read_only,
                settings.portal_url,
                settings.group_sharing_grants,
                approved,
            )
        except ValueError:
            raise _changed() from None
        policy.require(self._actor, item_id, group_id, operation)
        return policy

    async def _record_approval(
        self, original: SharingActionOriginal, *, preview_id: str, request_id: str
    ) -> None:
        """Confirming records the operation's own approval (idempotent).

        The apply was already authorized by a .env grant or a live approval;
        recording it here persists the operator's confirmed decision, so a
        later preview for the same tuple needs no .env edit. A failed record
        never loses the apply: the receipt is settled from the claim instead.
        """
        if self._approvals is None:
            return
        try:
            await self._approvals.record(
                self._actor,
                original.item_id,
                original.group_id,
                original.operation,
                item_title=original.item_title,
                group_title=original.group_title,
                preview_id=preview_id,
                request_id=request_id,
            )
        except (OperationsError, StorageUnavailable):
            log.debug("Sharing approval could not be recorded; the apply receipt stands.")

    async def apply(self, identifier: str, *, confirmed: bool) -> SharingApplyView:
        if confirmed is not True:
            raise OperationsError(422, "CONFIRMATION_REQUIRED", "Explicit sharing confirmation is required.")
        record = await self._store.owned(self._actor, identifier, confirm=self._owner)
        if record.state != "preview":
            raise _conflict(
                "GROUP_SHARING_REQUEST_CHANGED",
                "This sharing request is unavailable or changed. Inspect its saved status.",
            )
        original = record.original
        approved = await self._approved_keys()
        policy = self._policy(original.operation, original.item_id, original.group_id, approved)
        if policy.fingerprint != original.policy_ref:
            raise _changed()
        inspection = await self._fresh_evidence(original, created_at=record.created_at)
        if inspection is None:
            # Inside the 15 s freshness fence no fresh Portal read has happened
            # yet: an external share/unshare in that window would pass the
            # final fence with the preview's snapshot. Take one fresh
            # single-snapshot evidence read now, immediately before the claim,
            # and refuse if it differs. final() cannot do this: it is the
            # synchronous last fence inside the native send, so this is the
            # last async point before the POST. A refusal here leaves the
            # preview intact, so the operator reads a new preview.
            inspection = await self._fresh_evidence(original)
        claim = await self._store.claim(
            self._actor,
            self._session_ref,
            identifier,
            original,
            confirmed=True,
            confirm=self._owner,
        )
        await self._record_approval(original, preview_id=identifier, request_id=claim.id)
        receipt, fence_passed, intents = "unknown", False, []

        async def begin() -> Callable[[], None]:
            intent = await self._store.record_intent(claim, confirm=self._owner)
            intents.append(intent)

            def final() -> None:
                nonlocal fence_passed
                if (
                    self._policy(
                        original.operation, original.item_id, original.group_id, approved
                    ).fingerprint
                    != original.policy_ref
                ):
                    raise _changed()
                self._owner()
                if inspection is not None:
                    inspection.native.confirm_current()
                fence_passed = True

            return final

        try:
            # The native POST goes to the item owner's user-content endpoint:
            # the signed-in user for an own item, the owner for an
            # administrator sharing on their behalf. The owner comes from the
            # fresh evidence, never from the stored preview alone.
            exchange = await self._dispatch(original, begin, inspection.native.snapshot.item.owner)
        except BaseException as error:
            if not intents:
                # No intent was committed, so no native request was opened.
                raise
            if not fence_passed or isinstance(error, (PortalAuthenticationError, asyncio.CancelledError)):
                # The final fence refused, authority ended, or the request was
                # cancelled: settle the intent unknown and report the refusal.
                await self._settle_unknown(intents[0])
                raise
            receipt = _failure_receipt(error)
        else:
            receipt = _project_receipt(exchange.body, original)
        view, receipt = await self._settle(intents[0], receipt, original, fallback=record)
        recheck = "not_attempted"
        checked_at = None
        reason = None
        if receipt == "accepted":
            reason, checked_at = await self._recheck(original)
            recheck = "verified" if reason is None else "unverified"
        if receipt == "accepted" and original.operation == "share" and recheck == "verified":
            # The share is in a known-good state, so the fence's job — blocking
            # a second change while the first is unresolved — is done. Release
            # it so an additive share can follow. A refused, unknown, or
            # unverified share keeps its fence. A failed release never loses
            # the accepted receipt: the item stays fenced until its unshare.
            try:
                await self._store.release_fence(self._actor, original.item_id, intents[0].claim.id)
            except (OperationsError, StorageUnavailable):
                log.warning("Share accepted and recheck verified, but the item fence could not be released.")
        return SharingApplyView(
            request=view,
            native_receipt=receipt,
            recheck=recheck,
            recheck_checked_at=checked_at,
            recheck_reason=reason,
        )

    async def recovery_preview(self, identifier: str) -> SharingRequestView:
        parent = await self._store.owned(self._actor, identifier, confirm=self._owner)
        if (
            parent.state != "completed"
            or parent.receipt != "accepted"
            or parent.original.operation != "share"
        ):
            raise _conflict(
                "GROUP_SHARING_RECOVERY_UNVERIFIED",
                "Supported recovery needs a completed accepted share for this item and group.",
            )
        original = parent.original
        approved = await self._approved_keys()
        policy = self._policy("unshare", original.item_id, original.group_id, approved)
        # A recovery built from a pre-fix record that named someone else must not
        # be applied by this operator: the unshare would be recorded for them.
        require_subject_is_actor(self._actor.username, original.subject)
        groups = await self._item_sharing.read(original.item_id)
        observed = {row.id: row.title for row in groups.groups}
        if original.group_id not in observed:
            raise _conflict(
                "GROUP_SHARING_RECOVERY_UNVERIFIED",
                "The item is no longer observed in the shared group. Inspect its saved status.",
            )
        evidence = sha256(
            json.dumps(
                {
                    "v": 1,
                    "item_id": original.item_id,
                    "group_id": original.group_id,
                    "groups": sorted(observed),
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        recovery = SharingActionOriginal(
            operation="unshare",
            item_id=original.item_id,
            group_id=original.group_id,
            subject=original.subject,
            # The recovery unshares the same administrator-on-behalf share,
            # so it keeps the parent record's administrator context.
            is_admin=original.is_admin,
            admin_note=original.admin_note,
            item_title=original.item_title,
            item_type=original.item_type,
            item_modified_ms=original.item_modified_ms,
            group_modified_ms=original.group_modified_ms,
            group_title=observed[original.group_id],
            group_owner=original.group_owner,
            group_access=original.group_access,
            caller_membership=original.caller_membership,
            # The recovery unshare removes only the target; every other
            # observed group stays shared, so the before-state is the full
            # observed list, not just the target.
            before_groups=tuple(observed),
            membership=original.membership,
            memberships_truncated=original.memberships_truncated,
            dependencies=original.dependencies,
            dependency_edges=original.dependency_edges,
            dependencies_truncated=original.dependencies_truncated,
            policy_ref=policy.fingerprint,
            evidence_ref=evidence,
            recovery_of=parent.id,
        )

        def current() -> None:
            if (
                self._policy("unshare", original.item_id, original.group_id, approved).fingerprint
                != policy.fingerprint
            ):
                raise _changed()
            self._owner()

        record = await self._store.create_preview(self._actor, self._session_ref, recovery, confirm=current)
        current()
        return public_record(record)

    async def _fresh_evidence(
        self, original: SharingActionOriginal, *, created_at: datetime | None = None
    ) -> GroupSharingInspection | None:
        if created_at is not None:
            # The preview's own evidence is still inside its freshness fence:
            # re-reading it would only re-prove the same snapshot, so accept it
            # without fresh Portal reads. The policy fingerprint above and the
            # post-dispatch recheck still run. The observation began slightly
            # before the preview was created, so this window is a conservative
            # bound on the evidence age, not an exact one.
            age = (self._clock.now() - created_at).total_seconds()
            if 0 <= age < SharingEvidenceReader.USE_SECONDS:
                return None
        if original.operation == "share":
            inspection = await self._impact.prepare(
                original.item_id, original.group_id, original.subject, include_dependencies=False
            )
            report = inspection.report
            if (
                inspection.native.fingerprint != original.evidence_ref
                or report.item_id != original.item_id
                or report.group_id != original.group_id
                or report.subject.username != original.subject
            ):
                raise OperationsError(
                    409,
                    "GROUP_SHARING_EVIDENCE_UNVERIFIED",
                    "Selected sharing evidence is unverified.",
                )
            return inspection
        # An unshare re-reads the full evidence too: the native POST goes to
        # the item owner's user-content endpoint, and the owner comes from
        # this fresh inspection, never from the stored preview alone. The
        # evidence itself proves the target is still in the item's groups;
        # a failure there keeps the old recovery code, so an external
        # unshare still reports GROUP_SHARING_RECOVERY_UNVERIFIED. Other
        # groups may have changed since the preview — the unshare POST
        # removes only the target, so a changed group list is not a refusal
        # here, unlike the share path above.
        try:
            return await self._impact.prepare(
                original.item_id, original.group_id, original.subject, "unshare", include_dependencies=False
            )
        except OperationsError as error:
            if error.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED":
                raise _conflict(
                    "GROUP_SHARING_RECOVERY_UNVERIFIED",
                    "The item is no longer observed in the shared group. Inspect its saved status.",
                ) from None
            raise

    async def _dispatch(self, original: SharingActionOriginal, begin: Callable, owner: str):
        client: InventoryClient = self._impact.dispatch_client()
        if original.operation == "share":
            return await client.portal_share_item(
                owner,
                original.item_id,
                original.group_id,
                existing_groups=tuple(original.before_groups),
                before_dispatch=begin,
            )
        return await client.portal_unshare_item(
            owner, original.item_id, original.group_id, before_dispatch=begin
        )

    async def _settle_unknown(self, intent: SharingIntent) -> None:
        try:
            await self._store.complete(intent, "unknown")
        except (OperationsError, StorageUnavailable):
            pass  # The intent stays visibly unresolved; it never becomes sendable again.

    async def _settle(
        self,
        intent: SharingIntent,
        receipt: str,
        original: SharingActionOriginal,
        *,
        fallback: SharingStoredRecord,
    ) -> tuple[SharingRequestView, str]:
        try:
            await self._store.complete(intent, receipt)
        except (OperationsError, StorageUnavailable):
            # The receipt could not be durably recorded; do not claim it.
            receipt = "unknown"
        try:
            view = public_record(await self._store.owned(self._actor, intent.claim.id, confirm=self._owner))
        except (OperationsError, StorageUnavailable, PortalAuthenticationError):
            # The receipt is durably recorded above. A failed re-read (storage
            # unavailable, or the session ending after the native POST) must not
            # lose it: project the view from the already-read record instead.
            view = public_record(
                replace(
                    fallback,
                    state="completed",
                    receipt=receipt,
                    completed_at=self._clock.now(),
                    intent_at=intent.intent_at,
                    claimed_at=intent.claim.claimed_at,
                )
            )
        return view, receipt

    async def _recheck(self, original: SharingActionOriginal) -> tuple[RecheckReason | None, datetime | None]:
        try:
            report = await self._item_sharing.read(original.item_id)
        except Exception as error:
            log.warning("Share/unshare receipt saved, but the recheck read failed: %s", type(error).__name__)
            return "read_failed", None

        checked_at = self._clock.now()
        if report.group_evidence != "observed":
            return "groups_unavailable", checked_at
        observed = {row.id for row in report.groups}
        if original.operation == "share":
            # The share must have added the target while keeping every group
            # the item already had: a Portal that replaced the list instead
            # of adding to it fails this check. Presence is provable from a
            # truncated list, so truncation only matters when an expected
            # group is missing.
            expected = set(original.before_groups) | {original.group_id}
            if expected <= observed:
                return None, checked_at
            if report.groups_truncated:
                return "groups_truncated", checked_at
            return "state_mismatch", checked_at
        # An unshare must have removed the target while keeping the other
        # groups. Absence cannot be proven from a truncated list, so a
        # truncated read that does not show the target stays unverified
        # rather than verified.
        expected = set(original.before_groups) - {original.group_id}
        if original.group_id in observed:
            return "state_mismatch", checked_at
        if expected <= observed:
            if report.groups_truncated:
                return "groups_truncated", checked_at
            return None, checked_at
        if report.groups_truncated:
            return "groups_truncated", checked_at
        return "state_mismatch", checked_at


def _project_receipt(body: dict, original: SharingActionOriginal) -> str:
    key = "notSharedWith" if original.operation == "share" else "notUnsharedFrom"
    refused = body.get(key)
    if isinstance(refused, list) and original.group_id in refused:
        return "refused"
    return "accepted"


def _failure_receipt(error: BaseException) -> str:
    if isinstance(error, InventoryRequestError) and error.code in ("NOT_VISIBLE", "ARCGIS_ERROR"):
        # Portal explicitly refused the request; the group was not shared/unshared.
        return "refused"
    return "unknown"
