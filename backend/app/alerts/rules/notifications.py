"""Notification adapters for saved-health alert evaluations.

There is no external transport here. The only adapter is a recorded/dry-run
adapter: it computes the delivery that *would* be sent for an inbox evaluation
and stores that record durably. Nothing is ever sent to any address, webhook or
mailbox; the recorded destination is always the literal "recorded-only".
"""

from typing import Literal, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.alerts.models import Evaluation, Probe, RecordId
from app.alerts.rules.notification_store import NotificationRepository
from app.operations.policy import not_found

NOTIFICATION_PAGE = 20
NOTIFICATION_OWNER_LIMIT = 100
NOTIFICATION_START_MAX = (NOTIFICATION_OWNER_LIMIT - 1) // NOTIFICATION_PAGE * NOTIFICATION_PAGE


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NotificationRecord(ClosedModel):
    """The intended notification for one inbox evaluation; no destination is stored."""

    evaluation_id: RecordId
    probe: Probe
    outcome: Literal["opened", "recovered"]
    alert_id: RecordId | None = None
    deduplicated: bool = False
    dedupe_key: str | None = None
    root_alert_id: RecordId | None = None
    evaluated_at: AwareDatetime

    @classmethod
    def for_evaluation(cls, event: Evaluation):
        if event.outcome not in ("opened", "recovered") or not event.inbox:
            raise ValueError("Only an inbox opening or recovery is a notification.")
        return cls(
            evaluation_id=event.id,
            probe=event.probe,
            outcome=event.outcome,
            alert_id=event.alert_id,
            deduplicated=event.deduplicated,
            dedupe_key=event.dedupe_key,
            root_alert_id=event.root_alert_id,
            evaluated_at=event.evaluated_at,
        )


class Delivery(ClosedModel):
    """A recorded delivery. Status "recorded" means stored only, never sent."""

    id: RecordId
    evaluation_id: RecordId
    probe: Probe
    outcome: Literal["opened", "recovered"]
    alert_id: RecordId | None = None
    dedupe_key: str | None = None
    adapter: Literal["recorded"] = "recorded"
    status: Literal["recorded"] = "recorded"
    destination: Literal["recorded-only"] = "recorded-only"
    detail: str = "Dry-run record only. No external transport is configured and nothing was sent."
    recorded_at: AwareDatetime


class NotificationAdapter(Protocol):
    kind: str

    def deliver(self, record: NotificationRecord) -> Delivery: ...


class RecordedAdapter:
    """Dry-run adapter: computes the delivery record without any I/O."""

    kind = "recorded"

    def __init__(self, clock):
        self.clock = clock

    def deliver(self, record: NotificationRecord) -> Delivery:
        from app.operations.records import new_id

        return Delivery(
            id=new_id(),
            evaluation_id=record.evaluation_id,
            probe=record.probe,
            outcome=record.outcome,
            alert_id=record.alert_id,
            dedupe_key=record.dedupe_key,
            recorded_at=self.clock.now(),
        )


class NotificationDeliveryPage(ClosedModel):
    records: list[Delivery] = Field(max_length=NOTIFICATION_PAGE)
    start: int = Field(ge=0, le=NOTIFICATION_START_MAX)
    next_start: int
    checked_at: AwareDatetime

    @model_validator(mode="after")
    def coherent(self):
        if self.start % NOTIFICATION_PAGE or self.next_start not in (-1, self.start + NOTIFICATION_PAGE):
            raise ValueError("Use a bounded notification page.")
        if self.next_start > NOTIFICATION_START_MAX:
            raise ValueError("The notification page exceeds retained duties.")
        ids = [entry.id for entry in self.records]
        if len(set(ids)) != len(ids):
            raise ValueError("Only distinct recorded deliveries are returned.")
        return self


class NotificationService:
    """Records dry-run deliveries for inbox evaluations; read-only otherwise."""

    def __init__(self, database, clock, repository=None, adapter=None):
        self.database, self.clock = database, clock
        self.repository = repository or NotificationRepository()
        self.adapter = adapter or RecordedAdapter(clock)

    async def record(self, session, actor, event: Evaluation, now):
        """Persist the adapter's delivery for one inbox evaluation, in-transaction."""
        if not event.inbox:
            return None
        delivery = self.adapter.deliver(NotificationRecord.for_evaluation(event))
        delivery = delivery.model_copy(update={"recorded_at": now})
        await self.repository.save(session, actor, delivery)
        return delivery

    async def page(self, actor, start, confirm):
        async with self.database.transaction() as session:
            rows = await self.repository.page(session, actor, start)
            records = [Delivery.model_validate_json(row.payload) for row in rows[:NOTIFICATION_PAGE]]
            confirm()
        confirm()
        return NotificationDeliveryPage(
            records=records,
            start=start,
            next_start=start + NOTIFICATION_PAGE if len(rows) > NOTIFICATION_PAGE else -1,
            checked_at=self.clock.now(),
        )

    async def record_for(self, actor, identifier, confirm):
        async with self.database.transaction() as session:
            row = await self.repository.record(session, actor, identifier)
            if row is None:
                raise not_found()
            delivery = Delivery.model_validate_json(row.payload)
            confirm()
        confirm()
        return delivery
