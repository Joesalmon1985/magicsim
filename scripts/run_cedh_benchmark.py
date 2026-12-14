"""Run the cEDH benchmark (CCA-001 vs GCA-001 on the four cEDH tournament lists), then its report.

Usage (PowerShell, from the repository root):
    .venv\\Scripts\\python scripts\\run_cedh_benchmark.py --prefix cedh1
    .venv\\Scripts\\python scripts\\run_cedh_benchmark.py --prefix cedh1 --only cca,gca
    .venv\\Scripts\\python scripts\\run_cedh_benchmark.py --prefix cedh1 --report-only

Every experiment uses simulation mode (B7 settings, 4 concurrent games), the same seed and seat rotation, so the
cca and gca pods play the same deals. No LLM is involved. Runs go to runs/<prefix>-<name>/, the report to
docs/benchmarks/results-<prefix>.md.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# name -> (config, games, description)
EXPERIMENTS = {
    "cca": ("configs/cedh/cedh-pod-v1.toml", 20, "cEDH only: CCA-001 on all four decks"),
    "gca": ("configs/cedh/cedh-pod-gca.toml", 20, "cEDH only: GCA-001 on all four decks (baseline)"),
    "mixed-a": ("configs/cedh/cedh-mixed-a.toml", 12, "head to head: CCA-001 on Blue Farm and Sisay, GCA-001 on Kinnan and RogThras"),
    "mixed-b": ("configs/cedh/cedh-mixed-b.toml", 12, "head to head: CCA-001 on Kinnan and RogThras, GCA-001 on Blue Farm and Sisay"),
    "goldfish-bluefarm": ("configs/cedh/goldfish-bluefarm.toml", 5, "goldfish: Blue Farm (CCA-001) against three inert seats"),
    "goldfish-kinnan": ("configs/cedh/goldfish-kinnan.toml", 5, "goldfish: Kinnan (CCA-001) against three inert seats"),
    "goldfish-sisay": ("configs/cedh/goldfish-sisay.toml", 5, "goldfish: Sisay (CCA-001) against three inert seats"),
    "goldfish-rogthras": ("configs/cedh/goldfish-rogthras.toml", 5, "goldfish: RogThras (CCA-001) against three inert seats"),
    "mixed-power": ("configs/cedh/mixed-power.toml", 8, "mixed power: Blue Farm and Kinnan (CCA-001) against Pantlaza and Eowyn (GCA-001)"),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="cedh")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--only", help="comma-separated experiment names")
    ap.add_argument("--games", type=int, help="override every experiment's game count")
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()
    names = a.only.split(",") if a.only else list(EXPERIMENTS)
    lab = str(REPO / "lab.cmd")
    if not a.report_only:
        for n in names:
            cfg, games, desc = EXPERIMENTS[n]
            games = a.games or games
            print(f"== {n}: {desc} ({games} games)", flush=True)
            subprocess.run(["cmd", "/c", lab, "sim", "--config", str(REPO / cfg), "--games", str(games),
                            "--seed", str(a.seed), "--run-id", f"{a.prefix}-{n}"], cwd=REPO, check=False)
    runs = [str(REPO / "runs" / f"{a.prefix}-{n}") for n in names if (REPO / "runs" / f"{a.prefix}-{n}").exists()]
    out = REPO / "docs" / "benchmarks" / f"results-{a.prefix}.md"
    subprocess.run([sys.executable, str(REPO / "scripts" / "cedh_report.py"), *runs, "--out", str(out)], cwd=REPO,
                   check=False, stdout=subprocess.DEVNULL)
    print(f"Report: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
