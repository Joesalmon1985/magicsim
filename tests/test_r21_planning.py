"""Turns of round 20 that a pilot planned badly, asked again as they were recorded: lands, mana, tutors, searches for a win."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import win_loops
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-planning.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None):
    """(the card or answer chosen at the case's last row, why). ``change`` edits each row, given our own part of the board too."""
    case = copy.deepcopy(ROWS[key])
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    row = case["rows"][0]
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    for row in case["rows"]:
        if change:
            change(row, next(q for q in row["observation"]["board"] if q.get("is_you")))
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    pick = str(d.params.get("choice"))
    return next((c["name"] for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick), d.rationale or ""


def plans(monkeypatch):
    """The win searches' plans, as they are found."""
    got, plain = [], win_loops.solve

    def watch(pos, *a, **k):
        out = plain(pos, *a, **k)
        got.append(out)
        return out
    monkeypatch.setattr(win_loops, "solve", watch)
    return got


def test_a_land_card_in_a_graveyard_pays_deathrite_shaman_once(monkeypatch):
    got = plans(monkeypatch)
    ask("one land card")
    assert got[-1] is not None and sum(a.kind == "grave" for a in got[-1].acts) <= 1       # F-172


def test_with_a_second_land_card_the_untapped_shaman_pays_again():
    pos = []
    plain = win_loops.solve

    def keep(p, *a, **k):
        pos.append(p.copy())
        return plain(p, *a, **k)
    win_loops.solve = keep
    try:
        ask("one land card")
    finally:
        win_loops.solve = plain
    for lands in (1, 2):
        p = pos[-1].copy()
        p.graves = ("Verdant Catacombs",) * lands
        s = win_loops.Sim(p)
        shaman = s.b.grave[0]
        s.sick.clear()
        for n in range(1, 3):
            src = next((x for x in s.ones() if x.group == shaman), None)
            assert (src is not None) == (n <= lands)
            if src is not None:
                s.one(src, "G")
                s.tapped.discard(shaman)


def test_ioreth_then_marvin_wins_from_one_fetch(monkeypatch):
    """F-173: Shang-Chi's two green pay {G} of Sisay's search and Selvala, the lands the rest."""
    got = plans(monkeypatch)
    name, why = ask("Ioreth")
    assert name == "Shang-Chi, Master of Kung Fu" and "win" in why
    acts = [a for a in got[-1].acts]
    assert any("Ioreth of the Healing House" in a.picks for a in acts)
    assert not any(a.kind == "loyalty" for a in acts)           # Tyvar was used this turn: the engine offers it no more
