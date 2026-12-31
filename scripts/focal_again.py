"""The focal seat of every game of one version, asked again by this tree's pilot: python scripts/focal_again.py tr-f01 C [--runs runs]

Each answer is held against the recorded one. Named is the first that differs in each game, with how long both thought; after it the
recorded questions no longer follow from our own plays, so nothing is counted behind it."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
os.environ.update(PYTHONHASHSEED="0", COMMANDER_LAB_DETERMINISTIC="1")


def again(job: tuple[str, str, int]) -> dict:
    from agent_replay import request_from_row
    from pilot_replay import build_player

    from commander_lab.agents.csi.choice import seed_of
    from commander_lab.deterministic import try_resolve
    from commander_lab.players.base import SeatInfo
    cell, folder, i = job
    game = json.loads((Path(folder) / "game.json").read_text(encoding="utf-8"))
    s = game["seats"][i]
    p = build_player(game, s)
    p.on_game_start(SeatInfo(game_id=game["game_id"], seat=i, name=s["name"], commander=s.get("commander") or "unknown", decklist=s.get("decklist") or [],
                             deck_name=s.get("deck_name") or "", opponents=[{"name": o["name"], "commander": o.get("commander")} for j, o in enumerate(game["seats"]) if j != i],
                             choice_seed=seed_of(game.get("game_seed"))))
    n, begun = 0, time.perf_counter()
    for line in open(Path(folder) / "decisions" / f"seat{i}.jsonl", encoding="utf-8"):
        row = json.loads(line)
        req = request_from_row(row)
        t = time.perf_counter()
        getattr(p, "on_prompt", lambda _: None)(req)
        d = (None if getattr(p, "wants_empty", lambda _: False)(req) else try_resolve(req)) or p.decide(req)
        t = time.perf_counter() - t
        if d.is_pass and hasattr(p, "skip_for"):
            p.skip_for(req)
        n += 1
        if row.get("source") not in ("fallback", "loop_guard") and d.params != {k: v for k, v in row["decision"].items() if k != "auto_tap"}:      # the seat adds that one
            return {"cell": cell, "asked": n, "turn": row["turn"], "was_s": round((row["latency_ms"] or 0) / 1000, 1), "now_s": round(t, 1),
                    "was": str(row["rationale"])[:110], "now": str(d.rationale)[:110], "params": [row["decision"], d.params]}
        if time.perf_counter() - begun > 80:
            return {"cell": cell, "asked": n, "cut": True}
    return {"cell": cell, "asked": n}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round")
    ap.add_argument("version")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--procs", type=int, default=9)
    a = ap.parse_args()
    from duel_report import result
    m = json.loads((a.runs / a.round / "manifest.json").read_text(encoding="utf-8"))
    jobs = [(g["cell"], r["dir"], g["focal"]) for g in m["games"] if g["version"] == a.version and (r := result(a.runs, g))["state"] == "played"]
    with ProcessPoolExecutor(a.procs) as pool:
        found = []
        for f in pool.map(again, jobs):
            found.append(f)
            print(f["cell"], f["asked"], "differs" if "was" in f else "cut" if f.get("cut") else "same", flush=True)
    for f in found:
        if "was" in f:
            print(f"{f['cell']} question {f['asked']}, turn {f['turn']}: {f['was_s']} s, now {f['now_s']} s\n    was {f['was']}\n    now {f['now']}\n    {f['params']}")
    print(f"{len(found)} games: {sum('was' not in f for f in found)} the same ({sum(bool(f.get('cut')) for f in found)} not to their end), {sum('was' in f for f in found)} differ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
