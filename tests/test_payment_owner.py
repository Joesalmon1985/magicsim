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
