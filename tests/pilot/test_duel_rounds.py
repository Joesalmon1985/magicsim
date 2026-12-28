"""Rounds of the new pilots against the old ones (docs/architecture-review/ROUNDS.md): who plays what, and what is made of the results."""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import duel_report as dr  # noqa: E402
import train_round as tr  # noqa: E402

DECKS = tr.SIX_DECKS


def deals(n: int, seed: int) -> list[dict]:
    """Earlier deals with every deck about equally often in every seat."""
    rng, out = random.Random(seed), []
    for k in range(n):
        turned = DECKS[k % 6:] + DECKS[:k % 6]
        out.append({"game_seed": seed * 1000 + k, "seat_decks": list(turned[:4]) if k % 2 else rng.sample(turned[1:5], 4), "origin": {"round": "earlier"}})
    return out


def cells(number: int = 25) -> list[dict]:
    return tr.cell_defs_duel96(990001, number, {"gf": deals(24, 1), "ia": deals(24, 2)}, {"gf": [], "ia": deals(24, 3)}, Counter(), set())


def test_every_deal_is_played_twice_and_only_the_pilots_change():
    all_ = cells()
    assert len(all_) == 96 and Counter((c["mode"], c["seeds"]) for c in all_) == {(m, s): 24 for m in ("gf", "ia") for s in ("seen", "fresh")}
    twins: dict[str, list[dict]] = {}
    for c in all_:
        twins.setdefault(c["deal"], []).append(c)
    assert len(twins) == 48 == len({c["game_seed"] for c in all_})
    for a, b in twins.values():
        assert a["game_seed"] == b["game_seed"] and a["seat_names"] == b["seat_names"]
        assert [{"new": "old", "old": "new"}.get(p, p) for p in a["pilots"]] == b["pilots"]


def test_every_deck_sits_everywhere_equally_often_as_new_and_as_old():
    got = Counter((c["mode"], d, s, p) for c in cells() for s, (d, p) in enumerate(zip(c["seat_decks"], c["pilots"])))
    for d in DECKS:
        for s in range(4):
            for p in ("new", "old"):
                assert got["gf", d, s, p] == 1 and got["ia", d, s, p] == 4


def test_a_goldfish_pilot_plays_alone_and_a_table_has_two_of_each():
    for c in cells():
        assert Counter(c["pilots"]) in ({"inert": 3, "new": 1}, {"inert": 3, "old": 1}) if c["mode"] == "gf" else Counter(c["pilots"]) == {"new": 2, "old": 2}


def test_a_deal_already_played_is_refused():
    with pytest.raises(SystemExit, match="already played"):
        tr.cell_defs_duel96(990001, 25, {"gf": deals(24, 1), "ia": deals(24, 2)}, {"gf": [], "ia": []}, Counter(), set(tr.draws(990001 * 100 + tr.DUEL_FRESH_BASE, 1)))


def test_the_seats_play_what_the_plan_says():
    c = next(c for c in cells() if c["mode"] == "ia")
    seats = tr.config_text(c).split("[[seats]]")[1:]
    assert [tr.NEW_PILOT in s for s in seats] == [p == "new" for p in c["pilots"]]


def test_a_crash_is_a_result_and_is_not_played_again(tmp_path, monkeypatch):
    monkeypatch.setattr(tr, "RUNS", tmp_path)
    c = cells()[0]
    assert not tr.cell_done("tr-r25", c)
    tr.lost_file("tr-r25", c["id"]).parent.mkdir(parents=True)
    tr.lost_file("tr-r25", c["id"]).write_text(json.dumps({"reason": "the worker's process ended"}))
    assert tr.cell_done("tr-r25", c)
    g = dr.result(tmp_path, {"run_id": f"tr-r25-{c['id']}", "cell": c["id"]})
    assert (g["state"], g["why"]) == ("lost", "the worker's process ended")


def test_a_full_disk_stops_the_round(tmp_path, monkeypatch):
    monkeypatch.setattr(tr, "RUNS", tmp_path)
    monkeypatch.setattr(tr, "FREE_GB", 1e9)
    assert tr.disk_full().startswith("STOPPED")
    monkeypatch.setattr(tr, "FREE_GB", 0.0)
    assert tr.disk_full() == ""


def game(deal: str, pilots: list[str], winner: int | None, state: str = "played") -> dict:
    names = ["A", "B", "C", "D"]
    return {"mode": "ia", "deal": deal, "seats": names, "pilots": pilots, "state": state, "winner": None if winner is None else names[winner]}


def test_wins_are_counted_over_exchanged_deals():
    one, two = ["new", "new", "old", "old"], ["old", "old", "new", "new"]
    x = dr.exchanged([game("1", one, 0), game("1", two, 0),               # the seat wins, whoever plays it
                      game("2", one, 0), game("2", two, 2),               # the new pilot wins both
                      game("3", one, None, "lost"), game("3", two, 0),    # a crash is a game nobody won
                      game("4", one, 0), game("4", two, None, "open")])   # half a deal is not counted
    assert (x["pairs"], x["new"], x["old"], x["nobody"], x["pairs for new"], x["pairs for old"]) == (3, 3, 2, 1, 1, 1)
    assert x["mean"] == pytest.approx(1 / 3) and x["by chance"] == 1.0


def test_chance_of_a_difference():
    assert dr.by_chance(0, 0) == 1.0 and dr.by_chance(6, 0) == pytest.approx(2 / 64)
