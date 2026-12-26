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


def paid(key, monkeypatch, change=None):
    """(the card or answer chosen, the names of the sources its payment taps): None where the engine is left to pay as it likes."""
    from commander_lab.agents.csi.player import CsiPlayer
    got, plain = [], CsiPlayer.decide

    def decide(self, req):
        d = plain(self, req)
        me = next(b for b in req.observation["board"] if b.get("is_you"))
        names = {str(p["id"]): p["name"] for p in me["battlefield"]}
        plan = d.params.get("mana_plan")
        got.append([names.get(e.split(":")[0], e) for e in plan.split(",")] if plan else None)
        return d
    monkeypatch.setattr(CsiPlayer, "decide", decide)
    pick = ask(key, change)[0]
    return pick, got[-1]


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
            me["battlefield"] += [dict(next(p for p in me["battlefield"] if p["name"] == "Forest"), id=f"more{i}", name="Island", rules=["({T}: Add {U}.)"],
                                       tapped=False) for i in range(2)]
    assert ask("tax in a set-up", rich)[0] == "yes"         # beside Kinnan's {2}{G}{U}


# -- what the mana is taken from ---------------------------------------------------------------------------------------------------
def test_a_treasure_stays_where_a_rock_that_untaps_pays(monkeypatch):
    pick, plan = paid("flashback beside a rock", monkeypatch)          # F-273: the engine was left to pay for the flashback, and took the Treasure
    assert pick == "Strike It Rich" and sorted(plan) == ["Arcane Signet", "Badlands", "Volcanic Island"]

    def no_rock(row, me):
        next(p for p in me["battlefield"] if p["name"] == "Arcane Signet")["tapped"] = True
    pick, plan = paid("flashback beside a rock", monkeypatch, no_rock)
    assert pick != "Strike It Rich" or plan is None or "Treasure Token" in plan         # nothing else pays: it may go


# -- what comes first --------------------------------------------------------------------------------------------------------------
def test_the_land_is_played_before_the_wheel_that_discards_it():
    pick, why = ask("wheel before the land")                # F-250: Windfall with Steam Vents and Phyrexian Tower in hand
    assert pick in ("Phyrexian Tower", "Steam Vents") and "takes the hand away" in why

    def dropped(row, me):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("action") != "land"]
    assert ask("wheel before the land", dropped)[0] == "Windfall"       # the turn's land is played: the wheel is as good as before
