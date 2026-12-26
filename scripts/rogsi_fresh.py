"""What unknown new cards are worth to RogSi (turbo.FRESH): hands dealt from its list by a fixed shuffle, beside so much lasting mana.

    python scripts/rogsi_fresh.py OUTDIR DEALS PART PARTS     run until every cell is there, then once more: the second pass prints the table

Each cell deals hands of the cards that came, keeps the best seven as cleanup does (bf_keep), and asks the pilot's own win search for the next
turn (first number) and its look at the turns after that one (second, in planner units). Nothing here is read from a game."""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ROG, SILAS, NECRO = "Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept", "Necropotence"
BOARD = (("Underground Sea", "UB"), ("Badlands", "BR"), ("Command Tower", "WUBRG"), ("Volcanic Island", "UR"), ("Arcane Signet", "WUBRG"), ("Watery Grave", "UB"))
CELLS = [(False, m, k) for m in range(1, 6) for k in (7, 14, 21)] + [(True, m, k) for m in range(1, 6) for k in (12, 19)]
LIFE = 25


def board(mana: int, necro: bool, names: list[str], cat: dict):
    from commander_lab.agents.csi import turbo
    from commander_lab.agents.csi.model import AState, Src, _Same
    up = [n for n, _c in BOARD[:mana]]
    lib = frozenset(n for n in names if n not in (*up, ROG, SILAS, NECRO if necro else "Ad Nauseam"))
    return AState(hand=(), sources=(), tapped=tuple(Src(n, c, land=n != "Arcane Signet") for n, c in BOARD[:mana]), library=lib, library_size=len(lib) - 2,
                  battlefield=frozenset([*up, ROG, *([NECRO] if necro else [])]), graveyard=frozenset() if necro else frozenset({"Ad Nauseam"}), life=LIFE,
                  land_drop=False, kit=turbo.kit_of([ROG, SILAS]), cards=_Same(cat), bodies=(ROG,), creatures=1, opp_hand=5, own_turn=3, tax=((ROG, "{2}"),), command=())


def cell(necro: bool, mana: int, k: int, deals: int, cat: dict, names: list[str], later: bool) -> tuple[float, float]:
    from commander_lab.agents.csi import bf_dig, bf_keep, turbo_far
    from commander_lab.agents.csi.model import next_turn
    from commander_lab.agents.csi.planner import Params, Valuer
    p = Params()
    s, got, after = board(mana, necro, names, cat), 0.0, 0.0
    for o in bf_dig.deals(s.library, deals):
        V = Valuer(cat, p)
        x = replace(s, library=s.library - set(o[:k]), library_size=s.library_size - k)
        hand = bf_keep.keep(V, x, tuple(o[:k]), 7, frozenset()) if k > 7 else tuple(o[:7])
        rest = set(o[:k]) - set(hand)
        x = replace(x, hand=tuple(hand), **({"exile": x.exile | rest} if necro else {"graveyard": x.graveyard | rest}))
        if necro:
            x = replace(x, life=10)                 # nothing more is paid for
        r = V.win(next_turn(x))
        q = 1.0 - r.risk if r.won and r.won != "ad_nauseam" else 0.0
        got += q
        if later and q < 0.5:                       # and what the pilot counts for the pieces such a hand holds
            after += turbo_far.Look(V, 24000).worth(x, q) + V.progress(x) - V.progress(replace(x, hand=()))
    return round(got / deals, 3), round(after / deals, 1)


def main() -> None:
    from commander_lab.agents.csi import turbo
    from tests.test_turbo import CAT, DECK
    out, deals, part, parts = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    out.mkdir(exist_ok=True)

    def table(later: int) -> dict:
        return {tuple(map(int, f.stem.split()[1:])): json.loads(f.read_text()) for f in out.glob(f"{later} *.json")}
    first = table(0)
    later = len(first) == len(CELLS)                    # the look at the turns after reads the shares of the first pass
    turbo.FRESH.clear()
    for (necro, mana, k), row in sorted(first.items() if later else ()):
        turbo.FRESH.setdefault((bool(necro), mana), {})[k] = tuple(row)
    for i, (necro, mana, k) in enumerate([c for c in CELLS if c[2] == 7 and not c[0]] if later else CELLS):
        f = out / f"{int(later)} {int(necro)} {mana} {k}.json"
        if i % parts == part and not f.exists():
            f.write_text(json.dumps(cell(necro, mana, k, deals, CAT, DECK, later)))
            print(f.stem, f.read_text(), flush=True)
    rows: dict = {}
    seven = {mana: row[1] for (_n, mana, _k), row in table(1).items()}
    for (necro, mana, k), row in sorted(first.items()):         # of a larger hand seven are kept too: when they do not win next turn, as good as any
        rows.setdefault((bool(necro), mana), {})[k] = (row[0], round(seven.get(mana, 0.0) * (1 - row[0]), 1))
    for key, row in rows.items():
        print(f"    {key}: {row},")


if __name__ == "__main__":
    main()
