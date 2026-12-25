"""The dev48 layout: 12 goldfish and 36 interactive games, two dev24 blocks, after a dev24 round and after one of its own."""
import itertools
from collections import Counter

import pytest

from tests.test_dev24 import played, tr, write  # noqa: F401  (played is a fixture)

HALVES = {("gf", "seen"): 6, ("gf", "fresh"): 6, ("ia", "seen"): 18, ("ia", "fresh"): 18}


@pytest.fixture(scope="module")
def big(played, tmp_path_factory):  # noqa: F811
    """Round 20 as dev24, then rounds 21 and 22 as dev48."""
    runs, was, out = tmp_path_factory.mktemp("runs48"), tr.RUNS, {}
    tr.RUNS = runs
    try:
        for n in range(16, 21):
            write(runs, f"tr-r{n}", n, "six24" if n < 19 else "dev24", played[n])
        for n in (21, 22):
            _, prev, older, history = tr.dev_earlier(tr.default_seen_from(f"tr-r{n}", n))
            used = tr.used_game_seeds(runs, f"tr-r{n}")
            out[n] = tr.cell_defs_dev48(1717 + n, n, prev, older, history, used)
            assert out[n] == tr.cell_defs_dev48(1717 + n, n, prev, older, history, used)
            write(runs, f"tr-r{n}", n, "dev48", out[n])
    finally:
        tr.RUNS = was
    return out


def test_games_names_seats_and_pairs(big):
    for cells in big.values():
        assert Counter((c["mode"], c["seeds"]) for c in cells) == HALVES and len({c["game_seed"] for c in cells}) == 48
        assert {c["id"] for c in cells} == {f"{m}-{k}-{i + 1:02d}" for (m, k), n in HALVES.items() for i in range(n)}
        for m, each in (("gf", 2), ("ia", 6)):
            assert tr.seat_counts([c["seat_decks"] for c in cells if c["mode"] == m]) == {(d, s): each for d in tr.SIX_DECKS for s in range(4)}
        met = Counter(frozenset(p) for c in cells for p in itertools.combinations(c["seat_decks"], 2))
        assert len(met) == 15 and max(met.values()) - min(met.values()) <= 3


def test_seen_deals_are_the_unseen_ones_of_the_round_before(played, big):  # noqa: F811
    def deals(cells, m, kind):
        return [(c["game_seed"], tuple(c["seat_decks"])) for c in cells if (c["mode"], c["seeds"]) == (m, kind)]
    for m in tr.MODES:
        assert deals(big[21], m, "seen")[:tr.DEV_HALF[m]] == deals(played[20], m, "fresh")
        assert deals(big[22], m, "seen") == deals(big[21], m, "fresh")
    earlier = {c["game_seed"] for n in range(16, 21) for c in played[n]}
    assert not earlier & {c["game_seed"] for c in big[21] if c["seeds"] == "fresh"}
