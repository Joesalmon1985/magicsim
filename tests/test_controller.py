"""The master controller (csi/controller.py): which part acts, and the record of what the others proposed."""

import json
from types import SimpleNamespace as NS

from commander_lab.agents.csi.arbiter import arbitrate_levels
from commander_lab.agents.csi.controller import DEVELOP, INTERACT, WIN, Controller, add_record
from commander_lab.agents.generalist.core import Memory, Recommendation
from commander_lab.decisions import LegalSpec

CHOICES = [{"id": "win", "name": "Finale of Devastation", "action": "cast", "mana_cost": "{X}{G}{G}"},
           {"id": "dev", "name": "Rhystic Study", "action": "cast", "mana_cost": "{2}{U}"},
           {"id": "land", "name": "Island", "action": "land"},
           {"id": "counter", "name": "Force of Will", "action": "cast", "mana_cost": "{3}{U}{U}"}]
LEGAL = LegalSpec(response_type="select", choices=CHOICES)


def ctx(kind="priority", won="", threats=()):
    csi = NS(base=NS(win_now=NS(won=won), p_next=0.4))
    return NS(kind=kind, choices=CHOICES, csi=csi, csi_strategy=NS(threats=[NS(score=s) for s in threats]), memory=Memory(),
              view=NS(me=NS(name="Me"), stack=[]))


def rec(choice, score, specialist="csi", reason="r", **f):
    return Recommendation({"choice": choice}, score, reason, specialist, f)


def choose(recs, **k):
    c = Controller()
    verdict, record = c.choose(ctx(**k), recs, {}, LEGAL)
    assert verdict == arbitrate_levels(recs, {}, LEGAL), "the controller keeps the arbiter's order of precedence"
    return verdict, record, c


WIN_STEP = rec("win", 300, csi_level=3, reason="a verified win")
PLAY = rec("dev", 20, "card_advantage", "draws cards")
ANSWER = rec("counter", 500, csi_level=2, part="interact", purpose="stop a win", reason="stop a win: Oracle")
SPARE_COUNTER = rec("counter", 34, "stack", "counter Rhystic Study (danger 9.0)")


def by_part(record):
    return {p["part"]: p for p in record["proposals"]}


def test_a_win_now_goes_before_developing_and_before_an_ordinary_counter():
    v, r, _c = choose([PLAY, SPARE_COUNTER, WIN_STEP, rec("no", 0.5, "priority")], won="finale")
    assert v.action == {"choice": "win"} and r["chose"] == WIN
    p = by_part(r)
    assert "rejected" not in p[WIN] and p[WIN]["turns"] == 0 and p[WIN]["confidence"] == 1.0
    assert p[WIN]["cards"] == ["Finale of Devastation"] and p[WIN]["mana"] == "{X}{G}{G}"
    assert "goes before" in p[INTERACT]["rejected"] and "goes before" in p[DEVELOP]["rejected"]


def test_an_opposing_win_that_must_be_answered_goes_before_our_verified_win():
    v, r, _c = choose([PLAY, WIN_STEP, ANSWER], won="finale", threats=(1.0,))
    assert v.action == {"choice": "counter"} and r["chose"] == INTERACT
    p = by_part(r)
    assert p[INTERACT]["for"] == "stop a win" and p[INTERACT]["confidence"] == 1.0
    assert p[WIN]["rejected"] == "victory goes before execution"


def test_a_win_that_is_certain_first_goes_before_the_answer():
    # a committed plan's step is level 1: the executors step aside themselves when an opponent's spell must be weighed
    v, r, _c = choose([ANSWER, rec("win", 1000, csi_level=1, reason="committed win: finish")], won="finale")
    assert v.action == {"choice": "win"} and r["chose"] == WIN


def test_developing_is_chosen_when_nothing_else_applies():
    v, r, _c = choose([PLAY, rec("no", 0.5, "priority")])
    assert v.action == {"choice": "dev"} and r["chose"] == DEVELOP
    assert [p["part"] for p in r["proposals"]] == [DEVELOP] and r["proposals"][0]["confidence"] == 0.4
    assert "nothing that must be answered" in r["why"]


def test_every_proposal_not_taken_says_why():
    veto = rec("counter", -1000, csi_level=2, part="interact", reason="Pact of Negation: its upkeep cannot be paid")
    for recs in ([PLAY, SPARE_COUNTER, WIN_STEP], [PLAY, ANSWER, WIN_STEP], [PLAY, SPARE_COUNTER, veto],
                 [PLAY, rec("gone", 50, "win_planner")], [PLAY, SPARE_COUNTER]):
        v, r, _c = choose(recs)
        taken = [p for p in r["proposals"] if "rejected" not in p]
        assert len(taken) == 1 and taken[0]["action"] == v.action and taken[0]["part"] == r["chose"]
        assert all(p["rejected"] for p in r["proposals"] if p is not taken[0])
    _v, r, _c = choose([PLAY, SPARE_COUNTER, veto])
    assert by_part(r)[INTERACT]["rejected"].startswith("vetoed by interact: Pact of Negation")
    assert r["vetoes"][0]["part"] == INTERACT and r["vetoed"] == 1
    _v, r, _c = choose([PLAY, rec("gone", 50, "win_planner")])
    assert by_part(r)[WIN]["rejected"].startswith("not legal")


def test_two_parts_that_want_the_same_action_are_both_recorded():
    _v, r, c = choose([ANSWER, rec("counter", 60, "win_planner")])
    assert by_part(r)[WIN]["rejected"] == "the same action, carried by interact"
    assert c.stats["chose"] == {INTERACT: 1} and c.stats["over"] == {f"{INTERACT}>{WIN}": 1}


def test_a_committed_win_is_recorded_without_asking_the_others():
    r = Controller().committed({"choice": "win"}, "committed win: cast it")
    assert r["chose"] == WIN and len(r["proposals"]) == 1 and "not asked" in r["why"]
    assert Controller().committed({"choice": "dev"}, "committed set-up: cast it")["chose"] == DEVELOP


def test_a_broken_record_costs_no_decision():
    bad = ctx()
    bad.view = None
    bad.kind = "target"
    v, r = Controller().choose(bad, [PLAY], {}, LEGAL)
    assert v.action == {"choice": "dev"} and r is None and any("controller_error" in k for k in bad.memory.unsupported)


def test_the_record_is_added_last_and_never_breaks_the_decisions_own():
    r = {"chose": WIN, "why": "x", "proposals": [{"why": "y" * 200}]}
    assert json.loads(add_record('{"a":1}', r))["controller"] == r
    assert json.loads(add_record('{"a":1}', r, limit=100))["controller"] == {"chose": WIN, "why": "x", "cut": True}
    assert add_record('{"a":1}', r, limit=20) == '{"a":1}'
    assert add_record('{"a":1,"cut mid', r) == '{"a":1,"cut mid' and add_record('{"a":1}', None) == '{"a":1}'
