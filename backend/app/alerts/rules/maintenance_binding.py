"""Exact original maintenance proposal/result identity shared by recovery readers."""

from app.alerts.rules.maintenance_models import MaintenancePreview, MaintenanceResult


def maintenance_result_matches(preview: MaintenancePreview, result: MaintenanceResult) -> bool:
    expected_cancel = result.changed_at if preview.action == "cancel" else None
    return (
        result.id == preview.id
        and result.probe == preview.probe
        and result.revision == preview.revision
        and result.maintenance_revision == preview.maintenance_revision + 1
        and result.action == preview.action
        and result.window.cancelled_at == expected_cancel
        and preview.window.model_copy(update={"cancelled_at": expected_cancel}) == result.window
        and preview.created_at <= result.changed_at < preview.expires_at
        and result.changed_at < result.window.ends_at
    )
