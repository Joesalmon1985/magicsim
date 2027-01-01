"""Wordings of commanders' abilities, of their entering and of their attacks, each with a near sentence that must not be read that
way, and what the model then does."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.words_chiefs import Bring, DrainEmptyHands, Gather
from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.model.actions import actions, Wishes
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.choices import Asker, targets_of
from commander_lab.pilot.model.rules import amount
from commander_lab.pilot.model.state import Action, Assault, Kind, Pick, Ref, replace
from commander_lab.pilot.tactics.defence import _set_off
from tests.pilot.test_combination_words import at, parts_of_line, run, unread

PAIRS = [
    ("{2}{G}, {T}, Put a verse counter on {this}: Search your library for a creature card with mana value equal to the number of verse counters on {this}, put it onto the battlefield, then shuffle.",
     "{2}{G}, {T}, Put a stun counter on {this}: Search your library for a creature card with mana value equal to the number of verse counters on {this}, put it onto the battlefield, then shuffle."),
    ("{3}, {T}, Sacrifice another creature: Draw cards equal to the sacrificed creature's toughness, then discard cards equal to its power.",
     "{3}, {T}, Sacrifice another creature: Draw cards equal to the sacrificed creature's toughness, then discard cards equal to its loyalty."),
    ("{5}: Shuffle your library, then exile the top card. Until end of turn, you may play that card without paying its mana cost.",
     "{5}: Shuffle your library, then exile the top card. Until end of turn, your opponents may play that card without paying its mana cost."),
    ("{1}, {T}: Each player adds {B}{R}{G}.", "{1}, {T}: Each opponent adds {B}{R}{G}."),
    ("{4}{B}{B}: Each opponent with no cards in hand loses 10 life.", "{4}{B}{B}: Each opponent with no cards in library loses 10 life."),
    ("{T}: Copy target instant or sorcery spell you control. You may choose new targets for the copy. Activate only if you've cast three or more spells this turn.",
     "{T}: Copy target instant or sorcery spell you control. You may choose new targets for the copy. Activate only if you've cast three or more spells this game."),
    ("Whenever {this} deals combat damage to a player, create that many 1/1 green Saproling creature tokens.",
     "Whenever {this} is dealt damage, create that many 1/1 green Saproling creature tokens."),
    ("Whenever you attack, for each opponent, create a 1/1 white Human creature token that's tapped and attacking that player or a planeswalker they control.",
     "Whenever you attack, for each opponent, create a 1/1 white Human creature token that's tapped and attacking you."),
    ("Whenever {this} attacks, draw a card for each Aura and Equipment attached to it.", "Whenever {this} attacks, draw a card for each Aura and Curse attached to it."),
    ("At the beginning of combat on your turn, attach up to one target Equipment you control to {this}.",
     "At the beginning of combat on your turn, attach up to one target Equipment an opponent controls to {this}."),
    ("When {this} enters, discard any number of cards, then draw that many cards plus one.", "When {this} enters, discard your hand, then draw that many cards plus one."),
    ("At the beginning of your end step, create a Blood token for each player who lost life this turn.",
     "At the beginning of your end step, create a Blood token for each player who lost a game this turn."),
]


@pytest.mark.parametrize("text, near", PAIRS)
def test_read_and_not_read(text: str, near: str) -> None:
    assert not unread(text)
    assert unread(near)


def test_from_a_graveyard_under_its_owners_control_is_only_ours() -> None:
    back, = find("Kenrith, the Returned King").abilities[-1].effects
    assert isinstance(back, v.Return) and not back.theirs
    assert find("Chainer, Dementia Master").abilities[0].effects[0].theirs          # type: ignore[union-attr]


def test_damage_to_one_player_among_modes_is_not_to_each() -> None:
    choose, = find("Breya, Etherium Shaper").abilities[0].effects
    assert isinstance(choose, v.Choose) and choose.modes[0] == (v.LoseLife(3, who=v.OPPONENT),)


def test_one_or_more_attack_is_once_however_many() -> None:
    s = at("Adeline, Resplendent Cathar|Llanowar Elves|Llanowar Elves")
    fight = tuple(Assault(t.ref, "a") for t in s.me.battlefield[1:])
    after = _set_off(s, s, fight, (), Deck("plain", frozenset(), ()))
    assert sum(t.token for t in after.me.battlefield) == len(s.others)


def test_attacking_draws_for_what_is_attached() -> None:
    s = at("Wyleth, Soul of Steel|Swiftfoot Boots|Lightning Greaves")
    wyleth, boots, greaves = s.me.battlefield
    s = s.with_me(battlefield=(wyleth, replace(boots, attached=wyleth.id), replace(greaves, attached=wyleth.id)))
    draw, = wyleth.card.triggers[0].effects
    assert amount(s, draw.n, me=wyleth) == 2                                           # type: ignore[union-attr]
    assert run(s, wyleth, wyleth.card.triggers[0].effects).drawn == 2


def test_if_you_dont_keeps_the_card() -> None:
    (trig,) = find("Hakbal of the Surging Soul").triggers
    may, = trig.effects
    assert isinstance(may, v.May) and may.otherwise == (v.Draw(),) and not trig.may


def test_equipment_is_gathered_and_brought() -> None:
    s = at("Cloud, Ex-SOLDIER|Lightning Greaves")
    cloud, greaves = s.me.battlefield
    gather = Gather(v.Filter(subtypes=("Equipment",), whose=v.YOU))
    assert targets_of(s, gather, Asker(cloud)) == [(greaves.ref,), ()]
    assert run(s, cloud, (gather,), (greaves.ref,)).thing(greaves.id).attached == cloud.id          # type: ignore[union-attr]
    d = at("Danitha, Benalia's Hope", grave="Lightning Greaves")
    danitha = d.me.battlefield[0]
    done = run(d, danitha, (Bring(v.Filter(subtypes=("Equipment",))),), picks=(Pick("put", (d.me.graveyard[0].ref,)),))
    assert not done.me.graveyard and done.me.battlefield[-1].attached == danitha.id


def test_only_the_empty_handed_lose() -> None:
    s = at("Tinybones, Trinket Thief")
    s = replace(s, others=(replace(s.others[0], hand_size=0), *(replace(o, hand_size=2) for o in s.others[1:])))
    after = run(s, s.me.battlefield[0], (DrainEmptyHands(10),))
    assert [o.life for o in after.others] == [s.others[0].life - 10, *(o.life for o in s.others[1:])]


def test_what_is_looked_for_counts_the_counter_paid_for_it() -> None:
    s = at("Yisan, the Wanderer Bard|Forest|Forest|Forest")
    s = replace(s, unseen=frozenset({"Llanowar Elves", "Wood Elves"}))
    found = [a for a in actions(s, Wishes(frozenset({"Llanowar Elves", "Wood Elves"}))) if a.kind is Kind.ACTIVATE]
    assert found and {r.name for a in found for p in a.picks if p.what == "search" for r in p.refs} == {"Llanowar Elves"}


def test_entering_only_if_it_was_cast() -> None:
    (trig,) = find("Anti-Venom, Horrifying Healer").triggers
    assert trig.condition == v.Was("cast")
    assert parts_of_line("At the beginning of your end step, if you gained life this turn, draw a card.")["triggers"][0].condition == v.Was("gained life")  # type: ignore[index]
    assert parts_of_line("At the beginning of your end step, if you gained the game this turn, draw a card.") is None


def test_a_creature_as_big_as_what_was_paid_is_fetched_on_entering() -> None:
    s = at("Plains|Mountain|Forest|Forest", hand="Rocco, Cabaretti Caterer")
    s = replace(s, unseen=frozenset({"Llanowar Elves", "Wood Elves"}))
    casts = [a for a in actions(s, Wishes(s.unseen)) if a.kind is Kind.CAST and a.x == 1]
    found = {tuple(t.card.name for t in settle(apply(s, a)).me.battlefield if t.card.is_creature) for a in casts}
    assert ("Rocco, Cabaretti Caterer", "Llanowar Elves") in found and not any("Wood Elves" in names for names in found)


def test_cards_for_the_sacrificed_and_some_given_back() -> None:
    s = at("Felothar the Steadfast|Wall of Omens|Forest|Forest|Forest", hand="Island", library=20)
    use = next(a for a in actions(s, Wishes()) if a.kind is Kind.ACTIVATE)
    after = settle(apply(s, use))
    assert after.me.library_size == 16 and after.zone_of(s.me.battlefield[1].id) == "graveyard"          # toughness 4 drawn, power 0 discarded
