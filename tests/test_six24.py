"""The six24 layout (docs/briefs/six-deck-training-v7.md): every count, for rounds 16 to 30."""
import itertools
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import train_round as tr  # noqa: E402

FIRST, LAST = 16, 30
OLD = {"gf": [{"game_seed": 1000 + i, "origin": {"round": "tr-r15"}} for i in range(8)],
       "ia": [{"game_seed": 1000 + i, "origin": {"round": "tr-r15"}} for i in range(16)]}


@lru_cache(maxsize=None)
def rounds() -> dict:
    """Rounds 16-30 chained as they would be played."""
    out, previous, history, used = {}, None, Counter(), set()
    for n in range(FIRST, LAST + 1):
        cells = tr.cell_defs_six24(1717 + n, n, previous, used, OLD if previous is None else None, history)
        out[n] = cells
        used |= {c["game_seed"] for c in cells if c["seeds"] == "fresh"}
        history.update(p for c in cells for p in tr.left_out([c["seat_decks"]]))
        previous = {m: [c for c in cells if c["mode"] == m and c["seeds"] == "fresh"] for m in tr.MODES}
    return out


def test_every_group_has_each_deck_once_in_each_seat():
    for cells in rounds().values():
        assert len(cells) == 24 and all(len(set(c["seat_decks"])) == 4 and c["games"] == 1 for c in cells)
        for m, kind in tr.SIX_GROUPS:
            group = [c for c in cells if (c["mode"], c["seeds"]) == (m, kind)]
            assert len(group) == 6
            assert Counter((d, s) for c in group for s, d in enumerate(c["seat_decks"])) \
                == {(d, s): 1 for d in tr.SIX_DECKS for s in range(4)}
        for key, value in (("mode", "gf"), ("mode", "ia"), ("seeds", "seen"), ("seeds", "fresh")):
            assert Counter(d for c in cells if c[key] == value for d in c["seat_decks"]) == {d: 8 for d in tr.SIX_DECKS}


def test_pairs_are_even_within_a_round_and_over_rounds():
    total = Counter()
    for n, cells in rounds().items():
        met = Counter(frozenset(p) for c in cells for p in itertools.combinations(c["seat_decks"], 2))
        assert len(met) == 15 and max(met.values()) - min(met.values()) <= 2, (n, sorted(met.values()))   # 144 / 15 = 9.6
        total.update(met)
        assert max(total.values()) - min(total.values()) <= 2, (n, sorted(total.values()))


def test_seen_deals_are_the_previous_rounds_unseen_ones_with_their_pods():
    got = rounds()
    for n in range(FIRST + 1, LAST + 1):
        for m in tr.MODES:
            before = [(c["game_seed"], c["seat_decks"]) for c in got[n - 1] if c["mode"] == m and c["seeds"] == "fresh"]
            assert [(c["game_seed"], c["seat_decks"]) for c in got[n] if c["mode"] == m and c["seeds"] == "seen"] == before
    first = [c for c in got[FIRST] if c["seeds"] == "seen"]
    assert all(c["origin"]["note"] == tr.SEEN_NEW_POD for c in first) and len({c["game_seed"] for c in first}) == 12


def test_the_search_is_deterministic():
    again = tr.cell_defs_six24(1717 + FIRST, FIRST, None, set(), OLD)
    assert again == rounds()[FIRST]


def test_the_four_deck_order_is_unchanged():
    assert tr.BASE_ORDER == ["BlueFarm", "Kinnan", "RogThras", "Sisay"]
