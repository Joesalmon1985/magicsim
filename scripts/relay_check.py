"""What a handover costs, on recorded games and without an engine: a pilot that only watched up to its seat's own turn ``at`` answers the
recorded prompts from there on, beside one of its own kind that answered them all. Both see the same prompts; how often do they differ?

    python scripts/relay_check.py <runs folder> [--seats 16] [--processes 3]"""

from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("COMMANDER_LAB_CHOICE", "explore")
os.environ.setdefault("COMMANDER_LAB_DETERMINISTIC", "1")


def make(config: str):
    from commander_lab.config import SeatConfig
    from commander_lab.factory import make_player
    return make_player(None, SeatConfig(name="Seat", type="competitive", deck=ROOT, agent_config=ROOT / config), 0, ROOT, None)   # type: ignore[arg-type]


def answer(p, req) -> dict:
    from commander_lab.deterministic import try_resolve
    if hasattr(p, "on_prompt"):
        p.on_prompt(req)
    ready = None if p.wants_empty(req) else try_resolve(req)
    return (ready or p.decide(req)).params


def one(job: tuple[str, int, str, int]) -> dict:
    game, seat, config, at = job
    from commander_lab.players.base import SeatInfo
    from commander_lab.players.relay import watch
    from commander_lab.pool import fresh_process_state
    from tests.laws.adapter_pilot import request
    fresh_process_state()
    meta = json.loads((Path(game) / "game.json").read_text(encoding="utf-8"))
    s = meta["seats"][seat]
    info = SeatInfo(game_id=meta["game_id"], seat=seat, name=s["name"], commander=s["commander"], decklist=list(s["decklist"]),
                    opponents=[{"name": o["name"], "commander": o["commander"]} for o in meta["seats"] if o["seat"] != seat], choice_seed="relay")
    on, late = make(config), make(config)
    for p in (on, late):
        p.on_game_start(info)
        if hasattr(p, "on_engine"):
            p.on_engine(convoke=True)
    out = {"game": Path(game).parent.name, "name": s["name"], "asked": 0, "differ": 0, "after_first": None, "first": None, "error": None}
    turns, last, took = 0, None, False
    try:
        for line in open(Path(game) / "decisions" / f"seat{seat}.jsonl", encoding="utf-8"):
            row = json.loads(line)
            if row["active_player"] == s["name"] and row["turn"] != last:
                turns, last = turns + 1, row["turn"]
            if turns > at + 2:
                break
            before = on.pilot.random.getstate() if getattr(on, "pilot", None) else None
            mine = answer(on, request(row))
            if turns < at:
                watch(late, request(row))
                continue
            if not took and getattr(on, "pilot", None):
                late.pilot.random.setstate(before)                     # the draw between equal plays is no matter of the handover
            took = True
            his = answer(late, request(row))
            out["asked"] += 1
            if mine != his:
                out["differ"] += 1
                out["first"] = out["first"] or {"row": row["decision_id"][-5:], "turn": turns, "message": row["message"][:70], "on": mine, "late": his}
        return out
    except Exception as exc:  # noqa: BLE001
        return {**out, "error": f"{type(exc).__name__}: {exc}"[:300]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", type=Path)
    ap.add_argument("--seats", type=int, default=12, help="of each kind")
    ap.add_argument("--processes", type=int, default=5)
    ap.add_argument("--at", type=int, default=3)
    a = ap.parse_args()
    from scripts.train_round import AGENT, NEW_PILOT
    jobs: dict[str, list] = {"new": [], "old": []}
    for g in json.loads((a.runs / "tr-r25" / "manifest.json").read_text(encoding="utf-8"))["cells"]:
        if g["mode"] != "ia":
            continue
        game = next((a.runs / f"tr-r25-{g['id']}").glob("20*"))
        for i, kind in enumerate(g["pilots"]):
            jobs[kind].append((str(game), i, NEW_PILOT if kind == "new" else AGENT["ia", g["seat_names"][i]], a.at))
    for kind, js in jobs.items():
        with ProcessPoolExecutor(a.processes, max_tasks_per_child=1) as ex:
            rows = list(ex.map(one, js[::max(1, len(js) // a.seats)][:a.seats]))
        asked, differ = sum(r["asked"] for r in rows), sum(r["differ"] for r in rows)
        print(f"{kind}: {len(rows)} seats, {asked} prompts after the handover, {differ} answered otherwise ({100 * differ / max(1, asked):.1f}%); "
              f"seats without any difference {sum(not r['differ'] and not r['error'] for r in rows)}", flush=True)
        for r in rows:
            if r["differ"] or r["error"]:
                print("  ", json.dumps({k: r[k] for k in ("game", "name", "asked", "differ", "first", "error")}, default=str)[:420])


if __name__ == "__main__":
    main()
