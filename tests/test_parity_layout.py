"""Specialist against D: the two games of a deal differ in the pilot of one seat, and every deck gets the same places."""
import random
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import parity_layout  # noqa: E402
import train_round as t  # noqa: E402

KINDS = t.FOCAL_VERSIONS | t.FOCAL_LATER


def _known(n: int, start: int) -> list[dict]:
    rng = random.Random(start)
    return [{"game_seed": start + i, "seat_decks": rng.sample(list(t.SIX_DECKS), 4), "origin": {"round": "x"}} for i in range(n)]


def _cells(used: set[int] = frozenset(), unseen: bool = False) -> list[dict]:
    return parity_layout.cells(1770, list(t.SIX_DECKS), {"ia": _known(300, 1), "gf": _known(300, 1000)}, set(used), "AQ", KINDS, t.draws, t._deal_cell, unseen)


CELLS = _cells()


def test_only_the_pilot_of_the_focal_seat_differs() -> None:
    for a, b in zip(CELLS[::2], CELLS[1::2]):
        assert {a["version"], b["version"]} == {"A", "Q"} and a["deal"] == b["deal"]
        texts = [t.config_text(c).split("[[seats]]") for c in (a, b)]
        assert [x == y for x, y in zip(*texts)] == [k != a["focal"] + 1 for k in range(5)]
        assert a["game_seed"] == b["game_seed"]


def test_every_deck_has_the_same_places() -> None:
    for cells in (CELLS, _cells(unseen=True)):
        deals = {c["deal"]: c for c in cells}.values()
        assert len(deals) == 288 and len({c["game_seed"] for c in deals}) == 288
        assert set(Counter((c["seat_decks"][c["focal"]], c["mode"], c["focal"]) for c in deals).values()) == {6}
        assert all(len(set(c["seat_decks"])) == 4 for c in deals)


def test_a_played_deal_is_refused() -> None:
    with pytest.raises(SystemExit, match="already played"):
        _cells({t.draws(177036, 1)[0]})
