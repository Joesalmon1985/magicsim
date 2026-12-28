"""Any source may be tapped for its mana at priority. What it costs, and what it may not do, holds there as in a payment."""

import pytest
from test_riches import position

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import TABLE, cost_of
from commander_lab.pilot.cards.vocabulary import TapSelf
from commander_lab.pilot.model.legal import refused
from commander_lab.pilot.model.mana import abilities_of, sources
from commander_lab.pilot.model.move import paid
from commander_lab.pilot.model.state import Action, Kind, Payment, Pick, Ref, Spend, State, Tap, replace


def tap(state: State, name: str, word: str, pay: str = "", partner: str = "", index: int = 0) -> Action:
    t = next(b for b in state.me.battlefield if b.card.name == name)
    with_it = tuple(b.ref for b in state.me.battlefield if b.card.name == partner)
    return Action(Kind.MANA, t.ref, abilities_of(state, t)[index].key, payment=Payment(tuple(Spend(c) for c in pay), tapped=with_it),
                  picks=(Pick("colour", word=word),))


def changed(state: State, name: str, **how: object) -> State:
    return state.with_me(battlefield=tuple(replace(t, **how) if t.card.name == name else t for t in state.me.battlefield))   # type: ignore[arg-type]


def test_a_land_a_creature_and_a_filter() -> None:
    state, _ = position((), ("Forest", "Elvish Mystic", "Stonework Packbeast"), pool="CC")
    assert not refused(state, tap(state, "Forest", "G")) and not refused(state, tap(state, "Elvish Mystic", "G"))
    assert refused(state, tap(state, "Forest", "U")), "it does not make this"
    assert not refused(state, tap(state, "Stonework Packbeast", "U", pay="CC"))
    assert refused(state, tap(state, "Stonework Packbeast", "U")) and refused(state, tap(state, "Stonework Packbeast", "U", pay="C"))
    assert refused(state, tap(state, "Stonework Packbeast", "U", pay="GG")), "this mana is not there"


def test_tapped_or_sick_makes_nothing() -> None:
    state, _ = position((), ("Forest", "Elvish Mystic"))
    assert refused(changed(state, "Forest", tapped=True), tap(state, "Forest", "G"))
    assert refused(changed(state, "Elvish Mystic", sick=True), tap(state, "Elvish Mystic", "G"))


def test_a_partner_must_stand() -> None:
    state, _ = position((), ("Springleaf Drum", "Elvish Mystic"))
    play = tap(state, "Springleaf Drum", "U", partner="Elvish Mystic")
    assert not refused(state, play)
    assert refused(changed(state, "Elvish Mystic", tapped=True), play) and refused(state, tap(state, "Springleaf Drum", "U"))


def test_mana_for_one_use_does_not_float() -> None:
    state, _ = position((), ("Delighted Halfling", "Cavern of Souls", "Forest"))
    bound = [s for s in sources(state) if s.only is not None or s.only_spells or s.only_abilities]
    assert bound
    for s in bound:
        assert refused(state, tap(state, s.ref.name, s.makes[0], index=s.index))


def test_nothing_is_tapped_that_is_not_there() -> None:
    state, _ = position((), ("Forest",))
    assert refused(state, replace(tap(state, "Forest", "G"), source=Ref("nowhere", "Forest")))


FILTERS = [(c.name, k) for c in TABLE.values() for k, a in enumerate(a for a in c.abilities if a.is_mana) if a.cost and a.zone == "battlefield"]


@pytest.mark.parametrize("name, index", FILTERS)
def test_a_filter_is_tapped_only_if_its_cost_says_so(name: str, index: int) -> None:
    """Paying with it for something else: what has no {T} among its costs stands afterwards as before, and may be used again."""
    ability = [a for a in find(name).abilities if a.is_mana][index]
    state, _ = position((), (name,))
    here = next(t for t in state.me.battlefield if t.card.name == name)
    n = cost_of(ability.cost).value
    state = replace(state, pool="C" * n)
    after = paid(state, Payment(steps=(Tap(here.ref, index, "U", True, (Spend("C"),) * n),)))
    assert after.thing(here.id).tapped == any(isinstance(c, TapSelf) for c in ability.extra)                # type: ignore[union-attr]
