"""The layouts of brief v9: dev96 (four equal groups of 24) after a dev48 round and after one of its own, and val192."""
from collections import Counter

import pytest

from commander_lab import held_out
from tests.test_dev24 import played, tr, write  # noqa: F401  (played is a fixture)
from tests.test_dev48 import big  # noqa: F401


@pytest.fixture(scope="module")
def even(played, big, tmp_path_factory):  # noqa: F811
    runs, was, out = tmp_path_factory.mktemp("runs96"), tr.RUNS, {}
    tr.RUNS = runs
    try:
        for n in range(16, 23):
            write(runs, f"tr-r{n}", n, "six24" if n < 19 else "dev24" if n < 21 else "dev48", (big if n > 20 else played)[n])
        for n in (23, 24, 25):
            _, prev, older, history = tr.dev_earlier(tr.default_seen_from(f"tr-r{n}", n))
            args = (1717 + n, n, prev, older, history, tr.used_game_seeds(runs, f"tr-r{n}"))
            out[n] = tr.cell_defs_even("dev96", *args)
            assert out[n] == tr.cell_defs_even("dev96", *args)              # the same every time
            write(runs, f"tr-r{n}", n, "dev96", out[n])
        _, prev, older, history = tr.dev_earlier(tr.default_seen_from("tr-r26", 26))
        out["val"] = tr.cell_defs_even("val192", 1763, 26, prev, older, history, tr.used_game_seeds(runs, "val-1"))
    finally:
        tr.RUNS = was
    return out


def test_four_equal_groups_and_even_seats(even):
    for k, cells in even.items():
        each = 48 if k == "val" else 24
        assert Counter((c["mode"], c["seeds"]) for c in cells) == {(m, s): each for m in tr.MODES for s in ("seen", "fresh")}
        assert len({c["game_seed"] for c in cells}) == len({c["id"] for c in cells}) == 4 * each
        for m in tr.MODES:
            assert tr.seat_counts([c["seat_decks"] for c in cells if c["mode"] == m]) == {(d, s): each // 3 for d in tr.SIX_DECKS for s in range(4)}
        out = Counter(p for p in tr.left_out([c["seat_decks"] for c in cells]))
        assert len(out) == 15 and max(out.values()) - min(out.values()) <= 6


def test_a_round_after_one_of_its_own_plays_its_unseen_deals_again(even):
    for m in tr.MODES:
        def deals(n, kind):
            return {(c["game_seed"], tuple(c["seat_decks"])) for c in even[n] if (c["mode"], c["seeds"]) == (m, kind)}  # noqa: B023
        assert deals(24, "seen") == deals(23, "fresh") and deals(25, "seen") == deals(24, "fresh")


def test_validation_deals_are_closed_to_everything_else(even):
    mine = {c["game_seed"] for c in even["val"] if c["seeds"] == "fresh"}
    assert mine == set(held_out.validation_deals(1763)) and len(mine) == 96
    with pytest.raises(held_out.HeldOut):
        held_out.refuse(mine, "a development round")
    held_out.refuse((c["game_seed"] for n in (23, 24, 25) for c in even[n]), "development")
    with pytest.raises(SystemExit):
        tr.check_seed(1763, "dev96")
    with pytest.raises(SystemExit):
        tr.check_seed(1740, "val192")
    tr.check_seed(1763, "val192")
    tr.check_seed(1761, "eval60")
