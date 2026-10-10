"""Run backend commands with the workspace virtual environment."""
import argparse
import os
import subprocess
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
ROLLUP_FILES = ("app/monitoring/rollup_models.py", "app/monitoring/usage_rollups.py",
                "tests/test_monitoring_rollup_domain.py")
ORACLE_FILES = ("app/monitoring/oracle_transport.py", "app/monitoring/oracle_worker.py",
                "app/monitoring/database_models.py", "tests/test_database_metric_oracle_transport.py",
                "tests/test_database_metric_oracle_worker.py")


def check_targets(scope: str) -> tuple[str, ...]:
    if scope == "content-browse":
        return ("app/content/service.py", "app/content/models.py", "app/access/service.py",
                "tests/test_content.py", "tests/test_access.py", "tests/ui_fixture.py",
                "tests/test_content_browsing.py")
    if scope == "directory-browse":
        return ("app/clients/directory.py", "app/directory/models.py", "app/directory/service.py",
                "app/api/directory.py", "tests/test_directory_sorting.py")
    if scope == "log-debug-inspection":
        return ("app/monitoring/log_debug_identity.py", "app/monitoring/log_debug_baseline.py",
                "app/monitoring/log_settings.py", "app/inventory/client.py",
                "tests/test_log_debug_inspection.py", "tests/test_monitoring_log_settings.py",
                "tests/test_monitoring_log_settings_api.py", "tests/test_inventory_client.py")
    if scope == "log-debug-authority":
        return ("app/monitoring/log_debug_models.py", "app/monitoring/log_debug_authority.py",
                "app/monitoring/log_debug_baseline.py", "app/core/config.py",
                "tests/test_log_debug_authority.py", "tests/test_log_debug_baseline.py")
    if scope == "storage-cancellation":
        return ("app/storage/database.py", "app/operations/traces.py",
                "tests/test_storage_shielding.py", "tests/test_trace_cancellation.py")
    if scope == "log-settings-fixture":
        return ("tests/fixture_log_settings.py", "tests/ui_fixture.py",
                "tests/test_log_settings_ui_fixture.py")
    if scope == "log-settings":
        return ("app/monitoring/log_settings_models.py", "app/monitoring/log_settings.py",
                "app/api/log_settings.py", "app/monitoring/service.py", "app/main.py",
                "app/operations/catalog.py", "tests/test_monitoring_log_settings.py",
                "tests/test_monitoring_log_settings_api.py")
    if scope == "log-codes":
        return ("app/monitoring/log_codes.py", "app/monitoring/log_models.py",
                "app/monitoring/models.py", "app/monitoring/log_reader.py",
                "app/monitoring/log_projection.py", "app/monitoring/service.py",
                "app/monitoring/log_center.py", "app/monitoring/console_logs.py",
                "app/monitoring/iis_logs.py", "app/monitoring/storage.py", "app/api/monitoring.py",
                "tests/test_monitoring_log_codes.py", "tests/test_monitoring_log_code_api.py")
    if scope == "log-context-fixture":
        return ("tests/fixture_log_context.py", "tests/ui_fixture.py",
                "tests/test_log_context_ui_fixture.py")
    if scope == "log-context":
        return ("app/monitoring/context.py", "app/monitoring/context_models.py",
                "app/monitoring/sources.py", "app/monitoring/service.py", "app/inventory/client.py",
                "app/auth/connections.py", "app/api/usage_history.py", "app/operations/catalog.py",
                "tests/test_monitoring_log_context.py", "tests/test_monitoring_source_witness.py",
                "tests/test_monitoring_log_context_api.py")
    if scope == "native-log-collector":
        return ("app/monitoring/collector.py", "app/monitoring/storage.py",
                "app/monitoring/log_center.py", "app/monitoring/console_logs.py",
                "app/monitoring/log_source_identity.py", "app/operations/trace_store.py",
                "app/core/config.py", "app/operations/runtime.py", "app/api/monitoring.py", "app/operations/catalog.py",
                "tests/test_monitoring_native_log_plans.py", "tests/test_monitoring_log_storage_fence.py",
                "tests/test_monitoring_native_log_collector.py", "tests/test_monitoring_collector.py")
    if scope == "service-fixture":
        return ("tests/ui_fixture.py", "tests/fixture_performance_probes.py",
                "tests/fixture_service_probes.py", "tests/test_service_probes_ui_fixture.py")
    if scope == "performance-admission":
        return ("app/operations/catalog.py", "tests/test_performance_server_api.py",
                "tests/test_performance_service_api.py")
    if scope == "service-probes":
        return ("app/performance", "app/auth/connections.py", "app/api/performance.py",
                "app/core/config.py", "app/main.py", "app/operations/catalog.py",
                "tests/test_performance_service_config.py", "tests/test_performance_service_probes.py",
                "tests/test_performance_service_https.py", "tests/test_performance_service_api.py")
    if scope == "server-probes":
        return ("app/performance", "app/inventory/client.py", "app/monitoring/sources.py",
                "app/auth/connections.py", "app/api/performance.py", "app/operations/catalog.py", "app/main.py",
                "tests/test_performance_server_probes.py", "tests/test_performance_server_https.py",
                "tests/test_performance_server_api.py")
    if scope == "comparison":
        return ("app/monitoring/comparison_models.py", "app/monitoring/comparison.py",
                "app/monitoring/comparison_storage.py", "app/api/usage_history.py", "app/monitoring/storage.py",
                "tests/test_monitoring_usage_comparison.py")
    if scope == "comparison-fixture":
        return ("tests/fixture_usage_comparison.py", "tests/ui_fixture.py",
                "tests/monitoring_fixture.py", "tests/test_usage_comparison_ui_fixture.py")
    if scope == "performance-fixture":
        return ("tests/ui_fixture.py", "tests/fixture_performance_probes.py",
                "tests/test_performance_ui_fixture.py", "tests/test_ui_fixture_operations.py")
    if scope == "performance-storage":
        return ("app/performance", "app/auth/connections.py", "app/api/dependencies.py",
                "app/storage/schema.py", "migrations/versions/0006_performance_probes.py",
                "tests/test_performance_probe_storage.py", "tests/test_storage.py")
    if scope == "performance-connected":
        return ("app/performance", "app/api/performance.py", "app/auth/connections.py",
                "app/clients/sharing.py", "app/clients/endpoints.py", "app/operations/catalog.py",
                "tests/test_performance_probe_api.py")
    if scope == "performance-https":
        return ("app/performance/probes.py", "app/performance/network_phases.py",
                "app/clients/sharing.py", "app/clients/endpoints.py", "app/operations/catalog.py",
                "tests/test_performance_probe_https.py")
    if scope == "performance-probes":
        return ("app/performance/probes.py", "app/performance/network_phases.py",
                "app/clients/sharing.py", "tests/test_performance_probes.py",
                "tests/test_performance_network_phases.py")
    if scope == "performance-phases":
        return ("app/performance/network_phases.py", "tests/test_performance_network_phases.py")
    if scope == "performance":
        return ("app/performance", "app/api/performance.py", "app/operations/runtime.py", "app/main.py", "tests/test_performance_diagnosis.py",
                "tests/test_performance_api.py")
    if scope == "performance-domain":
        return ("app/performance/__init__.py", "app/performance/models.py",
                "app/performance/diagnosis.py", "tests/test_performance_diagnosis.py")
    if scope in ("sqlserver", "sqlserver-setup"):
        helpers = tuple(str(path.relative_to(BACKEND)) for path in
                        sorted((BACKEND / "app/monitoring").glob("sqlserver_*.py")))
        tests = tuple(str(path.relative_to(BACKEND)) for path in
                      sorted((BACKEND / "tests").glob("test_database_metric_sqlserver_*.py")))
        if not helpers or not tests:
            raise RuntimeError("SQL Server scoped source and test files are required before checks.")
        shared = ("app/monitoring/native_adapters.py", "app/monitoring/database_runtime.py",
                  "app/monitoring/database_queries.py", "tests/test_database_metric_native_adapters.py")
        startup = ("app/monitoring/native_worker_spawn.py",)
        return (*helpers, *startup, *tests, *shared) if scope == "sqlserver-setup" else (*helpers, *startup, *tests)
    if scope == "oracle-setup":
        return (*ORACLE_FILES, "tests/test_database_metric_oracle_startup.py", "app/monitoring/native_worker_spawn.py", "app/monitoring/native_adapters.py",
                "app/monitoring/database_runtime.py", "app/monitoring/oracle_tls.py",
                "tests/test_database_metric_native_adapters.py")
    if scope == "log-center":
        return ("app/monitoring/log_center.py", "app/monitoring/models.py",
                "app/api/monitoring.py", "app/operations/runtime.py",
                "tests/test_monitoring_log_center.py", "tests/test_monitoring_api.py")
    if scope == "console-logs":
        return ("app/monitoring/console_logs.py", "app/operations/trace_store.py",
                "tests/test_monitoring_console_logs.py")
    if scope == "iis-logs":
        return ("app/monitoring/iis_logs.py", "tests/test_monitoring_iis_logs.py")
    if scope == "rollup":
        return ROLLUP_FILES
    if scope == "oracle":
        helpers = tuple(str(path.relative_to(BACKEND)) for path in
                        sorted((BACKEND / "app/monitoring").glob("oracle_*.py")))
        return tuple(dict.fromkeys((*ORACLE_FILES, *helpers, "app/monitoring/native_worker_spawn.py", "tests/test_database_metric_oracle_startup.py")))
    if scope == "history":
        files = ("app/monitoring/history_models.py", "app/monitoring/history_storage.py",
                 "app/api/usage_history.py", "app/monitoring/storage.py", "app/storage/schema.py",
                 "app/monitoring/usage_models.py", "app/monitoring/service.py",
                 "migrations/versions/0004_usage_history.py", "tests/test_monitoring_usage_history.py")
        return (*ROLLUP_FILES, *files)
    if scope == "metric-collector":
        return ("app/monitoring/metric_collector.py", "app/monitoring/metric_collector_models.py",
                "app/monitoring/metric_storage.py", "app/monitoring/metric_schema.py", "app/core/config.py",
                "app/operations/runtime.py", "app/operations/models.py", "app/operations/records.py",
                "app/operations/catalog.py", "app/operations/self_health.py", "app/api/monitoring.py",
                "migrations/versions/0005_metric_collections.py", "tests/test_monitoring_metric_collector.py")
    return ("app", "tests", "migrations")


def run_module(module: str, *arguments: str) -> None:
    subprocess.run([str(PYTHON), "-m", module, *arguments], cwd=BACKEND, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=["serve", "ui-fixture", "check", "format", "probe", "content", "audit", "migrate", "storage-status"],
    )
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--port", type=int, help="Override the loopback development server port.")
    parser.add_argument("--slice", choices=["all", "monitoring", "agent", "database", "hosts", "inventory", "rollup", "oracle", "history", "metric-collector", "console-logs", "iis-logs", "log-center", "oracle-setup", "sqlserver", "sqlserver-setup", "performance", "performance-domain", "performance-phases", "performance-probes", "performance-https", "performance-connected", "performance-storage", "performance-fixture", "comparison", "comparison-fixture", "server-probes", "service-probes", "performance-admission", "service-fixture", "native-log-collector", "log-context", "log-context-fixture", "log-codes", "log-settings", "log-settings-fixture", "storage-cancellation", "log-debug-authority", "log-debug-inspection", "directory-browse", "content-browse"], default="all",
                        help="Run one bounded backend test group while building; all remains the default.")
    arguments = parser.parse_args()
    if arguments.port is not None and (
        arguments.command not in ("serve", "ui-fixture") or not 1 <= arguments.port <= 65535
    ):
        parser.error("--port requires a server command and a port from 1 to 65535.")
    if not PYTHON.exists():
        parser.error("Create .venv and install backend dependencies first; see README.md.")
    if arguments.command == "check" and arguments.background:
        runtime = ROOT / ".runtime"
        runtime.mkdir(exist_ok=True)
        log_path = runtime / f"backend-check-{arguments.slice}.log"
        command = [str(PYTHON), str(Path(__file__).resolve()), "check", "--slice", arguments.slice]
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                command, cwd=ROOT, stdout=log, stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        print(f"Backend check started (PID {process.pid}); result log: {log_path}.")
        return
    if arguments.command == "check":
        targets = check_targets(arguments.slice)
        run_module("ruff", "check", *targets)
        run_module("ruff", "format", "--check", *targets)
        patterns = {
            "content-browse": ("test_content.py", "test_content_browsing.py", "test_access.py", "test_auth.py", "test_ui_fixture_operations.py"),
            "directory-browse": ("test_directory.py", "test_directory_sorting.py"),
            "log-debug-authority": ("test_log_debug_authority.py", "test_log_debug_baseline.py", "test_auth.py", "test_monitoring_log_settings_api.py"),
            "log-debug-inspection": ("test_log_debug_inspection.py", "test_log_debug_baseline.py", "test_monitoring_log_settings.py", "test_monitoring_log_settings_api.py", "test_inventory_client.py", "test_monitoring_sources.py", "test_monitoring_source_witness.py"),
            "storage-cancellation": ("test_storage_shielding.py", "test_trace_cancellation.py", "test_storage.py", "test_traces.py", "test_jobs.py"),
            "log-settings-fixture": ("test_log_settings_ui_fixture.py", "test_log_context_ui_fixture.py", "test_ui_fixture_operations.py"),
            "log-settings": ("test_monitoring_log_settings.py", "test_monitoring_log_settings_api.py", "test_inventory_client.py", "test_monitoring_sources.py", "test_monitoring_api.py", "test_monitoring_logs.py", "test_monitoring_source_witness.py", "test_monitoring_log_context_api.py", "test_monitoring_log_code_api.py", "test_performance_server_api.py", "test_performance_service_api.py", "test_auth.py", "test_traces.py"),
            "log-codes": ("test_monitoring_log_codes.py", "test_monitoring_log_code_api.py", "test_monitoring_logs.py", "test_monitoring_api.py", "test_monitoring_storage.py", "test_monitoring_console_logs.py", "test_monitoring_iis_logs.py", "test_monitoring_log_center.py", "test_monitoring_tail.py", "test_monitoring_collector.py", "test_monitoring_native_log_plans.py", "test_monitoring_native_log_collector.py", "test_monitoring_log_context.py", "test_monitoring_log_context_api.py"),
            "log-context-fixture": ("test_log_context_ui_fixture.py", "test_usage_comparison_ui_fixture.py", "test_service_probes_ui_fixture.py", "test_performance_ui_fixture.py", "test_ui_fixture_operations.py"),
            "log-context": ("test_monitoring_log_context.py", "test_monitoring_source_witness.py", "test_monitoring_log_context_api.py", "test_inventory_client.py", "test_monitoring_sources.py", "test_monitoring_logs.py", "test_monitoring_usage.py", "test_monitoring_usage_comparison.py", "test_monitoring_usage_history.py", "test_monitoring_storage.py", "test_monitoring_api.py", "test_monitoring_collector.py", "test_performance_server_api.py", "test_performance_service_api.py"),
            "native-log-collector": ("test_monitoring_native_log_plans.py", "test_monitoring_native_log_collector.py", "test_monitoring_log_storage_fence.py", "test_monitoring_collector.py", "test_monitoring_console_logs.py", "test_monitoring_iis_logs.py", "test_monitoring_log_center.py", "test_monitoring_api.py", "test_monitoring_usage_history.py", "test_traces.py", "test_service_probes_ui_fixture.py"),
            "service-fixture": ("test_service_probes_ui_fixture.py", "test_performance_ui_fixture.py", "test_ui_fixture_operations.py", "test_usage_comparison_ui_fixture.py"),
            "performance-admission": ("test_performance_server_api.py", "test_performance_service_api.py"),
            "service-probes": ("test_performance_*.py", "test_monitoring_sources.py", "test_inventory_client.py"),
            "server-probes": ("test_performance_*.py", "test_monitoring_sources.py", "test_inventory_client.py"),
            "comparison": ("test_monitoring_usage_comparison.py", "test_monitoring_usage_history.py", "test_monitoring_rollup_domain.py", "test_monitoring_api.py"),
            "comparison-fixture": ("test_usage_comparison_ui_fixture.py", "test_performance_ui_fixture.py", "test_ui_fixture_operations.py"),
            "performance-fixture": ("test_performance_ui_fixture.py", "test_ui_fixture_operations.py", "test_access.py"),
            "performance-storage": ("test_performance_probe_storage.py", "test_storage.py", "test_performance_api.py", "test_performance_probe_api.py"),
            "performance-connected": ("test_performance_probe_api.py", "test_performance_api.py", "test_traces.py", "test_auth.py"),
            "performance-https": ("test_performance_probe_https.py",),
            "performance-probes": ("test_performance_probes.py", "test_performance_network_phases.py", "test_content.py", "test_dependencies.py", "test_auth.py", "test_traces.py"),
            "performance-phases": ("test_performance_network_phases.py",),
            "performance": ("test_performance_*.py",),
            "performance-domain": ("test_performance_diagnosis.py",),
            "monitoring": ("test_monitoring_*.py",),
            "agent": ("test_agent_*.py",),
            "database": ("test_database_metric_*.py",),
            "hosts": ("test_host_metric_*.py",),
            "inventory": ("test_inventory_*.py",),
            "rollup": ("test_monitoring_rollup_*.py",),
            "oracle": ("test_database_metric_oracle_*.py",),
            "history": ("test_monitoring_usage_history.py", "test_monitoring_rollup_domain.py"),
            "metric-collector": ("test_monitoring_metric_collector.py",),
            "console-logs": ("test_monitoring_console_logs.py",),
            "iis-logs": ("test_monitoring_iis_logs.py",),
            "log-center": ("test_monitoring_log_center.py", "test_monitoring_api.py"),
            "oracle-setup": ("test_database_metric_native_adapters.py", "test_database_metric_oracle_*.py"),
            "sqlserver": ("test_database_metric_sqlserver_*.py",),
            "sqlserver-setup": ("test_database_metric_sqlserver_*.py", "test_database_metric_native_adapters.py"),
        }
        tests = [str(path.relative_to(BACKEND)) for pattern in patterns.get(arguments.slice, ())
                 for path in sorted((BACKEND / "tests").glob(pattern))]
        # Each run owns its temporary area; interrupted or concurrent checks
        # must never remove or reuse another run's SQLite files.
        basetemp = ROOT / ".runtime" / f"pytest-{arguments.slice}-{uuid4().hex}"
        run_module("pytest", "-q", "--tb=short", "--maxfail=3",
                   "--basetemp", str(basetemp), *tests)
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
        command = [str(PYTHON), "-m", "uvicorn", module, "--host", "127.0.0.1", "--port", str(port), "--no-server-header", "--no-access-log", "--ws-max-size", "8192", "--ws-max-queue", "2"]
        if arguments.background:
            runtime = ROOT / ".runtime"
            runtime.mkdir(exist_ok=True)
            with (runtime / log_name).open("a", encoding="utf-8") as log:
                process = subprocess.Popen(command, cwd=BACKEND, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            print(f"Backend process launched for http://127.0.0.1:{port} (PID {process.pid}); startup log: .runtime/{log_name}.")
        else:
            subprocess.run(command, cwd=BACKEND, check=True)


if __name__ == "__main__":
    main()
