"""Round 9 (tr-r09, goldfish, build tp-b10m0) payment defects, through the shared resource model (M1).

tr-r09-gf24-seen-11 g01-3416, BlueFarm (seat 1):
  * rows 65 and 100: Intuition ({2}{U}) went with no mana_plan; the engine's auto-pay tapped Starting Town for its {C},
    no {U} was left and the cast was rolled back (5 times in the game). The shared payer names Starting Town's
    any-colour line (1 life) for the {U}.
  * row 123: Final Fortune on RogThras's turn, paid with the two Treasures, on a proof that counted two Smothering
    Tithe Treasures from opponent draws that never come before an extra turn: Pact + Oracle was unpayable in it.
"""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from scripts.agent_replay import request_from_row
from tests.test_competitive import deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/r09-bluefarm-3416.json").read_text(encoding="utf-8"))

@pytest.fixture(autouse=True)
def _counted_limits(monkeypatch):
    """Decisions are counted, not timed, as in the rounds: a busy machine must not change the answer."""
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def _decide(key):
    row = ROWS[key]
    cmd, decklist = deck_lines("bluefarm")
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-goldfish.toml"))
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd),
                             decklist=decklist))
    return row, a.decide(request_from_row(row))


def _ids(row, name):
    me = next(b for b in row["observation"]["board"] if b.get("is_you"))
    return {str(p["id"]) for p in me["battlefield"] if p["name"] == name}


@pytest.mark.parametrize("key", ["3416-65", "3416-100"])
def test_intuition_names_starting_towns_colour_line(key):
    row, d = _decide(key)
    assert row["decision"] == {"choice": "p14"}                 # recorded: no plan, the engine's auto-pay
    assert d.params.get("choice") == "p14", d.rationale
    plan = str(d.params.get("mana_plan") or "").split(",")
    town = _ids(row, "Starting Town").pop()
    assert f"{town}:1" in plan and town not in plan, plan       # the any-colour line, never the {C} line
    assert len(plan) == 3, plan


def test_final_fortune_proof_counts_no_tithe_treasures_before_the_extra_turn():
    row, d = _decide("3416-123")
    fortune = next(c["id"] for c in row["legal"]["choices"] if c.get("name") == "Final Fortune")
    assert row["decision"] == {"choice": fortune}
    assert d.params.get("choice") != fortune, d.rationale


# ---- rolled-back Sisay casts in the M1 replays (tr-m1-s5 gf-seen-single) ---------------------------------------------

SISAY_ROWS = json.loads((ROOT / "tests/fixtures/m1-sisay-rollbacks.json").read_text(encoding="utf-8"))


def _sisay(key):
    row = SISAY_ROWS[key]
    cmd, decklist = deck_lines("sisay")
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic-goldfish.toml"))
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd),
                             decklist=decklist))
    return row, a.decide(request_from_row(row))


def test_a_cast_that_needs_the_spirit_guide_names_it():
    """g01-e236 Sisay row 37: Rhystic Study ({2}{U}), Command Tower and Exotic Orchard untapped, Elvish Spirit Guide in
    hand: no plan went, the engine's auto-pay never exiles a guide, and the cast was rolled back."""
    row, d = _sisay("e236-37")
    guide = next(h["id"] for o in row["observation"]["board"] if o.get("is_you") for h in o.get("hand") or []
                 if h["name"] == "Elvish Spirit Guide")
    assert row["decision"] == {"choice": "p37"}
    assert d.params.get("choice") == "p37" and guide in str(d.params.get("mana_plan") or "").split(","), d.params


def test_an_unpayable_dearer_alternative_cost_is_declined_for_the_payable_normal_cost():
    """g02-9672 Sisay row 33: Ragavan's Dash ({1}{R}) was taken as a 'free alternative' over {R} with Mount Doom the
    one red source (Deathrite Shaman had no land to exile): the cast was rolled back."""
    row, d = _sisay("9672-33")
    normal = next(c["index"] for c in row["legal"]["choices"] if "no alternative cost" in c["description"])
    assert str(row["decision"]["choice"]) != str(normal)
    assert str(d.params.get("choice")) == str(normal), d.rationale
