"""When an ability on the stack is worth an answer that stops abilities (csi/interact/abilities.py), and a card exiled from a graveyard in
answer to the spell that needs it (graves.py), each with its near miss."""

from types import SimpleNamespace as NS

import pytest

from tests import test_aim
from tests.test_aim import CAT, LANDS, SISAY, position
from tests.test_one_answer import item

HASHATON, DACK, ORACLE = "Hashaton, Scarab's Fist", "Dack Fayden, Helping Hand", "Thassa's Oracle"
COPY = "Whenever you discard a creature card, you may pay {2}{U}. If you do, create a tapped token that's a copy of that card, except it's a 4/4 black Zombie."
SEARCH = "{W}{U}{B}{R}{G}: Search your library for a legendary permanent card with mana value less than Sisay's power, put that card onto the battlefield, then shuffle."
SEA = ["Underground Sea", "Watery Grave", "Tundra"]


@pytest.fixture(autouse=True)
def seats(monkeypatch):
    monkeypatch.setitem(test_aim.OPP, "Hashaton", HASHATON)
    monkeypatch.setitem(test_aim.OPP, "RogSi", "Rograkh, Son of Rohgahh + Silas Renn, Seeker Adept")


def ability(seat, source, text):
    return dict(item(seat, source, ability=True), source_card=source, ability_text=text)


def table(seat, board, stack, hand, yard=(), library=80, active="", goldfish=False, kind="priority"):
    part, ctx = position({seat: board}, kind="priority", hand=[(h, "cast") for h in hand], goldfish=goldfish)
    ctx.view.stack, ctx.kind = list(stack), kind
    ctx.view.active_player = active or ctx.view.me.name
    o = ctx.view.opponents[0]
    o.graveyard, o.library_size = [{"name": n} for n in yard], library
    ctx.view.hand = [NS(name=h, is_land=False, mana_cost=(CAT.get(h) or {}).get("mana_cost"), card=CAT.get(h)) for h in hand]
    ctx.cedh = NS(mana=NS(can_pay=lambda cost: True), statuses=[])
    return part, ctx


def cast(part, ctx):
    names = {c["id"]: c["name"] for c in ctx.choices}
    out = part.counter_by_clock(ctx)
    return [names[r.action["choice"]] for r in out if r.score > 0], out


@pytest.mark.parametrize("yard, lands, casts", [([DACK], SEA, True), (["Grand Abolisher"], SEA, False), ([DACK, "Leveler"], SEA, False), ([DACK], SEA[:2], False)])
def test_the_trigger_that_brings_dack_is_stopped(yard, lands, casts):
    """Not one for another creature, not where the last discard is another, not one they cannot pay for."""
    part, ctx = table("Hashaton", [HASHATON, *lands], [ability("Hashaton", HASHATON, COPY)], ["Trickbind", "Spell Snare"], yard)
    yes, out = cast(part, ctx)
    assert yes == (["Trickbind"] if casts else [])
    if casts:
        assert next(r for r in out if r.score > 0).features["csi_level"] == 2          # a win, on whoever's turn


def test_no_spell_counter_is_offered_for_an_ability():
    part, ctx = table("Hashaton", [HASHATON, *SEA], [ability("Hashaton", HASHATON, COPY)], ["Daze", "Pact of Negation", "Strix Serenade"], [DACK])
    assert cast(part, ctx)[0] == []


@pytest.mark.parametrize("library, casts", [(0, True), (2, True), (3, False), (60, False)])
def test_oracles_trigger_is_stopped_when_it_wins(library, casts):
    text = " ".join(CAT.get(ORACLE)["rules"]).replace("{this}", ORACLE)
    part, ctx = table("RogSi", [ORACLE, "Underground Sea"], [ability("RogSi", ORACLE, text)], ["Trickbind"], library=library)
    assert bool(cast(part, ctx)[0]) is casts


@pytest.mark.parametrize("power, answer, casts", [(5, "Trickbind", True), (2, "Trickbind", False), (5, "Dispel", False)])
def test_sisays_search_is_stopped_when_it_wins_this_turn(power, answer, casts):
    """Derevi is there and the search brings Emiel; with a power of 2 it cannot find a card that matters."""
    part, ctx = table("Sisay", [(SISAY, power, power), *LANDS, "Mana Vault", "Derevi, Empyrial Tactician"], [ability("Sisay", SISAY, SEARCH)], [answer], active="Sisay")
    for p in ctx.view.opponents[0].battlefield:
        p.tapped = p.is_land
    assert bool(cast(part, ctx)[0]) is casts


def test_what_reanimates_draws_nothing():
    from commander_lab.agents.csi.interact.resolve import read_spell
    assert read_spell(tuple(CAT.get("Reanimate")["rules"]), False).cards == 0 < read_spell(tuple(CAT.get("Ad Nauseam")["rules"]), False).cards


def test_an_ability_that_brings_nothing_is_left_alone():
    draw = ability("Sisay", "Mystic Remora", "Whenever an opponent casts a noncreature spell, you may draw a card unless that player pays {4}.")
    part, ctx = table("Sisay", ["Mystic Remora", *LANDS], [draw], ["Trickbind"])
    yes, out = cast(part, ctx)
    assert yes == [] and [r.score < 0 for r in out] == [True]
    part, ctx = table("Hashaton", [HASHATON, *SEA], [ability("Hashaton", HASHATON, COPY)], ["Trickbind"], [DACK], goldfish=True)
    assert part.counter_by_clock(ctx) == []


@pytest.mark.parametrize("offered, at", [
    ([{"id": "a1", "name": "Ability", "source_card": "Mystic Remora"}, {"id": "a2", "name": "Ability", "source_card": HASHATON}], "a2"),
    ([{"id": "a1", "name": "Mystic Remora"}, {"id": "a2", "name": HASHATON}], "a2"),
    ([{"id": "a1", "name": "Ability", "source_card": "Mystic Remora"}], None)])
def test_the_answer_is_aimed_at_the_ability_that_matters(offered, at):
    remora = ability("Hashaton", "Mystic Remora", "Whenever an opponent casts a noncreature spell, you may draw a card unless that player pays {4}.")
    part, ctx = table("Hashaton", [HASHATON, *SEA], [ability("Hashaton", HASHATON, COPY), remora, item("Us", "Trickbind")], [], [DACK], kind="target")
    ctx.choices = [dict(c, target_type="card") for c in offered]
    assert [r.action["choice"] for r in part.answer_target(ctx)] == ([at] if at else [])


@pytest.mark.parametrize("hand, yard, casts", [(["Ertai Resurrected"], [DACK], True), (["Subtlety"], [DACK], False), (["Ertai Resurrected"], ["Grand Abolisher"], False)])
def test_a_creature_that_stops_an_ability_as_it_enters(hand, yard, casts):
    """The owner's games of 24 Dec: Ertai Resurrected counted as an answer to spells only."""
    part, ctx = table("Hashaton", [HASHATON, *SEA], [ability("Hashaton", HASHATON, COPY)], hand, yard)
    assert cast(part, ctx)[0] == (hand if casts else [])


def test_ertais_own_ability_is_aimed_at_the_one_that_matters():
    remora = ability("Hashaton", "Mystic Remora", "Whenever an opponent casts a noncreature spell, you may draw a card unless that player pays {4}.")
    ertai = ability("Us", "Ertai Resurrected", "When Ertai enters, counter target spell, activated ability, or triggered ability.")
    ertai["targets"] = []
    part, ctx = table("Hashaton", [HASHATON, *SEA], [ability("Hashaton", HASHATON, COPY), remora, ertai], [], [DACK], kind="target")
    ctx.choices = [{"id": "a1", "name": "Mystic Remora", "target_type": "card"}, {"id": "a2", "name": HASHATON, "target_type": "card"}]
    assert [r.action["choice"] for r in part.answer_target(ctx)] == ["a2"]
    ctx.view.stack = [item("Hashaton", "Reanimate"), *ctx.view.stack]                       # it was cast for the spell
    ctx.memory.csi_answer_intent = {"turn": ctx.view.turn, "card": "Ertai Resurrected", "target": "Reanimate", "redirect": False, "copy": False, "picked": False}
    ctx.choices.append({"id": "s1", "name": "Reanimate", "target_type": "card"})
    assert [r.action["choice"] for r in part.answer_target(ctx)] == ["s1"]


def test_one_nameless_ability_is_the_one():
    part, ctx = table("Hashaton", [HASHATON, *SEA], [ability("Hashaton", HASHATON, COPY), item("Us", "Trickbind")], [], [DACK], kind="target")
    ctx.choices = [{"id": "a1", "name": "Ability", "target_type": "card"}]
    assert [r.action["choice"] for r in part.answer_target(ctx)] == ["a1"]


@pytest.mark.parametrize("spell, yard, casts", [("Reanimate", [DACK, "Leveler"], True), ("Reanimate", ["Grand Abolisher"], False), ("Careful Study", [DACK], False)])
def test_the_card_a_spell_wins_with_is_exiled_from_the_graveyard(spell, yard, casts):
    part, ctx = table("Hashaton", SEA, [item("Hashaton", spell)], ["Extirpate"], yard, active="Hashaton")
    assert bool(cast(part, ctx)[0]) is casts
    if casts:
        ctx.kind, ctx.view.stack = "target", [item("Hashaton", spell), item("Us", "Extirpate")]
        ctx.choices = [{"id": f"g{i}", "name": n, "target_type": "card"} for i, n in enumerate(["Leveler", DACK])]
        assert [r.action["choice"] for r in part.answer_target(ctx)] == ["g1"]
