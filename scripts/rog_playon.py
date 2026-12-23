"""How soon RogThras wins from a position: play on from it with sampled draws, and compare two ways to play a turn with the same draws.

    python scripts/rog_playon.py turns RUN [--draws 16]      each own turn as played against the best turn the set-up search sees
    python scripts/rog_playon.py tutors RUN [--draws 16]     each search cast: every card it could take, and the search held this turn

RUN is a folder with RogThras's decision log (a round's cell). The number is own turns until an engine runs, 8 when none did in seven.
The library's order is never read: each comparison shuffles what the seat knows to be left, and both sides meet the same shuffles.
The play-on is a simple pilot (the set-up search's end position worth most), so only differences mean something, and a best turn picked
out of several looks better than it is: test it again with new draws (--seed) before believing it. Findings: docs/cedh/training/ROGTHRAS-DEVELOPMENT.md.
"""
from __future__ import annotations

import argparse
import glob
import json
import random
import sys
from collections import Counter
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from commander_lab.agents.csi import rog_setup as S  # noqa: E402
from commander_lab.agents.csi import rogthras as rog  # noqa: E402
from commander_lab.agents.csi import win_search as W  # noqa: E402

HORIZON, NODES, ENDS, OPTIONS = 7, 30, 400, 8


def base(p, catalogue):
    """The board the search reads what no move changes from: three opponents at 40 without blockers."""
    return rog.Board(bf={}, hand={}, gy=set(), command=set(), library=set(), library_size=90, creatures=0, squirrels=0, pool=Counter(p.pool),
                     taps={}, perms={}, lives=[40] * 3, blockers=[0] * 3, land_drop=p.land_drop, haste_all=False, ability_haste=False,
                     budget=400, choices=[], catalogue=catalogue)


def is_land(p, name):
    return "Land" in (p.card(name).get("types") or [])


def draw(q, order):
    n = next((c for c in order if c in q.lib), None)
    if n:
        q.lib, q.lib_size = q.lib - {n}, q.lib_size - 1
    return n


def worth(n, first):
    """What the simple pilot takes: the search's own measure of a position as our next turn starts, Thrasios out, cards held."""
    q = S.next_turn(n.pos, first)
    return -S._worth(q) + 0.4 * any(p.name == rog.THRASIOS for p in q.bf) + 0.1 * len(q.hand) + 0.02 * len(q.bf)


def search(q, catalogue, nodes=NODES, army=30):
    """(the engine that runs this turn or '', the positions seen): also where the hand is too poor for the pilot to look."""
    q.paid_for, seen = {}, []
    b, reach = base(q, catalogue), S.reachable
    if line := S.live(q, b):
        return line, seen
    S.reachable = lambda _q: True
    try:
        return S.solve(q, b, (), nodes, seen)[1] or S.army(q, b, (), army)[1], seen
    finally:
        S.reachable = reach


def dig(q, order):
    """Thrasios with the mana left."""
    while any(p.name == rog.THRASIOS for p in q.bf):
        ways = S._ability_pays(q, "{2}" if S._reduced(q) else "{4}", rog.THRASIOS)
        if not ways:
            break
        q = ways[0][1]
        n = draw(q, order)
        if n is None:
            break
        if is_land(q, n):
            S.enter(q, n)
        else:
            q.hand += (n,)
    return q


def next_turn(q, first, order, finish=True):
    """Our next turn, its card drawn."""
    q = S.next_turn(dig(S.SetupPos.of(q), order) if finish else S.SetupPos.of(q), first)
    n = draw(q, order)
    q.hand = (q.hand + ((n,) if n else ()))[-8:]
    return q


def turns_to_win(q, order, catalogue, start=1):
    """Own turns from ``q`` (a main phase, ``start`` turns from now) until an engine runs."""
    for t in range(start, HORIZON + 1):
        line, seen = search(q, catalogue)
        if line:
            return t
        q = next_turn(max(seen, key=lambda n: worth(n, q)).pos if seen else q, q, order)
    return HORIZON + 1


def shuffles(p, n, seed=0):
    lib, rng = sorted(p.lib), random.Random(seed)
    return [rng.sample(lib, len(lib)) for _ in range(n)]


def after(end, first, orders, catalogue, finish=True):
    """The turns to win when the turn that began at ``first`` ended at ``end``, one for each order of the library."""
    return [turns_to_win(next_turn(end, first, o, finish), o, catalogue) for o in orders]


def options(p, catalogue):
    """(the engine that runs this turn or '', the best end positions that differ in what they play)."""
    p = S.SetupPos.of(p)
    line, seen = search(p, catalogue, ENDS, 100)
    if line:
        return line, []
    out = {}
    for n in sorted(seen, key=lambda n: (-worth(n, p), -S._mana(n.pos))):
        out.setdefault(frozenset(m.name for m in n.moves if m.kind in ("cast", "tutor", "land")), n)
    return "", list(out.values())[:OPTIONS]


def tutor_targets(p, name):
    """{what the search ``name`` could take: the position then}: the pieces of the lines and the usual mana."""
    was = S.wanted
    have = {x.name for x in p.bf} | set(p.hand)
    S.wanted = lambda q: was(q) | {n for n in ("Forest", rog.CROP, rog.GSZ, "Birds of Paradise") if n in q.lib and n not in have}
    try:
        p.paid_for = {}
        return {m.label(): q for m, q in reversed(S._tutors(p)) if m.name == name}
    finally:
        S.wanted = was


# ---- recorded games -------------------------------------------------------------------------------------------------------

def rows_of(run):
    for f in glob.glob(str(Path(run) / "**" / "seat*.jsonl"), recursive=True):
        rows = [json.loads(x) for x in open(f, encoding="utf-8") if x.endswith("}\n")]
        if rows and rows[0]["player"] == "RogThras":
            return rows
    raise SystemExit(f"no RogThras seat in {run}")


def position_of(rows, i, config):
    """What the pilot saw at row ``i`` as a set-up position, or None when its line planner was not asked."""
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.csi.specialist import _commander_cost
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    got, read = [], rog.read_board

    def spy(ctx, left):
        b = read(ctx, left)
        got.append((ctx, b))
        return b
    pilot = CsiPlayer(config=AgentConfig.load(str(ROOT / config)))
    commanders, deck = deck_lines("rogthras")
    pilot.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="RogThras", commander=" + ".join(commanders), decklist=deck))
    q = _replay(rows[i])
    q.player_name, q.seq = "RogThras", i
    rog.read_board = spy
    try:
        pilot.decide(q)
    finally:
        rog.read_board = read
    if not got:
        return None
    ctx, b = got[0]
    p = S.SetupPos.of(W.position(ctx, sorted(b.library), (rog.ROGRAKH, rog.THRASIOS), commander_cost=_commander_cost, goldfish=True), pool=b.pool)
    p.storm, p.host, p.paid_for = b.storm, b.host, {}
    S._grant(p)
    return p, b.catalogue


def own_main(r):
    return (r["message"].startswith("Play spells") and r.get("active_player") == "RogThras" and "MAIN" in str(r.get("step"))
            and not r["observation"].get("stack"))


def turns(rows, config, draws, seed):
    by = {}
    for i, r in enumerate(rows):
        if own_main(r):
            by.setdefault(r["turn"], []).append(i)
    for t, ix in by.items():
        first, last = (position_of(rows, i, config) for i in (ix[0], ix[-1]))
        if first is None or last is None:
            continue
        p, cat = first
        line, opts = options(p, cat)
        if line:
            yield {"turn": t, "row": ix[0], "now": line}
            continue
        orders = shuffles(p, draws, seed + ix[0])
        played = after(last[0], p, orders, cat, finish=False)
        best = min(((after(n.pos, p, orders, cat), n) for n in opts), key=lambda e: mean(e[0]), default=None)
        if best is None:
            continue
        gain = [a - z for a, z in zip(played, best[0])]
        yield {"turn": t, "row": ix[0], "played": round(mean(played), 2), "best": round(mean(best[0]), 2), "gain": round(mean(gain), 2),
               "se": round(stdev(gain) / len(gain) ** 0.5, 2), "moves": [m.label() for m in best[1].moves]}


def tutors(rows, config, draws, seed):
    names = set(rog.table()[1])
    for i, r in enumerate(rows):
        c = next((c for c in r["legal"].get("choices", []) if str(c.get("id")) == str(r["decision"].get("choice"))), None) if own_main(r) else None
        if c is None or c["name"] not in names or c.get("action") != "cast":
            continue
        got = position_of(rows, i, config)
        if got is None:
            continue
        p, cat = got
        orders = shuffles(p, draws, seed + i)
        out = {k: round(mean(turns_to_win(q, o, cat, 0) for o in orders), 2) for k, q in tutor_targets(p, c["name"]).items()}
        without = S.SetupPos.of(p)
        without.hand = tuple(x for x in p.hand if x != c["name"])
        _line, seen = search(without, cat)
        end = S.SetupPos.of(max(seen, key=lambda n: worth(n, without)).pos if seen else without)
        end.hand += (c["name"],)
        out["held"] = round(mean(after(end, p, orders, cat)), 2)
        yield {"turn": r["turn"], "row": i, "card": c["name"], "turns": dict(sorted(out.items(), key=lambda e: e[1]))}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("turns", "tutors"))
    ap.add_argument("run")
    ap.add_argument("--draws", type=int, default=16)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--config", default="configs/agents/csi-001-basic-goldfish.toml")
    a = ap.parse_args()
    for r in {"turns": turns, "tutors": tutors}[a.what](rows_of(a.run), a.config, a.draws, a.seed):
        print(json.dumps(r), flush=True)


if __name__ == "__main__":
    main()
