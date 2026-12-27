"""What the pilot worked out as tactics (csi/proposals.py), and the second version of the planning point's line (csi/plan_point_v2.py): the figures are the pilot's
or unknown, nothing hidden gets in, and no answer of a pilot changes. Brief v10, sections 4 and 11."""
import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import choice_points  # noqa: E402
from plan_points import asked, points_of  # noqa: E402
from test_plan_points import MARK, SEAT, through_the_engine  # noqa: E402

from commander_lab.agents.csi import choice, plan_point, plan_point_v2 as v2, proposals as P  # noqa: E402
from commander_lab.agents.csi.tactics import Figure, Tactic, better, frontier  # noqa: E402
from commander_lab.agents.generalist.core import Recommendation  # noqa: E402

COUNTER = {"name": "Swan Song", "types": ["Instant"], "rules": ["Counter target enchantment, instant, or sorcery spell."]}


@pytest.fixture(scope="module")
def game(tmp_path_factory):
    to = tmp_path_factory.mktemp("game")
    with zipfile.ZipFile(ROOT / "tests/fixtures/plan-points-game.zip") as z:
        z.extractall(to)
    return to


def lines_of(gdir, change=None, seat=SEAT):
    """[(row, line of version 2)] and the answers of the seat."""
    from pilot_replay import build_player
    meta = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    player, out, answers = build_player(meta, meta["seats"][seat]), [], {}
    player.points = v2.PointsV2()
    for k, req, _row in asked(gdir, meta, seat, player, change):
        dec = player.decide(req)
        answers[k] = dec.params
        if dec.is_pass:
            player.skip_for(req)
        if (line := player.points.pop()) is not None:
            out.append((k, line))
    assert not [k for k in player.memory.unsupported if str(k).startswith("intent_error")]
    return out, answers


@pytest.fixture(scope="module")
def played(game):
    with pytest.MonkeyPatch.context() as m:
        m.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        yield lines_of(game)


# ---- the adapters ----------------------------------------------------------------------------------------------------------------
def route(*steps, rank="win", **more):
    made = [NS(**{"kind": "cast", "name": "", "cost": "", "x": 0, "picks": (), "give": "", "act": None, **s}) for s in steps]
    return NS(route=NS(steps=made, why="", **more), rank=rank)


def test_a_proved_win_is_known_and_its_price_counted():
    t = P.of_route(route({"name": "Thassa's Oracle", "cost": "{U}{U}"}, {"name": "Demonic Consultation", "cost": "{B}"}), .3)
    assert (t.objective, t.aim, t.chance, t.turns, t.exposure) == ("win", "", Figure(1, True), Figure(0, True), Figure(.3))
    assert t.mana == (("B", 1), ("U", 2)) and t.uses == ("Thassa's Oracle", "Demonic Consultation") and t.keeps is None


def test_what_a_route_does_not_say_is_unknown():
    engine = P.of_route(route({"kind": "engine", "name": "Basalt Monolith"}, {"name": "Walking Ballista", "cost": "{X}{X}", "x": 4}))
    assert engine.mana is None and engine.uses is None and engine.exposure is None
    assert P.of_route(route({"name": "Thassa's Oracle"})).mana is None                               # a cast without a price: nobody said it was free
    gamble = P.of_route(route({"name": "Demonic Consultation", "cost": "{B}"}, chance=.8))
    assert gamble.chance == Figure(.8) and not gamble.chance.known
    build = P.of_route(route({"name": "Basalt Monolith", "cost": "{3}"}, rank="set-up"))
    assert build.objective == "set-up" and build.chance is None and build.turns is None


def test_two_set_ups_are_for_the_same_thing_only_with_the_same_steps():
    a, b = ({"name": "Sol Ring", "cost": "{1}"}, {"name": "Basalt Monolith", "cost": "{3}"})
    one, other, less = (P.of_route(route(*s, rank="set-up")) for s in ((a, b), (b, a), (a,)))
    assert one.aim == other.aim != less.aim and not better(less, one)


def test_a_win_with_a_risk_is_an_estimate_beside_the_next_turns():
    now = P.of_search(NS(won="ad_nauseam", acts=(NS(kind="cast", card="Ad Nauseam", target=""),), risk=.6, fail_next=.5), .2)
    wait = P.of_wait(.55)
    assert now.chance == Figure(.4) and now.next_win == Figure(.7) and wait.chance == Figure(.55) and wait.turns == Figure(1)
    assert P.of_search(NS(won="")) is None and P.of_search(NS(won="x", acts=(), risk=0.0, fail_next=0.0)).chance.known
    assert frontier([now, wait])[0] == [now, wait]                      # sooner against likelier: that is for the strategy


def test_a_turn_plan_counts_from_its_next_step_on():
    def state(hand, life, risk=0.0):
        return NS(hand=hand, life=life, risk=risk)
    steps = [NS(act=NS(kind="cast", card="Dark Ritual", target=""), before=state(("Dark Ritual", "Necropotence"), 30), after=state(("Necropotence",), 30)),
             NS(act=NS(kind="cast", card="Necropotence", target=""), before=state(("Necropotence",), 30), after=state((), 27, .1))]
    t = P.of_plan(NS(steps=steps, idx=1, kind="victory"))
    assert t.steps == ("cast Necropotence",) and t.uses == ("Necropotence",) and t.life == 3 and t.chance == Figure(.9) and t.mana is None
    assert P.of_plan(NS(steps=steps, idx=2, kind="victory")).uses is None


def rec(score, reason, by="csi", **features):
    return Recommendation({"choice": "p1"}, score, reason, by, features)


def cast(name, cost_="{U}", **more):
    return {"id": "p1", "name": name, "action": "cast", "mana_cost": cost_, **more}


@pytest.mark.parametrize("reason,worth,price", [
    ("counter Demonic Tutor with Swan Song (mana): RogSi from 2.0 to 1.0 turns, worth 0.62 against 0.50", .62, .5),
    ("Swan Song waits: the most on the stack is Sol Ring (0.12: public danger)", .12, None),
    ("Chain of Vapor waits: the most it can hit is Mystic Remora (danger 0.20)", .2, None),
    ("Rhystic Study waits: Kinnan wins in 0.4 turns, Swan Song buys 1.5 and needs this mana, the play 0.3", .3, None),
    ("Windfall waits: the new hands bring the opponents 0.90 nearer (Kinnan the most) and us 0.35", .35, .9),
    ("something else altogether", None, None)])
def test_an_answers_gain_and_price_are_those_the_rule_wrote(reason, worth, price):
    t = P.of_play(cast("Swan Song"), [rec(-1000.0, reason, csi_level=6)], COUNTER, part="interact")
    assert (t.worth and t.worth.value, t.price and t.price.value) == (worth, price) and t.unit == ("turns" if worth is not None else "")
    assert t.objective == "remove" and t.mana == (("U", 1),) and t.uses == ("Swan Song",)


def test_an_answer_for_a_spell_of_ours_protects():
    t = P.of_play(cast("Swan Song"), [rec(900.0, "protect our win", csi_level=2, target="Thassa's Oracle")], COUNTER, part="interact", aimed="Thassa's Oracle", ours=True)
    assert (t.objective, t.aim, t.steps) == ("protect", "Thassa's Oracle", ("cast Swan Song -> Thassa's Oracle",))


def test_a_play_with_another_way_to_pay_or_a_tax_says_nothing_of_its_mana():
    force = {"types": ["Instant"], "rules": ["You may pay 1 life and exile a blue card from your hand rather than pay this spell's mana cost."]}
    assert P.of_play(cast("Force of Will", "{3}{U}{U}"), [rec(1, "x")], force).mana is None
    ours = P.of_play(cast("Tymna the Weaver", "{1}{W}{B}"), [rec(1, "x")], {"types": ["Creature"]}, commander=True)
    assert ours.mana is None and ours.uses is None
    assert [P.cost(c) for c in ("{0}", "{2}{U}{U}", "{X}{G}", "{C}{C}", None)] == [(), (("C", 2), ("U", 2)), None, None, None]


def test_the_kinds_of_plays_and_the_planners_figures():
    draw = P.of_play(cast("Night's Whisper"), [rec(3, "draw", "draw")], {"types": ["Sorcery"], "rules": ["You draw two cards and you lose 2 life."]}, value=(12.0, .3, False, ""), base=9.5)
    assert draw.objective == "draw" and draw.worth == Figure(2.5) and draw.unit == "plan" and draw.next_win == Figure(.3)
    rock = P.of_play(cast("Sol Ring", "{1}"), [rec(6, "ramp", "ramp")], {"types": ["Artifact"], "rules": ["{T}: Add {C}{C}."]})
    assert rock.objective == "mana" and rock.unit == "support" and rock.worth == Figure(6)
    find = P.of_play(cast("Demonic Tutor"), [rec(6, "x")], {"types": ["Sorcery"], "rules": ["Search your library for a card, put it into your hand, then shuffle."]}, value=(9, .1, False, "Ad Nauseam"), base=9)
    assert (find.objective, find.aim) == ("find", "Ad Nauseam")
    assert P.kind_of({"types": ["Land"], "rules": ["{T}: Add {G}."]}) == "land" and P.kind_of({"types": ["Creature"], "rules": ["Flying"]}) == "body"


def test_a_pass_keeps_the_answers_that_were_worth_their_mana():
    t = P.of_hold([(.4, "Swan Song", "{U}"), (.2, "Snap", "{1}{U}")], .1)
    assert t.objective == "hold" and t.keeps == ("Swan Song", "Snap") and t.worth == Figure(.4) and t.next_win == Figure(.1) and t.mana == ()


# ---- the comparison with what is new in a tactic ---------------------------------------------------------------------------------
def test_unknown_lists_and_other_units_decide_nothing():
    a, b = Tactic("draw", "x", mana=(("U", 1),)), Tactic("draw", "x", mana=(("U", 2),))
    assert better(a, b) and not better(Tactic("draw", "x", mana=None), b) and not better(a, Tactic("draw", "x", mana=None, life=3))
    two = [Tactic("draw", "x", worth=Figure(w), price=Figure(p), unit=u) for w, p, u in ((2, 1, "turns"), (1, 1, "turns"), (1, 1, "plan"), (3, 2, "turns"))]
    assert better(two[0], two[1]) and not better(two[0], two[2]) and not better(two[0], two[3]) and not better(two[3], two[0])
    assert Tactic("draw", mana=None, keeps=None).record()["mana"] is None and "mana" not in Tactic("draw").record()


# ---- the line --------------------------------------------------------------------------------------------------------------------
def test_a_line_of_version_2_holds_version_1_unchanged(game, played):
    with pytest.MonkeyPatch.context() as m:
        m.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        first = points_of(game, SEAT)
    second = played[0]
    assert [k for k, _x in first] == [k for k, _x in second] and len(second) >= 10
    for (_k, a), (_j, b) in zip(first, second):
        assert set(b) - set(a) == set(v2.ADDED) - {"agrees"}
        old = plan_point.inputs({k: x for k, x in b.items() if k not in v2.ADDED} | {"schema": plan_point.SCHEMA})
        chosen = ("chosen", "expected", "intention", "agrees")                      # points_of puts the recorded choice there
        assert {k: x for k, x in old.items() if k not in chosen} == {k: x for k, x in plan_point.inputs(a).items() if k not in chosen}
        json.loads(plan_point.dumps(b))


def test_every_proposal_is_taken_or_has_its_reason(played):
    lines = [x for _k, x in played[0]]
    for x in lines:
        n, down = len(x["proposals"]), {d["n"] for d in x["turned_down"]}
        assert down | set(x["taken"]) == set(range(n)) and not down & set(x["taken"])
        assert x["frontier"] and set(x["frontier"]) <= set(range(n))
        assert all(d["held_by"] in ("not legal", "veto", "level", "support", "not proposed as a play") for d in x["turned_down"])
        assert all(("beaten_by" in d) is (d["n"] not in x["frontier"]) for d in x["turned_down"])
        for i in x["taken"]:
            assert x["proposals"][i].get("option") == x["chosen"]
        assert x["choice"] == {"policy": "baseline", "chance": 1.0, "answers": []} and x["withheld"] == 0
    assert any(d["held_by"] == "veto" and d["rule"] for x in lines for d in x["turned_down"])


def test_the_first_rule_that_holds_is_named():
    w = v2.Weighed()
    t = Tactic("develop", "Sol Ring")
    w.add(t, "a", (5, 9.0))
    w.add(Tactic("remove", "Snap"), "b", (6, 3.0), [(4, "interact", "csi", "Snap waits: the most it can hit is X (danger 0.1)"), (2, "interact", "csi", "Snap waits for the turn of whose permanent it returns")])
    w.add(Tactic("draw", "Opt"), "c", (6, 3.0))
    w.add(Tactic("draw", "Ponder"), "d", (5, 1.0), [(6, "develop", "csi", "low")])
    w.add(Tactic("mana", "Mox"), "e", (3, 1.0), [(4, "develop", "csi", "a veto that an execution step overrules")])
    w.add(Tactic("win", chance=Figure(.3)), None)
    got = {d["n"]: d for d in v2.turned_down(w, "a", 5, {2: 0})}
    assert (got[1]["held_by"], got[1]["rule"], got[1]["question"], got[1]["level"]) == ("veto", "not_yet", "removal", 2)
    assert got[2] == {"n": 2, "held_by": "level", "level": 5, "beaten_by": 0} and got[3]["held_by"] == "support" and got[4]["held_by"] == "support"
    assert got[5]["held_by"] == "not proposed as a play" and 0 not in got


def test_the_policy_and_the_probability_of_its_answers(monkeypatch):
    monkeypatch.setenv(choice.VARIABLE, "explore")
    memory = NS()
    for q, names in (("win", ("now", "wait")), ("line", ("stay", "switch", "rush"))):
        choice.put(NS(memory=memory, view=NS(turn=4)), q, names[0], lambda names=names: [choice.Option(n) for n in names], about={names[0]: "Mox Opal", names[1]: "a_line"})
    got = v2.policy_of(memory, v2.Gate({}))
    assert got["policy"] == "explore" and got["chance"] == pytest.approx(1 / 6, abs=1e-5) and [a["question"] for a in got["answers"]] == ["win", "line"]
    assert all(a["about"] == dict(zip(a["about"], (v2.UNKNOWN, "a_line"))) for a in got["answers"])          # no card the line's state does not show
    assert v2.policy_of(memory)["answers"] == []
    choice.put(NS(memory=memory, view=NS(turn=4)), "win", "now", lambda: [])
    again = v2.policy_of(memory)
    assert again["chance"] == 1.0 and again["answers"][0]["held"]          # drawn, and counted, before


def test_version_1_is_still_read(game):
    with pytest.MonkeyPatch.context() as m:
        m.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        line = points_of(game, SEAT, turns=2)[0][1]
    got = v2.read(line)
    assert all(got[k] is None for k in v2.ADDED) and {k: got[k] for k in line} == line
    new = {"schema": v2.SCHEMA, "proposals": []}
    assert v2.read(new) == new
    with pytest.raises(ValueError):
        v2.read({"schema": "commander-lab/plan-point/v9"})


# ---- nothing hidden --------------------------------------------------------------------------------------------------------------
def test_a_name_the_seat_has_not_seen_is_withheld():
    state = {"board": [{"name": "Island"}], "hand": [{"name": "Snap"}], "stack": [{"name": "Gamble", "source": None}],
             "opponents": [{"board": [{"name": "Mirage Mirror", "printed": "Mirage Mirror"}], "shown": ["Force of Will"], "graveyard": [], "exile": [], "commanders": ["Kinnan"]}]}
    gate = v2.Gate(state, ["Ad Nauseam"])
    seen = Tactic("remove", "Gamble", ("cast Snap -> Kinnan", "cast Ad Nauseam"), uses=("Snap",), keeps=("Force of Will",))
    assert gate.tactic(seen) == seen and gate.withheld == 0
    got = gate.tactic(Tactic("remove", MARK, (f"cast Snap -> {MARK}", f"cast {MARK}"), needs=(MARK,), uses=(MARK,), keeps=(MARK,)))
    assert MARK not in json.dumps(got.record()) and gate.withheld == 6 and got.steps == ("cast Snap -> unknown", "cast unknown")


def test_a_suspected_card_in_a_rules_reason_is_never_written(played):
    """The parts may name a card they only suspect (in a target or in a reason): the gate keeps it out of the line, and the reason is not written at all."""
    line = {k: x for k, x in played[0][0][1].items() if k not in v2.ADDED}
    w = v2.Weighed()
    said = [rec(5.0, f"{MARK} is in Kinnan's hand", target=MARK), rec(-150.0, f"waits: the most it can hit is {MARK} (danger 0.10)", csi_level=4)]
    w.add(P.of_play(cast("Swan Song"), said, COUNTER, part="interact", aimed=MARK), "p1", (6, 5.0), [(4, "interact", "csi", said[1].reason)])
    got = v2.extend(line, w, "no", 6, NS(), ["Swan Song"])
    assert MARK not in plan_point.dumps(got) and got["withheld"] == 2 and got["turned_down"][0]["rule"] == "small_target"


def test_poison_in_what_the_seat_may_not_see_never_reaches_a_line(game, monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    extra = {k: MARK for k in ("next_observation", "winner", "game_seed", "privileged", "recent_chat", "note", "stop_reason")}
    lines, _answers = lines_of(game, through_the_engine([MARK], [MARK], extra, face_down=MARK, game_id=MARK))
    assert lines and not [k for k, x in lines if MARK.lower() in plan_point.dumps(x).lower()]


def test_the_same_view_gives_the_same_line_whatever_is_hidden(game, monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    a, _ = lines_of(game, through_the_engine(["Force of Will", "Thassa's Oracle"], ["Island", "Swamp"], {"game_seed": 1, "winner": "Kinnan"}, "Forest", "one"))
    b, _ = lines_of(game, through_the_engine(["Pact of Negation"], ["Swamp", "Island"], {"game_seed": 2, "winner": "BlueFarm"}, "Basalt Monolith", "two"))
    assert [(k, plan_point.dumps(plan_point.inputs(x))) for k, x in a] == [(k, plan_point.dumps(plan_point.inputs(x))) for k, x in b]


# ---- no answer changes -----------------------------------------------------------------------------------------------------------
def test_neither_the_record_nor_the_listeners_change_an_answer(game, played, monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    plain, _none = choice_points.replay(game, SEAT, None)
    seen = choice_points.Seen()
    heard, lines = choice_points.replay(game, SEAT, seen)
    assert plain == played[1] == heard and len(lines) == len(played[0])
    assert not [k for k in seen.asked if k.startswith("error")]


def test_the_listeners_leave_nothing_behind():
    from commander_lab.agents.csi import posture
    before = [w.__dict__[n] for w, n, _m in choice_points.listeners(choice_points.Seen())]
    with pytest.raises(RuntimeError):
        with choice_points.replaced(choice_points.listeners(choice_points.Seen())):
            assert posture.f is not before[0]
            raise RuntimeError
    assert [w.__dict__[n] for w, n, _m in choice_points.listeners(choice_points.Seen())] == before


def test_an_occasion_is_counted_once_and_the_gap_is_between_the_best_two():
    seen = choice_points.Seen()
    seen.ctx = NS(view=NS(turn=3, active_player="Kinnan"))
    seen.note("answer", ("s1",), {"keep": .5}, "turns", "keep")
    seen.note("answer", ("s1",), {"keep": .5, "spend": .4}, "turns", "keep")
    seen.note("answer", ("s1",), {"keep": .5, "spend": .1}, "turns", "keep")
    seen.note("win", ("search",), {"now": .4, "wait": .6}, "chance", "wait")
    seen.note("set_up", (), {"now": 70.0, "hold": None}, "board", None)
    got = choice_points.summary([seen])
    assert set(got) == set(choice.QUESTIONS)
    assert (got["answer"]["times asked"], got["answer"]["occasions"], got["answer"]["two sound"], got["answer"]["gap <= 0.25"], got["answer"]["gap <= 0.1"]) == (3, 1, 1, 1, 0)
    assert choice_points.gap({"now": .4, "wait": .6}, "chance") == .2 and got["set_up"]["two sound"] == 1 and got["set_up"]["both figures"] == 0


def test_the_pilot_writes_version_2_where_it_writes_planning_points(monkeypatch):
    from commander_lab.agents.csi.player import CsiPlayer
    monkeypatch.setattr(plan_point, "wanted", lambda: True)
    assert isinstance(CsiPlayer().points, v2.PointsV2)
