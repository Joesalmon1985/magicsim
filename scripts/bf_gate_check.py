"""bf_gate_check.py <rounds,> [--every N]: do Blue Farm's gates (bf_model.may_win, then in_reach) ever refuse a win the search
would find?

Every main-phase state the pilot read in the recorded games of these rounds, as it was and as our next turn with nothing drawn, is
searched twice: with the gates, and with them open. Prints the wins only the open search finds, and both costs. A pilot run
without its searches reads the states, so a round takes about a minute.

    python scripts/bf_gate_check.py tr-r10f,tr-r11e,tr-r12
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
os.environ.setdefault("PYTHONHASHSEED", "0")
os.environ.setdefault("COMMANDER_LAB_DETERMINISTIC", "1")

import pilot_replay                                                       # noqa: E402
from agent_replay import request_from_row                                 # noqa: E402
from commander_lab.agents.csi import planner, specialist                  # noqa: E402
from commander_lab.agents.csi.model import next_turn                      # noqa: E402
from commander_lab.deterministic import try_resolve                       # noqa: E402
from commander_lab.players.base import SeatInfo                           # noqa: E402
from commander_lab.pool import fresh_process_state                        # noqa: E402


class _Read(Exception):
    pass


def states(rounds: list[str]) -> list[tuple]:
    """(game, row, state, catalogue) of every different state read at a Blue Farm priority."""
    got, where = [], [None]
    search, priority = planner.search_win, specialist.CsiSpecialist._priority

    def read(_self, ctx, csi):
        got.append((*where[0], csi.state, ctx.catalogue))
        raise _Read
    planner.search_win = lambda *_a, **_k: planner.SearchResult(nodes=1)
    specialist.CsiSpecialist._priority = read
    try:
        for rd in rounds:
            for f in sorted((ROOT / "runs").glob(f"{rd}-*/20*/game.json")):
                game = json.loads(f.read_text(encoding="utf-8"))
                for s in game["seats"]:
                    rows = f.parent / "decisions" / f"seat{s['seat']}.jsonl"
                    if not s["name"].startswith("BlueFarm") or not rows.exists():
                        continue
                    fresh_process_state()
                    p = pilot_replay.build_player(game, s)
                    p.on_game_start(SeatInfo(
                        game_id=game["game_id"], seat=s["seat"], name=s["name"], commander=s.get("commander") or "unknown",
                        decklist=s.get("decklist") or [], deck_name=s.get("deck_name") or "",
                        opponents=[{"name": o["name"], "commander": o.get("commander")} for o in game["seats"] if o is not s]))
                    for i, line in enumerate(rows.open(encoding="utf-8")):
                        req = request_from_row(json.loads(line))
                        where[0] = (f.parents[1].name, i)
                        p.on_prompt(req)
                        try:
                            d = (None if p.wants_empty(req) else try_resolve(req)) or p.decide(req)
                        except _Read:
                            continue
                        if d.is_pass:
                            p.skip_for(req)
    finally:
        planner.search_win, specialist.CsiSpecialist._priority = search, priority
    first = {}
    for g, i, s, cat in got:
        first.setdefault((g, s.key()), (g, i, s, cat))
    return list(first.values())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("rounds")
    ap.add_argument("--every", type=int, default=1, help="search one state in N")
    a = ap.parse_args()
    seen, gates = set(), (planner.may_win, planner.in_reach)
    n = wins = refused = 0
    cost = {"gate": [0.0, 0], "open": [0.0, 0]}
    for g, i, s, cat in states(a.rounds.split(","))[::a.every]:
        for when, x in (("now", s), ("next turn", next_turn(s, None))):
            if (when, x.key()) in seen or when == "now" and not s.my_turn:
                continue
            seen.add((when, x.key()))
            r = {}
            for name, fns in (("open", (lambda *_: True,) * 2), ("gate", gates)):
                planner.may_win, planner.in_reach = fns
                t = time.perf_counter()
                r[name] = planner.search_win(x, cat, planner.Params())
                cost[name][0] += time.perf_counter() - t
                cost[name][1] += r[name].nodes
            planner.may_win, planner.in_reach = gates
            n, wins = n + 1, wins + bool(r["open"].won)
            if r["open"].won and not r["gate"].won:
                refused += 1
                print(f"  refused: {g} row {i} ({when}), risk {r['open'].risk:.3f}: " + " ; ".join(r["open"].sequence))
    print(f"{n} searches, {wins} wins with the gate open, {refused} refused by the gate; "
          + ", ".join(f"{k} {v[0]:.1f} s and {v[1]} nodes" for k, v in cost.items()))
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
