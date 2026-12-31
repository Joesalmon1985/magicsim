"""The wide comparison: every playable deck, equal deals for every version, no table wider than two neighbouring brackets."""

from __future__ import annotations

import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts")]

import wide_layout as wl  # noqa: E402


def test_the_pool_holds_what_the_engine_plays() -> None:
    decks = wl.pool(ROOT)
    assert len(decks) == 159 and not {"B4Yarok", "B4MaelstromWanderer", "B3Yshtola"} & set(decks)
    assert Counter(d["bracket"] for d in decks.values()) == {"B2": 31, "B3": 35, "B4": 34, "B5": 27, "cEDH": 32}
    for i in wl.SIX:                                                     # those six lists are the ones the lab has always used
        assert "battle-box" not in next(d["file"] for d in decks.values() if d["id"] == i)


def test_pods() -> None:
    decks = wl.pool(ROOT)
    plan = wl.pods(decks, 2, random.Random(1))
    assert Counter(n for n, _, _ in plan) == dict.fromkeys(decks, 2)
    for name, others, seat in plan:
        table = [name, *others]
        assert len(set(table)) == 4 and 0 <= seat < 4
        b = sorted({wl.LADDER.index(decks[x]["bracket"]) for x in table})
        assert len(b) <= 2 and b[-1] - b[0] <= 1
    met = Counter(x for _, o, _ in plan for x in o)
    assert max(met.values()) <= 10 and len(met) == len(decks)


def test_only_the_focal_pilot_changes() -> None:
    def cell(cid: str, group: str, mode: str, seeds: str, decks: list, names: list, game_seed: int, origin: dict) -> dict:
        return {"id": cid, "seat_names": names, "game_seed": game_seed}
    deals = defaultdict(list)
    for c in wl.cells(ROOT, 1766, 1, "ABC", set(), cell):
        deals[c["deal"]].append(c)
    assert len(deals) == 159
    for same in deals.values():
        assert sorted(c["version"] for c in same) == ["A", "B", "C"]
        assert len({(c["game_seed"], tuple(c["seat_names"]), c["focal"]) for c in same}) == 1
        assert len({tuple(p for s, p in enumerate(c["pilots"]) if s != c["focal"]) for c in same}) == 1
        assert all(b is None for c in same for s, b in enumerate(c["seat_builds"]) if s != c["focal"])
