"""What the model does with the words the loops need: death, life, the graveyard, the top of the library."""

from __future__ import annotations

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.execute.reply import reply
from commander_lab.pilot.execute.send import start
from commander_lab.pilot.execute.unplanned import weighed
from commander_lab.pilot.model import actions, apply
from commander_lab.pilot.model.apply import settle
from commander_lab.pilot.model.enter import with_counters
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.read import Knowledge, _thing, read
from commander_lab.pilot.model.state import Kind, Side, State, Thing, replace
from commander_lab.pilot.wire.answers import NO
from commander_lab.pilot.wire.prompts import Ask, Prompt, Topic, parse


def at(field: str = "", grave: str = "", hand: str = "", library: str = "Island|Ponder", pool: str = "", life: int = 5, **more) -> State:
    def zone(text: str) -> tuple[Thing, ...]:
        return tuple(Thing(n, find(n)) for n in text.split("|") if n)
    me = Side("me", 40, battlefield=zone(field), graveyard=zone(grave), library_size=len([n for n in library.split("|") if n]), id="me")
    return State(me, zone(hand), (Side("you", life, 5, 90, id="you"),), pool=pool, active="me", colours="UBR",
                 unseen=frozenset(n for n in library.split("|") if n), **more)


def plays(state: State, name: str, kind: Kind | None = None) -> list:
    return [a for a in actions(state) if a.source and a.source.name == name and (kind is None or a.kind is kind)]


def names(zone) -> list[str]:
    return sorted(t.card.name for t in zone)


def test_an_ability_is_used_from_the_graveyard_and_not_from_play() -> None:
    s = at(grave="Reassembling Skeleton", pool="BB")
    after = settle(apply(s, plays(s, "Reassembling Skeleton", Kind.ACTIVATE)[0]))
    assert names(after.me.battlefield) == ["Reassembling Skeleton"] and after.me.battlefield[0].tapped
    assert not plays(at(field="Reassembling Skeleton", pool="BB"), "Reassembling Skeleton", Kind.ACTIVATE)


def test_a_sacrifice_is_seen_as_a_death() -> None:
    s = at(field="Altar of Dementia|Reassembling Skeleton|Bastion of Remembrance")
    after = settle(apply(s, plays(s, "Altar of Dementia")[0]))
    assert after.others[0].life == 4 and after.me.life == 41


def test_gaining_and_losing_life_go_on_until_it_is_won() -> None:
    s = at(field="Altar of Dementia|Reassembling Skeleton|Bastion of Remembrance|Exquisite Blood|Marauding Blight-Priest", life=30)
    assert settle(apply(s, plays(s, "Altar of Dementia")[0])).won


def test_lands_are_played_from_the_graveyard_only_with_leave() -> None:
    s = at(field="Crucible of Worlds", grave="Island")
    assert names(apply(s, plays(s, "Island", Kind.LAND)[0]).me.battlefield) == ["Crucible of Worlds", "Island"]
    assert not plays(at(grave="Island"), "Island")


def test_a_draw_from_an_empty_library_wins_with_the_right_card() -> None:
    top = at(field="Laboratory Maniac|Sensei's Divining Top", library="")
    drawn = [settle(apply(top, a)) for a in plays(top, "Sensei's Divining Top") if a.ability == "ability 2"]
    assert drawn and drawn[0].won and not drawn[0].lost


def test_the_top_goes_back_on_top_of_the_library() -> None:
    s = at(field="Sensei's Divining Top", library="Island|Ponder")
    after = settle(apply(s, next(a for a in plays(s, "Sensei's Divining Top") if a.ability == "ability 2")))
    assert after.top == ("Sensei's Divining Top",) and not after.me.battlefield and after.me.library_size == 2


def test_twice_the_tokens_are_made() -> None:
    s = at(field="Krenko, Mob Boss|Parallel Lives")
    after = settle(apply(s, plays(s, "Krenko, Mob Boss")[0]))
    assert sum(t.token for t in after.me.battlefield) == 2


def test_half_a_library_is_milled() -> None:
    s = at(hand="Traumatize", pool="UUUUU")
    play = next(a for a in plays(s, "Traumatize") if a.targets[0].id == "you")
    assert settle(apply(s, play)).others[0].library_size == 45


def seen(**row: object) -> Thing:
    return _thing({"id": "p1", "tapped": False, **row}, (), True)


def test_a_type_is_named_for_what_its_mana_counts() -> None:
    city = seen(name="Three Tree City", modified=True, rules=["As {this} enters, choose a creature type.", "{T}: Add {C}.",
                "{2}, {T}: Choose a color. Add an amount of mana of that color equal to the number of creatures you control of the chosen type.",
                "{T}: Add {G}.", "Chosen type: Elf"])
    s = at(field="Llanowar Elves|Elvish Mystic|Forest|Forest")
    s = s.with_me(battlefield=(*s.me.battlefield, city))
    assert {len(x.makes[0]) for x in sources(s) if x.ref.id == "p1"} == {1, 2}


def test_the_bridge_counts_an_ability_that_would_make_nothing() -> None:
    forest = find("Forest").abilities[0]
    s = at(field="Three Tree City", hand="Llanowar Elves")
    s = s.with_me(battlefield=(replace(s.me.battlefield[0], given=(forest,)),))
    assert start(plays(s, "Llanowar Elves", Kind.CAST)[0], True, None, s)["mana_plan"] == "Three Tree City:2"


def test_what_lost_its_abilities_makes_no_mana() -> None:
    assert seen(name="Sol Ring", rules=["{T}: Add {C}{C}."]).card.mana_abilities
    lost = seen(name="Sol Ring", modified=True, power="1", toughness="1")
    assert not lost.card.mana_abilities and lost.card.is_creature
    assert seen(name="Runeclaw Bear", modified=True, power="3", toughness="3").card.is_creature
    assert not seen(name="Smuggler's Copter", rules=["Flying"]).card.is_creature              # power is shown while it is crewed


def test_a_counter_for_it_and_one_against_it_take_each_other_away() -> None:
    assert with_counters((("-1/-1", 1),), "+1/+1", 1) == ()
    assert with_counters((("+1/+1", 3), ("charge", 2)), "-1/-1", 1) == (("+1/+1", 2), ("charge", 2))
    assert with_counters((("charge", 2),), "+1/+1", 1) == (("+1/+1", 1), ("charge", 2))


def request(action_type: str, message: str, legal: LegalSpec, observation: dict | None = None) -> DecisionRequest:
    return DecisionRequest("g", 0, "me", 1, action_type, message, "", 3, "PRECOMBAT_MAIN", "me", observation or {}, legal)


def test_riot_is_answered_as_the_model_has_it() -> None:
    asked = Prompt(Ask.YES_NO, Topic.COUNTER_OR_HASTE)
    s = at(field="Rhythm of the Wild", hand="Llanowar Elves", pool="G")
    assert reply(asked, plays(s, "Llanowar Elves", Kind.CAST)[0], s, 0) == NO and weighed(asked, s, Deck("plain", frozenset(), ()), 0) == NO
    assert parse(request("GAME_ASK", "Have Llanowar Elves enter the battlefield with a +1/+1 counter on it or with haste?", LegalSpec(response_type="boolean"))).topic is Topic.COUNTER_OR_HASTE


def test_a_face_down_card_is_known_when_it_may_be_cast() -> None:
    """What lies turned over stays unknown, whatever the engine writes beside it."""
    def shown(*choices: dict) -> State:
        mine = {"is_you": True, "name": "me", "life": 40, "exile": [{"name": "Face Down: Necropotence", "id": "p1"}]}
        return read(request("GAME_SELECT", "Play spells and abilities", LegalSpec(response_type="select", choices=list(choices)), {"board": [mine]}), Knowledge())
    offered = shown({"name": "Face Down: Necropotence", "id": "p1", "action": "activate", "playable_abilities": ["Cast Necropotence"]})
    assert offered.me.exile[0].card.cost == find("Necropotence").cost
    assert shown().me.exile[0].card.name != "Necropotence"
