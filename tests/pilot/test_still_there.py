"""What is there for this turn only is not counted on for the next, and what costs nothing is played before what prepares it."""

import pytest
from test_played import request
from test_wanted import position

from commander_lab.pilot.cards import TABLE, find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.state import Assault, Kind, Ref, State, Thing, replace
from commander_lab.pilot.tactics import ahead, facts
from commander_lab.pilot.tactics.planner import plans
from commander_lab.pilot.tactics.value import value

LANDS = ("Underground Sea", "Volcanic Island", "Badlands")


def with_(state: State, *things: Thing) -> State:
    return state.with_me(battlefield=(*state.me.battlefield, *things))


def names(state: State) -> set[str]:
    return {t.card.name for t in state.me.battlefield}


@pytest.mark.parametrize("name", [n for n in sorted(TABLE) if facts.leaves_by_itself(find(n))])
def test_what_is_sacrificed_at_the_end_step_lies_in_the_graveyard_then(name: str) -> None:
    state, deck = position((), LANDS)
    then = ahead.next_turn(with_(state, Thing("own", find(name))), deck)
    assert then is not None and name not in names(then) and [t.card.name for t in then.me.graveyard] == [name]


def test_no_win_of_next_turn_through_what_is_gone_by_then() -> None:
    """The same cards win now while Breach is there; next turn it has to be cast again, and the mana for that is not there."""
    state, deck = position(("Lion's Eye Diamond", "Brain Freeze", "Thassa's Oracle"), LANDS[:1])
    after = with_(state, Thing("breach", find("Underworld Breach")))
    then = ahead.next_turn(after, deck)
    assert then is not None and not any(isinstance(s, v.CastFromGraveyard) for s, _ in then.statics)


def test_a_guest_goes_and_is_worth_nothing_later() -> None:
    state, deck = position((), LANDS)
    guest = with_(state, Thing("g", find("Thassa's Oracle"), until="exile"))
    then = ahead.next_turn(guest, deck)
    assert then is not None and "Thassa's Oracle" not in names(then) and not then.me.graveyard
    assert value(guest, deck) < value(with_(state, Thing("g", find("Thassa's Oracle"))), deck)


def test_a_copy_for_this_turn_is_itself_again() -> None:
    state, deck = position((), (*LANDS, "Mirage Mirror", "Mana Vault"))
    play = next(a for a in actions(state) if a.kind is Kind.ACTIVATE and a.ability == "copy" and a.targets[0].name == "Mana Vault")
    now = settle(apply(state, play))
    assert [t.card.name for t in now.me.battlefield if t.id == "b3"] == ["Mana Vault"]
    then = ahead.next_turn(now, deck)
    assert then is not None and [t.card.name for t in then.me.battlefield if t.id == "b3"] == ["Mirage Mirror"]


def test_what_shallow_grave_brings_is_a_guest_in_the_model_and_in_the_memory() -> None:
    state, deck = position(("Shallow Grave",), LANDS)
    state = state.with_me(graveyard=(Thing("p9", find("Thassa's Oracle")),))
    now = settle(apply(state, next(a for a in actions(state) if a.source is not None and a.source.name == "Shallow Grave")))
    assert [t.until for t in now.me.battlefield if t.id == "p9"] == ["exile"]
    then = ahead.next_turn(now, deck)
    assert then is not None and "Thassa's Oracle" not in names(then) | {t.card.name for t in then.me.graveyard}

    m = Memory.new("me", ["Shallow Grave", "Thassa's Oracle", "Swamp"], [])
    cast = request("GAME_SELECT", graveyard=[{"id": "p9", "name": "Thassa's Oracle"}])
    cast.observation["stack"] = [{"name": "Shallow Grave", "owner": "me"}]
    m.see(cast)
    there = request("GAME_SELECT", battlefield=[{"id": "p9", "name": "Thassa's Oracle"}])
    for _ in range(2):                                                                     # it stays known over the next prompts of the turn
        assert [t.until for t in m.see(there).me.battlefield] == ["exile"]


def test_the_memory_knows_a_copy_for_this_turn_from_one_that_stays() -> None:
    m = Memory.new("me", ["Mirage Mirror", "Phyrexian Metamorph", "Mana Vault"], [])
    m.see(request("GAME_SELECT", battlefield=[{"id": "p1", "name": "Mirage Mirror"}], hand=[{"id": "p2", "name": "Phyrexian Metamorph"}]))
    now = m.see(request("GAME_SELECT", battlefield=[{"id": k, "name": "Mana Vault", "copy": True} for k in ("p1", "p2")]))
    assert {t.id: t.again and t.again.name for t in now.me.battlefield} == {"p1": "Mirage Mirror", "p2": None}


def test_mana_permissions_and_combat_of_this_turn_are_over() -> None:
    state, deck = position((), LANDS)
    now = replace(state, pool="BB", grants=(v.Grant(v.AsFlash(v.of(v.SORCERY)), v.YOU),), hit=frozenset({state.others[0].name}),
                  combat=(Assault(Ref("x", "x"), state.others[0].name),))
    then = ahead.next_turn(now, deck)
    assert then is not None and (then.pool, then.grants, then.hit, then.combat) == ("", (), frozenset(), ())


@pytest.mark.parametrize("free", [("Steam Vents", "Sol Ring"), ("Lotus Petal",)])
@pytest.mark.parametrize("held, search", [("Demonic Consultation", "Vampiric Tutor"), ("Demonic Consultation", "Imperial Seal"),
                                          ("Thassa's Oracle", "Vampiric Tutor"), ("Thassa's Oracle", "Mystical Tutor")])
def test_what_costs_nothing_comes_before_what_prepares_the_next_turn(held: str, search: str, free: tuple[str, ...]) -> None:
    """The last piece is searched for; the land and the source from our hand are played first, not left out."""
    state, deck = position((held, search, *free), LANDS)
    ready = [[a.source.name for a in p.steps if a.source is not None] for p in plans(state, deck) if p.name == "empty library, then Oracle, next turn"]
    assert ready
    for played in ready:
        assert set(free) <= set(played[:played.index(search)])


def test_cards_drawn_by_a_copy_for_this_turn_are_worth_it() -> None:
    """The copy ends, the cards it drew stay: the plan goes on through the step that alone brings nothing."""
    state, deck = position(("Mirage Mirror", "Orcish Bowmasters", "Ragavan, Nimble Pilferer", "Mana Vault"), (*LANDS, "Watery Grave", "Sol Ring"), lands_played=1)
    theirs = replace(state.others[0], battlefield=(Thing("n", find("Necropotence")),))
    plan = next(p for p in plans(replace(state, others=(theirs, *state.others[1:])), deck) if p.name == "a good turn")
    used = [a.ability for a in plan.steps if a.kind is Kind.ACTIVATE]
    assert used[0] == "copy" and len(used) >= 4 and set(used[1:]) == {"draw"}
