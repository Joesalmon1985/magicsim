"""The opening keep is judged on enough shuffles that another set of them gives the same answer."""
import re
from pathlib import Path

import pytest

from commander_lab.agents.csi import handplan as H
from commander_lab.catalogue import Catalogue
from tests.test_competitive import deck_lines

CAT = Catalogue.load(Path(__file__).resolve().parents[1] / "data/catalogue/lab-decks-v1.json")


def _plan(deck):
    cmd, dl = deck_lines(deck)
    names = [re.sub(r"^\d+x? ", "", x).split(" (")[0].strip() for x in dl]
    return H.plan_for(CAT, [n for n in names if n not in cmd], cmd)


@pytest.mark.parametrize("deck,hand", [
    # 20 shuffles kept both (round 11 fresh-02 and fresh-03); 200 put them a third of a turn past the line
    ("kinnan", ["Crop Rotation", "Emergence Zone", "Into the Flood Maw", "Legolas's Quick Reflexes", "Otawara, Soaring City",
                "Prophet of Distortion", "Springleaf Drum"]),
    ("kinnan", ["Clever Impersonator", "Faerie Mastermind", "Legolas's Quick Reflexes", "Reshape", "Tropical Island",
                "Valley Floodcaller", "Yavimaya Coast"]),
])
def test_a_slow_free_seven_goes_back_whatever_the_shuffles(deck, hand):
    p = _plan(deck)
    v = H.decide(p, hand, True)
    assert v.mulligan
    line = H.mulligan_value(p.deck, 7, True) + H.FREE_MARGIN
    assert H.hand_turns(p, hand, samples=200, salt="other").turn > line


def test_a_fast_seven_is_kept():
    v = H.decide(_plan("kinnan"), ["Treasure Vault", "Chrome Mox", "Delighted Halfling", "Elvish Mystic", "Endurance",
                                   "Legolas's Quick Reflexes", "Mox Opal"], True)
    assert not v.mulligan


def test_sampling_stops_early_only_when_the_side_is_clear():
    p = _plan("kinnan")
    fast = ["Treasure Vault", "Chrome Mox", "Delighted Halfling", "Elvish Mystic", "Endurance", "Legolas's Quick Reflexes", "Mox Opal"]
    whole = H.hand_turns(p, fast, samples=200)
    assert len(H.hand_turns(p, fast, samples=200, line=whole.turn + 3).firsts) < 100
    assert len(H.hand_turns(p, fast, samples=200, line=whole.turn).firsts) == 200
