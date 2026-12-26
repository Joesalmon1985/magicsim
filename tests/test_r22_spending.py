"""What round 22's games showed about spending a turn's mana: what it is paid with, what it is for, and what is left unspent."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import kinnan_dev
from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-spending.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


# -- Kinnan's set-up turn: what he pays for once he is in play ------------------------------------------------------------------
def test_a_commander_cast_again_is_still_our_commander():
    pick, why = ask("ring under kinnan")                    # ia-seen-09 s2 row 263: his second cast, and no set-up was searched for
    assert pick.startswith("mana:") and "for cast The One Ring" in why

    def a_copy(row, me):
        next(p for p in me["battlefield"] if p["name"].startswith("Kinnan")).update(copy=True, rules=[])
    assert ask("ring under kinnan", a_copy)[0] == "Nature's Rhythm"         # another creature that copies him is no commander: as before


@pytest.mark.parametrize("key, card", [("mirrormade after kinnan", "Mirrormade"), ("talisman after kinnan", "Talisman of Curiosity")])
def test_a_set_up_goes_on_after_kinnan_with_the_mana_he_adds(key, card):
    pick, why = ask(key)                                    # ia-fresh-17 s2 row 66, ia-seen-12 s0 row 101: the engine offers neither card
    assert pick.startswith("mana:") and f"for cast {card}" in why


def test_an_answer_in_hand_that_needs_the_mana_ends_the_set_up(monkeypatch):
    seen, plain = [], kinnan_dev.setup_route
    monkeypatch.setattr(kinnan_dev, "setup_route", lambda pos: seen.append(pos.copy()) or plain(pos))
    ask("mirrormade after kinnan")
    pos = seen[-1]
    assert pos.going and not pos.answer and plain(pos) is not None
    pos.answer = ("Swan Song", "{U}")
    assert plain(pos) is None


def test_no_tax_is_paid_with_the_mana_of_the_next_step():
    assert ask("tax in a set-up")[0] == "no"                # ia-seen-08 s1 row 71: Rhystic Study's {1}, and Kinnan could not be cast

    def rich(row, me):
        if row["message"].startswith("Pay"):
            me["battlefield"] += [dict(next(p for p in me["battlefield"] if p["name"] == "Forest"), id=f"more{i}", name=n, rules=[f"({{T}}: Add {{{c}}}.)"],
                                       tapped=False) for i, (n, c) in enumerate(more)]
    more = [("Island", "U"), ("Island", "U")]
    pick, why = ask("tax in a set-up", rich)                # enough beside Kinnan's {2}{G}{U}, but the engine may tap the only Forest
    assert pick == "no" and "can tap Forest" in why
    more.append(("Forest", "G"))
    assert ask("tax in a set-up", rich)[0] == "yes"


# -- what comes first --------------------------------------------------------------------------------------------------------------
def test_the_land_is_played_before_the_wheel_that_discards_it():
    def full(row, me):                                      # seven cards in each other hand, no answer in ours: the wheel brings nobody more than us
        me["hand"] = [h for h in me["hand"] if h["name"] != "Deadly Rollick"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Deadly Rollick"]
        for q in row["observation"]["board"]:
            if not q.get("is_you"):
                q["hand_size"] = 7
    pick, why = ask("wheel before the land", full)          # F-250: Windfall with Steam Vents and Phyrexian Tower in hand
    assert pick in ("Phyrexian Tower", "Steam Vents") and "takes the hand away" in why
    assert ask("wheel before the land")[0] in ("Phyrexian Tower", "Steam Vents")       # as recorded the wheel itself waits now (F-077), and the land comes anyway

    def dropped(row, me):
        full(row, me)
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("action") != "land"]
    assert ask("wheel before the land", dropped)[0] == "Windfall"       # the turn's land is played: the wheel is as good as before
