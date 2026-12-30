"""The table test of new against old pilots: unseen deals only, each both ways, every deck as often in every seat and with either pilot."""

from collections import Counter

import pytest

from scripts import train_round as t


def test_every_deal_is_played_both_ways_and_all_is_even() -> None:
    cells = t.cell_defs_table96(1749, set())
    assert len(cells) == 96 and len({c["game_seed"] for c in cells}) == 48 and {c["seeds"] for c in cells} == {"fresh"}
    for a, b in zip(cells[::2], cells[1::2]):
        assert (a["deal"], a["game_seed"], a["seat_names"]) == (b["deal"], b["game_seed"], b["seat_names"])
        assert all({x, y} == {"new", "old"} for x, y in zip(a["pilots"], b["pilots"])) and a["pilots"].count("new") == 2
    seats = Counter((d, s, p) for c in cells for s, (d, p) in enumerate(zip(c["seat_names"], c["pilots"])))
    assert set(seats.values()) == {8} and len(seats) == 6 * 4 * 2


def test_a_deal_played_before_is_refused() -> None:
    with pytest.raises(SystemExit):
        t.cell_defs_table96(1749, {t.cell_defs_table96(1749, set())[0]["game_seed"]})


def test_its_seed_is_registered() -> None:
    t.check_seed(1749, "table96")
