"""SCS-001 Card Intelligence Laboratory: cross-adviser cooperation cases (mocked requests through the full agent).

Each test checks that two or more advisers (often from different category modules) produce one coherent decision:
an enabler valued by what it enables, a reservation released by the threat it was kept for, an opposing engine
answered by the sequencing it taxes. Engine-verified scenarios are listed separately in docs/staple/laboratory.md.
"""
from __future__ import annotations

from tests.staple_fixtures import (agent, card, cast, creature, decide, land, me_player, opps, player, request, score_for,
                             staple_recs)

from commander_lab.agents.staple import build_registry
from commander_lab.agents.staple.state import StapleState
from commander_lab.agents.staple import threat as T


def best(recs):
    tot: dict = {}
    for r in recs:
        k = tuple(sorted(r.action.items()))
        tot[k] = tot.get(k, 0.0) + r.score
    return dict(max(tot, key=tot.get)) if tot else None


# ---- Dark Ritual + Demonic Tutor: an enabler is worth what it enables -------------------------------------------------

def test_ritual_is_valued_by_the_tutor_it_enables_and_held_without_one():
    a = agent("bluefarm", extra_cards=["Dark Ritual", "Demonic Tutor"])
    with_tutor = request(me=me_player([card("Dark Ritual", id="pR"), card("Demonic Tutor", id="pT")], lands=("Swamp",)),
                         opps=opps(), choices=[cast("Dark Ritual", "pR")])
    alone = request(me=me_player([card("Dark Ritual", id="pR")], lands=("Swamp",)), opps=opps(),
                    choices=[cast("Dark Ritual", "pR")])
    on = score_for(staple_recs(a, with_tutor), "pR")
    off = score_for(staple_recs(agent("bluefarm", extra_cards=["Dark Ritual"]), alone), "pR")
    assert on > 0 > off, (on, off)


def test_full_agent_rituals_into_the_tutor_rather_than_passing():
    a = agent("bluefarm", extra_cards=["Dark Ritual", "Demonic Tutor"])
    req = request(me=me_player([card("Dark Ritual", id="pR"), card("Demonic Tutor", id="pT")], lands=("Swamp",)),
                  opps=opps(), choices=[cast("Dark Ritual", "pR")])
    assert decide(a, req).params == {"choice": "pR"}


# ---- Kinnan + Basalt Monolith: an opposing pair is graded by the pair, and answered ---------------------------------

def _opp_kinnan_basalt(with_basalt: bool = True):
    bf = [creature("Kinnan, Bonder Prodigy", 2, 2, is_commander=True)]
    if with_basalt:
        bf.append(card("Basalt Monolith", id="oB", is_artifact=True))
    return [player("Opp1", battlefield=bf + [land("Forest"), land("Island")], hand_size=4,
                   commanders=["Kinnan, Bonder Prodigy"]), player("Opp2"), player("Opp3")]


def test_opposing_kinnan_with_basalt_is_graded_above_kinnan_alone():
    a = agent("bluefarm")
    lvl = {"powerful": 1, "useful": 1, "imminent": 2, "remove_now": 3}
    grades = []
    for both in (True, False):
        req = request(me=me_player([]), opps=_opp_kinnan_basalt(both), choices=[])
        staple_recs(a, req)
        sp = next(x for x in a.specialists if x.id == "staple")
        st = StapleState(a._last_ctx if hasattr(a, "_last_ctx") else _ctx(a, req), sp.registry, None, [])
        top = max((t for t in st.threats if t.controller == "Opp1"), key=lambda t: lvl.get(t.level, 0), default=None)
        grades.append(lvl.get(top.level, 0) if top else 0)
    assert grades[0] > grades[1], grades


def _ctx(a, req):
    from commander_lab.agents.generalist.core import Context, classify_request
    from commander_lab.agents.generalist.view import build_view
    view = build_view(req, a.catalogue)
    view.stack = list(reversed(view.stack or []))   # as CompetitivePlayer.decide does (the engine sends the top first)
    ctx = Context(req=req, view=view, kind=classify_request(req), catalogue=a.catalogue, valuer=a.valuer,
                  profile=a.profile, config=a.config, memory=a.memory, seat_name=req.player_name)
    try:
        ctx.cedh = a._cedh_state(view)
    except Exception:  # noqa: BLE001
        ctx.cedh = None
    return ctx


def test_removal_prefers_the_combo_half_over_a_bigger_irrelevant_creature():
    a = agent("bluefarm", extra_cards=["Into the Flood Maw"])
    o = _opp_kinnan_basalt(True)
    o[0]["battlefield"][0]["id"] = "oK"
    o[1]["battlefield"] = [creature("Craterhoof Behemoth", 5, 5, id="oC")]
    req = request(me=me_player([], lands=("Island", "Island")), opps=o, response_type="select", action_type="GAME_TARGET",
                  message="Select target creature (source: Into the Flood Maw)",
                  choices=[{"name": "Kinnan, Bonder Prodigy", "id": "oK"}, {"name": "Craterhoof Behemoth", "id": "oC"}])
    recs = staple_recs(a, req)
    assert score_for(recs, "oK") > score_for(recs, "oC"), [(r.action, r.score) for r in recs]


# ---- Silence / counters + an imminent opposing win: reservations yield ----------------------------------------------

def test_counter_held_for_our_line_is_released_against_an_opposing_win():
    from test_staple_interaction import go_off_state, hand_cards, opp_turn
    a = agent()
    staple_recs(a, go_off_state(extra_hand=("Mana Drain", "Brain Freeze")))   # creates the protection hold
    hand = hand_cards("Mana Drain", "Brain Freeze")
    oracle_trigger = {"owner": "Opp1", "name": "Thassa's Oracle", "source_card": "Thassa's Oracle",
                      "ability_text": "When Thassa's Oracle enters, look at the top X cards"}
    req = opp_turn(hand, [oracle_trigger, {"owner": "Opp1", "name": "Demonic Consultation"}], lands=("Island", "Island"))
    assert decide(a, req).params == {"choice": "h0"}


def test_silence_on_our_turn_before_the_win_when_opponents_hold_interaction():
    a = agent("bluefarm", extra_cards=["Silence", "Thassa's Oracle", "Demonic Consultation"])
    hand = [card("Silence", id="pS"), card("Thassa's Oracle", id="pO"), card("Demonic Consultation", id="pD")]
    o = [player("Opp1", battlefield=[land("Island"), land("Island")], hand_size=6), player("Opp2", hand_size=5),
         player("Opp3", hand_size=5)]
    req = request(me=me_player(hand, lands=("Plains", "Underground Sea", "Island", "Swamp")), opps=o,
                  choices=[cast("Silence", "pS"), cast("Thassa's Oracle", "pO"), cast("Demonic Consultation", "pD")])
    assert decide(a, req).params.get("choice") == "pS"


# ---- Rhystic Study + opposing sequencing --------------------------------------------------------------------------

def test_under_opposing_rhystic_we_pay_the_tax_only_with_idle_mana():
    a = agent()
    o = opps(hand_size=4)
    o[0]["battlefield"] = [card("Rhystic Study", id="oR")]
    stack = [{"owner": "Opp1", "name": "Rhystic Study"}]
    msg = "Pay {1}? (source: Rhystic Study)"
    idle = request(me=me_player([], lands=("Island", "Island", "Swamp")), opps=o, response_type="boolean",
                   action_type="GAME_ASK", message=msg, stack=stack)
    busy = request(me=me_player([card("Demonic Tutor", id="pT")], lands=("Underground Sea", "Island")), opps=o,
                   response_type="boolean", action_type="GAME_ASK", message=msg, stack=stack)
    assert decide(a, idle).params == {"choice": "yes"}
    assert decide(a, busy).params == {"choice": "no"}


def test_our_rhystic_is_cast_before_a_mere_value_spell_early():
    a = agent("bluefarm", extra_cards=["Rhystic Study", "Ponder"])
    hand = [card("Rhystic Study", id="pR"), card("Ponder", id="pP")]
    req = request(me=me_player(hand, lands=("Island", "Island", "Island")), opps=opps(hand_size=6), turn=3,
                  choices=[cast("Rhystic Study", "pR"), cast("Ponder", "pP")])
    assert decide(a, req).params == {"choice": "pR"}


# ---- precedence: an immediate win beats every hold -----------------------------------------------------------------

def test_an_immediate_win_overrides_reservations_and_card_preferences():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO"), card("Force of Will", id="pF"), card("Rhystic Study", id="pR")]
    req = request(me=me_player(hand, library=1), opps=opps(),
                  choices=[cast("Thassa's Oracle", "pO"), cast("Rhystic Study", "pR")])
    assert decide(a, req).params == {"choice": "pO"}


def test_every_staple_card_resolves_to_an_adviser_with_a_band_for_each_hook():
    reg = build_registry()
    for name in reg.names():
        adv = reg.get(name)
        assert adv.hooks, name
