"""One decision, one allowance of work (``work.py``): the slow prompts of 23 December (90 s for what a clone copies, 19 s for Mana
Vault's upkeep) asked a whole search for each answer. Everything here is counted; no test reads a clock."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import kinnan_dev as K
from commander_lab.agents.csi import model
from commander_lab.agents.csi import planner as P
from commander_lab.agents.csi import resources as R
from commander_lab.agents.csi import sis_ahead, win_exec, work
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import BASALT, CAT, GRIM, KINNAN, NYX, ROOT, board

ROWS = json.loads((ROOT / "tests/fixtures/kin-work.json").read_text(encoding="utf-8"))
SELVALA, CLONE = "Selvala, Heart of the Wilds", "Clever Impersonator"


@pytest.fixture(autouse=True)
def fresh():
    K._MEMO[:] = [None, None, 0.0]
    work.begin(None)
    yield
    work.begin(None)


def decided(key: str, deck: str = "kinnan", cfg: str = "csi-001"):
    r = ROWS[key][0]
    name = {"kinnan": "Kinnan", "sisay": "Sisay", "bluefarm": "BlueFarm"}[deck]
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{cfg}.toml"))
    cmd, dl = deck_lines(deck)
    ag.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name=name, commander=" + ".join(cmd), decklist=dl))
    q = _replay(r)
    q.player_name = name
    d = ag.decide(q)
    return next((c.get("name") for c in r["legal"]["choices"] if str(c.get("id")) == str(d.params.get("choice"))), d.params.get("choice")), d


def spent(*a) -> tuple:
    got, d = decided(*a)
    return got, d, work.NOW.spent


# ---- recorded prompts ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key,deck,cfg,want,times", [
    ("dig-many-draws", "kinnan", "csi-001", KINNAN, 1.6),                            # 12 s: every draw of the library, one proof each
    ("tutor-many-targets", "sisay", "csi-001-basic-goldfish", "Chrome Mox", 1.6),    # 33 s: every card a tutor may find, over eight deals
    ("piles", "bluefarm", "csi-001", "Gifts Ungiven", 3.5),                          # 15 s: a win this turn looked for after every card in hand
])
def test_a_recorded_prompt_keeps_its_answer_within_the_allowance(key, deck, cfg, want, times):
    got, _d, n = spent(key, deck, cfg)
    assert got == want
    # what runs when the allowance ends comes to its own end; the planner's looks for a win this turn keep their own bound of nodes
    assert 0 < n < times * work.LIMIT


def test_the_same_prompt_takes_the_same_work_whatever_came_before():
    first = spent("dig-many-draws")
    again = spent("dig-many-draws")                 # the last set-up is remembered between decisions, and still counted
    assert first[1].params == again[1].params and first[2] == pytest.approx(again[2], rel=0.02)


# ---- repeated work -------------------------------------------------------------------------------------------------------

def _asks(names, target="permanent"):
    choices = [{"id": f"t{i}", "name": n, "target_type": target} for i, n in enumerate(names)]
    return SimpleNamespace(kind="target", choices=choices, catalogue=CAT, view=SimpleNamespace(stack=[], me=SimpleNamespace(name="Kinnan")),
                           req=SimpleNamespace(message="Select a nonland permanent", legal=SimpleNamespace(choices=choices)))


def test_what_a_found_clone_copies_is_ranked_without_a_search(monkeypatch):
    p = board([KINNAN, NYX, "Mana Vault", "Island", "Forest"], [], theirs=[SELVALA, "Sol Ring", "Llanowar Elves", "Llanowar Elves"])
    monkeypatch.setattr(K, "setup", lambda pos: pytest.fail("a set-up searched for a copy target"))
    monkeypatch.setattr(W, "prove", lambda *a, **k: pytest.fail("a win searched for a copy target"))
    act = SimpleNamespace(step=W.Step("dig", KINNAN, picks=(NYX,)), spared=frozenset(), ability="")
    names = ["Llanowar Elves", NYX, "Sol Ring", "Llanowar Elves", SELVALA]
    got, why = win_exec.answer(_asks(names), act, p, [])
    assert names[int(got["choice"][1:])] == NYX and NYX in why


def test_a_creature_found_in_the_library_is_still_compared_by_what_it_leads_to(monkeypatch):
    p, seen = board([KINNAN, "Island", "Forest"], []), []
    monkeypatch.setattr(W, "_commander_roles", lambda pos: {"maker", "digger"})
    monkeypatch.setattr(K, "best_creature", lambda pos, names: seen.append(names) or names[0])
    act = SimpleNamespace(step=W.Step("dig", KINNAN, picks=(NYX,)), spared=frozenset(), ability="")
    win_exec.answer(_asks(["Llanowar Elves", NYX], "card"), act, p, [])
    assert seen == [["Llanowar Elves", NYX]]


def test_equal_creatures_are_searched_once(monkeypatch):
    n: list = []
    monkeypatch.setattr(W, "prove", lambda pos, **k: None)
    monkeypatch.setattr(K, "setup", lambda pos: n.append(1) or (1.0, 0.0, [], None))
    assert K.best_creature(board([KINNAN, "Island"], []), ["Llanowar Elves", NYX, "Llanowar Elves"]) == "Llanowar Elves"
    assert len(n) == 2


def test_the_same_payment_is_looked_for_once(monkeypatch):
    p, n, real = board([KINNAN, GRIM, "Island", "Forest"], []), [], R.pay
    monkeypatch.setattr(R, "pay", lambda *a, **k: n.append(1) or real(*a, **k))
    first = W.pays(p, "{1}{G}")
    k = len(n)
    again = W.pays(p.copy(), "{1}{G}")              # the board a next step starts from
    assert k and len(n) == k and [g.taps for g in again] == [g.taps for g in first] and again is not first
    q = p.copy()
    q.tap(next(str(b.id) for b in q.bf if b.name == "Forest"))
    other = W.pays(q, "{1}{G}")                     # another board is another question
    assert len(n) > k and [g.taps for g in other] != [g.taps for g in first]


def test_a_permanent_that_counts_the_others_is_read_again():
    p = board([KINNAN, "Gaea's Cradle", "Mox Opal", "Sol Ring", "Llanowar Elves"], [])
    made = lambda q, n: sorted(len(s.units) for s in q.sources() if s.name == n)
    assert made(p, "Gaea's Cradle") == [2] and not made(p, "Mox Opal")
    q = p.copy()
    q.add("Birds of Paradise")
    q.add("Mana Vault")
    assert made(q, "Gaea's Cradle") == [3] and made(q, "Mox Opal")
    assert made(p, "Gaea's Cradle") == [2]


# ---- the allowance -------------------------------------------------------------------------------------------------------

def test_one_allowance_for_all_the_searches_of_a_decision():
    view = SimpleNamespace()
    work.begin(view)
    work.spend(100)
    work.begin(view)
    assert work.NOW.spent == 100                    # the same decision reads its board again
    work.begin(SimpleNamespace())
    assert work.NOW.spent == 0 and not work.out()


def test_a_share_is_a_part_of_what_is_left_and_the_rest_is_not_lost():
    work.spend(work.LIMIT - 100)
    with work.share(4):
        work.spend(25)
        assert work.out()
    assert not work.out()
    with work.share(3):
        assert not work.out()                       # one that needed little leaves more for the others
        work.spend(5)
    assert work.NOW.limit == work.LIMIT


RICH = [KINNAN, NYX, "Mana Vault", "Island", "Forest", "Breeding Pool"]


def test_a_search_that_runs_out_answers_with_the_best_it_has():
    p = board(RICH, ["Sol Ring", BASALT])
    whole = K._setup(p)
    n = work.NOW.spent
    work.begin(None)
    work.NOW.limit = n / 3
    cut = K._setup(p)
    assert work.NOW.spent < n and cut[1] <= whole[0] and cut[0] >= cut[1]
    work.begin(None)
    work.NOW.limit = 0.0
    assert K._setup(p)[2] == []                     # nothing looked at but the board itself: no set-up, and no error


def test_a_set_up_cut_short_is_not_remembered():
    p = board(RICH, ["Sol Ring", BASALT])
    work.NOW.limit = 60.0
    K.setup(p)
    assert work.out() and K._MEMO[0] is None
    work.begin(None)
    whole = K.setup(p)
    assert not work.out() and K._MEMO[1] is whole


def test_a_win_within_reach_is_found_within_the_allowance():
    p = board([KINNAN, BASALT, "Thrasios, Triton Hero", "Island", "Forest", "Breeding Pool"], ["Finale of Devastation"])
    assert W.prove(p) is not None and work.NOW.spent < work.LIMIT / 4


@pytest.mark.parametrize("budget,cut", [(300, True), (None, False)])
def test_the_planner_looks_no_further_ahead_but_never_drops_a_win_this_turn(monkeypatch, budget, cut):
    v = P.Valuer(CAT, P.Params())
    seen: list = []
    monkeypatch.setattr(P, "search_win", lambda s, cat, p, budget=None, **k: seen.append(budget) or P.SearchResult(nodes=1))
    monkeypatch.setattr(P, "pending", lambda s: False)
    monkeypatch.setattr(P, "in_reach", lambda s, cat: False)
    s = SimpleNamespace(key=lambda: ("a",), library_size=60, risk=0.0, at_risk="", deck="", hand=(), acts=())
    work.NOW.spent = work.LIMIT
    v.win(s, budget)
    assert (seen == [v.p.spent_budget]) is cut


def test_a_step_of_two_lines_is_played_once(monkeypatch):
    asked: list = []
    monkeypatch.setattr(P, "actions", lambda s, cat, rel: asked.append(s) or ["a"])
    monkeypatch.setattr(P, "apply", lambda s, a, cat: s + a)
    memo: dict = {}
    c = P._Chances(CAT, P.Params(), {"x"}, memo, True)
    assert c._play("s", "a") == c._play("s", "a") == "sa" and c._play("s", "b") is None
    assert P._Chances(CAT, P.Params(), {"x"}, memo, True)._play("s", "a") == "sa" and len(asked) == 2      # the decision's next search
    P._Chances(CAT, P.Params(), {"y"}, memo, True)._play("s", "a")
    assert len(asked) == 3                          # other tutor targets are another question


class _Cards(dict):
    """A catalogue as the pilots have it: no hash of its own."""


def test_what_a_tutor_finds_is_worked_out_once_for_each_catalogue():
    one, two = _Cards(), _Cards()
    with pytest.raises(TypeError):
        hash(one)
    model._can_find.cache_clear()
    for _ in range(3):
        model.tutor_can_find("Demonic Tutor", "Sol Ring", one)
    assert model._can_find.cache_info().misses == 1
    model.tutor_can_find("Demonic Tutor", "Sol Ring", two)
    assert model._can_find.cache_info().misses == 2     # equal, but not the same


class _Chain:
    """A stand-in for the chain search: each look takes ``cost`` and wins in ``turns[name]`` turns."""
    seen: list = []
    cost, turns = 0.0, {}

    def __init__(self, q, info=None):
        self.q, self.shared = q, info is not None
        self.start = SimpleNamespace(info=info or SimpleNamespace(b=SimpleNamespace(memo={}), met={}))

    def ahead(self, turns, most):
        name = self.q.hand[-1]
        _Chain.seen.append((name, self.draws, self.shared))
        work.spend(_Chain.cost)
        return [SimpleNamespace(kind="turn")] * _Chain.turns[name]


def _sampled(monkeypatch, cost, **turns):
    names = {"ring": "Sol Ring", "vault": "Mana Vault", "elves": "Llanowar Elves", "birds": "Birds of Paradise"}
    monkeypatch.setattr(sis_ahead.win_chain, "Chain", _Chain)
    _Chain.seen, _Chain.cost, _Chain.turns = [], cost, {names[k]: v for k, v in turns.items()}
    return sis_ahead.sampled(board(["Island", "Forest"], []), list(_Chain.turns), False)


def test_a_blind_tutor_compares_its_targets_deal_by_deal(monkeypatch):
    got = _sampled(monkeypatch, work.LIMIT / 10, ring=3, vault=2, elves=3, birds=3)
    assert len(_Chain.seen) == 10 and len(got) == 4                     # the third deal, begun with two of them, does not count
    assert min(got, key=got.get) == "Mana Vault"
    assert [s for _n, _d, s in _Chain.seen] == [False] + [True] * 9     # the board is read once


def test_with_work_enough_every_deal_is_looked_at(monkeypatch):
    _sampled(monkeypatch, work.LIMIT / 100, ring=3, vault=2, elves=3, birds=3)
    assert len(_Chain.seen) == 4 * sis_ahead.DEALS


def test_when_it_does_not_last_for_all_the_best_go_on(monkeypatch):
    got = _sampled(monkeypatch, work.LIMIT / 22, ring=3, vault=2, elves=4, birds=4)
    assert set(got) == {"Sol Ring", "Mana Vault"} and len(_Chain.seen) <= 22


# ---- an ability the view leaves out ----------------------------------------------------------------------------------------

def test_what_the_view_leaves_out_resolves_first():
    got, d = decided("unseen-stack")
    assert got == "no" and "resolves first" in d.rationale
    assert decided("dig-many-draws")[0] == KINNAN           # the engine offers spells: the stack is empty


@pytest.mark.parametrize("mine,main,stack,message,unseen", [
    (True, True, [], "Play instants and activated abilities", True),
    (True, True, [], "Play spells and abilities", False),
    (True, True, [{"name": "Sol Ring"}], "Play instants and activated abilities", False),      # we see it: as ever
    (False, True, [], "Play instants and activated abilities", False),                         # not our turn: always so
    (True, False, [], "Play instants and activated abilities", False),                         # upkeep, combat: always so
])
def test_only_our_empty_main_phase_says_so(mine, main, stack, message, unseen):
    ctx = SimpleNamespace(view=SimpleNamespace(my_turn=mine, is_main_phase=main, stack=stack), req=SimpleNamespace(message=message))
    assert W.unseen_stack(ctx) is unseen
