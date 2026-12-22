"""The Squirrel army's haste: which cards make Samut's {R} this turn."""
from types import SimpleNamespace

from commander_lab.agents.csi import rogthras as rog
from tests.test_win_exec import CAT


def _b(hand=(), haste=False):
    return SimpleNamespace(catalogue=CAT, hand={h: h for h in hand}, ability_haste=haste)


def test_cheap_rocks_that_make_red():
    got = rog.red_sources(_b(), ["Mox Amber", "Mox Diamond", "Lotus Petal", "Sol Ring", "Arcane Signet", "Forest", "Snap"])
    assert "Mox Diamond" in got and "Lotus Petal" in got and "Mox Amber" in got
    assert not {"Sol Ring", "Arcane Signet", "Forest", "Snap"} & set(got)


def test_a_mana_grant_needs_ability_haste():
    assert rog.red_sources(_b(), [rog.RITE]) == []
    assert rog.red_sources(_b(haste=True), [rog.RITE]) == [rog.RITE]
    assert rog.red_sources(_b(hand=(rog.SHANGCHI,)), [rog.RITE]) == [rog.RITE]
