"""Opponent recognition (SCS-001 Agent F): threat grades and restriction advice. All scenarios are MOCKED."""

from __future__ import annotations

import pytest

from commander_lab.agents.generalist.core import Context, classify_request
from commander_lab.agents.generalist.view import build_view
from commander_lab.agents.staple import build_registry
from commander_lab.agents.staple.categories.opponent import restriction_advice
from commander_lab.agents.staple.framework import Registry
from commander_lab.agents.staple.reservations import book_of
from commander_lab.agents.staple.state import StapleState
from commander_lab.agents.staple.threat import (answer_worthy, opponent_win_imminent, priority_targets, threat_for,
                                               worst)
from tests.staple_fixtures import (CAT, agent, card, cast, creature, land, me_player, player, request, activate)

pytestmark = pytest.mark.skipif(not CAT.exists(), reason="catalogue not built")


def state(req, registry=None):
    a = agent()
    view = build_view(req, a.catalogue)
    view.stack = list(reversed(view.stack or []))   # as CompetitivePlayer.decide does
    ctx = Context(req=req, view=view, kind=classify_request(req), catalogue=a.catalogue, valuer=a.valuer,
                  profile=a.profile, config=a.config, memory=a.memory, seat_name=req.player_name)
    ctx.cedh = None  # type: ignore[attr-defined]
    return StapleState(ctx=ctx, registry=registry if registry is not None else Registry(),
                       book=book_of(a.memory), deck_cards=[])


def opp(bf=(), *, library=60, hand=3, graveyard=(), commanders=(), name="Opp1"):
    return player(name, battlefield=list(bf), library=library, hand_size=hand, graveyard=list(graveyard),
                  commanders=list(commanders))


def pod(o1, *, me=None, choices=(), stack=None, active=None, **kw):
    others = [player("Opp2", hand_size=3), player("Opp3", hand_size=3)]
    return request(me=me or me_player([card("Island", id="hI")]), opps=[o1] + others, choices=list(choices),
                   stack=stack, active=active, **kw)


def perm(name, **kw):
    return creature(name, 2, 2, **kw) if kw.pop("creature", False) else card(name, **kw)


def threats(req, registry=None):
    return state(req, registry).threats


def lvl(req, name, registry=None):
    t = threat_for(state(req, registry), name)
    return t.level if t else None


# ---- thassa's oracle -----------------------------------------------------------------------------------------------

def test_oracle_on_stack_with_empty_library_is_remove_now():
    req = pod(opp(library=0), stack=[{"name": "Thassa's Oracle", "controller": "Opp1", "id": "s1"}])
    assert lvl(req, "Thassa's Oracle") == "remove_now"
    assert opponent_win_imminent(state(req)).card == "Thassa's Oracle"


def test_oracle_into_a_big_library_is_imminent_at_most():
    req = pod(opp(library=50), stack=[{"name": "Thassa's Oracle", "controller": "Opp1", "id": "s1"}])
    assert lvl(req, "Thassa's Oracle") == "imminent"
    assert opponent_win_imminent(state(req)) is None


def test_oracle_with_visible_consultation_is_remove_now():
    req = pod(opp(library=50), stack=[{"name": "Thassa's Oracle", "controller": "Opp1", "id": "s1"},
                                      {"name": "Demonic Consultation", "controller": "Opp1", "id": "s2"}])
    assert lvl(req, "Thassa's Oracle") == "remove_now"


def test_oracle_on_the_battlefield_is_only_powerful():
    req = pod(opp([card("Thassa's Oracle", id="o1")], library=0))
    assert lvl(req, "Thassa's Oracle") == "powerful"


# ---- underworld breach -----------------------------------------------------------------------------------------------

def test_breach_alone_is_powerful_but_with_led_is_imminent():
    alone = pod(opp([card("Underworld Breach", id="b1")]))
    assert lvl(alone, "Underworld Breach") == "powerful"
    led = pod(opp([card("Underworld Breach", id="b1"), card("Lion's Eye Diamond", id="l1")]))
    assert lvl(led, "Underworld Breach") == "imminent"


def test_breach_with_big_graveyard_and_mana_is_imminent():
    gy = [card("Island", id=f"g{i}") for i in range(9)]
    bf = [card("Underworld Breach", id="b1")] + [land("Island", id=f"i{i}") for i in range(4)]
    assert lvl(pod(opp(bf, graveyard=gy)), "Underworld Breach") == "imminent"


def test_breach_led_and_brain_freeze_visible_is_remove_now():
    req = pod(opp([card("Underworld Breach", id="b1"), card("Lion's Eye Diamond", id="l1")],
                  graveyard=[card("Brain Freeze", id="g1")]))
    assert lvl(req, "Underworld Breach") == "remove_now"


# ---- restricting cards ----------------------------------------------------------------------------------------------

def test_opposition_agent_restricts_search_and_is_useful_when_we_hold_a_tutor():
    me = me_player([card("Gamble", id="hG")])
    req = pod(opp([creature("Opposition Agent", 3, 2, id="a1")]), me=me)
    t = threat_for(state(req), "Opposition Agent")
    assert t.level == "useful" and "search" in t.restricts
    quiet = pod(opp([creature("Opposition Agent", 3, 2, id="a1")]))
    assert threat_for(state(quiet), "Opposition Agent").level == "powerful"


def test_bowmasters_drannith_restrictions_recorded():
    req = pod(opp([creature("Orcish Bowmasters", 1, 1, id="b1"), creature("Drannith Magistrate", 1, 3, id="d1")]))
    s = state(req)
    assert "extra_draw" in threat_for(s, "Orcish Bowmasters").restricts
    d = threat_for(s, "Drannith Magistrate")
    assert "commander" in d.restricts and d.level == "useful"      # our commander sits in the command zone


def test_drannith_is_only_powerful_when_our_commander_is_in_play():
    me = me_player([card("Island", id="hI")], extra=[creature("Tymna the Weaver", 2, 2, id="m1"),
                                                     creature("Kraum, Ludevic's Opus", 2, 2, id="m2")])
    req = pod(opp([creature("Drannith Magistrate", 1, 3, id="d1")]), me=me)
    assert lvl(req, "Drannith Magistrate") == "powerful"


# ---- grand abolisher -----------------------------------------------------------------------------------------------------

def test_abolisher_is_imminent_on_their_turn_with_cards_and_mana():
    bf = [creature("Grand Abolisher", 2, 2, id="g1")] + [land("Plains", id=f"p{i}") for i in range(6)]
    req = pod(opp(bf, hand=5), active="Opp1")
    assert lvl(req, "Grand Abolisher") == "imminent"


def test_abolisher_on_our_turn_is_not_urgent():
    bf = [creature("Grand Abolisher", 2, 2, id="g1")] + [land("Plains", id=f"p{i}") for i in range(6)]
    assert lvl(pod(opp(bf, hand=5)), "Grand Abolisher") == "powerful"


def test_abolisher_with_near_complete_visible_combo_is_imminent():
    bf = [creature("Grand Abolisher", 2, 2, id="g1"), card("Basalt Monolith", id="m1")]
    req = pod(opp(bf, hand=1, commanders=["Kinnan, Bonder Prodigy"]), active="Opp1")
    assert lvl(req, "Grand Abolisher") == "imminent"


# ---- basalt monolith -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("partner", ["Rings of Brighthearth", "Forsaken Monument", "Power Artifact"])
def test_basalt_with_visible_multiplier_is_remove_now(partner):
    req = pod(opp([card("Basalt Monolith", id="m1"), card(partner, id="m2")]))
    assert lvl(req, "Basalt Monolith") == "remove_now"
    assert lvl(req, partner) == "remove_now"


def test_basalt_with_kinnan_in_the_command_zone_is_imminent_not_assembled():
    req = pod(opp([card("Basalt Monolith", id="m1")], commanders=["Kinnan, Bonder Prodigy"]))
    assert lvl(req, "Basalt Monolith") == "imminent"


def test_basalt_alone_is_powerful_and_hidden_partners_are_not_assumed():
    req = pod(opp([card("Basalt Monolith", id="m1")], hand=7))
    assert lvl(req, "Basalt Monolith") == "powerful"


# ---- do not answer every Game Changer ---------------------------------------------------------------------------------------

def test_rhystic_study_is_powerful_not_remove_now():
    req = pod(opp([card("Rhystic Study", id="r1")], hand=1))
    for reg in (Registry(), build_registry()):
        t = threat_for(state(req, reg), "Rhystic Study")
        assert t.level in ("powerful", "useful") and t.level != "remove_now"
        assert "cast" in t.restricts
    assert opponent_win_imminent(state(req)) is None
    assert not answer_worthy(threat_for(state(req), "Rhystic Study"))


def test_priority_targets_sorted_and_filtered():
    req = pod(opp([card("Basalt Monolith", id="m1"), card("Power Artifact", id="m2"), card("Rhystic Study", id="r1")]))
    s = state(req)
    order = [t.card for t in priority_targets(s)]
    assert order.index("Rhystic Study") > order.index("Basalt Monolith")
    assert all(t.level != "powerful" for t in priority_targets(s, "useful"))
    assert worst(s).level == "remove_now"


def test_collector_ouphe_matters_more_when_we_run_artifact_mana():
    ouphe = creature("Collector Ouphe", 1, 1, id="c1")
    plain = pod(opp([ouphe]))
    assert lvl(plain, "Collector Ouphe") == "powerful"
    ours = me_player([card("Island", id="hI")], extra=[card("Sol Ring", id="sr")])
    assert lvl(pod(opp([ouphe]), me=ours), "Collector Ouphe") == "useful"


# ---- restriction advice -----------------------------------------------------------------------------------------------------

def advice(req, name, cid, *, registry=None, choice=None):
    s = state(req, registry)
    c = choice or cast(name, cid)
    return restriction_advice(s, c, [t for t in s.threats if t.restricts])


def test_tutor_into_opposition_agent_is_penalised():
    me = me_player([card("Demonic Tutor", id="hT")])
    req = pod(opp([creature("Opposition Agent", 3, 2, id="a1")]), me=me, choices=[cast("Demonic Tutor", "hT")])
    a = advice(req, "Demonic Tutor", "hT")
    assert a and a[0].score <= -6 and a[0].band == "card"
    assert a[0].features["restricted_by"] == "Opposition Agent" and a[0].features["controller"] == "Opp1"
    # a non-tutor is untouched
    me2 = me_player([card("Sol Ring", id="hS")])
    req2 = pod(opp([creature("Opposition Agent", 3, 2, id="a1")]), me=me2)
    assert advice(req2, "Sol Ring", "hS") == []


def test_extra_draw_penalised_and_wheel_worse_under_bowmasters():
    bow = opp([creature("Orcish Bowmasters", 1, 1, id="b1")])
    me = me_player([card("Wheel of Fortune", id="hW"), card("Ambition's Cost", id="hB")])
    req = pod(bow, me=me)
    wheel = advice(req, "Wheel of Fortune", "hW")[0]
    brain = advice(req, "Ambition's Cost", "hB")[0]
    assert wheel.score < brain.score < 0 and wheel.score <= -9


def test_notion_thief_is_a_stronger_avoid_than_narset_for_the_same_draw():
    me = me_player([card("Ambition's Cost", id="hN")])
    thief = advice(pod(opp([creature("Notion Thief", 3, 2, id="t1")]), me=me), "Ambition's Cost", "hN")[0]
    narset = advice(pod(opp([card("Narset, Parter of Veils", id="n1")]), me=me), "Ambition's Cost", "hN")[0]
    assert thief.score < narset.score < 0


def test_removal_is_valued_higher_against_drannith_when_our_commander_waits():
    me = me_player([card("Swords to Plowshares", id="hS")], lands=("Plains", "Island", "Swamp"))
    req = pod(opp([creature("Drannith Magistrate", 1, 3, id="d1")]), me=me)
    a = advice(req, "Swords to Plowshares", "hS")
    assert a and a[0].score > 0 and a[0].features["restriction"] == "commander"


def test_tax_penalises_cheap_spell_we_cannot_pay_but_not_with_spare_mana():
    me_tight = me_player([card("Mental Misstep", id="hM")], lands=("Island",))
    req = pod(opp([card("Rhystic Study", id="r1")]), me=me_tight)
    tight = advice(req, "Mental Misstep", "hM")
    assert tight and tight[0].score < 0 and tight[0].features["restriction"] == "cast"
    me_rich = me_player([card("Mental Misstep", id="hM")])
    rich = advice(pod(opp([card("Rhystic Study", id="r1")]), me=me_rich), "Mental Misstep", "hM")
    assert rich and rich[0].score > 0


def test_artifact_mana_into_collector_ouphe_is_penalised():
    me = me_player([card("Mana Vault", id="hV")])
    a = advice(pod(opp([creature("Collector Ouphe", 1, 1, id="c1")]), me=me), "Mana Vault", "hV")
    assert a and a[0].score <= -4 and a[0].features["restriction"] == "artifact_mana"


def test_graveyard_hate_makes_breach_risky():
    me = me_player([card("Underworld Breach", id="hB")])
    a = advice(pod(opp([card("Rest in Peace", id="r1")]), me=me), "Underworld Breach", "hB")
    assert a and a[0].score < 0 and a[0].features["restriction"] == "graveyard"


def test_second_spell_into_lotho_penalised_only_after_a_first_spell():
    me = me_player([card("Ambition's Cost", id="hB")])
    req = pod(opp([creature("Lotho, Corrupt Shirriff", 2, 1, id="l1")]), me=me)
    assert advice(req, "Ambition's Cost", "hB") == []
    req2 = pod(opp([creature("Lotho, Corrupt Shirriff", 2, 1, id="l1")]), me=me,
               stack=[{"name": "Sol Ring", "controller": "Me", "id": "s9"}])
    a = advice(req2, "Ambition's Cost", "hB")
    assert a and a[0].features["restriction"] == "second_spell" and a[0].score < 0


def test_every_advice_names_card_and_controller():
    me = me_player([card("Demonic Tutor", id="hT")])
    req = pod(opp([creature("Opposition Agent", 3, 2, id="a1")]), me=me)
    for a in advice(req, "Demonic Tutor", "hT"):
        assert a.features["restricted_by"] and a.features["controller"] and a.band == "card"


def test_hook_grade_is_kept_and_restricts_are_completed():
    class Hooked(CardAdviserStub := __import__("commander_lab.agents.staple.framework", fromlist=["CardAdviser"]).CardAdviser):
        id = "stub"
        category = "test"

        def threat(self, s, controller, zone):
            from commander_lab.agents.staple.framework import Threat
            return Threat(self.card, controller, "useful", 5.0, "stub grade")

    reg = Registry()
    reg.add(Hooked("Opposition Agent"), kind="bespoke", summary="test")
    req = pod(opp([creature("Opposition Agent", 3, 2, id="a1")]))
    t = threat_for(state(req, reg), "Opposition Agent")
    assert t.reason == "stub grade" and "search" in t.restricts
