"""SCS-001 card-advantage / tutor / life-economy advisers (Agent C). All scenarios are MOCKED.

Checkpoint coverage: registration of all 27 cards plus behaviour tests for the engines, life cards and tutors written
so far; the remaining per-card tests are listed in the agent report.
"""

from __future__ import annotations

import pytest

from commander_lab.agents.generalist.core import Context, classify_request
from commander_lab.agents.generalist.view import build_view
from commander_lab.agents.staple import build_registry
from commander_lab.agents.staple.categories import cards as C
from commander_lab.agents.staple.reservations import book_of
from commander_lab.agents.staple.state import StapleState
from tests.staple_fixtures import (CAT, activate, agent, card, cast, creature, decide, land, me_player, opps, player,
                                   request, score_for, staple_recs, target_choice)

pytestmark = pytest.mark.skipif(not CAT.exists(), reason="catalogue not built")

MINE = ["Rhystic Study", "Mystic Remora", "Esper Sentinel", "Necropotence", "Ad Nauseam", "Bolas's Citadel",
        "The One Ring", "Griselbrand", "Faerie Mastermind", "Borne Upon a Wind", "Demonic Tutor", "Vampiric Tutor",
        "Imperial Seal", "Mystical Tutor", "Enlightened Tutor", "Worldly Tutor", "Gamble", "Beseech the Mirror",
        "Wishclaw Talisman", "Intuition", "Gifts Ungiven", "Entomb", "Survival of the Fittest", "Natural Order",
        "Chord of Calling", "Nature's Rhythm", "Crop Rotation"]


def best(recs):
    return max(recs, key=lambda r: r.score).action if recs else None


def opp_turn(me):
    me["is_active"] = False
    return me


def state_for(a, req):
    view = build_view(req, a.catalogue)
    ctx = Context(req=req, view=view, kind=classify_request(req), catalogue=a.catalogue, valuer=a.valuer,
                  profile=a.profile, config=a.config, memory=a.memory, seat_name=req.player_name)
    try:
        ctx.cedh = a._cedh_state(view)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        ctx.cedh = None  # type: ignore[attr-defined]
    return StapleState(ctx=ctx, registry=build_registry(), book=book_of(a.memory), deck_cards=list(a.deck_cards))


def test_all_27_cards_have_an_explicit_adviser():
    reg = build_registry()
    for n in MINE:
        r = reg.registration(n)
        assert r is not None and r.summary and r.kind in ("bespoke", "parameterised"), n


# ---- recurring engines -------------------------------------------------------------------------------------------

def test_rhystic_study_is_cast_early_and_less_so_late():
    a = agent()
    h = [card("Rhystic Study", id="pR")]
    early = request(me=me_player(h), opps=opps(hand_size=5), choices=[cast("Rhystic Study", "pR")], turn=2)
    late = request(me=me_player(h), opps=opps(hand_size=5), choices=[cast("Rhystic Study", "pR")], turn=30)
    assert score_for(staple_recs(a, early), "pR") > score_for(staple_recs(a, late), "pR") > 0


def test_rhystic_accepts_our_draw_but_not_under_bowmasters_at_low_life():
    a = agent()
    msg = "Draw a card (Rhystic Study) (source: Rhystic Study)"
    req = request(me=me_player([]), opps=opps(), response_type="boolean", action_type="GAME_ASK", message=msg)
    assert best(staple_recs(a, req)) == {"choice": "yes"}
    bow = opps()
    bow[0]["battlefield"] = [creature("Orcish Bowmasters", 1, 1)]
    req2 = request(me=me_player([], life=5), opps=bow, response_type="boolean", action_type="GAME_ASK", message=msg)
    assert best(staple_recs(a, req2)) == {"choice": "no"}


def test_opposing_rhystic_tax_paid_with_idle_mana_declined_when_needed():
    a = agent()
    msg = "Pay {1}? (source: Rhystic Study)"
    stack = [{"owner": "Opp1", "name": "Rhystic Study"}]
    o = opps(hand_size=4)
    o[0]["battlefield"] = [card("Rhystic Study", id="oR")]
    idle = request(me=me_player([], lands=("Island", "Island", "Swamp", "Swamp")), opps=o, response_type="boolean",
                   action_type="GAME_ASK", message=msg, stack=stack)
    assert best(staple_recs(a, idle)) == {"choice": "yes"}
    busy = request(me=me_player([card("Demonic Tutor", id="pT")], lands=("Underground Sea", "Island")), opps=o,
                   response_type="boolean", action_type="GAME_ASK", message=msg, stack=stack)
    assert best(staple_recs(a, busy)) == {"choice": "no"}


def test_remora_cast_early_not_late_and_upkeep_cap():
    a = agent()
    h = [card("Mystic Remora", id="pM")]
    early = request(me=me_player(h), opps=opps(hand_size=5), choices=[cast("Mystic Remora", "pM")], turn=2)
    late = request(me=me_player(h), opps=opps(hand_size=5), choices=[cast("Mystic Remora", "pM")], turn=40)
    assert score_for(staple_recs(a, early), "pM") > 5 > score_for(staple_recs(a, late), "pM")
    me = me_player([], lands=("Island",) * 8, extra=[card("Mystic Remora", id="mR")])
    pay1 = request(me=me, opps=opps(hand_size=5), response_type="boolean", action_type="GAME_ASK",
                   message="Pay {1}? (source: Mystic Remora)", step="UPKEEP")
    assert best(staple_recs(a, pay1)) == {"choice": "yes"}
    pay6 = request(me=me, opps=opps(hand_size=5), response_type="boolean", action_type="GAME_ASK",
                   message="Pay {1}{1}{1}{1}{1}{1}? (source: Mystic Remora)", step="UPKEEP")
    assert best(staple_recs(a, pay6)) == {"choice": "no"}


def test_esper_sentinel_deployed_early_and_flagged_when_opposing():
    a = agent()
    req = request(me=me_player([card("Esper Sentinel", id="pE")]), opps=opps(hand_size=5),
                  choices=[cast("Esper Sentinel", "pE")], turn=1)
    assert score_for(staple_recs(a, req), "pE") > 4
    o = opps(hand_size=5)
    o[0]["battlefield"] = [card("Esper Sentinel", id="oE")]
    st = state_for(a, request(me=me_player([]), opps=o, choices=[]))
    assert any(t.card == "Esper Sentinel" and "noncreature" in t.restricts for t in st.threats)


def test_faerie_mastermind_flashes_in_at_their_end_step():
    a = agent()
    h = [card("Faerie Mastermind", id="pF")]
    ch = [cast("Faerie Mastermind", "pF")]
    end = request(me=opp_turn(me_player(h)), opps=opps(), choices=ch, step="END_TURN", active="Opp1")
    main = request(me=me_player(h), opps=opps(), choices=ch)
    assert score_for(staple_recs(a, end), "pF") > 5 > score_for(staple_recs(a, main), "pF")


# ---- life economy ---------------------------------------------------------------------------------------------------

def _necro_req(life=30, hand=(), lands=("Island",) * 3, step="PRECOMBAT_MAIN", active=True, opp_bf=None):
    me = me_player(list(hand), lands=lands, extra=[card("Necropotence", id="pN")], life=life)
    o = opps()
    if opp_bf:
        o[0]["battlefield"] = opp_bf
    if not active:
        opp_turn(me)
    ab = activate("Necropotence", "pN", ["Pay 1 life: Exile the top card of your library face down."])
    return request(me=me, opps=o, choices=[ab], step=step, active=None if active else "Opp1")


def test_necropotence_pays_in_main_phase_with_room():
    a = agent()
    assert score_for(staple_recs(a, _necro_req(hand=[card("Sol Ring", id="h1")])), "pN") > 5


def test_necropotence_never_below_life_floor_and_raised_by_aggressive_board():
    a = agent()
    assert score_for(staple_recs(a, _necro_req(life=10)), "pN") <= -30
    big = [creature("Hydra", 20, 20)]
    assert score_for(staple_recs(a, _necro_req(life=23, opp_bf=big)), "pN") <= -30


def test_necropotence_not_with_a_full_hand_or_on_their_turn():
    a = agent()
    full = [card("Force of Will", id=f"h{i}") for i in range(7)]
    assert score_for(staple_recs(a, _necro_req(hand=full, lands=())), "pN") < 0
    assert score_for(staple_recs(a, _necro_req(step="END_TURN", active=False)), "pN") < 0


def test_necropotence_cast_early_but_not_at_low_life():
    a = agent()
    h = [card("Necropotence", id="pN")]
    ok = request(me=me_player(h, lands=("Swamp",) * 3), opps=opps(), choices=[cast("Necropotence", "pN")], turn=2)
    low = request(me=me_player(h, lands=("Swamp",) * 3, life=11), opps=opps(), choices=[cast("Necropotence", "pN")], turn=2)
    assert score_for(staple_recs(a, ok), "pN") >= 7 > 0 > score_for(staple_recs(a, low), "pN")


AD = ("Reveal the top card of your library and put that card into your hand? You lose life equal to its mana value. "
      "(source: Ad Nauseam)")


def _ad_req(life=40, hand=(), library=60):
    return request(me=me_player(list(hand), life=life, library=library), opps=opps(), response_type="boolean",
                   action_type="GAME_ASK", message=AD, stack=[{"owner": "Me", "name": "Ad Nauseam"}])


def test_ad_nauseam_continues_at_high_life_and_stops_at_low_life():
    a = agent()
    assert best(staple_recs(a, _ad_req())) == {"choice": "yes"}
    assert best(staple_recs(a, _ad_req(life=7))) == {"choice": "no"}


def test_ad_nauseam_stops_when_the_win_is_in_hand_and_overrides_cca():
    a = agent()
    hand = [card("Thassa's Oracle", id="pO"), card("Demonic Consultation", id="pD")]
    req = _ad_req(hand=hand)
    assert best(staple_recs(a, req)) == {"choice": "no"}
    assert decide(a, req).params == {"choice": "no"}


def test_ad_nauseam_stops_when_the_next_reveal_could_kill():
    a = agent(extra_cards=["Griselbrand"], params={"scs_ad_nauseam_life_floor": 0.0})
    assert best(staple_recs(a, _ad_req(life=8))) == {"choice": "no"}


def test_ad_nauseam_cast_needs_life():
    a = agent()
    h = [card("Ad Nauseam", id="pA")]
    ch = [cast("Ad Nauseam", "pA")]
    rich = request(me=me_player(h, lands=("Swamp",) * 8, life=40), opps=opps(), choices=ch)
    poor = request(me=me_player(h, lands=("Swamp",) * 8, life=15), opps=opps(), choices=ch)
    assert score_for(staple_recs(a, rich), "pA") > 0 > score_for(staple_recs(a, poor), "pA")


def test_griselbrand_draws_seven_only_with_life_to_spare():
    a = agent()

    def req(life, library=60, bf=None):
        me = me_player([], extra=[card("Griselbrand", id="pG")], life=life, library=library)
        o = opps()
        if bf:
            o[0]["battlefield"] = bf
        return request(me=me, opps=o, choices=[activate("Griselbrand", "pG", ["Pay 7 life: Draw seven cards."])])
    assert score_for(staple_recs(a, req(30)), "pG") > 5
    assert score_for(staple_recs(a, req(12)), "pG") <= -30
    assert score_for(staple_recs(a, req(30, library=5)), "pG") < 0
    assert score_for(staple_recs(a, req(30, bf=[creature("Orcish Bowmasters")])), "pG") < 0


def test_opposing_griselbrand_is_imminent():
    a = agent()
    o = opps()
    o[0]["battlefield"] = [creature("Griselbrand", 7, 7)]
    st = state_for(a, request(me=me_player([]), opps=o, choices=[]))
    assert any(t.card == "Griselbrand" and t.level == "imminent" for t in st.threats)


def test_one_ring_burden_stops_at_the_life_floor():
    a = agent()

    def req(life, counters):
        ring = card("The One Ring", id="pR", counters={"burden": counters})
        return request(me=me_player([], extra=[ring], life=life), opps=opps(),
                       choices=[activate("The One Ring", "pR", ["{T}, Put a burden counter on The One Ring: draw"])])
    assert score_for(staple_recs(a, req(40, 0)), "pR") > 0
    assert score_for(staple_recs(a, req(16, 4)), "pR") < 0


def test_bolas_citadel_sacrifice_only_when_it_wins():
    a = agent()
    perms = [card("Sol Ring", id=f"x{i}") for i in range(9)] + [card("Bolas's Citadel", id="pC")]
    ab = activate("Bolas's Citadel", "pC", ["{T}, Sacrifice ten nonland permanents: Each opponent loses 10 life."])
    low = [player("Opp1", life=8), player("Opp2", life=8), player("Opp3", life=8)]
    win = request(me=me_player([], extra=perms), opps=low, choices=[ab])
    no = request(me=me_player([], extra=perms), opps=opps(), choices=[ab])
    assert score_for(staple_recs(a, win), "pC") >= 30 > 0 > score_for(staple_recs(a, no), "pC")


# ---- tutors -------------------------------------------------------------------------------------------------------------

def _search(msg_src, names):
    return [{"name": n, "target_type": "card", "index": i, "id": f"pL{i}"} for i, n in enumerate(names)]


def test_demonic_tutor_with_oracle_in_hand_is_a_winning_cast_and_cca_owns_the_pick():
    a = agent()
    hand = [card("Thassa's Oracle", id="pO"), card("Demonic Tutor", id="pT")]
    req = request(me=me_player(hand, lands=("Underground Sea", "Island", "Swamp", "Swamp")), opps=opps(),
                  choices=[cast("Demonic Tutor", "pT")])
    assert score_for(staple_recs(a, req), "pT") >= 12
    lib = _search("", ["Sol Ring", "Demonic Consultation", "Force of Will"])
    tgt = request(me=me_player([hand[0]]), opps=opps(), response_type="index", action_type="GAME_TARGET",
                  message="Select a card (source: Demonic Tutor)", choices=lib,
                  stack=[{"owner": "Me", "name": "Demonic Tutor"}])
    assert staple_recs(a, tgt) == []          # deferred to CCA-001's cedh_target


def test_cca_ownership_branches():
    a = agent()
    owned = request(me=me_player([card("Thassa's Oracle", id="pO")]), opps=opps(), choices=[])
    assert C._cca_owns_tutor_target(state_for(a, owned), "Demonic Tutor") is True
    assert C._cca_owns_tutor_target(state_for(a, owned), "Enlightened Tutor") is False   # cannot find Oracle/Consultation

    class NoCca:
        cedh = None
    assert C._cca_owns_tutor_target(NoCca(), "Demonic Tutor") is False

    class NoBest:
        cedh = object()

        @staticmethod
        def best_line():
            return None
    assert C._cca_owns_tutor_target(NoBest(), "Demonic Tutor") is False


def test_enlightened_tutor_uses_staple_priorities_when_cca_cannot_help():
    a = agent()
    lib = _search("", ["Sol Ring", "Rhystic Study", "Underworld Breach"])
    tgt = request(me=me_player([], lands=("Plains",)), opps=opps(), response_type="index", action_type="GAME_TARGET",
                  message="Select a card (source: Enlightened Tutor)", choices=lib, turn=2,
                  stack=[{"owner": "Me", "name": "Enlightened Tutor"}])
    recs = staple_recs(a, tgt)
    assert recs and all(r.score <= 12 for r in recs)
    top = max(recs, key=lambda r: r.score).action["choice"]
    assert top in ("pL0", "pL1")            # mana or engine, never the documented-line piece Breach
    st = state_for(a, tgt)
    assert C.top_known(st) in ("Sol Ring", "Rhystic Study")


def test_vampiric_waits_for_their_end_step_and_imperial_seal_is_sorcery_speed():
    a = agent()
    h = [card("Vampiric Tutor", id="pV"), card("Imperial Seal", id="pS")]
    ch = [cast("Vampiric Tutor", "pV"), cast("Imperial Seal", "pS")]
    main = request(me=me_player(h), opps=opps(), choices=ch)
    end = request(me=opp_turn(me_player(h)), opps=opps(), choices=ch, step="END_TURN", active="Opp1")
    assert score_for(staple_recs(a, main), "pV") < score_for(staple_recs(a, end), "pV")
    assert score_for(staple_recs(a, main), "pS") > 0
    assert score_for(staple_recs(a, end), "pS") < 0


def test_vampiric_not_at_low_life():
    a = agent()
    req = request(me=opp_turn(me_player([card("Vampiric Tutor", id="pV")], life=5)), opps=opps(),
                  choices=[cast("Vampiric Tutor", "pV")], step="END_TURN", active="Opp1")
    assert score_for(staple_recs(a, req), "pV") < 0


def test_gamble_avoided_with_key_cards_in_hand_ok_with_spare_lands():
    a = agent()
    keyed = [card("Gamble", id="pG"), card("Thassa's Oracle", id="pO"), card("Demonic Consultation", id="pD"),
             card("Force of Will", id="pF")]
    spare = [card("Gamble", id="pG")] + [card("Island", id=f"l{i}", is_land=True) for i in range(5)]
    ch = [cast("Gamble", "pG")]
    lands = ("Mountain", "Island", "Island", "Island")
    r1 = request(me=me_player(keyed, lands=lands), opps=opps(), choices=ch)
    r2 = request(me=me_player(spare, lands=lands), opps=opps(), choices=ch)
    assert score_for(staple_recs(a, r1), "pG") < score_for(staple_recs(a, r2), "pG")
    assert score_for(staple_recs(a, r1), "pG") < 0 or score_for(staple_recs(a, r1), "pG") < 12


def test_wishclaw_only_when_it_wins():
    a = agent()
    ab = activate("Wishclaw Talisman", "pW", ["{1}, {T}: Search your library for a card, put it into your hand"])
    winning = request(me=me_player([card("Thassa's Oracle", id="pO")], lands=("Underground Sea", "Island", "Swamp", "Swamp"),
                                   extra=[card("Wishclaw Talisman", id="pW")]), opps=opps(), choices=[ab])
    losing = request(me=me_player([], lands=("Island",), extra=[card("Wishclaw Talisman", id="pW")]), opps=opps(),
                     choices=[ab])
    assert score_for(staple_recs(a, losing), "pW") < 0
    assert score_for(staple_recs(a, winning), "pW") > score_for(staple_recs(a, losing), "pW")


def test_pile_guarantee_is_the_worst_case(monkeypatch):
    reg = build_registry()
    gifts, intuition = reg.get("Gifts Ungiven"), reg.get("Intuition")
    pool = [C.Cand("A", 12.0, "win", ""), C.Cand("B", 8.0, "piece", ""), C.Cand("C", 2.0, "other", ""),
            C.Cand("D", 2.0, "other", "")]
    assert intuition._guarantee(pool) == (2.0, pool[:3])
    assert gifts._guarantee(pool)[0] == 2.0
    pool2 = [C.Cand(n, v, "piece", "") for n, v in (("A", 10.0), ("B", 9.0), ("C", 8.0), ("D", 7.0))]
    assert intuition._guarantee(pool2)[0] == 8.0
    assert gifts._guarantee(pool2)[0] == 7.5


def test_gifts_pile_prompt_prefers_pieces_and_chained_tutors():
    a = agent()
    names = ["Demonic Consultation", "Tainted Pact", "Sol Ring", "Mana Vault", "Demonic Tutor"]
    req = request(me=me_player([card("Thassa's Oracle", id="pO")], lands=("Island",) * 4 + ("Swamp",) * 2), opps=opps(),
                  response_type="index", action_type="GAME_TARGET", message="Select a card to reveal (source: Gifts Ungiven)",
                  choices=_search("", names), stack=[{"owner": "Me", "name": "Gifts Ungiven"}])
    recs = {r.action["choice"]: r.score for r in staple_recs(a, req)}
    assert recs["pL0"] > recs["pL3"] and recs["pL1"] > recs["pL3"] and recs["pL4"] > recs["pL3"]


def test_entomb_needs_a_reanimation_plan_and_picks_griselbrand():
    a = agent(extra_cards=["Griselbrand", "Animate Dead"])
    ch = [cast("Entomb", "pE")]
    plan = request(me=me_player([card("Entomb", id="pE"), card("Animate Dead", id="pA", mana_cost="{1}{B}")]),
                   opps=opps(), choices=ch)
    none = request(me=me_player([card("Entomb", id="pE")]), opps=opps(), choices=ch)
    assert score_for(staple_recs(a, plan), "pE") > 5
    assert score_for(staple_recs(agent(), none), "pE") < 0          # no reanimation spell anywhere in the deck
    tgt = request(me=me_player([card("Animate Dead", id="pA")]), opps=opps(), response_type="index",
                  action_type="GAME_TARGET", message="Select a card (source: Entomb)",
                  choices=_search("", ["Sol Ring", "Griselbrand"]), stack=[{"owner": "Me", "name": "Entomb"}])
    assert max(staple_recs(a, tgt), key=lambda r: r.score).action == {"choice": "pL1"}


def test_natural_order_needs_green_creature_and_fetches_the_best_green_creature(monkeypatch):
    monkeypatch.setattr(C, "_cca_owns_tutor_target", lambda s, t: False)
    a = agent(extra_cards=["Sylvan Primordial", "Birds of Paradise"])
    h = [card("Natural Order", id="pN")]
    ch = [cast("Natural Order", "pN")]
    no = request(me=me_player(h, lands=("Forest",) * 4), opps=opps(), choices=ch)
    yes = request(me=me_player(h, lands=("Forest",) * 4, extra=[creature("Birds of Paradise", 0, 1)]), opps=opps(),
                  choices=ch)
    assert score_for(staple_recs(a, no), "pN") < 0 < score_for(staple_recs(a, yes), "pN")
    tgt = request(me=me_player([], extra=[creature("Birds of Paradise", 0, 1)]), opps=opps(), response_type="index",
                  action_type="GAME_TARGET", message="Select up to one green creature card (source: Natural Order)",
                  choices=_search("", ["Birds of Paradise", "Sylvan Primordial"]),
                  stack=[{"owner": "Me", "name": "Natural Order"}])
    assert max(staple_recs(a, tgt), key=lambda r: r.score).action == {"choice": "pL1"}


def test_crop_rotation_never_sacrifices_the_cradle():
    a = agent()
    me = me_player([], lands=("Forest",), extra=[land("Gaea's Cradle", id="pC"), land("Forest", id="pF", tapped=True)])
    req = request(me=me, opps=opps(), response_type="index", action_type="GAME_TARGET",
                  message="Select a land to sacrifice (source: Crop Rotation)",
                  choices=[target_choice("Gaea's Cradle", "pC"), target_choice("Forest", "pF")],
                  stack=[{"owner": "Me", "name": "Crop Rotation"}])
    assert max(staple_recs(a, req), key=lambda r: r.score).action == {"choice": "pF"}


def test_borne_upon_a_wind_wasted_in_main_phase():
    a = agent()
    h = [card("Borne Upon a Wind", id="pB")]
    ch = [cast("Borne Upon a Wind", "pB")]
    main = request(me=me_player(h), opps=opps(), choices=ch)
    end = request(me=opp_turn(me_player(h)), opps=opps(), choices=ch, step="END_TURN", active="Opp1")
    assert score_for(staple_recs(a, main), "pB") < 0 < score_for(staple_recs(a, end), "pB")
