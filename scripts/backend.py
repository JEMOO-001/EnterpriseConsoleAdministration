"""Run backend commands with the workspace virtual environment."""
import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
ROLLUP_FILES = ("app/monitoring/rollup_models.py", "app/monitoring/usage_rollups.py",
                "tests/test_monitoring_rollup_domain.py")


def run_module(module: str, *arguments: str) -> None:
    subprocess.run([str(PYTHON), "-m", module, *arguments], cwd=BACKEND, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=["serve", "ui-fixture", "check", "format", "probe", "content", "audit", "migrate", "storage-status"],
    )
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--slice", choices=["all", "monitoring", "agent", "database", "hosts", "inventory", "rollup"], default="all",
                        help="Run one bounded backend test group while building; all remains the default.")
    arguments = parser.parse_args()
    if not PYTHON.exists():
        parser.error("Create .venv and install backend dependencies first; see README.md.")
    if arguments.command == "check":
        targets = ROLLUP_FILES if arguments.slice == "rollup" else ("app", "tests", "migrations")
        run_module("ruff", "check", *targets)
        run_module("ruff", "format", "--check", *targets)
        patterns = {
            "monitoring": ("test_monitoring_*.py",),
            "agent": ("test_agent_*.py",),
            "database": ("test_database_metric_*.py",),
            "hosts": ("test_host_metric_*.py",),
            "inventory": ("test_inventory_*.py",),
            "rollup": ("test_monitoring_rollup_*.py",),
        }
        tests = [str(path.relative_to(BACKEND)) for pattern in patterns.get(arguments.slice, ())
                 for path in sorted((BACKEND / "tests").glob(pattern))]
        run_module("pytest", "-q", "--tb=short", "--maxfail=3",
                   "--basetemp", str(ROOT / ".runtime" / f"pytest-{arguments.slice}"), *tests)
    elif arguments.command == "format":
        targets = ROLLUP_FILES if arguments.slice == "rollup" else ("app", "tests", "migrations")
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
        port = 8001 if fixture else 8000
        module = "tests.ui_fixture:app" if fixture else "app.main:app"
        log_name = "fixture-backend.log" if fixture else "backend.log"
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
