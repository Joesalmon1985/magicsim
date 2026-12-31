"""One seat in three versions: nothing else differs between the three games of a deal, and every block is even."""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import train_round as t  # noqa: E402

CELLS = t.cell_defs_focal(1765, set())
SETS = [CELLS[i:i + 3] for i in range(0, len(CELLS), 3)]


def test_only_the_pilot_of_the_focal_seat_differs() -> None:
    for three in SETS:
        assert sorted(c["version"] for c in three) == ["A", "B", "C"] and len({c["deal"] for c in three}) == 1
        for key in ("game_seed", "seat_names", "seat_decks", "focal", "tables"):
            assert len({str(c[key]) for c in three}) == 1
        f = three[0]["focal"]
        assert len({str([(p, b) for s, (p, b) in enumerate(zip(c["pilots"], c["seat_builds"])) if s != f]) for c in three}) == 1
        assert {c["version"]: (c["pilots"][f], c["seat_builds"][f]) for c in three} == t.FOCAL_VERSIONS


def test_the_configs_differ_in_one_seat() -> None:
    for three in SETS:
        texts = [t.config_text(c).split("[[seats]]") for c in three]
        for k in range(5):
            assert (len({x[k] for x in texts}) == 1) == (k != three[0]["focal"] + 1)


def test_every_block_is_even() -> None:
    for b in range(t.FOCAL_BLOCKS):
        part = [x[0] for x in SETS[18 * b:18 * b + 18]]
        assert Counter((c["seat_decks"][c["focal"]], c["tables"]) for c in part) == Counter((d, k) for d in t.SIX_DECKS for k in t.FOCAL_TABLES)
    three = [x[0] for x in SETS[:54]]
    seats = Counter((c["seat_decks"][c["focal"]], c["focal"]) for c in three)
    assert max(seats.values()) == 3 and min(seats.values()) == 2 and len(seats) == 24
    met = Counter((c["seat_decks"][c["focal"]], d) for c in three for s, d in enumerate(c["seat_decks"]) if s != c["focal"])
    assert set(met.values()) <= {5, 6}


def test_the_tables_are_what_they_are_called() -> None:
    for c in (x[0] for x in SETS):
        others = Counter(p for s, p in enumerate(c["pilots"]) if s != c["focal"])
        assert {"old": others["old"] == 3, "new": others["new"] == 3, "mix": len(others) == 2}[c["tables"]]


def test_the_seed_is_registered() -> None:
    t.check_seed(1765, "focal")
    assert len({c["game_seed"] for c in CELLS}) == 108


def test_the_layout_is_known() -> None:
    """Left out of the list, a layout is taken for the default one without a word."""
    assert t.layout_of(24, False, "focal") == "focal"


def test_a_later_version_plays_the_same_deals() -> None:
    three, four = t.cell_defs_focal(1765, set()), t.cell_defs_focal(1765, set(), "ABCD")
    assert len(four) * 3 == len(three) * 4
    old = {c["id"]: c for c in three}
    assert all(old[c["id"]] == c for c in four if c["version"] != "D")
    for d in (c for c in four if c["version"] == "D"):
        c = old[d["id"][:-1] + "C"]
        assert (d["seeds"], d["seat_decks"], d["focal"], d["pilots"]) == (c["seeds"], c["seat_decks"], c["focal"], c["pilots"])
        assert [b for s, b in enumerate(d["seat_builds"]) if s != d["focal"]] == [b for s, b in enumerate(c["seat_builds"]) if s != d["focal"]]
