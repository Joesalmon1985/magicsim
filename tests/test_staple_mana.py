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
