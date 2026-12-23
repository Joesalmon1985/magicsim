"""What RogThras's searches fetch while the lines are far: Gaea's Cradle before Talon Gates and a basic, the land search itself when
creatures wait for the Cradle, Badgermole Cub on a Zenith that serves no line of this turn. Each choice was the better one in play-ons
with sampled draws (docs/cedh/training/ROGTHRAS-DEVELOPMENT.md)."""
from __future__ import annotations

import pytest

from commander_lab.agents.csi import rog_setup as S
from commander_lab.agents.csi import rogthras as rog
from tests.test_rog_rounds import play
from tests.test_rog_setup import base, position

CUB = "Badgermole Cub"


@pytest.mark.parametrize("key,by,words", [
    ("dev-land-search", "Sylvan Scrying", "Sylvan Scrying for Gaea's Cradle"),
    ("dev-crop-target", "Gaea's Cradle", "find Gaea's Cradle"),
    ("dev-spellseeker", "Crop Rotation", "for Gaea's Cradle"),
    ("dev-zenith", "Green Sun's Zenith", f"Zenith for {CUB}"),
])
def test_the_recorded_search_takes_the_mana(key, by, words):
    name, d = play(key)[-1]
    assert name == by and words in d.rationale, d.rationale


def test_earthcraft_in_play_still_gets_its_basic():
    name, d = play("dev-earthcraft-basic")[-1]
    assert name == "Sowing Mycospawn" and "for Forest" in d.rationale


def boards(bf, hand=()):
    p = position(bf, hand)
    return S.board_of(p, base(p))


def _pick(bf, names, hand=()):
    b = boards(bf, hand)
    ds = rog.distances(b, offered=False)
    got = rog.land_search(b, dict.fromkeys(names), ds)
    return got and got[0]


THREE = ["Birds of Paradise", "Delighted Halfling", "Rograkh, Son of Rohgahh"]


def test_a_card_search_takes_the_land_search_only_with_creatures_to_tap_for():
    offer = [rog.CROP, rog.SCRYING, rog.GSZ]
    assert _pick(["Forest", "Island", *THREE], offer) == rog.CROP
    assert _pick(["Forest", "Island", *THREE[:2]], offer) is None
    assert _pick(["Forest", "Island", *THREE, rog.VITALITY], offer) is None         # they make mana already: a piece is worth more
    assert _pick([*THREE], offer) == rog.SCRYING                            # no land to give up for it
    assert _pick(["Forest", "Island", *THREE], offer, [rog.SCRYING]) is None        # a search for the Cradle is held already


@pytest.mark.parametrize("bf,hand", [([rog.CRADLE], []), ([], [rog.CRADLE])])
def test_a_second_cradle_is_never_looked_for(bf, hand):
    assert _pick(["Forest", *THREE, *bf], [rog.CROP, rog.TALON], hand) is None


def test_no_tutor_is_spent_on_the_basic_before_earthcraft():
    acts = lambda bf: [a[1] for d in rog.distances(boards(bf, [rog.SCRYING]), offered=False) for a in d.actions if a[2] == "basic land"]  # noqa: E731
    lands = ["Tropical Island", "Breeding Pool"]
    assert acts(lands) == []
    assert acts(lands + [rog.EARTHCRAFT]) == [rog.SCRYING]


def test_the_cub_only_for_a_creature_of_its_cost():
    b = boards(["Forest"], [rog.GSZ])
    assert rog.side_cub(b, rog.SHANGCHI)
    assert not rog.side_cub(b, rog.VITALITY)                                # another X
    assert not rog.side_cub(boards(["Forest", CUB], [rog.GSZ]), rog.SHANGCHI)


def test_a_search_for_any_card_keeps_the_estimate():
    lands = [rog.CRADLE, rog.TALON, "Forest"]
    assert _pick(["Island", *THREE], lands) == rog.CRADLE
    assert _pick(["Island", *THREE], [*lands, rog.EARTHCRAFT]) is None
