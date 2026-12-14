"""Type-check the backend with mypy without letting new problems in.

The backend predates type checking, so mypy still reports problems that are
recorded per file in backend/mypy-baseline.json. This script fails when a file
has more problems than its baseline (new code must be clean) and tells you when
a count dropped so the baseline can be lowered:

    python scripts/typecheck.py            # check
    python scripts/typecheck.py --update   # rewrite the baseline after fixes
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
BASELINE = BACKEND / "mypy-baseline.json"
LINE = re.compile(r"^(?P<file>[^:\n]+\.py):\d+: error:")


def current() -> Counter[str]:
    run = subprocess.run(
        [sys.executable, "-m", "mypy", "--no-color-output", "--no-error-summary"],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        check=False,
    )
    counts: Counter[str] = Counter()
    for line in run.stdout.splitlines():
        found = LINE.match(line)
        if found:
            counts[found["file"].replace("\\", "/")] += 1
    if not counts and run.returncode not in (0, 1):
        sys.stderr.write(run.stdout + run.stderr)
        raise SystemExit(run.returncode)
    return counts


def main() -> int:
    counts = current()
    if "--update" in sys.argv:
        BASELINE.write_text(json.dumps(dict(sorted(counts.items())), indent=2) + "\n", encoding="utf-8")
        print(f"Baseline written: {sum(counts.values())} problems in {len(counts)} files.")
        return 0
    baseline: dict[str, int] = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.exists() else {}
    worse = {f: (baseline.get(f, 0), n) for f, n in counts.items() if n > baseline.get(f, 0)}
    better = sum(baseline.get(f, 0) - counts.get(f, 0) for f in baseline if counts.get(f, 0) < baseline[f])
    for name, (was, now) in sorted(worse.items()):
        print(f"{name}: {now} type problems, baseline allows {was}")
    if worse:
        print("Run `mypy` in backend/ to see them. New code must pass type checking.")
        return 1
    print(f"Type check ok: {sum(counts.values())} known problems, none new.")
    if better:
        print(
            f"{better} fewer than the baseline; run `python scripts/typecheck.py --update` to lock that in."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
