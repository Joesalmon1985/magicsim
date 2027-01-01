"""Sentences many cards share, read whole: what they say of X, of the creature given up, of the type named, and of "instead"."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.clauses import effects
from commander_lab.pilot.cards.nouns import things
from commander_lab.pilot.cards.vocabulary import CREATURE, LAND, OPPONENTS, SELF, YOU, Count, Devotion, Filter, Value, of
from commander_lab.pilot.model import mana
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.effects import _DO
from commander_lab.pilot.model.enter import of_kind
from commander_lab.pilot.model.rules import matches
from commander_lab.pilot.model.scene import Scene
from commander_lab.pilot.model.state import Item, Kind, State, replace
from commander_lab.pilot.tactics import loops


def after(state: State, name: str, **wishes: object) -> State:
    a = next(a for a in actions(state, Wishes(only=frozenset({name}), **wishes)) if a.source is not None and a.kind is not Kind.MANA)   # type: ignore[arg-type]
    return loops.settled(apply(state, a), (a,)).after


def test_every_x_of_a_sentence_is_the_number_it_ends_with() -> None:
    swamps = Count(Filter(subtypes=("Swamp",)))
    assert effects("{this} deals X damage to target creature and you gain X life, where X is the number of Swamps you control") == \
        (v.Damage(swamps, to=of(CREATURE)), v.GainLife(swamps))
    assert effects("each opponent loses X life, where X is your devotion to black. You gain life equal to the life lost this way") == \
        (v.LoseLife(Devotion("B"), who=OPPONENTS, ours=True),)
    assert effects("you gain X life, where X is the phase of the moon") is None                   # the number is unknown: then so is the sentence


def test_what_is_given_up_says_how_much() -> None:
    (may,) = effects("you may sacrifice another creature. If you do, you gain X life and draw X cards, where X is that creature's power")
    assert may.effects == (v.GainLife(Value("power", of="sacrificed")), v.Draw(Value("power", of="sacrificed")))
    assert effects("draw X cards, where X is that creature's power") is None                       # which creature?


def test_the_pod_finds_one_more() -> None:
    s = at("", "Birthing Pod|Forest|Forest|Llanowar Elves", unseen="Badgermole Cub|Craterhoof Behemoth|Fyndhorn Elves")
    end = after(s, "Birthing Pod", wants=frozenset({"Badgermole Cub", "Craterhoof Behemoth", "Fyndhorn Elves"}))
    there = {t.card.name for t in end.me.battlefield}
    assert "Badgermole Cub" in there and not there & {"Llanowar Elves", "Craterhoof Behemoth", "Fyndhorn Elves"}


def test_two_basics_that_share_a_type() -> None:
    e = next(e for a in find("Myriad Landscape").abilities for e in a.effects if isinstance(e, v.Search))
    assert e.count == 2 and e.what == of(LAND, supers=("Basic",)) and e.tapped


@pytest.mark.parametrize("lands, copies", [(6, 1), (3, 0)])
def test_the_swarm_copies_itself_only_with_six_lands(lands: int, copies: int) -> None:
    s = at("Taiga", "|".join(["Scute Swarm", *["Forest", "Bayou", "Savannah", "Tropical Island", "Breeding Pool"][:lands - 1]]))
    land = next(a for a in actions(s) if a.kind is Kind.LAND)
    end = loops.settled(apply(s, land), (land,)).after
    assert sum(t.card.name == "Scute Swarm" for t in end.me.battlefield) == 1 + copies and sum(t.token for t in end.me.battlefield) == 1


def test_a_type_that_is_named_is_the_one_it_speaks_of() -> None:
    banner = of_kind(find("Vanquisher's Banner"), "Elf")
    (boost,), (trig,) = banner.static, banner.triggers
    assert matches(boost.what, find("Llanowar Elves")) and not matches(boost.what, find("Birds of Paradise"))
    assert matches(trig.what, find("Llanowar Elves")) and not matches(trig.what, find("Birds of Paradise"))
    assert not matches(find("Vanquisher's Banner").static[0].what, find("Llanowar Elves"))          # before one is named it speaks of none


def test_both_types_and_many_colours() -> None:
    both = things("artifact creature you control")
    assert both is not None and matches(both, find("Walking Ballista")) and not matches(both, find("Llanowar Elves")) and not matches(both, find("Sol Ring"))
    many = things("multicolored permanent")
    assert many is not None and matches(many, find("Kinnan, Bonder Prodigy")) and not matches(many, find("Llanowar Elves"))
    small = things("creature card with toughness 2 or less")
    assert small is not None and matches(small, find("Llanowar Elves")) and not matches(small, find("Craterhoof Behemoth"))


def test_divided_damage_and_a_copy_of_itself() -> None:
    assert effects("{this} deals 4 damage divided as you choose among any number of targets")[0] == v.Damage(4)
    assert effects("create a token that's a copy of {this}") == (v.MakeToken(copy_of=SELF),)
    assert effects("target player draws 2 cards and loses 2 life") == (v.Draw(2), v.LoseLife(2))
    assert things("nontoken creature you control") == of(CREATURE, whose=YOU, token=False)


def test_life_for_each_spell_of_the_turn() -> None:
    s = at("Sol Ring|Mana Crypt", "Aetherflux Reservoir|Forest")
    first = after(s, "Mana Crypt")
    assert first.me.life == s.me.life + 1
    second = after(first, "Sol Ring")
    assert second.me.life == s.me.life + 1 + 2


def test_who_is_goaded_does_not_attack_us_while_there_is_another() -> None:
    s = at("Kardur, Doomscourge", "Badlands|Bayou|Swamp|Mountain")
    s = replace(s, others=(*s.others[:1], replace(s.others[0], name="another", id="another")))
    end = after(s, "Kardur, Doomscourge")
    assert any(isinstance(x, v.Protection) for x, _ in end.statics)
    alone = after(replace(s, others=s.others[:1]), "Kardur, Doomscourge")
    assert not any(isinstance(x, v.Protection) for x, _ in alone.statics)


def test_landfall_mana_is_foreseen() -> None:
    s = at("Forest|Llanowar Elves", "Nissa, Resurgent Animist")
    land = next(a for a in actions(s) if a.kind is Kind.LAND)
    assert loops.settled(apply(s, land), (land,)).after.pool == "G"


def test_a_counter_makes_it_a_source() -> None:
    s = at("Rishkar, Peema Renegade", "Forest|Taiga|Bayou|Fyndhorn Elves")
    end = after(s, "Rishkar, Peema Renegade")
    grown = next(t for t in end.me.battlefield if t.counter("+1/+1"))
    assert len(mana.abilities_of(end, grown)) > len(grown.card.abilities)


def treasure(board: str) -> State:
    """After Tireless Provisioner saw a land come in, with a Treasure chosen."""
    s = at("Forest", board)
    lands = [a for a in actions(s) if a.kind is Kind.LAND]
    return max((loops.settled(apply(s, a), (a,)).after for a in lands), key=lambda e: sum(t.card.name == "Treasure" for t in e.me.battlefield))


@pytest.mark.parametrize("name, treasures, others", [
    ("Llanowar Elves", 1, {}), ("Peregrin Took", 1, {"Food": 1}), ("Chatterfang, Squirrel General", 1, {"Squirrel": 1}), ("Academy Manufactor", 1, {"Food": 1, "Clue": 1}),
    ("Ancient Greenwarden", 2, {}), ("Panharmonicon", 1, {})])
def test_what_comes_with_a_token_and_what_happens_twice(name: str, treasures: int, others: dict[str, int]) -> None:
    """The counterexamples: without any of them one Treasure, and a land sets nothing off twice under a Panharmonicon."""
    end = treasure(f"Tireless Provisioner|{name}")
    tokens = [t.card.name for t in end.me.battlefield if t.token]
    assert tokens.count("Treasure") == treasures and {n: tokens.count(n) for n in set(tokens) - {"Treasure"}} == others


def test_what_a_drain_takes_from_each_opponent_we_gain() -> None:
    state = at("Swamp|Swamp", "Gray Merchant of Asphodel")
    drain = find("Gray Merchant of Asphodel").triggers[0].effects
    assert drain == (v.LoseLife(Devotion("B"), who=OPPONENTS, ours=True),)
    done = _DO[v.LoseLife](state, v.LoseLife(2, who=OPPONENTS, ours=True), Scene(Item("t", find("Swamp"), mine=True)))
    assert (done.me.life, [o.life for o in done.others]) == (state.me.life + 2 * len(state.others), [o.life - 2 for o in state.others])
