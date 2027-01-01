"""Mana made before it is spent: which ability of a source, what it makes of its colours, and what the engine asks about it.
The words and prompts are those of recorded games of round 24."""

from __future__ import annotations

import re

import pytest

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.generic import catalogue
from commander_lab.pilot.cards.vocabulary import LAND, Ability, AddMana, Grant, Sacrifice, of
from commander_lab.pilot.execute.bind import bind
from commander_lab.pilot.execute.reply import reply
from commander_lab.pilot.execute.send import entries, is_offered, mana_words, start
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.mana import abilities_of, outside, sources
from commander_lab.pilot.model.state import Action, Kind, Payment, Pick, Ref, Side, Spend, State, Tap, Thing, replace
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic, _option, parse

SELVALA = "Selvala, Heart of the Wilds"
COLOURS = ("White", "Blue", "Black", "Red", "Green")


def table(name: str, pool: str = "", *others: str) -> State:
    things = tuple(Thing(f"p{n}", find(o), power=find(o).power) for n, o in enumerate((name, *others), 1))
    return State(me=Side("me", battlefield=things), others=(Side("them"),), pool=pool, active="me", step="PRECOMBAT_MAIN", colours="WUBRG")


def floated(name: str, key: str, word: str = "", paid: str = "") -> Action:
    return Action(Kind.MANA, Thing("p1", find(name)).ref, key, payment=Payment(tuple(Spend(c) for c in paid)),
                  picks=(Pick("colour", word=word),) if word else ())


def prompt(kind: str, message: str, legal: LegalSpec) -> Prompt:
    return parse(DecisionRequest("t", 0, "me", 1, kind, message, "", 5, "PRECOMBAT_MAIN", "me", {}, legal))


def one_of(message: str, names: tuple[str, ...]) -> Prompt:
    return prompt("GAME_CHOOSE_CHOICE", message, LegalSpec("select", [{"index": n, "description": c} for n, c in enumerate(names)]))


@pytest.mark.parametrize("word", ["WWWWWW", "GGGGGG", "WUBRGG"])
def test_the_mana_that_is_named_is_made(word: str) -> None:
    assert apply(table(SELVALA, "G", "Colossal Skyturtle"), floated(SELVALA, "any", word, "G")).pool == "".join(sorted(word))


@pytest.mark.parametrize("colour", "WUBRG")
def test_one_letter_names_one_colour(colour: str) -> None:
    assert apply(table("City of Brass"), floated("City of Brass", "any", colour)).pool == colour


@pytest.mark.parametrize("name, key, word", [("Savannah", "G", "U"), ("City of Brass", "any", "WW"), ("City of Brass", "any", "C")])
def test_what_a_source_does_not_make_is_an_error(name: str, key: str, word: str) -> None:
    after = apply(table(name), floated(name, key, word))
    assert after.stopped and not after.pool


@pytest.mark.parametrize("name, key, recorded", [
    ("Savannah", "G", "{t}: add {g}."), ("Savannah", "W", "{t}: add {w}."), ("City of Brass", "any", "{t}: add one mana of any color."),
    (SELVALA, "any", "{g}, {t}: add x mana in any combination of colors, where x is the greatest power")])
def test_the_words_of_the_ability(name: str, key: str, recorded: str) -> None:
    assert mana_words(floated(name, key)).startswith(recorded)


@pytest.mark.parametrize("name", ["Bayou", "Mount Doom", "Relic of Legends", "Cavern of Souls", SELVALA, "Bloom Tender"])
def test_the_words_fit_one_ability_only(name: str) -> None:
    rules = [re.sub(r"<[^>]+>", "", r).lower() for r in catalogue()[name]["rules"]]
    for ability in find(name).mana_abilities:
        words = mana_words(floated(name, ability.key))
        assert words and sum(words in r for r in rules) == 1


def test_its_own_cost_is_paid_from_the_pool() -> None:
    said = start(floated(SELVALA, "any", "GGGGG", "G"), True)
    assert said is not None and said["choice"] == "mana:p1" and said["mana_plan"] == "GREEN"
    assert "mana_plan" not in (start(floated("Savannah", "G"), True) or {})


@pytest.mark.parametrize("word, amounts", [("WUBR", [1, 1, 1, 1, 0]), ("GGGG", [0, 0, 0, 0, 4]), ("BRRG", [0, 0, 1, 2, 1])])
def test_mana_is_distributed_as_planned(word: str, amounts: list[int]) -> None:
    p = prompt("GAME_GET_MULTI_AMOUNT", "Distribute mana among colors",
               LegalSpec("multi_amount", items=[{"description": c, "min": 0, "max": 4} for c in "WUBRG"], total_min=4, total_max=4))
    assert reply(p, floated(SELVALA, "any", word, "G"), table(SELVALA), 0) == {"amounts": amounts}
    assert reply(p, floated(SELVALA, "any", word[1:], "G"), table(SELVALA), 0) is None


@pytest.mark.parametrize("message", ["Select a color of mana to add 1 of it", "Choose color", "Pick a mana color"])
def test_the_one_colour_asked_for(message: str) -> None:
    said = reply(one_of(message, COLOURS), floated("City of Brass", "any", "R"), table("City of Brass"), 0)
    assert said is not None and said["choice"] == "3"


@pytest.mark.parametrize("name, paid, total", [(SELVALA, "G", 6), ("Bloom Tender", "", 0)])
def test_what_another_permanent_adds_is_asked_afterwards(name: str, paid: str, total: int) -> None:
    """Round 24, gf-fresh-09: X is distributed, then "Pick the type of mana to produce" asks for the one more. Together they are what the model made."""
    state = table(name, paid, "Colossal Skyturtle", "Kinnan, Bonder Prodigy")
    made = next(s for s in sources(state) if s.ref.name == name)
    for word in made.makes:
        a, got = floated(name, "any", word, paid), ""
        if total:
            p = prompt("GAME_GET_MULTI_AMOUNT", "Distribute mana among colors",
                       LegalSpec("multi_amount", items=[{"description": c} for c in "WUBRG"], total_min=total, total_max=total))
            said = reply(p, a, state, 0)
            assert said is not None
            got = "".join(c * n for c, n in zip("WUBRG", said["amounts"]))
        else:
            got = "".join(dict.fromkeys(word))
        produced = tuple(n for c, n in zip("WUBRG", COLOURS) if c in got)
        for asked in range(len(word) - len(got)):
            said = reply(one_of("Pick the type of mana to produce", produced), a, state, asked)
            assert said is not None
            got += "WUBRG"[COLOURS.index(produced[int(said["choice"])])]
        assert len(word) > max(total, 1) and "".join(sorted(got)) == apply(state, a).pool


# ---- what the engine lists -------------------------------------------------------------------------------------------
def _sourced(name: str, key: str = "") -> Action:
    return Action(Kind.ACTIVATE if key else Kind.CAST, Ref("p1", name), key)


@pytest.mark.parametrize("name, key, listed, allowed", [
    ("Drift of Phantasms", "transmute", {"action": "cast"}, True),                           # beside a card that is no land nothing is told
    ("Drift of Phantasms", "", {"action": "cast"}, True),
    ("Boseiju, Who Endures", "channel", {"action": "land", "playable_abilities": ["Channel &mdash; {1}{G}, Discard this card:..."]}, True),
    ("Boseiju, Who Endures", "channel", {"action": "land"}, False),
    ("Boseiju, Who Endures", "channel", {"action": "activate", "playable_abilities": ["Channel &mdash; {1}{G}, Discard this card:..."]}, True)])
def test_an_ability_the_engine_does_not_list_is_not_sent(name: str, key: str, listed: dict, allowed: bool) -> None:
    assert is_offered(_sourced(name, key), _option({"id": "p1", "name": name, **listed})) is allowed


def test_an_ability_of_a_card_in_hand_is_named() -> None:
    """Else the bridge takes the first use, which is the cast."""
    listed = _option({"id": "p1", "name": "Drift of Phantasms", "action": "cast"})
    assert (start(_sourced("Drift of Phantasms", "transmute"), True, listed) or {})["text"] == "{1}{U}{U}"
    assert "text" not in (start(_sourced("Drift of Phantasms"), True, listed) or {})


@pytest.mark.parametrize("tapped, number", [(True, 0), (False, 2)])
def test_the_bridge_counts_only_what_can_be_used(tapped: bool, number: int) -> None:
    """A tapped land that a spell lets us sacrifice for mana: the bridge lists that ability alone, so it is the first."""
    land = Thing("p1", find("Blood Crypt"), tapped=tapped)
    filth = Ability("filth", extra=(Sacrifice(),), effects=(AddMana("B"),))
    state = replace(table("Blood Crypt"), grants=(Grant(filth, what=of(LAND)),)).with_me(battlefield=(land,))
    assert entries(Payment((Tap(land.ref, 2, "B", many=True), Spend("B"))), state) == (f"p1:{number}",)


def test_our_commander_returns_to_our_hand() -> None:
    p = prompt("GAME_ASK", "Move Kinnan, Bonder Prodigy to command zone instead of your hand?", LegalSpec("boolean"))
    assert p.topic is Topic.BACK_TO_HAND


# ---- a later step of a plan says what the plan said ------------------------------------------------------------------
def test_binding_changes_ids_only() -> None:
    """Every field of every answer stays: only cards known by name alone get the id they have by now."""
    said = (Pick("mode", word="", of="Hullbreaker Horror"), Pick("may", word="no", of="Trophy Mage"), Pick("colour", word="GU"),
            Pick("target", (Ref("lib:Sol Ring", "Sol Ring"),), of="Hullbreaker Horror"), Pick("search", (Ref("lib:Island", "Island"),)))
    state = table("Sol Ring", "", "Hullbreaker Horror")
    bound = bind(Action(Kind.CAST, Ref("p9", "Mana Vault"), picks=said), state)
    assert bound.picks == (*said[:3], replace(said[3], refs=(Ref("p1", "Sol Ring"),)), said[4])


def test_no_mode_is_an_answer_at_every_step() -> None:
    a = Action(Kind.CAST, Ref("p9", "Mana Vault"), picks=(Pick("mode", word="", of="Hullbreaker Horror"),))
    p = one_of("Choose mode (selected 0 of 1, min 0): Hullbreaker Horror", ("2. Return target nonland permanent to its owner's hand.", "Done", "Cancel"))
    state = table("Sol Ring", "", "Hullbreaker Horror")
    assert reply(p, a, state, 0) == reply(p, bind(a, state), state, 0) == {"choice": "1"}


@pytest.mark.parametrize("lies, zone, said", [("grave", "library", "no"), ("grave", "graveyard", "yes"), ("deck", "library", "yes"), ("deck", "graveyard", "no")])
def test_a_search_goes_to_the_zone_of_the_card(lies: str, zone: str, said: str) -> None:
    dead = Thing("p8", find("Consecrated Sphinx"))
    state = table("Sol Ring").with_me(graveyard=(dead,) if lies == "grave" else ())
    a = Action(Kind.CAST, Ref("p9", "Finale of Devastation"), x=10,
               picks=(Pick("search", (dead.ref if lies == "grave" else Ref("lib:Consecrated Sphinx", "Consecrated Sphinx"),)),))
    p = prompt("GAME_ASK", f"Search your {zone} for a creature card with mana value X or less?", LegalSpec("boolean"))
    assert reply(p, a, state, 0) == {"choice": said}


@pytest.mark.parametrize("message, name, picks, said", [
    ("Use effect of Clever Impersonator?", "Clever Impersonator", (Pick("copy", (Ref("p1", "Sol Ring"),)),), "yes"),
    ("Use effect of Clever Impersonator?", "Clever Impersonator", (), "no"),
    ("Tap a creature to reduce the cost of this spell?", "Nature's Rhythm", (), "no")])
def test_what_the_plan_left_out_is_declined(message: str, name: str, picks: tuple[Pick, ...], said: str) -> None:
    assert reply(prompt("GAME_ASK", message, LegalSpec("boolean")), Action(Kind.CAST, Ref("p9", name), picks=picks), table("Sol Ring"), 0) == {"choice": said}


@pytest.mark.parametrize("aim, give", [(0, 1), (1, 0), (2, 1)])
@pytest.mark.parametrize("cost", ["returned", "sacrificed", "tapped"])
def test_the_same_words_asked_again_are_the_cost(cost: str, aim: int, give: int) -> None:
    """Target and cost may be asked for in the same words, the target first: the second time the answer is what the plan pays with, by its id."""
    state = table("Oboro Breezecaller", "", "Gaea's Cradle", "Forest", "Forest")
    lands = [t for t in state.me.battlefield if t.card.is_land]
    p = prompt("GAME_TARGET", "Select a land", LegalSpec("index", [{"index": n, "id": t.id, "name": t.card.name, "target_type": "permanent"} for n, t in enumerate(lands)]))
    a = Action(Kind.ACTIVATE, state.me.battlefield[0].ref, "untap", targets=(lands[aim].ref,), payment=Payment(**{cost: (lands[give].ref,)}))
    assert reply(p, a, state, 0) == {"choice": a.targets[0].id}
    assert reply(p, a, state, 1) == {"choice": getattr(a.payment, cost)[0].id} != {"choice": a.targets[0].id}


LENDERS = ("Enduring Vitality", "Cryptolith Rite", "Chromatic Lantern")
OWN = ("Avacyn's Pilgrim", "Llanowar Elves", "Elvish Mystic", "Birds of Paradise", "Selvala, Heart of the Wilds", "Bloom Tender")


@pytest.mark.parametrize("lender", [n for n in LENDERS if n in catalogue()])
@pytest.mark.parametrize("name", OWN)
def test_a_lent_ability_is_named_in_its_lenders_words(lender: str, name: str) -> None:
    """"{t}: add " fitted Avacyn's own white as well, and the engine took that: five white instead of five blue."""
    state = table(name, "", lender)
    thing = next(t for t in state.me.battlefield if t.card.name == name)
    for a in abilities_of(state, thing):
        words = mana_words(Action(Kind.MANA, thing.ref, a.key), state)
        own = [re.sub(r"<[^>]+>", "", r).lower() for r in catalogue()[name]["rules"]]
        if a in thing.card.mana_abilities:
            assert sum(words in r for r in own) == 1
        else:
            assert words == "{t}: add one mana of any color." and (name == "Birds of Paradise" or not any(words in r for r in own))


def test_words_that_begin_another_ability_are_chosen_by_us() -> None:
    """The Halfling's own begins like the one Enduring Vitality lends it, and its mana pays for legendary spells only."""
    state = table("Delighted Halfling", "", "Enduring Vitality")
    thing = next(t for t in state.me.battlefield if t.card.name == "Delighted Halfling")
    lent = next(a for a in abilities_of(state, thing) if a not in thing.card.mana_abilities)
    a = Action(Kind.MANA, thing.ref, lent.key)
    own = [re.sub(r"<[^>]+>", "", r) for r in catalogue()["Delighted Halfling"]["rules"]]
    said = start(a, True, None, state)["text"]
    assert not any(said in r.lower() for r in own)
    asked = Prompt(Ask.ONE_OF, Topic.ABILITY, tuple(Option(str(k), t) for k, t in enumerate((*own, "{T}: Add one mana of any color."))))
    assert reply(asked, a, state, 0) == {"choice": str(len(own))}


def test_what_is_eaten_is_not_tapped_for_it() -> None:
    """The Cabbage Merchant taps two Foods for one mana; the one that is eaten taps itself."""
    foods = [replace(t, id=f"p{i}") for i, t in enumerate(table("Food", "", "Food", "Food", "Food").me.battlefield)]
    pay = Payment((Tap(Ref("m", "The Cabbage Merchant"), 0, "G", partner=foods[2].ref),), sacrificed=(foods[0].ref,), tapped=(foods[2].ref,))
    eat = Action(Kind.ACTIVATE, foods[0].ref, "eat", payment=pay)
    state = table("Food")
    state = replace(state, me=replace(state.me, battlefield=tuple(foods)))
    chosen: list[str] = []
    for n in range(2):
        left = [{"id": t.id, "name": "Food Token", "target_type": "permanent", "index": i} for i, t in enumerate(foods) if t.id not in chosen]
        asked = prompt("GAME_TARGET", f"Select untapped Foods you control (selected {n} of 2, min 2)", LegalSpec("select", left))
        assert asked.topic is Topic.TAP_COST
        answer = reply(asked, eat, state, 0)
        assert answer is not None
        chosen.append(answer["choice"])
    assert chosen[0] == "p2" and "p0" not in chosen and len(set(chosen)) == 2


@pytest.mark.parametrize("foods, makes", [(1, False), (2, True), (3, True)])
def test_the_merchant_needs_two(foods: int, makes: bool) -> None:
    state = table("The Cabbage Merchant", "", *["Food"] * foods)
    assert any(t.card.name == "The Cabbage Merchant" for t, _, _ in outside(state)) == makes, "a play of its own, which names both"
