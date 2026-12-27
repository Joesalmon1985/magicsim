"""Replay recorded games through the pilots, offline: no engine, no Java, minutes of play in seconds.

Every prompt a seat received is given to a fresh pilot in the recorded order; its answer must be the recorded one. The
pilots are deterministic, so an unchanged pilot answers every prompt as before, and a change shows exactly where it first
decides differently. After the first difference in a game the recorded prompts no longer follow from the pilot's own
plays: read that first one, and play the deal in XMage to see what it leads to.

Usage:
    python scripts/pilot_replay.py perf-base                              every game of a round, all four seats
    python scripts/pilot_replay.py perf-base --only fresh-03,seen-01 --seat Kinnan [--turns 5] [--procs 6]

    python scripts/pilot_replay.py tr-r20 --runs ../CommanderAILab-perfbase/runs --dump old.json     every answer, by row
    python scripts/pilot_replay.py tr-r20 --runs ../CommanderAILab-perfbase/runs --against old.json  each row two builds answer differently

Exit code 0 when every answer is the same (as recorded, or with --against as in that file).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))


CONVOKE_SINCE = "2026-12-25"      # the engine taps creatures for convoke since patch 0023

def replay(job: tuple[str, int, int]) -> dict:
    from agent_replay import request_from_row

    from commander_lab.agents.csi.choice import seed_of
    from commander_lab.deterministic import try_resolve
    from commander_lab.players.base import SeatInfo
    from commander_lab.pool import fresh_process_state

    gdir, i, turns = Path(job[0]), job[1], job[2]
    fresh_process_state()
    game = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    s = game["seats"][i]
    player = build_player(game, s)
    player.on_game_start(SeatInfo(game_id=game["game_id"], seat=i, name=s["name"], commander=s.get("commander") or "unknown",
                                  decklist=s.get("decklist") or [], deck_name=s.get("deck_name") or "",
                                  opponents=[{"name": o["name"], "commander": o.get("commander")}
                                             for j, o in enumerate(game["seats"]) if j != i],
                                  choice_seed=seed_of(game.get("game_seed"))))
    if str(game.get("started_at", "")) >= CONVOKE_SINCE and hasattr(player, "on_engine"):
        player.on_engine(convoke=True)              # as seat.py tells it in a live game; without it Chord of Calling is not payable here
    n = same = 0
    first, slow, t0, answers = "", 0.0, time.perf_counter(), {}
    with open(gdir / "decisions" / f"seat{i}.jsonl", encoding="utf-8") as f:
        for k, line in enumerate(f, 1):
            row = json.loads(line)
            if turns and (row.get("turn") or 0) > turns:
                break
            req = request_from_row(row)
            t1 = time.perf_counter()
            player.on_prompt(req)
            dec = None if player.wants_empty(req) else try_resolve(req)
            dec = dec or player.decide(req)
            if dec.is_pass:
                player.skip_for(req)
            slow = max(slow, time.perf_counter() - t1)
            answers[k] = [row.get("turn"), dec.params, (dec.rationale or "")[:200]]
            if row.get("source") in ("fallback", "loop_guard") or row.get("invalid_attempts"):
                continue                                   # the controller or the engine changed the answer
            n += 1
            if dec.params == row["decision"]:
                same += 1
            elif not first:
                first = (f"T{row.get('turn')} {row['decision_id'].rsplit(':', 1)[1]}: {row['decision']} -> {dec.params} "
                         f"| {(dec.rationale or '')[:160]}")
    return {"game": gdir.parent.name, "seat": s["name"], "n": n, "same": same, "first": first, "answers": answers,
            "s": round(time.perf_counter() - t0, 1), "slowest": round(slow, 1)}


def build_player(game: dict, s: dict):
    from commander_lab.config import SeatConfig
    from commander_lab.factory import make_player

    cfg = ROOT / "configs" / "agents" / f"{s['provider_config']['agent']}.toml"
    return make_player(None, SeatConfig(name=s["name"], type=s["type"], deck=Path(s["deck_path"]), agent_config=cfg), s["seat"], ROOT, None)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round")
    ap.add_argument("--only", help="cells whose name contains one of these (comma-separated)")
    ap.add_argument("--seat", help="one deck's seat (default: all four)")
    ap.add_argument("--turns", type=int, default=0, help="stop after this turn")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs", help="where the round lies")
    ap.add_argument("--dump", type=Path, help="write every answer to this file")
    ap.add_argument("--against", type=Path, help="name each row answered differently than in this dump")
    ap.add_argument("--procs", type=int, default=6)
    a = ap.parse_args()
    os.environ.update(PYTHONHASHSEED="0", COMMANDER_LAB_DETERMINISTIC="1")
    jobs = []
    for g in sorted(a.runs.glob(f"{a.round}-*/20*/game.json")):
        if a.only and not any(x in g.parent.parent.name for x in a.only.split(",")):
            continue
        for s in json.loads(g.read_text(encoding="utf-8"))["seats"]:
            if not a.seat or s["name"].startswith(a.seat):
                f = g.parent / "decisions" / f"seat{s['seat']}.jsonl"
                jobs.append((f.stat().st_size, (str(g.parent), s["seat"], a.turns)))
    jobs = [j for _, j in sorted(jobs, reverse=True)]      # longest first
    t0 = time.perf_counter()
    with ProcessPoolExecutor(a.procs) as ex:
        res = []
        for f in as_completed([ex.submit(replay, j) for j in jobs]):
            r = f.result()
            res.append(r)
            if r["s"] > 20:
                print(f"  {time.perf_counter() - t0:5.0f} s: {r['game']} {r['seat']} done, {r['same']} of {r['n']}", flush=True)
    for r in res:
        if r["n"] != r["same"] and not a.against:
            print(f"{r['game']} {r['seat']}: {r['same']} of {r['n']} the same; first: {r['first']}")
    dump = {f"{r['game']} {r['seat']}": r["answers"] for r in res}
    if a.dump:
        a.dump.write_text(json.dumps(dump), encoding="utf-8")
    if a.against:
        old, changed = json.loads(a.against.read_text(encoding="utf-8")), 0
        for seat, now in sorted(dump.items()):
            for k, (turn, params, why) in now.items():
                was = old.get(seat, {}).get(str(k))
                if was is not None and was[1] != params:
                    changed += 1
                    print(f"{seat} row {k} T{turn}: {was[1]} | {was[2]}\n    -> {params} | {why}")
        print(f"{changed} rows answered differently than in {a.against.name}")
        return 0 if dump and not changed else 1
    for r in sorted(res, key=lambda r: -r["s"])[:5]:
        print(f"  {r['s']:6.1f} s  {r['game']} {r['seat']} ({r['n']} prompts, slowest {r['slowest']} s)")
    n, same = sum(r["n"] for r in res), sum(r["same"] for r in res)
    print(f"{a.round}: {len(res)} seats, {same} of {n} answers the same; pilots {sum(r['s'] for r in res):.0f} s, "
          f"wall {time.perf_counter() - t0:.0f} s")
    return 0 if n and n == same else 1


if __name__ == "__main__":
    raise SystemExit(main())
