"""What a creature brings from the library as it dies (Protean Hulk), and the loops that end a game only beside a card that hurts for each turn."""

import pytest
from test_model import at

from commander_lab.pilot.budget import purse
from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_from, outlets
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.state import Kind, State
from commander_lab.pilot.tactics import unwritten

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
