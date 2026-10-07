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
arguments = parser.parse_args()
port = 5174 if arguments.fixture else 5173
command = ["cmd.exe", "/d", "/c", f"npm run dev -- --port {port}"] if os.name == "nt" else ["npm", "run", "dev", "--", "--port", str(port)]
environment = os.environ.copy()
if arguments.fixture:
    environment["CONSOLE_API_TARGET"] = "http://127.0.0.1:8001"
log_name = "fixture-frontend.log" if arguments.fixture else "frontend.log"
with (runtime / log_name).open("a", encoding="utf-8") as log:
    process = subprocess.Popen(command, cwd=ROOT / "frontend", env=environment, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
print(f"Frontend process launched for http://127.0.0.1:{port} (PID {process.pid}); startup log: .runtime/{log_name}.")
