"""Operation-record schema (split by domain; table names unchanged).

Alembic revisions in backend/migrations create exactly these tables; a test
compares a migrated database with this metadata so the two cannot drift.

Each domain module defines its tables against the shared metadata in
``schema/common.py``. Import tables from here, never from a domain module.
"""

from app.storage.schema.administration import (
    config_snapshots,
    webhook_deliveries,
    webhooks,
)
from app.storage.schema.alerts import (
    alert_archives,
    alert_events,
    alert_heads,
    alert_maintenance_events,
    alert_maintenance_heads,
    alert_notification_deliveries,
    alert_previews,
    alert_quiet_hours,
)
from app.storage.schema.audit import console_audit_events
from app.storage.schema.common import (
    ACTOR_LENGTH,
    CODE_LENGTH,
    ID_LENGTH,
    PORTAL_LENGTH,
    TEXT_LENGTH,
    UTCDateTime,
    metadata,
)
from app.storage.schema.data_validation import (
    data_validation_actions,
)
from app.storage.schema.group_sharing import (
    group_sharing_actions,
    group_sharing_approvals,
    group_sharing_item_fences,
    group_sharing_previews,
)
from app.storage.schema.incidents import (
    incident_events,
    incident_heads,
)
from app.storage.schema.inventory import (
    inventory_snapshots,
    metric_collections,
    monitoring_collections,
)
from app.storage.schema.log_debug import (
    log_debug_actions,
    log_debug_events,
    log_debug_locks,
    log_debug_recovery,
    log_debug_recovery_checks,
)
from app.storage.schema.notices import (
    archive_request_claims,
    archive_requests,
    certificate_notice_archive_members,
    certificate_notice_claims,
    certificate_notice_requests,
    certificate_notices,
    evaluation_request_claims,
    evaluation_requests,
    incident_request_claims,
    incident_requests,
    job_failure_notices,
    job_notice_archive_members,
    job_notice_attempts,
    job_notice_claims,
    maintenance_request_claims,
    maintenance_requests,
    notice_archive_claims,
    notice_archive_requests,
    notice_archives,
)
from app.storage.schema.references import (
    REFERENCES_GATE,
    reference_edges,
    reference_runs,
    reference_sources,
)
from app.storage.schema.traces import (
    ADMISSION_GATE,
    admission_gates,
    jobs,
    performance_probe_results,
    retention_runs,
    schedules,
    service_query_cohort_attempts,
    service_query_cohort_heads,
    trace_steps,
    traces,
)
from app.storage.schema.usage import (
    usage_history_buckets,
    usage_history_series,
    usage_native_slices,
)

__all__ = [
    "metadata",
    "UTCDateTime",
    "ID_LENGTH",
    "ACTOR_LENGTH",
    "PORTAL_LENGTH",
    "CODE_LENGTH",
    "TEXT_LENGTH",
    "traces",
    "trace_steps",
    "performance_probe_results",
    "service_query_cohort_attempts",
    "service_query_cohort_heads",
    "schedules",
    "jobs",
    "admission_gates",
    "retention_runs",
    "ADMISSION_GATE",
    "inventory_snapshots",
    "monitoring_collections",
    "metric_collections",
    "usage_history_series",
    "usage_native_slices",
    "usage_history_buckets",
    "log_debug_actions",
    "log_debug_locks",
    "log_debug_events",
    "log_debug_recovery",
    "log_debug_recovery_checks",
    "data_validation_actions",
    "reference_runs",
    "reference_sources",
    "reference_edges",
    "REFERENCES_GATE",
    "alert_heads",
    "alert_events",
    "alert_previews",
    "alert_archives",
    "alert_maintenance_heads",
    "alert_maintenance_events",
    "alert_quiet_hours",
    "alert_notification_deliveries",
    "incident_heads",
    "incident_events",
    "job_failure_notices",
    "job_notice_attempts",
    "job_notice_claims",
    "evaluation_request_claims",
    "evaluation_requests",
    "maintenance_request_claims",
    "maintenance_requests",
    "archive_request_claims",
    "archive_requests",
    "incident_request_claims",
    "incident_requests",
    "certificate_notices",
    "certificate_notice_claims",
    "certificate_notice_requests",
    "notice_archives",
    "job_notice_archive_members",
    "certificate_notice_archive_members",
    "notice_archive_claims",
    "notice_archive_requests",
    "group_sharing_previews",
    "group_sharing_actions",
    "group_sharing_item_fences",
    "group_sharing_approvals",
    "config_snapshots",
    "webhooks",
    "webhook_deliveries",
    "console_audit_events",
]
