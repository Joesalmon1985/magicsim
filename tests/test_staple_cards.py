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
    view.stack = list(reversed(view.stack or []))   # as CompetitivePlayer.decide does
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


# ======================================================================================================================
# Agent C2 additions: every card gets an appropriate-use and an inappropriate-use test; shared tutor-target behaviour;
# life floors; full decide() scenarios. Wording cited from the XMage Java sources is listed in docs/staple/cards/cards.md.
# ======================================================================================================================

def end_step(me, **kw):
    return request(me=opp_turn(me), step="END_TURN", active="Opp1", **kw)


def no_cedh(a, monkeypatch):
    """An agent whose CCA state is unavailable (s.cedh is None), so staple priorities must carry the tutor choice."""
    def boom(view):
        raise RuntimeError("no cedh state")
    monkeypatch.setattr(a, "_cedh_state", boom)
    return a


def target_req(source, names, *, me=None, deck="bluefarm", turn=2, message=None):
    return request(me=me or me_player([], lands=("Plains",), deck=deck), opps=opps(), response_type="index",
                   action_type="GAME_TARGET", message=message or f"Select a card (source: {source})",
                   choices=_search("", names), turn=turn, stack=[{"owner": "Me", "name": source}])


# ---- Mystical Tutor / Worldly Tutor ---------------------------------------------------------------------------------

def test_mystical_tutor_waits_for_their_end_step_and_does_not_count_itself_as_a_cantrip():
    a = agent()
    h = [card("Mystical Tutor", id="pM"), card("Thassa's Oracle", id="pO")]
    ch = [cast("Mystical Tutor", "pM")]
    lands = ("Underground Sea", "Island", "Swamp")
    main = staple_recs(a, request(me=me_player(h, lands=lands), opps=opps(), choices=ch))
    end = staple_recs(a, end_step(me_player(h, lands=lands), opps=opps(), choices=ch))
    assert main and end
    assert score_for(end, "pM") >= 10                     # Demonic Consultation to the top wins next draw
    assert score_for(main, "pM") < 0                      # sorcery-speed use wastes the instant; it is not a cantrip itself


def test_mystical_tutor_only_finds_instants_and_sorceries(monkeypatch):
    monkeypatch.setattr(C, "_cca_owns_tutor_target", lambda s, t: False)
    a = agent()
    req = target_req("Mystical Tutor", ["Sol Ring", "Force of Will", "Demonic Consultation"])
    scores = {r.action["choice"]: r.score for r in staple_recs(a, req)}
    assert scores["pL0"] <= -12 < scores["pL2"] < scores["pL1"]


def test_worldly_tutor_end_step_cast_and_creature_only_target(monkeypatch):
    monkeypatch.setattr(C, "_cca_owns_tutor_target", lambda s, t: False)
    a = agent("sisay")
    h = [card("Worldly Tutor", id="pW")]
    ch = [cast("Worldly Tutor", "pW")]
    me = me_player(h, lands=("Forest",) * 3, deck="sisay")
    main = staple_recs(a, request(me=me, opps=opps(), choices=ch, turn=3))
    end = staple_recs(a, end_step(me_player(h, lands=("Forest",) * 3, deck="sisay"), opps=opps(), choices=ch, turn=3))
    assert score_for(main, "pW") < 0 < score_for(end, "pW")
    req = target_req("Worldly Tutor", ["Sol Ring", "Birds of Paradise", "Esper Sentinel"], deck="sisay")
    scores = {r.action["choice"]: r.score for r in staple_recs(a, req)}
    assert scores["pL0"] <= -12 and scores["pL1"] > 0 and scores["pL2"] > 0   # creatures only; never the rock
    assert C.top_known(state_for(a, req)) in ("Birds of Paradise", "Esper Sentinel")  # a top tutor remembers it


# ---- Beseech the Mirror (bargain) ---------------------------------------------------------------------------------------

BARGAIN = "Bargain? (To Bargain, sacrifice an artifact, enchantment, or token) (source: Beseech the Mirror)"


def _bargain_req(extra, hand=None):
    me = me_player(hand if hand is not None else [card("Thassa's Oracle", id="pO")], lands=("Swamp",) * 4, extra=extra)
    return request(me=me, opps=opps(), response_type="boolean", action_type="GAME_ASK", message=BARGAIN)


def test_beseech_bargains_with_a_spare_token_for_a_cheap_winning_card():
    a = agent()
    req = _bargain_req([card("Servo Token", id="tk1")], hand=[card("Thassa's Oracle", id="pO")])
    assert best(staple_recs(a, req)) == {"choice": "yes"}


def test_beseech_does_not_bargain_without_a_legal_expendable_permanent():
    a = agent()
    plain_creature = creature("Orcish Bowmasters", 1, 1, id="cr1")        # not an artifact, enchantment or token
    assert best(staple_recs(a, _bargain_req([plain_creature]))) == {"choice": "no"}
    assert best(staple_recs(a, _bargain_req([]))) == {"choice": "no"}


def test_beseech_sacrifice_prefers_a_token_and_never_a_combination_piece():
    a = agent()
    me = me_player([card("Demonic Consultation", id="pD")], lands=("Swamp",) * 4,
                   extra=[card("Servo Token", id="tk1"), creature("Thassa's Oracle", 1, 3, id="pO"),
                          card("Mox Opal", id="mx")])
    req = request(me=me, opps=opps(), response_type="index", action_type="GAME_TARGET",
                  message="Select an artifact, enchantment, or token (to sacrifice) (source: Beseech the Mirror)",
                  choices=[target_choice("Servo Token", "tk1"), target_choice("Thassa's Oracle", "pO"),
                           target_choice("Mox Opal", "mx")],
                  stack=[{"owner": "Me", "name": "Beseech the Mirror"}])
    scores = {r.action["choice"]: r.score for r in staple_recs(a, req)}
    assert scores["tk1"] > scores["mx"] and scores["pO"] < 0


def test_beseech_free_cast_prompt_is_accepted_and_cast_scores_with_a_target():
    a = agent()
    msg = "Cast spell without paying its mana cost (Demonic Consultation)? (source: Beseech the Mirror)"
    req = request(me=me_player([]), opps=opps(), response_type="boolean", action_type="GAME_ASK", message=msg)
    assert best(staple_recs(a, req)) == {"choice": "yes"}
    h = [card("Beseech the Mirror", id="pB"), card("Thassa's Oracle", id="pO")]
    ok = request(me=me_player(h, lands=("Swamp",) * 4), opps=opps(), choices=[cast("Beseech the Mirror", "pB")])
    poor = request(me=me_player(h, lands=("Swamp",) * 4, life=3), opps=opps(), choices=[cast("Beseech the Mirror", "pB")])
    assert score_for(staple_recs(a, ok), "pB") >= 9 and score_for(staple_recs(a, poor), "pB") >= 0


# ---- Survival of the Fittest -------------------------------------------------------------------------------------------

SURV = ["{G}, Discard a creature card: Search your library for a creature card, reveal that card, and put it into "
        "your hand. Then shuffle your library."]


def test_survival_discards_a_spare_creature_but_not_with_nothing_to_discard():
    a = agent("sisay")
    ab = [activate("Survival of the Fittest", "pS", SURV)]

    def req(hand):
        me = me_player(hand, lands=("Forest",) * 3, extra=[card("Survival of the Fittest", id="pS")], deck="sisay")
        return request(me=me, opps=opps(), choices=ab, turn=3)
    assert score_for(staple_recs(a, req([creature("Esper Sentinel", 1, 1, id="hE")])), "pS") > 4
    assert score_for(staple_recs(a, req([])), "pS") < 0
    assert score_for(staple_recs(a, req([card("Sol Ring", id="hS")])), "pS") < 0          # a non-creature is no fodder


def test_survival_cast_early_and_discard_prompt_keeps_combination_pieces():
    a = agent("sisay")
    b = agent()                     # bluefarm: Thassa's Oracle + Demonic Consultation is a deck combination
    cs = request(me=me_player([card("Survival of the Fittest", id="pS")], lands=("Forest",) * 3, deck="sisay"),
                 opps=opps(), choices=[cast("Survival of the Fittest", "pS")], turn=2)
    assert score_for(staple_recs(a, cs), "pS") > 4
    hand = [creature("Thassa's Oracle", 1, 3, id="hO"), creature("Esper Sentinel", 1, 1, id="hE"),
            card("Demonic Consultation", id="hD")]
    req = request(me=me_player(hand, lands=("Forest",) * 3, extra=[card("Survival of the Fittest", id="pS")],
                               deck="sisay"), opps=opps(), response_type="index", action_type="GAME_TARGET",
                  message="Select a creature card to discard (source: Survival of the Fittest)",
                  choices=[target_choice("Thassa's Oracle", "hO"), target_choice("Esper Sentinel", "hE")],
                  stack=[{"owner": "Me", "name": "Survival of the Fittest"}])
    scores = {r.action["choice"]: r.score for r in staple_recs(b, req)}
    assert scores["hE"] > 0 > scores["hO"]


def test_survival_discards_a_fatty_when_we_can_reanimate():
    a = agent("sisay")
    hand = [creature("Griselbrand", 7, 7, id="hG"), creature("Esper Sentinel", 1, 1, id="hE"),
            card("Reanimate", id="hR")]
    req = request(me=me_player(hand, lands=("Forest",) * 3, extra=[card("Survival of the Fittest", id="pS")],
                               deck="sisay"), opps=opps(), response_type="index", action_type="GAME_TARGET",
                  message="Select a creature card to discard (source: Survival of the Fittest)",
                  choices=[target_choice("Griselbrand", "hG"), target_choice("Esper Sentinel", "hE")],
                  stack=[{"owner": "Me", "name": "Survival of the Fittest"}])
    assert max(staple_recs(a, req), key=lambda r: r.score).action == {"choice": "hG"}


# ---- Chord of Calling / Nature's Rhythm (X) -----------------------------------------------------------------------------

def test_chord_of_calling_at_their_end_step_and_not_with_too_little_mana():
    a = agent("sisay")
    h = [card("Chord of Calling", id="pC")]
    ch = [cast("Chord of Calling", "pC")]

    def me(n):
        return me_player(h, lands=("Forest",) * n, deck="sisay")
    main = staple_recs(a, request(me=me(5), opps=opps(), choices=ch, turn=3))
    end = staple_recs(a, end_step(me(5), opps=opps(), choices=ch, turn=3))
    assert score_for(end, "pC") > score_for(main, "pC") > 0
    low = staple_recs(a, request(me=me(2), opps=opps(), choices=ch, turn=3))
    assert score_for(low, "pC") < 0                         # X would be 0: nothing worth fetching


def test_chord_x_prompt_is_the_exact_mana_value_and_capped_by_available_mana():
    a = agent("sisay")
    msg = "Announce the value for {X} (Chord of Calling) (source: Chord of Calling)"
    me = me_player([], lands=("Forest",) * 5, deck="sisay")
    req = request(me=me, opps=opps(), response_type="amount", action_type="GAME_ASK", message=msg, min=0, max=9, turn=3)
    r = max(staple_recs(a, req), key=lambda x: x.score).action
    assert r == {"amount": 1}                               # Birds-class mana creature: MV 1, no overpaying
    capped = request(me=me_player([], lands=("Forest",) * 3, deck="sisay"), opps=opps(), response_type="amount",
                     action_type="GAME_ASK", message=msg, min=0, max=9, turn=3)
    assert max(staple_recs(a, capped), key=lambda x: x.score).action == {"amount": 0}   # max X is 0 with three lands


def test_natures_rhythm_x_prompt_and_cast_need_a_worthwhile_creature_within_x():
    a = agent("sisay")
    msg = "Announce the value for {X} (Nature's Rhythm) (source: Nature's Rhythm)"
    me = me_player([card("Nature's Rhythm", id="pN")], lands=("Forest",) * 5, deck="sisay")
    req = request(me=me, opps=opps(), response_type="amount", action_type="GAME_ASK", message=msg, min=0, max=9, turn=3)
    recs = staple_recs(a, req)
    assert recs and recs[0].action["amount"] >= 1
    ch = [cast("Nature's Rhythm", "pN")]
    rich = staple_recs(a, request(me=me, opps=opps(), choices=ch, turn=3))
    poor = staple_recs(a, request(me=me_player([card("Nature's Rhythm", id="pN")], lands=("Forest",) * 2,
                                               deck="sisay"), opps=opps(), choices=ch, turn=3))
    assert score_for(rich, "pN") > 0 > score_for(poor, "pN")
    none = request(me=me, opps=opps(), response_type="amount", action_type="GAME_ASK", message=msg, min=0, max=0, turn=3)
    assert max(staple_recs(a, none), key=lambda x: x.score).action == {"amount": 0}


def test_chord_search_respects_the_announced_x(monkeypatch):
    monkeypatch.setattr(C, "_cca_owns_tutor_target", lambda s, t: False)
    a = agent("sisay")
    a.memory.__dict__.setdefault("cedh_x", {})["Chord of Calling"] = (9, 1)
    req = request(me=me_player([], lands=("Forest",), deck="sisay"), opps=opps(), response_type="index",
                  action_type="GAME_TARGET", message="Select a creature card (source: Chord of Calling)",
                  choices=_search("", ["Birds of Paradise", "Derevi, Empyrial Tactician"]),
                  stack=[{"owner": "Me", "name": "Chord of Calling"}])
    scores = {r.action["choice"]: r.score for r in staple_recs(a, req)}
    assert scores["pL1"] <= -12 < scores["pL0"]             # Derevi (MV 4) is above X=1


# ---- Intuition (and the pile timing) -----------------------------------------------------------------------------------

def test_intuition_cast_when_every_pile_card_serves_and_held_when_it_does_not():
    a = agent()
    ch = [cast("Intuition", "pI")]
    strong = [card("Intuition", id="pI"), card("Thassa's Oracle", id="pO")]
    lands = ("Island",) * 3 + ("Swamp",) * 2
    main = staple_recs(a, request(me=me_player(strong, lands=lands), opps=opps(), choices=ch))
    end = staple_recs(a, end_step(me_player(strong, lands=lands), opps=opps(), choices=ch))
    assert score_for(main, "pI") >= 8 and score_for(end, "pI") >= score_for(main, "pI")
    weak = request(me=me_player([card("Intuition", id="pI")], lands=("Island",) * 6, extra=[card("Sol Ring", id="x")]),
                   opps=opps(), choices=ch, turn=20)
    assert score_for(staple_recs(a, weak), "pI") < 0


def test_intuition_is_less_urgent_in_our_other_phases():
    a = agent()
    ch = [cast("Intuition", "pI")]
    h = [card("Intuition", id="pI"), card("Thassa's Oracle", id="pO")]
    lands = ("Island",) * 3 + ("Swamp",) * 2
    other = request(me=me_player(h, lands=lands), opps=opps(), choices=ch, step="COMBAT")
    main = request(me=me_player(h, lands=lands), opps=opps(), choices=ch)
    assert score_for(staple_recs(a, other), "pI") < score_for(staple_recs(a, main), "pI")


# ---- every tutor defers to CCA-001 when it owns the pick; staple priorities when CCA has no state ------------------

TUTORS = [  # (tutor, library offered, deck, an illegal name or None, the expected best name)
    ("Demonic Tutor", ["Sol Ring", "Rhystic Study", "Underworld Breach"], "bluefarm", None, "Sol Ring"),
    ("Vampiric Tutor", ["Sol Ring", "Rhystic Study", "Underworld Breach"], "bluefarm", None, "Sol Ring"),
    ("Imperial Seal", ["Sol Ring", "Rhystic Study", "Underworld Breach"], "bluefarm", None, "Sol Ring"),
    ("Gamble", ["Sol Ring", "Rhystic Study", "Underworld Breach"], "bluefarm", None, "Sol Ring"),
    ("Beseech the Mirror", ["Sol Ring", "Rhystic Study", "Underworld Breach"], "bluefarm", None, "Sol Ring"),
    ("Mystical Tutor", ["Force of Will", "Sol Ring", "Brain Freeze"], "bluefarm", "Sol Ring", "Force of Will"),
    ("Enlightened Tutor", ["Sol Ring", "Rhystic Study", "Thassa's Oracle"], "bluefarm", "Thassa's Oracle", "Sol Ring"),
    # round 1 re-valuation: a draw engine outranks a plain mana dork as a premium tutor's target
    ("Worldly Tutor", ["Sol Ring", "Birds of Paradise", "Esper Sentinel"], "sisay", "Sol Ring", "Esper Sentinel"),
]


@pytest.mark.parametrize("tutor,names,deck,illegal,expected", TUTORS)
def test_tutor_target_hook_is_silent_when_cca_owns_the_pick(monkeypatch, tutor, names, deck, illegal, expected):
    monkeypatch.setattr(C, "_cca_owns_tutor_target", lambda s, t: True)
    a = agent(deck)
    assert staple_recs(a, target_req(tutor, names, deck=deck)) == []


@pytest.mark.parametrize("tutor,names,deck,illegal,expected", TUTORS)
def test_tutor_ranks_staple_priorities_when_there_is_no_cedh_state(monkeypatch, tutor, names, deck, illegal, expected):
    a = no_cedh(agent(deck), monkeypatch)
    req = target_req(tutor, names, deck=deck)
    assert state_for(a, req).cedh is None
    recs = staple_recs(a, req)
    assert recs and all(r.score <= 12 for r in recs)
    best_name = names[int(max(recs, key=lambda r: r.score).action["choice"][2:])]
    assert best_name == expected
    if illegal:
        assert score_for(recs, "pL%d" % names.index(illegal)) <= -12


def test_survival_natural_order_chord_and_crop_rotation_defer_to_cca_too(monkeypatch):
    monkeypatch.setattr(C, "_cca_owns_tutor_target", lambda s, t: True)
    a = agent("sisay")
    names = ["Birds of Paradise", "Esper Sentinel"]
    for src in ("Survival of the Fittest", "Natural Order", "Chord of Calling", "Nature's Rhythm"):
        assert staple_recs(a, target_req(src, names, deck="sisay", message=f"Select a creature card (source: {src})")) == []
    assert staple_recs(a, target_req("Crop Rotation", ["Gaea's Cradle", "Forest"], deck="sisay",
                                     message="Select a land card (source: Crop Rotation)")) == []


# ---- life floors ---------------------------------------------------------------------------------------------------------

def test_necropotence_activation_at_the_exact_life_floor():
    a = agent()
    ok = score_for(staple_recs(a, _necro_req(life=11, hand=[card("Sol Ring", id="h1")])), "pN")
    blocked = score_for(staple_recs(a, _necro_req(life=10, hand=[card("Sol Ring", id="h1")])), "pN")
    assert ok > 0 and blocked <= -30                          # 11 - 1 = 10 is allowed; 10 - 1 would break the floor


def test_necropotence_floor_rises_with_bowmasters():
    a = agent()
    bow = [creature("Orcish Bowmasters", 1, 1)]
    assert score_for(staple_recs(a, _necro_req(life=12, opp_bf=bow)), "pN") <= -30      # floor 10 + 3


def test_ad_nauseam_at_the_life_floor_and_one_above_it():
    a = agent()
    assert best(staple_recs(a, _ad_req(life=9))) == {"choice": "yes"}
    r8 = staple_recs(a, _ad_req(life=8))
    assert best(r8) == {"choice": "no"} and max(r.score for r in r8) >= 20          # a reservation, not a nudge


def test_ad_nauseam_floor_rises_with_visible_damage():
    a = agent()
    o = opps()
    o[0]["battlefield"] = [creature("Hydra", 18, 18)]
    req = request(me=me_player([], life=20), opps=o, response_type="boolean", action_type="GAME_ASK", message=AD,
                  stack=[{"owner": "Me", "name": "Ad Nauseam"}])
    assert best(staple_recs(a, req)) == {"choice": "no"}


# ---- Bolas's Citadel library plays (the bridge lists the top card as an activate choice) ---------------------------------

def test_citadel_prices_a_library_play_by_life_and_leaves_hand_choices_alone():
    a = agent()
    cit = card("Bolas's Citadel", id="pC")
    top = {"name": "Demonic Tutor", "id": "libtop", "action": "activate", "index": 1,
           "playable_abilities": ["Cast Demonic Tutor"]}
    hand = card("Sol Ring", id="pS")
    ch = [top, cast("Sol Ring", "pS")]
    rich = request(me=me_player([hand], extra=[cit], life=40), opps=opps(), choices=ch)
    poor = request(me=me_player([hand], extra=[cit], life=13), opps=opps(), choices=ch)
    rr, pr = staple_recs(a, rich), staple_recs(a, poor)
    assert score_for(rr, "libtop") > 0 > score_for(pr, "libtop")
    assert all(r.action["choice"] != "pS" or "Citadel" not in r.reason for r in rr)


# ---- full decide() scenarios through the agent ----------------------------------------------------------------------------

def test_decide_vampiric_tutor_passes_in_our_main_and_casts_at_their_end_step():
    a = agent()
    h = [card("Vampiric Tutor", id="pV")]
    ch = [cast("Vampiric Tutor", "pV")]
    main = decide(a, request(me=me_player(h), opps=opps(), choices=ch))
    end = decide(a, end_step(me_player(h), opps=opps(), choices=ch))
    assert main.is_pass and end.params == {"choice": "pV"}


def test_decide_vampiric_tutor_refuses_at_low_life_even_at_their_end_step():
    a = agent()
    d = decide(a, end_step(me_player([card("Vampiric Tutor", id="pV")], life=5), opps=opps(),
                           choices=[cast("Vampiric Tutor", "pV")]))
    assert d.is_pass


def test_decide_ad_nauseam_stops_at_the_life_floor_and_keeps_going_above_it():
    a = agent()
    assert decide(a, _ad_req(life=8)).params == {"choice": "no"}
    assert decide(a, _ad_req(life=30)).params == {"choice": "yes"}


def test_decide_necropotence_pays_in_main_and_stops_at_the_floor():
    a = agent()
    pay = decide(a, _necro_req(life=30, hand=[card("Sol Ring", id="h1")]))
    assert pay.params == {"choice": "pN"}
    assert decide(a, _necro_req(life=10)).is_pass


# ---- remaining per-card appropriate / inappropriate pairs ------------------------------------------------------------------

def test_esper_sentinel_is_worth_less_when_no_opponent_holds_cards():
    a = agent()
    ch = [cast("Esper Sentinel", "pE")]
    h = [card("Esper Sentinel", id="pE")]
    cards = staple_recs(a, request(me=me_player(h), opps=opps(hand_size=5), choices=ch, turn=1))
    empty = staple_recs(a, request(me=me_player(h), opps=opps(hand_size=0), choices=ch, turn=1))
    assert score_for(cards, "pE") > score_for(empty, "pE") + 2


def test_faerie_mastermind_activation_feeds_the_table():
    a = agent()
    ab = activate("Faerie Mastermind", "pF", ["{3}{U}: Each player draws a card."])
    req = request(me=me_player([], extra=[creature("Faerie Mastermind", 2, 1, id="pF")]), opps=opps(), choices=[ab])
    assert score_for(staple_recs(a, req), "pF") < 0


def test_citadel_cast_needs_life_to_fuel_it():
    a = agent()
    h = [card("Bolas's Citadel", id="pC")]
    ch = [cast("Bolas's Citadel", "pC")]
    lands = ("Swamp",) * 6
    rich = staple_recs(a, request(me=me_player(h, lands=lands, life=40), opps=opps(), choices=ch))
    poor = staple_recs(a, request(me=me_player(h, lands=lands, life=15), opps=opps(), choices=ch))
    assert score_for(rich, "pC") > 4 > 0 > score_for(poor, "pC")


def test_the_one_ring_cast_for_protection_when_threatened_not_at_low_life():
    a = agent()
    h = [card("The One Ring", id="pR")]
    ch = [cast("The One Ring", "pR")]
    lands = ("Island",) * 4
    calm = staple_recs(a, request(me=me_player(h, lands=lands, life=40), opps=opps(), choices=ch))
    low = staple_recs(a, request(me=me_player(h, lands=lands, life=8), opps=opps(), choices=ch))
    o = opps()
    o[0]["battlefield"] = [creature("Griselbrand", 7, 7)]
    threatened = staple_recs(a, request(me=me_player(h, lands=lands, life=8), opps=o, choices=ch))
    assert score_for(calm, "pR") > score_for(low, "pR")
    assert score_for(threatened, "pR") > 8 > score_for(low, "pR")


def test_demonic_tutor_is_held_when_the_library_holds_nothing_worth_finding(monkeypatch):
    a = no_cedh(agent(), monkeypatch)
    a.deck_cards = ["Demonic Tutor", "Mayhem Devil"]
    h = [card("Demonic Tutor", id="pT"), land("Swamp", id="hL")]
    req = request(me=me_player(h, lands=("Underground Sea", "Island", "Swamp", "Swamp", "Swamp")), opps=opps(),
                  choices=[cast("Demonic Tutor", "pT")], turn=12)
    assert score_for(staple_recs(a, req), "pT") < 0


def test_imperial_seal_not_at_low_life_but_fine_with_room():
    a = agent()
    ch = [cast("Imperial Seal", "pS")]
    h = [card("Imperial Seal", id="pS")]
    assert score_for(staple_recs(a, request(me=me_player(h, life=6), opps=opps(), choices=ch)), "pS") < 0
    assert score_for(staple_recs(a, request(me=me_player(h, life=40), opps=opps(), choices=ch)), "pS") > 3


def test_enlightened_tutor_end_step_cast_but_not_in_main():
    a = agent("sisay")
    h = [card("Enlightened Tutor", id="pE")]
    ch = [cast("Enlightened Tutor", "pE")]
    lands = ("Plains",) * 3
    main = staple_recs(a, request(me=me_player(h, lands=lands, deck="sisay"), opps=opps(), choices=ch, turn=3))
    end = staple_recs(a, end_step(me_player(h, lands=lands, deck="sisay"), opps=opps(), choices=ch, turn=3))
    assert score_for(main, "pE") < 0 < score_for(end, "pE")


def test_gifts_ungiven_cast_with_a_strong_pile_and_held_with_a_weak_one():
    a = agent()
    ch = [cast("Gifts Ungiven", "pG")]
    strong = [card("Gifts Ungiven", id="pG"), card("Thassa's Oracle", id="pO")]
    weak = [card("Gifts Ungiven", id="pG")]
    lands = ("Island",) * 4 + ("Swamp",) * 2
    s = staple_recs(a, request(me=me_player(strong, lands=lands), opps=opps(), choices=ch))
    w = staple_recs(a, request(me=me_player(weak, lands=("Island",) * 8, extra=[card("Sol Ring", id="x")]), opps=opps(),
                               choices=ch, turn=20))
    assert score_for(s, "pG") >= 6 > 0 > score_for(w, "pG")


def test_natural_order_sacrifice_prompt_spares_line_pieces():
    a = agent()
    me = me_player([card("Demonic Consultation", id="hD")], extra=[creature("Thassa's Oracle", 1, 3, id="pO"),
                                                                    creature("Birds of Paradise", 0, 1, id="pB", tapped=True)])
    req = request(me=me, opps=opps(), response_type="index", action_type="GAME_TARGET",
                  message="Select a green creature (to sacrifice) (source: Natural Order)",
                  choices=[target_choice("Thassa's Oracle", "pO"), target_choice("Birds of Paradise", "pB")],
                  stack=[{"owner": "Me", "name": "Natural Order"}])
    scores = {r.action["choice"]: r.score for r in staple_recs(a, req)}
    assert scores["pB"] > 0 > scores["pO"]


def test_crop_rotation_cast_for_cradle_with_creatures_and_held_otherwise(monkeypatch):
    a = agent("sisay")
    h = [card("Crop Rotation", id="pR")]
    ch = [cast("Crop Rotation", "pR")]
    three = [creature(n, 1, 1) for n in ("Birds of Paradise", "Noble Hierarch", "Ignoble Hierarch")]
    me3 = me_player(h, lands=("Forest",) * 2, extra=three, deck="sisay")
    me0 = me_player(h, lands=("Forest",) * 2, deck="sisay")
    assert "Gaea's Cradle" in state_for(a, request(me=me3, opps=opps(), choices=ch)).library_assumed
    assert score_for(staple_recs(a, request(me=me3, opps=opps(), choices=ch)), "pR") >= 8
    assert score_for(staple_recs(a, request(me=me0, opps=opps(), choices=ch)), "pR") < 0


def test_premium_tutor_prefers_fast_mana_or_an_engine_to_a_plain_rock(monkeypatch):
    """Round 1 g02: turn-one Imperial Seal for Arcane Signet. A plain rock is now worth less than fast mana or a
    draw engine as a tutor target."""
    monkeypatch.setattr(C, "_cca_owns_tutor_target", lambda s, t: False)
    a = agent()
    req = target_req("Demonic Tutor", ["Arcane Signet", "Mana Vault", "Rhystic Study"])
    scores = {r.action["choice"]: r.score for r in staple_recs(a, req)}
    assert scores["pL1"] > scores["pL0"] and scores["pL2"] > scores["pL0"]
