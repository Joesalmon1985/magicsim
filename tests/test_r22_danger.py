"""What round 22's games showed about reading the opponents' danger and answering at the last moment."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-danger.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def player(row, name):
    return next(b for b in row["observation"]["board"] if b["name"] == name)


def test_the_card_after_which_we_cannot_lose_is_cast_when_we_would():
    pick, why = ask("squirrels through")                                           # F-260: ia-seen-05 s2 row 177, 27 squirrels past our block
    assert pick == "Angel's Grace" and "27 damage comes through against 27 life" in why

    def higher(row, me):
        me["life"] = 28
    assert ask("squirrels through", higher)[0] == "no"                             # we live: it is kept for the moment we would not

    def before_blocks(row, me):
        row["step"] = row["observation"]["step"] = "DECLARE_ATTACKERS"
    assert ask("squirrels through", before_blocks)[0] == "no"                      # blocks are still to come

    def empty(row, me):
        player(row, "BlueFarm")["library_size"] = 1
    pick, why = ask("oracle alone", empty)                                         # ia-seen-03 s0 row 190, had the Consultation resolved
    assert pick == "Angel's Grace" and "wins the game for BlueFarm" in why
    assert ask("oracle alone")[0] == "no"                                          # 28 cards left: the trigger does nothing


def lands(row, me, tapped):
    for p in me["battlefield"]:
        p["tapped"] = tapped


def test_what_gets_us_through_their_next_attack_is_paid_for_before_a_win_after_it():
    pick, why = ask("lethal next turn")                                            # F-176: ia-fresh-02 s1 row 278, Grim Tutor "for a win next turn"
    assert pick == "Hashaton, Scarab's Fist" and "Deadly Rollick costs nothing" in why

    def alone(row, me):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if not c["name"].startswith("Hashaton")]
    assert ask("lethal next turn", alone)[0] == "no"                               # four lands, and Deadly Rollick needs them all

    def smaller(row, me):
        for p in player(row, "RogSi")["battlefield"]:
            if p["name"] == "Orc Army Token":
                p["power"] = p["toughness"] = "10"
    assert ask("lethal next turn", smaller)[0] == "Grim Tutor"                     # we live through 18 damage: the win comes first

    def second(row, me):
        # with two such creatures the loss of one keeps nobody alive: the mana is as well spent
        army = next(p for p in player(row, "RogSi")["battlefield"] if p["name"] == "Orc Army Token")
        player(row, "RogSi")["battlefield"].append({**army, "id": "p9999", "name": "Consecrated Sphinx"})
    assert ask("lethal next turn", second)[0] == "Grim Tutor"


def test_the_discard_leaves_what_gets_us_through_the_attack():
    assert ask("two cards too many")[0] == "Deadly Rollick"                        # row 286: one land up, it could not be cast in time
    assert ask("two cards too many", lambda row, me: lands(row, me, False))[0] != "Deadly Rollick"

    def weak(row, me):
        lands(row, me, False)
        for p in player(row, "RogSi")["battlefield"]:
            if p["name"] == "Orc Army Token":
                p["power"] = p["toughness"] = "5"
    assert ask("two cards too many", weak)[0] == "Deadly Rollick"
