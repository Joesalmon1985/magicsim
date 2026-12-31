"""What the model does with the words the loops need: death, life, the graveyard, the top of the library."""

from __future__ import annotations

from commander_lab.pilot.cards import find
from commander_lab.pilot.model import actions, apply
from commander_lab.pilot.model.apply import settle
from commander_lab.pilot.model.state import Kind, Side, State, Thing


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
