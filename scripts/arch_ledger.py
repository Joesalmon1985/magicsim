"""One payment, two ways to choose it: the old chain of stages (payment.repair) and the one request (csi/ledger.py), on recorded games.

    python scripts/arch_ledger.py ../CommanderAILab-perfbase/runs/tr-r22-ia-* [--procs 3] [--json out.jsonl]

At every play the pilot sent outside a committed line, the position is made as ``decide`` makes it and stopped before the planners (arch_payers.Seen); the
play is the recorded one, so no decision is made again and 36 games take about a minute. Both ways get the same first payment. Printed: each play they pay
differently, with what the request keeps and gives up; ``--json`` writes them, one a line. The memory that only a decision writes (a line's own booked
payment, casts undone) is missing here: scripts/pilot_replay.py with COMMANDER_LAB_PARTS="pay_request=on" has the last word.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))


def one(job: tuple[str, int]) -> tuple:
    from agent_replay import request_from_row
    from arch_payers import Seen
    from commander_lab.agents.csi import parts, payment, work
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.players.base import SeatInfo
    from commander_lab.pool import fresh_process_state
    from pilot_replay import build_player
    gdir, i = Path(job[0]), job[1]
    game = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    s, n, shows = game["seats"][i], Counter(), []
    fresh_process_state()
    p = build_player(game, s)
    p.on_game_start(SeatInfo(game_id=game["game_id"], seat=i, name=s["name"], commander=s.get("commander") or "unknown", decklist=s.get("decklist") or [],
                             deck_name=s.get("deck_name") or "", opponents=[{"name": o["name"], "commander": o.get("commander")}
                                                                            for j, o in enumerate(game["seats"]) if j != i]))

    def stop(self, ctx, *a, **k):
        raise Seen(ctx)
    old, CsiPlayer._committed_win = CsiPlayer._committed_win, stop
    was = parts.ON["pay_request"]
    try:
        for at, line in enumerate(open(gdir / "decisions" / f"seat{i}.jsonl", encoding="utf-8"), 1):
            row = json.loads(line)
            req = request_from_row(row)
            p.on_prompt(req)
            sent = row.get("decision") or {}
            why = str(row.get("rationale") or "")
            if row.get("decision_type") != "GAME_SELECT" or str(sent.get("choice")) in ("no", "None", "") or "committed" in why[:40]:
                continue
            try:
                p.decide(req)
                continue
            except Seen as e:
                ctx = e.args[0]
            work.begin(ctx.view)
            ctx.memory.__dict__["csi_spec"] = p.csi
            act = {"choice": sent["choice"]}
            try:
                first = p._mana_plan_for_raw(ctx, ctx.cedh, act)
                parts.ON["pay_request"] = False
                a = payment.repair(ctx, ctx.cedh, act, first)
                parts.ON["pay_request"] = True
                b = payment.repair(ctx, ctx.cedh, act, first)
            except Exception as e:  # noqa: BLE001 - counted and shown
                n[f"error {type(e).__name__}: {str(e)[:80]}"] += 1
                continue
            c = next((c for c in ctx.choices if str(c.get("id")) == str(sent["choice"])), {})
            if c.get("action") == "cast" and c.get("mana_cost"):
                p._count_cast(ctx, str(c.get("name")))
            paid = getattr(ctx, "csi_paid", None)
            n["plays"] += paid is not None
            if a == b or payment.same_payment(a, b):
                n["the same sources in another order"] += a != b
                continue
            n["paid differently"] += 1
            names = {str(q.id): q.name for q in ctx.view.me.battlefield} | {str(h.id): h.name for h in ctx.view.hand}

            def words(plan):
                return plan and ", ".join(names.get(e.partition(":")[0], e) for e in plan.split(","))
            shows.append({"game": gdir.parent.name, "seat": s["name"], "row": at, "turn": row["turn"], "play": c.get("name"), "cost": c.get("mana_cost") or c.get("playable_abilities"),
                          "first": words(first), "old": words(a), "new": words(b), "paid": paid.record(), "up": sorted(q.name for q in ctx.view.me.battlefield if not q.tapped),
                          "hand": [h.name for h in ctx.view.hand], "life": ctx.view.me.life})
        n.update({k: v for k, v in p.memory.unsupported.items() if k.startswith("pay_request")})
    finally:
        CsiPlayer._committed_win, parts.ON["pay_request"] = old, was
    return n, shows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    os.environ.update(PYTHONHASHSEED="0", COMMANDER_LAB_DETERMINISTIC="1")
    games = [str(Path(g).parent) for pat in a.runs for g in sorted(glob.glob(f"{pat}/2*/game.json"))]
    n, shows, t0 = Counter(), [], time.perf_counter()
    with ProcessPoolExecutor(a.procs) as ex:
        for f in as_completed([ex.submit(one, (g, i)) for g in games for i in range(4)]):
            m, w = f.result()
            n, shows = n + m, shows + w
    shows.sort(key=lambda w: (w["game"], w["seat"], w["row"]))
    for w in shows:
        print(f"{w['game']} {w['seat']} row {w['row']} T{w['turn']}: {w['play']} {w['cost']} | life {w['life']}\n    old {w['old']}\n    new {w['new']}  | {w['paid']}\n"
              f"    up {', '.join(w['up'])}\n    hand {', '.join(w['hand'])}")
    print(f"{len(games)} games, {time.perf_counter() - t0:.0f} s: " + ", ".join(f"{k} {v}" for k, v in n.items()))
    if a.json:
        a.json.write_text("\n".join(json.dumps(w) for w in shows), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
