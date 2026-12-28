"""One card, one name: however the engine or a list writes it, it is the card we have described."""

import json
from pathlib import Path

import pytest
from test_seen import card, unseen

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.pilot.cards import TABLE, called, find, in_plain_letters
from commander_lab.pilot.cards.generic import catalogue
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.execute.pilot import Pilot

ROOT = Path(__file__).parents[2]
LISTS = {p.stem: [n.strip().split(" ", 1)[1] for n in p.read_text(encoding="utf-8").splitlines() if n[:1].isdigit()]
         for folder in ("cedh-pod-v1", "cedh-six-v1") for p in (ROOT / "decks" / "benchmark" / folder).glob("*.txt")}
SENT = json.loads((Path(__file__).parent / "fixtures" / "lists/engine_names.json").read_text(encoding="utf-8"))
ACCENTED = next(n for n in TABLE if not n.isascii())


def test_every_name_the_engine_sent_is_in_the_table() -> None:
    assert len(SENT) > 300 and [n for n in SENT if not find(n).known] == []


def test_every_card_of_our_lists_is_in_the_table_and_the_engine_has_sent_it() -> None:
    assert len(LISTS) == len(DECKS)
    cards = {n for names in LISTS.values() for n in names}
    assert [n for n in cards if not find(n).known] == []
    assert cards <= set(map(called, SENT)), "tests/laws/names.py collects them"


@pytest.mark.parametrize("name", sorted(TABLE))
def test_all_ways_to_write_it(name: str) -> None:
    for way in (name, name.upper(), name.lower(), in_plain_letters(name), name.replace("'", "\u2019"), f"{name} // Another Side"):
        assert find(way) is TABLE[name] and called(way) == name, way


def test_we_answer_in_the_engines_letters() -> None:
    known = {n: row["engine_name"] for n, row in catalogue().items() if row.get("engine_name")}
    assert ACCENTED in known and [n for n, e in known.items() if in_plain_letters(n) != e] == []


def test_what_is_no_card_keeps_its_name() -> None:
    assert [called(n) for n in ("Done", "Kinnan", "Squirrel Token", "Blue", "Shapeshifter")] == ["Done", "Kinnan", "Squirrel Token", "Blue", "Shapeshifter"]
    assert not find("No Such Card").known


@pytest.mark.parametrize("listed", [ACCENTED, in_plain_letters(ACCENTED)])
def test_a_card_seen_under_the_other_name_is_seen(listed: str) -> None:
    m = Memory.new("me", [listed, "Forest"], [])
    assert unseen(m) == {ACCENTED, "Forest"}
    assert unseen(m, hand=[card("p1", in_plain_letters(ACCENTED))]) == {"Forest"}


def warned(deck: list[str], hand: list[str]) -> list[str]:
    commanders = sorted(DECKS[0].commanders)
    pilot = Pilot("me", deck, commanders)
    out = []
    for _ in range(2):
        me = {"name": "me", "is_you": True, "life": 40, "library_size": 9, "hand_size": len(hand), "hand": [card(f"p{k}", n) for k, n in enumerate(hand)]}
        board = {"board": [me, {"name": "o", "life": 40, "library_size": 90}]}
        pilot.answer(DecisionRequest("t", 0, "me", 1, "GAME_ASK", "Do it?", "", 1, "UPKEEP", "o", board, LegalSpec("boolean")))
        out += pilot.record.unknown
        assert bool(pilot.record.unknown) == ("WARNING" in pilot.record.sentence())
    return out


def test_an_unknown_card_of_ours_is_a_warning_in_the_record_once() -> None:
    assert warned(["Forest", ACCENTED], ["Forest", in_plain_letters(ACCENTED)]) == []
    assert warned(["Forest", "No Such Card"], ["Forest", "Island"]) == ["Island", "No Such Card"]
