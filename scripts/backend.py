"""Run backend commands with the workspace virtual environment."""
import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run_module(module: str, *arguments: str) -> None:
    subprocess.run([str(PYTHON), "-m", module, *arguments], cwd=BACKEND, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["serve", "check", "format", "probe", "audit"])
    parser.add_argument("--background", action="store_true")
    arguments = parser.parse_args()
    if not PYTHON.exists():
        parser.error("Create .venv and install backend dependencies first; see README.md.")
    if arguments.command == "check":
        run_module("ruff", "check", "app", "tests")
        run_module("ruff", "format", "--check", "app", "tests")
        run_module("pytest", "-q")
    elif arguments.command == "format":
        run_module("ruff", "check", "--fix", "app", "tests")
        run_module("ruff", "format", "app", "tests")
    elif arguments.command == "probe":
        run_module("app.health")
    elif arguments.command == "audit":
        run_module("pip_audit")
    else:
        command = [str(PYTHON), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--no-server-header"]
        if arguments.background:
            runtime = ROOT / ".runtime"
            runtime.mkdir(exist_ok=True)
            with (runtime / "backend.log").open("a", encoding="utf-8") as log:
                process = subprocess.Popen(command, cwd=BACKEND, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            print(f"Backend started on http://127.0.0.1:8000 (PID {process.pid}).")
        else:
            subprocess.run(command, cwd=BACKEND, check=True)


if __name__ == "__main__":
    main()
