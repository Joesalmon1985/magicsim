"""What round tr-v9's games showed about floating mana that is bound to a use, and about engines and plans that were dropped."""
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import held_mana, tax_ways
from commander_lab.agents.csi.win_loops import LoopAct
from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-batch-f.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


# -- a tax while a win is under way ------------------------------------------------------------------------------------------------
def test_a_tax_is_not_paid_with_what_the_win_under_way_taps_next():
    pick, why = ask("tax beside an engine")                                 # ia-fresh-13 s1 row 249: "nothing of ours can use that mana"
    assert pick == "no" and "Selvala" in why


def test_the_plan_of_an_engine_says_what_a_tax_may_take(monkeypatch):
    from commander_lab.agents.csi import resources
    acts = [LoopAct("tap", "p1", "Selvala, Heart of the Wilds", ["G"], split={"W": 1, "U": 1}), LoopAct("search", "p2", "Sisay", ["W", "U"])]
    ctx = NS(req=NS(observation={"board": [{"is_you": True, "mana_pool": {"G": 2}}]}), view=NS(turn=1, step="M", me=NS(name="us")), memory=NS())
    monkeypatch.setattr(resources, "read", lambda *a, **k: [])
    assert tax_ways.beside_engine(ctx, 1, acts)[0]                          # one {G} feeds Selvala, the other is spare
    ctx.req.observation["board"][0]["mana_pool"] = {"G": 1}
    assert not tax_ways.beside_engine(ctx, 1, acts)[0]
    ctx.req.observation["board"][0]["mana_pool"] = {"G": 1, "C": 1}
    assert not tax_ways.beside_engine(ctx, 1, acts)[0]                      # the engine could take the green one


# -- mana that pays for some things only ---------------------------------------------------------------------------------------------
SHANG = {"id": "s", "name": "Shang-Chi, Master of Kung Fu", "power": "2", "rules": ["{T}: Add two mana of any one color. Spend this mana only to activate abilities of creature sources."]}
SISAY = {"id": "w", "name": "Sisay, Weatherlight Captain", "power": "2", "rules": ["{W}{U}{B}{R}{G}: Search your library for a legendary permanent card."]}
CAVERN = {"id": "c", "name": "Cavern of Souls", "rules": ["{T}: Add {C}.", "Chosen type: Human", "{T}: Add one mana of any color. Spend this mana only to cast a creature spell of the chosen type, and that spell can't be countered."]}
TUNDRA = {"id": "t", "name": "Tundra", "rules": ["{T}: Add {W}.", "{T}: Add {U}."]}


class Seat:
    def __init__(self, *board):
        self.memory, self.board = NS(), board

    def see(self, pool, tapped="", stack=(), kind="GAME_SELECT"):
        board = [dict(x, tapped=x["id"] in tapped) for x in self.board]
        self.req = NS(turn=3, step="MAIN", action_type=kind, observation={"board": [{"is_you": True, "name": "us", "battlefield": board, "mana_pool": pool}], "stack": list(stack)})
        self.view = NS(turn=3, step="MAIN", me=NS(name="us"))
        held_mana.note(self.memory, self.req, planning.CAT)
        return dict(held_mana.free(self))


def test_the_mana_of_a_bound_source_is_known_from_the_source():
    s = Seat(SHANG, SISAY, TUNDRA)
    assert s.see({}) == {}
    assert s.see({}, "s", kind="GAME_CHOOSE_CHOICE") == {}                  # its colour is asked, nothing floats yet
    assert s.see({"W": 2}, "s") == {}
    assert s.see({"W": 3}, "st") == {"W": 1}                                # Tundra's is free
    assert s.see({"W": 2}, "st", [{"name": "Sol Ring", "owner": "us"}]) == {}                      # a spell took the free one
    assert s.see({}, "st", [{"name": "Sisay, Weatherlight Captain", "owner": "us", "ability_text": "Search"}]) == {}


def test_a_creatures_ability_is_paid_with_the_bound_mana_first():
    s = Seat(SHANG, SISAY, TUNDRA)
    s.see({})
    s.see({"W": 3}, "st")
    assert s.see({"W": 1}, "st", [{"name": "Sisay, Weatherlight Captain", "owner": "us", "ability_text": "Search"}]) == {"W": 1}


def test_a_caverns_mana_pays_its_creature_spell_and_no_tax():
    from commander_lab.agents.csi import payment
    s = Seat(CAVERN, TUNDRA)
    s.see({})
    assert s.see({"C": 1}, "c") == {"C": 1}                                 # its first ability is like any land's
    s = Seat(CAVERN, TUNDRA)
    s.see({})
    assert s.see({"U": 1}, "c") == {}
    human, other = {"types": ["Creature"], "subtypes": ["Human"]}, {"types": ["Creature"], "subtypes": ["Elf"]}
    assert payment.spell_pool(s, human) == Counter("U") and not payment.spell_pool(s, other)
