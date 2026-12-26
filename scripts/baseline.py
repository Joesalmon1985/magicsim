"""The preserved baseline of the six pilots: what it consists of, and a check that nothing of it has changed.

    python scripts/baseline.py write v9-base          # once: data/training/baseline-v9-base.json from the build's commit
    python scripts/baseline.py check v9-base          # the commit still holds these files; today's deck lists are still the same

A baseline is a frozen build (data/training/frozen-builds.json), so it can sit at a table with today's pilots
(commander_lab/agents/frozen.py, scripts/tournament.py). The manifest names every file that makes its pilots play as they do, by
SHA-256: pilot code, settings and strategic weights, deck lists, line data and card catalogue; and the reports and regression
tests that belong to it. Deck lists must not change during the programme of brief v9, so ``check`` compares today's as well.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

GROUPS = {
    "pilots": ("commander_lab/",),
    "settings": ("configs/",),
    "decks": ("decks/benchmark/cedh-pod-v1/", "decks/benchmark/cedh-six-v1/"),
    "data": ("data/csi/", "data/cedh/", "data/catalogue/", "data/training/failures.json"),
    "reports": ("docs/cedh/training/",),
    "tests": ("tests/",),
}


def manifest_path(name: str) -> Path:
    return ROOT / "data" / "training" / f"baseline-{name}.json"


def files_of(commit: str) -> dict[str, dict[str, str]]:
    paths = [p.rstrip("/") for g in GROUPS.values() for p in g]
    tar = subprocess.run(["git", "-c", "core.autocrlf=false", "archive", "--format=tar", commit, "--", *paths], cwd=ROOT, capture_output=True, check=True).stdout
    out: dict[str, dict[str, str]] = {g: {} for g in GROUPS}
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        for m in t:
            if not m.isfile():
                continue
            group = next(g for g, ps in GROUPS.items() if any(m.name.startswith(p) for p in ps))
            out[group][m.name] = hashlib.sha256(t.extractfile(m).read()).hexdigest()
    return out


def today(path: str) -> str:
    p = ROOT / path
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() if p.exists() else "missing"


def changed(name: str) -> list[str]:
    """What differs: files of the commit against the manifest, and today's deck lists against it."""
    man = json.loads(manifest_path(name).read_text(encoding="utf-8"))
    now = files_of(man["commit"])
    out = [f"{g}: {f}" for g in GROUPS for f in sorted(set(man["files"][g]) | set(now[g])) if man["files"][g].get(f) != now[g].get(f)]
    return out + [f"deck list changed since the baseline: {f}" for f, h in man["files"]["decks"].items() if today(f) != h]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=("write", "check"))
    ap.add_argument("name")
    a = ap.parse_args()
    from commander_lab.agents.frozen import frozen_build

    if a.what == "write":
        if manifest_path(a.name).exists():
            sys.exit(f"{manifest_path(a.name)} exists; a baseline is written once")
        b = frozen_build(a.name)
        man = {"name": a.name, "commit": b["commit"], "note": b["note"], "files": files_of(b["commit"])}
        manifest_path(a.name).write_text(json.dumps(man, indent=1) + "\n", encoding="utf-8", newline="\n")
        print({g: len(f) for g, f in man["files"].items()})
        return 0
    bad = changed(a.name)
    print("\n".join(bad) or f"{a.name}: unchanged")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
