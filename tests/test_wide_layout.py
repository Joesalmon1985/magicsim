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


def test_the_generic_decks_join_without_moving_a_deal_of_the_first_set() -> None:
    box, every = wl.pool(ROOT), wl.pool(ROOT, "all")
    generic = {n: d for n, d in every.items() if wl.is_generic(d)}
    assert {n: every[n] for n in box} == box and set(every) == set(box) | set(generic) and not any(map(wl.is_generic, box.values()))
    assert all(len(n) <= 14 for n in every)
    def cell(cid: str, group: str, mode: str, seeds: str, decks: list, names: list, game_seed: int, origin: dict) -> dict:
        return {"id": cid, "seat_names": names, "game_seed": game_seed}
    made = wl.cells(ROOT, 1768, 1, "AD", set(), cell, "all")
    assert sorted(c["seat_names"][c["focal"]] for c in made if c["version"] == "D") == sorted(generic)
    assert {n for c in made for n in c["seat_names"]} & set(box)              # they meet the first set as well
    for c in made:
        b = {wl.LADDER.index(every[x]["bracket"]) for x in c["seat_names"]}
        assert max(b) - min(b) <= 1 and {"B4", "cEDH"} - {every[x]["bracket"] for x in c["seat_names"]}


def test_deals_are_played_again_only_when_that_is_said(tmp_path, monkeypatch) -> None:
    import json

    import pytest
    import train_round
    monkeypatch.setattr(train_round, "RUNS", tmp_path)
    (tmp_path / "tr-x").mkdir()
    (tmp_path / "tr-x" / "manifest.json").write_text(json.dumps({"layout": "wide", "seed": 1766, "games": [{"game_seed": 5}, {"game_seed": 7}]}))
    assert train_round.declared_again(None, 1766) == set() and train_round.declared_again("tr-x", 1766) == {5, 7}
    with pytest.raises(SystemExit):
        train_round.declared_again("tr-x", 1767)
