"""Start the local Vite development server without opening another window."""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
runtime = ROOT / ".runtime"
runtime.mkdir(exist_ok=True)
command = ["cmd.exe", "/d", "/c", "npm run dev"] if os.name == "nt" else ["npm", "run", "dev"]
with (runtime / "frontend.log").open("a", encoding="utf-8") as log:
    process = subprocess.Popen(command, cwd=ROOT / "frontend", stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
print(f"Frontend started on http://127.0.0.1:5173 (PID {process.pid}).")
