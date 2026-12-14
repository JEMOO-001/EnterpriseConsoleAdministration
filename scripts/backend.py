"""Run backend commands with the workspace virtual environment."""

import argparse
import os
import subprocess
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
ROLLUP_FILES = (
    "app/monitoring/usage/rollup_models.py",
    "app/monitoring/usage/usage_rollups.py",
    "tests/test_monitoring_rollup_domain.py",
)
TRUE_WORDS = {"1", "true", "yes", "on"}


def env_setting(name: str) -> str:
    """A CONSOLE_* value from the environment, else the root .env file (the environment wins)."""
    value = os.environ.get(name)
    env_file = ROOT / ".env"
    if value is None and env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, raw = line.partition("=")
            if sep and key.strip() == name:
                value = raw.split("#", 1)[0].strip().strip("'\"")
    return (value or "").strip()


def listen_on_lan(flag: bool) -> bool:
    """--lan, or CONSOLE_LISTEN_LAN=true in the environment or the root .env file."""
    return flag or env_setting("CONSOLE_LISTEN_LAN").lower() in TRUE_WORDS


def production_plan(lan_flag: bool, port: int | None) -> tuple[str, int, list[str]]:
    """(host, port, extra uvicorn arguments) for `serve --production`, or SystemExit with the reason.

    Production run mode needs the built frontend and an https address: either certificate files
    for this process to serve HTTPS itself, or CONSOLE_PUBLIC_ORIGIN when a reverse proxy on this
    machine terminates HTTPS in front of it.
    """
    cert, key = (
        env_setting("CONSOLE_TLS_CERT_FILE"),
        env_setting("CONSOLE_TLS_KEY_FILE"),
    )
    public = env_setting("CONSOLE_PUBLIC_ORIGIN")
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit(
            "The frontend is not built. Run `npm run build` in frontend/ first."
        )
    if bool(cert) != bool(key):
        raise SystemExit(
            "Set both CONSOLE_TLS_CERT_FILE and CONSOLE_TLS_KEY_FILE, or neither."
        )
    if not public:
        raise SystemExit(
            "Set CONSOLE_PUBLIC_ORIGIN to the https address people will open, "
            "for example https://console.example.com:8443. See docs/PRODUCTION.md."
        )
    if not public.lower().startswith("https://"):
        raise SystemExit("CONSOLE_PUBLIC_ORIGIN must start with https://.")
    if cert:
        for name, path in (
            ("CONSOLE_TLS_CERT_FILE", cert),
            ("CONSOLE_TLS_KEY_FILE", key),
        ):
            if not Path(path).is_file():
                raise SystemExit(f"{name} points to a file that does not exist.")
        # Serving HTTPS itself means serving other computers: listen on the network.
        return "0.0.0.0", port or 8443, ["--ssl-certfile", cert, "--ssl-keyfile", key]
    # HTTPS is ended by a reverse proxy on this machine; stay on loopback unless told otherwise.
    return ("0.0.0.0" if listen_on_lan(lan_flag) else "127.0.0.1"), port or 8000, []


ORACLE_FILES = (
    "app/monitoring/hosts/oracle_transport.py",
    "app/monitoring/hosts/oracle_worker.py",
    "app/monitoring/hosts/database_models.py",
    "tests/test_database_metric_oracle_transport.py",
    "tests/test_database_metric_oracle_worker.py",
)


def check_targets(scope: str) -> tuple[str, ...]:
    if scope == "item-sharing-authority":
        return (
            "app/content/sharing_evidence.py",
            "app/content/sharing_authority.py",
            "app/clients/sharing.py",
            "app/inventory/client.py",
            "app/inventory/targets.py",
            "app/content/sharing_permissions.py",
            "app/core/config.py",
            "tests/test_group_sharing_permissions.py",
            "tests/test_sharing_authority.py",
            "tests/test_inventory_client.py",
        )
    if scope == "group-sharing-impact":
        return (
            "app/content/concurrent_detail_reads.py",
            "app/content/service.py",
            "app/content/sharing.py",
            "app/api/dependencies.py",
            "tests/test_access_user_trace.py",
            "app/content/models.py",
            "app/access/evidence.py",
            "app/access/service.py",
            "app/content/sharing_impact.py",
            "app/content/sharing_dependencies.py",
            "app/content/sharing_permissions.py",
            "app/content/sharing_authority.py",
            "app/dependencies/service.py",
            "app/auth/connections.py",
            "app/api/content.py",
            "app/operations/catalog.py",
            "tests/test_group_sharing_impact.py",
            "tests/test_group_sharing_dependencies.py",
            "app/content/sharing_action_models.py",
            "app/content/sharing_action_store.py",
            "app/content/sharing_approval_models.py",
            "app/content/sharing_approval_store.py",
            "app/content/sharing_approval_service.py",
            "app/storage/schema",
            "migrations/versions/0027_notice_archives.py",
            "migrations/versions/0028_group_sharing_actions.py",
            "migrations/versions/0033_group_sharing_approvals.py",
            "tests/test_group_sharing_store.py",
            "tests/test_group_sharing_approvals.py",
            "app/content/sharing_preview_models.py",
            "app/content/sharing_previews.py",
            "app/content/sharing_dispatch.py",
            "app/content/sharing_authority.py",
            "app/inventory/client.py",
            "app/api/group_sharing.py",
            "app/main.py",
            "tests/test_group_sharing_previews.py",
            "tests/test_group_sharing_actions.py",
        )
    if scope == "saved-health-alerts":
        return (
            "app/alerts",
            "app/incidents",
            "app/api/alerts.py",
            "app/api/incidents.py",
            "app/api/job_notices.py",
            "app/api/certificate_notices.py",
            "app/api/notice_archives.py",
            "app/operations/runtime.py",
            "app/operations/worker.py",
            "app/main.py",
            "app/storage/schema",
            "migrations/versions/0014_saved_health_alerts.py",
            "migrations/versions/0015_alert_archive.py",
            "migrations/versions/0016_alert_maintenance.py",
            "migrations/versions/0017_private_incidents.py",
            "migrations/versions/0018_alert_outcome_recovery.py",
            "migrations/versions/0019_job_failure_notices.py",
            "migrations/versions/0020_job_notice_attempts.py",
            "migrations/versions/0021_evaluation_requests.py",
            "migrations/versions/0022_maintenance_requests.py",
            "migrations/versions/0023_archive_requests.py",
            "migrations/versions/0024_incident_requests.py",
            "migrations/versions/0025_certificate_notices.py",
            "migrations/versions/0026_job_request_claims.py",
            "migrations/versions/0027_notice_archives.py",
            "tests/test_saved_health_alerts.py",
            "tests/test_alert_archives.py",
            "tests/test_alert_maintenance.py",
            "tests/test_incidents.py",
            "tests/test_alert_recovery.py",
            "tests/test_job_deadline_evidence.py",
            "tests/test_alert_job_failures.py",
            "tests/test_job_notices.py",
            "tests/test_job_notice_attempts.py",
            "tests/test_evaluation_requests.py",
            "tests/test_maintenance_requests.py",
            "tests/test_archive_requests.py",
            "tests/test_incident_requests.py",
            "tests/test_alert_certificates.py",
            "tests/test_certificate_notices.py",
            "tests/test_job_request_claims.py",
            "tests/test_notice_archives.py",
        )
    if scope == "resource-table":
        return (
            "app/auth/store.py",
            "tests/test_session_expiry_precision.py",
            "app/monitoring/metrics/resource_average_models.py",
            "app/monitoring/metrics/resource_average.py",
            "app/monitoring/usage/comparison.py",
            "tests/test_resource_average.py",
            "app/monitoring/metrics/resource_table_models.py",
            "app/monitoring/metrics/resource_table.py",
            "app/monitoring/metrics/resource_table_storage.py",
            "app/api/usage_history.py",
            "tests/test_resource_table.py",
            "tests/test_resource_table_storage.py",
            "tests/test_resource_table_api.py",
        )
    if scope == "cohort-history":
        return (
            "app/performance/cohort_history_models.py",
            "app/performance/cohort_history_storage.py",
            "app/performance/cohort_storage.py",
            "app/api/cohort_probes.py",
            "tests/test_cohort_history.py",
            "tests/test_cohort_history_storage.py",
            "tests/test_cohort_history_api.py",
        )
    if scope == "hour-statistics":
        return (
            "app/monitoring/metrics/hour_statistics_models.py",
            "app/monitoring/metrics/hour_statistics.py",
            "app/monitoring/metrics/hour_statistics_storage.py",
            "app/monitoring/context.py",
            "app/monitoring/context_models.py",
            "tests/test_hour_statistics.py",
            "tests/test_hour_statistics_storage.py",
            "tests/test_hour_statistics_context_api.py",
        )
    if scope == "cohort-probes":
        return (
            "app/performance",
            "app/api/cohort_probes.py",
            "app/api/dependencies.py",
            "app/auth/connections.py",
            "app/operations/catalog.py",
            "app/operations/runtime.py",
            "app/operations/traces.py",
            "app/operations/trace_store.py",
            "app/storage/schema",
            "app/main.py",
            "migrations/versions/0010_service_query_cohorts.py",
            "tests/test_cohort_domain.py",
            "tests/test_cohort_storage.py",
            "tests/test_cohort_probe.py",
            "tests/test_cohort_api.py",
        )
    if scope == "usage-associations":
        return (
            "app/monitoring/usage/usage_association_models.py",
            "app/monitoring/usage/usage_association_config.py",
            "app/monitoring/usage/usage_associations.py",
            "app/api/usage_associations.py",
            "app/core/config.py",
            "app/main.py",
            "tests/test_usage_associations.py",
            "tests/test_usage_associations_api.py",
            "tests/fixture_usage_associations.py",
            "tests/test_usage_associations_ui_fixture.py",
            "tests/fixture_database_metrics.py",
            "tests/ui_fixture.py",
        )
    if scope == "logging-changes":
        return (
            "app/monitoring/logs/logging_change_models.py",
            "app/monitoring/logs/logging_change_storage.py",
            "app/api/logging_changes.py",
            "app/main.py",
            "tests/test_logging_change_storage.py",
            "tests/test_logging_changes_api.py",
        )
    if scope == "host-network":
        return (
            "app/agent/__init__.py",
            "app/agent/models.py",
            "app/agent/native_network.py",
            "app/agent/network.py",
            "app/agent/windows.py",
            "app/monitoring/hosts/host_models.py",
            "app/monitoring/hosts/host_runtime.py",
            "app/monitoring/metrics/metric_history_models.py",
            "app/monitoring/metrics/metric_history_storage.py",
            "tests/fixture_host_metrics.py",
            "tests/test_agent_network.py",
            "tests/test_host_network.py",
            "tests/test_monitoring_metric_collector.py",
            "tests/test_metric_history_api.py",
            "tests/test_metric_history_storage.py",
        )
    if scope == "host-disk-latency":
        return (
            "app/agent/__init__.py",
            "app/agent/models.py",
            "app/agent/native_windows.py",
            "app/agent/native_disk_latency.py",
            "app/agent/disk_latency.py",
            "app/agent/windows.py",
            "app/monitoring/hosts/host_models.py",
            "app/monitoring/hosts/host_runtime.py",
            "app/monitoring/metrics/metric_history_models.py",
            "app/monitoring/metrics/metric_history_storage.py",
            "tests/fixture_host_metrics.py",
            "tests/test_agent_disk_latency.py",
            "tests/test_host_disk_latency.py",
            "tests/test_metric_history_storage.py",
            "tests/test_metric_history_api.py",
            "tests/test_monitoring_metric_collector.py",
        )
    if scope == "host-handles":
        return (
            "app/agent/__init__.py",
            "app/agent/models.py",
            "app/agent/native_handles.py",
            "app/agent/handles.py",
            "app/agent/windows.py",
            "app/monitoring/hosts/host_models.py",
            "app/monitoring/hosts/host_runtime.py",
            "app/monitoring/metrics/metric_history_models.py",
            "app/monitoring/metrics/metric_history_storage.py",
            "tests/fixture_host_metrics.py",
            "tests/test_agent_handles.py",
            "tests/test_host_handles.py",
            "tests/test_metric_history_api.py",
            "tests/test_metric_history_storage.py",
            "tests/test_monitoring_metric_collector.py",
        )
    if scope == "host-clock":
        return (
            "app/agent/clock_protocol.py",
            "app/agent/http_boundary.py",
            "app/agent/app.py",
            "app/monitoring/hosts/host_clock.py",
            "app/monitoring/hosts/host_clock_models.py",
            "app/monitoring/hosts/host_models.py",
            "app/monitoring/hosts/host_runtime.py",
            "app/monitoring/metrics/metric_storage.py",
            "app/monitoring/metrics/metric_history_models.py",
            "app/monitoring/metrics/metric_history_storage.py",
            "tests/test_agent_clock_protocol.py",
            "tests/test_host_clock.py",
        )
    if scope == "host-restart":
        return (
            "app/agent/__init__.py",
            "app/agent/models.py",
            "app/agent/native_restart_indicators.py",
            "app/agent/restart_indicators.py",
            "app/agent/windows.py",
            "app/monitoring/hosts/host_models.py",
            "app/monitoring/hosts/host_runtime.py",
            "app/monitoring/metrics/metric_history_models.py",
            "app/monitoring/metrics/metric_history_storage.py",
            "tests/fixture_host_metrics.py",
            "tests/test_agent_restart_indicators.py",
            "tests/test_host_restart_indicators.py",
            "tests/test_metric_history_api.py",
        )
    if scope == "host-iis-pools":
        return (
            "app/agent/__init__.py",
            "app/agent/models.py",
            "app/agent/reader.py",
            "app/agent/native_pdh.py",
            "app/agent/native_disk_latency.py",
            "app/agent/native_iis_pools.py",
            "app/agent/iis_pools.py",
            "app/monitoring/hosts/host_models.py",
            "app/monitoring/hosts/host_runtime.py",
            "app/monitoring/metrics/metric_history_models.py",
            "app/monitoring/metrics/metric_history_storage.py",
            "app/monitoring/metrics/metric_storage.py",
            "tests/fixture_host_metrics.py",
            "tests/test_agent_iis_pools.py",
            "tests/test_host_iis_pools.py",
        )
    if scope == "inventory":
        return (
            "app/inventory/platform.py",
            "app/inventory/models.py",
            "app/inventory/service.py",
            "app/inventory/federation.py",
            "app/inventory/federation_validation.py",
            "app/inventory/registry.py",
            "app/inventory/collector.py",
            "tests/test_inventory_platform.py",
            "tests/test_inventory.py",
            "tests/test_inventory_bounds.py",
            "tests/inventory_fixture.py",
            "tests/test_inventory_federation_validation.py",
            "tests/test_inventory_targets.py",
        )
    if scope == "gateway-evidence":
        return (
            "app/inventory/gateways.py",
            "app/inventory/gateway_certificate.py",
            "app/inventory/certificate_expiry.py",
            "app/inventory/certificates.py",
            "app/inventory/service.py",
            "app/operations/catalog.py",
            "tests/test_inventory_gateways.py",
            "tests/test_inventory_gateway_service.py",
            "tests/test_inventory_certificates.py",
        )
    if scope == "data-validation":
        return (
            "app/inventory/data_validation_models.py",
            "app/inventory/data_validation_authority.py",
            "app/inventory/data_validation_projection.py",
            "app/inventory/data_validation_store.py",
            "app/inventory/data_validation_dispatch.py",
            "app/inventory/data_validation_service.py",
            "app/api/data_validation.py",
            "app/inventory/client.py",
            "app/core/config.py",
            "app/operations/catalog.py",
            "app/operations/runtime.py",
            "app/storage/schema",
            "app/operations/traces.py",
            "app/main.py",
            "migrations/versions/0011_data_validation_actions.py",
            "migrations/versions/0012_data_validation_labels.py",
            "tests/data_validation_support.py",
            "tests/test_data_validation_models.py",
            "tests/test_data_validation_projection.py",
            "tests/test_data_validation_client.py",
            "tests/test_data_validation_store.py",
            "tests/test_data_validation_authority.py",
            "tests/test_data_validation_api.py",
        )
    if scope == "metric-history-fixture":
        return (
            "tests/fixture_metric_history.py",
            "tests/test_metric_history_ui_fixture.py",
            "tests/ui_fixture.py",
        )
    if scope == "metric-history":
        return (
            "app/monitoring/metrics/metric_history_models.py",
            "app/monitoring/metrics/metric_history_storage.py",
            "app/api/metric_history.py",
            "app/main.py",
            "tests/test_metric_history_storage.py",
            "tests/test_metric_history_api.py",
        )
    if scope == "log-debug-fixture":
        return (
            "tests/fixture_log_debug.py",
            "tests/ui_fixture.py",
            "tests/test_log_debug_ui_fixture.py",
            "tests/fixture_log_settings.py",
            "tests/test_log_settings_ui_fixture.py",
        )
    if scope == "log-debug-api":
        return (
            "app/auth/store.py",
            "app/monitoring/logs/log_debug_api_models.py",
            "app/monitoring/logs/log_debug_status.py",
            "app/monitoring/logs/log_debug_recovery_worker.py",
            "app/monitoring/logs/log_debug_service.py",
            "app/monitoring/logs/log_debug_service_factory.py",
            "app/api/log_debug.py",
            "app/operations/runtime.py",
            "app/operations/catalog.py",
            "app/operations/traces.py",
            "app/operations/trace_store.py",
            "app/main.py",
            "tests/test_auth_session_reference.py",
            "tests/test_log_debug_status.py",
            "tests/test_log_debug_recovery_worker.py",
            "tests/test_log_debug_service.py",
            "tests/test_log_debug_api.py",
            "tests/test_log_debug_traces.py",
        )
    if scope == "log-debug-recovery-coordinator":
        return (
            "app/monitoring/logs/log_debug_recovery_coordinator.py",
            "app/monitoring/logs/log_debug_recovery_worker.py",
            "app/monitoring/logs/log_debug_recovery_checks.py",
            "app/monitoring/logs/log_debug_recovery_records.py",
            "app/monitoring/logs/log_debug_recovery_store.py",
            "app/monitoring/logs/log_debug_repository.py",
            "app/monitoring/logs/log_debug_store.py",
            "app/core/config.py",
            "app/operations/runtime.py",
            "app/storage/schema",
            "migrations/versions/0009_log_debug_recovery_checks.py",
            "tests/test_log_debug_recovery_worker.py",
            "tests/test_log_debug_recovery_coordinator.py",
            "tests/test_log_debug_recovery_checks.py",
            "tests/test_log_debug_restorer.py",
        )
    if scope == "log-debug-restorer":
        return (
            "app/inventory/client.py",
            "app/monitoring/logs/log_debug_native_authority.py",
            "app/monitoring/logs/log_debug_restorer.py",
            "tests/test_log_debug_native_authority.py",
            "tests/test_log_debug_restorer.py",
        )
    if scope == "log-debug-recovery-storage":
        return (
            "app/monitoring/logs/log_debug_records.py",
            "app/monitoring/logs/log_debug_repository.py",
            "app/monitoring/logs/log_debug_store.py",
            "app/monitoring/logs/log_debug_recovery_records.py",
            "app/monitoring/logs/log_debug_recovery_store.py",
            "app/storage/schema",
            "migrations/versions/0008_log_debug_recovery.py",
            "tests/test_log_debug_recovery_storage.py",
            "tests/test_log_debug_storage.py",
            "tests/test_log_debug_abandonment.py",
            "tests/test_performance_probe_storage.py",
        )
    if scope == "log-debug-recovery-identity":
        return (
            "app/core/config.py",
            "app/monitoring/logs/log_debug_recovery_models.py",
            "app/monitoring/logs/log_debug_recovery_identity.py",
            "tests/test_log_debug_recovery_models.py",
            "tests/test_log_debug_recovery_identity.py",
        )
    if scope == "log-debug-native-authority":
        return (
            "app/monitoring/logs/log_debug_native_authority.py",
            "tests/test_log_debug_native_authority.py",
        )
    if scope == "log-debug-reconciliation":
        return (
            "app/monitoring/logs/log_debug_reconciliation.py",
            "app/monitoring/logs/log_debug_records.py",
            "app/monitoring/logs/log_debug_repository.py",
            "app/monitoring/logs/log_debug_store.py",
            "tests/test_log_debug_reconciliation.py",
        )
    if scope == "log-debug-writer":
        return (
            "app/inventory/client.py",
            "app/monitoring/logs/log_debug_identity.py",
            "app/monitoring/logs/log_debug_writer.py",
            "tests/test_log_debug_writer.py",
        )
    if scope == "content-browse":
        return (
            "app/content/service.py",
            "app/content/models.py",
            "app/content/metadata.py",
            "app/access/service.py",
            "app/dependencies/service.py",
            "app/dependencies/sharing.py",
            "tests/test_dependency_sharing.py",
            "tests/test_content.py",
            "tests/test_access.py",
            "tests/ui_fixture.py",
            "tests/test_content_browsing.py",
            "tests/test_content_metadata.py",
            "app/content/sharing.py",
            "app/api/content.py",
            "app/auth/connections.py",
            "app/operations/catalog.py",
            "tests/test_content_sharing.py",
            "app/operations/traces.py",
            "app/access/evidence.py",
            "tests/test_traces.py",
            "app/clients/sharing.py",
            "app/directory/mapping.py",
            "app/content/extractor.py",
        )
    if scope == "reverse-references":
        return (
            "app/content/extractor.py",
            "app/content/service.py",
            "app/clients/sharing.py",
            "app/dependencies/reverse_models.py",
            "app/dependencies/reverse_store.py",
            "app/dependencies/reverse_index.py",
            "app/dependencies/reverse_lookup.py",
            "app/dependencies/reverse_refresh.py",
            "app/dependencies/reverse_url.py",
            "app/dependencies/reverse_url_models.py",
            "tests/test_reverse_url.py",
            "app/api/reverse_references.py",
            "app/api/dependencies.py",
            "app/auth/connections.py",
            "app/operations/catalog.py",
            "app/operations/runtime.py",
            "app/storage/schema",
            "app/main.py",
            "migrations/versions/0013_reverse_reference_index.py",
            "tests/test_reverse_references.py",
            "tests/test_reverse_references_api.py",
            "tests/test_storage.py",
            "tests/test_log_debug_storage.py",
        )
    if scope == "directory-browse":
        return (
            "app/clients/directory.py",
            "app/directory/models.py",
            "app/directory/service.py",
            "app/directory/mapping.py",
            "app/api/directory.py",
            "app/clients/sharing.py",
            "tests/test_directory.py",
            "tests/test_directory_sorting.py",
        )
    if scope == "log-debug-storage":
        return (
            "app/monitoring/logs/log_debug_records.py",
            "app/monitoring/logs/log_debug_repository.py",
            "app/monitoring/logs/log_debug_store.py",
            "app/storage/schema",
            "migrations/versions/0007_log_debug_obligations.py",
            "tests/test_log_debug_storage.py",
            "tests/test_storage.py",
            "tests/test_performance_probe_storage.py",
            "tests/test_log_debug_dispatch_storage.py",
        )
    if scope == "log-debug-inspection":
        return (
            "app/monitoring/logs/log_debug_identity.py",
            "app/monitoring/logs/log_debug_baseline.py",
            "app/monitoring/logs/log_settings.py",
            "app/inventory/client.py",
            "tests/test_log_debug_inspection.py",
            "tests/test_monitoring_log_settings.py",
            "tests/test_monitoring_log_settings_api.py",
            "tests/test_inventory_client.py",
        )
    if scope == "log-debug-authority":
        return (
            "app/monitoring/logs/log_debug_models.py",
            "app/monitoring/logs/log_debug_authority.py",
            "app/monitoring/logs/log_debug_baseline.py",
            "app/core/config.py",
            "tests/test_log_debug_authority.py",
            "tests/test_log_debug_baseline.py",
        )
    if scope == "storage-cancellation":
        return (
            "app/storage/database.py",
            "app/operations/traces.py",
            "tests/test_storage_shielding.py",
            "tests/test_trace_cancellation.py",
        )
    if scope == "log-settings-fixture":
        return (
            "tests/fixture_log_settings.py",
            "tests/ui_fixture.py",
            "tests/test_log_settings_ui_fixture.py",
        )
    if scope == "log-settings":
        return (
            "app/monitoring/logs/log_settings_models.py",
            "app/monitoring/logs/log_settings.py",
            "app/api/log_settings.py",
            "app/monitoring/service.py",
            "app/main.py",
            "app/operations/catalog.py",
            "tests/test_monitoring_log_settings.py",
            "tests/test_monitoring_log_settings_api.py",
        )
    if scope == "log-codes":
        return (
            "app/monitoring/logs/log_codes.py",
            "app/monitoring/logs/log_models.py",
            "app/monitoring/models.py",
            "app/monitoring/logs/log_reader.py",
            "app/monitoring/logs/log_projection.py",
            "app/monitoring/service.py",
            "app/monitoring/logs/log_center.py",
            "app/monitoring/logs/console_logs.py",
            "app/monitoring/logs/iis_logs.py",
            "app/monitoring/storage.py",
            "app/api/monitoring.py",
            "tests/test_monitoring_log_codes.py",
            "tests/test_monitoring_log_code_api.py",
        )
    if scope == "log-context-fixture":
        return (
            "tests/fixture_log_context.py",
            "tests/ui_fixture.py",
            "tests/test_log_context_ui_fixture.py",
        )
    if scope == "log-context":
        return (
            "app/monitoring/context.py",
            "app/monitoring/context_models.py",
            "app/monitoring/sources.py",
            "app/monitoring/service.py",
            "app/inventory/client.py",
            "app/auth/connections.py",
            "app/api/usage_history.py",
            "app/operations/catalog.py",
            "tests/test_monitoring_log_context.py",
            "tests/test_monitoring_source_witness.py",
            "tests/test_monitoring_log_context_api.py",
        )
    if scope == "native-log-collector":
        return (
            "app/monitoring/collector.py",
            "app/monitoring/storage.py",
            "app/monitoring/logs/log_center.py",
            "app/monitoring/logs/console_logs.py",
            "app/monitoring/logs/log_source_identity.py",
            "app/operations/trace_store.py",
            "app/core/config.py",
            "app/operations/runtime.py",
            "app/api/monitoring.py",
            "app/operations/catalog.py",
            "tests/test_monitoring_native_log_plans.py",
            "tests/test_monitoring_log_storage_fence.py",
            "tests/test_monitoring_native_log_collector.py",
            "tests/test_monitoring_collector.py",
        )
    if scope == "service-fixture":
        return (
            "tests/ui_fixture.py",
            "tests/fixture_performance_probes.py",
            "tests/fixture_service_probes.py",
            "tests/test_service_probes_ui_fixture.py",
        )
    if scope == "performance-admission":
        return (
            "app/operations/catalog.py",
            "tests/test_performance_server_api.py",
            "tests/test_performance_service_api.py",
        )
    if scope == "service-probes":
        return (
            "app/performance",
            "app/auth/connections.py",
            "app/api/performance.py",
            "app/core/config.py",
            "app/main.py",
            "app/operations/catalog.py",
            "tests/test_performance_service_config.py",
            "tests/test_performance_service_probes.py",
            "tests/test_performance_service_https.py",
            "tests/test_performance_service_api.py",
            "tests/test_service_lifecycle.py",
            "tests/test_service_lifecycle_api.py",
            "tests/test_service_lifecycle_mapping.py",
        )
    if scope == "server-probes":
        return (
            "app/performance",
            "app/inventory/client.py",
            "app/monitoring/sources.py",
            "app/auth/connections.py",
            "app/api/performance.py",
            "app/operations/catalog.py",
            "app/main.py",
            "tests/test_performance_server_probes.py",
            "tests/test_performance_server_https.py",
            "tests/test_performance_server_api.py",
        )
    if scope == "comparison":
        return (
            "app/monitoring/usage/comparison_models.py",
            "app/monitoring/usage/comparison.py",
            "app/monitoring/usage/comparison_storage.py",
            "app/api/usage_history.py",
            "app/monitoring/storage.py",
            "app/monitoring/context.py",
            "app/monitoring/context_models.py",
            "tests/test_monitoring_usage_comparison.py",
            "tests/test_usage_comparison_boundary.py",
            "tests/test_usage_comparison_boundary_api.py",
        )
    if scope == "comparison-fixture":
        return (
            "tests/fixture_usage_comparison.py",
            "tests/ui_fixture.py",
            "tests/monitoring_fixture.py",
            "tests/test_usage_comparison_ui_fixture.py",
        )
    if scope == "performance-fixture":
        return (
            "tests/ui_fixture.py",
            "tests/fixture_performance_probes.py",
            "tests/test_performance_ui_fixture.py",
            "tests/test_ui_fixture_operations.py",
        )
    if scope == "performance-storage":
        return (
            "app/performance",
            "app/auth/connections.py",
            "app/api/dependencies.py",
            "app/storage/schema",
            "migrations/versions/0006_performance_probes.py",
            "tests/test_performance_probe_storage.py",
            "tests/test_storage.py",
        )
    if scope == "performance-connected":
        return (
            "app/performance",
            "app/api/performance.py",
            "app/auth/connections.py",
            "app/clients/sharing.py",
            "app/clients/endpoints.py",
            "app/operations/catalog.py",
            "tests/test_performance_probe_api.py",
        )
    if scope == "performance-https":
        return (
            "app/performance/probes.py",
            "app/performance/network_phases.py",
            "app/clients/sharing.py",
            "app/clients/endpoints.py",
            "app/operations/catalog.py",
            "tests/test_performance_probe_https.py",
        )
    if scope == "performance-probes":
        return (
            "app/performance/probes.py",
            "app/performance/network_phases.py",
            "app/clients/sharing.py",
            "tests/test_performance_probes.py",
            "tests/test_performance_network_phases.py",
        )
    if scope == "performance-phases":
        return (
            "app/performance/network_phases.py",
            "tests/test_performance_network_phases.py",
        )
    if scope == "performance":
        return (
            "app/performance",
            "app/api/performance.py",
            "app/operations/runtime.py",
            "app/main.py",
            "tests/test_performance_diagnosis.py",
            "tests/test_performance_api.py",
        )
    if scope == "performance-domain":
        return (
            "app/performance/__init__.py",
            "app/performance/models.py",
            "app/performance/diagnosis.py",
            "tests/test_performance_diagnosis.py",
        )
    if scope in ("sqlserver", "sqlserver-setup"):
        helpers = tuple(
            str(path.relative_to(BACKEND))
            for path in sorted(
                (BACKEND / "app/monitoring/hosts").glob("sqlserver_*.py")
            )
        )
        tests = tuple(
            str(path.relative_to(BACKEND))
            for path in sorted(
                (BACKEND / "tests").glob("test_database_metric_sqlserver_*.py")
            )
        )
        if not helpers or not tests:
            raise RuntimeError(
                "SQL Server scoped source and test files are required before checks."
            )
        shared = (
            "app/monitoring/native_adapters.py",
            "app/monitoring/hosts/database_runtime.py",
            "app/monitoring/hosts/database_queries.py",
            "tests/test_database_metric_native_adapters.py",
        )
        startup = ("app/monitoring/native_worker_spawn.py",)
        return (
            (*helpers, *startup, *tests, *shared)
            if scope == "sqlserver-setup"
            else (*helpers, *startup, *tests)
        )
    if scope == "oracle-setup":
        return (
            *ORACLE_FILES,
            "tests/test_database_metric_oracle_startup.py",
            "app/monitoring/native_worker_spawn.py",
            "app/monitoring/native_adapters.py",
            "app/monitoring/hosts/database_runtime.py",
            "app/monitoring/hosts/oracle_tls.py",
            "tests/test_database_metric_native_adapters.py",
        )
    if scope == "log-center":
        return (
            "app/monitoring/logs/log_center.py",
            "app/monitoring/models.py",
            "app/api/monitoring.py",
            "app/operations/runtime.py",
            "tests/test_monitoring_log_center.py",
            "tests/test_monitoring_api.py",
        )
    if scope == "console-logs":
        return (
            "app/monitoring/logs/console_logs.py",
            "app/operations/trace_store.py",
            "tests/test_monitoring_console_logs.py",
        )
    if scope == "iis-logs":
        return ("app/monitoring/logs/iis_logs.py", "tests/test_monitoring_iis_logs.py")
    if scope == "rollup":
        return ROLLUP_FILES
    if scope == "oracle":
        helpers = tuple(
            str(path.relative_to(BACKEND))
            for path in sorted((BACKEND / "app/monitoring/hosts").glob("oracle_*.py"))
        )
        return tuple(
            dict.fromkeys(
                (
                    *ORACLE_FILES,
                    *helpers,
                    "app/monitoring/native_worker_spawn.py",
                    "tests/test_database_metric_oracle_startup.py",
                )
            )
        )
    if scope == "history":
        files = (
            "app/monitoring/usage/history_models.py",
            "app/monitoring/usage/history_storage.py",
            "app/api/usage_history.py",
            "app/monitoring/storage.py",
            "app/storage/schema",
            "app/monitoring/usage/usage_models.py",
            "app/monitoring/service.py",
            "migrations/versions/0004_usage_history.py",
            "tests/test_monitoring_usage_history.py",
        )
        return (*ROLLUP_FILES, *files)
    if scope == "metric-collector":
        return (
            "app/monitoring/metrics/metric_collector.py",
            "app/monitoring/metrics/metric_collector_models.py",
            "app/monitoring/metrics/metric_storage.py",
            "app/monitoring/metrics/metric_schema.py",
            "app/core/config.py",
            "app/operations/runtime.py",
            "app/operations/models.py",
            "app/operations/records.py",
            "app/operations/catalog.py",
            "app/operations/self_health.py",
            "app/api/monitoring.py",
            "migrations/versions/0005_metric_collections.py",
            "tests/test_monitoring_metric_collector.py",
        )
    if scope == "operations-readiness":
        return (
            "app/operations/explorer.py",
            "app/operations/readiness.py",
            "app/operations/config_drift.py",
            "app/operations/config_drift_store.py",
            "app/operations/runtime.py",
            "app/operations/models.py",
            "app/api/operations.py",
            "app/health/service.py",
            "app/main.py",
            "app/storage/schema",
            "migrations/versions/0031_config_snapshots.py",
            "tests/test_operations_readiness.py",
            "tests/test_storage.py",
            "tests/test_health.py",
        )
    return ("app", "tests", "migrations")


def run_module(module: str, *arguments: str) -> None:
    subprocess.run([str(PYTHON), "-m", module, *arguments], cwd=BACKEND, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=[
            "serve",
            "ui-fixture",
            "check",
            "format",
            "probe",
            "content",
            "audit",
            "migrate",
            "storage-status",
        ],
    )
    parser.add_argument("--background", action="store_true")
    parser.add_argument(
        "--production",
        action="store_true",
        help="Serve the built frontend over HTTPS from one process; see docs/PRODUCTION.md.",
    )
    parser.add_argument(
        "--lan",
        action="store_true",
        help="Also listen on the local network (default: this machine only). "
        "CONSOLE_LISTEN_LAN=true in .env does the same.",
    )
    parser.add_argument(
        "--port", type=int, help="Override the development server port."
    )
    parser.add_argument(
        "--slice",
        choices=[
            "all",
            "item-sharing-authority",
            "group-sharing-impact",
            "saved-health-alerts",
            "resource-table",
            "cohort-history",
            "hour-statistics",
            "cohort-probes",
            "monitoring",
            "agent",
            "database",
            "hosts",
            "inventory",
            "rollup",
            "oracle",
            "history",
            "metric-collector",
            "metric-history",
            "metric-history-fixture",
            "host-network",
            "host-disk-latency",
            "host-handles",
            "host-clock",
            "host-restart",
            "host-iis-pools",
            "logging-changes",
            "usage-associations",
            "console-logs",
            "iis-logs",
            "log-center",
            "oracle-setup",
            "sqlserver",
            "sqlserver-setup",
            "performance",
            "performance-domain",
            "performance-phases",
            "performance-probes",
            "performance-https",
            "performance-connected",
            "performance-storage",
            "performance-fixture",
            "comparison",
            "comparison-fixture",
            "server-probes",
            "service-probes",
            "performance-admission",
            "service-fixture",
            "native-log-collector",
            "log-context",
            "log-context-fixture",
            "log-codes",
            "log-settings",
            "log-settings-fixture",
            "storage-cancellation",
            "log-debug-authority",
            "log-debug-inspection",
            "log-debug-storage",
            "log-debug-writer",
            "log-debug-reconciliation",
            "log-debug-native-authority",
            "log-debug-recovery-identity",
            "log-debug-recovery-storage",
            "log-debug-restorer",
            "log-debug-recovery-coordinator",
            "log-debug-api",
            "log-debug-fixture",
            "directory-browse",
            "content-browse",
            "reverse-references",
            "data-validation",
            "gateway-evidence",
            "operations-readiness",
        ],
        default="all",
        help="Run one bounded backend test group while building; all remains the default.",
    )
    arguments = parser.parse_args()
    if arguments.port is not None and (
        arguments.command not in ("serve", "ui-fixture")
        or not 1 <= arguments.port <= 65535
    ):
        parser.error("--port requires a server command and a port from 1 to 65535.")
    if not PYTHON.exists():
        parser.error(
            "Create .venv and install backend dependencies first; see README.md."
        )
    if arguments.command == "check" and arguments.background:
        runtime = ROOT / ".runtime"
        runtime.mkdir(exist_ok=True)
        log_path = runtime / f"backend-check-{arguments.slice}.log"
        command = [
            str(PYTHON),
            str(Path(__file__).resolve()),
            "check",
            "--slice",
            arguments.slice,
        ]
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                command,
                cwd=ROOT,
                stdout=log,
                stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        print(f"Backend check started (PID {process.pid}); result log: {log_path}.")
        return
    if arguments.command == "check":
        targets = check_targets(arguments.slice)
        run_module("ruff", "check", *targets)
        run_module("ruff", "format", "--check", *targets)
        patterns = {
            "saved-health-alerts": (
                "test_notice_archives.py",
                "test_job_request_claims.py",
                "test_certificate_notices.py",
                "test_alert_certificates.py",
                "test_incident_requests.py",
                "test_archive_requests.py",
                "test_maintenance_requests.py",
                "test_evaluation_requests.py",
                "test_job_notice_attempts.py",
                "test_job_notices.py",
                "test_alert_job_failures.py",
                "test_job_deadline_evidence.py",
                "test_alert_recovery.py",
                "test_saved_health_alerts.py",
                "test_alert_archives.py",
                "test_alert_maintenance.py",
                "test_incidents.py",
                "test_storage.py",
                "test_storage_shielding.py",
                "test_jobs.py",
                "test_auth.py",
                "test_auth_session_reference.py",
            ),
            "resource-table": (
                "test_session_expiry_precision.py",
                "test_resource_average.py",
                "test_monitoring_usage_comparison.py",
                "test_usage_comparison_boundary.py",
                "test_resource_table.py",
                "test_resource_table_storage.py",
                "test_resource_table_api.py",
                "test_hour_statistics.py",
                "test_hour_statistics_storage.py",
                "test_hour_statistics_context_api.py",
                "test_monitoring_usage_history.py",
                "test_monitoring_rollup_domain.py",
                "test_monitoring_source_witness.py",
                "test_storage_shielding.py",
                "test_auth.py",
                "test_auth_session_reference.py",
                "test_logging_changes_api.py",
                "test_performance_api.py",
            ),
            "cohort-history": (
                "test_cohort_history.py",
                "test_cohort_history_storage.py",
                "test_cohort_history_api.py",
                "test_cohort_domain.py",
                "test_cohort_storage.py",
                "test_cohort_probe.py",
                "test_cohort_api.py",
                "test_trace_cancellation.py",
                "test_storage_shielding.py",
                "test_performance_api.py",
                "test_performance_probe_storage.py",
            ),
            "hour-statistics": (
                "test_hour_statistics.py",
                "test_hour_statistics_storage.py",
                "test_hour_statistics_context_api.py",
                "test_monitoring_log_context.py",
                "test_monitoring_log_context_api.py",
                "test_monitoring_usage_comparison.py",
                "test_monitoring_usage_history.py",
                "test_monitoring_rollup_domain.py",
                "test_monitoring_source_witness.py",
                "test_usage_comparison_boundary_api.py",
            ),
            "cohort-probes": (
                "test_cohort_domain.py",
                "test_cohort_storage.py",
                "test_cohort_probe.py",
                "test_cohort_api.py",
                "test_service_lifecycle.py",
                "test_service_lifecycle_api.py",
                "test_service_lifecycle_mapping.py",
                "test_performance_probe_storage.py",
                "test_storage.py",
                "test_traces.py",
                "test_trace_cancellation.py",
                "test_jobs.py",
                "test_performance_service_api.py",
            ),
            "usage-associations": (
                "test_usage_associations.py",
                "test_usage_associations_api.py",
                "test_usage_associations_ui_fixture.py",
                "test_monitoring_source_witness.py",
                "test_metric_history_api.py",
                "test_metric_history_ui_fixture.py",
                "test_ui_fixture_operations.py",
                "test_monitoring_usage_comparison.py",
                "test_usage_comparison_ui_fixture.py",
            ),
            "logging-changes": (
                "test_logging_change_storage.py",
                "test_logging_changes_api.py",
                "test_log_debug_status.py",
                "test_auth.py",
                "test_ui_fixture_operations.py",
            ),
            "metric-history-fixture": (
                "test_metric_history_ui_fixture.py",
                "test_metric_history_api.py",
                "test_usage_comparison_ui_fixture.py",
                "test_log_debug_ui_fixture.py",
                "test_ui_fixture_operations.py",
            ),
            "metric-history": (
                "test_metric_history_storage.py",
                "test_metric_history_api.py",
                "test_monitoring_metric_collector.py",
                "test_ui_fixture_operations.py",
            ),
            "host-disk-latency": (
                "test_agent_app.py",
                "test_agent_windows.py",
                "test_agent_network.py",
                "test_agent_disk_latency.py",
                "test_host_metric_api.py",
                "test_host_network.py",
                "test_host_disk_latency.py",
                "test_monitoring_metric_collector.py",
                "test_metric_history_storage.py",
                "test_metric_history_api.py",
            ),
            "host-handles": (
                "test_agent_app.py",
                "test_agent_windows.py",
                "test_agent_network.py",
                "test_agent_disk_latency.py",
                "test_agent_handles.py",
                "test_host_metric_api.py",
                "test_host_network.py",
                "test_host_disk_latency.py",
                "test_host_handles.py",
                "test_monitoring_metric_collector.py",
                "test_metric_history_storage.py",
                "test_metric_history_api.py",
                "test_metric_history_ui_fixture.py",
            ),
            "host-clock": (
                "test_agent_clock_protocol.py",
                "test_host_clock.py",
                "test_agent_app.py",
                "test_agent_windows.py",
                "test_agent_network.py",
                "test_agent_disk_latency.py",
                "test_agent_handles.py",
                "test_host_metric_api.py",
                "test_host_network.py",
                "test_host_disk_latency.py",
                "test_host_handles.py",
                "test_monitoring_metric_collector.py",
                "test_metric_history_storage.py",
                "test_metric_history_api.py",
                "test_metric_history_ui_fixture.py",
                "test_monitoring_log_center.py",
                "test_monitoring_iis_logs.py",
                "test_monitoring_api.py",
            ),
            "host-restart": (
                "test_agent_restart_indicators.py",
                "test_host_restart_indicators.py",
                "test_agent_clock_protocol.py",
                "test_host_clock.py",
                "test_agent_app.py",
                "test_agent_windows.py",
                "test_agent_network.py",
                "test_agent_disk_latency.py",
                "test_agent_handles.py",
                "test_host_metric_api.py",
                "test_host_network.py",
                "test_host_disk_latency.py",
                "test_host_handles.py",
                "test_monitoring_metric_collector.py",
                "test_metric_history_storage.py",
                "test_metric_history_api.py",
                "test_metric_history_ui_fixture.py",
                "test_monitoring_log_center.py",
                "test_monitoring_iis_logs.py",
                "test_monitoring_api.py",
            ),
            "host-iis-pools": (
                "test_agent_iis_pools.py",
                "test_host_iis_pools.py",
                "test_agent_disk_latency.py",
                "test_agent_app.py",
                "test_agent_windows.py",
                "test_agent_network.py",
                "test_agent_handles.py",
                "test_agent_restart_indicators.py",
                "test_agent_clock_protocol.py",
                "test_host_metric_api.py",
                "test_host_network.py",
                "test_host_disk_latency.py",
                "test_host_handles.py",
                "test_host_restart_indicators.py",
                "test_host_clock.py",
                "test_monitoring_metric_collector.py",
                "test_metric_history_storage.py",
                "test_metric_history_api.py",
                "test_metric_history_ui_fixture.py",
            ),
            "host-network": (
                "test_agent_app.py",
                "test_agent_windows.py",
                "test_agent_network.py",
                "test_host_metric_api.py",
                "test_host_network.py",
                "test_monitoring_metric_collector.py",
                "test_metric_history_storage.py",
                "test_metric_history_api.py",
            ),
            "log-debug-fixture": (
                "test_log_debug_ui_fixture.py",
                "test_log_settings_ui_fixture.py",
                "test_log_context_ui_fixture.py",
                "test_ui_fixture_operations.py",
                "test_log_debug_api.py",
            ),
            "log-debug-api": (
                "test_auth_session_reference.py",
                "test_log_debug_status.py",
                "test_log_debug_recovery_worker.py",
                "test_log_debug_service.py",
                "test_log_debug_api.py",
                "test_log_debug_traces.py",
                "test_log_debug_native_authority.py",
                "test_log_debug_reconciliation.py",
                "test_auth.py",
                "test_jobs.py",
                "test_traces.py",
                "test_trace_cancellation.py",
                "test_monitoring_log_settings_api.py",
            ),
            "log-debug-recovery-coordinator": (
                "test_log_debug_recovery_worker.py",
                "test_log_debug_recovery_coordinator.py",
                "test_log_debug_recovery_checks.py",
                "test_log_debug_recovery_storage.py",
                "test_log_debug_restorer.py",
                "test_log_debug_reconciliation.py",
                "test_log_debug_abandonment.py",
                "test_log_debug_storage.py",
                "test_log_debug_dispatch_storage.py",
                "test_storage.py",
                "test_performance_probe_storage.py",
                "test_jobs.py",
                "test_auth.py",
            ),
            "log-debug-restorer": (
                "test_log_debug_restorer.py",
                "test_log_debug_recovery_storage.py",
                "test_log_debug_reconciliation.py",
                "test_log_debug_writer.py",
                "test_log_debug_native_authority.py",
                "test_inventory_client.py",
            ),
            "log-debug-recovery-storage": (
                "test_log_debug_recovery_storage.py",
                "test_log_debug_reconciliation.py",
                "test_log_debug_dispatch_storage.py",
                "test_log_debug_storage.py",
                "test_log_debug_abandonment.py",
                "test_performance_probe_storage.py",
                "test_storage.py",
            ),
            "log-debug-recovery-identity": (
                "test_log_debug_recovery_models.py",
                "test_log_debug_recovery_identity.py",
                "test_log_debug_native_authority.py",
                "test_log_debug_authority.py",
                "test_log_debug_baseline.py",
                "test_monitoring_collector.py",
                "test_inventory_collector.py",
            ),
            "log-debug-native-authority": (
                "test_log_debug_native_authority.py",
                "test_log_debug_authority.py",
                "test_log_debug_inspection.py",
                "test_inventory_client.py",
                "test_monitoring_sources.py",
                "test_monitoring_source_witness.py",
                "test_log_debug_writer.py",
            ),
            "log-debug-reconciliation": (
                "test_log_debug_reconciliation.py",
                "test_log_debug_dispatch_storage.py",
                "test_log_debug_storage.py",
                "test_log_debug_writer.py",
            ),
            "log-debug-writer": (
                "test_log_debug_writer.py",
                "test_inventory_client.py",
                "test_log_debug_inspection.py",
                "test_log_debug_baseline.py",
                "test_log_debug_storage.py",
                "test_log_debug_dispatch_storage.py",
            ),
            "data-validation": (
                "test_data_validation*.py",
                "test_inventory_client.py",
                "test_inventory_collector.py",
                "test_inventory_federation_validation.py",
                "test_inventory.py",
                "test_log_debug_writer.py",
                "test_log_debug_native_authority.py",
                "test_log_debug_api.py",
                "test_monitoring_sources.py",
                "test_storage.py",
                "test_storage_shielding.py",
                "test_traces.py",
                "test_trace_cancellation.py",
                "test_auth.py",
                "test_auth_session_reference.py",
            ),
            "content-browse": (
                "test_content.py",
                "test_content_browsing.py",
                "test_content_metadata.py",
                "test_content_sharing.py",
                "test_dependency_sharing.py",
                "test_access.py",
                "test_auth.py",
                "test_ui_fixture_operations.py",
                "test_traces.py",
                "test_trace_cancellation.py",
            ),
            "item-sharing-authority": (
                "test_sharing_authority.py",
                "test_group_sharing_permissions.py",
                "test_config.py",
                "test_inventory_client.py",
                "test_data_validation_client.py",
                "test_content_sharing.py",
            ),
            "directory-browse": ("test_directory.py", "test_directory_sorting.py"),
            "reverse-references": (
                "test_reverse_references.py",
                "test_reverse_references_api.py",
                "test_reverse_url.py",
                "test_content.py",
                "test_content_browsing.py",
                "test_content_metadata.py",
                "test_dependency_sharing.py",
                "test_access.py",
                "test_auth.py",
                "test_storage.py",
                "test_storage_shielding.py",
                "test_log_debug_storage.py",
                "test_traces.py",
                "test_trace_cancellation.py",
                "test_jobs.py",
                "test_ui_fixture_operations.py",
            ),
            "log-debug-authority": (
                "test_log_debug_authority.py",
                "test_log_debug_baseline.py",
                "test_auth.py",
                "test_monitoring_log_settings_api.py",
            ),
            "log-debug-inspection": (
                "test_log_debug_inspection.py",
                "test_log_debug_baseline.py",
                "test_monitoring_log_settings.py",
                "test_monitoring_log_settings_api.py",
                "test_inventory_client.py",
                "test_monitoring_sources.py",
                "test_monitoring_source_witness.py",
            ),
            "log-debug-storage": (
                "test_log_debug_storage.py",
                "test_log_debug_dispatch_storage.py",
                "test_storage.py",
                "test_storage_shielding.py",
                "test_performance_probe_storage.py",
                "test_monitoring_usage_history.py",
            ),
            "storage-cancellation": (
                "test_storage_shielding.py",
                "test_trace_cancellation.py",
                "test_storage.py",
                "test_traces.py",
                "test_jobs.py",
            ),
            "log-settings-fixture": (
                "test_log_settings_ui_fixture.py",
                "test_log_context_ui_fixture.py",
                "test_ui_fixture_operations.py",
            ),
            "log-settings": (
                "test_monitoring_log_settings.py",
                "test_monitoring_log_settings_api.py",
                "test_inventory_client.py",
                "test_monitoring_sources.py",
                "test_monitoring_api.py",
                "test_monitoring_logs.py",
                "test_monitoring_source_witness.py",
                "test_monitoring_log_context_api.py",
                "test_monitoring_log_code_api.py",
                "test_performance_server_api.py",
                "test_performance_service_api.py",
                "test_auth.py",
                "test_traces.py",
            ),
            "log-codes": (
                "test_monitoring_log_codes.py",
                "test_monitoring_log_code_api.py",
                "test_monitoring_logs.py",
                "test_monitoring_api.py",
                "test_monitoring_storage.py",
                "test_monitoring_console_logs.py",
                "test_monitoring_iis_logs.py",
                "test_monitoring_log_center.py",
                "test_monitoring_tail.py",
                "test_monitoring_collector.py",
                "test_monitoring_native_log_plans.py",
                "test_monitoring_native_log_collector.py",
                "test_monitoring_log_context.py",
                "test_monitoring_log_context_api.py",
            ),
            "log-context-fixture": (
                "test_log_context_ui_fixture.py",
                "test_usage_comparison_ui_fixture.py",
                "test_service_probes_ui_fixture.py",
                "test_performance_ui_fixture.py",
                "test_ui_fixture_operations.py",
            ),
            "log-context": (
                "test_monitoring_log_context.py",
                "test_monitoring_source_witness.py",
                "test_monitoring_log_context_api.py",
                "test_inventory_client.py",
                "test_monitoring_sources.py",
                "test_monitoring_logs.py",
                "test_monitoring_usage.py",
                "test_monitoring_usage_comparison.py",
                "test_monitoring_usage_history.py",
                "test_monitoring_storage.py",
                "test_monitoring_api.py",
                "test_monitoring_collector.py",
                "test_performance_server_api.py",
                "test_performance_service_api.py",
            ),
            "native-log-collector": (
                "test_monitoring_native_log_plans.py",
                "test_monitoring_native_log_collector.py",
                "test_monitoring_log_storage_fence.py",
                "test_monitoring_collector.py",
                "test_monitoring_console_logs.py",
                "test_monitoring_iis_logs.py",
                "test_monitoring_log_center.py",
                "test_monitoring_api.py",
                "test_monitoring_usage_history.py",
                "test_traces.py",
                "test_service_probes_ui_fixture.py",
            ),
            "service-fixture": (
                "test_service_probes_ui_fixture.py",
                "test_performance_ui_fixture.py",
                "test_ui_fixture_operations.py",
                "test_usage_comparison_ui_fixture.py",
            ),
            "performance-admission": (
                "test_performance_server_api.py",
                "test_performance_service_api.py",
            ),
            "service-probes": (
                "test_performance_*.py",
                "test_service_lifecycle.py",
                "test_service_lifecycle_api.py",
                "test_service_lifecycle_mapping.py",
                "test_monitoring_sources.py",
                "test_inventory_client.py",
            ),
            "server-probes": (
                "test_performance_*.py",
                "test_monitoring_sources.py",
                "test_inventory_client.py",
            ),
            "comparison": (
                "test_monitoring_usage_comparison.py",
                "test_usage_comparison_boundary.py",
                "test_usage_comparison_boundary_api.py",
                "test_monitoring_usage_history.py",
                "test_monitoring_rollup_domain.py",
                "test_monitoring_api.py",
                "test_monitoring_log_context.py",
                "test_monitoring_log_context_api.py",
                "test_usage_comparison_ui_fixture.py",
            ),
            "comparison-fixture": (
                "test_usage_comparison_ui_fixture.py",
                "test_performance_ui_fixture.py",
                "test_ui_fixture_operations.py",
            ),
            "performance-fixture": (
                "test_performance_ui_fixture.py",
                "test_ui_fixture_operations.py",
                "test_access.py",
            ),
            "performance-storage": (
                "test_performance_probe_storage.py",
                "test_storage.py",
                "test_performance_api.py",
                "test_performance_probe_api.py",
            ),
            "performance-connected": (
                "test_performance_probe_api.py",
                "test_performance_api.py",
                "test_traces.py",
                "test_auth.py",
            ),
            "performance-https": ("test_performance_probe_https.py",),
            "performance-probes": (
                "test_performance_probes.py",
                "test_performance_network_phases.py",
                "test_content.py",
                "test_dependencies.py",
                "test_auth.py",
                "test_traces.py",
            ),
            "performance-phases": ("test_performance_network_phases.py",),
            "performance": ("test_performance_*.py",),
            "performance-domain": ("test_performance_diagnosis.py",),
            "monitoring": ("test_monitoring_*.py",),
            "agent": ("test_agent_*.py",),
            "database": ("test_database_metric_*.py",),
            "hosts": ("test_host_metric_*.py",),
            "inventory": ("test_inventory.py", "test_inventory_*.py"),
            "gateway-evidence": (
                "test_inventory.py",
                "test_inventory_*.py",
                "test_health.py",
                "test_traces.py",
                "test_performance_probes.py",
                "test_storage.py",
            ),
            "operations-readiness": (
                "test_operations_readiness.py",
                "test_storage.py",
                "test_health.py",
                "test_jobs.py",
                "test_traces.py",
            ),
            "group-sharing-impact": (
                "test_group_sharing_previews.py",
                "test_group_sharing_actions.py",
                "test_group_sharing_additive.py",
                "test_group_sharing_store.py",
                "test_group_sharing_approvals.py",
                "test_group_sharing_impact.py",
                "test_group_sharing_dependencies.py",
                "test_access_user_trace.py",
                "test_sharing_authority.py",
                "test_dependency_sharing.py",
                "test_access.py",
                "test_content_sharing.py",
                "test_auth.py",
                "test_traces.py",
                "test_trace_cancellation.py",
                "test_storage.py",
                "test_storage_shielding.py",
            ),
            "rollup": ("test_monitoring_rollup_*.py",),
            "oracle": ("test_database_metric_oracle_*.py",),
            "history": (
                "test_monitoring_usage_history.py",
                "test_monitoring_rollup_domain.py",
            ),
            "metric-collector": ("test_monitoring_metric_collector.py",),
            "console-logs": ("test_monitoring_console_logs.py",),
            "iis-logs": ("test_monitoring_iis_logs.py",),
            "log-center": ("test_monitoring_log_center.py", "test_monitoring_api.py"),
            "oracle-setup": (
                "test_database_metric_native_adapters.py",
                "test_database_metric_oracle_*.py",
            ),
            "sqlserver": ("test_database_metric_sqlserver_*.py",),
            "sqlserver-setup": (
                "test_database_metric_sqlserver_*.py",
                "test_database_metric_native_adapters.py",
            ),
        }
        tests = [
            str(path.relative_to(BACKEND))
            for pattern in patterns.get(arguments.slice, ())
            for path in sorted((BACKEND / "tests").glob(pattern))
        ]
        # Each run owns its temporary area; interrupted or concurrent checks
        # must never remove or reuse another run's SQLite files.
        basetemp = ROOT / ".runtime" / f"pytest-{arguments.slice}-{uuid4().hex}"
        basetemp.parent.mkdir(parents=True, exist_ok=True)
        run_module(
            "pytest",
            "-q",
            "--tb=short",
            f"--maxfail={os.environ.get('CONSOLE_PYTEST_MAXFAIL', '3')}",
            "--basetemp",
            str(basetemp),
            *tests,
        )
        print(f"Backend {arguments.slice} check completed successfully.", flush=True)
    elif arguments.command == "format":
        targets = check_targets(arguments.slice)
        run_module("ruff", "check", "--fix", *targets)
        run_module("ruff", "format", *targets)
    elif arguments.command == "migrate":
        # Applies versioned migrations to CONSOLE_DATABASE_URL (or the local SQLite file).
        run_module("app.storage", "upgrade")
    elif arguments.command == "storage-status":
        run_module("app.storage", "status")
    elif arguments.command == "probe":
        run_module("app.health")
    elif arguments.command == "content":
        run_module("app.content")
    elif arguments.command == "audit":
        run_module("pip_audit")
    else:
        fixture = arguments.command == "ui-fixture"
        port = arguments.port or (8001 if fixture else 8000)
        module = "tests.ui_fixture:app" if fixture else "app.main:app"
        log_name = "fixture-backend.log" if fixture else "backend.log"
        if arguments.port is not None:
            log_name = f"{'fixture-backend' if fixture else 'backend'}-{port}.log"
        lan = listen_on_lan(arguments.lan)
        host = "0.0.0.0" if lan else "127.0.0.1"
        tls_arguments: list[str] = []
        if arguments.production:
            host, port, tls_arguments = production_plan(arguments.lan, arguments.port)
            lan = host != "127.0.0.1"
            os.environ["CONSOLE_SERVE_FRONTEND"] = "true"
        command = [
            str(PYTHON),
            "-m",
            "uvicorn",
            module,
            "--host",
            # This machine only by default; --lan also listens on the local network.
            host,
            "--port",
            str(port),
            "--no-server-header",
            "--no-access-log",
            "--ws-max-size",
            "8192",
            "--ws-max-queue",
            "2",
            *tls_arguments,
        ]
        if arguments.background:
            runtime = ROOT / ".runtime"
            runtime.mkdir(exist_ok=True)
            with (runtime / log_name).open("a", encoding="utf-8") as log:
                process = subprocess.Popen(
                    command,
                    cwd=BACKEND,
                    stdout=log,
                    stderr=log,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
            where = (
                f"{env_setting('CONSOLE_PUBLIC_ORIGIN')} (production mode)"
                if arguments.production
                else (
                    f"http://127.0.0.1:{port} and http://<this-machine-LAN-IP>:{port}"
                    if lan
                    else f"http://127.0.0.1:{port} (this machine only)"
                )
            )
            print(
                f"Backend listening on {where} (PID {process.pid}); startup log: .runtime/{log_name}."
            )
        else:
            subprocess.run(command, cwd=BACKEND, check=True)


if __name__ == "__main__":
    main()
