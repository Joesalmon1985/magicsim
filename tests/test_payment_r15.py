"""Payments of round 15's interactive games that wasted a source, gave it the wrong colour or paid what was free
(tests/fixtures/payment-r15-rows.json)."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import payment
from tests.test_pay_legal_mana import _agent, _decide, _me
from tests.test_r21_develop import _end_step_before_ours

ROWS = json.loads((Path(__file__).parent / "fixtures" / "payment-r15-rows.json").read_text(encoding="utf-8"))


def _asks(key, change=None, agent=None):
    row = copy.deepcopy(ROWS[key])
    if change:
        change(row)
    return _decide(agent or _agent(row), row).params


def test_the_colour_of_a_source_that_was_not_asked_goes_to_no_other():
    """Chrome Mox (white or blue) pays {U} unasked: Starting Town and the Treasure make the red and the black that are left."""
    a = _agent(ROWS["search-80"])
    assert _asks("search-80", agent=a)["mana_plan"] == ROWS["search-80"]["decision"]["mana_plan"]
    said = [_asks(k, agent=a)["choice"] for k in ("search-81", "search-82")]
    assert sorted(ROWS["search-81"]["legal"]["choices"][int(i)]["description"] for i in said) == ["Black", "Red"]


def _ctx(up):
    return NS(view=NS(me=NS(battlefield=[NS(id=i, tapped=i not in up) for i in ("mox", "town", "jar")])))


@pytest.mark.parametrize("up,mem,want,left", [
    (("town", "jar"), {"colours": ["U", "B", "R"], "askers": ["mox", "town", "jar"]}, "U", ["B", "R"]),      # near miss: the Mox itself asks
    (("jar",), {"colours": ["U", "B", "R"], "askers": ["mox", "town", "jar"]}, "B", ["R"]),
    ((), {"colours": ["U", "B", "R"], "askers": ["mox", "town", "jar"]}, "R", []),
    ((), {"colours": ["U", "B"], "askers": []}, "U", ["B"]),                                                 # whose they are is not known: in order
])
def test_whose_colour_is_asked_for(up, mem, want, left):
    assert payment.next_colour(_ctx(up), mem) == want and mem["colours"] == left and len(mem["askers"]) in (0, len(left))


def test_a_free_spell_is_not_paid_for():
    """Deflecting Swat with our commander in play took {2}{R} from the loop's own Gaea's Cradle."""
    assert _asks("swat")["choice"] == "0"

    def lavinia(row):
        them = next(p for p in row["observation"]["board"] if not p.get("is_you"))
        them["battlefield"].append({"name": "Lavinia, Azorius Renegade", "id": "p999", "tapped": False, "power": 2, "toughness": 2, "rules": [
            "Whenever an opponent casts a spell, if no mana was spent to cast it, counter that spell."]})
    assert _asks("swat", lavinia)["choice"] == "1"                      # near miss: there a free spell is countered


def test_one_coloured_mana_names_the_source_that_makes_it():
    """{B}: Fellwar Stone alone, where Chrome Mox (blue) and Tundra were tapped before it."""
    fellwar = next(p["id"] for p in _me(ROWS["vampiric"])["battlefield"] if p["name"] == "Fellwar Stone")

    def last(row):                                  # the recorded prompt is our main phase, where Vampiric Tutor waits for this step (F-115)
        _end_step_before_ours(row, _me(row))
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] == "Vampiric Tutor"]
    assert _asks("vampiric", last) == {"choice": "p45", "mana_plan": fellwar}

    def only(row):
        last(row)
        _me(row)["battlefield"] = [p for p in _me(row)["battlefield"] if p["name"] not in ("Chrome Mox", "Tundra")]
    got = _asks("vampiric", only)
    assert got["choice"] != "p45" or "mana_plan" not in got             # near miss: whatever is tapped pays it


def test_a_commander_only_barred_mana_could_pay_is_not_cast():
    """Kraum's {3}{U}{R} from Mana Vault, Volcanic Island and a Cavern of Souls that names Cleric: undone, and the turn was over."""
    assert _asks("kraum")["choice"] != "p5"

    def island(row):
        _me(row)["battlefield"].append({"name": "Island", "id": "p997", "tapped": False, "rules": ["{T}: Add {U}."]})
    assert _asks("kraum", island)["choice"] == "p5"
