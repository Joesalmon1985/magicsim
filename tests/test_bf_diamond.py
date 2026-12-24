"""Lion's Eye Diamond cracked while a tutor is on the stack: the hand goes to the graveyard before the card found comes to hand, and three
mana wait for it (tr-r17 gf-fresh-06 row 17: a win on turn 2 with two lands that the search had no action for)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import turnplan
from commander_lab.agents.csi.bf_model import actions, apply
from commander_lab.agents.csi.model import Act, Src, replace
from commander_lab.agents.csi.planner import Params, search_win
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT, state

ROW = json.loads((Path(__file__).resolve().parent / "fixtures" / "bf-diamond.json").read_text(encoding="utf-8"))["row"]
HAND = ("Arcane Signet", "Beseech the Mirror", "Brain Freeze", "Demonic Tutor", "Into the Flood Maw", "Lion's Eye Diamond", "Starting Town")
LANDS = (Src("Scrubland", "WB", land=True), Src("Underground Sea", "UB", land=True))
LED, BREACH = "Lion's Eye Diamond", "Underworld Breach"


@pytest.fixture(autouse=True)
def _exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def two_lands(hand=HAND, **kw):
    return replace(state((), hand=hand), **{**dict(sources=LANDS, land_drop=False, graveyard=frozenset({"Scalding Tarn", "Verdant Catacombs"}),
                                                   battlefield=frozenset({"Scrubland", "Underground Sea"})), **kw})


def test_two_lands_a_tutor_and_the_diamond_win():
    s = two_lands()
    r = search_win(s, CAT, Params(), 2000)
    assert r.won == "breach_led_brainfreeze" and not r.risk
    assert turnplan.make_plan(s, r.acts, CAT, 2, "win").labels() == [
        f"cast {LED}", f"cast Demonic Tutor -> {BREACH}", f"crack {LED} -> R", f"cast {BREACH}"]


def test_the_recorded_turn_begins_it():
    name, d, _ag = _play([ROW])
    assert name == LED and "verified win" in d.rationale, d.rationale[:300]


def test_no_win_without_what_it_needs():
    assert not search_win(two_lands(hand=tuple(h for h in HAND if h != "Demonic Tutor")), CAT, Params(), 2000).won
    assert not search_win(two_lands(artifact_lock=True), CAT, Params(), 2000).won
    assert not search_win(two_lands(sources=LANDS[:1]), CAT, Params(), 2000).won


def test_the_hand_is_gone_and_the_card_found_stays():
    s = apply(two_lands(), Act("cast", LED), CAT)
    a = next(a for a in actions(s, CAT) if a.extra[:1] == ("led",) and a.target == BREACH)
    x = apply(s, a, CAT)
    assert x.hand == (BREACH,) and dict(x.pool) == {"R": 3} and LED not in x.battlefield
    assert {LED, "Demonic Tutor", "Brain Freeze", "Beseech the Mirror"} <= x.graveyard and x.storm == s.storm + 1


def test_a_random_discard_is_no_such_tutor():
    """Gamble would discard the only card in hand: the one it found."""
    s = apply(two_lands(hand=("Gamble", LED, "Brain Freeze")), Act("cast", LED), CAT)
    assert not any(a.extra[:1] == ("led",) for a in actions(s, CAT))
