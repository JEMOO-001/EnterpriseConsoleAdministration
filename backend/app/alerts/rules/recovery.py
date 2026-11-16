"""Owner-only durable positive outcome reads; absence never proves noncommit."""

from datetime import timedelta

from pydantic import ValidationError

from app.alerts.errors import refused
from app.alerts.models import Evaluation, Preview
from app.alerts.rules.recovery_models import OUTCOME_PAGE, SavedOutcome, SavedOutcomePage
from app.operations.policy import not_found


def correlated(row) -> Preview | None:
    if row.preview_id is None and row.preview_payload is None:
        return None
    preview = Preview.model_validate_json(row.preview_payload, strict=True)
    event = Evaluation.model_validate_json(row.payload, strict=True)
    # Legacy stored evaluations predate suppressed_by; a legacy suppressed
    # evaluation is a maintenance suppression (its maintenance_window_id is set).
    reason = event.suppressed_by
    if reason is None and event.suppressed:
        reason = "maintenance"
    deduped = event.deduplicated
    if (
        (event.active_alert is None) != (event.active_since is None)
        or event.inbox != (event.outcome in ("opened", "recovered") and not event.suppressed)
        or (event.suppressed and event.outcome not in ("opened", "recovered"))
        or event.suppressed != (reason is not None)
        or (reason == "maintenance" and event.maintenance_window_id is None)
        or (reason in ("quiet_hours", "dedupe") and event.maintenance_window_id is not None)
        or (reason == "dedupe") != deduped
        or (deduped and (event.dedupe_key is None or event.root_alert_id is None))
        or (deduped and event.dedupe_key != f"portal:{event.root_alert_id}")
        or (not deduped and (event.dedupe_key is not None or event.root_alert_id is not None))
        or (
            event.outcome == "opened"
            and not deduped
            and (event.active_alert != event.id or event.alert_id != event.id)
        )
        or (
            event.outcome == "opened"
            and deduped
            and (event.active_alert is not None or event.alert_id != event.root_alert_id)
        )
        or (event.outcome == "recovered" and (event.active_alert is not None or event.alert_id is None))
        or (event.outcome not in ("opened", "recovered") and event.alert_id != event.active_alert)
        or preview.id != row.preview_id
        or preview.state != "preview"
        or preview.result is not None
        or event.id != row.id
        or event.probe != row.probe
        or event.revision != row.revision
        or event.evaluated_at != row.evaluated_at
        or preview.probe != event.probe
        or event.revision != preview.revision + 1
        or preview.evidence != event.evidence
        or event.outcome != preview.proposed
        or preview.suppressed != event.suppressed
        or preview.suppressed_by != event.suppressed_by
        or preview.maintenance_window_id != event.maintenance_window_id
        or preview.deduplicated != event.deduplicated
        or preview.dedupe_key != event.dedupe_key
        or preview.root_alert_id != event.root_alert_id
        or preview.quiet_hours_revision != event.quiet_hours_revision
        or preview.expires_at - preview.created_at != timedelta(minutes=2)
        or not preview.created_at <= event.evaluated_at < preview.expires_at
    ):
        raise ValueError("The stored proposal and committed evaluation do not match.")
    return preview.model_copy(update={"state": "applied", "result": event})


class AlertOutcomeService:
    def __init__(self, database, clock, repository):
        self.database, self.clock, self.repository = database, clock, repository

    async def record(self, actor, identifier, confirm):
        async with self.database.transaction() as session:
            row = await self.repository.outcome_record(session, actor, identifier)
            if row is None:
                raise not_found()
            try:
                preview = correlated(row)
            except (ValueError, TypeError, ValidationError):
                raise refused(
                    "OUTCOME_UNVERIFIED",
                    "The saved outcome could not be verified. Keep the earlier outcome unknown.",
                ) from None
            if preview is None:
                raise not_found()
            confirm()
        confirm()
        return SavedOutcome(preview=preview, checked_at=self.clock.now())

    async def page(self, actor, start, confirm):
        async with self.database.transaction() as session:
            rows = await self.repository.outcome_page(session, actor, start)
            records, limited = [], False
            for row in rows[:OUTCOME_PAGE]:
                try:
                    preview = correlated(row)
                except (ValueError, TypeError, ValidationError):
                    preview = None
                if preview is None:
                    limited = True
                else:
                    records.append(preview)
            confirm()
        confirm()
        return SavedOutcomePage(
            records=records,
            start=start,
            next_start=start + OUTCOME_PAGE if len(rows) > OUTCOME_PAGE else -1,
            limited=limited,
            checked_at=self.clock.now(),
        )
