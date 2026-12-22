"""Remove the detailed logs of finished rounds, replays and boards; keep what they taught.

    python scripts/prune_runs.py --keep tr-r11,tr-r10b,perf-base            what would go
    python scripts/prune_runs.py --keep tr-r11,tr-r10b,perf-base --delete

Only ``*.jsonl`` and ``*.log`` under runs/tr-*, runs/bench-*, runs/perf-* and runs/skipbench-* go. Reports, summaries, game.json,
agents.json, losses.json, manifests and verdicts/ always stay. Folders named human-* (the owner's games), any other folder, the
rounds in --keep (with their replays: a prefix), and anything written in the last --hours are never touched.
"""
from __future__ import annotations

import argparse
import collections
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KINDS = ("tr-", "bench-", "perf-", "skipbench-")
RAW = (".jsonl", ".log")


def prunable(runs: Path, keep: tuple[str, ...], hours: float, now: float | None = None) -> list[Path]:
    now, out = now or time.time(), []
    for d in sorted(runs.iterdir()):
        if not d.is_dir() or not d.name.startswith(KINDS) or any(d.name == k or d.name.startswith(k + "-") for k in keep):
            continue
        files = [Path(r) / f for r, dirs, fs in os.walk(d) for f in fs]
        if any(now - f.stat().st_mtime < hours * 3600 for f in files):
            continue
        out += [f for f in files if f.suffix in RAW and "verdicts" not in f.parts]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--keep", required=True, help="comma-separated round ids still in use")
    ap.add_argument("--hours", type=float, default=1.0)
    ap.add_argument("--delete", action="store_true")
    a = ap.parse_args()
    files = prunable(ROOT / "runs", tuple(k for k in a.keep.split(",") if k), a.hours)
    by = collections.Counter()
    for f in files:
        by[re.sub(r"-(gf24|gf|ia|rp|g\d+)(-.*)?$", "", f.relative_to(ROOT / "runs").parts[0])] += f.stat().st_size
    for k, v in by.most_common(40):
        print(f"{v / 1e9:7.2f} GB  {k}")
    if not a.delete:
        print(f"{len(files)} files, {sum(by.values()) / 1e9:.1f} GB would go")
        return 0
    n = held = 0
    for f in files:
        size = f.stat().st_size
        try:
            f.unlink()
            n += size
        except PermissionError:             # open in another program: it goes the next time
            held += 1
    print(f"{len(files) - held} files, {n / 1e9:.1f} GB deleted; {held} in use and left")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
