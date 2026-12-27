"""The strategy calls where the rules of play ask them (csi/choice.py, `put`): under baseline today's answer and nothing written; under explore a draw between
sound ways that is held, carried out, and never offered where one of them would be a mistake."""
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import choice, rogthras as rog
from commander_lab.agents.csi.interact import Interaction
from commander_lab.agents.csi.interact.counters import Case
from commander_lab.agents.generalist.core import Recommendation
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


def test_a_way_worth_nothing_or_much_less_is_not_offered():
    def names(**worth):
        return [w.name for w in choice.sound("answer", **worth)]
    assert names(spend=.4, keep=.5) == ["spend", "keep"] and names(spend=1.0, keep=.7) == ["spend", "keep"]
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


# ---- a removal, and an attack ----------------------------------------------------------------------------------------------------
def removal(monkeypatch, gain, keep, spell="Pongify"):
    from commander_lab.agents.csi.interact import aim
    part, ctx = position({"Kinnan": ["Birds of Paradise", *LANDS]}, kind="priority", hand=[(spell, "cast")])
    bird = str(ctx.view.opponents[0].battlefield[0].id)
    monkeypatch.setattr(aim.Aiming, "_values", lambda self, ctx, to: {bird: gain})
    monkeypatch.setattr(aim.Aiming, "_worth_for", lambda self, ctx, e: {bird: gain})
    monkeypatch.setattr(aim.Aiming, "kept_worth", lambda self, *a: keep)
    monkeypatch.setattr(aim.Aiming, "_too_early", lambda self, *a: set())
    monkeypatch.setattr(Interaction, "_race", lambda self, ctx, stack=False: [])
    asks = [Recommendation({"choice": "p90"}, 9.0, "removal", "removal")]
    return part, ctx, lambda: [r.score for r in part.small_target_vetoes(ctx, asks, "priority")]


def test_a_removal_goes_or_is_kept_where_the_figures_are_near(monkeypatch, explore):
    part, ctx, ask = removal(monkeypatch, .5, .5)
    assert drawn(ctx, "keep", "removal")(ask) == [-1000.0]
    ctx.view.step, ctx.view.active_player, part.ledger.after["Kinnan"] = "END_TURN", "Kinnan", "Us"
    assert part.last_call(ctx) == []                                                  # the other rule for the same reason keeps it too
    ctx.view.step, ctx.view.active_player = "", "Us"
    for ctx.view.turn in range(5, 10):
        assert ask() == [-1000.0]                                                         # nor is the coin thrown again on each player's turn
    assert drawn(ctx, "now", "removal")(ask) == [10.0]
    ctx.view.step, ctx.view.active_player = "END_TURN", "Kinnan"
    assert [r.features["target"] for r in part.last_call(ctx)] == ["Birds of Paradise"]


@pytest.mark.parametrize("gain, keep", [(.1, .5), (1.5, .5)])
def test_a_removal_far_from_its_price_is_no_question(monkeypatch, explore, gain, keep):
    _part, ctx, ask = removal(monkeypatch, gain, keep)
    ask()
    assert choice.said(ctx.memory) == []


def test_all_we_hold_against_the_next_win_is_no_question(monkeypatch, explore):
    part, ctx, _ask = removal(monkeypatch, .5, .5)
    monkeypatch.setattr(Interaction, "_race", lambda self, ctx, stack=False: [(NS(name="Sisay"), None, None)])
    monkeypatch.setattr(Interaction, "only_stop", lambda self, *a: .8)
    assert part.removal_call(ctx, "Pongify", "", "Birds of Paradise", "Kinnan", .5) == "" and choice.said(ctx.memory) == []


def attack(theirs, mine=(("Llanowar Elves", 3, 3),), life=40, their_life=40):
    from commander_lab.agents.csi import calls
    _part, ctx = position({"Kinnan": theirs}, kind="priority", mine=mine)
    ctx.view.me.life, ctx.view.opponents[0].life = life, their_life
    ids = [str(p.id) for p in ctx.view.me.battlefield]
    ctx.choices, ctx.kind = [{"id": i} for i in ids], "attackers"
    ctx.valuer, ctx.p = NS(permanent=lambda p, v: 1.0), lambda k, d: d
    ctx.config, ctx.profile = NS(params={}), NS(params={}, combat={})
    ctx.memory.__dict__.update(attack_plan={"turn": 4, "order": ids, "declared": [], "primary": "Kinnan", "defender_by_attacker": {}}, attack_turns={4},
                               turns_without_attack=lambda: 0)
    return calls, ctx, ids


def test_an_attack_is_a_call_only_between_near_figures(monkeypatch):
    calls, ctx, ids = attack([("Birds of Paradise", 0, 1)])
    w = calls.figures(ctx, ids)
    assert w["attack"] > 1 and w["home"] == 0                       # nobody hits back: staying home saves nothing, and is not offered
    calls, ctx, ids = attack([("Sisay, Weatherlight Captain", 4, 4)], mine=[("Llanowar Elves", 3, 3)])
    assert calls.figures(ctx, ids)["home"] > 0                      # its toughness is not there to block with
    for kw in (dict(life=2), dict(their_life=3, theirs=[])):         # we would be dead, or they are
        kw = {"theirs": [("Sisay, Weatherlight Captain", 6, 6)]} | kw
        calls, ctx, ids = attack(**kw)
        assert calls.figures(ctx, ids) is None


def test_staying_home_takes_the_attack_away(monkeypatch, explore):
    calls, ctx, ids = attack([("Birds of Paradise", 0, 1)])
    monkeypatch.setattr(calls, "figures", lambda *a: {"attack": 3.0, "home": 2.5})
    recs, legal = [Recommendation({"attackers": ",".join(ids)}, 30.0, "attack", "attack")], NS(can_pass=True)
    monkeypatch.setattr(calls, "arbitrate_levels", lambda recs, w, legal: NS(action=recs[0].action, fallback=False))
    monkeypatch.setattr(calls, "decided_level", lambda v: 6)
    plan = dict(ctx.memory.attack_plan)
    assert drawn(ctx, "attack", "attack")(lambda: calls.attack(ctx, recs, {}, legal)) is recs and ctx.memory.attack_plan == plan

    def home():
        ctx.memory.attack_plan = dict(plan)
        return calls.attack(ctx, recs, {}, legal)
    left = drawn(ctx, "home", "attack")(home)
    assert not any(r.action.get("attackers") for r in left) and ctx.memory.attack_plan == {} and ctx.memory.attack_turns == set()
    monkeypatch.setattr(calls, "decided_level", lambda v: 3)          # a line of ours or the defence decided
    choice.said(ctx.memory)
    ctx.memory.attack_plan = plan
    assert calls.attack(ctx, recs, {}, legal) is recs and choice.said(ctx.memory) == []


# ---- what to build ---------------------------------------------------------------------------------------------------------------
def build(monkeypatch, supports, beside=False, level=6):
    from commander_lab.agents.csi import calls
    _part, ctx = position({"Kinnan": LANDS}, kind="priority", hand=[(n, "cast") for n in supports])
    monkeypatch.setattr(calls.ledger, "mana_of", lambda ctx: None)
    monkeypatch.setattr(calls.ledger, "can_pay", lambda *a: True)
    monkeypatch.setattr(calls.ledger, "beside", lambda *a: beside)
    monkeypatch.setattr(calls, "decided_level", lambda v: level)
    monkeypatch.setattr(calls, "arbitrate_levels", lambda recs, w, legal: NS(action=max(recs, key=lambda r: r.score).action, fallback=False))
    recs = [Recommendation({"choice": c["id"]}, s, "develop", "curve", features={"csi_level": level}) for c, s in zip(ctx.choices, supports.values())]
    names = {c["id"]: c["name"] for c in ctx.choices}
    return ctx, recs, lambda: [names[r.action["choice"]] for r in calls.build(None, ctx, recs, {}, None)]


def test_mana_or_cards_where_only_one_can_be_paid(monkeypatch, explore):
    ctx, _recs, ask = build(monkeypatch, {"Sol Ring": 10.0, "Rhystic Study": 9.0})
    assert drawn(ctx, "cards", "build")(ask) == ["Rhystic Study"] and ask() == ["Rhystic Study"]
    assert "Sol Ring" in drawn(ctx, "mana", "build")(ask)


@pytest.mark.parametrize("supports, kw", [({"Sol Ring": 10.0, "Rhystic Study": 9.0}, dict(beside=True)),      # both can be cast
                                          ({"Sol Ring": 10.0, "Rhystic Study": 2.0}, {}),                    # one is much the better
                                          ({"Sol Ring": 10.0, "Mana Vault": 9.0}, {}),                       # of one kind
                                          ({"Sol Ring": 10.0, "Rhystic Study": 9.0}, dict(level=3))])        # a step of a line
def test_what_is_no_question_of_building(monkeypatch, explore, supports, kw):
    ctx, _recs, ask = build(monkeypatch, supports, **kw)
    assert ask() == list(supports) and choice.said(ctx.memory) == []
