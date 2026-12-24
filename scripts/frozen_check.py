"""Does a frozen seat answer as its build did? Recorded games of that build, prompt by prompt, through the frozen player.

No engine and no Java: every prompt a seat received goes to a FrozenPlayer (commander_lab/agents/frozen.py) in the recorded order,
and its answer must be the recorded one. Rows the controller or the engine changed (fallback, loop guard, a refused answer)
are given to the pilot but not compared. Games are only read.

    python scripts/frozen_check.py r18 ../CommanderAILab-perfbase/runs/tr-r18-ia-fresh-0* [--seat Kinnan] [--turns 6] [--log DIR]

Exit code 0 when every compared answer is the same.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))


def seat_info(game: dict, i: int):
    from commander_lab.players.base import SeatInfo

    s = game["seats"][i]
    return SeatInfo(game_id=game["game_id"], seat=i, name=s["name"], commander=s.get("commander") or "unknown", decklist=s.get("decklist") or [],
                    deck_name=s.get("deck_name") or "",
                    opponents=[{"name": o["name"], "commander": o.get("commander")} for j, o in enumerate(game["seats"]) if j != i])


def check(gdir: Path, i: int, build: str, turns: int, log: Path) -> dict:
    from agent_replay import request_from_row

    from commander_lab.agents.frozen import FrozenPlayer

    game = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    s = game["seats"][i]
    p = FrozenPlayer(build, {"name": s["name"], "type": s["type"], "deck": s["deck_path"],
                             "agent_config": f"configs/agents/{s['provider_config']['agent']}.toml"}, i, gdir, (game["game_seed"] or 0) + i,
                     log=log / f"{gdir.parent.name}-seat{i}.log")
    n = same = given = 0
    first, t0 = "", time.perf_counter()
    try:
        p.on_game_start(seat_info(game, i))
        with open(gdir / "decisions" / f"seat{i}.jsonl", encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                if turns and (row.get("turn") or 0) > turns:
                    break
                req = request_from_row(row)
                p.on_prompt(req)
                dec = p.decide(req)
                if dec.is_pass:
                    p.skip_for(req)
                given += 1
                if row.get("source") in ("fallback", "loop_guard") or row.get("invalid_attempts"):
                    continue
                n += 1
                if dec.params == row["decision"]:
                    same += 1
                elif not first:
                    first = f"T{row.get('turn')} {row['decision_id'].rsplit(':', 1)[1]}: {row['decision']} -> {dec.params} | {(dec.rationale or '')[:160]}"
        p.on_game_end({"winner": game.get("winner"), "status": game.get("status")})
    finally:
        p.close()
    return {"game": gdir.parent.name, "seat": s["name"], "given": given, "n": n, "same": same, "first": first,
            "unread": p.game_stats().get("unread"), "mb": p.game_stats().get("peak_mb"), "s": round(time.perf_counter() - t0, 1)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("build", help="a name in data/training/frozen-builds.json")
    ap.add_argument("runs", nargs="+", help="run folders of one game each, or patterns")
    ap.add_argument("--seat", help="one deck's seat (default: all four)")
    ap.add_argument("--not-seat", help="leave this deck out (RogSi of r16 keeps more than 1 GB and is slow)")
    ap.add_argument("--turns", type=int, default=0, help="stop after this turn")
    ap.add_argument("--log", type=Path, help="where the children write their logs (default: a temporary folder)")
    a = ap.parse_args()
    from commander_lab.held_out import refuse_run

    os.environ.update(PYTHONHASHSEED="0", COMMANDER_LAB_DETERMINISTIC="1")
    log = a.log or Path(tempfile.mkdtemp(prefix="frozen-check-"))
    log.mkdir(parents=True, exist_ok=True)
    res = []
    for run in sorted({x for pat in a.runs for x in glob.glob(pat)}):
        refuse_run(Path(run).name, "frozen_check")
        for g in sorted(Path(run).glob("20*/game.json")):
            for s in json.loads(g.read_text(encoding="utf-8"))["seats"]:
                if (a.seat and not s["name"].startswith(a.seat)) or (a.not_seat and s["name"].startswith(a.not_seat)):
                    continue
                r = check(g.parent, s["seat"], a.build, a.turns, log)
                res.append(r)
                print(f"{r['game']} {r['seat']}: {r['same']} of {r['n']} the same ({r['given']} prompts, {r['s']} s, {r['mb']} MB)"
                      + (f"; not known to the build: {', '.join(r['unread'])}" if r["unread"] else "") + (f"; first: {r['first']}" if r["first"] else ""), flush=True)
    n, same = sum(r["n"] for r in res), sum(r["same"] for r in res)
    print(f"{a.build}: {len(res)} seats, {same} of {n} answers the same, {sum(r['s'] for r in res):.0f} s; child logs in {log}")
    return 0 if n and n == same else 1


if __name__ == "__main__":
    raise SystemExit(main())
