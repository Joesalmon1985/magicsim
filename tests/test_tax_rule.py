"""Opposing draw taxes outside a loop, and Kinnan's Basalt Monolith with the land drop (owner's game 5, 19 Dec 2026).

Rows from play-20261219-145249/20261219-145323-g01-82bd (tests/fixtures/g5-82bd-kinnan-tax.json): Kinnan1 (seat 0)
rows 117 and 192 and Kinnan2 (seat 2) row 161 answered Sisay1's Smothering Tithe 'Pay {2}?' with the generic
'[sequencing] decline costs that hurt us'; Kinnan2 row 163 cast Stonework Packbeast with Basalt Monolith castable.

The rule (coordinator, from the owner's game): pay an opposing tax from untapped sources when what is left still covers
the mana our planned plays need this turn cycle, on any turn and for every deck; the generic advisers do not decide it.
On these three rows the planned plays need the mana (Tezzeret the Seeker for Basalt, the untap of Basalt and a
3-drop, Basalt itself), so the rule declines them, now with that reason at level 3; with more mana it pays.
"""

from __future__ import annotations

import pytest
import copy
import inspect
import json
from pathlib import Path

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import DecisionRequest, LegalSpec

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/g5-82bd-kinnan-tax.json").read_text(encoding="utf-8"))


def _agent(seat: int, cfg: str = "csi-001"):
    info = ROWS["_seats"][str(seat)]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{cfg}.toml"))
    a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="t", seat=seat, name=info["name"], commander=info["commander"],
                             decklist=info["decklist"]))
    return a


def _decide(key: str, row: dict | None = None, cfg: str = "csi-001"):
    row = row or ROWS[key]
    seat = row["seat"]
    names = set(inspect.signature(LegalSpec).parameters)
    legal = LegalSpec(**{k: v for k, v in row["legal"].items() if k in names})
    req = DecisionRequest(game_id="replay", seat=seat, player_name=ROWS["_seats"][str(seat)]["name"], seq=5,
                          action_type=row["decision_type"], message=row["message"], context=row["context"],
                          turn=row["turn"], step=row["step"], active_player=row["active_player"],
                          observation=row["observation"], legal=legal)
    return _agent(seat, cfg).decide(req)


def _me(row):
    return next(p for p in row["observation"]["board"] if p.get("is_you"))


def test_g5_kinnan1_117_tithe_declined_by_the_tax_rule_for_tezzeret():
    """Four untapped (five with the land drop): paying 2 leaves no Tezzeret the Seeker (5), the turn's planned
    step toward Basalt Monolith (recorded next decisions: Scalding Tarn, Tezzeret)."""
    d = _decide("Kinnan1-117")
    assert d.params == {"choice": "no"}, d.rationale
    assert "[csi] tax:" in d.rationale and "Tezzeret the Seeker" in d.rationale, d.rationale


def test_g5_kinnan2_161_tithe_declined_for_basalt_monolith():
    d = _decide("Kinnan2-161")
    assert d.params == {"choice": "no"}, d.rationale
    assert "[csi] tax:" in d.rationale and "Basalt Monolith" in d.rationale, d.rationale


def test_the_tax_is_paid_when_the_mana_left_covers_the_planned_plays():
    """Row 161 with three more untapped lands: 5 now, 6 with the land drop, Basalt (3) still castable after the
    tax: paid. The Tithe is under Mana Vault's trigger in the observation (top first): the tax reads the top."""
    row = copy.deepcopy(ROWS["Kinnan2-161"])
    me = _me(row)
    for i, name in enumerate(("Forest", "Island", "Forest")):
        me["battlefield"].append({"name": name, "id": f"x{i}", "tapped": False, "types": ["Land"]})
    d = _decide("Kinnan2-161", row)
    assert d.params == {"choice": "yes"}, d.rationale
    assert "untapped sources" in d.rationale, d.rationale


def test_on_an_opponents_turn_only_held_instants_are_kept():
    """Row 117 on Sisay1's turn: Kinnan1's hand holds no instant that costs mana, so the tax is paid."""
    row = copy.deepcopy(ROWS["Kinnan1-117"])
    row["active_player"] = "Sisay1"
    for p in row["observation"]["board"]:
        p["is_active"] = p.get("name") == "Sisay1"
    d = _decide("Kinnan1-117", row)
    assert d.params == {"choice": "yes"}, d.rationale


@pytest.mark.fallback_loop
def test_g5_kinnan2_163_basalt_with_the_land_drop_before_packbeast():
    """Breeding Pool and City of Brass untapped, Scalding Tarn and Elvish Spirit Guide in hand: Basalt Monolith is
    castable (the engine offered it). Recorded: Stonework Packbeast by the ramp adviser. Now kinnan_dev plays the land
    first, then Basalt."""
    row = ROWS["Kinnan2-163"]
    d = _decide("Kinnan2-163")
    pick = next(c.get("name") for c in row["legal"]["choices"] if c.get("id") == d.params.get("choice"))
    from commander_lab.agents.csi import parts
    if parts.on("sources"):                 # the Guide's {G} makes it a win this turn, which is worth the card; the tapped land costs that win nothing
        assert pick == "Hedge Maze" and "verified win (kinnan_basalt_thrasios)" in d.rationale, d.rationale
    else:
        assert pick == "Scalding Tarn" and "before cast Basalt Monolith" in d.rationale, d.rationale
