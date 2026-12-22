"""The full test suite over several pytest processes (the slowest files first), same tests, one summary.

Usage:
    python scripts/run_tests.py [-n 6] [-- extra pytest arguments]

Every test file is run exactly once, by whichever process is free. The number of tests run is checked against what pytest
collects, so a file that is skipped or crashes makes the run fail. Timings are kept in %TEMP% to order the next run.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIMES = Path(tempfile.gettempdir()) / "commander_lab_test_times.json"
COUNT = re.compile(r"(\d+) (passed|failed|error|errors|skipped|xfailed|xpassed|deselected)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-n", type=int, default=max(2, (os.cpu_count() or 4) * 3 // 8))
    ap.add_argument("rest", nargs="*")
    a = ap.parse_args()
    try:
        times = json.loads(TIMES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        times = {}
    files = sorted((f.relative_to(ROOT).as_posix() for f in (ROOT / "tests").rglob("test_*.py")),
                   key=lambda f: -times.get(f, 1e9))
    t0 = time.monotonic()

    def collect() -> int:
        out = subprocess.run([sys.executable, "-m", "pytest", "-q", "--collect-only", *a.rest], cwd=ROOT, capture_output=True, text=True)
        m = re.search(r"(\d+)(?:/\d+)? tests? collected", out.stdout)
        return int(m.group(1)) if m else -1

    def run(f: str) -> tuple[str, float, int, str]:
        t = time.monotonic()
        # -p no:cacheprovider: the processes would write one .pytest_cache
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f, *a.rest], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        return f, time.monotonic() - t, p.returncode, p.stdout + p.stderr

    total: dict[str, int] = {}
    bad = []
    with ThreadPoolExecutor(a.n + 1) as ex:
        expected = ex.submit(collect)
        for f, dt, rc, out in ex.map(run, files):
            times[f] = round(dt, 1)
            for n, k in COUNT.findall(out.strip().splitlines()[-1] if out.strip() else ""):
                total[k] = total.get(k, 0) + int(n)
            if rc not in (0, 5):                          # 5: every test of the file is deselected
                bad.append(f)
                print(f"==== {f} (exit {rc})\n{out[-6000:]}")
    TIMES.write_text(json.dumps(times), encoding="utf-8")
    ran = sum(v for k, v in total.items() if k != "deselected")
    print(f"{', '.join(f'{v} {k}' for k, v in total.items())} in {time.monotonic() - t0:.0f} s "
          f"({len(files)} files, {a.n} processes)")
    if ran != expected.result():
        print(f"RAN {ran} TESTS, PYTEST COLLECTS {expected.result()}")
        return 1
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
