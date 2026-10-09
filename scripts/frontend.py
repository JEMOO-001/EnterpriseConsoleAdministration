"""Start the local Vite development server without opening another window."""
import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
runtime = ROOT / ".runtime"
runtime.mkdir(exist_ok=True)
parser = argparse.ArgumentParser()
parser.add_argument("--fixture", action="store_true")
parser.add_argument("--port", type=int, help="Override the loopback development server port.")
parser.add_argument("--api-port", type=int, help="Use another loopback API port for an isolated fixture.")
arguments = parser.parse_args()
for candidate in (arguments.port, arguments.api_port):
    if candidate is not None and not 1 <= candidate <= 65535:
        parser.error("Development ports must be from 1 to 65535.")
if arguments.api_port is not None and not arguments.fixture:
    parser.error("--api-port is supported only for an isolated fixture.")
port = arguments.port or (5174 if arguments.fixture else 5173)
strict_port = " --strictPort" if arguments.port is not None else ""
command = ["cmd.exe", "/d", "/c", f"npm run dev -- --port {port}{strict_port}"] if os.name == "nt" else ["npm", "run", "dev", "--", "--port", str(port), *(["--strictPort"] if arguments.port is not None else [])]
environment = os.environ.copy()
if arguments.fixture:
    environment["CONSOLE_API_TARGET"] = f"http://127.0.0.1:{arguments.api_port or 8001}"
log_name = "fixture-frontend.log" if arguments.fixture else "frontend.log"
if arguments.port is not None:
    log_name = f"{'fixture-frontend' if arguments.fixture else 'frontend'}-{port}.log"
with (runtime / log_name).open("a", encoding="utf-8") as log:
    process = subprocess.Popen(command, cwd=ROOT / "frontend", env=environment, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
print(f"Frontend process launched for http://127.0.0.1:{port} (PID {process.pid}); startup log: .runtime/{log_name}.")
