"""A pile of three tutors for the half that is missing, and a pile's later turns read for every split (tr-r18 ia-fresh-04 row 71:
Demonic Consultation in hand on turn 4, every pile offered held Thassa's Oracle, and Tymna was cast; ia-seen-01 row 54)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model as B, model as M
from commander_lab.agents.csi.bf_far import Far
from commander_lab.agents.csi.planner import Params, Valuer
from commander_lab.agents.csi.specialist import _far_values
from tests.test_bf_payoff import interactive
from tests.test_bluefarm_boards import CAT, state

ROWS = json.loads((Path(__file__).resolve().parent / "fixtures" / "bf-finders.json").read_text(encoding="utf-8"))
LANDS = ["Underground Sea", "Watery Grave", "Volcanic Island"]
THREE = ("Demonic Tutor", "Imperial Seal", "Vampiric Tutor")


@pytest.fixture(autouse=True)
def _exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def test_whatever_they_hand_over_finds_the_oracle():
    name, d, _ag = interactive(ROWS["half in hand"])
    assert name == "Intuition" and "[Demonic Tutor, Imperial Seal, Vampiric Tutor]" in d.rationale, d.rationale[:300]


def test_a_card_that_wins_when_they_misjudge_it_goes_in_the_pile():
    name, d, _ag = interactive(ROWS["breach in hand"])
    assert name == "Intuition" and "Demonic Tutor]" in d.rationale and M.LED in d.rationale, d.rationale[:300]


def test_the_tutors_are_for_the_missing_half_only():
    half = state(LANDS, (M.CONSULT, "Intuition"))
    assert B.finders(half)[:3] == THREE and THREE in B.piles(half, 3, lambda c: True)
    assert B.finders(state(LANDS, (M.ORACLE, "Intuition")))[:3] == THREE
    assert "Diabolic Intent" not in B.finders(half) and "Diabolic Intent" in B.finders(M.replace(half, creatures=1))
    assert not B.finders(state(LANDS, ("Intuition",))) and not B.finders(state(LANDS, (M.ORACLE, M.CONSULT)))
    assert not B.finders(state(LANDS, (M.CONSULT, "Intuition"), (M.ORACLE,)))       # the Oracle is binned: a tutor cannot find it


def later(pile, mean, lands=LANDS):
    s = state(lands, (M.CONSULT, "Intuition"), main=True, my_turn=True, sorcery=True)
    V = Valuer(CAT, Params())
    V.pile_mean = mean
    splits = B.splits(s, M.Act("cast", "Intuition", "pile", pile), CAT)
    val = min((V.value(x) for x in splits), key=lambda v: v.value)
    got = _far_values(V, [(splits[0], val)], 60000, {0: splits})
    return got[0]


def test_a_pile_is_worth_its_worst_split_in_the_later_turns_too():
    sure, risky = later(THREE, 0.0), later(("Demonic Tutor", "Enlightened Tutor", "Imperial Seal"), 0.0)
    assert sure > 50 > risky + 25, (sure, risky)         # Enlightened Tutor finds neither half
    assert risky < later(("Demonic Tutor", "Enlightened Tutor", "Imperial Seal"), 0.25) < sure


def test_the_card_found_must_be_castable_in_the_turns_counted():
    # next turn the tutor, the turn after the Oracle and Consultation, {U}{U}{B}: with one blue land no tutor makes that
    assert later(THREE, 0.0, ["Underground Sea", "Badlands", "Scrubland"]) < 25 < 50 < later(THREE, 0.0)
    s = state(LANDS, (M.CONSULT, "Intuition"), main=True, my_turn=True, sorcery=True)
    V = Valuer(CAT, Params())
    for x in B.splits(s, M.Act("cast", "Intuition", "pile", THREE), CAT):
        # none of them wins next turn: Imperial Seal and Vampiric Tutor give their card a draw later, Demonic Tutor takes the mana
        assert V.value(x).p_next < 0.2 and Far(V, 60000).turns(V._end_of_turn(x))[0] == 1.0, x.hand
