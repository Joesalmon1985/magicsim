"""The settings of how a seat means to play (csi/posture.py): neutral is today's number exactly, +1 and -1 move each function in the direction POSTURE.md
gives, a setting stands while a play is under way, and no cache keeps a value of another setting."""

import copy
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import intent, life, parts, posture
from commander_lab.agents.csi.interact import aim
from commander_lab.agents.csi.interact.protect import win_mode
from commander_lab.agents.csi.planner import Params
from commander_lab.agents.generalist.combat import plan_attack
from commander_lab.agents.generalist.core import AgentConfig, Context, Memory, Profile
from commander_lab.players.base import SeatInfo
from tests.test_aim import LANDS, position
from tests.test_bf_payoff import CsiPlayer, _replay, deck_lines
from tests.test_counter_clock import KIN, choice, item

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
WAYS = pytest.mark.parametrize("way", [-1.0, 0.0, 1.0])
STRENGTHS = dict.fromkeys(posture.DIMENSIONS, posture.STRENGTH)


def held(**numbers):
    return posture.Held(posture.Posture(**numbers), STRENGTHS)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setitem(parts.ON, "posture", True)
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def everywhere(monkeypatch, **numbers):
    """The setting stands at every table built in a test."""
    monkeypatch.setattr(posture, "held", lambda memory: held(**numbers))


# ---- the numbers ----------------------------------------------------------------------------------------------------------------
def test_neutral_is_one_exactly():
    for d in posture.DIMENSIONS:
        assert held().factor(d, 1) == held().factor(d, -1) == 1.0
        assert held(**{d: 1.0}).factor(d, 1) == 2 ** 0.5 and held(**{d: 1.0}).factor(d, -1) == 2 ** -0.5
    assert posture.f(NS(memory=Memory()), "daring") == 1.0 == posture.f(NS(), "daring")
    own = Params()
    assert posture.params(Memory(), own) is own and posture.valuing(Memory()) == "" and posture.profile(Memory(), own, None) is own


def test_eleven_numbers_or_the_ten_from_before():
    assert len(posture.DIMENSIONS) == 11 == len(posture.ZERO.values())
    assert posture.direct([0.5] * 11).taxes == 0.5 and posture.direct(dict.fromkeys(posture.DIMENSIONS, 0)).neutral
    old = posture.direct([0.5] * 10)                              # a source or record from before `taxes`
    assert old.life == 0.5 and old.taxes == 0.0 and posture.direct(dict.fromkeys(posture.DIMENSIONS[:10], 0.5)) == old
    for bad in ([0.0] * 12, [0.0] * 9, [0.0] * 9 + [1.5], [0.0] * 9 + [float("nan")], {"daring": 1.0}):
        with pytest.raises(ValueError):
            posture.direct(bad)


def test_the_configuration_weighs_signals_and_its_own_deck_goes_before():
    w, k, fixed = posture.settings({"ps_daring_threat": 0.5, "ps_daring_p_next": 1.0, "ps_kinnan_daring_threat": -1.0, "ps_rogsi_daring_threat": 9.0,
                                    "ps_k_life": 1.0, "csi_depth": 6}, "kinnan")
    assert w == {("daring", "threat"): -1.0, ("daring", "p_next"): 1.0} and k["life"] == 1.0 and k["daring"] == posture.STRENGTH and fixed is None
    signals = {"threat": 0.5, "p_next": 0.2}                      # no other signal is read
    p = posture.of(signals, w)
    assert p.daring == -0.3 and p.why == (("daring", "threat", -0.5), ("daring", "p_next", 0.2)) and p == posture.of(signals, w)
    assert posture.of({"threat": 1.0, "p_next": 0.0}, {("daring", "threat"): 7.0}).daring == 1.0
    assert posture.of(signals, {}) is posture.ZERO and posture.settings({"ps_set_life": 1}, "")[2][-2:] == [1.0, 0.0]
    for wrong in ("ps_darring_threat", "ps_daring_thread", "ps_set_fun", "ps_kinnan_daring_x"):
        with pytest.raises(ValueError):
            posture.settings({wrong: 1.0}, "kinnan")


# ---- the eight functions --------------------------------------------------------------------------------------------------------
@WAYS
def test_1_daring_weighs_the_answer_and_immediacy_the_turn_given_away(way):
    def seat(n, **kw):
        return NS(name=n, battlefield=[NS(name="Island", tapped=False, is_land=True, rules=[], id="x", is_creature=False)], hand_size=3, alive=True, graveyard=[], commanders=[], **kw)
    view = NS(me=NS(name="Us", battlefield=[], life=40), opponents=[seat("A")], turn=3, active_player="Us", my_turn=True, combat=None, stack=[], precombat=True)
    plain = win_mode(view, "oracle", False, True)[1]
    dared = win_mode(view, "oracle", False, True, None, None, "", held(daring=way).factor("daring", -1))[1]
    hasty = win_mode(view, "oracle", False, True, None, None, "", 1.0, held(immediacy=way).factor("immediacy", 1))[1]

    def lead(info):
        return info["utilities"]["speed"] - info["utilities"]["wait"]
    assert (lead(dared) > lead(plain)) is (way > 0) and (lead(dared) == lead(plain)) is (way == 0)
    assert (lead(hasty) > lead(plain)) is (way > 0) and (lead(hasty) == lead(plain)) is (way == 0)


# 2, the mana kept for an answer: tests/test_keep_answer.py, beside its table


@pytest.mark.parametrize("spell, answer, numbers, answered", [
    ("Sol Ring", "Force of Will", {}, True), ("Sol Ring", "Force of Will", dict(expenditure=-1.0), False), ("Sol Ring", "Force of Will", dict(disruption=-1.0), False),
    ("Mana Vault", "Swan Song", {}, False), ("Mana Vault", "Swan Song", dict(expenditure=1.0), True), ("Mana Vault", "Swan Song", dict(disruption=1.0), True)])
def test_3_expenditure_and_disruption_price_an_answer(spell, answer, numbers, answered, monkeypatch):
    everywhere(monkeypatch, **numbers)
    yes, _no, _out = choice({"Kinnan": KIN, "Sisay": LANDS[:1]}, [item("Kinnan", spell)], [answer], monkey=monkeypatch)
    assert bool(yes) is answered


@WAYS
def test_3_disruption_takes_answers_from_our_own_line(way, monkeypatch):
    def cost():
        stack = [item("Us", "Basalt Monolith"), item("Sisay", "Swan Song", ("Basalt Monolith", "p1"))]
        with pytest.MonkeyPatch.context() as mp:
            out = choice({"Sisay": LANDS[:2]}, stack, ["Dispel"], mine=KIN, monkey=mp)[2]
        return float(re.search(r"against ([\d.]+)", out[0].reason)[1])
    before = cost()
    everywhere(monkeypatch, disruption=way)
    assert before > 0 and (cost() > before) is (way > 0) and (cost() == before) is (way == 0)


def test_3_a_win_of_this_turn_is_answered_whatever_the_setting(monkeypatch):
    everywhere(monkeypatch, expenditure=-1.0, disruption=-1.0)
    yes, _no, out = choice({"Kinnan": KIN, "Sisay": LANDS[:1]}, [item("Kinnan", "Basalt Monolith")], ["Swan Song"], monkey=monkeypatch)
    assert yes == ["Swan Song"]


@pytest.mark.parametrize("danger, way, waiting", [(0.95, 0, True), (0.95, 1, False), (1.05, 0, False), (1.05, -1, True)])
def test_4_disruption_lowers_what_a_target_must_be_worth(danger, way, waiting, monkeypatch):
    from commander_lab.agents.generalist.core import Recommendation
    part, ctx = position({"RogThras": ["Sol Ring", *LANDS]}, kind="priority", hand=[("Chain of Vapor", "cast")])
    ring = next(str(p.id) for p in ctx.view.opponents[0].battlefield if p.name == "Sol Ring")
    monkeypatch.setattr(aim.Aiming, "_values", lambda self, ctx, to: {ring: danger * aim.WORTH})
    monkeypatch.setattr(aim.Aiming, "_race", lambda self, ctx, stack=False: [], raising=False)
    everywhere(monkeypatch, disruption=way)
    assert bool(part.small_target_vetoes(ctx, [Recommendation({"choice": "p90"}, 9.0, "removal", "removal")], "priority")) is waiting


ROW = json.loads((ROOT / "tests/fixtures/bf-last-life.json").read_text(encoding="utf-8"))["one-life"]


def bluefarm(config="csi-001", **params):
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{config}.toml"))
    ag.config.params.update(params)
    cmd, cards = deck_lines("bluefarm")
    ag.on_game_start(SeatInfo(game_id="t", seat=ROW["seat"], name="BlueFarm", commander=" + ".join(cmd), decklist=cards))
    return ag


def ask(ag, row=ROW, life_=20):
    row = copy.deepcopy(row)
    next(p for p in row["observation"]["board"] if p["is_you"])["life"] = life_
    q = _replay(row)
    q.player_name = "BlueFarm"
    seen, real = {}, ag._csi_context
    ag._csi_context = lambda ctx: seen.setdefault("ctx", ctx) and real(ctx)
    d = ag.decide(q)
    ag._csi_context = real
    return d, seen["ctx"]


@pytest.fixture(scope="module")
def worth():
    """What each play of a recorded position is worth over the pass, and the reasons csi gives at its usual margins."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        _d, ctx = ask(bluefarm())
        return {k: v[0] - ctx.csi_baseline for k, v in ctx.csi_values.items()}


def says(d, ag_ctx, key, monkeypatch=None):
    """csi's own proposals for one choice, asked again of the specialist."""
    return " ".join(r.reason for r in ag_ctx.csi_recs if str(r.action.get("choice")) == key)


@pytest.fixture
def recs(monkeypatch):
    """Keeps what the csi specialist proposed on the context."""
    from commander_lab.agents.csi.specialist import CsiSpecialist
    real = CsiSpecialist._priority

    def keeps(self, ctx, csi):
        ctx.csi_recs = real(self, ctx, csi)
        return ctx.csi_recs
    monkeypatch.setattr(CsiSpecialist, "_priority", keeps)


@pytest.mark.parametrize("share, way, goes", [(0.9, 0, False), (0.9, 1, True), (1.1, 0, True), (1.1, -1, False)])
def test_5_proactivity_acts_on_a_smaller_gain(share, way, goes, worth, recs, on):
    key, gain = max(worth.items(), key=lambda x: x[1])
    assert gain > 0.5
    ag = bluefarm(csi_progress_margin=gain / share, ps_set_proactivity=way)
    d, ctx = ask(ag)
    assert ("progress:" in says(d, ctx, key)) is goes


@pytest.mark.parametrize("share, way, vetoed", [(1.1, 0, True), (1.1, 1, False), (0.9, 0, False), (0.9, -1, True)])
def test_5_expenditure_lets_a_play_cost_more_of_the_plan(share, way, vetoed, recs, on, monkeypatch):
    from commander_lab.agents.csi import specialist
    ag = bluefarm(csi_veto_margin=5.0, ps_set_expenditure=way)
    # the first play's value is set below the pass by a known amount, after the search and before the margins
    real = specialist.CsiSpecialist._look_ahead

    def lower(self, ctx, csi, s, V, scored, nxt_of, base_v, own_stack):
        out = real(self, ctx, csi, s, V, scored, nxt_of, base_v, own_stack)
        k = next(i for i, x in enumerate(out) if not specialist._mana_neutral(x[2]) and not specialist._temporary_mana(x[2]))
        ctx.lowered = str(out[k][1]["id"])
        return [(base_v - 5.0 * share, *x[1:]) if i == k else x for i, x in enumerate(out)]
    monkeypatch.setattr(specialist.CsiSpecialist, "_look_ahead", lower)
    d, ctx = ask(ag)
    assert ("drops the plan value" in says(d, ctx, ctx.lowered)) is vetoed


@WAYS
def test_6_immediacy_weighs_a_win_next_turn(way, on):
    ag = bluefarm(ps_set_immediacy=way)
    ask(ag)
    assert ag.csi_valuer.p.win_next == ag.csi_params.win_next * 2 ** (0.5 * way) and ag.csi_params.win_next == 100.0
    assert (ag.csi_valuer.p is ag.csi_params) is (way == 0)


@pytest.mark.parametrize("way, moved", [(0.0, 0), (1.0, -2), (-1.0, 2)])
def test_7_life_moves_the_floor_against_opponents_and_not_in_a_race(way, moved):
    def ctx(goldfish):
        m = Memory()
        m.__dict__[posture.MEM] = held(life=way)
        view = NS(me=NS(battlefield=[]), opponents=[NS(alive=True, battlefield=[NS(is_creature=True, power=14, keywords=set())])])
        return NS(view=view, memory=m, p=lambda key, default=0.0: goldfish if key == "csi_goldfish" else default)
    assert life.today(ctx(0)) == 15 and life.floor(ctx(0)) == life.nauseam(ctx(0)) == 15 + moved
    assert life.floor(ctx(1)) == life.nauseam(ctx(1)) == 10                 # the owner's limit
    assert posture.floor(ctx(0), 4) == max(3, 4 + moved) and posture.floor(ctx(0), 2) == max(2, 2 + moved)


@WAYS
def test_8_aggression_prices_an_open_board(way):
    from commander_lab.agents.generalist.combat import Fighter
    m, own = Memory(), Profile()
    m.__dict__[posture.MEM] = held(aggression=way)
    params = posture.profile(m, own, NS(params={"crackback_weight": 1.0})).params
    assert own.params == {} and (params == {}) is (way == 0)

    def score(p):
        bear = NS(power=9, has=lambda k: False, is_creature=True, tapped=True, keywords=set(), id="b", name="Bear", toughness=9)
        opp = NS(name="A", life=40, creatures=[bear], battlefield=[bear])
        me = NS(life=15, creatures=[])
        mine = Fighter(id="a", name="Knight", power=3, toughness=3, value=2.0, keywords=set(), controller="Us")
        return plan_attack(NS(me=me, opponents=[opp], turn=5), [mine], None, p, 0.0, {"a": mine}).score
    plain = score({})
    assert (score(params) > plain) is (way > 0) and (score(params) == plain) is (way == 0)


# ---- when it is set -------------------------------------------------------------------------------------------------------------
class Asked:
    """A source from outside that gives another answer each time it is asked."""

    def __init__(self):
        self.times = 0

    def __call__(self, signals, request):
        self.times += 1
        return [0.0] * 2 + [self.times / 100] + [0.0] * 7


def keeper(goldfish=False, **params):
    player = NS(config=NS(params=params), deck="kinnan", memory=Memory(), turn_plan=None, goldfish=goldfish, model_enabled=False,
                csi=NS(interact=NS(read_clock=lambda ctx: [])))
    player.posture = posture.Keeper(player)
    seat = NS(battlefield=[], life=40)
    ctx = NS(kind="priority", memory=player.memory, req=None, view=NS(turn=1, active_player="Us", stack=[], hand=[], me=seat, opponents=[]))
    return player, ctx


def test_held_until_the_play_the_plan_or_the_loop_is_over(on):
    player, ctx = keeper()
    k, k.source = player.posture, Asked()
    assert k.look(ctx) and k.now.daring == 0.01
    assert not k.look(ctx) and k.source.times == 1                              # the same position is no new point
    ctx.view.turn = 2
    player.memory.__dict__[intent.OPEN] = [object()]                            # a play of ours is on the stack
    assert not k.look(ctx)
    player.memory.__dict__[intent.OPEN] = []
    ctx.kind = "target"                                                         # its prompts
    assert not k.look(ctx)
    ctx.kind, player.turn_plan = "priority", object()
    assert not k.look(ctx)
    player.turn_plan, player.memory.__dict__["csi_loop_lead"] = None, (2, "kinnan")
    assert not k.look(ctx) and k.now.daring == 0.01 and k.source.times == 1
    player.memory.__dict__["csi_loop_lead"] = None
    assert k.look(ctx) and k.now.daring == 0.02


def test_no_new_setting_in_the_prompts_of_a_recorded_game(on, tmp_path):
    """Every prompt of a game of round 22, with a source that never says the same twice: only planning points change the setting."""
    import zipfile

    from pilot_replay import build_player
    from plan_points import asked
    with zipfile.ZipFile(ROOT / "tests/fixtures/plan-points-game.zip") as z:
        z.extractall(tmp_path)
    meta = json.loads((tmp_path / "game.json").read_text(encoding="utf-8"))
    ag, source, changed = build_player(meta, meta["seats"][2]), Asked(), []
    ag.posture.source = source
    for k, req, _row in asked(tmp_path, meta, 2, ag):
        before, opened = ag.posture.now, list(ag.memory.__dict__.get(intent.OPEN) or [])
        ag.decide(req)
        if ag.posture.now != before:
            changed.append(k)
            assert req.action_type == "GAME_SELECT" and (not opened or not any(intent._is(i, it) for i in opened for it in req.observation.get("stack") or []))
    assert len(changed) == source.times > 5


def test_a_game_without_opponents_is_neutral_unless_set(on):
    player, ctx = keeper(goldfish=True, ps_daring_always=1.0)
    assert not player.posture.look(ctx) and player.posture.now is posture.ZERO
    player, ctx = keeper(goldfish=True, ps_set_daring=1.0)
    assert player.posture.look(ctx) and player.posture.now.daring == 1.0


def test_the_switch_off_reads_nothing(monkeypatch):
    monkeypatch.setitem(parts.ON, "posture", False)
    player, ctx = keeper(ps_set_daring=1.0, ps_life_always=1.0)
    player.posture.source = Asked()
    assert not player.posture.look(ctx) and player.posture.now is posture.ZERO and player.posture.source.times == 0


def test_the_record_names_the_setting_and_its_reasons(on):
    d, _ = ask(bluefarm(ps_interaction_always=0.4))
    assert json.loads(d.plan)["posture"] == {"interaction": 0.4, "why": [["interaction", "always", 0.4]]}
    d, _ = ask(bluefarm(ps_set_interaction=0.0))
    assert "posture" not in json.loads(d.plan)


def test_no_value_of_another_setting_is_kept(on):
    """The same position asked under a new setting in the same turn: valued as by a pilot that had it from the start, and back again."""
    ag = bluefarm()
    d0, plain = ask(ag)
    ag.posture.source, ag.posture.key = (lambda signals, req: [0, 0, 0, 1, 0, 0, 0, 0, 0, 1]), None
    d1, after = ask(ag)
    d2, fresh = ask(bluefarm(ps_set_immediacy=1.0, ps_set_life=1.0))
    assert after.csi_values == fresh.csi_values and after.csi_baseline == fresh.csi_baseline and d1.params == d2.params
    assert after.csi_values != plain.csi_values
    ag.posture.source, ag.posture.key = (lambda signals, req: [0] * 10), None
    d3, again = ask(ag)
    assert again.csi_values == plain.csi_values and d3.params == d0.params


def test_signals_lie_between_nought_and_one(on):
    ag = bluefarm()
    _d, ctx = ask(ag)
    assert isinstance(ctx, Context)
    got = dict(posture.Signals(ag, ctx))
    assert set(got) == set(posture.SIGNALS) and all(0.0 <= x <= 1.0 for x in got.values()), got
