"""The strategy calls where the rules of play ask them (csi/choice.py, `put`): under baseline today's answer and nothing written; under explore a draw between
sound ways that is held, carried out, and never offered where one of them would be a mistake."""
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import choice, rogthras as rog
from commander_lab.agents.csi.interact.counters import Case
from tests.test_aim import CAT, LANDS, position
from tests.test_one_answer import item


@pytest.fixture
def explore(monkeypatch):
    monkeypatch.setenv(choice.VARIABLE, "explore")


def drawn(ctx, wanted, question):
    """The seed of a game in which this seat answers so."""
    def run(ask):
        for n in range(200):
            ctx.memory.__dict__[choice.OWN] = str(n)
            ctx.memory.__dict__.pop(choice.MEM, None)
            choice.said(ctx.memory)
            got = ask()
            if any(a["question"] == question and a["chosen"] == wanted for a in ctx.memory.__dict__.get(choice.SAID, {}).values()):
                return got
        raise AssertionError(f"{question} was never answered with {wanted}")
    return run


# ---- the helper -----------------------------------------------------------------------------------------------------------
def test_under_baseline_the_rule_answers_and_nothing_is_written(monkeypatch):
    monkeypatch.delenv(choice.VARIABLE, raising=False)
    ctx = NS(memory=NS(), view=NS(turn=3))

    def never():
        raise AssertionError("the ways were worked out")
    assert choice.put(ctx, "answer", "keep", never) == "keep" and not ctx.memory.__dict__ and choice.said(ctx.memory) == []


def test_a_way_worth_nothing_or_less_than_half_is_not_offered():
    def names(**worth):
        return [w.name for w in choice.sound("answer", **worth)]
    assert names(spend=.4, keep=.5) == ["spend", "keep"] and names(spend=1.0, keep=.5) == ["spend", "keep"]
    assert names(spend=1.1, keep=.5) == ["spend"] and names(spend=.02, keep=.03) == [] and names(spend=.04, keep=.06) == ["keep"]


def test_an_answer_stands_in_the_record_of_its_decision_with_its_chance(explore):
    ctx = NS(memory=NS(), view=NS(turn=3))
    name = choice.put(ctx, "answer", "keep", lambda: choice.options("answer", "spend", "keep"), "x", about={"spend": "Dispel"})
    assert choice.put(ctx, "answer", "keep", list, "x", about={"spend": "Dispel"}) == name                       # held
    said = choice.said(ctx.memory)
    assert [(a["question"], a["chosen"], a["chance"], a["offered"], a["today"], a["about"]) for a in said] == \
        [("answer", name, .5, ["spend", "keep"], "keep", {"spend": "Dispel"})] and choice.said(ctx.memory) == []


def test_a_call_for_the_game_is_not_drawn_again_next_turn(explore):
    ctx = NS(memory=NS(), view=NS(turn=3))
    names = set()
    for ctx.view.turn in range(3, 40):
        names.add(choice.put(ctx, "reserve", "anybody", lambda: choice.options("reserve", "own_win", "anybody"), game=True))
    assert len(names) == 1


# ---- an answer: spend it or keep it ------------------------------------------------------------------------------------------
def answers(monkeypatch, gain, cost, hand=("Dispel",), turns=2.0, **case):
    """(cast, cast at) of `counter_by_clock` for spells worth ``gain`` against an answer worth ``cost`` later."""
    part, ctx = position({"Kinnan": LANDS}, kind="priority", hand=[(h, "cast") for h in hand])
    ctx.view.stack = [dict(item("Kinnan", n), id=f"s{i}") for i, n in enumerate(("Demonic Tutor", "Vampiric Tutor"))]
    ctx.view.hand = [NS(name=h, is_land=False, mana_cost="{U}", card=CAT.get(h)) for h in hand]
    gains = gain if isinstance(gain, tuple) else (gain,)
    cases = [Case(it, g, "x", turns=turns, before=3.0, **case) for it, g in zip(ctx.view.stack, gains)]
    where = "commander_lab.agents.csi.interact.counters."
    monkeypatch.setattr(type(part), "cases", lambda *a, **k: cases)
    monkeypatch.setattr(type(part), "_options", lambda self, ctx, it, pieces=False: [(c, c["name"], "mana") for c in ctx.choices])
    monkeypatch.setattr(where + "price", lambda *a: cost)
    monkeypatch.setattr(where + "still_to_come", lambda *a: 0.0)
    monkeypatch.setattr(type(part), "read_clock", lambda *a: [])

    def ask():
        return [r.features["target"] for r in part.counter_by_clock(ctx) if r.score > 0]
    return ctx, ask


@pytest.mark.parametrize("gain, today", [(.6, ["Demonic Tutor"]), (.4, [])])
def test_two_near_figures_are_a_call_of_the_seat(monkeypatch, explore, gain, today):
    ctx, ask = answers(monkeypatch, gain, .5)
    assert drawn(ctx, "spend", "answer")(ask) == ["Demonic Tutor"] and ask() == ["Demonic Tutor"]
    assert drawn(ctx, "keep", "answer")(ask) == [] and ask() == []
    monkeypatch.setenv(choice.VARIABLE, "baseline")
    assert ask() == today


@pytest.mark.parametrize("gain, case, today", [(1.4, {}, True), (.2, {}, False), (.6, {"last": True}, True), (.6, {"finish": True}, True),
                                               (.6, {"ours": True, "own": -1.0}, True),
                                               (.6, {"turns": .7, "missing": ("Island",)}, True)])
def test_a_clear_case_is_no_call(monkeypatch, explore, gain, case, today):
    ctx, ask = answers(monkeypatch, gain, .5, **case)
    for n in range(12):
        ctx.memory.__dict__[choice.OWN] = str(n)
        assert bool(ask()) is today
    assert all(len(a["offered"]) < 2 for a in choice.said(ctx.memory))


def test_a_card_kept_from_the_greater_spell_does_not_go_at_the_smaller(monkeypatch, explore):
    ctx, ask = answers(monkeypatch, (.7, .6), .5)
    assert drawn(ctx, "keep", "answer")(ask) == []


# ---- RogThras: the line under way ----------------------------------------------------------------------------------------------
A, B, C = "oboro_talon_cradle", "witness_snap_cradle", "squirrel_earthcraft"


def way(line, eta, missing=("x",), unreachable=(), **more):
    return rog.Distance(line, list(missing), [], [], (eta, 0), eta, unreachable=list(unreachable), **more)


def line(monkeypatch, *ways):
    monkeypatch.setattr(rog, "distances", lambda b, offered=True: list(ways))
    ctx, mem = NS(memory=NS(), view=NS(turn=5, my_turn=True)), {"target": A}

    def ask():
        for k in ("line_pairs", "line_call"):
            mem.pop(k, None)
        mem["target"] = A
        return rog.called_line(ctx, None, mem, rog.target_line(None, A)).line
    return ctx, mem, ask


def test_a_line_as_near_may_be_called_and_is_then_the_line_of_the_turn(monkeypatch, explore):
    ctx, mem, ask = line(monkeypatch, way(A, 2.0), way(B, 1.5))
    assert drawn(ctx, "stay", "line")(ask) == A and drawn(ctx, "switch", "line")(ask) == B
    mem["target"] = B
    for ctx.view.turn in (5, 5, 6, 7):                          # nor is it left again while the pieces are the same
        assert rog.called_line(ctx, None, mem, rog.target_line(None, B)).line == B
    monkeypatch.setenv(choice.VARIABLE, "baseline")
    assert ask() == A


@pytest.mark.parametrize("ways, today", [
    ((way(A, 3.0), way(B, 1.5)), B),                                             # farther by more than the margin
    ((way(A, 1.5), way(B, 2.0)), A),                                             # the other is better in nothing
    ((way(A, 2.0, unreachable=["x"]), way(B, 1.8)), B),                          # the line under way waits on a draw and is farther
    ((way(A, 2.0), way(B, 1.5, this_turn=True)), B),                             # assembled this turn
    ((way(A, 2.0, impossible=True), way(B, 1.5)), B)])
def test_a_line_that_is_beaten_is_no_way(monkeypatch, explore, ways, today):
    ctx, _mem, ask = line(monkeypatch, *ways)
    for n in range(12):
        ctx.memory.__dict__[choice.OWN] = str(n)
        assert ask() == today
    assert choice.said(ctx.memory) == []


# ---- the other questions with two figures ----------------------------------------------------------------------------------------
def test_whom_our_answers_are_for_is_one_call_for_the_game(monkeypatch, explore):
    ctx, ask = answers(monkeypatch, .6, .5)
    ctx.csi = NS(base=NS(p_next=.4))
    assert drawn(ctx, "own_win", "reserve")(ask) == []
    for ctx.view.turn in range(5, 12):
        assert ask() == []
    assert drawn(ctx, "anybody", "reserve")(ask) == ["Demonic Tutor"]
    ctx.csi = NS(base=NS(p_next=.1))                           # no win of ours to guard: the question is the spell alone
    choice.said(ctx.memory)
    ask()
    assert {a["question"] for a in choice.said(ctx.memory)} == {"answer"}


def interact():
    return position({"Kinnan": LANDS}, kind="priority", hand=[("Rhystic Study", "cast"), ("Sol Ring", "cast")])


def test_the_mana_of_an_answer_or_our_own_play(monkeypatch, explore):
    part, ctx = interact()
    study, ring = ctx.choices

    def goes(gains, hold):
        call = part._open_mana(ctx, "Swan Song", list(zip((study, ring), gains)), hold)
        return [part._goes_first(call, g, hold) for g in gains]
    assert drawn(ctx, "play", "open_mana")(lambda: goes((.4, .1), .5)) == [True, False]          # the ring is worth far less than the answer
    assert drawn(ctx, "answer", "open_mana")(lambda: goes((.6, .1), .5)) == [False, False]
    choice.said(ctx.memory)
    assert goes((2.0, .1), .5) == [True, False] and goes((.1, .0), .5) == [False, False] and choice.said(ctx.memory) == []
    monkeypatch.setenv(choice.VARIABLE, "baseline")
    assert goes((.6, .4), .5) == [True, False]


def test_a_new_hand_is_one_call_whichever_rule_asks(explore):
    part, ctx = interact()
    study = ctx.choices[0]

    def goes(ours, other):
        return part._new_hand_goes(ctx, [], study, ours, other)
    assert drawn(ctx, "keep", "new_hand")(lambda: goes(.6, .5)) is False and goes(.5, .4) is False
    assert drawn(ctx, "wheel", "new_hand")(lambda: goes(.4, .5)) is True and goes(.5, .6) is True and goes(.1, .5) is False
    choice.said(ctx.memory)
    assert part._new_hand_goes(ctx, [NS(score=-1.0, action={"choice": "x"})], study, .6, .5) and choice.said(ctx.memory) == []    # nobody wants it


def specialist(**params):
    from commander_lab.agents.csi.specialist import CsiSpecialist
    return CsiSpecialist(lambda k, d: params.get(k, d))


def test_life_for_cards_waits_only_where_the_next_turn_is_as_near_without_it(explore):
    spec, ctx, s = specialist(), NS(memory=NS(), view=NS(turn=6)), NS(kit=False)
    assert drawn(ctx, "later", "life")(lambda: spec._life_later(ctx, s, .4, .3)) is True
    assert drawn(ctx, "now", "life")(lambda: spec._life_later(ctx, s, .4, .3)) is False
    choice.said(ctx.memory)
    assert not any(spec._life_later(ctx, NS(kit=kit), now, later) for kit, now, later in ((True, .4, .3), (False, .4, .1), (False, .4, 0.0)))
    assert not specialist(csi_goldfish=1)._life_later(ctx, s, .4, .3) and choice.said(ctx.memory) == []


def test_a_search_takes_the_best_card_of_the_class_that_is_called(explore):
    spec, ctx = specialist(), NS(memory=NS(), view=NS(turn=6, stack=[]), catalogue=CAT)
    csi = NS(base=NS(value=40.0))

    def find(values, win=False, sure=0.0):
        full = {n: NS(value=v, p_next=sure, win_now=NS(won=win)) for n, v in values.items()}
        ranked = sorted(full, key=lambda n: -full[n].value)
        return spec._called_find(ctx, csi, ranked[0], ranked, full, "direct", "Demonic Tutor")
    near = {"Rhystic Study": 50.0, "Mana Vault": 48.0, "Sol Ring": 47.0, "Swan Song": 41.0}
    assert drawn(ctx, "mana", "find")(lambda: find(near)) == "Mana Vault" and drawn(ctx, "engine", "find")(lambda: find(near)) == "Rhystic Study"
    choice.said(ctx.memory)
    assert find(near, win=True) == find(near, sure=.7) == find(near | {"Mana Vault": 42.0, "Sol Ring": 41.0}) == "Rhystic Study" and choice.said(ctx.memory) == []
