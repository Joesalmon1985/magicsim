"""SCS-001 combo-category tests (Agent E): Oracle and partners, the Breach loop, Final Fortune, Kitten, Mockingbird,
Seedborn Muse, Valley Floodcaller and the reusable helper classes. All scenarios are MOCKED."""

from __future__ import annotations

import pytest

from commander_lab.agents.staple import build_registry
from commander_lab.agents.staple.categories import combo as cb
from tests.staple_fixtures import (CAT, activate, agent, card, cast, creature, decide, land, me_player, opps, player,
                                   request, score_for, staple_recs, target_choice)

pytestmark = pytest.mark.skipif(not CAT.exists(), reason="catalogue not built")

ORACLE_TXT = "When this creature enters, look at the top X cards of your library"


def opp_list(lib: int = 12, battlefield=(), graveyard=()):
    return [player("Opp1", library=lib, battlefield=list(battlefield), graveyard=list(graveyard)),
            player("Opp2", library=lib), player("Opp3", library=lib)]


def trigger(name="Thassa's Oracle"):
    return {"name": name, "id": "s1", "controller": "Me", "ability_text": ORACLE_TXT}


def breach_scene(hand_extra=(), gy=None, lands=("Volcanic Island", "Island", "Underground Sea", "Swamp"),
                 library=60, lib=12, opp_bf=(), extra=(), with_breach_bf=False, deck="bluefarm", extras_in_deck=()):
    gy = gy if gy is not None else [card(n) for n in ("Ponder", "Brainstorm", "Opt", "Preordain", "Mystical Tutor", "Gitaxian Probe")]
    hand = [card("Lion's Eye Diamond", id="pL"), card("Brain Freeze", id="pB")] + list(hand_extra)
    ex = list(extra)
    if with_breach_bf:
        ex.append(card("Underworld Breach", id="bB"))
    else:
        hand.append(card("Underworld Breach", id="pU"))
    me = me_player(hand, lands=lands, graveyard=gy, extra=ex, library=library, deck=deck)
    choices = [cast("Lion's Eye Diamond", "pL"), cast("Brain Freeze", "pB")]
    if not with_breach_bf:
        choices.append(cast("Underworld Breach", "pU"))
    return me, opp_list(lib, opp_bf), choices


# ---- registry ------------------------------------------------------------------------------------------------------

def test_every_assigned_card_has_an_explicit_adviser():
    reg = build_registry()
    for n in ("Thassa's Oracle", "Demonic Consultation", "Tainted Pact", "Underworld Breach", "Lion's Eye Diamond",
              "Brain Freeze", "Displacer Kitten", "Final Fortune", "Mockingbird", "Seedborn Muse", "Valley Floodcaller"):
        r = reg.registration(n)
        assert r is not None and r.summary, n


# ---- Thassa's Oracle + Demonic Consultation / Tainted Pact -----------------------------------------------------------

def test_oracle_wins_when_library_is_within_devotion():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO")]
    req = request(me=me_player(hand, library=2), opps=opps(), choices=[cast("Thassa's Oracle", "pO")])
    assert score_for(staple_recs(a, req), "pO") >= 100


def test_oracle_is_held_without_a_partner_in_hand():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO")]
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Thassa's Oracle", "pO")])
    assert score_for(staple_recs(a, req), "pO") <= -60


def test_oracle_plus_consultation_planner_line_is_cast_by_the_full_agent():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO"), card("Demonic Consultation", id="pD")]
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Thassa's Oracle", "pO"), cast("Demonic Consultation", "pD")])
    d = decide(a, req)
    assert d.params.get("choice") == "pO", "Oracle first; the partner answers its trigger"


def test_oracle_plus_consultation_unfamiliar_deck_scs_plays_the_line():
    a = agent("kinnan", extra_cards=["Thassa's Oracle", "Demonic Consultation"])
    hand = [card("Thassa's Oracle", id="pO"), card("Demonic Consultation", id="pD")]
    req = request(me=me_player(hand, deck="kinnan"), opps=opps(),
                  choices=[cast("Thassa's Oracle", "pO"), cast("Demonic Consultation", "pD")])
    recs = staple_recs(a, req)
    assert score_for(recs, "pO") >= 90          # the line itself
    assert score_for(recs, "pD") <= -30         # the partner waits for the trigger


def test_oracle_waits_when_opponents_hold_open_mana_and_we_have_no_protection():
    a = agent("kinnan", extra_cards=["Thassa's Oracle", "Demonic Consultation"])
    hand = [card("Thassa's Oracle", id="pO"), card("Demonic Consultation", id="pD")]
    open_lands = [land("Island") for _ in range(5)]
    req = request(me=me_player(hand, deck="kinnan"), opps=[player("Opp1", battlefield=open_lands, hand_size=5),
                                                            player("Opp2"), player("Opp3")],
                  choices=[cast("Thassa's Oracle", "pO")])
    assert score_for(staple_recs(a, req), "pO") < 10


def test_oracle_line_insufficient_mana_is_not_started():
    a = agent("kinnan", extra_cards=["Thassa's Oracle", "Demonic Consultation"])
    hand = [card("Thassa's Oracle", id="pO"), card("Demonic Consultation", id="pD")]
    req = request(me=me_player(hand, lands=("Island", "Island"), deck="kinnan"), opps=opps(),
                  choices=[cast("Thassa's Oracle", "pO")])
    assert score_for(staple_recs(a, req), "pO") < 0


def test_consultation_in_response_to_oracle_trigger_is_the_win():
    a = agent("bluefarm")
    hand = [card("Demonic Consultation", id="pD")]
    req = request(me=me_player(hand, extra=[creature("Thassa's Oracle", 1, 3, id="bO")]), opps=opps(),
                  choices=[cast("Demonic Consultation", "pD")], stack=[trigger()])
    recs = staple_recs(a, req)
    assert score_for(recs, "pD") >= 100


def test_consultation_waits_for_the_trigger_when_the_oracle_spell_is_still_on_the_stack():
    a = agent("bluefarm")
    hand = [card("Demonic Consultation", id="pD")]
    spell = {"name": "Thassa's Oracle", "id": "s2", "controller": "Me"}
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Demonic Consultation", "pD")], stack=[spell])
    assert score_for(staple_recs(a, req), "pD") < 0


def test_consultation_is_never_card_selection_or_a_board_wipe():
    a = agent("bluefarm")
    hand = [card("Demonic Consultation", id="pD")]
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Demonic Consultation", "pD")])
    assert score_for(staple_recs(a, req), "pD") <= -60
    d = decide(a, req)
    assert d.params != {"choice": "pD"}


def test_consultation_held_while_oracle_is_in_hand_for_the_line():
    a = agent("bluefarm")
    hand = [card("Demonic Consultation", id="pD"), card("Thassa's Oracle", id="pO")]
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Demonic Consultation", "pD")])
    assert -60 < score_for(staple_recs(a, req), "pD") <= -25


def test_consultation_late_tutor_for_a_single_missing_piece_is_rare_and_gated():
    reg = build_registry()
    adv = reg.get("Demonic Consultation")
    a = agent("bluefarm")
    hand = [card("Demonic Consultation", id="pD")]
    early = request(me=me_player(hand, library=80), opps=opps(), choices=[cast("Demonic Consultation", "pD")], turn=2)
    assert score_for(staple_recs(a, early), "pD") <= -60
    from types import SimpleNamespace as NS
    late = request(me=me_player(hand, library=40), opps=opps(), choices=[cast("Demonic Consultation", "pD")], turn=15)
    s = make_state(a, late)
    best = NS(missing=["Thassa's Oracle"], in_library=["Thassa's Oracle"], line=NS(id="oracle_demo"))
    s.ctx.cedh = NS(best=best, statuses=[], protection_in_hand=[])
    assert adv._tutor_piece(s) == "Thassa's Oracle"
    assert adv.cast(s, cast("Demonic Consultation", "pD"))[0].score > 0
    s.ctx.cedh = NS(best=NS(missing=["A", "B"], in_library=["A", "B"], line=NS(id="x")), statuses=[], protection_in_hand=[])
    assert adv._tutor_piece(s) is None
    thin = make_state(a, request(me=me_player(hand, library=12), opps=opps(), choices=[], turn=15))
    thin.ctx.cedh = NS(best=best, statuses=[], protection_in_hand=[])
    assert adv._tutor_piece(thin) is None, "too few library cards to spend"


def test_consultation_names_a_card_not_in_our_library_via_choices():
    a = agent("bluefarm")
    hand = [card("Demonic Consultation", id="pD"), card("Thassa's Oracle", id="pO")]
    choices = [{"id": "n1", "index": 0, "description": "Brainstorm"}, {"id": "n2", "index": 1,
                                                                    "description": "Kraum, Ludevic's Opus"},
               {"id": "n3", "index": 2, "description": "Tymna the Weaver"}]
    stack = [{"name": "Demonic Consultation", "id": "s3", "controller": "Me"}]
    req = request(me=me_player(hand), opps=opps(), choices=choices, stack=stack,
                  message="Choose a card name (source: Demonic Consultation)", response_type="index",
                  action_type="GAME_CHOOSE_CHOICE")
    recs = [r for r in staple_recs(a, req)]
    best = max(recs, key=lambda r: r.score)
    assert best.action == {"choice": "n2"} or best.action == {"choice": "n3"}   # a commander, never a library card
    assert not any(r.action == {"choice": "n1"} for r in recs)


def test_consultation_names_by_text_when_the_prompt_has_no_choices():
    reg = build_registry()
    adv = reg.get("Demonic Consultation")
    a = agent("bluefarm")
    hand = [card("Demonic Consultation", id="pD")]
    stack = [trigger(), {"name": "Demonic Consultation", "id": "s3", "controller": "Me"}]
    req = request(me=me_player(hand, extra=[creature("Thassa's Oracle", 1, 3)]), opps=opps(), choices=[], stack=stack,
                  message="Choose a card name (source: Demonic Consultation)", response_type="text",
                  action_type="GAME_CHOOSE_CHOICE")
    recs = staple_recs(a, req)
    assert recs and recs[0].action.get("text") in ("Kraum, Ludevic's Opus", "Tymna the Weaver", "Thassa's Oracle")


def test_pact_wins_in_response_and_declines_every_card():
    a = agent("bluefarm")
    hand = [card("Tainted Pact", id="pP")]
    req = request(me=me_player(hand, extra=[creature("Thassa's Oracle", 1, 3)]), opps=opps(),
                  choices=[cast("Tainted Pact", "pP")], stack=[trigger()])
    assert score_for(staple_recs(a, req), "pP") >= 100
    ask = request(me=me_player([]), opps=opps(), choices=[], response_type="boolean", action_type="GAME_ASK",
                  message="Put Brainstorm into your hand? (source: Tainted Pact)",
                  stack=[trigger(), {"name": "Tainted Pact", "id": "s4", "controller": "Me"}])
    recs = staple_recs(a, ask)
    assert recs and max(recs, key=lambda r: r.score).action == {"choice": "no"}


def test_pact_with_basics_in_the_library_never_empties_it():
    a = agent("kinnan", extra_cards=["Thassa's Oracle", "Tainted Pact"])
    hand = [card("Tainted Pact", id="pP")]
    req = request(me=me_player(hand, deck="kinnan", extra=[creature("Thassa's Oracle", 1, 3)]), opps=opps(),
                  choices=[cast("Tainted Pact", "pP")], stack=[trigger()])
    assert score_for(staple_recs(a, req), "pP") <= -60


def test_oracle_is_released_when_both_partners_are_gone():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO")]
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Thassa's Oracle", "pO")])
    staple_recs(a, req)
    gy = [card("Demonic Consultation"), card("Tainted Pact")]
    req2 = request(me=me_player(hand, graveyard=gy), opps=opps(), choices=[cast("Thassa's Oracle", "pO")], turn=13)
    assert score_for(staple_recs(a, req2), "pO") > -60


def test_oracle_threat_on_the_opposing_stack():
    a = agent("bluefarm")
    spell = {"name": "Thassa's Oracle", "id": "o1", "controller": "Opp1"}
    req = request(me=me_player([]), opps=opp_list(2), choices=[], stack=[spell])
    from commander_lab.agents.generalist.core import Context, classify_request
    from commander_lab.agents.generalist.view import build_view
    from commander_lab.agents.staple.state import StapleState
    view = build_view(req, a.catalogue)
    view.stack = list(reversed(view.stack or []))   # as CompetitivePlayer.decide does
    ctx = Context(req=req, view=view, kind=classify_request(req), catalogue=a.catalogue, valuer=a.valuer,
                  profile=a.profile, config=a.config, memory=a.memory, seat_name=req.player_name)
    t = build_registry().get("Thassa's Oracle").threat(StapleState(ctx=ctx, registry=build_registry(), book=None), "Opp1", "opp_stack")
    assert t.level == "remove_now"


# ---- Underworld Breach + Lion's Eye Diamond -------------------------------------------------------------------------

# the LED loop's own logic, for a bridge that can activate Lion's Eye Diamond at priority (this one cannot: see
# breach_eval's led_activation note)
LED_ON = {"led_activation": 1.0}


def test_breach_loop_complete_is_deployed_and_the_pieces_follow():
    a = agent("bluefarm", params=LED_ON)
    me, ops, choices = breach_scene()
    recs = staple_recs(a, request(me=me, opps=ops, choices=choices))
    assert score_for(recs, "pU") >= 30
    assert score_for(recs, "pL") > 0
    assert score_for(recs, "pB") < 0      # Brain Freeze waits until Breach is online (it then escapes from the graveyard)


def test_breach_incomplete_without_lion_s_eye_diamond_is_held():
    a = agent("bluefarm")
    me = me_player([card("Underworld Breach", id="pU"), card("Brain Freeze", id="pB")],
                   lands=("Volcanic Island", "Island", "Underground Sea", "Swamp"),
                   graveyard=[card(n) for n in ("Ponder", "Opt", "Preordain", "Brainstorm")])
    recs = staple_recs(a, request(me=me, opps=opp_list(12), choices=[cast("Underworld Breach", "pU"),
                                                                     cast("Brain Freeze", "pB")]))
    assert score_for(recs, "pU") <= -12
    assert score_for(recs, "pB") < 0


def test_breach_insufficient_mana_is_held():
    a = agent("bluefarm")
    me, ops, choices = breach_scene(lands=("Volcanic Island",))
    recs = staple_recs(a, request(me=me, opps=ops, choices=choices))
    assert score_for(recs, "pU") <= -12


def test_breach_wrong_colours_is_held():
    a = agent("bluefarm", params=LED_ON)
    me, ops, choices = breach_scene(lands=("Island", "Swamp", "Underground Sea", "Island"))
    recs = staple_recs(a, request(me=me, opps=ops, choices=choices))
    assert score_for(recs, "pU") <= -12
    s = make_state(a, request(me=me, opps=ops, choices=choices))
    assert cb.breach_eval(s).status == "wrong_colours"


def test_breach_insufficient_fuel_is_held_and_lion_s_eye_never_cracked():
    a = agent("bluefarm")
    me, ops, choices = breach_scene(gy=[card("Ponder")])
    assert score_for(staple_recs(a, request(me=me, opps=ops, choices=choices)), "pU") <= -12
    me2 = me_player([card("Brain Freeze", id="pB")], extra=[card("Underworld Breach", id="bB"),
                                                           card("Lion's Eye Diamond", id="bL")],
                    graveyard=[card("Ponder")], lands=("Volcanic Island", "Island"))
    req = request(me=me2, opps=opp_list(12), choices=[activate("Lion's Eye Diamond", "bL", ["Discard your hand, Sacrifice"])])
    assert score_for(staple_recs(a, req), "bL") <= -30


def test_breach_disrupted_by_visible_graveyard_hate():
    a = agent("bluefarm", params=LED_ON)
    me, ops, choices = breach_scene(opp_bf=[card("Rest in Peace", id="r1")])
    recs = staple_recs(a, request(me=me, opps=ops, choices=choices))
    assert score_for(recs, "pU") <= -30


def test_breach_active_hate_without_protection_waits_with_protection_goes():
    a = agent("bluefarm", params=LED_ON)
    me, ops, choices = breach_scene(opp_bf=[card("Relic of Progenitus", id="r2")])
    assert score_for(staple_recs(a, request(me=me, opps=ops, choices=choices)), "pU") < 0
    me2, ops2, ch2 = breach_scene(opp_bf=[card("Relic of Progenitus", id="r3")], hand_extra=[card("Force of Will", id="pF")])
    assert score_for(staple_recs(a, request(me=me2, opps=ops2, choices=ch2)), "pU") >= 30


def test_breach_recovery_after_disruption_is_removed():
    a = agent("bluefarm", params=LED_ON)
    me, ops, choices = breach_scene(opp_bf=[card("Rest in Peace", id="r1")])
    assert score_for(staple_recs(a, request(me=me, opps=ops, choices=choices)), "pU") <= -30
    me2, ops2, ch2 = breach_scene()
    assert score_for(staple_recs(a, request(me=me2, opps=ops2, choices=ch2, turn=11)), "pU") >= 30


def test_led_is_cracked_inside_the_loop_and_held_otherwise():
    a = agent("bluefarm", params=LED_ON)
    me, ops, _ = breach_scene(with_breach_bf=True)
    me["battlefield"].append(card("Lion's Eye Diamond", id="bL"))
    me["hand"] = [h for h in me["hand"] if h["name"] != "Lion's Eye Diamond"]
    req = request(me=me, opps=ops, choices=[activate("Lion's Eye Diamond", "bL", ["Discard your hand, Sacrifice"]),
                                            cast("Brain Freeze", "pB")])
    assert score_for(staple_recs(a, req), "bL") >= 30
    lone = me_player([card("Brainstorm", id="pX"), card("Ponder", id="pY")], extra=[card("Lion's Eye Diamond", id="bL")])
    req2 = request(me=lone, opps=opp_list(), choices=[activate("Lion's Eye Diamond", "bL", ["Discard your hand, Sacrifice"])])
    assert score_for(staple_recs(a, req2), "bL") <= -30


def test_led_never_discards_oracle_and_partner():
    a = agent("bluefarm")
    me, ops, _ = breach_scene(with_breach_bf=True, hand_extra=[card("Thassa's Oracle", id="pO"),
                                                              card("Demonic Consultation", id="pD")])
    me["battlefield"].append(card("Lion's Eye Diamond", id="bL"))
    me["hand"] = [h for h in me["hand"] if h["name"] != "Lion's Eye Diamond"]
    req = request(me=me, opps=ops, choices=[activate("Lion's Eye Diamond", "bL", ["Discard your hand, Sacrifice"])])
    assert score_for(staple_recs(a, req), "bL") <= -60


def test_led_last_resort_with_an_empty_hand_and_a_commander_to_cast():
    a = agent("bluefarm")
    me = me_player([], lands=("Island", "Island"), extra=[card("Lion's Eye Diamond", id="bL")])
    req = request(me=me, opps=opp_list(), choices=[activate("Lion's Eye Diamond", "bL", ["Discard your hand, Sacrifice"])])
    assert score_for(staple_recs(a, req), "bL") > -30


def test_breach_fuel_prompt_exiles_the_least_needed_cards():
    a = agent("bluefarm")
    gy = [card("Brain Freeze", id="g1"), card("Island", id="g2"), card("Ponder", id="g3"), card("Wheel of Fortune", id="g4"),
          card("Rakdos Charm", id="g5")]
    me = me_player([], extra=[card("Underworld Breach", id="bB")], graveyard=gy)
    choices = [target_choice(c["name"], c["id"]) for c in gy]
    req = request(me=me, opps=opp_list(), choices=choices, response_type="index", action_type="GAME_TARGET",
                  message="Exile three other cards from your graveyard (source: Brain Freeze)",
                  stack=[{"name": "Brain Freeze", "id": "s5", "controller": "Me"}])
    recs = staple_recs(a, req)
    by = {r.action["choice"]: r.score for r in recs}
    assert by["g2"] > by["g3"] > by["g1"] and by["g4"] < 0 and by["g1"] < 0


def test_brain_freeze_finishes_when_storm_covers_every_library():
    a = agent("bluefarm")
    a.memory.cast_attempts.update({(9, f"c{i}", "Spell"): 1 for i in range(13)})
    hand = [card("Brain Freeze", id="pB")]
    req = request(me=me_player(hand), opps=opp_list(12), choices=[cast("Brain Freeze", "pB")])
    assert score_for(staple_recs(a, req), "pB") >= 100


def test_brain_freeze_is_held_at_low_storm_and_targets_the_smallest_library():
    a = agent("bluefarm")
    hand = [card("Brain Freeze", id="pB")]
    req = request(me=me_player(hand), opps=opp_list(40), choices=[cast("Brain Freeze", "pB")])
    assert score_for(staple_recs(a, req), "pB") < 0
    ops = [player("Opp1", library=40), player("Opp2", library=9), player("Opp3", library=30)]
    me = me_player([], library=60)
    choices = [{"name": "Me", "id": "t0", "index": 0}, {"name": "Opp1", "id": "t1", "index": 1},
               {"name": "Opp2", "id": "t2", "index": 2}, {"name": "Opp3", "id": "t3", "index": 3}]
    req2 = request(me=me, opps=ops, choices=choices, response_type="index", action_type="GAME_TARGET",
                   message="Target player (source: Brain Freeze)",
                   stack=[{"name": "Brain Freeze", "id": "s6", "controller": "Me"}])
    best = max(staple_recs(a, req2), key=lambda r: r.score)
    assert best.action == {"choice": "t2"}


# ---- Final Fortune ---------------------------------------------------------------------------------------------------

def test_final_fortune_is_never_cast_without_a_visible_win():
    a = agent("bluefarm")
    hand = [card("Final Fortune", id="pF")]
    req = request(me=me_player(hand, lands=("Volcanic Island", "Mountain", "Mountain")), opps=opps(),
                  choices=[cast("Final Fortune", "pF")])
    assert score_for(staple_recs(a, req), "pF") <= -60
    assert decide(a, req).params != {"choice": "pF"}


def make_state(a, req):
    from commander_lab.agents.generalist.core import Context, classify_request
    from commander_lab.agents.generalist.view import build_view
    from commander_lab.agents.staple.reservations import ReservationBook
    from commander_lab.agents.staple.state import StapleState
    view = build_view(req, a.catalogue)
    view.stack = list(reversed(view.stack or []))   # as CompetitivePlayer.decide does
    ctx = Context(req=req, view=view, kind=classify_request(req), catalogue=a.catalogue, valuer=a.valuer,
                  profile=a.profile, config=a.config, memory=a.memory, seat_name=req.player_name)
    try:
        ctx.cedh = a._cedh_state(view)
    except Exception:  # noqa: BLE001
        ctx.cedh = None
    return StapleState(ctx=ctx, registry=build_registry(), book=ReservationBook(), deck_cards=list(a.deck_cards))


def test_final_fortune_cast_only_when_the_extra_turn_wins():
    from types import SimpleNamespace as NS
    a = agent("bluefarm")
    hand = [card("Final Fortune", id="pF")]
    req = request(me=me_player(hand, lands=("Volcanic Island", "Mountain", "Mountain", "Mountain", "Mountain")),
                  opps=opps(), choices=[cast("Final Fortune", "pF")])
    s = make_state(a, req)
    adv = build_registry().get("Final Fortune")
    line = NS(id="demo_line", executable=True)
    s.ctx.cedh.statuses = [NS(line=line, missing=[], mana_ok=False, stage="develop", mana_needed="{2}{U}")]
    adv_out = adv.cast(s, cast("Final Fortune", "pF"))
    assert adv_out[0].score > 0 and "demo_line" in adv_out[0].combos
    s.ctx.cedh.statuses = [NS(line=line, missing=["X"], mana_ok=False, stage="develop", mana_needed="{2}{U}")]
    assert adv.cast(s, cast("Final Fortune", "pF"))[0].score <= -60


# ---- Mockingbird -----------------------------------------------------------------------------------------------------

def test_mockingbird_copies_the_best_creature_with_exact_x():
    a = agent("rogthras")
    big = creature("Eternal Witness", 2, 1, id="c1", rules=["When this creature enters, you may return target card from your graveyard to your hand."])
    me = me_player([card("Mockingbird", id="pM")], extra=[creature("Birds of Paradise", 0, 1, id="c0")], deck="rogthras",
                   lands=("Island", "Island", "Island", "Island"))
    ops = [player("Opp1", battlefield=[big]), player("Opp2"), player("Opp3")]
    req = request(me=me, opps=ops, choices=[cast("Mockingbird", "pM")])
    recs = staple_recs(a, req)
    assert score_for(recs, "pM") > 0
    ask = request(me=me, opps=ops, choices=[], response_type="amount", min=0, max=5,
                  message="Announce the value for {X} (source: Mockingbird)", action_type="GAME_ASK_NUMBER",
                  stack=[{"name": "Mockingbird", "id": "s7", "controller": "Me"}])
    rr = staple_recs(a, ask)
    assert not rr or max(rr, key=lambda r: r.score).action == {"amount": 3}


def test_mockingbird_is_held_with_nothing_worth_copying():
    a = agent("rogthras")
    me = me_player([card("Mockingbird", id="pM")], deck="rogthras")
    req = request(me=me, opps=opps(), choices=[cast("Mockingbird", "pM")])
    assert score_for(staple_recs(a, req), "pM") < 0


def test_mockingbird_never_copies_our_own_legendary():
    adv = build_registry().get("Mockingbird")
    a = agent("rogthras")
    me = me_player([card("Mockingbird", id="pM")], extra=[creature("Kinnan, Bonder Prodigy", 2, 3, id="k1")], deck="rogthras")
    st = make_state(a, request(me=me, opps=opps(), choices=[cast("Mockingbird", "pM")]))
    assert all(p.name != "Kinnan, Bonder Prodigy" for p, _v in adv.candidates(st))


# ---- Displacer Kitten ------------------------------------------------------------------------------------------------

def test_displacer_kitten_is_a_priority_with_a_blink_target_and_spells():
    a = agent("bluefarm")
    rock = card("Sol Ring", id="b1", tapped=True, rules=["{T}: Add {C}{C}."])
    hand = [card("Displacer Kitten", id="pK"), card("Brainstorm", id="pB")]
    me = me_player(hand, extra=[rock], lands=("Island", "Island", "Island", "Island"))
    req = request(me=me, opps=opps(), choices=[cast("Displacer Kitten", "pK")])
    assert score_for(staple_recs(a, req), "pK") >= 5


def test_displacer_kitten_is_nearly_idle_without_targets_or_spells():
    a = agent("bluefarm")
    me = me_player([card("Displacer Kitten", id="pK")], lands=("Island", "Island", "Island", "Island"))
    req = request(me=me, opps=opps(), choices=[cast("Displacer Kitten", "pK")])
    assert score_for(staple_recs(a, req), "pK") <= 1


def test_displacer_kitten_blink_prompt_skips_tokens_and_untapped_vanilla_permanents():
    a = agent("bluefarm")
    rock = card("Mana Vault", id="b1", tapped=True, rules=["{T}: Add {C}{C}{C}."])
    token = creature("Treasure", 0, 0, id="b2", is_token=True)
    me = me_player([], extra=[card("Displacer Kitten", id="b0"), rock, token])
    choices = [target_choice("Mana Vault", "b1"), target_choice("Treasure", "b2")]
    req = request(me=me, opps=opps(), choices=choices, response_type="index", action_type="GAME_TARGET",
                  message="Exile up to one target nonland permanent you control (source: Displacer Kitten)",
                  stack=[{"name": "Displacer Kitten", "id": "s8", "controller": "Me", "ability_text": "Avoidance"}])
    by = {r.action.get("choice"): r.score for r in staple_recs(a, req)}
    assert by.get("b1", -99) > by.get("b2", 99)


# ---- Seedborn Muse -------------------------------------------------------------------------------------------------

def test_seedborn_muse_valued_by_the_mana_it_refunds():
    a = agent("kinnan")
    rich = me_player([card("Seedborn Muse", id="pS")], deck="kinnan",
                     lands=("Forest",) * 5,
                     extra=[card("Mana Vault", id="b1", tapped=True, rules=["{T}: Add {C}{C}{C}."]),
                            card("Sol Ring", id="b2", rules=["{T}: Add {C}{C}."])])
    poor = me_player([card("Seedborn Muse", id="pS")], deck="kinnan", lands=("Forest",) * 5)
    r1 = score_for(staple_recs(a, request(me=rich, opps=opps(), choices=[cast("Seedborn Muse", "pS")])), "pS")
    r2 = score_for(staple_recs(a, request(me=poor, opps=opps(), choices=[cast("Seedborn Muse", "pS")])), "pS")
    assert r1 >= r2 > 0


def test_seedborn_muse_on_the_battlefield_encourages_spending_mana():
    a = agent("kinnan")
    me = me_player([card("Sol Ring", id="pS")], deck="kinnan", extra=[creature("Seedborn Muse", 2, 4, id="m1")])
    recs = staple_recs(a, request(me=me, opps=opps(), choices=[cast("Sol Ring", "pS")]))
    assert any("Seedborn" in r.reason for r in recs)


# ---- Valley Floodcaller ----------------------------------------------------------------------------------------------

def test_valley_floodcaller_with_birds_and_spells_is_cast_now():
    a = agent("kinnan")
    bird = creature("Birds of Paradise", 0, 1, id="b1", tapped=True, subtypes=["Bird"])
    me = me_player([card("Valley Floodcaller", id="pV"), card("Brainstorm", id="pB"), card("Ponder", id="pP")],
                   deck="kinnan", extra=[bird])
    recs = staple_recs(a, request(me=me, opps=opps(), choices=[cast("Valley Floodcaller", "pV")]))
    assert score_for(recs, "pV") > 0


def test_valley_floodcaller_is_held_for_an_end_step_otherwise():
    a = agent("kinnan")
    me = me_player([card("Valley Floodcaller", id="pV")], deck="kinnan")
    recs = staple_recs(a, request(me=me, opps=opps(), choices=[cast("Valley Floodcaller", "pV")]))
    assert score_for(recs, "pV") < 0


# ---- reusable helper classes ---------------------------------------------------------------------------------------

def test_modal_spell_helper_chooses_the_best_mode():
    adv = cb.ModalSpell("Toy Charm", modes=[("counter target spell", lambda s: 1.0), ("draw two cards", lambda s: 5.0)])
    assert adv.best_mode(None) == ("draw two cards", 5.0)
    assert [v for _t, v in adv.values(None)] == [1.0, 5.0]


def test_helper_classes_are_importable_and_distinct():
    for cls in (cb.GraveyardRecursion, cb.CopyEffect, cb.BlinkEffect, cb.UntapEffect, cb.AlternativeCost, cb.ModalSpell):
        assert issubclass(cls, cb.CardAdviser)
    assert cb.rank_fuel is not None


def test_breach_simulation_basics():
    ok, cyc, storm = cb.breach_sim(fuel=6, storm=4, my_library=60, opp_libs=[12, 12, 12])
    assert ok and cyc >= 1
    assert cb.breach_sim(fuel=2, storm=4, my_library=60, opp_libs=[12])[0] is False
    assert cb.breach_sim(fuel=9, storm=2, my_library=2, opp_libs=[90, 90, 90])[0] is False


def test_brain_freeze_mills_ourselves_in_a_breach_loop_that_ends_in_thassas_oracle():
    # gate run bf-v1 (BlueFarm g05-e5ac, round 5): with Breach out, Brain Freeze targeted Kinnan ("smallest library
    # first"), said yes to retargeting every copy, and the loop stalled: milling an opponent refills no escape fuel
    import json as _json
    from pathlib import Path as _P
    rows = _json.loads((_P(__file__).parent / "fixtures/gate-bf-v1-brain-freeze-target.json").read_text(encoding="utf-8"))
    from test_competitive import _replay
    for key, want in (("92", "p1"), ("94", "no")):
        a = agent("bluefarm", name="BlueFarm")
        req = _replay(rows[key])
        req.player_name = "BlueFarm"
        d = decide(a, req)
        assert str(d.params.get("choice")) == want, (key, d.rationale)
