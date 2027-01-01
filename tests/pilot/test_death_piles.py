"""What a creature brings from the library as it dies (Protean Hulk), and the loops that end a game only beside a card that hurts for each turn."""

import pytest
from test_model import at

from commander_lab.pilot.budget import purse
from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_from, outlets
from commander_lab.pilot.execute.reply import _one_of
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.state import PASS, Action, Kind, Pick, Ref, State, replace
from commander_lab.pilot.tactics import unwritten
from commander_lab.pilot.tactics.planner import plans
from commander_lab.pilot.wire import answers as w
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic

LOOPERS = ("Karmic Guide", "Saffi Eriksdotter", "Reveillark", "Zulaport Cutthroat", "Viscera Seer", "Protean Hulk", "Grand Abolisher", "Swamp", "Plains")


def won(field: str, unseen: str, names: tuple[str, ...] = LOOPERS) -> bool:
    s = at("", field, unseen=unseen)
    with purse(60_000):
        got = unwritten.line(s, deck_from(("Teneb, the Harvester",), names))
    return got is not None and got.after.won


def piles(s: State, wants: frozenset[str]) -> set[frozenset[str]]:
    ways = [a for a in actions(s, Wishes(wants=wants)) if a.kind is Kind.ACTIVATE and any(r.name == "Protean Hulk" for r in a.payment.sacrificed)]
    return {frozenset(r.name for r in p.refs) for a in ways for p in a.picks if p.what == "search"}


def test_hulk_brings_several_within_its_six() -> None:
    wants = frozenset({"Karmic Guide", "Saffi Eriksdotter", "Zulaport Cutthroat", "Blood Artist", "Reveillark"})
    got = piles(at("", "Protean Hulk|Viscera Seer", unseen="|".join(wants)), wants)
    assert frozenset({"Saffi Eriksdotter", "Zulaport Cutthroat", "Blood Artist"}) in got and frozenset({"Karmic Guide"}) in got
    assert all(sum(find(n).value for n in p) <= 6 for p in got) and not any({"Karmic Guide", "Reveillark"} <= p for p in got)


def test_all_of_them_lie_there_afterwards() -> None:
    wants = frozenset({"Saffi Eriksdotter", "Zulaport Cutthroat"})
    s = at("", "Protean Hulk|Viscera Seer", unseen="|".join(wants))
    a = next(a for a in actions(s, Wishes(wants=wants)) if any(r.name == "Protean Hulk" for r in a.payment.sacrificed))
    after = settle(apply(s, a))
    assert wants <= {t.card.name for t in after.me.battlefield} and not wants & after.unseen and not after.stopped


@pytest.mark.parametrize("field,unseen", [
    ("Karmic Guide|Reveillark|Viscera Seer|Zulaport Cutthroat", ""),
    ("Saffi Eriksdotter|Reveillark|Viscera Seer|Zulaport Cutthroat", ""),
    ("Karmic Guide|Reveillark|Carrion Feeder|Blood Artist", ""),                                         # other cards that do the same
    ("Protean Hulk|Viscera Seer|Grand Abolisher", "Karmic Guide|Saffi Eriksdotter|Zulaport Cutthroat|Reveillark"),
    ("Protean Hulk|Carrion Feeder", "Karmic Guide|Saffi Eriksdotter|Blood Artist"),
    ("Protean Hulk|Viscera Seer|Zulaport Cutthroat", "Karmic Guide|Saffi Eriksdotter")])
def test_the_loop_is_found_and_ends_the_game(field: str, unseen: str) -> None:
    assert won(field, unseen, tuple({*LOOPERS, *field.split("|"), *filter(None, unseen.split("|"))}))


@pytest.mark.parametrize("field,unseen", [
    ("Karmic Guide|Reveillark|Viscera Seer", ""),                                                        # nothing hurts for it
    ("Protean Hulk|Grand Abolisher", "Karmic Guide|Saffi Eriksdotter|Zulaport Cutthroat"),               # nothing sacrifices Hulk
    ("Protean Hulk|Viscera Seer", "Saffi Eriksdotter|Zulaport Cutthroat"),                               # Karmic Guide is gone
    ("Karmic Guide|Reveillark|Viscera Seer|Deathrite Shaman", "")])                                      # it hurts once, not each time
def test_without_one_part_it_is_no_win(field: str, unseen: str) -> None:
    assert not won(field, unseen, tuple({*LOOPERS, *field.split("|")}))


def test_a_loop_that_leaves_nothing_needs_what_hurts_unasked() -> None:
    bare = frozenset({"Karmic Guide", "Reveillark", "Viscera Seer"})
    assert outlets.by_itself(find("Zulaport Cutthroat")) and not outlets.by_itself(find("Deathrite Shaman"))
    assert bare in deck_from((), (*bare, "Zulaport Cutthroat")).bare
    assert not deck_from((), (*bare, "Deathrite Shaman")).bare


LANDS = "Scrubland|Overgrown Tomb|Llanowar Wastes|Fetid Heath|Nurturing Peatland"
LIBRARY = ("Karmic Guide", "Saffi Eriksdotter", "Zulaport Cutthroat", "Reveillark", "Grand Abolisher")


def whole_turn(hand: str, field: str, unseen: tuple[str, ...] = LIBRARY) -> tuple[str, ...]:
    """The cards played up to the first sacrifice, if the planner wins with them this turn."""
    names = {*LOOPERS, *hand.split("|"), *field.split("|"), *unseen, "Carrion Feeder"}
    s = replace(at(hand, f"{LANDS}|{field}", unseen="|".join(unseen)), lands_played=1)
    with purse(600_000):
        won_by = [p for p in plans(s, deck_from(("Teneb, the Harvester",), names)) if p.after.won]
    return tuple(a.source.name for a in won_by[0].steps if a.source is not None and a.kind in (Kind.CAST, Kind.ACTIVATE)) if won_by else ()


@pytest.mark.parametrize("hand,field,unseen,first", [
    ("Protean Hulk|Reanimate|Victimize|Aura of Silence", "Viscera Seer|Survival of the Fittest", LIBRARY, ("Survival of the Fittest", "Reanimate", "Viscera Seer")),
    ("Reanimate|Birds of Paradise", "Viscera Seer|Survival of the Fittest", (*LIBRARY, "Protean Hulk"), ("Survival of the Fittest", "Survival of the Fittest", "Reanimate")),
    ("Entomb|Reanimate", "Carrion Feeder", (*LIBRARY, "Protean Hulk"), ("Entomb", "Reanimate", "Carrion Feeder")),
    ("Entomb|Animate Dead", "Carrion Feeder", (*LIBRARY, "Protean Hulk"), ("Entomb", "Animate Dead", "Carrion Feeder"))])
def test_the_whole_turn_from_the_hand(hand: str, field: str, unseen: tuple[str, ...], first: tuple[str, ...]) -> None:
    """A person's fifth turn (data/training/human-targets.json, teneb-hulk-01), and others that come to the same by other cards."""
    assert whole_turn(hand, field, unseen)[:len(first)] == first


@pytest.mark.parametrize("hand,field", [
    ("Protean Hulk|Entomb", "Viscera Seer"),                                                             # nothing brings it back
    ("Protean Hulk|Reanimate", "Viscera Seer"),                                                          # nothing puts it into the graveyard
    ("Protean Hulk|Reanimate", "Survival of the Fittest")])                                              # nothing gives it up
def test_no_whole_turn_without_each_part(hand: str, field: str) -> None:
    assert not whole_turn(hand, field)


@pytest.mark.parametrize("grave", ["Ashnod's Altar|Altar of Dementia", "Phyrexian Altar|Survival of the Fittest|Birthing Pod", "Ashnod's Altar|Birds of Paradise"])
def test_what_lies_in_the_graveyard_for_good_is_no_part_of_a_loop(grave: str) -> None:
    """The pilot had Hulk, Karmic Guide and an outlet in play and waited: it counted on Altars that had been milled."""
    field = "Protean Hulk|Karmic Guide|Viscera Seer|Cartel Aristocrat"
    dead = tuple(grave.split("|"))
    unseen = ("Saffi Eriksdotter", "Zulaport Cutthroat", "Reveillark")
    s = at("", f"{LANDS}|{field}", grave=grave, unseen="|".join(unseen))
    with purse(300_000):
        assert any(p.after.won for p in plans(s, deck_from(("Teneb, the Harvester",), {*LOOPERS, *field.split("|"), *unseen, *dead, "Ashnod's Altar", "Phyrexian Altar", "Altar of Dementia"})))


@pytest.mark.parametrize("chosen,more,declines", [(1, True, True), (0, True, False), (1, False, False)])
def test_no_more_is_brought_than_the_plan_goes_on_with(chosen: int, more: bool, declines: bool) -> None:
    """Protean Hulk finds "any number": one creature beside the planned one, and the position is not the one foreseen."""
    a = Action(Kind.ANSWER, Ref("", "Protean Hulk"), picks=(Pick("search", (Ref("lib:Karmic Guide", "Karmic Guide"),)),))
    options = tuple(Option(i, n) for i, n in (("p1", "Birds of Paradise"), ("p2", "Karmic Guide"))[:2 - chosen])
    p = Prompt(Ask.ONE_OF, Topic.TARGET, options, may_decline=more, chosen=chosen, text=f"Select creature cards with total mana value 6 or less (selected {chosen})")
    said = _one_of(p, a, at("", "Viscera Seer"), 0)
    assert (said == w.NO) is declines and (chosen or said == w.choose("p2"))


def test_the_promise_shows_the_card_that_made_it() -> None:
    """The engine lists "return that card" under Saffi, not under the creature that comes back: a plan is held against that."""
    s = at("", "Saffi Eriksdotter|Karmic Guide|Viscera Seer")
    def use(s: State, name: str, about: str) -> State:
        return apply(s, next(a for a in actions(s, Wishes(victims=9)) if a.source is not None and a.source.name == name
                             and about in {r.name for r in (*a.targets, *a.payment.sacrificed)} and not (name == "Viscera Seer" and a.payment.sacrificed[0].name != about)))
    s = settle(use(s, "Saffi Eriksdotter", "Karmic Guide"))
    s = use(s, "Viscera Seer", "Karmic Guide")
    assert any(i.card.name == "Saffi Eriksdotter" and not i.is_spell for i in s.stack) and not any(i.card.name == "Karmic Guide" for i in s.stack)
    while s.stack and not any(t.card.name == "Karmic Guide" for t in s.me.battlefield):
        s = apply(s, PASS)
    assert any(t.card.name == "Karmic Guide" for t in s.me.battlefield) and not s.grants
