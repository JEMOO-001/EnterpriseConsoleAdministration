"""Full original selection/result identity for private archive recovery."""

from datetime import timedelta

from app.alerts.models import ARCHIVED_PER_POLICY, MAX_POLICY_REVISION


def original_matches(preview):
    return (
        preview.state == "preview"
        and preview.result is None
        and preview.expires_at - preview.created_at == timedelta(minutes=2)
        and preview.revision < MAX_POLICY_REVISION - 1
        and len(set(preview.event_ids)) == len(preview.event_ids)
        and preview.latest_event_id not in preview.event_ids
        and preview.active_alert not in preview.event_ids
        and len(preview.event_ids) < preview.retained_evaluations
        and preview.archived_evaluations + len(preview.event_ids) <= ARCHIVED_PER_POLICY
    )


def result_valid(result):
    return (
        result.moved_count == len(result.event_ids)
        and len(set(result.event_ids)) == len(result.event_ids)
        and result.retained_evaluations >= 1
        and result.archived_evaluations >= result.moved_count
    )


def result_matches(preview, result):
    return (
        result_valid(result)
        and result.id == preview.id
        and result.probe == preview.probe
        and result.revision == preview.revision + 1
        and preview.created_at <= result.archived_at < preview.expires_at
        and result.event_ids == preview.event_ids
        and result.moved_count == len(preview.event_ids)
        and result.retained_evaluations == preview.retained_evaluations - result.moved_count
        and result.archived_evaluations == preview.archived_evaluations + result.moved_count
    )
