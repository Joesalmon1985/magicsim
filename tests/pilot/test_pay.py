"""The payer finds a payment exactly when there is one. The judge is a plain search through every order of using every source."""

from collections import Counter
from random import Random
from time import process_time

import pytest
from desk import fixture

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import Cost, cost_of
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.model.mana import Source, sources
from commander_lab.pilot.model.pay import all_payable, paid, payments
from commander_lab.pilot.model.state import Spend, State, Tap, Thing, replace

LANDS = ("Underground Sea", "Badlands", "City of Brass", "Mana Confluence", "Command Tower", "Ancient Tomb", "Yavimaya Coast", "Steam Vents",
         "Waterlogged Grove", "Treasure Vault")
ROCKS = ("Sol Ring", "Simic Signet", "Arcane Signet", "Talisman of Curiosity", "Mana Vault", "Lotus Petal", "Grim Monolith", "Birds of Paradise")
COSTS = ("{U}", "{B}{B}", "{1}{U}", "{4}{U}{U}", "{B}{B}{B}", "{3}{B}{B}", "{5}{G}{U}", "{2}{G/U}", "{W}{U}{B}{R}{G}", "{7}", "{2}{U}{U}", "{1}{C}",
         "{G}{G}{G}", "{6}{R}", "{3}{C}")


def board(names: tuple[str, ...], pool: str = "", life: int = 40) -> State:
    state, _, _ = fixture("rogsi_turn3")
    things = tuple(Thing(f"b{k}", find(n)) for k, n in enumerate(names))
    return replace(state, me=replace(state.me, battlefield=things, life=life), stack=(), pool="".join(sorted(pool)))


def covers(pool: Counter, pips: tuple[frozenset[str], ...], generic: int) -> bool:
    if not pips:
        return pool.total() >= generic
    return any(covers(pool - Counter(c), pips[1:], generic) for c in pips[0] if pool[c])


def can_pay(state: State, cost: Cost) -> bool:
    """Every source in every order, each result of it, its own cost paid with every mana that floats."""
    have: tuple[Source, ...] = sources(state)
    seen: set[tuple] = set()
    todo = [(state.pool, frozenset(), 0)]
    while todo:
        pool, used, life = todo.pop()
        if (pool, used, life) in seen:
            continue
        seen.add((pool, used, life))
        if covers(Counter(pool), cost.pips, cost.generic):
            return True
        for s in have:
            if s.ref.id in used or life + s.life >= state.me.life:
                continue
            for left in spent(pool, s.cost):
                todo += [("".join(sorted(left + made)), used | {s.ref.id}, life + s.life) for made in s.makes]
    return False


def spent(pool: str, cost: Cost) -> set[str]:
    out = {pool}
    for pip in (*cost.pips, *(frozenset("WUBRGC"),) * cost.generic):
        out = {p.replace(c, "", 1) for p in out for c in pip if c in p}
    return out


def carried_through(state: State, cost: Cost, steps: tuple) -> None:
    """The steps can be made as they stand, each permanent once, and they pay all of it with nothing left owing."""
    pool, used, paid = Counter(state.pool), set(), Counter()

    def tap(t: Tap) -> None:
        assert t.source.id not in used
        used.add(t.source.id)
        for f in t.feeds:
            if isinstance(f, Tap):
                tap(f)
            else:
                assert pool[f.colour]
                pool[f.colour] -= 1
        pool.update(t.makes)

    for s in steps:
        if isinstance(s, Tap):
            tap(s)
        else:
            assert isinstance(s, Spend) and pool[s.colour]
            pool[s.colour] -= 1
            paid[s.colour] += 1
    assert paid.total() == cost.value and covers(paid, cost.pips, cost.generic)


def case(seed: int) -> tuple[State, Cost]:
    draw = Random(seed)
    names = (*draw.sample(LANDS, draw.randint(1, 5)), *draw.sample(ROCKS, draw.randint(0, 3)))
    pool = "".join(draw.choice("WUBRGC") for _ in range(draw.choice((0, 0, 0, 1, 2))))
    return board(names, pool, draw.choice((40, 40, 2))), cost_of(draw.choice(COSTS))


@pytest.mark.parametrize("block", range(12))
def test_there_is_a_payment_exactly_when_one_can_be_made(block: int) -> None:
    wrong = []
    for seed in range(50 * block, 50 * block + 50):
        state, cost = case(seed)
        found = payments(state, cost, limit=3)
        if bool(found) != can_pay(state, cost):
            wrong.append((seed, [t.card.name for t in state.me.battlefield], state.pool, state.me.life, str(cost), "found" if found else "missed"))
        for p in found:
            carried_through(state, cost, p.steps)
    assert not wrong


def test_the_cases_hold_both_answers_and_tight_ones() -> None:
    """The judge would be worth little if nearly everything, or nothing, could be paid."""
    answers = Counter(can_pay(*case(seed)) for seed in range(200))
    assert min(answers[True], answers[False]) >= 40


@pytest.mark.parametrize("block", range(8))
def test_what_is_kept_back_is_kept_if_it_can_be(block: int) -> None:
    """Two costs payable one after the other by some payment of the first: then the first one named leaves the second payable."""
    for seed in range(block * 25, block * 25 + 25):
        state, cost = case(seed)
        for later in (cost_of("{U}{U}"), cost_of("{1}{B}")):
            ways = payments(state, cost, reserve=(later,), limit=3)
            some = any(all_payable(paid(state, p), (later,)) for p in payments(state, cost, limit=200))
            if some:
                assert ways and all_payable(paid(state, ways[0]), (later,)), (seed, state.pool, cost, later)


# ---- many sources ------------------------------------------------------------------------------------------------
ENGINE = ("Talon Gates of Madara", "Enduring Vitality", "Tropical Island", "Sol Ring")


@pytest.mark.parametrize("cost", ["{2}{G}", "{6}{G}{U}", "{W}{U}{B}{R}{G}", "{8}"])
def test_more_equal_tokens_change_neither_the_payment_nor_the_time(cost: str) -> None:
    """Beside a filter, where every source may feed it."""
    few, many = (board((*ENGINE, *("Squirrel",) * n)) for n in (12, 60))
    began = process_time()
    ways = [[sorted(s.source.name for s in p.steps if isinstance(s, Tap)) for p in payments(s, cost_of(cost), limit=1)] for s in (few, many)]
    assert ways[0] and ways[0] == ways[1]
    assert process_time() - began < 0.25                              # 10 ms on a free machine


def test_of_equal_sources_only_one_is_tried() -> None:
    ways = payments(board(("Squirrel",) * 9 + ("Enduring Vitality", "Forest")), cost_of("{G}"), limit=9)
    assert len({tuple(s.source.name for s in p.steps if isinstance(s, Tap)) for p in ways}) == len({p.steps for p in ways})


@pytest.mark.parametrize("pool", ["", "G" * 50, "WUBRGC" * 10])
def test_a_large_cost_from_many_sources_is_paid(pool: str) -> None:
    """Whatever the work is limited to, what can be paid is paid."""
    state = board((*LANDS, *ROCKS), pool)
    for cost in ("{10}{G}", "{14}", "{12}{U}", "{4}{B}{B}{U}"):
        found = payments(state, cost_of(cost), limit=12)
        assert found
        for p in found:
            carried_through(state, cost_of(cost), p.steps)


def test_what_is_used_up_already_goes_first() -> None:
    """Lands may be sacrificed for mana: the tapped one goes, the untapped one stays."""
    grant = next(e for e in find("Rain of Filth").cast if isinstance(e, v.Grant))
    state = replace(board(("Volcanic Island", "Tundra", "Volcanic Island")), grants=(grant,))
    state = state.with_me(battlefield=tuple(replace(t, tapped=t.card.name == "Tundra") for t in state.me.battlefield))
    assert [r.name for r in payments(state, cost_of("{B}"), limit=1)[0].sacrificed] == ["Tundra"]
