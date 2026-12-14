"""P11 correctness audit of benchmark runs: illegal decisions, engine errors, hidden information.

Usage (PowerShell, repository root):
    .venv\\Scripts\\python scripts\\perf_audit.py runs\\bench-b0-c1 runs\\bench-b4-c1 ...
    .venv\\Scripts\\python scripts\\perf_audit.py --reference runs\\bench-b0s-c1 runs\\bench-b1-c1 runs\\bench-b4-c1 ...

For each run directory (as written by scripts/perf_bench.py) it reads every game's recorded decisions and
events and writes audit.json next to perf.json; scripts/perf_table.py adds its columns to the table.

* illegal decisions: answers that were refused, by the lab's pre-send validation or by the engine
  ("refused attempts": enforcement working; the seat then answers again or falls back), and decisions that
  ended unaccepted (an illegal answer that got through, or a seat that never answered: a failure);
* LLM requests: the per-seat llm_requests counters in game.json (must be 0 in benchmarks);
* engine errors: engine_error events (bridge or seat controller) and decisions carrying engine_error;
* equivalence (with --reference, seeded runs only): game i of each run against game i of the reference
  run, which played the same seed, decision by decision (scripts/compare_games.py, order-free choice lists);
  for benchmark/minimal recording, which keeps no decision rows, outcome and decision count only (labelled);
* hidden information: commander_lab.audit.audit_hidden_info per game (needs the spectator's privileged
  snapshots, so it runs on full-recording games only; benchmark recording deletes them and the audit is
  reported as not run, never as passed).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from commander_lab.audit import audit_hidden_info  # noqa: E402

sys.path.insert(0, str(REPO / "scripts"))
import compare_games  # noqa: E402


def audit_game(g: Path) -> dict:
    out = {"game": g.name, "decisions": 0, "invalid_attempts": 0, "unaccepted": 0, "engine_errors": 0,
           "hidden_info": None}
    for f in sorted((g / "decisions").glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            out["decisions"] += 1
            out["invalid_attempts"] += len(r.get("invalid_attempts") or [])
            out["unaccepted"] += 0 if r.get("accepted", True) else 1
            out["engine_errors"] += 1 if r.get("engine_error") else 0
    meta = g / "game.json"
    if meta.exists():
        text = meta.read_text(encoding="utf-8")
        out["llm_requests"] = sum(int(n) for n in re.findall(r'"llm_requests":\s*(\d+)', text))
    ev = g / "events.jsonl"
    if ev.exists():
        for line in ev.read_text(encoding="utf-8").splitlines():
            if line.strip() and json.loads(line).get("kind") == "engine_error":
                out["engine_errors"] += 1
    if (g / "privileged" / "game_events.jsonl").exists():
        r = audit_hidden_info(g)
        out["hidden_info"] = {"ok": r["ok"], "observations": r["observations_checked"], "snapshots": r["snapshots"],
                              "violations": len(r["violations"]) + len(r["structural_violations"])}
    return out


def game_dirs(run: Path) -> list[Path]:
    """Game directories in the order the benchmark started them (game i plays per-game seed i)."""
    perf = json.loads((run / "perf.json").read_text(encoding="utf-8"))
    dirs = [run / g["game_id"] for g in perf["games"] if (run / g["game_id"]).is_dir()]
    return sorted(dirs, key=lambda d: d.name.split("-g")[1] if "-g" in d.name else d.name)


def audit_run(run: Path, reference: Path | None = None) -> dict:
    perf = json.loads((run / "perf.json").read_text(encoding="utf-8"))
    dirs = game_dirs(run)
    games = [audit_game(d) for d in dirs]
    if reference is not None and reference.resolve() != run.resolve():
        ref = game_dirs(reference)
        ref_perf = {x["game_id"]: x for x in json.loads((reference / "perf.json").read_text(encoding="utf-8"))["games"]}
        run_perf = {x["game_id"]: x for x in perf["games"]}
        for g, a, b in zip(games, ref, dirs):
            g["reference_game"] = a.name
            if g["decisions"]:
                g["equivalent_to_reference"] = compare_games.compare(a, b)["identical"]
                g["equivalence_basis"] = "decisions"
            else:
                # benchmark/minimal recording keeps no decision rows: outcome and decision count only
                same = (compare_games.outcome(a) == compare_games.outcome(b)
                        and ref_perf[a.name]["decisions"] == run_perf[b.name]["decisions"])
                g["equivalent_to_reference"] = same
                g["equivalence_basis"] = "outcome and decision count"
    audited = [g for g in games if g["hidden_info"] is not None]
    summary = {
        "run_id": perf["run_id"], "games": len(games),
        "decisions": sum(g["decisions"] for g in games),
        "refused_attempts": sum(g["invalid_attempts"] for g in games),
        "unaccepted_decisions": sum(g["unaccepted"] for g in games),
        "engine_errors": sum(g["engine_errors"] for g in games),
        "llm_requests": sum(g.get("llm_requests", 0) for g in games),
        "hidden_info_games_audited": len(audited),
        "hidden_info_violations": sum(g["hidden_info"]["violations"] for g in audited) if audited else None,
        "equivalence_checked": sum(1 for g in games if "equivalent_to_reference" in g),
        "equivalent": sum(1 for g in games if g.get("equivalent_to_reference")),
        "equivalence_basis": sorted({g["equivalence_basis"] for g in games if "equivalence_basis" in g}),
        "reference": str(reference) if reference is not None else None,
        "per_game": games,
    }
    (run / "audit.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--reference", help="seeded run whose games the others must reproduce decision by decision")
    a = ap.parse_args()
    bad = 0
    for p in a.runs:
        s = audit_run(Path(p), Path(a.reference) if a.reference else None)
        hi = ("not run (no privileged snapshots)" if not s["hidden_info_games_audited"]
              else f"{s['hidden_info_violations']} violations in {s['hidden_info_games_audited']} games")
        print(f"{s['run_id']}: {s['games']} games, {s['decisions']} decisions, {s['refused_attempts']} refused attempts, "
              f"{s['unaccepted_decisions']} unaccepted, "
              f"{s['engine_errors']} engine errors, {s['llm_requests']} LLM requests, hidden information: {hi}"
              + (f", equivalent to reference: {s['equivalent']}/{s['equivalence_checked']} ({', '.join(s['equivalence_basis'])})"
                 if s["equivalence_checked"] else ""))
        bad += 1 if (s["unaccepted_decisions"] or s["engine_errors"] or s["hidden_info_violations"]) else 0
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
