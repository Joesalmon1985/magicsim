"""Competence check: did CSI miss a win that was available? (Joe, 17 Dec: 'spots wins')

For every game of a goldfish gate run, replays the decisions of our own main phases (the first and the last
priority of each main phase of each own turn that did not end the game) through CSI with a deep win search
(budget --budget nodes, no wall-time cut). A turn where the deep search proves a win this turn but the game did not
end that turn is reported as a possible missed win, with the line. Seat-visible only: the state is built from the
recorded observation, as CSI saw it.

    .venv/Scripts/python.exe scripts/csi_missed_wins.py --run runs/gate-bf-held8-csi-bluefarm --out runs/missed-held8.md
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_competitive import _replay  # noqa: E402
from tests.test_csi import csi_agent  # noqa: E402

from commander_lab.agents.csi.planner import search_win  # noqa: E402
from commander_lab.agents.csi.model import replace  # noqa: E402


def own_turn_rows(path: str, seat: int) -> dict[int, list[tuple[int, dict]]]:
    rows = [json.loads(x) for x in open(path, encoding="utf-8")]
    by_turn: dict[int, list[tuple[int, dict]]] = {}
    for i, r in enumerate(rows):
        if not r["message"].startswith("Play spells") or "MAIN" not in str(r.get("step") or ""):
            continue
        if r.get("active_player") != "BlueFarm":
            continue
        by_turn.setdefault(int(r.get("turn") or 0), []).append((i, r))
    return by_turn


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="a gate run's game directory, e.g. runs/gate-X-bluefarm")
    ap.add_argument("--out", required=True)
    ap.add_argument("--budget", type=int, default=20000)
    ap.add_argument("--games", type=int, default=0, help="at most this many games (0: all)")
    ap.add_argument("--max-risk", type=float, default=0.3, help="a deep-search win at most this risky is a miss")
    ap.add_argument("--shard", default="0/1", help="k/n: this process audits every n-th game from the k-th")
    args = ap.parse_args()
    games = sorted(g for g in glob.glob(os.path.join(args.run, "*-g*")) if os.path.exists(os.path.join(g, "game.json")))
    if args.games:
        games = games[:args.games]
    k, n = (int(x) for x in args.shard.split("/"))
    games = games[k::n]
    lines = [f"# Missed-win audit: {args.run}", "", f"Deep search budget {args.budget} nodes, first and last priority "
             "of each own main phase.", "", "| Game | Turn | Decision | Deep search | CSI's choice |", "|---|---|---|---|---|"]
    checked = missed = risky = 0
    t0 = time.time()
    for g in games:
        gj = json.load(open(os.path.join(g, "game.json"), encoding="utf-8"))
        seat = next(s["seat"] for s in gj["seats"] if s["name"] == "BlueFarm")
        if not os.path.exists(os.path.join(g, "decisions", f"seat{seat}.jsonl")):
            continue                  # the game never started (an engine error before the first decision)
        won_turn = None
        summ = open(os.path.join(g, "summary.md"), encoding="utf-8").read()
        by_turn = own_turn_rows(os.path.join(g, "decisions", f"seat{seat}.jsonl"), seat)
        last_turn = max(by_turn) if by_turn else 0
        if "Winner: BlueFarm" in summ:
            won_turn = last_turn
        for turn, rs in sorted(by_turn.items()):
            if turn == won_turn:
                continue
            for i, r in {rs[0][0]: rs[0][1], rs[-1][0]: rs[-1][1]}.items():
                a = csi_agent()
                req = _replay(r)
                req.player_name = "BlueFarm"
                d = a.decide(req)
                ctx = a.csi_last
                if ctx is None:
                    continue
                p = replace(a.csi_params, decision_ms=0) if hasattr(a.csi_params, "decision_ms") else a.csi_params
                res = search_win(ctx.state, a.catalogue, p, args.budget)
                checked += 1
                if res.won:
                    # a risky line (Ad Nauseam, Gamble's discard) is a chance, not a missed certainty: listed with
                    # its risk, counted as a miss only at most --max-risk
                    sure = res.risk <= args.max_risk
                    missed += sure
                    risky += not sure
                    lines.append(f"| {os.path.basename(g)} | {turn} | row {i} | {res.won} (risk {res.risk:.2f}): "
                                 f"{' ; '.join(res.sequence[:6])} | {d.rationale[:120]} |")
        print(f"{os.path.basename(g)}: total checked {checked}, possible misses {missed}, risky {risky} ({time.time() - t0:.0f} s)", flush=True)
    lines += ["", f"Checked {checked} main-phase decisions in {len(games)} games: {missed} with a deep-search win "
              f"of risk at most {args.max_risk} on a turn the game did not end; {risky} more with only a risky win "
              "(Ad Nauseam, Gamble)."]
    with open(args.out, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
