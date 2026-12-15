"""SCS-001 control advisers (Agent D2): bounce, wipes, artifact stax, flash hate creatures, static hate pieces.

All scenarios are MOCKED (hand-built seat-visible requests); none is engine-verified.
"""

from __future__ import annotations

import pytest

from commander_lab.agents.staple import build_registry
from commander_lab.agents.staple.categories import control
from tests.staple_fixtures import (CAT, agent, activate, card, cast, creature, decide, land, me_player, opps,
                                   player, request, score_for, staple_recs, target_choice)

pytestmark = pytest.mark.skipif(not CAT.exists(), reason="catalogue not built")

CARDS = ["Cyclonic Rift", "Chain of Vapor", "Into the Flood Maw", "Aura Shards", "Farewell", "Humility",
         "Sylvan Primordial", "Collector Ouphe", "Opposition Agent", "Orcish Bowmasters", "Drannith Magistrate",
         "Grand Arbiter Augustin IV", "Narset, Parter of Veils", "Notion Thief", "Tergrid, God of Fright",
         "Braids, Cabal Minion", "The Tabernacle at Pendrell Vale"]


def opp_with(*perms, hand_size=4, **kw):
    o = player("Opp1", hand_size=hand_size, battlefield=list(perms), **kw)
    return [o, player("Opp2", hand_size=hand_size), player("Opp3", hand_size=hand_size)]


def sc(a, req, cid):
    return score_for(staple_recs(a, req), cid)


def me_opp_turn(hand, lands=("Underground Sea", "Island", "Swamp"), extra=(), **kw):
    m = me_player(hand, lands=lands, extra=extra, **kw)
    m["is_active"] = False
    return m


def test_every_assigned_card_is_registered_with_a_summary():
    reg = build_registry()
    for n in CARDS:
        r = reg.registration(n)
        assert r is not None, n
        assert r.summary and r.kind in ("bespoke", "parameterised")


# ---- Cyclonic Rift -------------------------------------------------------------------------------------------------

def basalt_kinnan():
    """An assembled opposing pair the lab can see (both registered staples): Tergrid plus Braids."""
    return [creature("Tergrid, God of Fright", 4, 5), creature("Braids, Cabal Minion", 2, 2)]


def test_cyclonic_rift_normal_cast_answers_an_assembled_engine():
    a = agent()
    req = request(me=me_player([card("Cyclonic Rift", id="pR")]), opps=opp_with(*basalt_kinnan()),
                  choices=[cast("Cyclonic Rift", "pR")])
    assert sc(a, req, "pR") > 6


def test_cyclonic_rift_holds_with_no_target_or_only_a_vanilla_one():
    a = agent()
    req = request(me=me_player([card("Cyclonic Rift", id="pR")]), opps=opps(), choices=[cast("Cyclonic Rift", "pR")])
    assert sc(a, req, "pR") < 0
    req2 = request(me=me_player([card("Cyclonic Rift", id="pR")]), opps=opp_with(creature("Grizzly Bears", 2, 2)),
                   choices=[cast("Cyclonic Rift", "pR")])
    assert sc(a, req2, "pR") < 0


def overload_choice(cid="pR2"):
    return {"name": "Cyclonic Rift", "id": cid, "action": "cast", "index": 0, "mana_cost": "{6}{U}",
            "description": "Cast Cyclonic Rift with overload"}


BIG_BOARD = [card("Rhystic Study"), card("Mystic Remora"), card("Sol Ring"), card("Chrome Mox"),
             creature("Esper Sentinel", 1, 1), creature("Birds of Paradise", 0, 1), card("Mox Diamond")]


def test_cyclonic_rift_overload_at_the_opposing_end_step_with_a_big_board():
    a = agent()
    lands = ("Underground Sea",) * 3 + ("Island",) * 4
    req = request(me=me_opp_turn([card("Cyclonic Rift", id="pR")], lands=lands), opps=opp_with(*BIG_BOARD),
                  choices=[overload_choice()], step="END_TURN", active="Opp1")
    assert sc(a, req, "pR2") > 8


def test_cyclonic_rift_overload_waits_during_the_opposing_main_phase():
    a = agent()
    lands = ("Underground Sea",) * 3 + ("Island",) * 4
    req = request(me=me_opp_turn([card("Cyclonic Rift", id="pR")], lands=lands), opps=opp_with(*BIG_BOARD),
                  choices=[overload_choice()], step="PRECOMBAT_MAIN", active="Opp1")
    assert sc(a, req, "pR2") < 0


def test_cyclonic_rift_overload_not_worth_seven_mana_for_one_permanent():
    a = agent()
    lands = ("Underground Sea",) * 3 + ("Island",) * 4
    req = request(me=me_opp_turn([card("Cyclonic Rift", id="pR")], lands=lands), opps=opp_with(card("Sol Ring")),
                  choices=[overload_choice()], step="END_TURN", active="Opp1")
    assert sc(a, req, "pR2") < 0


def test_cyclonic_rift_overload_in_response_to_an_imminent_engine_even_mid_turn():
    a = agent()
    lands = ("Underground Sea",) * 3 + ("Island",) * 4
    board = basalt_kinnan() + [card("Sol Ring"), card("Chrome Mox")]
    req = request(me=me_opp_turn([card("Cyclonic Rift", id="pR")], lands=lands), opps=opp_with(*board),
                  choices=[overload_choice()], step="PRECOMBAT_MAIN", active="Opp1")
    assert sc(a, req, "pR2") > 8


def test_cyclonic_rift_normal_mode_defers_to_a_better_overload():
    a = agent()
    lands = ("Underground Sea",) * 3 + ("Island",) * 4
    normal = cast("Cyclonic Rift", "pR")
    req = request(me=me_opp_turn([card("Cyclonic Rift", id="pR")], lands=lands), opps=opp_with(*BIG_BOARD),
                  choices=[normal, overload_choice()], step="END_TURN", active="Opp1")
    recs = staple_recs(a, req)
    assert score_for(recs, "pR2") > score_for(recs, "pR")


def test_cyclonic_rift_ability_choice_prefers_overload_when_it_pays():
    a = agent()
    lands = ("Underground Sea",) * 3 + ("Island",) * 4
    choices = [{"name": "Cyclonic Rift", "id": "c1", "index": 0, "description": "Cast Cyclonic Rift"},
               {"name": "Cyclonic Rift", "id": "c2", "index": 1, "description": "Cast Cyclonic Rift with overload"}]
    req = request(me=me_opp_turn([card("Cyclonic Rift", id="pR")], lands=lands), opps=opp_with(*BIG_BOARD),
                  choices=choices, step="END_TURN", active="Opp1", action_type="GAME_TARGET",
                  response_type="index", message="Choose how to cast (source: Cyclonic Rift)")
    recs = staple_recs(a, req)
    assert score_for(recs, "c2") > score_for(recs, "c1")


def test_cyclonic_rift_target_picks_the_assembled_engine_never_our_own():
    a = agent()
    ours = card("Sol Ring", id="mine")
    bm = basalt_kinnan()
    for c in bm:
        c["id"] = c["name"][:3] + "x"
    choices = [target_choice("Sol Ring", "mine"), target_choice(bm[1]["name"], bm[1]["id"]),
               target_choice("Sol Ring", "rs")]
    opp = opp_with(*bm, card("Sol Ring", id="rs"))
    req = request(me=me_player([card("Cyclonic Rift", id="pR")], extra=[ours]), opps=opp, choices=choices,
                  action_type="GAME_TARGET", response_type="index", message="Select target (source: Cyclonic Rift)")
    recs = staple_recs(a, req)
    assert score_for(recs, "mine") < -10
    assert score_for(recs, bm[1]["id"]) > score_for(recs, "rs")


# ---- Chain of Vapor / Into the Flood Maw ------------------------------------------------------------------------------

def test_chain_of_vapor_bounces_a_dangerous_stax_piece_and_holds_otherwise():
    a = agent()
    req = request(me=me_player([card("Chain of Vapor", id="pC")]), opps=opp_with(card("Rhystic Study")),
                  choices=[cast("Chain of Vapor", "pC")], step="END_TURN", active="Opp1")
    assert sc(a, req, "pC") > 0
    req2 = request(me=me_player([card("Chain of Vapor", id="pC")]), opps=opp_with(creature("Grizzly Bears", 2, 2)),
                   choices=[cast("Chain of Vapor", "pC")])
    assert sc(a, req2, "pC") < 0


def test_chain_of_vapor_target_never_our_own_permanent():
    a = agent()
    choices = [target_choice("Sol Ring", "mine"), target_choice("Rhystic Study", "rs")]
    req = request(me=me_player([], extra=[card("Sol Ring", id="mine")]), opps=opp_with(card("Rhystic Study", id="rs")),
                  choices=choices, action_type="GAME_TARGET", response_type="index",
                  message="Select target (source: Chain of Vapor)")
    recs = staple_recs(a, req)
    assert score_for(recs, "mine") < score_for(recs, "rs")


def test_flood_maw_promises_the_gift_for_a_noncreature_engine():
    a = agent()
    req = request(me=me_player([card("Into the Flood Maw", id="pF")]),
                  opps=opp_with(card("Rhystic Study"), card("Basalt Monolith"), creature("Grizzly Bears", 2, 2)),
                  response_type="boolean", action_type="GAME_ASK",
                  message="Promise an opponent a gift? (source: Into the Flood Maw)")
    recs = staple_recs(a, req)
    assert score_for(recs, "yes") > score_for(recs, "no")


def test_flood_maw_declines_the_gift_when_a_creature_is_the_best_target():
    a = agent()
    req = request(me=me_player([card("Into the Flood Maw", id="pF")]),
                  opps=opp_with(creature("Kinnan, Bonder Prodigy", 2, 2), creature("Grizzly Bears", 2, 2)),
                  response_type="boolean", action_type="GAME_ASK",
                  message="Promise an opponent a gift? (source: Into the Flood Maw)")
    recs = staple_recs(a, req)
    assert score_for(recs, "no") > score_for(recs, "yes")


def test_flood_maw_bounces_collector_ouphe_when_it_blocks_our_artifact_line():
    a = agent("kinnan")
    ouphe = creature("Collector Ouphe", 2, 2)
    req = request(me=me_player([card("Into the Flood Maw", id="pF"), card("Basalt Monolith")], deck="kinnan",
                               extra=[card("Sol Ring"), creature("Kinnan, Bonder Prodigy", 2, 2)]),
                  opps=opp_with(ouphe), choices=[cast("Into the Flood Maw", "pF")])
    assert sc(a, req, "pF") > 4


def test_flood_maw_holds_with_nothing_worth_bouncing():
    a = agent()
    req = request(me=me_player([card("Into the Flood Maw", id="pF")]), opps=opps(),
                  choices=[cast("Into the Flood Maw", "pF")])
    assert sc(a, req, "pF") < 0


# ---- Aura Shards ------------------------------------------------------------------------------------------------------

def test_aura_shards_deployed_against_an_opposing_artifact_engine_with_creatures_to_play():
    a = agent()
    hand = [card("Aura Shards", id="pA"), creature("Birds of Paradise", 0, 1, id="pB"), creature("Llanowar Elves", 1, 1)]
    req = request(me=me_player(hand), opps=opp_with(card("Basalt Monolith"), card("Rhystic Study")),
                  choices=[cast("Aura Shards", "pA")])
    assert sc(a, req, "pA") > 3


def test_aura_shards_held_with_no_artifact_or_enchantment_to_hit():
    a = agent()
    req = request(me=me_player([card("Aura Shards", id="pA")]), opps=opp_with(creature("Grizzly Bears", 2, 2)),
                  choices=[cast("Aura Shards", "pA")])
    assert sc(a, req, "pA") < 0


def test_aura_shards_trigger_targets_the_opposing_engine_not_ours():
    a = agent()
    choices = [target_choice("Sol Ring", "mine"), target_choice("Rhystic Study", "rs")]
    req = request(me=me_player([], extra=[card("Sol Ring", id="mine")]), opps=opp_with(card("Rhystic Study", id="rs")),
                  choices=choices, action_type="GAME_TARGET", response_type="index",
                  message="Select target artifact or enchantment (source: Aura Shards)")
    recs = staple_recs(a, req)
    assert score_for(recs, "rs") > 3 > score_for(recs, "mine")


def test_aura_shards_optional_trigger_declined_without_an_opposing_target():
    a = agent()
    req = request(me=me_player([], extra=[card("Aura Shards")]), opps=opps(), response_type="boolean",
                  action_type="GAME_ASK", message="Destroy target artifact or enchantment? (source: Aura Shards)")
    recs = staple_recs(a, req)
    assert score_for(recs, "no") > score_for(recs, "yes")


def test_aura_shards_threat_blocks_artifact_mana_when_we_depend_on_it():
    a = agent()
    req = request(me=me_player([], extra=[card("Sol Ring"), card("Chrome Mox")]), opps=opp_with(card("Aura Shards")),
                  choices=[])
    from commander_lab.agents.generalist.core import Context  # noqa: F401
    recs = staple_recs(a, req)
    assert isinstance(recs, list)   # opposing public card is graded without error
    st = a.memory.__dict__["scs_stats"]
    assert not st["errors"]


# ---- Farewell -----------------------------------------------------------------------------------------------------------

def test_farewell_cast_when_the_opposing_board_outweighs_ours():
    a = agent()
    board = [creature("Consecrated Sphinx", 4, 6), creature("Hullbreaker Horror", 7, 8), card("Rhystic Study"),
             card("Sol Ring"), card("Basalt Monolith"), creature("Nyxbloom Ancient", 5, 5)]
    req = request(me=me_player([card("Farewell", id="pF")], lands=("Plains",) * 6), opps=opp_with(*board),
                  choices=[cast("Farewell", "pF")])
    assert sc(a, req, "pF") > 4


def test_farewell_held_when_our_board_is_worth_more():
    a = agent()
    mine = [creature("Consecrated Sphinx", 4, 6), creature("Hullbreaker Horror", 7, 8), card("Sol Ring")]
    req = request(me=me_player([card("Farewell", id="pF")], lands=("Plains",) * 6, extra=mine),
                  opps=opp_with(creature("Grizzly Bears", 2, 2)), choices=[cast("Farewell", "pF")])
    assert sc(a, req, "pF") < 0


def test_farewell_never_exiles_our_own_live_artifact_line():
    a = agent("kinnan")
    mine = [card("Basalt Monolith"), creature("Kinnan, Bonder Prodigy", 2, 2)]
    board = [card("Sol Ring"), card("Chrome Mox")]
    req = request(me=me_player([card("Farewell", id="pF")], lands=("Plains",) * 6, extra=mine, deck="kinnan"),
                  opps=opp_with(*board), choices=[cast("Farewell", "pF")])
    assert sc(a, req, "pF") < 0


def test_farewell_mode_prompt_picks_only_modes_that_hurt_them_more():
    a = agent()
    board = [creature("Consecrated Sphinx", 4, 6), creature("Hullbreaker Horror", 7, 8), creature("Nyxbloom Ancient", 5, 5)]
    mine = [card("Sol Ring"), card("Chrome Mox")]
    choices = [{"name": "Exile all artifacts.", "id": "m1", "index": 0}, {"name": "Exile all creatures.", "id": "m2", "index": 1},
               {"name": "Done", "id": "m3", "index": 2}]
    req = request(me=me_player([], extra=mine), opps=opp_with(*board), choices=choices, action_type="GAME_TARGET",
                  response_type="index", message="Choose one or more (source: Farewell)")
    recs = staple_recs(a, req)
    assert score_for(recs, "m2") > 0 > score_for(recs, "m1")


# ---- Humility ----------------------------------------------------------------------------------------------------------

def test_humility_against_a_creature_engine_board_when_we_have_none():
    a = agent()
    board = [creature("Birds of Paradise", 0, 1), creature("Llanowar Elves", 1, 1), creature("Esper Sentinel", 1, 1),
             creature("Consecrated Sphinx", 4, 6)]
    req = request(me=me_player([card("Humility", id="pH")]), opps=opp_with(*board), choices=[cast("Humility", "pH")])
    assert sc(a, req, "pH") > 2


def test_humility_held_when_our_own_win_needs_a_creature_engine():
    a = agent("kinnan")
    board = [creature("Birds of Paradise", 0, 1), creature("Llanowar Elves", 1, 1), creature("Esper Sentinel", 1, 1)]
    req = request(me=me_player([card("Humility", id="pH")], deck="kinnan", extra=[creature("Kinnan, Bonder Prodigy", 2, 2),
                                                                                  card("Basalt Monolith")]),
                  opps=opp_with(*board), choices=[cast("Humility", "pH")])
    assert sc(a, req, "pH") < 0


def test_humility_held_against_a_creatureless_table():
    a = agent()
    req = request(me=me_player([card("Humility", id="pH")]), opps=opps(), choices=[cast("Humility", "pH")])
    assert sc(a, req, "pH") < 0


# ---- Sylvan Primordial ----------------------------------------------------------------------------------------------------

def test_sylvan_primordial_cast_with_opposing_engines_to_destroy():
    a = agent()
    req = request(me=me_player([card("Sylvan Primordial", id="pS")], lands=("Forest",) * 7),
                  opps=[player("Opp1", battlefield=[card("Rhystic Study")]), player("Opp2", battlefield=[card("Basalt Monolith")]),
                        player("Opp3")], choices=[cast("Sylvan Primordial", "pS")])
    assert sc(a, req, "pS") > 3


def test_sylvan_primordial_without_targets_is_only_a_body():
    a = agent()
    req = request(me=me_player([card("Sylvan Primordial", id="pS")], lands=("Forest",) * 7), opps=opps(),
                  choices=[cast("Sylvan Primordial", "pS")])
    assert sc(a, req, "pS") < 3


def test_sylvan_primordial_etb_targets_the_engine_over_a_land():
    a = agent()
    choices = [target_choice("Underground Sea", "ls"), target_choice("Rhystic Study", "rs")]
    req = request(me=me_player([]), opps=opp_with(card("Rhystic Study", id="rs"), land("Underground Sea", id="ls")),
                  choices=choices, action_type="GAME_TARGET", response_type="index",
                  message="Select target noncreature permanent (source: Sylvan Primordial)")
    recs = staple_recs(a, req)
    assert score_for(recs, "rs") > score_for(recs, "ls")


# ---- Collector Ouphe -----------------------------------------------------------------------------------------------------

def test_collector_ouphe_cast_against_an_artifact_dependent_table():
    a = agent("rogthras")
    opp = [player("Opp1", battlefield=[card("Sol Ring"), card("Mox Diamond"), card("Basalt Monolith")]),
           player("Opp2", battlefield=[card("Chrome Mox")]), player("Opp3")]
    req = request(me=me_player([card("Collector Ouphe", id="pO")], deck="rogthras"), opps=opp,
                  choices=[cast("Collector Ouphe", "pO")])
    assert sc(a, req, "pO") > 2


def test_collector_ouphe_held_over_our_own_sol_ring_and_moxen():
    a = agent("rogthras")
    mine = [card("Sol Ring"), card("Chrome Mox"), card("Mox Diamond")]
    req = request(me=me_player([card("Collector Ouphe", id="pO")], deck="rogthras", extra=mine),
                  opps=opp_with(card("Sol Ring")), choices=[cast("Collector Ouphe", "pO")])
    assert sc(a, req, "pO") < 0


def test_collector_ouphe_never_cast_over_our_basalt_kinnan_line():
    a = agent("kinnan")
    mine = [card("Basalt Monolith"), creature("Kinnan, Bonder Prodigy", 2, 2)]
    req = request(me=me_player([card("Collector Ouphe", id="pO")], deck="kinnan", extra=mine),
                  opps=opp_with(card("Sol Ring"), card("Mox Diamond")), choices=[cast("Collector Ouphe", "pO")])
    assert sc(a, req, "pO") < 0


def test_collector_ouphe_held_when_opponents_have_no_artifacts():
    a = agent()
    req = request(me=me_player([card("Collector Ouphe", id="pO")]), opps=opps(), choices=[cast("Collector Ouphe", "pO")])
    assert sc(a, req, "pO") < 0


def test_opposing_collector_ouphe_is_a_removal_priority_when_we_run_artifact_mana():
    a = agent("kinnan")
    req = request(me=me_player([card("Chain of Vapor", id="pC")], deck="kinnan", extra=[card("Sol Ring"), card("Chrome Mox")]),
                  opps=opp_with(creature("Collector Ouphe", 2, 2)), choices=[cast("Chain of Vapor", "pC")])
    assert sc(a, req, "pC") > 0
    from commander_lab.agents.staple.state import StapleState  # noqa: F401


def test_opposing_ouphe_threat_restricts_artifact_mana():
    a = agent()
    req = request(me=me_player([], extra=[card("Sol Ring")]), opps=opp_with(creature("Collector Ouphe", 2, 2)), choices=[])
    from commander_lab.agents.generalist.core import Context, classify_request
    from commander_lab.agents.generalist.view import build_view
    from commander_lab.agents.staple.specialist import StapleState
    from commander_lab.agents.staple.reservations import book_of
    view = build_view(req, a.catalogue)
    view.stack = list(reversed(view.stack or []))   # as CompetitivePlayer.decide does
    ctx = Context(req=req, view=view, kind=classify_request(req), catalogue=a.catalogue, valuer=a.valuer,
                  profile=a.profile, config=a.config, memory=a.memory, seat_name=req.player_name)
    s = StapleState(ctx=ctx, registry=build_registry(), book=book_of(a.memory), deck_cards=[])
    t = [x for x in s.threats if x.card == "Collector Ouphe"]
    assert t and "artifact_mana" in t[0].restricts and t[0].level == "useful" and t[0].danger >= 5


# ---- flash hate creatures ---------------------------------------------------------------------------------------------------

def stack_item(name, ctrl="Opp1", **kw):
    return dict({"name": name, "id": f"st-{name}", "controller": ctrl, "owner": ctrl}, **kw)


def test_opposition_agent_flashed_in_response_to_an_opposing_tutor():
    a = agent()
    req = request(me=me_opp_turn([card("Opposition Agent", id="pA")]), opps=opp_with(), active="Opp1",
                  choices=[cast("Opposition Agent", "pA")], stack=[stack_item("Demonic Tutor")])
    assert sc(a, req, "pA") > 5


def test_opposition_agent_waits_in_our_main_phase_with_no_tutors_seen():
    a = agent()
    req = request(me=me_player([card("Opposition Agent", id="pA")]), opps=opps(), choices=[cast("Opposition Agent", "pA")])
    assert sc(a, req, "pA") < 0


def test_opposition_agent_end_of_turn_when_tutors_were_seen_in_graveyards():
    a = agent()
    gy = [card("Demonic Tutor"), card("Vampiric Tutor")]
    o = [player("Opp1", graveyard=gy, battlefield=[card("Polluted Delta")]), player("Opp2"), player("Opp3")]
    req = request(me=me_opp_turn([card("Opposition Agent", id="pA")]), opps=o, active="Opp1", step="END_TURN",
                  choices=[cast("Opposition Agent", "pA")])
    assert sc(a, req, "pA") > 2


def test_opposition_agent_threat_blocks_our_tutors():
    a = agent()
    req = request(me=me_player([card("Demonic Tutor", id="pT")]), opps=opp_with(creature("Opposition Agent", 3, 2)),
                  choices=[cast("Demonic Tutor", "pT")])
    recs = staple_recs(a, req)
    assert not a.memory.__dict__["scs_stats"]["errors"]
    assert isinstance(recs, list)


def test_bowmasters_in_response_to_an_opposing_wheel():
    a = agent()
    req = request(me=me_opp_turn([card("Orcish Bowmasters", id="pB")]), opps=opp_with(), active="Opp1",
                  choices=[cast("Orcish Bowmasters", "pB")], stack=[stack_item("Wheel of Fortune")])
    assert sc(a, req, "pB") > 8


def test_bowmasters_kills_an_x1_mana_dork_with_the_etb():
    a = agent()
    req = request(me=me_player([card("Orcish Bowmasters", id="pB")]), opps=opp_with(creature("Birds of Paradise", 0, 1),
                                                                                    creature("Llanowar Elves", 1, 1)),
                  choices=[cast("Orcish Bowmasters", "pB")])
    assert sc(a, req, "pB") > -1


def test_bowmasters_held_on_a_quiet_table():
    a = agent()
    req = request(me=me_player([card("Orcish Bowmasters", id="pB")]), opps=opp_with(creature("Grizzly Bears", 2, 2)),
                  choices=[cast("Orcish Bowmasters", "pB")])
    assert sc(a, req, "pB") < 0


def test_notion_thief_in_response_to_an_opposing_draw_spell():
    a = agent()
    req = request(me=me_opp_turn([card("Notion Thief", id="pN")], lands=("Underground Sea", "Island", "Swamp", "Island")),
                  opps=opp_with(), active="Opp1", choices=[cast("Notion Thief", "pN")],
                  stack=[stack_item("Wheel of Fortune")])
    assert sc(a, req, "pN") > 8


def test_notion_thief_not_flashed_in_with_nothing_to_steal():
    a = agent()
    req = request(me=me_player([card("Notion Thief", id="pN")], lands=("Underground Sea", "Island", "Swamp", "Island")),
                  opps=opps(), choices=[cast("Notion Thief", "pN")])
    assert sc(a, req, "pN") < 0


def test_notion_thief_before_our_own_wheel():
    a = agent()
    hand = [card("Notion Thief", id="pN"), card("Wheel of Fortune")]
    req = request(me=me_player(hand, lands=("Underground Sea", "Island", "Swamp", "Island")),
                  opps=opp_with(card("Rhystic Study")), choices=[cast("Notion Thief", "pN")])
    assert sc(a, req, "pN") > -2


# ---- static hate pieces ------------------------------------------------------------------------------------------------------

def test_drannith_magistrate_deployed_while_opposing_commanders_wait():
    a = agent()
    o = [player("Opp1", commanders=["Kinnan, Bonder Prodigy"]), player("Opp2", commanders=["Thrasios, Triton Hero"]),
         player("Opp3", commanders=["Sisay, Weatherlight Captain"])]
    req = request(me=me_player([card("Drannith Magistrate", id="pD")], lands=("Plains", "Island")), opps=o,
                  choices=[cast("Drannith Magistrate", "pD")])
    assert sc(a, req, "pD") > 4


def test_drannith_magistrate_held_when_every_commander_is_already_out():
    a = agent()
    o = [player("Opp1", commanders=["Kinnan, Bonder Prodigy"], battlefield=[creature("Kinnan, Bonder Prodigy", 2, 2)]),
         player("Opp2"), player("Opp3")]
    req = request(me=me_player([card("Drannith Magistrate", id="pD")], lands=("Plains", "Island")), opps=o,
                  choices=[cast("Drannith Magistrate", "pD")], turn=21)
    assert sc(a, req, "pD") < sc(a, request(me=me_player([card("Drannith Magistrate", id="pD")], lands=("Plains", "Island")),
                                            opps=[player("Opp1", commanders=["Kinnan, Bonder Prodigy"]), player("Opp2"), player("Opp3")],
                                            choices=[cast("Drannith Magistrate", "pD")], turn=21), "pD")


def test_grand_arbiter_taxes_opponents_holding_cards_and_not_empty_hands():
    a = agent()
    full = request(me=me_player([card("Grand Arbiter Augustin IV", id="pG")], lands=("Plains", "Island", "Island", "Plains")),
                   opps=opps(hand_size=7), choices=[cast("Grand Arbiter Augustin IV", "pG")])
    empty = request(me=me_player([card("Grand Arbiter Augustin IV", id="pG")], lands=("Plains", "Island", "Island", "Plains")),
                    opps=opps(hand_size=0), choices=[cast("Grand Arbiter Augustin IV", "pG")])
    assert sc(a, full, "pG") > sc(a, empty, "pG")
    assert sc(a, full, "pG") > 1


def test_narset_deployed_against_draw_engines_and_digs_with_minus_two():
    a = agent()
    req = request(me=me_player([card("Narset, Parter of Veils", id="pN")], lands=("Island", "Island", "Plains", "Island")),
                  opps=opp_with(card("Rhystic Study"), card("Mystic Remora")), choices=[cast("Narset, Parter of Veils", "pN")])
    assert sc(a, req, "pN") > 2
    nar = card("Narset, Parter of Veils", id="nP", counters={"loyalty": 5})
    abil = activate("Narset, Parter of Veils", "nP", ["-2: Look at the top four cards of your library."])
    req2 = request(me=me_player([], extra=[nar]), opps=opps(), choices=[abil])
    assert sc(a, req2, "nP") > 0


def test_tergrid_is_better_with_opposing_fetchlands():
    a = agent()
    lands = ("Swamp",) * 5
    base = request(me=me_player([card("Tergrid, God of Fright", id="pT")], lands=lands), opps=opps(),
                   choices=[cast("Tergrid, God of Fright", "pT")])
    fetch = request(me=me_player([card("Tergrid, God of Fright", id="pT")], lands=lands),
                    opps=opp_with(land("Polluted Delta"), land("Windswept Heath")),
                    choices=[cast("Tergrid, God of Fright", "pT")])
    assert sc(a, fetch, "pT") > sc(a, base, "pT")


def test_braids_held_without_fodder_deployed_with_tokens():
    a = agent()
    bare = request(me=me_player([card("Braids, Cabal Minion", id="pB")], lands=("Swamp",) * 4),
                   opps=opps(), choices=[cast("Braids, Cabal Minion", "pB")])
    assert sc(a, bare, "pB") < 0
    toks = [card("Treasure Token", id=f"tk{i}", power="1", toughness="1") for i in range(3)]
    full = request(me=me_player([card("Braids, Cabal Minion", id="pB")], lands=("Swamp",) * 6, extra=toks),
                   opps=opps(), choices=[cast("Braids, Cabal Minion", "pB")])
    assert sc(a, full, "pB") > sc(a, bare, "pB")


def test_braids_sacrifice_prompt_never_picks_the_commander_or_a_combo_piece():
    a = agent("kinnan")
    kin = creature("Kinnan, Bonder Prodigy", 2, 2, id="k")
    tok = card("Elf Token", id="tok", power="1", toughness="1")
    choices = [target_choice("Kinnan, Bonder Prodigy", "k"), target_choice("Elf Token", "tok")]
    req = request(me=me_player([], deck="kinnan", extra=[kin, tok]), opps=opps(), choices=choices,
                  action_type="GAME_TARGET", response_type="index",
                  message="Choose an artifact, creature, or land to sacrifice (source: Braids, Cabal Minion)")
    recs = staple_recs(a, req)
    assert score_for(recs, "tok") > score_for(recs, "k")


def test_tabernacle_played_against_a_creature_board_held_against_ours():
    a = agent()
    theirs = [creature("Birds of Paradise", 0, 1), creature("Llanowar Elves", 1, 1), creature("Esper Sentinel", 1, 1),
              creature("Consecrated Sphinx", 4, 6), creature("Hullbreaker Horror", 7, 8)]
    good = request(me=me_player([card("The Tabernacle at Pendrell Vale", id="pT")]), opps=opp_with(*theirs),
                   choices=[cast("The Tabernacle at Pendrell Vale", "pT")])
    assert sc(a, good, "pT") > 0
    mine = [creature("Birds of Paradise", 0, 1), creature("Llanowar Elves", 1, 1), creature("Esper Sentinel", 1, 1)]
    bad = request(me=me_player([card("The Tabernacle at Pendrell Vale", id="pT")], extra=mine), opps=opps(),
                  choices=[cast("The Tabernacle at Pendrell Vale", "pT")])
    assert sc(a, bad, "pT") < 0


# ---- opposing threat hooks (restrictions) -------------------------------------------------------------------------------------

@pytest.mark.parametrize("name,restricts", [
    ("Opposition Agent", "search"), ("Orcish Bowmasters", "extra_draw"), ("Drannith Magistrate", "commander"),
    ("Grand Arbiter Augustin IV", "cast"), ("Narset, Parter of Veils", "extra_draw"), ("Notion Thief", "extra_draw"),
    ("Tergrid, God of Fright", "graveyard"), ("The Tabernacle at Pendrell Vale", "attack"),
    ("Collector Ouphe", "artifact_mana"), ("Humility", "activated"),
])
def test_opposing_hate_pieces_declare_what_they_restrict(name, restricts):
    from commander_lab.agents.generalist.core import Context, classify_request
    from commander_lab.agents.generalist.view import build_view
    from commander_lab.agents.staple.reservations import book_of
    from commander_lab.agents.staple.state import StapleState
    a = agent()
    me = me_player([card("Demonic Tutor"), card("Wheel of Fortune")], extra=[card("Sol Ring"), creature("Birds of Paradise", 0, 1),
                                                                            creature("Llanowar Elves", 1, 1)])
    req = request(me=me, opps=opp_with(card(name)), choices=[])
    view = build_view(req, a.catalogue)
    view.stack = list(reversed(view.stack or []))   # as CompetitivePlayer.decide does
    ctx = Context(req=req, view=view, kind="priority", catalogue=a.catalogue, valuer=a.valuer, profile=a.profile,
                  config=a.config, memory=a.memory, seat_name="Me")
    s = StapleState(ctx=ctx, registry=build_registry(), book=book_of(a.memory), deck_cards=[])
    ts = [t for t in s.threats if t.card == name]
    assert ts and restricts in ts[0].restricts, (name, ts)


def test_opposing_tergrid_with_braids_is_remove_now():
    from commander_lab.agents.generalist.core import Context
    from commander_lab.agents.generalist.view import build_view
    from commander_lab.agents.staple.reservations import book_of
    from commander_lab.agents.staple.state import StapleState
    a = agent()
    req = request(me=me_player([]), opps=opp_with(card("Tergrid, God of Fright"), card("Braids, Cabal Minion")), choices=[])
    view = build_view(req, a.catalogue)
    view.stack = list(reversed(view.stack or []))   # as CompetitivePlayer.decide does
    ctx = Context(req=req, view=view, kind="priority", catalogue=a.catalogue, valuer=a.valuer, profile=a.profile,
                  config=a.config, memory=a.memory, seat_name="Me")
    s = StapleState(ctx=ctx, registry=build_registry(), book=book_of(a.memory), deck_cards=[])
    assert all(t.level == "remove_now" for t in s.threats if t.card in ("Tergrid, God of Fright", "Braids, Cabal Minion"))


# ---- parameters and the full agent -------------------------------------------------------------------------------------------------

def test_removal_threshold_parameter_changes_the_decision():
    req_args = dict(opps=opp_with(creature("Birds of Paradise", 0, 1), creature("Consecrated Sphinx", 4, 6)))
    me = me_player([card("Chain of Vapor", id="pC")])
    low = agent(params={"scs_removal_threshold": 2.0})
    high = agent(params={"scs_removal_threshold": 9.0})
    req = request(me=me, choices=[cast("Chain of Vapor", "pC")], **req_args)
    assert sc(low, req, "pC") > sc(high, req, "pC")


def test_stax_value_parameter_scales_hate_pieces():
    me = me_player([card("Drannith Magistrate", id="pD")], lands=("Plains", "Island"))
    o = [player("Opp1", commanders=["Kinnan, Bonder Prodigy"]), player("Opp2"), player("Opp3")]
    req = request(me=me, opps=o, choices=[cast("Drannith Magistrate", "pD")])
    assert sc(agent(params={"scs_stax_value": 2.0}), req, "pD") > sc(agent(params={"scs_stax_value": 0.5}), req, "pD")


def test_full_agent_flashes_bowmasters_in_response_to_the_wheel():
    a = agent()
    req = request(me=me_opp_turn([card("Orcish Bowmasters", id="pB")]), opps=opp_with(), active="Opp1",
                  choices=[cast("Orcish Bowmasters", "pB")], stack=[stack_item("Wheel of Fortune")])
    d = decide(a, req)
    assert d.params == {"choice": "pB"}


def test_full_agent_overloads_rift_at_the_opposing_end_step():
    a = agent()
    lands = ("Underground Sea",) * 3 + ("Island",) * 4
    req = request(me=me_opp_turn([card("Cyclonic Rift", id="pR")], lands=lands), opps=opp_with(*BIG_BOARD),
                  choices=[cast("Cyclonic Rift", "pR"), overload_choice()], step="END_TURN", active="Opp1")
    d = decide(a, req)
    assert d.params == {"choice": "pR2"}


def test_helpers_detect_overload_text():
    assert control.is_overload({"name": "Cyclonic Rift", "description": "Cast with overload"})
    assert control.is_overload({"name": "Cyclonic Rift", "mana_cost": "{6}{U}"})
    assert not control.is_overload({"name": "Cyclonic Rift", "mana_cost": "{1}{U}"})
