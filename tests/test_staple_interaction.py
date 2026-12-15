"""SCS-001 interaction advisers (Agent D1): counterspells, redirects, protection and win-window enablers.

All scenarios are MOCKED (hand-built seat-visible requests).
"""

from __future__ import annotations

import pytest

from commander_lab.agents.staple import build_registry
from commander_lab.agents.staple.categories import interaction as I
from tests.staple_fixtures import (CAT, activate, agent, card, cast, creature, decide, land, me_player, opps,
                                   player, request, score_for, staple_recs, target_choice)

pytestmark = pytest.mark.skipif(not CAT.exists(), reason="catalogue not built")

BF_LANDS = ("Underground Sea", "Island", "Island", "Swamp", "Swamp")


def hand_cards(*names):
    return [card(n, id=f"h{i}") for i, n in enumerate(names)]


def opp_turn(hand, stack, *, lands=BF_LANDS, opp_hand=3, opp_bf=(), opp_lib=60, extra=(), commander_out=False,
             step="PRECOMBAT_MAIN", life=40):
    """Opponent's turn: Opp1 is active and has ``stack`` on it. Returns (agent-less) request."""
    o = opps(hand_size=opp_hand)
    o[0] = player("Opp1", hand_size=opp_hand, battlefield=list(opp_bf), library=opp_lib, active=True)
    me = me_player(hand, lands=lands, extra=list(extra), life=life)
    me["is_active"] = False
    choices = [cast(c["name"], c["id"]) for c in hand if "Land" not in str(c.get("types"))]
    return request(me=me, opps=o, choices=choices, stack=stack, active="Opp1", step=step)


def recs(a, req, cid):
    r = staple_recs(a, req)
    return score_for(r, cid), r


def test_registry_covers_every_assigned_card():
    reg = build_registry()
    names = ["Force of Will", "Force of Negation", "Fierce Guardianship", "Pact of Negation", "Mana Drain",
             "Swan Song", "Flusterstorm", "Mental Misstep", "An Offer You Can't Refuse", "Mindbreak Trap",
             "Commandeer", "Pyroblast", "Red Elemental Blast", "Misdirection", "Deflecting Swat", "Silence",
             "Grand Abolisher", "Ranger-Captain of Eos", "Teferi's Protection", "Hexing Squelcher",
             "Glacial Chasm"]
    for n in names:
        r = reg.registration(n)
        assert r is not None and r.summary and r.kind in ("bespoke", "parameterised"), n


# ---- Force of Will ------------------------------------------------------------------------------------------------

def test_force_of_will_counters_a_real_win_attempt():
    a = agent()
    hand = hand_cards("Force of Will", "Brain Freeze")
    req = opp_turn(hand, [{"owner": "Opp1", "name": "Thassa's Oracle"}], opp_lib=3)
    sc, _ = recs(a, req, "h0")
    assert sc > 4, sc


def test_force_of_will_holds_against_a_harmless_spell():
    a = agent()
    hand = hand_cards("Force of Will", "Brain Freeze")
    req = opp_turn(hand, [{"owner": "Opp1", "name": "Llanowar Elves"}])
    sc, _ = recs(a, req, "h0")
    assert sc < 0, sc


def test_oracle_with_empty_hand_and_big_library_is_not_worth_a_force():
    a = agent()
    hand = hand_cards("Force of Will", "Brain Freeze")
    req = opp_turn(hand, [{"owner": "Opp1", "name": "Thassa's Oracle"}], opp_hand=0, opp_lib=60)
    sc, _ = recs(a, req, "h0")
    assert sc < 0, sc


def test_force_of_will_idle_with_nothing_on_the_stack():
    a = agent()
    req = opp_turn(hand_cards("Force of Will", "Brain Freeze"), [])
    sc, _ = recs(a, req, "h0")
    assert sc < 0


def test_pitch_prompt_never_exiles_live_piece_for_foreign_pilot(monkeypatch):
    a = agent()
    hand = hand_cards("Force of Will", "Thassa's Oracle", "Demonic Consultation", "Flusterstorm")
    me = me_player(hand)
    req = request(me=me, opps=opps(), response_type="index", action_type="GAME_TARGET",
                  message="Select a blue card to exile (source: Force of Will)",
                  choices=[target_choice("Thassa's Oracle", "h1"), target_choice("Flusterstorm", "h3")])
    monkeypatch.setattr(I, "_cca_protects_costs", lambda s: False)
    r = staple_recs(a, req)
    assert score_for(r, "h3") > 0 > score_for(r, "h1"), [(x.action, x.score) for x in r]


def test_pitch_prompt_for_cca_pilot_ranks_without_penalties():
    a = agent()
    hand = hand_cards("Force of Will", "Thassa's Oracle", "Demonic Consultation", "Flusterstorm")
    req = request(me=me_player(hand), opps=opps(), response_type="index", action_type="GAME_TARGET",
                  message="Select a blue card to exile (source: Force of Will)",
                  choices=[target_choice("Thassa's Oracle", "h1"), target_choice("Flusterstorm", "h3")])
    r = staple_recs(a, req)
    assert all(x.score > 0 for x in r)                      # no penalty emitted: CCA guarantees line pieces
    assert score_for(r, "h3") > score_for(r, "h1")          # but the expendable card is still preferred


def test_counter_war_forces_a_counter_of_the_counter():
    a = agent()
    hand = hand_cards("Force of Will", "Brain Freeze")
    stack = [{"owner": "Me", "name": "Demonic Consultation"}, {"owner": "Opp1", "name": "Force of Will"}]
    req = opp_turn(hand, stack)
    sc, _ = recs(a, req, "h0")
    assert sc >= 9, sc


# ---- other counters: scope and free conditions ---------------------------------------------------------------------

def test_force_of_negation_free_only_off_turn():
    a = agent()
    hand = hand_cards("Force of Negation", "Brain Freeze")
    # no mana at all: only the alternative cost is possible
    spell = [{"owner": "Opp1", "name": "Demonic Consultation"}]
    off = opp_turn(hand, spell, lands=())
    on = request(me=me_player(hand, lands=()), opps=opps(hand_size=3), choices=[cast("Force of Negation", "h0")],
                 stack=spell)
    assert recs(a, off, "h0")[0] > 4
    assert recs(a, on, "h0")[0] < 0


def test_force_of_negation_does_not_hit_creatures():
    a = agent()
    req = opp_turn(hand_cards("Force of Negation", "Brain Freeze"), [{"owner": "Opp1", "name": "Thassa's Oracle"}])
    assert recs(a, req, "h0")[0] < 0


def test_fierce_guardianship_needs_a_commander_out():
    a = agent()
    hand = hand_cards("Fierce Guardianship")
    spell = [{"owner": "Opp1", "name": "Demonic Consultation"}]
    without = opp_turn(hand, spell, lands=())
    with_cmd = opp_turn(hand, spell, lands=(), extra=[creature("Tymna the Weaver", 2, 2, is_commander=True)])
    assert recs(a, without, "h0")[0] < 0
    assert recs(a, with_cmd, "h0")[0] > 4


def test_pact_of_negation_only_when_payable_or_winning_turn():
    a = agent()
    hand = hand_cards("Pact of Negation")
    spell = [{"owner": "Opp1", "name": "Demonic Consultation"}]
    poor = opp_turn(hand, spell, lands=("Island", "Island"))
    rich = opp_turn(hand, spell, lands=BF_LANDS)
    assert recs(a, poor, "h0")[0] < 0
    assert recs(a, rich, "h0")[0] > 0


def test_pact_upkeep_payment_answered_from_available_mana():
    a = agent()
    me = me_player([], lands=BF_LANDS)
    req = request(me=me, opps=opps(), response_type="boolean", action_type="GAME_ASK",
                  message="Pay {3}{U}{U}? (source: Pact of Negation)")
    r = staple_recs(a, req)
    assert r and r[0].action == {"choice": "yes"}
    me = me_player([], lands=("Island",))
    req = request(me=me, opps=opps(), response_type="boolean", action_type="GAME_ASK",
                  message="Pay {3}{U}{U}? (source: Pact of Negation)")
    assert staple_recs(a, req)[0].action == {"choice": "no"}


def test_mana_drain_prefers_expensive_spells_we_can_use():
    a = agent()
    hand = hand_cards("Mana Drain", "Thassa's Oracle", "Demonic Consultation")
    cheap = opp_turn(hand, [{"owner": "Opp1", "name": "Mystic Remora"}], lands=("Island", "Island"))
    big = opp_turn(hand, [{"owner": "Opp1", "name": "Consecrated Sphinx"}], lands=("Island", "Island"))
    assert recs(a, big, "h0")[0] > recs(a, cheap, "h0")[0]


def test_swan_song_scope_and_gift():
    a = agent()
    hand = hand_cards("Swan Song")
    creature_spell = opp_turn(hand, [{"owner": "Opp1", "name": "Dockside Extortionist"}])
    assert recs(a, creature_spell, "h0")[0] < 0
    tutor = opp_turn(hand, [{"owner": "Opp1", "name": "Demonic Consultation"}])
    assert recs(a, tutor, "h0")[0] > 0


def test_flusterstorm_is_soft_against_an_opponent_with_spare_mana():
    a = agent()
    hand = hand_cards("Flusterstorm")
    stack = [{"owner": "Opp1", "name": "Demonic Consultation"}]
    paying = opp_turn(hand, stack, opp_bf=[land("Swamp"), land("Swamp"), land("Island")])
    tapped_out = opp_turn(hand, stack, opp_bf=[land("Swamp", tapped=True)])
    assert recs(a, paying, "h0")[0] < 0
    assert recs(a, tapped_out, "h0")[0] > 0


def test_mental_misstep_only_on_mv1_that_matters():
    a = agent()
    hand = hand_cards("Mental Misstep")
    remora = opp_turn(hand, [{"owner": "Opp1", "name": "Mystic Remora"}], lands=())
    big = opp_turn(hand, [{"owner": "Opp1", "name": "Demonic Consultation"}], lands=())    # MV1 too, a win piece
    five = opp_turn(hand, [{"owner": "Opp1", "name": "Consecrated Sphinx"}], lands=())
    assert recs(a, five, "h0")[0] < 0
    assert recs(a, big, "h0")[0] > 0
    assert recs(a, remora, "h0")[0] <= recs(a, big, "h0")[0]


def test_mental_misstep_holds_at_low_life():
    a = agent()
    req = opp_turn(hand_cards("Mental Misstep"), [{"owner": "Opp1", "name": "Demonic Consultation"}], lands=(),
                   life=8)
    assert recs(a, req, "h0")[0] < 0


def test_an_offer_you_cant_refuse_needs_a_bigger_threat_than_a_force():
    a = agent()
    hand = hand_cards("An Offer You Can't Refuse")
    win = opp_turn(hand, [{"owner": "Opp1", "name": "Tainted Pact"}])
    meh = opp_turn(hand, [{"owner": "Opp1", "name": "Rhystic Study"}])
    assert recs(a, win, "h0")[0] > 0
    assert recs(a, meh, "h0")[0] < recs(a, win, "h0")[0]


def test_mindbreak_trap_exiles_a_stack_and_scores_higher_with_more_spells():
    a = agent()
    hand = hand_cards("Mindbreak Trap")
    one = opp_turn(hand, [{"owner": "Opp1", "name": "Demonic Consultation"}], lands=())
    many = opp_turn(hand, [{"owner": "Opp1", "name": "Tainted Pact"}, {"owner": "Opp1", "name": "Brain Freeze"},
                           {"owner": "Opp1", "name": "Demonic Consultation"}], lands=())
    assert recs(a, many, "h0")[0] > recs(a, one, "h0")[0] > 0


def test_commandeer_pitch_two_needs_two_expendable_blue_cards(monkeypatch):
    monkeypatch.setattr(I, "_cca_protects_costs", lambda s: False)
    a = agent()
    spell = [{"owner": "Opp1", "name": "Tainted Pact"}]
    two = opp_turn(hand_cards("Commandeer", "Flusterstorm", "Mental Misstep"), spell, lands=())
    one = opp_turn(hand_cards("Commandeer", "Flusterstorm"), spell, lands=())
    assert recs(a, two, "h0")[0] > 0
    assert recs(a, one, "h0")[0] < recs(a, two, "h0")[0]


# ---- Pyroblast / Red Elemental Blast ------------------------------------------------------------------------------

def test_pyroblast_counters_only_blue_spells():
    a = agent()
    hand = hand_cards("Pyroblast")
    blue = opp_turn(hand, [{"owner": "Opp1", "name": "Tainted Pact"}], lands=("Mountain",))     # black: no
    assert recs(a, blue, "h0")[0] < 0
    consult = opp_turn(hand, [{"owner": "Opp1", "name": "Brain Freeze"}], lands=("Mountain",))   # blue
    assert recs(a, consult, "h0")[0] > 0


def test_red_elemental_blast_destroys_a_dangerous_blue_permanent_on_an_empty_stack():
    a = agent()
    hand = hand_cards("Red Elemental Blast")
    me = me_player(hand, lands=("Mountain",))
    o = opps()
    o[0] = player("Opp1", battlefield=[card("Mystic Remora")])
    req = request(me=me, opps=o, choices=[cast("Red Elemental Blast", "h0")])
    assert score_for(staple_recs(a, req), "h0") >= 0
    quiet = request(me=me, opps=opps(), choices=[cast("Red Elemental Blast", "h0")])
    assert score_for(staple_recs(a, quiet), "h0") < 0


def test_pyroblast_mode_follows_the_stack():
    a = agent()
    me = me_player(hand_cards("Pyroblast"), lands=("Mountain",))
    modes = [{"name": "Counter target spell if it's blue.", "id": "m1", "index": 0},
             {"name": "Destroy target permanent if it's blue.", "id": "m2", "index": 1}]
    with_spell = request(me=me, opps=opps(), response_type="index", action_type="GAME_CHOOSE_CHOICE",
                         message="Choose mode (source: Pyroblast)", choices=modes,
                         stack=[{"owner": "Opp1", "name": "Brain Freeze"}])
    r = staple_recs(a, with_spell)
    assert score_for(r, "m1") > score_for(r, "m2")


# ---- redirects -----------------------------------------------------------------------------------------------------

def test_deflecting_swat_is_cast_against_a_counter_on_our_key_spell():
    a = agent()
    hand = hand_cards("Deflecting Swat")
    stack = [{"owner": "Me", "name": "Demonic Consultation"}, {"owner": "Opp1", "name": "Force of Will"}]
    req = opp_turn(hand, stack, lands=(), extra=[creature("Tymna the Weaver", 2, 2, is_commander=True)])
    assert recs(a, req, "h0")[0] > 5


def test_deflecting_swat_held_without_a_commander_or_target():
    a = agent()
    hand = hand_cards("Deflecting Swat")
    stack = [{"owner": "Me", "name": "Demonic Consultation"}, {"owner": "Opp1", "name": "Force of Will"}]
    assert recs(a, opp_turn(hand, stack, lands=()), "h0")[0] < 0
    idle = opp_turn(hand, [{"owner": "Opp1", "name": "Llanowar Elves"}], lands=(),
                    extra=[creature("Tymna the Weaver", 2, 2, is_commander=True)])
    assert recs(a, idle, "h0")[0] < 0


def test_misdirection_redirects_removal_aimed_at_our_piece_via_targets():
    a = agent()
    hand = hand_cards("Misdirection", "Brain Freeze")
    stack = [{"owner": "Opp1", "name": "Swords to Plowshares", "targets": ["Thassa's Oracle"]}]
    req = opp_turn(hand, stack, lands=(), extra=[creature("Thassa's Oracle", 1, 3)])
    assert recs(a, req, "h0")[0] > 5
    other = [{"owner": "Opp1", "name": "Swords to Plowshares", "targets": ["Opp2 Dork"]}]
    assert recs(a, opp_turn(hand, other, lands=(), extra=[creature("Thassa's Oracle", 1, 3)]), "h0")[0] < 0


def test_misdirection_pitch_prompt_prefers_the_expendable_card():
    a = agent()
    hand = hand_cards("Misdirection", "Thassa's Oracle", "Brain Freeze")
    req = request(me=me_player(hand), opps=opps(), response_type="index", action_type="GAME_TARGET",
                  message="Select a blue card to exile (source: Misdirection)",
                  choices=[target_choice("Thassa's Oracle", "h1"), target_choice("Brain Freeze", "h2")])
    r = staple_recs(a, req)
    assert score_for(r, "h2") > score_for(r, "h1")


# ---- Silence and window enablers (they need a live line: bluefarm Oracle + Consultation) ---------------------------

def go_off_state(extra_hand=(), lands=("Underground Sea", "Island", "Swamp", "Swamp"), opp_hand=3, **kw):
    hand = hand_cards(*extra_hand, "Thassa's Oracle", "Demonic Consultation")
    o = opps(hand_size=opp_hand)
    me = me_player(hand, lands=lands)
    choices = [cast(c["name"], c["id"]) for c in hand]
    return request(me=me, opps=o, choices=choices, **kw)


def test_silence_before_a_win_attempt_with_opposing_cards():
    a = agent()
    req = go_off_state(extra_hand=("Silence",))
    sc, r = recs(a, req, "h0")
    assert sc > 8, sc
    quiet = go_off_state(extra_hand=("Silence",), opp_hand=0)
    assert recs(a, quiet, "h0")[0] < 0          # nobody can respond: no purpose


def test_silence_does_not_answer_a_spell_already_on_the_stack():
    a = agent()
    hand = hand_cards("Silence")
    req = opp_turn(hand, [{"owner": "Opp1", "name": "Thassa's Oracle"}], opp_lib=2, lands=("Plains",))
    assert recs(a, req, "h0")[0] < 0


def test_silence_does_not_stop_activated_abilities():
    a = agent()
    hand = hand_cards("Silence")
    stack = [{"owner": "Opp1", "name": "Thassa's Oracle", "ability_text": "When Thassa's Oracle enters, look at..."}]
    assert recs(a, opp_turn(hand, stack, lands=("Plains",)), "h0")[0] < 0


def test_silence_in_response_to_an_oracle_that_needs_a_follow_up():
    a = agent()
    hand = hand_cards("Silence")
    req = opp_turn(hand, [{"owner": "Opp1", "name": "Thassa's Oracle"}], opp_lib=60, lands=("Plains",))
    sc, _ = recs(a, req, "h0")
    assert sc > 5, sc


def test_silence_is_never_cast_without_purpose():
    a = agent()
    req = opp_turn(hand_cards("Silence"), [], lands=("Plains",), step="PRECOMBAT_MAIN")
    assert recs(a, req, "h0")[0] < 0


def test_grand_abolisher_deploys_toward_a_live_line_and_marks_an_opposing_one():
    a = agent()
    req = go_off_state(extra_hand=("Grand Abolisher",), lands=("Plains", "Plains", "Underground Sea", "Swamp"))
    assert recs(a, req, "h0")[0] > 0
    reg = build_registry()
    from tests.staple_fixtures import staple_recs as _  # noqa: F401
    t = reg.get("Grand Abolisher").threat(_FakeState(), "Opp1", "opp_battlefield")
    assert t.level == "imminent" and "protected win window" in t.reason and "counter_our_spells" in t.restricts


class _FakeState:
    pass


def test_ranger_captain_tutors_a_one_drop_and_holds_the_sacrifice():
    a = agent()
    req = opp_turn(hand_cards("Ranger-Captain of Eos"), [], lands=("Plains", "Plains", "Plains"))
    assert recs(a, req, "h0")[0] > 0
    choices = [target_choice("Esper Sentinel", "c1"), target_choice("Consecrated Sphinx", "c2")]
    tr = request(me=me_player([]), opps=opps(), response_type="index", action_type="GAME_TARGET",
                 message="Search your library for a creature card with mana value 1 or less "
                         "(source: Ranger-Captain of Eos)", choices=choices)
    r = staple_recs(a, tr)
    assert score_for(r, "c1") > 0 and score_for(r, "c2") == 0    # a 6-drop is not a legal pick
    sac = activate("Ranger-Captain of Eos", "a1", ["Sacrifice: Your opponents can't cast noncreature spells this turn."])
    me = me_player([], extra=[creature("Ranger-Captain of Eos", 3, 3, id="rc")])
    idle = request(me=me, opps=opps(hand_size=3), choices=[sac])
    assert score_for(staple_recs(a, idle), "a1") < 0


def test_teferis_protection_answers_a_wipe_not_an_idle_board():
    a = agent()
    hand = hand_cards("Teferi's Protection")
    board = [creature("Thassa's Oracle", 1, 3), creature("Tymna the Weaver", 2, 2)]
    wipe = opp_turn(hand, [{"owner": "Opp1", "name": "Farewell"}], lands=("Plains", "Plains", "Plains"),
                    extra=board)
    assert recs(a, wipe, "h0")[0] > 5
    idle = opp_turn(hand, [], lands=("Plains", "Plains", "Plains"), extra=board)
    assert recs(a, idle, "h0")[0] < 0


def test_teferis_protection_against_lethal_combat():
    a = agent()
    hand = hand_cards("Teferi's Protection")
    attackers = [creature("Opp Beast", 8, 8, tapped=True), creature("Opp Beast2", 8, 8, tapped=True)]
    req = opp_turn(hand, [], lands=("Plains", "Plains", "Plains"), opp_bf=attackers, step="DECLARE_BLOCKERS",
                   life=15)
    assert recs(a, req, "h0")[0] > 20


def test_hexing_squelcher_matters_more_with_a_live_line_and_open_opposing_mana():
    a = agent()
    base = go_off_state(extra_hand=("Hexing Squelcher",), lands=("Mountain", "Mountain", "Underground Sea", "Swamp"))
    plain = request(me=me_player(hand_cards("Hexing Squelcher"), lands=("Mountain", "Mountain")), opps=opps(),
                    choices=[cast("Hexing Squelcher", "h0")])
    assert recs(a, base, "h0")[0] >= score_for(staple_recs(a, plain), "h0") > 0


def test_glacial_chasm_is_not_played_by_default_or_when_we_must_attack():
    a = agent()
    adv = build_registry().get("Glacial Chasm")
    hand = hand_cards("Glacial Chasm")
    me = me_player(hand, lands=("Island", "Swamp", "Swamp"), life=40)
    from commander_lab.agents.generalist.core import Context, classify_request
    from commander_lab.agents.generalist.view import build_view
    from commander_lab.agents.staple.state import StapleState
    req = request(me=me, opps=opps(), choices=[cast("Glacial Chasm", "h0")])
    view = build_view(req, a.catalogue)
    view.stack = list(reversed(view.stack or []))   # as CompetitivePlayer.decide does
    ctx = Context(req=req, view=view, kind=classify_request(req), catalogue=a.catalogue, valuer=a.valuer,
                  profile=a.profile, config=a.config, memory=a.memory, seat_name="Me")
    ctx.cedh = None
    s = StapleState(ctx=ctx, registry=build_registry(), book=a.memory.__dict__.setdefault("scs_book", None) or object())
    adv_out = adv.cast(s, cast("Glacial Chasm", "h0"))
    assert adv_out[0].score < 0                      # healthy and no fog needed: not a value land


# ---- reservations --------------------------------------------------------------------------------------------------

def test_protection_reservation_held_while_line_is_live_and_released_when_it_dies():
    a = agent()
    req = go_off_state(extra_hand=("Force of Will", "Brain Freeze"))
    staple_recs(a, req)
    book = a.memory.__dict__["scs_book"]
    assert any(i.startswith("protection:Force of Will") for i in book.active)
    dead = request(me=me_player(hand_cards("Force of Will"), lands=BF_LANDS), opps=opps(),
                   choices=[cast("Force of Will", "h0")])
    staple_recs(a, dead)
    assert not any(i.startswith("protection:") for i in book.active)


# ---- full agent ------------------------------------------------------------------------------------------------------

def test_decide_counters_a_win_piece_with_a_free_spell():
    a = agent()
    hand = hand_cards("Force of Will", "Brain Freeze")
    req = opp_turn(hand, [{"owner": "Opp1", "name": "Tainted Pact"}], lands=())
    d = decide(a, req)
    assert d.params == {"choice": "h0"}, d.rationale


def test_decide_does_not_counter_a_harmless_spell():
    a = agent()
    hand = hand_cards("Force of Will", "Brain Freeze")
    req = opp_turn(hand, [{"owner": "Opp1", "name": "Llanowar Elves"}], lands=())
    assert decide(a, req).params == {"choice": "no"}


def test_decide_casts_swat_into_a_counter_war():
    a = agent()
    hand = hand_cards("Deflecting Swat")
    stack = [{"owner": "Me", "name": "Demonic Consultation"}, {"owner": "Opp1", "name": "Force of Will"}]
    req = opp_turn(hand, stack, lands=(), extra=[creature("Tymna the Weaver", 2, 2, is_commander=True)])
    assert decide(a, req).params == {"choice": "h0"}


def test_pact_that_cannot_be_paid_is_vetoed_at_the_victory_band_through_the_full_agent():
    """Round 1 (runs/scs-round1 g01 BlueFarm, g03 Kinnan): Pact of Negation cast on a value spell with too few
    sources for {3}{U}{U}; the pilot lost at its next upkeep."""
    a = agent()
    hand = hand_cards("Pact of Negation", "Brain Freeze")
    req = opp_turn(hand, [{"owner": "Opp1", "name": "Earthcraft"}], lands=("Plateau",))
    recs = staple_recs(a, req)
    assert score_for(recs, "h0") <= -100
    assert decide(a, req).params != {"choice": "h0"}


def test_pact_payability_counts_rocks_moxen_and_kinnan():
    """Round 1 g02 Kinnan: four lands plus Basalt Monolith, Mox Amber and Mox Opal paid {3}{U}{U}; the land-only
    count wrongly called it unpayable."""
    from commander_lab.agents.staple.categories.interaction import _unpayable_next_upkeep
    from commander_lab.agents.staple.state import StapleState
    from tests.staple_fixtures import catalogue
    a = agent("kinnan")
    rocks = [card("Basalt Monolith", id="b1", rules=["{T}: Add {C}{C}{C}."]),
             card("Mox Amber", id="b2", rules=["{T}: Add one mana of any color among legendary creatures and planeswalkers you control."]),
             creature("Thrasios, Triton Hero", 1, 3, id="b3")]
    lands = ("Otawara, Soaring City", "Boseiju, Who Endures", "Gaea's Cradle", "Forest")
    req = opp_turn(hand_cards("Pact of Negation"), [{"owner": "Opp1", "name": "Esper Sentinel"}], lands=lands,
                   extra=rocks)
    from tests.test_staple_lab import _ctx
    sp = next(x for x in a.specialists if x.id == "staple")
    st = StapleState(ctx=_ctx(a, req), registry=sp.registry, book=None, deck_cards=[])
    assert not _unpayable_next_upkeep(st)
    poor = opp_turn(hand_cards("Pact of Negation"), [{"owner": "Opp1", "name": "Earthcraft"}], lands=("Plateau",))
    st2 = StapleState(ctx=_ctx(a, poor), registry=sp.registry, book=None, deck_cards=[])
    assert _unpayable_next_upkeep(st2)
    _ = catalogue


def test_unpayable_pact_is_still_cast_to_stop_an_opposing_win():
    """We lose either way if the win resolves; the upkeep cost does not matter (agreed with CCA-001, ce7f274)."""
    a = agent()
    hand = hand_cards("Pact of Negation", "Brain Freeze")
    stack = [{"owner": "Opp1", "name": "Thassa's Oracle", "source_card": "Thassa's Oracle",
              "ability_text": "When Thassa's Oracle enters, look at the top X cards"},
             {"owner": "Opp1", "name": "Demonic Consultation"}]
    req = opp_turn(hand, stack, lands=("Plateau",))
    assert score_for(staple_recs(a, req), "h0") > 0
