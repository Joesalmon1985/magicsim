"""An instant tutor to the top of the library in our own upkeep (csi/upkeep_tutor.py): the card it finds is drawn this turn."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import card_use, upkeep_tutor as U
from commander_lab.agents.csi.model import AState, Src
from commander_lab.agents.csi.planner import Params, Valuer
from tests.test_turbo import CAT

ISLAND, SWAMP = Src("Island", "U"), Src("Swamp", "B")
LIB = frozenset({"Thassa's Oracle", "Demonic Consultation", "Sol Ring", "Underworld Breach", "Brain Freeze", "Dark Ritual", "Island"})


def state(hand, sources, **kw):
    base = dict(hand=tuple(hand), sources=tuple(sources), library=LIB - set(hand), library_size=80, life=40, my_turn=True, main=False,
                sorcery=False, own_turn=4, battlefield=frozenset(x.name for x in sources))
    return AState(**{**base, **kw})


def look(hand, sources, name="Vampiric Tutor", **kw):
    return U.compare(Valuer(CAT, Params()), state(hand, sources, **kw), name, CAT)


def advise(hand, sources, step="UPKEEP", deck="bluefarm", my_turn=True, name="Vampiric Tutor", **kw):
    ctx = SimpleNamespace(kind="priority", view=SimpleNamespace(my_turn=my_turn, step=step, turn=4, hand=[SimpleNamespace(name=n) for n in hand],
                                                                me=SimpleNamespace(library_size=80)),
                          csi=SimpleNamespace(state=state(hand, sources, **kw)), csi_valuer=Valuer(CAT, Params()), catalogue=CAT,
                          choices=[{"id": "p1", "name": name, "action": "cast"}], memory=SimpleNamespace())

    def rec(action, score, why, **f):
        return SimpleNamespace(action=action, score=score, reason=why, level=f["csi_level"])
    return U.advise(SimpleNamespace(deck=deck, csi=SimpleNamespace(rec=rec)), ctx), ctx


@pytest.mark.parametrize("name,yes", [("Vampiric Tutor", True), ("Mystical Tutor", True), ("Enlightened Tutor", True), ("Worldly Tutor", True),
                                      ("Demonic Tutor", False), ("Lim-Dul's Vault", False), ("Brainstorm", False)])
def test_which_cards_it_is_for_is_read_from_their_text(name, yes):
    assert U.to_top((CAT.get(name) or {}).get("rules")) is yes


def test_a_card_that_wins_this_turn_with_the_mana_left_is_fetched_for():
    got, ctx = advise(["Vampiric Tutor", "Thassa's Oracle"], [SWAMP, ISLAND, ISLAND, SWAMP])
    assert [r.level for r in got] == [3] and got[0].score > 0 and "wins" in got[0].reason, got
    assert ctx.memory.__dict__["csi_tutor_for"]["Vampiric Tutor"][1] in got[0].reason          # and the search takes it


def test_the_win_in_hand_that_needs_the_mana_goes_first():
    got, _ = advise(["Vampiric Tutor", "Thassa's Oracle", "Demonic Consultation"], [SWAMP, ISLAND, ISLAND])
    assert [r.level for r in got] == [3] and got[0].score < 0 and "this turn's win" in got[0].reason, got


def test_it_speaks_only_in_our_own_upkeep_and_for_the_decks_the_model_knows():
    hand, mana = ["Vampiric Tutor", "Thassa's Oracle"], [SWAMP, ISLAND, ISLAND, SWAMP]
    assert advise(hand, mana, step="PRECOMBAT_MAIN")[0] == [] and advise(hand, mana, my_turn=False)[0] == [] and advise(hand, mana, deck="sisay")[0] == []
    assert advise(hand, mana, top=("Sol Ring",))[0] == []                       # a card on top of our library stays there
    assert advise(["Imperial Seal", "Thassa's Oracle"], mana, name="Imperial Seal")[0] == []        # a sorcery


def test_nothing_is_said_when_the_life_or_the_mana_is_not_there():
    assert look(["Vampiric Tutor"], [ISLAND]) is None
    assert look(["Vampiric Tutor"], [SWAMP], life=2) is None


def test_the_pilot_asks_it():
    assert card_use.upkeep_tutor is U


def waiting(name, stack=(), step="UPKEEP"):
    ctx = SimpleNamespace(kind="priority", view=SimpleNamespace(my_turn=True, step=step, me=SimpleNamespace(name="Me"), stack=list(stack)),
                          catalogue=CAT, choices=[{"id": "p1", "name": name, "action": "cast"}])
    return U.waits(SimpleNamespace(deck="sisay", csi=SimpleNamespace(rec=lambda a, s, why, **f: (s, why))), ctx)


def test_the_rest_waits_for_the_main_phase():
    ours, theirs = {"name": "Vampiric Tutor", "controller": "Me"}, {"name": "Thassa's Oracle", "controller": "You"}
    assert "after the draw" in waiting("Demonic Tutor", [ours])[0][1] and waiting("Demonic Tutor", step="PRECOMBAT_MAIN") == []
    assert "shuffle away" in waiting("Worldly Tutor", [ours])[0][1] and waiting("Worldly Tutor") == []
    assert waiting("Demonic Tutor", [theirs]) == [] and waiting("Brainstorm", [ours]) == []
