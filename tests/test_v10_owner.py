"""The interaction part's mistakes in the owner's games of 26 December 2026: each recorded row of a pilot's seat, and cases beside it in which the rule has to answer
otherwise."""
import json
from pathlib import Path

import pytest

from tests import test_r21_interact as asked

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v10-owner.json").read_text(encoding="utf-8"))
PACT = "Pact of Negation"


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(asked, "ROWS", ROWS)


ask = asked.ask


# a debt that comes due after the game is won

DACK = "Dack Fayden, Helping Hand"


def test_the_pact_goes_over_our_winning_spell_although_the_upkeep_could_not_pay():
    pick, why, _ = ask("own-pact")
    assert pick == PACT and DACK in why


def test_it_waits_where_a_second_answer_stands_that_we_cannot_meet():
    def two(row, _board, _me):
        if row["observation"].get("stack"):
            row["observation"]["stack"].insert(0, {"owner": "Kinnan", "name": "Force of Will", "targets": [{"name": DACK}]})
    assert ask("own-pact", two)[0] == "no"


def test_it_waits_where_the_spell_it_saves_does_not_win():
    def small(row, _board, _me):
        for it in row["observation"].get("stack") or []:
            if it["name"] == DACK:
                it["name"] = "Grand Abolisher"
            for t in it.get("targets") or []:
                t["name"] = "Grand Abolisher"
        row["observation"]["board"] = [dict(b, hand=[h for h in b.get("hand") or [] if h["name"] != DACK]) if b.get("hand") else b for b in row["observation"]["board"]]
        row["legal"]["choices"] = [c for c in row["legal"].get("choices") or [] if c["name"] != DACK]
    assert ask("own-pact", small)[0] == "no"


# a commander on the stack is read as what she is once she is there

SISAY = "Sisay, Weatherlight Captain"


def without_card(name):
    def change(row, board, me):
        board[me]["hand"] = [h for h in board[me]["hand"] if h["name"] != name]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != name]
    return change


def test_the_commander_who_wins_as_she_arrives_is_answered():
    pick, why, _ = ask("sisay-kinnan")                      # haste and Bloom Tender for all five colours: she searches at once
    assert pick == "Subtlety" and "-1.0 turns" in why


def test_the_pact_too_although_it_costs_five_next_turn():
    assert ask("sisay-kinnan", without_card("Subtlety"))[0] == PACT


def test_a_piece_of_our_own_win_is_given_up_for_her():
    assert ask("sisay-hashaton")[0] == "Force of Will"


def tapped_out(_row, board, _me):
    for p in board["Owner"]["battlefield"]:
        p["tapped"] = True


def test_no_piece_of_ours_goes_for_her_where_no_mana_is_left_this_turn():
    assert ask("sisay-hashaton", tapped_out)[0] == "no"


def test_nor_where_the_tender_shows_too_few_colours():
    def few(_row, board, _me):
        asked.drop(board["Owner"], "Lotho, Corrupt Shirriff", "Samut, Hazoret's Champion")
    assert ask("sisay-hashaton", few)[0] == "no"


def test_her_size_is_that_of_the_board_she_comes_to():
    from commander_lab.agents.csi.interact import clock, resolve
    from tests.test_aim import CAT
    def piece(name):
        c = CAT.get(name)
        return clock.Piece(name, name, clock._card(name, CAT), colours=clock.own_colours(c), legend="Legendary" in c["supertypes"])
    kinnan, bloom, samut = piece("Kinnan, Bonder Prodigy"), piece("Bloom Tender"), piece("Samut, Hazoret's Champion")
    assert resolve.size(CAT.get(SISAY), [bloom]) == 2 and resolve.size(CAT.get(SISAY), [kinnan, bloom, samut]) == 5
    assert resolve.size(CAT.get("Kinnan, Bonder Prodigy"), [samut]) == 2


# a win that is there next turn, a search and mana that is lost

TUTOR = "Vampiric Tutor"


def test_the_idle_tutor_fetches_the_free_answer_that_protects_the_win_of_next_turn():
    pick, why, _ = ask("idle-tutor")
    assert pick == TUTOR and PACT in why


def hand(change):
    def apply(_row, board, me):
        change(board, me)
    return apply


def test_it_fetches_the_missing_piece_where_the_win_is_not_complete():
    def no_oracle(board, me):
        board[me]["hand"] = [c for c in board[me]["hand"] if c["name"] != "Thassa's Oracle"]
        board[me]["hand_size"] = len(board[me]["hand"])
    pick, why, _ = ask("idle-tutor", hand(no_oracle))
    assert pick == TUTOR and PACT not in why


def test_it_stays_in_hand_where_two_life_are_dear():
    assert ask("idle-tutor", hand(lambda board, me: board[me].update(life=9)))[0] == "no"


def test_it_stays_in_hand_where_nobody_can_answer():
    def empty(board, me):
        for name, b in board.items():
            if name != me:
                b["hand_size"] = 0
    assert ask("idle-tutor", hand(empty))[0] == "no"


def test_it_stays_in_hand_where_an_answer_is_held_already():
    def pact(board, me):
        board[me]["hand"] = board[me]["hand"] + [dict(board[me]["hand"][0], name=PACT, id="held")]
        board[me]["hand_size"] = len(board[me]["hand"])
    assert ask("idle-tutor", hand(pact))[0] == "no"
