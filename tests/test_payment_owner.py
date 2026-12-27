"""What a payment leaves of the mana that another card of ours needs (F-074): the owner's games of 26 December 2026, each recorded row of a pilot's seat
with cases beside it in which the old answer stays."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import payment
from tests import test_r21_interact as asked

ROWS = json.loads((Path(__file__).parent / "fixtures" / "payment-owner.json").read_text(encoding="utf-8"))
CALL, SONG, SELVALA = "Eladamri's Call", "Swan Song", "Selvala, Heart of the Wilds"
DISMEMBER, TALISMAN, THRASIOS = "Dismember", "Talisman of Curiosity", "Thrasios, Triton Hero"


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(asked, "ROWS", copy.deepcopy(ROWS))


ask = asked.ask


def land(part, i, name="Forest", colour="G"):
    part["battlefield"].append({"id": i, "name": name, "types": ["Land"], "supertypes": ["Basic"], "subtypes": [name], "tapped": False,
                                "rules": [f"{{T}}: Add {{{colour}}}."]})


def discard(row, board, me, *names):
    for hand in (board[me].get("hand"), row["observation"].get("your_hand")):
        if hand:
            hand[:] = [h for h in hand if h["name"] not in names]
    row["legal"]["choices"] = [c for c in row["legal"].get("choices") or [] if c.get("name") not in names]


# a symbol paid with life is no mana, and what is left is a cost like any other

def test_the_generic_mana_of_dismember_comes_from_the_land_that_makes_green_alone():
    pick, _why, params = ask("generic-for-dismember")
    assert pick == DISMEMBER and params["mana_plan"] == "p31"                    # Boseiju, not Starting Town


def test_without_that_land_any_source_may_pay():
    def change(_row, board, me):
        asked.drop(board[me], "Boseiju, Who Endures")
    pick, _why, params = ask("generic-for-dismember", change)
    assert pick == DISMEMBER and "mana_plan" not in params                       # blue is left whatever the engine takes


def test_where_blue_is_to_spare_the_payment_stays():
    def change(_row, board, me):
        land(board[me], "x1", "Island", "U")
        land(board[me], "x2", "Island", "U")
    pick, _why, params = ask("generic-for-dismember", change)
    assert pick == DISMEMBER and params.get("mana_plan") != "p31"


def test_a_land_with_another_use_for_its_tap_is_no_better_one():
    def change(_row, board, me):
        next(p for p in board[me]["battlefield"] if p["name"] == "Boseiju, Who Endures")["rules"].append("{T}: Untap target creature.")
    assert ask("generic-for-dismember", change)[2]["mana_plan"] == "p36:0"


@pytest.mark.parametrize("life, cost, left", [(39, "{1}{B/P}{B/P}", "{1}"), (12, "{3}{U/P}", "{3}"), (11, "{1}{B/P}{B/P}", "{1}{B}{B}"), (11, "{1}{G}", "{1}{G}"),
                                              (39, "{U/P}", ""), (11, "{4}{B/P}{B/P}{B/P}{B/P}{B/P}{B/P}", "{4}")])
def test_the_cost_that_our_mana_is_asked_for(monkeypatch, life, cost, left):
    got, plain = [], payment.request

    def seen(ctx, action):
        ctx.view.me.life = life
        got.append(payment.asked_of_mana(ctx, cost))
        return plain(ctx, action)
    monkeypatch.setattr(payment, "request", seen)
    ask("generic-for-dismember")
    assert got[-1] == left


# an instant that finds a card for the next turn

def turn_of(row, who, turn=5, step="END_TURN"):
    """The same board in ``who``'s turn: nothing has been cast since."""
    row.update(turn=turn, step=step, active_player=who)
    for b in row["observation"]["board"]:
        b["is_active"] = b["name"] == who


def test_the_search_for_our_next_turn_keeps_the_mana_of_swan_song():
    pick, _why, _params = ask("call-for-later")
    assert pick == "no"


def test_it_is_cast_at_the_end_of_the_turn_before_ours_and_finds_the_same_card():
    rows = asked.ROWS["call-for-later"]["rows"]
    rows.append(copy.deepcopy(rows[0]))
    turn_of(rows[1], "Kinnan")
    pick, why, _params = ask("call-for-later")
    assert pick == CALL and "before ours" in why
    rows.append(copy.deepcopy(asked.ROWS["call-found"]["rows"][0]))
    turn_of(rows[2], "Kinnan")
    assert ask("call-for-later")[0] == SELVALA


def test_it_does_not_come_at_the_end_of_an_earlier_turn():
    rows = asked.ROWS["call-for-later"]["rows"]
    first = copy.deepcopy(rows[0])
    turn_of(first, "Kinnan", 3, "PRECOMBAT_MAIN")
    first["legal"]["choices"] = [c for c in first["legal"]["choices"] if c["name"] != CALL]
    rows.insert(0, first)
    rows.append(copy.deepcopy(rows[1]))
    turn_of(rows[2], "Hashaton")
    assert ask("call-for-later")[0] != CALL


def test_without_an_answer_in_hand_it_is_cast_at_once():
    assert ask("call-for-later", lambda row, board, me: discard(row, board, me, SONG))[0] == CALL


def test_a_card_that_this_turn_can_cast_is_searched_for_at_once():
    def change(_row, board, me):
        for i in range(3):
            land(board[me], f"x{i}")
    assert ask("call-for-later", change)[0] == CALL


# a rock that gives back its price goes before what its mana helps to cast

def test_the_talisman_goes_before_thrasios_and_pays_for_both():
    pick, why, _params = ask("talisman-first")
    assert pick == TALISMAN and THRASIOS in why


def test_where_the_mana_is_enough_for_both_the_order_stays():
    def change(_row, board, me):
        land(board[me], "x1")
        land(board[me], "x2", "Island", "U")
    assert ask("talisman-first", change)[0] != TALISMAN


def test_not_where_one_spell_a_turn_is_all_we_may_cast():
    def change(_row, board, _me):
        board["Hashaton"]["battlefield"].append({"id": "x1", "name": "Rule of Law", "types": ["Enchantment"], "tapped": False,
                                                 "rules": ["Each player can't cast more than one spell each turn."]})
    assert ask("talisman-first", change)[0] == THRASIOS
