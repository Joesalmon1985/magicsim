"""An attack is judged as it will be declared: which creatures, at which player, against that player's untapped blockers (engine_guard.sent). Rows of
round 24 asked again as they were recorded, the same cause with other creatures and by other paths, and beside each a board where the attack stands."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning
from tests.test_r23_shared import card, seat

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-interact.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


def sent(key, change=None, last=None):
    """(what the last row is answered with, why): the attackers of a declaration, or the player attacked."""
    got = {}

    def note(row, me):
        got["row"] = row
        if change:
            change(row, me)
    from commander_lab.agents.csi.player import CsiPlayer
    plain, said = CsiPlayer.decide, []

    def watch(self, req):
        d = plain(self, req)
        said.append(d)
        return d
    CsiPlayer.decide = watch
    try:
        name, why = planning.ask(key, note)
    finally:
        CsiPlayer.decide = plain
    p = said[-1].params
    return (str(p["attackers"]) if p.get("attackers") else name), why


def without_creatures(row, *names):
    for n in names:
        p = seat(row, n)
        p["battlefield"] = [c for c in p["battlefield"] if "Creature" not in (c.get("types") or [])]


# ---- what is left of an attack, and who only dies in it -------------------------------------------------------------------------------------

def test_rograkh_stays_home_when_the_guard_took_the_rest_of_the_attack():
    """tr-r24 ia-seen-02 row 153: 'the attack without Thrasios' sent Rograkh, 0/1, alone into two untapped creatures."""
    assert sent("Rograkh is left of the attack")[0] == "no"


def test_a_creature_without_power_stays_home_from_any_attack():
    """tr-r24 gf-fresh-09 row 51, the goldfish pilot."""
    assert sent("Rograkh into Selvala")[0] == "no"


def test_so_does_another_creature_without_power_beside_one_that_hits():
    def hierarch(row, me):
        for c in (*me["battlefield"], *row["legal"]["choices"]):
            if c["name"].startswith("Rograkh"):
                c.update(name="Noble Hierarch", power="0", toughness="1", **({"rules": ["{T}: Add {G}, {W}, or {U}."], "is_commander": False} if "tapped" in c else {}))
        without_creatures(row, "Hashaton")
    got, why = sent("Rograkh is left of the attack", hierarch)
    assert got == "p8", (got, why)                               # Thrasios alone, at the player without a creature


def test_a_creature_without_power_goes_for_what_its_attack_triggers():
    from commander_lab.agents.csi import engine_guard
    from types import SimpleNamespace
    p = SimpleNamespace(rules=["Whenever {this} attacks, create a Treasure token."], card=None)
    q = SimpleNamespace(rules=["Whenever a creature you control attacks, you gain 1 life."], card=None)
    r = SimpleNamespace(rules=["First strike"], card=None)
    table = lambda *own: SimpleNamespace(view=SimpleNamespace(me=SimpleNamespace(battlefield=list(own))))
    assert engine_guard._brings(table(p), p) and engine_guard._brings(table(q, r), r) and not engine_guard._brings(table(p, r), r)


# ---- an engine piece, in every mode ---------------------------------------------------------------------------------------------------------

def test_kinnan_does_not_attack_into_two_blockers_that_kill_her():
    """tr-r24 gf-fresh-07 row 34: the goldfish pilot had the guard switched off for Kinnan. She goes at the player whose blocker cannot kill her."""
    got, why = sent("Kinnan into two blockers")
    assert got == "p8" and "attack Hashaton" in why, (got, why)


def test_kinnan_stays_home_when_every_player_can_kill_her():
    def bigger(row, _me):
        for c in seat(row, "Hashaton")["battlefield"]:
            if c["name"].startswith("Hashaton"):
                c["power"] = "3"
        for c in seat(row, "Sisay")["battlefield"]:
            if c["name"].startswith("Spider-Woman"):
                c["power"] = "3"
    got, why = sent("Kinnan into two blockers", bigger)
    assert got == "no" and "stays home" in why, (got, why)


def test_kinnan_attacks_a_player_whose_creatures_are_tapped():
    def tapped(row, _me):
        for c in seat(row, "BlueFarm")["battlefield"]:
            c["tapped"] = True
    got, why = sent("Kinnan into two blockers", tapped)
    assert got == "p8" and "attack BlueFarm" in why, (got, why)


# ---- at which player ------------------------------------------------------------------------------------------------------------------------

def test_an_attack_is_not_planned_at_a_player_with_protection_from_everything():
    """tr-r24 ia-fresh-19 rows 129-130: 'attack RogSi with 2', The One Ring turned it to Kinnan, whose Enduring Vitality ate our Kinnan."""
    assert sent("an attack at The One Ring")[0] == "RogThras"
    ROWS["to the declaration"] = {**ROWS["an attack at The One Ring"], "rows": ROWS["an attack at The One Ring"]["rows"][:2]}
    got, why = sent("to the declaration")
    assert got == "p10" and "RogSi is protected" in why, (got, why)


def test_without_the_ring_the_attack_goes_where_it_was_planned():
    def no_ring(row, _me):
        p = seat(row, "RogSi")
        p["battlefield"] = [c for c in p.get("battlefield") or [] if c["name"] != "The One Ring"]
    assert sent("an attack at The One Ring", no_ring)[0] == "RogSi"


def test_with_every_open_player_able_to_kill_them_nobody_attacks():
    def walls(row, _me):
        for n in ("Kinnan", "RogThras"):
            p = seat(row, n)
            p.setdefault("battlefield", []).extend(card("Consecrated Sphinx", id=f"x{n}{i}", power="9", toughness="9", tapped=False) for i in range(2))
    ROWS["to the declaration"] = {**ROWS["an attack at The One Ring"], "rows": ROWS["an attack at The One Ring"]["rows"][:2]}
    assert sent("to the declaration", walls)[0] == "no"
