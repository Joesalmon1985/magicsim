"""Goldfish choices of what to give up (tr-r11e): the seven cards kept at cleanup, the mulligan's bottom card, Chrome Mox's
imprint, and the creature cast to be sacrificed for Necropotence's mana."""
import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_board, bf_keep
from commander_lab.agents.csi.goldfish import interaction_cards, shield_cards
from commander_lab.agents.csi.model import AState, Src
from commander_lab.agents.csi.planner import Params, Valuer
from tests.test_bf_tutors import _counted_limits, _play  # noqa: F401
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-keep.json").read_text(encoding="utf-8"))
DEAD = interaction_cards() | shield_cards()
SEA, BAD = Src("Underground Sea", "UB", land=True), Src("Badlands", "BR", land=True)
LIB = frozenset({"Demonic Tutor", "Sol Ring", "Lotus Petal", "Tainted Pact", "Dark Ritual", "Ad Nauseam"})


def _necro(*hand, sources=(SEA, BAD)):
    return AState(hand=tuple(hand), sources=sources, library=LIB, library_size=70, battlefield=frozenset({"Necropotence"} | {x.name for x in sources}),
                  land_drop=False, life=20, sorcery=False, my_turn=True, main=False)


def _me(r):
    return next(p for p in r["observation"]["board"] if p.get("is_you"))


def test_the_win_in_a_big_hand_is_kept():
    s = _necro("Brain Freeze", "Cavern of Souls", "Demonic Consultation", "Force of Will", "Flash Photography", "Lotho, Corrupt Shirriff",
               "Mindbreak Trap", "Pact of Negation", "Orcish Bowmasters", "Thassa's Oracle", "Watery Grave", "Esper Sentinel", "Fellwar Stone")
    V = Valuer(CAT, Params())
    kept = bf_keep.keep(V, s, s.hand, 7, DEAD)
    assert len(kept) == 7 and {"Thassa's Oracle", "Demonic Consultation"} <= set(kept)
    assert bf_keep.winning(V, s, kept) > 0.9


def test_a_hand_without_a_win_keeps_its_mana_and_no_counter():
    name, d, _ag = _play(ROWS["cleanup"])
    kept = d.rationale.split("keep ", 1)[1].split(";")[0]
    assert "Mana Vault" in kept and "Chrome Mox" in kept and "Thassa's Oracle" in kept, d.rationale
    assert name not in kept and "Mindbreak Trap" not in kept and "Flash Photography" not in kept


def test_a_risky_win_is_still_a_win():
    # Gamble's discard hits the line more often from seven cards than from thirteen: the line is kept all the same
    lands = (SEA, BAD, Src("Watery Grave", "UB", land=True), Src("Volcanic Island", "UR", land=True))
    s = _necro("Gamble", "Thassa's Oracle", "Force of Will", "Esper Sentinel", "Mindbreak Trap", "Misty Rainforest", "Mental Misstep",
               "Mayhem Devil", "Orcish Bowmasters", "Pact of Negation", "Voice of Victory", "Flash Photography", sources=lands)
    s = replace(s, library=frozenset({"Demonic Consultation", "Sol Ring"}))
    V = Valuer(CAT, Params())
    whole = bf_keep.winning(V, s, s.hand)
    kept = bf_keep.keep(V, s, s.hand, 7, DEAD)
    # thirteen cards, two of them the line's: two discards of twelve end it
    assert whole == pytest.approx(10 / 12) and 0.5 <= bf_keep.winning(V, s, kept) < whole and "Gamble" in kept


def test_a_small_hand_is_left_alone():
    s = _necro("Force of Will", "Sol Ring")
    assert bf_keep.keep(Valuer(CAT, Params()), s, s.hand, 7, DEAD) == s.hand


def test_the_mulligan_bottoms_the_dead_counter_not_the_tutor():
    name, d, _ag = _play(ROWS["bottom"])
    assert name == "Flusterstorm", d.rationale


def test_with_no_dead_card_the_plan_chooses_the_bottom():
    class Plan:
        deck, pieces, tutors, mana = "bluefarm", {"Thassa's Oracle"}, {"Enlightened Tutor"}, {"Chrome Mox"}

        @staticmethod
        def is_land(n):
            return n == "Tundra"
    assert bf_keep.dead_first(Plan, ["Enlightened Tutor", "Tundra", "Thassa's Oracle"], CAT) is None
    assert bf_keep.dead_first(Plan, ["Chrome Mox", "Swan Song", "Tundra"], CAT) is None         # the Mox's only fuel
    assert bf_keep.dead_first(Plan, ["Swan Song", "Tundra", "Orcish Bowmasters"], CAT) == "Swan Song"      # a body stays
    Plan.deck = "kinnan"
    assert bf_keep.dead_first(Plan, ["Swan Song", "Tundra"], CAT) is None


def test_chrome_mox_imprints_the_counter():
    name, d, _ag = _play(ROWS["imprint"])
    assert name == "Swan Song", d.rationale
    # with the cast before it, which was valued with Faerie Mastermind as the card to exile (tr-trybf-15 fresh-10)
    name, d, _ag = _play(ROWS["imprint-cast"])
    assert name == "Swan Song", d.rationale
    # the card meant stays when the counter's colour is worth less to our mana
    s = AState(hand=("Swan Song", "Demonic Tutor"), sources=(Src("Tundra", "WU", land=True),), library=LIB, library_size=80)

    class Ctx:
        catalogue, choices = CAT, []
    assert bf_board.imprint(None, Ctx, s, ["Swan Song", "Demonic Tutor"], "Demonic Tutor") == []


def test_with_no_counter_the_imprint_is_left_to_the_others():
    r = copy.deepcopy(ROWS["imprint"][0])
    _me(r)["hand"] = [c for c in _me(r)["hand"] if c["name"] != "Swan Song"]
    r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c["name"] != "Swan Song"]
    _name, d, _ag = _play([r])
    assert "does nothing in a race" not in d.rationale


def test_the_tutor_takes_necropotence_with_the_sacrifice_in_hand():
    r = copy.deepcopy(ROWS["tutor"][0])
    mm = next(c for c in _me(ROWS["imprint"][0])["hand"] if c["name"] == "Faerie Mastermind")
    _me(r)["hand"] = [c for c in _me(r)["hand"] if c["name"] != "Swan Song"] + [mm]
    name, d, _ag = _play([r])
    assert name == "Necropotence", d.rationale


def test_the_creature_is_cast_for_a_win_next_turn():
    class Spec:
        @staticmethod
        def rec(action, score, why, **_kw):
            return why

    class View:
        my_turn = is_main_phase = True
        stack = ()

    class Ctx:
        view, catalogue = View, CAT
        choices = [{"action": "cast", "name": "Orcish Bowmasters", "id": "p1", "index": 0}]
    lands = (Src("Scrubland", "WB", land=True), Src("Volcanic Island", "UR", land=True), SEA)
    s = AState(hand=("Culling the Weak", "Orcish Bowmasters", "Polluted Delta", "Gifts Ungiven", "Borne Upon a Wind", "Mindbreak Trap"),
               sources=lands, land_drop=False, life=36,
               battlefield=frozenset(x.name for x in lands), library_size=88, sorcery=True, my_turn=True, main=True,
               graveyard=frozenset({"Marsh Flats", "Vampiric Tutor", "Misty Rainforest"}),
               library=frozenset({"Underworld Breach", "Sevinne's Reclamation", "Lion's Eye Diamond", "Brain Freeze", "Tundra", "Badlands",
                                  "Thassa's Oracle", "Demonic Consultation"}))
    assert any("a win" in w for w in bf_board.offering(Spec, Ctx, s, Valuer(CAT, Params())))
    # without the win's pieces in the library the creature pays for nothing
    assert not bf_board.offering(Spec, Ctx, replace(s, library=frozenset({"Tundra", "Badlands"})), Valuer(CAT, Params()))


def test_the_creature_is_cast_for_the_ritual_next_turn():
    name, d, ag = _play(ROWS["offering"])
    assert name == "Faerie Mastermind" and "sacrifice that pays for Necropotence" in d.rationale, d.rationale
    s = ag.csi_last.state
    assert bf_board.fodder(s, CAT)
    # no ritual that sacrifices, or a creature already there: nothing to do
    assert not bf_board.fodder(replace(s, hand=tuple(h for h in s.hand if h != "Culling the Weak")), CAT)
    assert not bf_board.fodder(replace(s, creatures=1), CAT)
