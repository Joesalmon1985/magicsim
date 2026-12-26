"""The rank of a plan is data, and a set-up gives way to an answer the game needs, a win never (csi/plan.py, switch plan_rank)."""
from __future__ import annotations

import copy
import json
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import coordinator, parts, plan
from commander_lab.agents.csi.coordinator import WIN, WinPlan
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.csi.win_search import Route, Step
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import ROOT

ROW = json.loads((ROOT / "tests/fixtures/plan-rank.json").read_text(encoding="utf-8"))["setup"]        # tr-r22 ia-fresh-16 Kinnan, turn 5
NAMES = {str(c.get("id")): c.get("name") for c in ROW["legal"]["choices"]}


@pytest.fixture
def switched(monkeypatch):
    monkeypatch.setitem(parts.ON, "plan_rank", True)


def pilot(goldfish=False):
    p = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/csi-001{'-goldfish' if goldfish else ''}.toml"))
    p.csi_params.decision_ms = 0
    cmd, deck = deck_lines("kinnan")
    p.on_game_start(SeatInfo(game_id="t", seat=0, name="Kinnan", commander=" + ".join(cmd), decklist=deck, opponents=ROW["opponents"]))
    return p


def ask(p, change=lambda row: None):
    row = copy.deepcopy(ROW)
    change(row)
    q = _replay(row)
    q.player_name = "Kinnan"
    p.on_prompt(q)
    d = p.decide(q)
    return NAMES.get(str(d.params["choice"]), "pass"), d


def without_choice(name):
    def change(row):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != name]
    return change


def without_permanents(*names):
    def change(row):
        for b in row["observation"]["board"]:
            if not b.get("is_you"):
                b["battlefield"] = [c for c in b["battlefield"] if c["name"] not in names]
    return change


def test_off_the_set_up_holds_the_turn(monkeypatch):
    monkeypatch.setitem(parts.ON, "plan_rank", False)
    got, d = ask(pilot())
    assert got != "Gilded Drake" and "set-up" in d.rationale


def test_the_set_up_gives_way_to_the_answer_and_stays(switched):
    p = pilot()
    got, d = ask(p)
    assert got == "Gilded Drake"
    held = p.memory.__dict__[WIN]
    assert held.rank == plan.SETUP and held.gave_way == 1 and held.act is None
    assert "gives way" in json.loads(d.plan)["committed_win"]["event"]


@pytest.mark.parametrize("change", [
    without_choice("Gilded Drake"),                                                             # the answer is missing
    without_permanents("Marvin, Murderous Mimic", "Ioreth of the Healing House", "Selvala, Heart of the Wilds")])   # a weaker threat
def test_without_an_answer_or_a_threat_the_set_up_goes_on(switched, change):
    p = pilot()
    got, d = ask(p, change)
    assert got != "Gilded Drake" and "set-up" in d.rationale
    assert p.memory.__dict__[WIN].gave_way == 0


def test_a_win_never_gives_way(switched, monkeypatch):
    def step(player, ctx, kind):
        c = next(c for c in ctx.choices if c.get("name") == "Spellskite")
        return {"choice": str(c["id"])}, "committed win: cast it", {"rank": plan.WIN}
    monkeypatch.setattr(coordinator, "win_step", step)
    monkeypatch.setattr(CsiPlayer, "_answer_first", lambda *a: pytest.fail("a win is not asked"))
    assert ask(pilot())[0] == "Spellskite"


def test_a_goldfish_answers_nothing(switched):
    assert ask(pilot(goldfish=True))[0] != "Gilded Drake"


# ---- the record ---------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("route, rank, word", [
    (Route([], 0, "a set-up: more mana and looks", 0), plan.SETUP, "committed set-up"),
    (Route([], 0, "a look, not a win", 0), plan.SETUP, "committed set-up"),
    (Route([], 0, "", 0), plan.WIN, "committed win"),
    (Route([], 0, "whatever it is called", 0, rank=plan.SETUP), plan.SETUP, "committed set-up")])
def test_the_rank_is_data(route, rank, word):
    p = WinPlan(3, route)
    assert (p.rank, p.word) == (rank, word)


def test_a_searched_plan_as_the_common_record():
    p = WinPlan(3, Route([Step("cast", "Basalt Monolith", cost="{3}"), Step("cast", "Transmute Artifact", picks=("Mox Opal", ""), give="Sol Ring")], 0, "a set-up", 0))
    got = plan.of_win_plan(p)
    assert (got.owner, got.rank, got.turn) == ("coordinator", plan.SETUP, 3)
    assert [(s.action, s.card, s.needs, s.target, s.extra_costs) for s in got.steps] == [
        ("cast", "Basalt Monolith", "{3}", (), ()), ("cast", "Transmute Artifact", "", ("Mox Opal",), ("Sol Ring",))]
    assert got.unknown()["expect"] == 2 and got.unknown()["needs"] == 1         # what the planner does not say is counted, not invented


def test_a_turn_plan_as_the_common_record():
    from tests.test_wins_in_hand import _asked
    a, _name, _d = _asked("01:224", storm=0)
    got = plan.of_turn_plan(a.turn_plan)
    assert got.rank == plan.WIN and len(got.steps) == len(a.turn_plan.steps) - a.turn_plan.idx
    assert all(s.card and s.action and s.expect for s in got.steps) and got.record()["rank"] == "win"


@pytest.mark.parametrize("kind, then, rank", [("win", "", plan.WIN), ("setup", "", plan.SETUP), ("dig", "", plan.SETUP), ("none", "", plan.DEVELOP)])
def test_rogthras_plan_as_the_common_record(kind, then, rank):
    p = NS(kind=kind, then=then, line="thrasios", finisher="oracle", reason="r")
    step = NS(kind="activate", choice={"id": "p1", "name": "Thrasios, Triton Hero"}, payment=None, text="dig", targets=(), names=(), x=0, ability="", give="")
    got = plan.of_rogthras(p, step, 4)
    assert (got.rank, got.turn, got.steps[0].card) == (rank, 4, "Thrasios, Triton Hero")
