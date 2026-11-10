"""Explicit, atomic local evaluations. No native client or notification transport exists here."""

from collections.abc import Callable, Sequence
from datetime import timedelta
from hashlib import sha256

from sqlalchemy import Row

from app.alerts.evidence import evidence
from app.alerts.models import (
    MAX_POLICY_REVISION,
    ORDINARY_EVALUATIONS,
    AlertsStatus,
    Evaluation,
    Evidence,
    History,
    Preview,
    PreviewRequest,
    RuleState,
)
from app.alerts.store import AlertRepository
from app.core.clock import Clock
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor, new_id
from app.storage.database import Database, shielded


def refused(
    code: str = "ALERT_CHANGED",
    message: str = "The saved evidence or alert changed. Load status and preview again.",
) -> OperationsError:
    return OperationsError(409, code, message)


def proposed(state: RuleState, facts: Evidence) -> str:
    if facts.decision == "down":
        return "unchanged" if state.active_alert else "opened"
    if facts.decision == "healthy":
        if state.active_alert:
            latest_open = state.active_evidence.observations[0].observed_at
            if all(item.observed_at > latest_open for item in facts.observations[:2]):
                return "recovered"
            return "unknown"
        return "unchanged"
    return "unknown"


def require_capacity(state: RuleState, outcome: str) -> None:
    # One extra event may settle the active obligation; never spend it on a no-op or new alert.
    recovery = state.active_alert is not None and outcome == "recovered"
    if state.revision >= MAX_POLICY_REVISION or (state.revision == MAX_POLICY_REVISION - 1 and not recovery):
        raise OperationsError(409, "ALERT_CAPACITY", "The policy revision capacity is reached.")
    if state.retained_evaluations < ORDINARY_EVALUATIONS or (
        state.retained_evaluations == ORDINARY_EVALUATIONS and recovery
    ):
        return
    raise OperationsError(
        409,
        "ALERT_CAPACITY",
        "Ordinary alert history is full. The reserved slot can only recover its existing active alert.",
    )


def notification_window(state, outcome, now):
    window = state.maintenance.window
    if (
        outcome in ("opened", "recovered")
        and window
        and window.cancelled_at is None
        and window.starts_at <= now < window.ends_at
    ):
        return window.id
    return None


def witness(rows: Sequence[Row]) -> str:
    # Private ticket witness only; never returned, logged or copied into alert history.
    return sha256(
        repr(
            [(row.id, row.trace_id, row.status, row.started_at, row.finished_at, row.result) for row in rows]
        ).encode()
    ).hexdigest()


class AlertService:
    def __init__(
        self, database: Database, clock: Clock | None = None, repository: AlertRepository | None = None
    ):
        self.database = database
        self.clock = clock or Clock()
        self.repository = repository or AlertRepository()

    @property
    def notices(self):
        from app.alerts.job_notices import JobNoticeService

        return JobNoticeService(self.database, self.clock)

    @property
    def certificate_notices(self):
        from app.alerts.certificate_notices import CertificateNoticeService

        return CertificateNoticeService(self.database, self.clock)

    @property
    def notice_archives(self):
        from app.alerts.notice_archives import NoticeArchiveService

        return NoticeArchiveService(self.database, self.clock)

    @property
    def certificates(self):
        from app.alerts.certificates import CertificateEvidenceService

        return CertificateEvidenceService(self.database, self.clock)

    @property
    def job_failures(self):
        from app.alerts.job_failures import JobFailureService

        return JobFailureService(self.database, self.clock)

    @property
    def outcomes(self):
        from app.alerts.recovery import AlertOutcomeService

        return AlertOutcomeService(self.database, self.clock, self.repository)

    @property
    def archives(self):
        from app.alerts.archive import AlertArchiveService

        return AlertArchiveService(self.database, self.clock, self.repository)

    @property
    def incidents(self):
        from app.incidents.service import IncidentService

        return IncidentService(self.database, self.clock, self.repository)

    @property
    def maintenance(self):
        from app.alerts.maintenance import MaintenanceService

        return MaintenanceService(self.database, self.clock, self.repository)

    async def status(self, actor: Actor, confirm: Callable[[], None]) -> AlertsStatus:
        async with self.database.transaction() as session:
            states = [
                await self.repository.state_for(session, actor, probe) for probe in ("portal", "sharing")
            ]
            rows = await self.repository.latest(session, actor)
            confirm()
        return AlertsStatus(
            rules=states, checked_at=self.clock.now(), latest_job_id=rows[0].id if rows else None
        )

    async def history(
        self, actor: Actor, start: int, confirm: Callable[[], None], view: str = "recent"
    ) -> History:
        async with self.database.transaction() as session:
            rows = await self.repository.history(session, actor, start, view)
            confirm()
        return History(
            view=view,
            events=[Evaluation.model_validate_json(row) for row in rows[:20]],
            next_start=start + 20 if len(rows) > 20 else -1,
            checked_at=self.clock.now(),
        )

    async def preview(
        self, actor: Actor, session_ref: str, body: PreviewRequest, confirm: Callable[[], None]
    ) -> Preview:
        return await shielded(self._preview(actor, session_ref, body, confirm))

    async def _preview(self, actor, session_ref, body, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            now = self.clock.now()
            head = await self.repository.head(session, actor, body.probe)
            state = await self.repository.state_for(session, actor, body.probe)
            last_archive = await self.repository.last_archived_at(session, actor, body.probe)
            if (
                state.revision != body.revision
                or (last_archive is not None and now < last_archive)
                or (state.maintenance.changed_at is not None and now < state.maintenance.changed_at)
            ):
                raise refused()
            rows = await self.repository.latest(session, actor)
            if not rows or rows[0].id != body.anchor_id or rows[0].finished_at > now:
                raise refused()
            if state.last_evaluation and (
                state.last_evaluation.evidence.anchor_id == body.anchor_id
                or rows[0].finished_at <= state.last_evaluation.evidence.observations[0].finished_at
                or now < state.last_evaluation.evaluated_at
            ):
                raise refused(
                    "ALREADY_EVALUATED",
                    "Use a newer completed health job; this evidence was already evaluated or is out of order.",
                )
            if head is None and await self.repository.head_count(session) >= 1000:
                raise OperationsError(
                    409,
                    "ALERT_CAPACITY",
                    "Alert history capacity is reached. Existing alerts and evidence are preserved.",
                )
            facts = evidence(rows, actor, body.probe, now)
            outcome = proposed(state, facts)
            require_capacity(state, outcome)
            result = Preview(
                id=new_id(),
                probe=body.probe,
                revision=body.revision,
                created_at=now,
                expires_at=now + timedelta(minutes=2),
                evidence=facts,
                proposed=outcome,
                maintenance_revision=state.maintenance.revision,
                maintenance_window_id=notification_window(state, outcome, now),
                suppressed=notification_window(state, outcome, now) is not None,
                state="preview",
            )
            accepted = await self.repository.create_ticket(
                session,
                dict(
                    id=result.id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    session_ref=session_ref,
                    created_at=now,
                    expires_at=result.expires_at,
                    witness=witness(rows),
                    payload=result.model_dump_json(),
                    result=None,
                ),
                now,
            )
            if not accepted:
                raise OperationsError(
                    409,
                    "PREVIEW_CAPACITY",
                    "The preview capacity is reached. Wait for old receipts to expire.",
                )
            confirm()
        confirm()
        return result

    async def receipt(
        self, actor: Actor, session_ref: str, identifier: str, confirm: Callable[[], None]
    ) -> Preview:
        async with self.database.transaction() as session:
            ticket = await self.repository.ticket(session, actor, identifier)
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            preview = Preview.model_validate_json(ticket.payload)
            if ticket.result:
                preview = preview.model_copy(
                    update={"state": "applied", "result": Evaluation.model_validate_json(ticket.result)}
                )
            elif not ticket.created_at <= self.clock.now() < ticket.expires_at:
                preview = preview.model_copy(update={"state": "expired"})
            confirm()
        return preview

    async def apply(
        self, actor: Actor, session_ref: str, identifier: str, confirm: Callable[[], None]
    ) -> Evaluation:
        return await shielded(self._requested_apply(actor, session_ref, identifier, confirm))

    @property
    def requests(self):
        from app.alerts.evaluation_requests import EvaluationRequestService

        return EvaluationRequestService(self.database, self.clock)

    async def _requested_apply(self, actor, session_ref, identifier, confirm):
        await self.requests.register(actor, session_ref, identifier, confirm)
        return await self._apply(actor, session_ref, identifier, confirm)

    async def _apply(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.repository.ticket(session, actor, identifier)
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            now = self.clock.now()
            preview = Preview.model_validate_json(ticket.payload)
            if (
                ticket.result
                or preview.id != ticket.id
                or preview.state != "preview"
                or preview.result is not None
                or preview.created_at != ticket.created_at
                or preview.expires_at != ticket.expires_at
                or preview.expires_at - preview.created_at != timedelta(minutes=2)
                or not ticket.created_at <= now < ticket.expires_at
            ):
                raise refused()
            await self.requests.require_claim(session, actor, preview, now)
            head = await self.repository.head(session, actor, preview.probe)
            state = await self.repository.state_for(session, actor, preview.probe)
            last_archive = await self.repository.last_archived_at(session, actor, preview.probe)
            if (last_archive is not None and now < last_archive) or (
                state.maintenance.changed_at is not None and now < state.maintenance.changed_at
            ):
                raise refused()
            rows = await self.repository.latest(session, actor)
            facts = evidence(rows, actor, preview.probe, now) if rows else None
            if (
                state.revision != preview.revision
                or state.maintenance.revision != preview.maintenance_revision
                or notification_window(state, preview.proposed, now) != preview.maintenance_window_id
                or preview.suppressed != (notification_window(state, preview.proposed, now) is not None)
                or witness(rows) != ticket.witness
                or facts != preview.evidence
                or proposed(state, facts) != preview.proposed
                or (head is None and await self.repository.head_count(session) >= 1000)
            ):
                raise refused()
            require_capacity(state, preview.proposed)
            identifier = new_id()
            active = state.active_alert
            since = state.active_since
            opening = state.active_evidence
            if preview.proposed == "opened":
                active, since, opening = identifier, now, facts
            elif preview.proposed == "recovered":
                active, since, opening = None, None, None
            event = Evaluation(
                id=identifier,
                probe=preview.probe,
                revision=state.revision + 1,
                evaluated_at=now,
                evidence=facts,
                outcome=preview.proposed,
                inbox=preview.proposed in ("opened", "recovered") and not preview.suppressed,
                suppressed=preview.suppressed,
                maintenance_window_id=preview.maintenance_window_id,
                alert_id=active or state.active_alert,
                active_alert=active,
                active_since=since,
            )
            await self.repository.save(session, actor, head, event, ticket.id, opening)
            confirm()
            final = self.clock.now()
            if (
                not now <= final < preview.expires_at
                or notification_window(state, preview.proposed, final) != preview.maintenance_window_id
            ):
                raise refused()
        confirm()
        return event
