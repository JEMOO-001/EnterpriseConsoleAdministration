"""Run one shard of the backend tests, so CI can run several shards side by side.

    python scripts/test_shard.py 1 4     # shard 1 of 4

Test files are dealt out in turn (sorted by name) so every shard gets a mix. Each
run uses its own temporary folder under .runtime/.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"


def shard_files(index: int, total: int) -> list[str]:
    files = sorted(path.name for path in (BACKEND / "tests").glob("test_*.py"))
    return [f"tests/{name}" for position, name in enumerate(files) if position % total == index - 1]


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    index, total = int(sys.argv[1]), int(sys.argv[2])
    if not 1 <= index <= total:
        print("The shard number must be between 1 and the shard count.")
        return 2
    files = shard_files(index, total)
    basetemp = ROOT / ".runtime" / f"pytest-shard-{index}-{uuid4().hex}"
    basetemp.parent.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "--tb=short",
        f"--maxfail={os.environ.get('CONSOLE_PYTEST_MAXFAIL', '3')}",
        "--basetemp",
        str(basetemp),
        *files,
    ]
    print(f"Shard {index} of {total}: {len(files)} test files.", flush=True)
    return subprocess.run(command, cwd=BACKEND, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
