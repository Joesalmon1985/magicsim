"""SCS-001 mana advisers (Agent B): checkpoint tests. MOCKED scenarios. Hooks are called directly on a StapleState
(land plays are not yet routed to the cast hook by specialist._priority)."""

from __future__ import annotations

import pytest

from commander_lab.agents.generalist.core import Context, classify_request
from commander_lab.agents.generalist.view import build_view
from commander_lab.agents.staple import build_registry
from commander_lab.agents.staple.reservations import book_of
from commander_lab.agents.staple.state import StapleState
from tests.staple_fixtures import CAT, agent, card, cast, land, me_player, opps, request, creature, player, DECKS

pytestmark = pytest.mark.skipif(not CAT.exists(), reason="catalogue not built")

MINE = ("Sol Ring|Mana Vault|Dark Ritual|Ancient Tomb|Arcane Signet|Arid Mesa|Badlands|Basalt Monolith|Birds of Paradise|"
        "Bloodstained Mire|Cabal Ritual|Cavern of Souls|Chrome Mox|City of Brass|City of Traitors|Command Tower|"
        "Culling the Weak|Delighted Halfling|Elvish Spirit Guide|Emergence Zone|Exotic Orchard|Fellwar Stone|"
        "Field of the Dead|Flooded Strand|Gaea's Cradle|Gemstone Caverns|Grim Monolith|Jeska's Will|"
        "Lotho, Corrupt Shirriff|Lotus Petal|Mana Confluence|Marsh Flats|Mishra's Workshop|Misty Rainforest|Mox Amber|"
        "Mox Diamond|Mox Opal|Plateau|Polluted Delta|Rite of Flame|Scalding Tarn|Scrubland|Serra's Sanctum|"
        "Simian Spirit Guide|Smothering Tithe|Springleaf Drum|Starting Town|Talon Gates of Madara|Tropical Island|Tundra|"
        "Underground Sea|Verdant Catacombs|Volcanic Island|Windswept Heath|Wooded Foothills|Boseiju, Who Endures|"
        "Otawara, Soaring City|Gleaming Splendor|Tataru Taru").split("|")


def S(a, req, cedh=True):
    view = build_view(req, a.catalogue)
    view.stack = list(reversed(view.stack or []))   # as CompetitivePlayer.decide does
    ctx = Context(req=req, view=view, kind=classify_request(req), catalogue=a.catalogue, valuer=a.valuer,
                  profile=a.profile, config=a.config, memory=a.memory, seat_name=req.player_name)
    ctx.cedh = a._cedh_state(view) if cedh else None
    return StapleState(ctx=ctx, registry=build_registry(), book=book_of(ctx.memory),
                       deck_cards=list(getattr(a, "deck_cards", [])))


def advice(a, req, name, hook="cast", cid=None, cedh=True, **kw):
    s = S(a, req, cedh)
    ch = next((c for c in req.legal.choices if c.get("name") == name), None) if cid is None else \
        next(c for c in req.legal.choices if c["id"] == cid)
    out = getattr(build_registry().get(name), hook)(s, ch, **kw) if hook != "mulligan" else None
    return out


def test_all_59_mana_cards_have_registered_advisers():
    reg = build_registry()
    assert len(MINE) == 59
    assert [n for n in MINE if n not in reg] == []


def test_sol_ring_early_cast_is_valued_and_dead_under_collector_ouphe():
    a = agent()
    hand = [card("Sol Ring", id="pS")]
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Sol Ring", "pS")], turn=1)
    assert advice(a, req, "Sol Ring")[0].score >= 8
    ouphe = [card("Collector Ouphe", power="2", toughness="2")]
    req2 = request(me=me_player(hand), opps=opps(battlefield=ouphe), choices=[cast("Sol Ring", "pS")], turn=1)
    assert advice(a, req2, "Sol Ring")[0].score < 0


def test_dark_ritual_held_without_follow_up_and_cast_with_one():
    a = agent()
    hand = [card("Dark Ritual", id="pR")]
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Dark Ritual", "pR")])
    assert advice(a, req, "Dark Ritual")[0].score < 0
    hand2 = [card("Dark Ritual", id="pR"), card("Consecrated Sphinx", id="pC")]
    lands = ("Island", "Island", "Swamp", "Underground Sea")
    req2 = request(me=me_player(hand2, lands=lands), opps=opps(), choices=[cast("Dark Ritual", "pR")])
    assert advice(a, req2, "Dark Ritual")[0].score > 0


def test_culling_the_weak_needs_a_creature():
    a = agent()
    hand = [card("Culling the Weak", id="pC")]
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Culling the Weak", "pC")])
    assert advice(a, req, "Culling the Weak")[0].score <= -20


def test_fetch_land_held_after_top_tutor_and_cracked_before_it():
    a = agent()
    fetch = card("Polluted Delta", id="pF")
    me = me_player([], extra=[dict(fetch, is_land=True)], graveyard=[card("Vampiric Tutor")])
    ch = {"name": "Polluted Delta", "id": "pF", "action": "activate", "index": 0,
          "playable_abilities": ["{T}, Pay 1 life, Sacrifice {this}: Search your library for an Island or Swamp card, "
                                 "put it onto the battlefield, then shuffle."]}
    texts = " ".join(ch["playable_abilities"]).lower()
    req0 = request(me=me_player([], extra=[dict(fetch, is_land=True)]), opps=opps(), choices=[ch])
    s0 = S(a, req0)
    build_registry().get("Polluted Delta").activate(s0, ch, texts)       # first look: no tutor yet
    req = request(me=me, opps=opps(), choices=[ch])
    s = S(a, req)
    adv = build_registry().get("Polluted Delta").activate(s, ch, texts)
    assert adv[0].score <= -4 and "shuffle" in adv[0].explanation
    hand = [card("Vampiric Tutor", id="pV")]
    req2 = request(me=me_player(hand, extra=[dict(fetch, is_land=True)]), opps=opps(), choices=[ch])
    a2 = agent()
    assert build_registry().get("Polluted Delta").activate(S(a2, req2), ch, texts)[0].score > 3


def test_mox_diamond_needs_spare_land_and_chrome_mox_needs_imprint():
    a = agent()
    req = request(me=me_player([card("Mox Diamond", id="pM")]), opps=opps(), choices=[cast("Mox Diamond", "pM")])
    assert advice(a, req, "Mox Diamond")[0].score < 0
    hand = [card("Mox Diamond", id="pM"), land("Island", id="l1"), land("Swamp", id="l2")]
    req2 = request(me=me_player(hand), opps=opps(), choices=[cast("Mox Diamond", "pM")])
    assert advice(a, req2, "Mox Diamond")[0].score > 0
    req3 = request(me=me_player([card("Chrome Mox", id="pC")]), opps=opps(), choices=[cast("Chrome Mox", "pC")])
    assert advice(a, req3, "Chrome Mox")[0].score < 0


def test_city_of_traitors_waits_for_the_other_lands():
    a = agent()
    hand = [land("City of Traitors", id="pT"), land("Island", id="pI")]
    req = request(me=me_player(hand), opps=opps(), choices=[{"name": "City of Traitors", "id": "pT", "action": "land"}])
    assert advice(a, req, "City of Traitors")[0].score < 0


def test_basalt_monolith_held_without_partner():
    a = agent("bluefarm")
    req = request(me=me_player([card("Basalt Monolith", id="pB")]), opps=opps(),
                  choices=[cast("Basalt Monolith", "pB")])
    assert advice(a, req, "Basalt Monolith")[0].score < 0


# =====================================================================================================================
# Behaviour tests for every registered mana card (Agent B2). Each card has an appropriate-use test and an
# inappropriate-use (or retention) test; hooks are called directly on a StapleState unless the test says decide().
# =====================================================================================================================

from commander_lab.agents.staple.categories import mana as M
from commander_lab.agents.staple.categories.common import note_top_known
from tests.staple_fixtures import activate, decide, staple_recs, score_for, target_choice

LANDS4 = ("Island", "Island", "Swamp", "Underground Sea")


def H(*names, **kw):
    return [card(n, id=f"h{i}", **kw) for i, n in enumerate(names)]


def scene(hand, *, lands=("Underground Sea", "Island", "Swamp"), extra=(), opp_bf=(), opp_hand=0, turn=9, life=40,
          graveyard=(), choices=None, deck="bluefarm", commanders=None, **kw):
    o = opps(hand_size=opp_hand)
    if opp_bf:
        o[0] = player("Opp1", hand_size=opp_hand, battlefield=list(opp_bf))
    me = me_player(hand, lands=lands, extra=list(extra), life=life, graveyard=graveyard, deck=deck)
    if commanders is not None:
        me["commanders"] = list(commanders)
    ch = choices if choices is not None else [cast(c["name"], c["id"]) for c in hand if not c.get("is_land")]
    if kw.get("active") not in (None, "Me"):          # an opponent's turn: the first opponent is the active player
        me["is_active"] = False
        o[0]["is_active"] = True
    return request(me=me, opps=o, choices=ch, turn=turn, **kw)


def score(a, req, name, cedh=True):
    return advice(a, req, name, cedh=cedh)[0].score


def hook(a, req, name, which, *args, cedh=True):
    return getattr(build_registry().get(name), which)(S(a, req, cedh), *args)


def best(advs):
    return max(advs, key=lambda x: x.score)


def LC(name, cid):
    return {"name": name, "id": cid, "action": "land"}


def opp_perm(name, **kw):
    return card(name, **kw)


def threat_of(a, req, name, controller="Opp1", zone="opp_battlefield"):
    return hook(a, req, name, "threat", controller, zone)


GRAVE7 = [card("Island", id=f"g{i}") for i in range(7)]


# ---- permanent rocks ---------------------------------------------------------------------------------------------

def test_sol_ring_modify_refuses_to_be_sacrificed_to_another_artifact_cost():
    a = agent()
    req = scene(H("Sol Ring"), extra=[card("Sol Ring", id="sr")])
    ch = activate("Krark-Clan Ironworks", "kci", ["Sacrifice an artifact: Add {C}{C}."])
    out = hook(a, req, "Sol Ring", "modify", ch, True)
    assert out and out[0].score <= -4
    harmless = activate("Island", "i1", ["{T}: Add {U}."])
    assert hook(a, req, "Sol Ring", "modify", harmless, True) == []
    assert hook(a, req, "Sol Ring", "modify", ch, False) == []


def test_arcane_signet_early_with_a_missing_colour_beats_late_with_nothing_missing():
    a = agent()
    need_b = scene(H("Arcane Signet", "Vampiric Tutor"), lands=("Island",), turn=2)
    late = scene(H("Arcane Signet"), lands=("Underground Sea", "Island", "Swamp", "Plains", "Mountain"), turn=29)
    s1, s2 = score(a, need_b, "Arcane Signet"), score(a, late, "Arcane Signet")
    assert s1 >= 9 and s2 < 5 and s1 > s2


def test_arcane_signet_is_dead_under_null_rod():
    a = agent()
    req = scene(H("Arcane Signet"), opp_bf=[card("Null Rod")])
    assert score(a, req, "Arcane Signet") < 0


def test_fellwar_stone_fixes_with_an_opposing_coloured_land_and_is_held_without_one():
    a = agent()
    good = scene(H("Fellwar Stone", "Vampiric Tutor"), lands=("Island",), turn=2, opp_bf=[land("Swamp")])
    out = advice(a, good, "Fellwar Stone")[0]
    assert out.score > 8 and "fixes B" in out.explanation
    bad = scene(H("Fellwar Stone"), turn=2)
    assert score(a, bad, "Fellwar Stone") == -3.0
    no_colour = scene(H("Fellwar Stone"), turn=2, opp_bf=[land("Ancient Tomb", rules=["{T}: Add {C}{C}."])])
    assert score(a, no_colour, "Fellwar Stone") == -3.0


def test_springleaf_drum_needs_a_creature_and_works_with_a_summoning_sick_one():
    a = agent()
    bare = scene(H("Springleaf Drum"))
    assert score(a, bare, "Springleaf Drum") <= -2
    sick = scene(H("Springleaf Drum"), extra=[creature("Birds of Paradise", sick=True)])
    out = advice(a, sick, "Springleaf Drum")[0]
    assert out.score > 5 and "summoning-sick" in out.explanation


def test_mana_vault_cast_early_and_dead_under_null_rod():
    a = agent()
    assert score(a, scene(H("Mana Vault"), turn=2), "Mana Vault") >= 9
    assert score(a, scene(H("Mana Vault"), turn=2, opp_bf=[card("Null Rod")]), "Mana Vault") < 0


def test_mana_vault_tap_only_when_it_enables_a_follow_up():
    a = agent()
    tap = activate("Mana Vault", "mv", ["{T}: Add {C}{C}{C}."])
    vault = card("Mana Vault", id="mv")
    yes = scene(H("Consecrated Sphinx"), extra=[vault], choices=[tap])
    out = hook(a, yes, "Mana Vault", "activate", tap, "{t}: add {c}{c}{c}.")
    assert out[0].score > 0 and "Consecrated Sphinx" in out[0].explanation
    no = scene([], extra=[vault], choices=[tap])
    out2 = hook(a, no, "Mana Vault", "activate", tap, "{t}: add {c}{c}{c}.")
    assert out2[0].score < 0 and out2[0].timing == "hold"


def test_mana_vault_untap_ask_pays_only_when_the_burst_enables_something():
    a = agent()
    lands5 = ("Island", "Island", "Swamp", "Underground Sea", "Plains")
    vault = card("Mana Vault", id="mv", tapped=True)
    msg = "Pay {4} to untap Mana Vault?"
    yes = scene(H("Rhystic Study"), lands=lands5, extra=[vault])
    out = hook(a, yes, "Mana Vault", "ask", msg)
    assert out[0].action == {"choice": "yes"}
    no = scene([], lands=lands5, extra=[vault])
    assert hook(a, no, "Mana Vault", "ask", msg)[0].action == {"choice": "no"}
    poor = scene(H("Rhystic Study"), lands=("Island", "Island"), extra=[vault])
    assert hook(a, poor, "Mana Vault", "ask", msg)[0].action == {"choice": "no"}
    assert hook(a, no, "Mana Vault", "ask", "Discard a card?") == []


def test_mana_vault_untap_ability_is_never_worth_it_outside_a_loop():
    a = agent()
    ch = activate("Mana Vault", "mv", ["{4}: Untap Mana Vault."])
    req = scene([], extra=[card("Mana Vault", id="mv", tapped=True)], choices=[ch])
    out = hook(a, req, "Mana Vault", "activate", ch, "{4}: untap mana vault.")
    assert out[0].score < 0
    assert hook(a, req, "Mana Vault", "activate", ch, "something else") == []


def test_basalt_monolith_deploys_with_a_partner_in_hand_and_holds_without():
    a = agent("kinnan")
    req = scene(H("Basalt Monolith"), deck="kinnan", lands=LANDS4)
    out = advice(a, req, "Basalt Monolith")[0]
    assert out.score >= 7 and out.combos          # the commander Kinnan is the partner (command zone)
    plain = scene(H("Basalt Monolith"), lands=LANDS4)
    assert score(agent(), plain, "Basalt Monolith") < 0


def test_basalt_monolith_with_the_partner_on_the_battlefield_scores_highest_and_deck_only_is_modest():
    a = agent("kinnan")
    on_bf = scene(H("Basalt Monolith"), deck="kinnan", lands=LANDS4,
                  extra=[creature("Kinnan, Bonder Prodigy", 2, 2, is_commander=True)])
    assert score(a, on_bf, "Basalt Monolith") == 10.0
    b = agent("bluefarm", extra_cards=["Rings of Brighthearth"])
    deck_only = scene(H("Basalt Monolith"), lands=LANDS4)
    assert score(b, deck_only, "Basalt Monolith") == 3.0
    assert score(b, scene(H("Basalt Monolith"), lands=("Island",)), "Basalt Monolith") == 1.5


def test_basalt_monolith_dead_under_collector_ouphe():
    req = scene(H("Basalt Monolith"), deck="kinnan", lands=LANDS4, opp_bf=[card("Collector Ouphe")])
    assert score(agent("kinnan"), req, "Basalt Monolith") < 0


def test_grim_monolith_with_a_partner_in_hand_deploys_and_alone_is_held():
    a = agent("kinnan")
    assert score(a, scene(H("Grim Monolith"), deck="kinnan", lands=LANDS4), "Grim Monolith") >= 7
    assert score(agent(), scene(H("Grim Monolith"), lands=LANDS4), "Grim Monolith") < 0


def test_monolith_untap_ability_is_left_to_the_loop_specialist_with_a_partner_out():
    a = agent("kinnan")
    ch = activate("Grim Monolith", "gm", ["{4}: Untap Grim Monolith."])
    kin = creature("Kinnan, Bonder Prodigy", 2, 2, is_commander=True)
    with_partner = scene([], deck="kinnan", extra=[card("Grim Monolith", id="gm", tapped=True), kin], choices=[ch])
    assert hook(a, with_partner, "Grim Monolith", "activate", ch, "{4}: untap grim monolith.") == []
    alone = scene([], extra=[card("Grim Monolith", id="gm", tapped=True)], choices=[ch])
    out = hook(agent(), alone, "Grim Monolith", "activate", ch, "{4}: untap grim monolith.")
    assert out[0].score < 0


def test_monolith_threat_grades_assembled_imminent_and_lonely_engines():
    a = agent()
    kin = creature("Kinnan, Bonder Prodigy", 2, 2)
    basalt = card("Basalt Monolith")
    done = scene([], opp_bf=[basalt, kin])
    t = threat_of(a, done, "Basalt Monolith")
    assert t.level == "remove_now" and t.danger >= 9
    o = opps()
    o[0] = player("Opp1", battlefield=[basalt], commanders=["Kinnan, Bonder Prodigy"])
    soon = request(me=me_player([]), opps=o, choices=[])
    assert threat_of(a, soon, "Grim Monolith").level in ("powerful", "imminent")
    t2 = hook(a, request(me=me_player([]), opps=o, choices=[]), "Basalt Monolith", "threat", "Opp1", "opp_battlefield")
    assert t2.level == "imminent" and t2.danger == 8.0
    lone = scene([], opp_bf=[basalt])
    t3 = threat_of(a, lone, "Basalt Monolith")
    assert t3.level == "powerful" and t3.danger == 4.0
    assert threat_of(a, lone, "Basalt Monolith", zone="opp_graveyard") is None


def test_grim_and_basalt_monolith_threat_is_remove_now_once_the_partner_is_on_their_battlefield():
    a = agent()
    grim = threat_of(a, scene([], opp_bf=[card("Grim Monolith"), card("Power Artifact")]), "Grim Monolith")
    assert grim.level == "remove_now" and grim.danger == 9.5 and "grim_power_artifact" in grim.reason
    basalt = threat_of(a, scene([], opp_bf=[card("Basalt Monolith"), card("Rings of Brighthearth")]), "Basalt Monolith")
    assert basalt.level == "remove_now" and "basalt_rings" in basalt.reason
    alone = threat_of(a, scene([], opp_bf=[card("Grim Monolith")]), "Grim Monolith")
    assert alone.level == "powerful"


def test_rock_threat_sol_ring_is_powerful_but_a_signet_is_not_graded():
    a = agent()
    req = scene([], opp_bf=[card("Sol Ring"), card("Arcane Signet")])
    t = threat_of(a, req, "Sol Ring")
    assert t.level == "powerful" and t.danger == 3.0
    assert threat_of(a, req, "Arcane Signet") is None
    assert threat_of(a, req, "Sol Ring", zone="opp_hand") is None


# ---- moxen --------------------------------------------------------------------------------------------------------

def test_chrome_mox_imprints_the_most_expendable_coloured_card_and_sets_the_target():
    a = agent()
    req = scene(H("Chrome Mox", "Vampiric Tutor", "Thassa's Oracle"), lands=("Island",))
    out = advice(a, req, "Chrome Mox")[0]
    assert out.score >= 6 and out.target == "Vampiric Tutor"
    tgt = hook(a, req, "Chrome Mox", "target", [target_choice("Vampiric Tutor", "h1"), target_choice("Thassa's Oracle", "h2"),
                                                 target_choice("Island", "x")], "Imprint")
    by = {x.target: x.score for x in tgt}
    assert by["Vampiric Tutor"] > by["Thassa's Oracle"] and tgt[2].score == -12.0


def test_chrome_mox_ask_imprints_or_declines():
    a = agent()
    req = scene(H("Chrome Mox", "Vampiric Tutor"), lands=("Island",))
    assert hook(a, req, "Chrome Mox", "ask", "Imprint?")[0].action == {"choice": "yes"}
    empty = scene(H("Chrome Mox"))
    assert hook(a, empty, "Chrome Mox", "ask", "Imprint?")[0].action == {"choice": "no"}


def test_cca_protects_costs_is_true_with_a_pilot_and_false_without():
    a = agent()
    req = scene(H("Chrome Mox", "Vampiric Tutor"))
    assert M._cca_protects_costs(S(a, req, True)) is True
    assert M._cca_protects_costs(S(a, req, False)) is False


def test_chrome_mox_protects_a_plan_piece_only_without_the_cca_pilot():
    a = agent()
    req = scene(H("Chrome Mox", "Thassa's Oracle", "Demonic Consultation"), lands=("Island",))
    unprotected = advice(a, req, "Chrome Mox", cedh=False)[0]
    assert unprotected.score < 0 and "plan" in unprotected.explanation
    with_cca = advice(a, req, "Chrome Mox", cedh=True)[0]
    assert with_cca.score > 0               # CCA-001's keep logic guards the pieces, SCS only ranks candidates


def test_mox_diamond_discards_the_spare_land_and_names_it_in_the_target_hook():
    a = agent()
    hand = H("Mox Diamond") + [land("Island", id="l1"), land("Swamp", id="l2")]
    req = scene(hand, lands=("Underground Sea",))
    out = advice(a, req, "Mox Diamond")[0]
    assert out.score > 0 and out.target in ("Island", "Swamp")
    assert hook(a, req, "Mox Diamond", "ask", "Discard a land?")[0].action == {"choice": "yes"}
    tgt = hook(a, req, "Mox Diamond", "target", [target_choice("Island", "l1"), target_choice("Mox Diamond", "h0")], "x")
    assert tgt[0].score > tgt[1].score
    lone = scene(H("Mox Diamond"))
    assert hook(a, lone, "Mox Diamond", "ask", "Discard a land?")[0].action == {"choice": "no"}


def test_mox_opal_needs_metalcraft():
    a = agent()
    arts = [card("Sol Ring", id="a1"), card("Mana Vault", id="a2")]
    assert score(a, scene(H("Mox Opal"), extra=arts, turn=2), "Mox Opal") >= 7.5
    one_more = scene(H("Mox Opal", "Sol Ring", "Mana Vault"), turn=2)
    assert score(a, one_more, "Mox Opal") == 2.0
    assert score(a, scene(H("Mox Opal"), turn=2), "Mox Opal") == -3.0


def test_mox_amber_needs_a_legendary_creature():
    a = agent()
    legend = creature("Tymna the Weaver", 2, 2, is_commander=True, supertypes=["Legendary"],
                      color_identity=["W", "B"])
    out = advice(a, scene(H("Mox Amber"), extra=[legend], turn=2), "Mox Amber")[0]
    assert out.score >= 6 and "BW" in out.explanation
    waiting = scene(H("Mox Amber"), turn=2)             # commander still in the command zone
    assert -2 < score(a, waiting, "Mox Amber") < 0
    nocmd = scene(H("Mox Amber"), turn=2, commanders=[])
    assert score(a, nocmd, "Mox Amber") == -4.0


# ---- rituals and temporary mana ------------------------------------------------------------------------------------

def test_cabal_ritual_with_threshold_enables_a_big_follow_up_and_is_held_without_one():
    a = agent()
    on = scene(H("Cabal Ritual", "Consecrated Sphinx"), lands=LANDS4, graveyard=GRAVE7)
    out = advice(a, on, "Cabal Ritual")[0]
    assert out.score > 0 and out.target == "Consecrated Sphinx"
    off = scene(H("Cabal Ritual"), lands=LANDS4)
    assert score(a, off, "Cabal Ritual") == -8.0
    assert build_registry().get("Cabal Ritual").net_mana(S(a, on)) == 3
    assert build_registry().get("Cabal Ritual").net_mana(S(a, off)) == 1


def test_rite_of_flame_grows_with_rites_in_graveyards_and_holds_without_a_follow_up():
    a = agent()
    rites = [card("Rite of Flame", id=f"r{i}") for i in range(2)]
    req = scene(H("Rite of Flame", "Fiery Confluence"), lands=("Mountain", "Mountain", "Mountain"), graveyard=rites)
    assert build_registry().get("Rite of Flame").net_mana(S(a, req)) == 3      # 2 + 2 rites in the yard - 1
    out = advice(a, req, "Rite of Flame")[0]
    assert out.score > 0 and out.target == "Fiery Confluence"
    off = scene(H("Rite of Flame"), lands=("Mountain",))
    assert score(a, off, "Rite of Flame") == -8.0


def test_culling_the_weak_sacrifices_the_cheapest_creature_for_a_follow_up():
    a = agent()
    elves = creature("Llanowar Elves", 1, 1, id="e1")
    big = creature("Consecrated Sphinx", 4, 6, id="e2")
    req = scene(H("Culling the Weak", "Consecrated Sphinx"), lands=LANDS4, extra=[elves, big])
    out = advice(a, req, "Culling the Weak")[0]
    assert out.score > 0 and "sacrifice" in out.explanation
    tgt = hook(a, req, "Culling the Weak", "target", [target_choice("Llanowar Elves", "e1"),
                                                      target_choice("Consecrated Sphinx", "e2")], "Sacrifice")
    assert tgt[0].score > tgt[1].score


def test_culling_the_weak_never_sacrifices_the_commander_when_a_token_is_there():
    a = agent()
    cmd = creature("Tymna the Weaver", 2, 2, id="c1", is_commander=True)
    tok = creature("Zombie", 2, 2, id="t1", is_token=True)
    req = scene(H("Culling the Weak"), extra=[cmd, tok])
    tgt = hook(a, req, "Culling the Weak", "target", [target_choice("Tymna the Weaver", "c1"),
                                                      target_choice("Zombie", "t1")], "Sacrifice")
    assert tgt[1].score > tgt[0].score


def test_lotus_petal_cast_for_a_follow_up_and_kept_without_one():
    a = agent()
    req = scene(H("Lotus Petal", "Vampiric Tutor"), lands=("Island",), turn=1)
    out = advice(a, req, "Lotus Petal")[0]
    assert out.score >= 5
    off = scene(H("Lotus Petal"), turn=1, commanders=[])
    assert score(a, off, "Lotus Petal") == -3.0


def test_lotus_petal_sacrifice_only_when_something_needs_the_mana():
    a = agent()
    petal = card("Lotus Petal", id="lp")
    ch = activate("Lotus Petal", "lp", ["Sacrifice {this}: Add one mana of any color."])
    yes = scene(H("Vampiric Tutor"), lands=("Island",), extra=[petal], choices=[ch])
    out = hook(a, yes, "Lotus Petal", "activate", ch, "sacrifice {this}: add one mana of any color.")
    assert out[0].score == 6.0
    no = scene([], extra=[petal], choices=[ch], commanders=[])
    assert hook(a, no, "Lotus Petal", "activate", ch, "sacrifice {this}: add one mana of any color.")[0].score == -8.0
    assert hook(a, no, "Lotus Petal", "activate", ch, "something") == []


@pytest.mark.parametrize("guide,cols", [("Elvish Spirit Guide", "G"), ("Simian Spirit Guide", "R")])
def test_spirit_guides_are_never_cast_as_a_creature_and_exile_only_for_a_follow_up(guide, cols):
    a = agent()
    cast_req = scene(H(guide))
    assert score(a, cast_req, guide) <= -4.0
    ch = activate(guide, "h0", ["Exile {this} from your hand: Add {%s}." % cols])
    text = "exile {this} from your hand: add {%s}." % cols.lower()
    yes_hand = H(guide, "Fiery Confluence" if cols == "R" else "Birds of Paradise")
    yes = scene(yes_hand, lands=("Mountain", "Mountain", "Island") if cols == "R" else ("Island", "Swamp"),
                choices=[ch], turn=2)
    out = hook(a, yes, guide, "activate", ch, text)
    assert out[0].score > 0 and out[0].target is not None
    no = scene(H(guide), choices=[ch], turn=2)
    assert hook(a, no, guide, "activate", ch, text)[0].score == -8.0


def test_temporary_mana_cast_is_held_by_a_reservation_when_a_line_is_one_piece_short():
    a = agent()
    req = scene(H("Dark Ritual", "Thassa's Oracle"), lands=LANDS4)
    out = advice(a, req, "Dark Ritual")[0]
    assert out.score == -15.0 and out.band == "reservation" and out.combos
    guide = scene(H("Simian Spirit Guide", "Thassa's Oracle"), lands=LANDS4)
    assert score(a, guide, "Simian Spirit Guide") == -15.0
    petal = scene(H("Lotus Petal", "Thassa's Oracle"), lands=LANDS4)
    assert score(a, petal, "Lotus Petal") == -15.0


def test_temporary_mana_reserve_hook_reserves_with_a_line_and_not_without():
    a = agent()
    req = scene(H("Dark Ritual", "Thassa's Oracle"), lands=LANDS4)
    res = hook(a, req, "Dark Ritual", "reserve")
    assert len(res) == 1 and res[0].kind == "temporary_mana" and res[0].hard is False and res[0].what == ["Dark Ritual"]
    s = S(a, req)
    assert res[0].check(s) is True
    gone = scene(H("Dark Ritual"), lands=LANDS4)
    assert res[0].check(S(a, gone)) is False
    assert hook(a, gone, "Dark Ritual", "reserve") == []
    assert hook(a, req, "Dark Ritual", "reserve", cedh=False) == []
    off_hand = scene(H("Thassa's Oracle"), lands=LANDS4, extra=[card("Dark Ritual", id="dr")])
    assert hook(a, off_hand, "Dark Ritual", "reserve") == []


def test_ritual_in_a_ready_line_is_left_to_the_planner_with_a_small_bonus():
    a = agent()
    req = scene(H("Dark Ritual", "Thassa's Oracle", "Demonic Consultation"), lands=LANDS4)
    out = advice(a, req, "Dark Ritual")[0]
    assert out.score == 2.0 and out.timing == "now"
    ch = activate("Simian Spirit Guide", "h0", ["Exile {this} from your hand: Add {R}."])
    g = scene(H("Simian Spirit Guide", "Thassa's Oracle", "Demonic Consultation"), lands=LANDS4, choices=[ch])
    assert hook(a, g, "Simian Spirit Guide", "activate", ch, "exile {this} from your hand: add {r}.")[0].score == 3.0
    near = scene(H("Simian Spirit Guide", "Thassa's Oracle"), lands=LANDS4, choices=[ch])
    out2 = hook(a, near, "Simian Spirit Guide", "activate", ch, "exile {this} from your hand: add {r}.")
    assert out2[0].score == -10.0 and out2[0].band == "reservation"


def test_jeskas_will_casts_for_a_follow_up_when_the_opponent_holds_cards():
    a = agent()
    req = scene(H("Jeska's Will", "Fiery Confluence"), lands=("Mountain", "Mountain", "Mountain"), opp_hand=6)
    out = advice(a, req, "Jeska's Will")[0]
    assert out.score >= 4 and out.target == "Fiery Confluence" and out.features["red"] == 6
    empty = scene(H("Jeska's Will"), lands=("Mountain", "Mountain", "Mountain"), opp_hand=0)
    off = advice(a, empty, "Jeska's Will")[0]
    assert off.score == -6.0 and off.timing == "hold"


def test_jeskas_will_exile_mode_with_the_commander_out_and_with_spare_mana():
    a = agent()
    tymna = creature("Tymna the Weaver", 2, 2, is_commander=True)
    out = advice(a, scene(H("Jeska's Will"), lands=("Mountain",) * 3, opp_hand=4, extra=[tymna]), "Jeska's Will")[0]
    assert out.score == 3.0 and out.features["both_modes"] is True
    spare = scene(H("Jeska's Will"), lands=("Mountain",) * 6)
    assert score(a, spare, "Jeska's Will") == 1.0


def test_jeskas_will_mode_prompt_prefers_the_mode_that_matters():
    a = agent()
    modes = [{"id": "m1", "description": "Add {R} for each card in target opponent's hand."},
             {"id": "m2", "description": "Exile the top three cards of your library. You may play them this turn."},
             {"id": "m3", "description": "Done"}, {"id": "m4", "description": "Cancel"}]
    req = scene(H("Jeska's Will", "Fiery Confluence"), lands=("Mountain",) * 3, opp_hand=6)
    out = hook(a, req, "Jeska's Will", "target", modes, "Choose modes (selected 0 of 2)")
    by = {x.action["choice"]: x.score for x in out}
    assert by["m1"] == 6.0 and by["m4"] == -50.0 and by["m3"] == -2.0
    out2 = hook(a, req, "Jeska's Will", "target", modes, "Choose modes (selected 1 of 2)")
    assert {x.action["choice"]: x.score for x in out2}["m3"] == 7.0       # one mode taken, no commander: stop
    tymna = creature("Tymna the Weaver", 2, 2, is_commander=True)
    both = scene(H("Jeska's Will"), lands=("Mountain",) * 3, opp_hand=6, extra=[tymna])
    out3 = hook(a, both, "Jeska's Will", "target", modes, "selected 1 of 2")
    assert {x.action["choice"]: x.score for x in out3}["m3"] == 1.0       # commander out: take both modes
    dry = scene(H("Jeska's Will"), lands=("Mountain",) * 3, opp_hand=0)
    by2 = {x.action["choice"]: x.score for x in hook(a, dry, "Jeska's Will", "target", modes, "selected 0 of 2")}
    assert by2["m1"] == -4.0 and by2["m2"] == 5.0


# ---- dorks ----------------------------------------------------------------------------------------------------------

def test_birds_early_with_a_missing_colour_beats_late_and_halfling_serves_the_commander():
    a = agent()
    early = score(a, scene(H("Birds of Paradise", "Vampiric Tutor"), lands=("Island",), turn=2), "Birds of Paradise")
    late = score(a, scene(H("Birds of Paradise"), turn=29), "Birds of Paradise")
    assert early >= 8 and late < 4
    h_out = advice(a, scene(H("Delighted Halfling"), turn=2), "Delighted Halfling")[0]
    assert "cannot be countered" in h_out.explanation and h_out.score >= 8
    h_cmd_out = advice(a, scene(H("Delighted Halfling"), turn=2, commanders=[]), "Delighted Halfling")[0]
    assert h_cmd_out.score < h_out.score


# ---- lands: duals, fixers, pain -------------------------------------------------------------------------------------

DUALS = [("Badlands", "BR", "Vampiric Tutor"), ("Plateau", "RW", "Swords to Plowshares"),
         ("Scrubland", "WB", "Vampiric Tutor"), ("Tropical Island", "GU", "Birds of Paradise"),
         ("Tundra", "WU", "Swords to Plowshares"), ("Underground Sea", "UB", "Vampiric Tutor"),
         ("Volcanic Island", "UR", "Fiery Confluence")]


@pytest.mark.parametrize("name,cols,wanted", DUALS)
def test_dual_land_values_covering_a_missing_colour_over_a_land_we_do_not_need(name, cols, wanted):
    a = agent()
    ch = LC(name, "d")
    need = scene(H(wanted) + [land(name, id="d")], lands=(), choices=[ch], commanders=[])
    idle = scene([land(name, id="d")], lands=(), choices=[ch], commanders=[])
    g = hook(a, need, name, "cast", ch)[0]
    b = hook(a, idle, name, "cast", ch)[0]
    assert g.score > b.score and b.score == pytest.approx(0.3)
    assert g.features["covers"] and set(g.features["covers"]) <= set(cols)


def test_command_tower_fixes_in_a_multicolour_identity_and_is_a_basic_in_mono_colour():
    a = agent()
    ch = LC("Command Tower", "ct")
    req = scene(H("Swords to Plowshares") + [land("Command Tower", id="ct")], lands=(), choices=[ch], commanders=[])
    out = hook(a, req, "Command Tower", "cast", ch)[0]
    assert out.score >= 1.8 and "W" in out.features["covers"]
    mono = agent()
    mono.profile.colors = "U"
    assert hook(mono, req, "Command Tower", "cast", ch)[0].score == -0.5


@pytest.mark.parametrize("name", ["City of Brass", "Mana Confluence"])
def test_pain_lands_are_fine_at_high_life_and_avoided_at_low_life(name):
    a = agent()
    ch = LC(name, "pl")
    kw = dict(choices=[ch], lands=(), commanders=[])
    two_missing = H("Swords to Plowshares", "Vampiric Tutor") + [land(name, id="pl")]
    healthy = scene(two_missing, **kw)
    low = scene(two_missing, life=4, **kw)
    h, lo = hook(a, healthy, name, "cast", ch)[0], hook(a, low, name, "cast", ch)[0]
    assert h.score > 0 and lo.score < -4 and h.features["missing"] == ["B", "W"]
    idle = scene([land(name, id="pl")], **kw)
    assert hook(a, idle, name, "cast", ch)[0].score == -0.5


def test_exotic_orchard_is_dead_without_opposing_lands_and_fixes_with_them():
    a = agent()
    ch = LC("Exotic Orchard", "eo")
    hand = H("Swords to Plowshares") + [land("Exotic Orchard", id="eo")]
    dead = scene(hand, lands=(), choices=[ch], commanders=[])
    assert hook(a, dead, "Exotic Orchard", "cast", ch)[0].score == -4.0
    live = scene(hand, lands=(), choices=[ch], commanders=[], opp_bf=[land("Plains")])
    out = hook(a, live, "Exotic Orchard", "cast", ch)[0]
    assert out.score == 0.5 and out.features["opponent_colours"] == ["W"]


def test_ancient_tomb_turn_one_with_a_colourless_payoff_but_never_at_low_life():
    a = agent()
    ch = LC("Ancient Tomb", "at")
    hand = H("Rhystic Study") + [land("Ancient Tomb", id="at")]
    kw = dict(lands=(), choices=[ch], turn=1, commanders=[])
    good = hook(a, scene(hand, **kw), "Ancient Tomb", "cast", ch)[0]
    low = hook(a, scene(hand, life=8, **kw), "Ancient Tomb", "cast", ch)[0]
    assert good.score > 0 and low.score < 0 and good.score - low.score == pytest.approx(3.0)


def test_city_of_traitors_with_no_other_land_is_a_free_burst_and_taps_before_a_land_drop():
    a = agent()
    ch = LC("City of Traitors", "ct")
    req = scene([land("City of Traitors", id="ct")], lands=(), choices=[ch], commanders=[])
    assert hook(a, req, "City of Traitors", "cast", ch)[0].score == 2.0
    city = card("City of Traitors", id="city", is_land=True)
    drop = LC("Island", "i2")
    play = scene(H("Rhystic Study") + [land("Island", id="i2")], lands=("Island",), extra=[city],
                 choices=[drop], commanders=[])
    out = hook(a, play, "City of Traitors", "modify", drop, True)
    assert out and out[0].score == -3.0 and "tap City" in out[0].explanation
    spent = scene(H("Rhystic Study") + [land("Island", id="i2")], lands=("Island",),
                  extra=[dict(city, tapped=True)], choices=[drop], commanders=[])
    assert hook(a, spent, "City of Traitors", "modify", drop, True) == []
    assert hook(a, play, "City of Traitors", "modify", drop, False) == []
    assert hook(a, req, "City of Traitors", "modify", drop, True) == []


def test_mishras_workshop_with_artifacts_in_hand_beats_one_without_and_threat_scales():
    a = agent()
    ch = LC("Mishra's Workshop", "w")
    kw = dict(lands=("Island",), choices=[ch], commanders=[])
    good = hook(a, scene(H("Sol Ring") + [land("Mishra's Workshop", id="w")], **kw), "Mishra's Workshop", "cast", ch)[0]
    bad = hook(a, scene([land("Mishra's Workshop", id="w")], **kw), "Mishra's Workshop", "cast", ch)[0]
    assert good.score > 1.5 and bad.score < -1.0
    arts = [card("Sol Ring", id=f"a{i}") for i in range(3)]
    useful = threat_of(a, scene([], opp_bf=[card("Mishra's Workshop")] + arts), "Mishra's Workshop")
    assert useful.level == "useful" and useful.danger == 4.0
    idle = threat_of(a, scene([], opp_bf=[card("Mishra's Workshop")]), "Mishra's Workshop")
    assert idle.level == "powerful" and idle.danger == 2.5
    assert threat_of(a, scene([], opp_bf=[card("Mishra's Workshop")]), "Mishra's Workshop", zone="opp_hand") is None


def test_gaeas_cradle_needs_creatures_and_cheap_creatures_come_before_tapping_it():
    a = agent()
    ch = LC("Gaea's Cradle", "gc")
    hand = [land("Gaea's Cradle", id="gc")]
    none = scene(hand, choices=[ch])
    assert hook(a, none, "Gaea's Cradle", "cast", ch)[0].score == -6.0
    crew = [creature("Llanowar Elves", id=f"c{i}") for i in range(4)]
    four = scene(hand, choices=[ch], extra=crew)
    assert hook(a, four, "Gaea's Cradle", "cast", ch)[0].score == 2.5
    cradle = card("Gaea's Cradle", id="cr", is_land=True)
    elf = cast("Llanowar Elves", "e9")
    play = scene(H("Llanowar Elves"), extra=[cradle] + crew, choices=[elf])
    out = hook(a, play, "Gaea's Cradle", "modify", elf, True)
    assert out and out[0].score == 1.5
    big = cast("Consecrated Sphinx", "e8")
    assert hook(a, scene(H("Consecrated Sphinx"), extra=[cradle] + crew, choices=[big]),
                "Gaea's Cradle", "modify", big, True) == []
    tapped = scene(H("Llanowar Elves"), extra=[dict(cradle, tapped=True)] + crew, choices=[elf])
    assert hook(a, tapped, "Gaea's Cradle", "modify", elf, True) == []


def test_serras_sanctum_counts_enchantments_and_both_count_lands_grade_opposing_boards():
    a = agent()
    ch = LC("Serra's Sanctum", "ss")
    hand = [land("Serra's Sanctum", id="ss")]
    none = hook(a, scene(hand, choices=[ch]), "Serra's Sanctum", "cast", ch)[0]
    ench = [card("Rhystic Study", id=f"e{i}") for i in range(3)]
    some = hook(a, scene(hand, choices=[ch], extra=ench), "Serra's Sanctum", "cast", ch)[0]
    assert none.score == -6.0 and some.score == 2.0
    crew = [creature("Llanowar Elves", id=f"c{i}") for i in range(4)]
    t = threat_of(a, scene([], opp_bf=[card("Gaea's Cradle")] + crew), "Gaea's Cradle")
    assert t.level == "useful" and t.danger == 5.0
    t2 = threat_of(a, scene([], opp_bf=[card("Gaea's Cradle")]), "Gaea's Cradle")
    assert t2.level == "powerful" and t2.danger == 3.0
    t3 = threat_of(a, scene([], opp_bf=[card("Serra's Sanctum")] + [card("Rhystic Study", id=f"o{i}") for i in range(4)]),
                   "Serra's Sanctum")
    assert t3.level == "useful"
    assert threat_of(a, scene([], opp_bf=[card("Gaea's Cradle")]), "Gaea's Cradle", zone="opp_hand") is None


def test_field_of_the_dead_is_tapped_so_it_waits_with_a_castable_spell_but_pays_off_at_seven_names():
    a = agent()
    ch = LC("Field of the Dead", "fd")
    hand = [land("Field of the Dead", id="fd")]
    waits = scene(hand + H("Rhystic Study"), choices=[ch])
    assert hook(a, waits, "Field of the Dead", "cast", ch)[0].score < -1
    names = ("Island", "Swamp", "Underground Sea", "Plains", "Mountain", "Forest")
    seven = scene(hand, lands=names, choices=[ch])
    out = hook(a, seven, "Field of the Dead", "cast", ch)[0]
    assert out.features["distinct"] == 7 and out.score >= 3


def test_cavern_of_souls_names_the_commanders_type_and_the_creatures_in_hand():
    a = agent()
    req = scene(H("Thassa's Oracle"), lands=("Island",))
    opts = [{"id": "t1", "description": "Human"}, {"id": "t2", "description": "Merfolk"}, {"id": "t3", "description": "Dragon"}]
    out = hook(a, req, "Cavern of Souls", "target", opts, "Choose a creature type")
    by = {x.action["choice"]: x.score for x in out}
    assert by["t1"] > by["t3"] and by["t2"] > by["t3"] and by["t3"] <= 0.3
    ch = LC("Cavern of Souls", "cv")
    assert hook(a, scene([land("Cavern of Souls", id="cv")], choices=[ch]), "Cavern of Souls", "cast", ch)[0].score == 0.5


def test_gemstone_caverns_exiles_an_expendable_card_and_keeps_a_hand_of_keepers():
    a = agent()
    spare = [land("Island", id="l1"), land("Swamp", id="l2"), land("Plains", id="l3")]
    req = scene([card("Gemstone Caverns", id="gc", is_land=True)] + spare + H("Thassa's Oracle"), lands=())
    out = hook(a, req, "Gemstone Caverns", "ask", "Begin the game with Gemstone Caverns on the battlefield?")
    assert out[0].action == {"choice": "yes"} and out[0].target in ("Island", "Swamp", "Plains")
    keepers = scene([card("Gemstone Caverns", id="gc", is_land=True)] + H("Thassa's Oracle", "Demonic Consultation"),
                    lands=())
    assert hook(a, keepers, "Gemstone Caverns", "ask", "Begin?")[0].action == {"choice": "no"}
    tgt = hook(a, req, "Gemstone Caverns", "target", [target_choice("Island", "l1"), target_choice("Thassa's Oracle", "h0")],
               "Exile a card from your hand")
    assert tgt[0].score > tgt[1].score and tgt[0].score > 0


def test_starting_town_is_untapped_early_and_a_tempo_loss_later_with_a_castable_spell():
    a = agent()
    ch = LC("Starting Town", "st")
    early = scene([land("Starting Town", id="st")], choices=[ch], turn=2)
    assert hook(a, early, "Starting Town", "cast", ch)[0].score == 1.0
    late = scene([land("Starting Town", id="st")] + H("Rhystic Study"), choices=[ch], turn=21)
    assert hook(a, late, "Starting Town", "cast", ch)[0].score == -3.0
    idle = scene([land("Starting Town", id="st")], choices=[ch], turn=21)
    assert hook(a, idle, "Starting Town", "cast", ch)[0].score == -0.5


def test_talon_gates_activation_and_phase_out_target():
    a = agent()
    ch = activate("Talon Gates of Madara", "tg", ["{4}: Put a land card from your hand onto the battlefield."])
    text = "{4}: put a land card from your hand onto the battlefield."
    spare = scene([], lands=("Island",) * 5, extra=[card("Talon Gates of Madara", id="tg", is_land=True)], choices=[ch])
    out = hook(a, spare, "Talon Gates of Madara", "activate", ch, text)
    assert out[0].score == 1.5
    busy = scene([land("Island", id="a1"), land("Swamp", id="a2")] + H("Rhystic Study"), lands=("Island",) * 5, choices=[ch])
    assert hook(a, busy, "Talon Gates of Madara", "activate", ch, text)[0].score == -5.0
    assert hook(a, spare, "Talon Gates of Madara", "activate", ch, "something else") == []
    mine = creature("Tymna the Weaver", 2, 2, id="cm", is_commander=True)
    opp = creature("Opp Dude", 2, 2, id="od")
    stack = [{"owner": "Opp1", "controller": "Opp1", "name": "Swords to Plowshares"}]
    threatened = scene([], extra=[mine], opp_bf=[opp], stack=stack)
    choices = [target_choice("Tymna the Weaver", "cm"), target_choice("Opp Dude", "od")]
    t = hook(a, threatened, "Talon Gates of Madara", "target", choices, "Choose a creature to phase out")
    assert t[0].score == 7.0 and t[1].score == -2.0
    calm = scene([], extra=[mine], opp_bf=[opp])
    assert hook(a, calm, "Talon Gates of Madara", "target", choices, "x")[0].score == -3.0


def test_emergence_zone_is_sacrificed_only_for_a_flash_payoff():
    a = agent()
    ch = activate("Emergence Zone", "ez", ["{1}, {T}, Sacrifice {this}: You may cast spells this turn as though they had flash."])
    text = "{1}, {t}, sacrifice {this}: you may cast spells this turn as though they had flash."
    idle = scene(H("Rhystic Study"), lands=LANDS4, extra=[card("Emergence Zone", id="ez", is_land=True)], choices=[ch])
    assert hook(a, idle, "Emergence Zone", "activate", ch, text)[0].score == -8.0
    go = scene(H("Thassa's Oracle", "Demonic Consultation"), lands=LANDS4,
               extra=[card("Emergence Zone", id="ez", is_land=True)], choices=[ch])
    assert hook(a, go, "Emergence Zone", "activate", ch, text)[0].score == 6.0
    sorcery = scene(H("Fiery Confluence"), lands=("Mountain", "Mountain", "Mountain", "Mountain"),
                    extra=[card("Emergence Zone", id="ez", is_land=True)], choices=[ch], active="Opp1",
                    step="END_TURN", commanders=[])
    out = hook(a, sorcery, "Emergence Zone", "activate", ch, text)
    assert out[0].score == -8.0 and "payoff" in out[0].explanation     # a bare sorcery is no live line: keep the land
    zc = LC("Emergence Zone", "z")
    assert hook(a, scene([land("Emergence Zone", id="z")], choices=[zc]), "Emergence Zone", "cast", zc)[0].score == -1.0


# ---- fetch lands ----------------------------------------------------------------------------------------------------

FETCH_EXTRA = ["Bayou", "Savannah", "Taiga", "Tropical Island"]
FETCHES = [("Arid Mesa", "Fiery Confluence", "R"), ("Bloodstained Mire", "Fiery Confluence", "R"),
           ("Flooded Strand", "Swords to Plowshares", "W"), ("Marsh Flats", "Swords to Plowshares", "W"),
           ("Misty Rainforest", "Birds of Paradise", "G"), ("Polluted Delta", "Demonic Consultation", "B"),
           ("Scalding Tarn", "Fiery Confluence", "R"), ("Verdant Catacombs", "Birds of Paradise", "G"),
           ("Windswept Heath", "Birds of Paradise", "G"), ("Wooded Foothills", "Fiery Confluence", "R")]


def fetch_ctx(name, need, *, life=40, graveyard=(), hand=None, lands=("Island",)):
    ch = activate(name, "f", [f"{{T}}, Pay 1 life, Sacrifice {{this}}: Search your library for a land card, put it onto "
                              "the battlefield, then shuffle."])
    h = H(need) if hand is None else hand
    req = scene(h, lands=lands, extra=[card(name, id="f", is_land=True)], choices=[ch], life=life,
                graveyard=graveyard, commanders=[])
    return ch, req, "search your library for a land card, put it onto the battlefield, then shuffle."


@pytest.mark.parametrize("name,need,colour", FETCHES)
def test_fetch_land_cracks_for_a_missing_colour_and_never_at_two_life(name, need, colour):
    a = agent(extra_cards=FETCH_EXTRA)
    ch, req, text = fetch_ctx(name, need)
    out = hook(a, req, name, "activate", ch, text)[0]
    assert out.score >= 5.5 and colour in out.explanation
    ch2, req2, _ = fetch_ctx(name, need, life=2)
    assert hook(a, req2, name, "activate", ch2, text)[0].score == -12.0


@pytest.mark.parametrize("name,need,colour", FETCHES)
def test_fetch_land_drop_is_untapped_fixer_valued_by_what_it_can_find(name, need, colour):
    a = agent(extra_cards=FETCH_EXTRA)
    ch = LC(name, "f")
    req = scene(H(need) + [land(name, id="f")], lands=("Island",), choices=[ch], commanders=[])
    out = hook(a, req, name, "cast", ch)[0]
    assert out.score >= 1.6 and out.features["targets"]


def test_fetch_land_with_nothing_left_to_fetch_is_a_plain_land_that_holds_its_crack():
    a = agent()
    ch = LC("Polluted Delta", "f")
    req = scene([land("Polluted Delta", id="f")], choices=[ch])
    s = S(a, req)
    adv = build_registry().get("Polluted Delta")
    s.__dict__["library_assumed"] = set()
    assert adv.cast(s, ch)[0].score == -6.0
    act, _r, text = fetch_ctx("Polluted Delta", "Demonic Consultation")
    s2 = S(a, _r)
    s2.__dict__["library_assumed"] = set()
    assert adv.activate(s2, act, text)[0].score == -10.0


def test_fetch_land_low_life_holds_unless_a_colour_is_missing_and_ignores_other_abilities():
    a = agent()
    ch, req, text = fetch_ctx("Polluted Delta", "Brainstorm", life=7, lands=("Island",), hand=[])
    assert hook(a, req, "Polluted Delta", "activate", ch, text)[0].score == -6.0
    ch2, req2, _ = fetch_ctx("Polluted Delta", "Demonic Consultation", life=7)
    assert hook(a, req2, "Polluted Delta", "activate", ch2, text)[0].score > 0
    assert hook(a, req, "Polluted Delta", "activate", ch, "something else") == []


@pytest.mark.parametrize("fixable", [True, False])
def test_fetch_land_holds_while_a_tutored_card_sits_on_top_via_the_shared_helper(fixable):
    a = agent()
    need = "Demonic Consultation" if fixable else "Brainstorm"
    hand = H(need) if fixable else []
    ch, req, text = fetch_ctx("Polluted Delta", need, hand=hand)
    note_top_known(S(a, req), "Thassa's Oracle", "Vampiric Tutor")
    out = hook(a, req, "Polluted Delta", "activate", ch, text)[0]
    assert out.score == (-4.0 if fixable else -12.0)
    assert "shuffle" in out.explanation and out.timing == "hold"


def test_fetch_land_target_prefers_the_missing_colour_and_the_untapped_land():
    a = agent()
    ch, req, text = fetch_ctx("Polluted Delta", "Demonic Consultation")
    out = hook(a, req, "Polluted Delta", "target", [target_choice("Underground Sea", "u"), target_choice("Island", "i"),
                                                    target_choice("Brainstorm", "b")], "Choose a land")
    by = {x.target or "": x.score for x in out}
    assert out[0].score > out[1].score and out[2].score == -5.0 and out[0].target == "Underground Sea"


# ---- channel lands -------------------------------------------------------------------------------------------------

CHANNEL = {"Boseiju, Who Endures": ("Rhystic Study", "Collector Ouphe", ("Forest", "Forest", "Island", "Island")),
           "Otawara, Soaring City": ("Consecrated Sphinx", "Island", ("Island", "Island", "Island", "Island", "Island", "Island"))}
CH_TEXT = "channel — {1}{g}, discard this card: destroy target artifact, enchantment, or nonbasic land an opponent controls."


def channel_req(name, opp_card, lands, **kw):
    ch = activate(name, "b", ["Channel - discard this card"])
    return ch, scene([card(name, id="b", is_land=True)], lands=lands, opp_bf=[card(opp_card, id="x")] if opp_card else (),
                     choices=[ch], commanders=[], **kw)


@pytest.mark.parametrize("name", list(CHANNEL))
def test_channel_land_channels_a_real_threat_and_keeps_the_land_when_nothing_is_worth_it(name):
    a = agent()
    good, _dud, lands = CHANNEL[name]
    ch, req = channel_req(name, good, lands)
    out = hook(a, req, name, "activate", ch, CH_TEXT)[0]
    assert out.score > 0 and out.target == good and out.requires["mana"]
    ch2, req2 = channel_req(name, None, lands)
    out2 = hook(a, req2, name, "activate", ch2, CH_TEXT)[0]
    assert out2.score == -10.0 and out2.timing == "hold"
    assert hook(a, req2, name, "activate", ch2, "{t}: add {c}.") == []


@pytest.mark.parametrize("name", list(CHANNEL))
def test_channel_land_cannot_channel_without_the_mana_and_the_land_drop_is_held_for_a_target(name):
    a = agent()
    good, _dud, lands = CHANNEL[name]
    ch, req = channel_req(name, good, ("Island",))
    out = hook(a, req, name, "activate", ch, CH_TEXT)[0]
    assert out.score == -10.0 and "cannot pay" in out.explanation
    # with a worthwhile target and a spare land in hand the land drop itself is withheld; without a target it is plain
    drop = LC(name, "b")
    hand = [card(name, id="b", is_land=True), land("Island", id="l2")]
    held = scene(hand, lands=lands, opp_bf=[card(good, id="x")], choices=[drop], commanders=[])
    h = hook(a, held, name, "cast", drop)[0]
    assert h.score == -3.0 and h.features["target"] == good
    bare = scene(hand, lands=lands, choices=[drop], commanders=[])
    assert hook(a, bare, name, "cast", drop)[0].score == 0.0


def test_boseiju_channels_a_remove_now_engine_in_the_victory_band():
    a = agent()
    kin = creature("Kinnan, Bonder Prodigy", 2, 2, id="k")
    ch = activate("Boseiju, Who Endures", "b", ["Channel - discard this card"])
    req = scene([card("Boseiju, Who Endures", id="b", is_land=True)], lands=("Forest", "Forest", "Island", "Island"),
                opp_bf=[card("Basalt Monolith", id="bm"), kin], choices=[ch], commanders=[])
    out = hook(a, req, "Boseiju, Who Endures", "activate", ch, CH_TEXT)[0]
    assert out.band == "victory" and out.score == 30.0 and out.target == "Basalt Monolith"


def test_otawara_channel_cost_drops_with_our_legendary_creatures_and_stack_timing():
    a = agent()
    legend = creature("Tymna the Weaver", 2, 2, supertypes=["Legendary"], is_commander=True)
    ch, req = channel_req("Otawara, Soaring City", "Consecrated Sphinx", ("Island", "Island", "Island", "Island", "Island", "Island"))
    base = build_registry().get("Otawara, Soaring City").channel_cost(S(a, req))
    assert base == "{3}{U}"
    ch2 = activate("Otawara, Soaring City", "b", ["Channel - discard this card"])
    req2 = scene([card("Otawara, Soaring City", id="b", is_land=True)], lands=("Island",) * 4, extra=[legend],
                 opp_bf=[card("Consecrated Sphinx", id="x")], choices=[ch2], commanders=[])
    assert build_registry().get("Otawara, Soaring City").channel_cost(S(a, req2)) == "{2}{U}"


@pytest.mark.parametrize("name", list(CHANNEL))
def test_channel_land_target_hook_never_picks_our_own_permanent(name):
    a = agent()
    good, _d, lands = CHANNEL[name]
    mine = card("Sol Ring", id="mine")
    req = scene([], lands=lands, extra=[mine], opp_bf=[card(good, id="x")], commanders=[])
    out = hook(a, req, name, "target", [target_choice("Sol Ring", "mine"), target_choice(good, "x"),
                                        target_choice("Ghost", "none")], "Choose target")
    assert out[0].score == -20.0 and out[1].score > 0 and len(out) == 2


# ---- treasure engines ------------------------------------------------------------------------------------------------

def test_smothering_tithe_early_against_draw_engines_beats_a_quiet_table_and_late_game():
    a = agent()
    engines = [card("Rhystic Study", id="e1"), card("Mystic Remora", id="e2")]
    quiet = score(a, scene(H("Smothering Tithe"), turn=2), "Smothering Tithe")
    busy = score(a, scene(H("Smothering Tithe"), turn=2, opp_bf=engines), "Smothering Tithe")
    late = score(a, scene(H("Smothering Tithe"), turn=29), "Smothering Tithe")
    assert busy == pytest.approx(quiet + 3.0) and quiet == 5.0 and late == 2.0


def test_smothering_tithe_tax_is_paid_only_with_idle_mana():
    a = agent()
    msg = "Pay {2}?"
    idle = scene([], lands=("Island",) * 4)
    assert hook(a, idle, "Smothering Tithe", "ask", msg)[0].action == {"choice": "yes"}
    busy = scene(H("Rhystic Study"), lands=("Island",) * 3)
    assert hook(a, busy, "Smothering Tithe", "ask", msg)[0].action == {"choice": "no"}
    assert hook(a, idle, "Smothering Tithe", "ask", "Discard a card?") == []


def test_lotho_costs_life_so_it_is_held_back_at_low_life():
    a = agent()
    healthy = score(a, scene(H("Lotho, Corrupt Shirriff"), turn=2), "Lotho, Corrupt Shirriff")
    low = score(a, scene(H("Lotho, Corrupt Shirriff"), turn=2, life=9), "Lotho, Corrupt Shirriff")
    assert healthy == 4.5 and low == pytest.approx(healthy - 3.0)


def test_gleaming_splendor_draw_ability_only_at_the_end_of_an_opponents_turn():
    a = agent()
    ch = activate("Gleaming Splendor", "gs", ["{2}{W}: Two target players each draw a card."])
    text = "{2}{w}: two target players each draw a card."
    now = scene([], lands=("Plains", "Island", "Island"), extra=[card("Gleaming Splendor", id="gs")], choices=[ch])
    assert hook(a, now, "Gleaming Splendor", "activate", ch, text)[0].score == -5.0
    theirs = scene([], lands=("Plains", "Island", "Island"), extra=[card("Gleaming Splendor", id="gs")], choices=[ch],
                   active="Opp1", step="END_TURN")
    out = hook(a, theirs, "Gleaming Splendor", "activate", ch, text)[0]
    assert out.score == 2.5 and out.timing == "end_of_turn"
    assert hook(a, theirs, "Gleaming Splendor", "activate", ch, "something else") == []
    assert score(a, scene(H("Gleaming Splendor"), turn=2), "Gleaming Splendor") == 4.5


def test_tataru_taru_draws_on_entering_and_gives_the_optional_draw_to_the_weakest_opponent():
    a = agent()
    assert score(a, scene(H("Tataru Taru"), turn=2), "Tataru Taru") == 5.5
    big = [creature("Consecrated Sphinx", 4, 6, id=f"b{i}") for i in range(3)]
    o = [player("Opp1", battlefield=big, hand_size=0), player("Opp2", hand_size=0), player("Opp3", hand_size=0)]
    req = request(me=me_player(H("Tataru Taru")), opps=o, choices=[])
    out = hook(a, req, "Tataru Taru", "target", [{"name": "Opp1", "id": "o1"}, {"name": "Opp2", "id": "o2"}], "Choose a player")
    assert out[1].score > out[0].score
    assert hook(a, req, "Smothering Tithe", "target", [{"name": "Opp1", "id": "o1"}], "Choose a player") == []


@pytest.mark.parametrize("name,restricts", [("Smothering Tithe", ("draw",)), ("Lotho, Corrupt Shirriff", ("second_spell",)),
                                            ("Gleaming Splendor", ("extra_draw",)), ("Tataru Taru", ("draw",))])
def test_treasure_engine_threat_restricts_our_draws_and_is_more_urgent_than_idle_when_they_hold_cards(name, restricts):
    a = agent()
    t = threat_of(a, scene([], opp_bf=[card(name)], opp_hand=1), name)
    assert t.restricts == restricts and t.level == "powerful"
    assert threat_of(a, scene([], opp_bf=[card(name)], opp_hand=1), name, zone="opp_graveyard") is None
    t2 = threat_of(a, scene([], opp_bf=[card(name)], opp_hand=7), name)
    assert t2.level == "useful"


# ---- mulligan hooks --------------------------------------------------------------------------------------------------

def mull(a, hand_names, name, deck="bluefarm"):
    hand = [card(n, id=f"m{i}") for i, n in enumerate(hand_names)]
    req = scene(hand, lands=(), deck=deck)
    return build_registry().get(name).mulligan(S(a, req), hand_names)


@pytest.mark.parametrize("name", MINE)
def test_every_mana_card_with_a_mulligan_hook_returns_a_bounded_value(name):
    a = agent()
    adv = build_registry().get(name)
    if "mulligan" not in adv.hooks:
        pytest.skip("no mulligan hook")
    v = mull(a, [name, "Island", "Swamp", "Underground Sea", "Brainstorm", "Vampiric Tutor", "Swords to Plowshares"], name)
    assert isinstance(v, float) and -3.0 <= v <= 3.0


def test_mulligan_values_of_the_best_openers_beat_the_marginal_ones():
    a = agent()
    assert mull(a, ["Sol Ring"], "Sol Ring") == 2.5 and mull(a, ["Mana Vault"], "Mana Vault") == 2.0
    assert mull(a, ["Birds of Paradise"], "Birds of Paradise") == 1.2
    assert mull(a, ["Mox Opal"], "Mox Opal") == 0.3 and mull(a, ["Mox Amber"], "Mox Amber") == 0.3
    assert mull(a, ["Lotus Petal"] + ["x"] * 6, "Lotus Petal") == 0.6 and mull(a, ["Lotus Petal"], "Lotus Petal") == 0.0
    assert mull(a, ["Elvish Spirit Guide"], "Elvish Spirit Guide") == 0.6
    assert mull(a, ["Gemstone Caverns"], "Gemstone Caverns") == 0.4 and mull(a, ["Polluted Delta"], "Polluted Delta") == 0.2
    assert mull(a, ["Jeska's Will"], "Jeska's Will") == 0.0


def test_mulligan_rituals_are_dead_weight_without_a_payoff_and_good_with_one():
    a = agent()
    assert mull(a, ["Dark Ritual", "Island"], "Dark Ritual") == -0.3
    assert mull(a, ["Dark Ritual", "Thassa's Oracle"], "Dark Ritual") == 1.0
    assert mull(a, ["Culling the Weak", "Demonic Consultation"], "Culling the Weak") == 1.0


def test_mulligan_moxen_want_company():
    a = agent()
    spells = ["Brainstorm", "Vampiric Tutor", "Swords to Plowshares"]
    assert mull(a, ["Chrome Mox"] + spells, "Chrome Mox") == 1.2 and mull(a, ["Chrome Mox", "Island"], "Chrome Mox") == 0.5
    assert mull(a, ["Mox Diamond", "Island", "Swamp", "Plains"], "Mox Diamond") == 1.2
    assert mull(a, ["Mox Diamond", "Island"], "Mox Diamond") == 0.3


def test_mulligan_monolith_and_cradle_depend_on_their_company():
    a = agent("kinnan")
    assert mull(a, ["Basalt Monolith", "Kinnan, Bonder Prodigy"], "Basalt Monolith", "kinnan") == 0.8
    assert mull(a, ["Basalt Monolith", "Island"], "Basalt Monolith", "bluefarm") == -0.3
    assert mull(a, ["Grim Monolith", "Island"], "Grim Monolith", "bluefarm") == -0.3
    assert mull(a, ["Gaea's Cradle", "Birds of Paradise", "Llanowar Elves", "Delighted Halfling"], "Gaea's Cradle") == 0.3
    assert mull(a, ["Gaea's Cradle", "Island"], "Gaea's Cradle") == -0.7
    assert mull(a, ["Serra's Sanctum"], "Serra's Sanctum") == -0.3


def test_mulligan_choice_through_the_specialist_keeps_a_hand_with_good_openers():
    a = agent()
    legal = [{"id": "yes", "name": "Yes"}, {"id": "no", "name": "No"}]
    def ask(names):
        hand = [card(n, id=f"m{i}") for i, n in enumerate(names)]
        req = request(me=me_player(hand, lands=()), opps=opps(hand_size=7), choices=legal, response_type="boolean",
                      action_type="GAME_ASK", message="Mulligan?", turn=0, step="")
        return [r for r in staple_recs(a, req) if r.features.get("adviser") == "mulligan"]
    good = ask(["Sol Ring", "Mana Vault", "Island", "Island", "Swamp", "Underground Sea", "Brainstorm"])
    assert good and good[0].action == {"choice": "no"} and good[0].score > 3
    weak = ask(["Dark Ritual", "Culling the Weak", "Island", "Island", "Swamp", "Brainstorm", "Underground Sea"])
    assert weak and weak[0].score < 0


# ---- the full agent: SCS changes the chosen action ---------------------------------------------------------------------

def test_decide_scs_holds_mox_diamond_without_a_spare_land_but_casts_it_with_one():
    hand = H("Mox Diamond")
    req = scene(hand, lands=LANDS4)
    assert decide(agent(scs=True), req).params == {"choice": "no"}
    assert decide(agent(scs=False), req).params == {"choice": "h0"}
    spare = H("Mox Diamond") + [land("Plains", id="l1"), land("Mountain", id="l2")]
    req2 = scene(spare, lands=LANDS4)
    assert decide(agent(scs=True), req2).params == {"choice": "h0"}


def test_decide_scs_holds_chrome_mox_and_basalt_monolith_that_the_generalists_would_cast():
    for name in ("Chrome Mox", "Basalt Monolith"):
        req = scene(H(name), lands=LANDS4)
        assert decide(agent(scs=True), req).params == {"choice": "no"}, name
        assert decide(agent(scs=False), req).params == {"choice": "h0"}, name


def test_decide_scs_casts_basalt_monolith_when_kinnan_waits_in_the_command_zone():
    req = scene(H("Basalt Monolith"), lands=LANDS4, deck="kinnan")
    assert decide(agent("kinnan", scs=True), req).params == {"choice": "h0"}


def test_decide_scs_casts_sol_ring_on_turn_one_and_plays_the_petal_only_for_a_follow_up():
    req = scene(H("Sol Ring", "Demonic Consultation"), lands=("Island", "Swamp"), turn=1)
    d = decide(agent(scs=True), req)
    assert d.params == {"choice": "h0"} and "staple" in d.rationale
    petal = scene(H("Lotus Petal", "Vampiric Tutor"), lands=("Island", "Swamp"), turn=1)
    assert decide(agent(scs=True), petal).params == {"choice": "h0"}


def test_cavern_of_souls_names_the_type_of_the_lines_creature_as_it_enters():
    # gate run bf-v3 (BlueFarm g01-d865, round 6): 'Choose a creature type' came with Cavern still listed in hand
    # and nothing on the stack; no adviser answered and the fallback named 'Advisor'. Thassa's Oracle (a Merfolk
    # Wizard) is the line's creature: Cavern's coloured mana then pays for her and she cannot be countered
    import json as _json
    from pathlib import Path as _P
    from test_competitive import _replay
    r = _json.loads((_P(__file__).parent / "fixtures/gate-bf-v3-cavern.json").read_text(encoding="utf-8"))["98"]
    req = _replay(r)
    req.player_name = "BlueFarm"
    d = decide(agent("bluefarm", name="BlueFarm"), req)
    named = [c["description"] for c in r["legal"]["choices"]][int(d.params["choice"])]
    assert named in ("Merfolk", "Wizard"), d.rationale
