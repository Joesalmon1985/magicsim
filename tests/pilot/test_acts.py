"""Fights and bites, "as long as", creatures here for a turn and their like (``cards/clauses_acts.py``): each real sentence with a near one
that must not be taken for it, and what the model then does."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.clauses_acts import acts_line
from commander_lab.pilot.cards.phrases import condition, effects, read
from commander_lab.pilot.cards.words_acts import AtCombatant, Attacking, AttachToNew, Bite, CameThisTurn, ForATurn, MadeToken, TheirLifeAtMost
from commander_lab.pilot.cards.words_standing import DamageTimes, While
from commander_lab.pilot.model.choices import Asker, targets_of
from commander_lab.pilot.model.effects import resolve
from commander_lab.pilot.model.rules import holds
from commander_lab.pilot.model.scene import Scene
from commander_lab.pilot.model.state import Assault, Item, Ref, State, Thing, replace

from test_wanted import position


def line(text: str) -> dict[str, list] | None:
    parts: dict[str, list] = {k: [] for k in ("abilities", "static", "enters", "cast", "triggers", "ways", "extra", "modes", "choose", "keywords")}
    return parts if read(text, parts, False) else None


def parts_of(text: str) -> dict[str, list] | None:
    parts: dict[str, list] = {k: [] for k in ("abilities", "static", "enters", "cast", "triggers", "ways", "extra", "modes", "choose", "keywords")}
    return parts if acts_line(text, text.lower().strip(" ."), parts) else None


SENTENCES = [
    ("Target creature you control fights up to one target creature you don't control", "Target creature you control fights each creature you don't control"),
    ("Target creature you control deals damage equal to its power to target creature you don't control",
     "Target creature you control deals damage equal to its toughness to target creature you don't control"),
    ("{this} fights another target creature", "{this} fights each other creature"),
    ("{this} deals 4 damage to target attacking or blocking creature", "{this} deals 4 damage to each attacking or blocking creature"),
    ("You may put a creature card from your hand onto the battlefield. That creature gains haste. Sacrifice the creature at the beginning of the next end step",
     "You may put a creature card from your graveyard onto the battlefield. That creature gains haste. Sacrifice the creature at the beginning of the next end step"),
    ("create a 1/1 white Soldier creature token, then attach {this} to it", "create a 1/1 white Soldier creature token, then attach target Equipment to it"),
    ("amass Zombies 2", "amass Zombies X"),
    ("target instant or sorcery card in your graveyard gains flashback until end of turn", "each instant or sorcery card in your graveyard gains flashback until end of turn"),
    ("Target creature you control gains protection from the color of your choice until end of turn",
     "Target creature you control gains protection from the color of an opponent's choice until end of turn"),
    ("target opponent exiles half their library, rounded up", "target opponent draws half their library, rounded up"),
]


@pytest.mark.parametrize("yes, no", SENTENCES)
def test_the_sentence_and_its_neighbour(yes: str, no: str) -> None:
    assert effects(yes) is not None
    assert effects(no) is None


LINES = [
    ("{this} gets +2/+2 as long as there are three or more land cards in your graveyard", "{this} gets +2/+2 as long as an opponent controls a land"),
    ("{this} has haste as long as an opponent has 10 or less life", "{this} has haste as long as a player has 10 or less life"),
    ("{this} has first strike during your turn", "{this} has first strike during each opponent's turn"),
    ("{this} gets +2/+2 for each Aura attached to it", "{this} gets +2/+2 for each Aura attached to a creature"),
    ("Whenever a creature an opponent controls dies, create a Treasure token", "Whenever a creature an opponent controls dies, return it to your hand"),
    ("Whenever you attack with two or more creatures, draw a card", "Whenever an opponent attacks with two or more creatures, draw a card"),
    ("Whenever you attack a player, create a Lander token", "Whenever a player attacks you, create a Lander token"),
    ("Double all damage that sources you control of the chosen type would deal", "Double all damage that sources an opponent controls of the chosen type would deal"),
    ("Nonbasic lands are Mountains", "Basic lands are Mountains"),
    ("{this}'s power and toughness are each equal to the number of cards in your opponents' graveyards",
     "{this}'s power and toughness are each equal to the number of cards in your opponents' hands"),
]


@pytest.mark.parametrize("yes, no", LINES)
def test_the_line_and_its_neighbour(yes: str, no: str) -> None:
    assert parts_of(yes) is not None
    assert parts_of(no) is None


def test_the_conditions() -> None:
    assert condition("{this} entered this turn") == CameThisTurn() and condition("you created a token this turn") == MadeToken()
    assert condition("an opponent has 10 or less life") == TheirLifeAtMost(10)
    assert condition("an opponent created a token this turn") is None
    got = parts_of("{this} has indestructible as long as you control at least two other Merfolk")
    assert got is not None and got["static"][0].condition.n == 3                       # itself is a Merfolk and not "other"


def test_cards_read() -> None:
    assert isinstance(find("Kogla, the Titan Ape").triggers[0].effects[0], Bite)
    assert find("Sneak Attack").abilities[0].effects[0].effects[0].__class__ is ForATurn
    assert find("Idol of Oblivion").abilities[0].condition == MadeToken()
    assert isinstance(find("Eiganjo, Seat of the Empire").abilities[-1].effects[0], AtCombatant)
    assert [w.cost for w in find("Everflowing Chalice").ways] == ["{2}", "{4}", "{6}", "{8}"]
    assert any(isinstance(s, While) for s in find("Elvish Reclaimer").static)
    assert any(isinstance(s, DamageTimes) and s.times == 2 for s in find("Collective Inferno").static)
    assert isinstance(find("Batterskull").triggers[0].effects[1], AttachToNew)


def _theirs(state: State, *names: str) -> State:
    first = replace(state.others[0], battlefield=tuple(Thing(f"t{k}", find(n)) for k, n in enumerate(names)))
    return replace(state, others=(first, *state.others[1:]))


def _scene(state: State, name: str, *targets: str, here: str = "") -> Scene:
    thing = state.thing(here) if here else Thing("s0", find(name))
    return Scene(Item("s0", find(name), True, state.me.name, targets=tuple(Ref(t, "") for t in targets), thing=thing))


def _names(state: State) -> tuple[list[str], list[str]]:
    return [t.card.name for t in state.me.battlefield], [t.card.name for t in state.others[0].battlefield]


def test_a_bite_takes_no_damage_and_a_fight_does() -> None:
    state, _ = position((), ("Llanowar Elves",))
    state = _theirs(state, "Llanowar Elves")
    bitten = resolve(state, (Bite(v.Filter(types=("Creature",))),), _scene(state, "Bite Down", "t0"))
    assert _names(bitten) == (["Llanowar Elves"], [])
    fought = resolve(state, (Bite(v.Filter(types=("Creature",)), fight=True),), _scene(state, "Prey Upon", "t0"))
    assert _names(fought) == ([], [])


def test_without_a_creature_of_ours_nothing_is_bitten() -> None:
    state, _ = position((), ())
    state = _theirs(state, "Llanowar Elves")
    assert _names(resolve(state, (Bite(v.Filter(types=("Creature",))),), _scene(state, "Bite Down", "t0")))[1] == ["Llanowar Elves"]


def test_only_the_fighting_are_aimed_at() -> None:
    state, _ = position((), ())
    state = _theirs(state, "Llanowar Elves", "Llanowar Elves")
    aim = AtCombatant(4, to=v.Filter(types=("Creature",)))
    asker = Asker(Thing("s0", find("Eiganjo, Seat of the Empire")))
    assert targets_of(state, aim, asker) == []
    state = replace(state, combat=(Assault(Ref("t1", "Llanowar Elves"), state.me.name),))
    assert [t[0].id for t in targets_of(state, aim, asker) or []] == ["t1"]


def test_attackers_are_counted() -> None:
    state, _ = position((), ())
    assert not holds(state, Attacking(2))
    two = (Assault(Ref("a", ""), "x"), Assault(Ref("b", ""), "x"))
    assert holds(replace(state, combat=two), Attacking(2))


def test_the_equipment_takes_the_new_token() -> None:
    state, _ = position((), ("Batterskull",))
    got = resolve(state, find("Batterskull").triggers[0].effects, _scene(state, "Batterskull", here="b0"))
    germ = next(t for t in got.me.battlefield if t.token)
    assert next(t for t in got.me.battlefield if t.id == "b0").attached == germ.id


def test_a_land_that_came_this_turn_and_a_token_made_this_turn() -> None:
    state, _ = position((), ("Mirrex",))
    me = state.me.battlefield[0]
    assert not holds(state, CameThisTurn(), me=me) and not holds(state, MadeToken())
    fresh = state.with_me(battlefield=(replace(me, sick=True), Thing("k", find("Treasure"), token=True, sick=True)))
    assert holds(fresh, CameThisTurn(), me=me) and holds(fresh, MadeToken())


def test_a_kicked_chalice_comes_with_its_counters() -> None:
    from commander_lab.pilot.model.enter import enter
    state, _ = position((), ())
    chalice = find("Everflowing Chalice")
    assert chalice.ways[1].then == (v.PutCounters("charge", 2),)
    got = enter(state, Thing("c0", chalice), None)
    assert got.me.battlefield[-1].counter("charge") == 0
