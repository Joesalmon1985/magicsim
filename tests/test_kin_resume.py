"""A search inside a committed win takes the plan's card although an answer of ours was cast above it (tr-r15b ia-seen-01, Sisay rows
103-115: Pact of Negation saved Demonic Tutor, and the search took Abrupt Decay for the plan's Bloom Tender)."""
from __future__ import annotations

import json
from collections import Counter
from types import SimpleNamespace

from commander_lab.agents.csi import coordinator as C
from commander_lab.agents.csi import win_exec as E
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import ROOT

ROWS = json.loads((ROOT / "tests/fixtures/kin-resume.json").read_text(encoding="utf-8"))
TUTOR = {"owner": "Me", "name": "Demonic Tutor"}


def test_the_recorded_search_takes_the_plans_card():
    rows = ROWS["tutor"]
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, dl = deck_lines("sisay")
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="Sisay", commander=" + ".join(cmd), decklist=dl))
    said = []
    for r in rows:
        q = _replay(r)
        q.player_name = "Sisay"
        said.append(ag.decide(q))
    names = {str(c.get("id")): c.get("name") for c in rows[-1]["legal"]["choices"]}
    assert "protect our win: Pact of Negation" in said[5].rationale               # the answer above the tutor is still ours to give
    assert names[said[-1].params["choice"]] == "Bloom Tender" and "committed win" in said[-1].rationale


def resumed(stack, hand_then=("Demonic Tutor", "Emiel the Blessed", "Pact of Negation"), hand_now=("Emiel the Blessed",)):
    plan = C.WinPlan(3, W.Route([W.Step("cast", "Demonic Tutor", picks=("Bloom Tender",)), W.Step("cast", "Bloom Tender"), W.Step("cast", "Emiel the Blessed")]))
    plan.act, plan.hand = E.Act({}, "cast", plan.route.steps[0]), Counter(hand_then)
    memory = SimpleNamespace(**{C.WIN: plan})
    C.win_answer_sent(memory, {"choice": "p1"})
    assert plan.act is None
    ctx = SimpleNamespace(memory=memory, view=SimpleNamespace(stack=stack, me=SimpleNamespace(name="Me"), hand=[SimpleNamespace(name=n) for n in hand_now]))
    C._resume(ctx, plan)
    return plan.act is not None


def test_only_the_plans_own_spell_on_top_is_the_plans():
    assert resumed([TUTOR])
    assert not resumed([TUTOR, {"owner": "Me", "name": "Pact of Negation"}])       # the answer's own prompts
    assert not resumed([{"owner": "Foe", "name": "Demonic Tutor"}])
    assert not resumed([])


def test_not_when_the_answer_used_up_a_card_of_the_plan():
    assert not resumed([TUTOR], hand_now=())                                      # Emiel was exiled for the answer


def test_a_pass_keeps_the_step():
    plan = C.WinPlan(3, W.Route([W.Step("cast", "Demonic Tutor")]))
    plan.act = E.Act({}, "cast", plan.route.steps[0])
    C.win_answer_sent(SimpleNamespace(**{C.WIN: plan}), {"choice": "no"})
    assert plan.act is not None and plan.waiting is None


def test_the_step_survives_two_answers_and_waits_for_its_own_turn():
    """Pact asks for its target, a second answer goes out, their spell above asks, and only then does the tutor resolve."""
    plan = C.WinPlan(3, W.Route([W.Step("cast", "Demonic Tutor"), W.Step("cast", "Bloom Tender")]))
    act = plan.act = E.Act({}, "cast", plan.route.steps[0])
    plan.hand = Counter(["Demonic Tutor", "Pact of Negation", "Swan Song"])
    memory = SimpleNamespace(**{C.WIN: plan})
    ctx = SimpleNamespace(memory=memory, view=SimpleNamespace(stack=[], me=SimpleNamespace(name="Me"), hand=[]))

    def asked(*above):
        ctx.view.stack = [TUTOR, *above]
        C._resume(ctx, plan)
        return plan.act is act
    C.win_answer_sent(memory, {"choice": "p1"})
    assert not asked({"owner": "Me", "name": "Pact of Negation"})
    C.win_answer_sent(memory, {"choice": "p2"})
    assert not asked({"owner": "Foe", "name": "Force of Negation"}, {"owner": "Me", "name": "Swan Song"})
    assert not asked({"owner": "Foe", "name": "Force of Negation"})
    assert asked() and asked()
