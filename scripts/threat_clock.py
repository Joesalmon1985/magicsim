"""How well the threat clock (csi/interact/clock.py) names the winner of recorded interactive games. No engine.

For every turn of every game it reads the board as an opponent of the player whose turn it is last saw it before that turn, and
asks the clock how far each of the others is from winning. Then, against what happened: since how many of their own turns the
winner had been named first, in how many games it was first among the
opponents (alone) at the last look and a round earlier, as its turn before the winning one ended, and how often a seat was said to be about to win and did not win in that turn or the next.
The score in use today (threats.board_threats) is measured the same way.

    python scripts/threat_clock.py "tr-r13-ia-*" [--show]
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def spells_of(game: Path) -> list[tuple]:
    """(time, round, the seat that saw it, its stack) of every look at a stack with something on it."""
    out = []
    for f in sorted((game / "decisions").glob("seat*.jsonl")):
        with f.open(encoding="utf-8") as h:
            for line in h:
                r = json.loads(line)
                stack = (r.get("observation") or {}).get("stack")
                if stack:
                    out.append((r["ts"], r.get("turn"), r["player"], stack))
    return sorted(out, key=lambda x: x[0])


def turns_of(game: Path):
    """Each player turn in order: (round, active player, {seat: its last observation of that turn})."""
    seen: dict[tuple, list] = {}
    for f in sorted((game / "decisions").glob("seat*.jsonl")):
        with f.open(encoding="utf-8") as h:
            for line in h:
                r = json.loads(line)
                o = r.get("observation") or {}
                if r.get("turn") and r.get("active_player") and any("battlefield" in p for p in o.get("board") or []):
                    k = seen.setdefault((r["turn"], r["active_player"]), [r["ts"], {}])
                    k[0] = min(k[0], r["ts"])
                    k[1][r["player"]] = (r["ts"], o)
    return [(t, who, obs) for (t, who), (_ts, obs) in sorted(seen.items(), key=lambda kv: kv[1][0])]


def measure(game: Path, show: bool):
    from commander_lab.agents.csi.interact.clock import NEAR, clocks
    from commander_lab.agents.csi.interact.seen import Ledger
    from commander_lab.agents.csi.interact.threats import board_threats
    from commander_lab.agents.generalist.view import build_view
    from commander_lab.agents.csi.stackread import handled
    meta = json.loads((game / "game.json").read_text(encoding="utf-8"))
    winner = meta.get("winner")
    commanders = {s["name"]: tuple(s["commander"].split(" + ")) for s in meta["seats"]}
    rows, last, looks, turns = [], {}, spells_of(game), turns_of(game)
    mine = [i for i, (_t, who, _obs) in enumerate(turns) if who == winner]
    before = mine[-2] + 1 if len(mine) > 1 else None

    def look(turn: int, target: str):
        """The clocks and the scores as the opponent of ``target`` who looked last saw them."""
        known = [(ts, n, o) for n, (ts, o) in last.items() if n != target]
        if not known:
            return [], {}
        ts, me, seen = max(known, key=lambda k: k[0])
        led = Ledger()                                                   # the spells this seat had been shown by then
        for at, when, by, stack in looks:
            if by == me and at <= ts:
                led.note(NS(turn=when, me=NS(name=me), stack=stack), handled)
        led.note(NS(turn=turn, me=NS(name=me), stack=[]), handled)
        view = build_view(NS(observation=seen, player_name=me, turn=turn, step="", active_player=target), CAT)
        return clocks(view, CAT, commanders, led.shown(turn, CAT)), {x.opponent: x.score for x in board_threats(view, CAT)}

    def alone(old: dict, who: str) -> bool:
        return who in old and all(s < old[who] for n, s in old.items() if n != who)

    early = None
    for i, (t, who, obs) in enumerate(turns):
        if i == before:
            cl, old = look(t, winner)
            early = {"first": bool(cl) and cl[0].opponent == winner, "old_first": alone(old, winner)}
        cl, old = look(t, who)
        last.update(obs)
        mine = next((c for c in cl if c.opponent == who), None)
        if mine is None:
            continue
        rows.append({"turn": t, "who": who, "first": cl[0].opponent == who, "turns": mine.turns, "line": mine.line, "why": mine.why,
                     "near": mine.turns < NEAR, "old": old.get(who, 0.0), "old_first": alone(old, who)})
        if show:
            print(f"  T{t:<3} {who:9} {'WINNER' if who == winner else '':6} {dict((c.opponent, round(c.turns, 1)) for c in cl)}"
                  f" old {old} | {mine.line}: {mine.why}"[:260])
    return winner, rows, early or {}


def lead(rows: list[dict], winner: str, said) -> int:
    """The winner's own turns, up to and with the winning one, at which it was named without a break."""
    n = 0
    for r in reversed([r for r in rows if r["who"] == winner]):
        if not said(r):
            break
        n += 1
    return n


def main() -> None:
    global CAT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    from commander_lab.catalogue import Catalogue
    CAT = Catalogue.load(ROOT / "data/catalogue/lab-decks-v1.json")
    tot = {"clock": [0, 0], "old": [0, 0]}
    calls, wins, places = {"clock": 0, "old": 0}, 0, {"clock": [0, 0], "old": [0, 0]}
    for pat in a.runs:
        if "human" in pat:
            raise SystemExit("the human games are not read")
        for g in sorted(glob.glob(str(ROOT / "runs" / pat / "2*"))):
            game = Path(g)
            if "human" in g or not (game / "game.json").exists():
                continue
            if a.show:
                print(game.parent.name)
            if not json.loads((game / "game.json").read_text(encoding="utf-8")).get("winner"):
                continue
            winner, rows, early = measure(game, a.show)
            if not winner or not rows:
                continue
            wins += 1
            own = {w: [r for r in rows if r["who"] == w] for w in {r["who"] for r in rows}}
            last = own.get(winner, [{}])[-1]
            for kind, first in (("clock", "first"), ("old", "old_first")):
                places[kind][0] += bool(last.get(first))
                places[kind][1] += bool(early.get(first))
            out = []
            for kind, first, said in (("clock", "first", lambda r: r["near"]), ("old", "old_first", lambda r: r["old"] >= 0.5)):
                cries = wrong = 0
                for w, rs in own.items():
                    for i, r in enumerate(rs):
                        if said(r):
                            cries += 1
                            wrong += not (w == winner and i >= len(rs) - 2)
                tot[kind][0] += cries
                tot[kind][1] += wrong
                calls[kind] += bool(said(last)) if last else 0
                out.append(f"{kind}: first for {lead(rows, winner, lambda r: r[first])} turns, about to win for {lead(rows, winner, said)}; said {cries} times, {wrong} wrong")
            print(f"{game.parent.name:22} {winner:9} own turn {len(own.get(winner, [])):2} | " + " | ".join(out)
                  + f" | at the winning turn {last.get('turns', 9):.1f} ({last.get('line')})")
    for k in tot:
        print(f"{k:5}: about to win before the winning turn in {calls[k]} of {wins}; said {tot[k][0]} times, wrong {tot[k][1]};"
              f" the winner ranked first at the last look in {places[k][0]}, a round earlier in {places[k][1]}")


if __name__ == "__main__":
    main()
