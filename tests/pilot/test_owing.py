"""What we owe the game by our own act: an extra turn at whose end we lose, a cost of our next upkeep. No plan that the pilot chooses leaves
us owing it without a win before, or the mana to pay; with a win found in the extra turn it is taken."""

from itertools import combinations
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from commander_lab.pilot.cards import TABLE, find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.card import make
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.read import Knowledge
from commander_lab.pilot.model.state import Action, Grant, Item, Kind, PASS, Ref, State, Thing, replace
from commander_lab.pilot.strategy.choose import choose, inclined
from commander_lab.pilot.tactics import ahead, facts, plans
from commander_lab.pilot.tactics.value import WON, debt, value
from test_wanted import position
from tests.laws.owing import broken, owes

FORTUNE = "Final Fortune"
LANDS = ("Badlands", "Volcanic Island", "Underground Sea", "Watery Grave", "Steam Vents")
ORACLE = ("Thassa's Oracle", "Demonic Consultation")
IDLE = ("Misdirection", "Fierce Guardianship", "Force of Will", "Mental Misstep", "Snap", "Daze", "Mox Diamond", "Chrome Mox", "Lotus Petal", "Dark Ritual",
        "Mystic Remora", "Grim Monolith", "Rhystic Study", "Demonic Tutor", "Wheel of Fortune", "Scalding Tarn", "Necropotence")


def played(state: State, deck, draw: float = 0.0):                                                     # type: ignore[no-untyped-def]
    offered = plans(state, deck)
    return offered[choose(offered, inclined(deck.style), draw)]


def with_red(hand: tuple[str, ...], lands: tuple[str, ...] = LANDS[:4], **more):                       # type: ignore[no-untyped-def]
    """Two red sources untapped, all others used."""
    state, deck = position((FORTUNE, *hand), lands, lands_played=1, **more)
    field = tuple(replace(t, tapped=k > 1) for k, t in enumerate(state.me.battlefield))
    return replace(state, me=replace(state.me, battlefield=field)), deck


def cast(state: State, name: str) -> State:
    held = next(t for t in state.hand if t.card.name == name)
    state = apply(replace(state, pool="RR"), Action(Kind.CAST, held.ref))
    while state.stack and not state.over:
        state = apply(state, PASS)
    return state


# ---- the position holds it ---------------------------------------------------------------------------------------
def test_the_extra_turn_and_its_end_are_known() -> None:
    state, deck = with_red(ORACLE)
    after = cast(state, FORTUNE)
    assert after.turns == (True,) and not after.over and owes(after)
    assert debt(after) == WON and value(after, deck) < -WON / 2
    then = ahead.next_turn(after, deck)
    assert then is not None and then.last_turn and not then.turns and then.round == after.round and then.turn != after.turn
    assert ahead.next_turn(then, deck) is None and after.key != replace(after, turns=()).key
    assert not debt(replace(then, grants=(Grant(v.CannotLose()),)))


def test_an_extra_turn_that_costs_nothing_is_worth_a_turn() -> None:
    walk = make("A Walk", "{R}{R}", "Sorcery", cast=[v.ExtraTurn()])
    for hand in ((), ORACLE, IDLE[:3]):
        state, deck = with_red(hand)
        state = replace(state, hand=(Thing("walk", walk), *state.hand[1:]))
        after = cast(state, "A Walk")
        assert after.turns == (False,) and not debt(after) and value(after, deck) > value(state, deck)
        assert "A Walk" in str(played(state, deck).steps)
        there = replace(after, turns=())
        assert ahead.chance(after, deck, _Finds(1.0)) > ahead.chance(there, deck, _Finds(1.0)), "nobody has a turn before it"


class _Finds:
    avoid = frozenset()                                                                                # type: ignore[var-annotated]

    def __init__(self, wins: float) -> None:
        self.wins = wins

    def __call__(self, state, deck, r):                                                                # type: ignore[no-untyped-def]
        from commander_lab.pilot.tactics.plan import Features
        return type("P", (), {"features": Features(wins=self.wins)})()


@pytest.mark.parametrize("name", [n for n, c in TABLE.items() for e in facts.spell_words(c) if isinstance(e, v.NextUpkeep)])
def test_an_upkeep_is_owed_and_paid(name: str) -> None:
    state, deck = position((name,), LANDS, lands_played=1)
    theirs = Item("s", find("Wheel of Fortune"), False, state.others[0].name)
    state = replace(state, stack=(theirs,))
    after = apply(state, Action(Kind.CAST, state.hand[0].ref, targets=(Ref("s", "Wheel of Fortune"),)))
    after = apply(after, PASS)
    assert after.owed and not after.stopped
    then = ahead.next_turn(after, deck)
    assert not debt(after) and then is not None and not then.owed
    assert sum(t.tapped for t in then.me.battlefield) == 5, "its mana is gone for that turn"
    poor = replace(after, me=replace(after.me, battlefield=after.me.battlefield[:4]))
    assert debt(poor) and owes(poor) and ahead.next_turn(poor, deck) is None


# ---- the law -----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("draw", (0.0, 0.99))
@pytest.mark.parametrize("hand", [(*c,) for c in combinations(IDLE, 2)][::4] + [ORACLE[:1], ORACLE[1:], (ORACLE[0], "Misdirection"), IDLE[:7]], ids="+".join)
def test_no_plan_leaves_us_owing_the_game_without_a_win(hand: tuple[str, ...], draw: float) -> None:
    for lands in (LANDS[:2], LANDS[:4]):
        for free in (0, 1):
            state, deck = with_red(hand, lands)
            state = replace(state, lands_played=1 - free)
            plan = played(state, deck, draw)
            assert not broken(state, plan, deck)


def test_a_full_hand_is_no_reason() -> None:
    """The eighth card is thrown away at the end of the turn: to cast it instead looked like a gain."""
    for more in range(5, 9):
        state, deck = with_red(IDLE[:more])
        assert FORTUNE not in str(played(state, deck).steps)


@pytest.mark.parametrize("hand, lands", [(ORACLE, 4), ((ORACLE[0], "Tainted Pact"), 4), ((*ORACLE, "Misdirection", "Snap"), 5), (("Demonic Tutor", ORACLE[1]), 5),
                                         (("Demonic Tutor", ORACLE[0]), 5)], ids=str)
def test_with_a_win_in_the_extra_turn_it_is_taken(hand: tuple[str, ...], lands: int) -> None:
    state, deck = with_red(hand, LANDS[:lands])
    if not any(p.after.won for p in plans(replace(state, me=replace(state.me, battlefield=tuple(replace(t, tapped=False) for t in state.me.battlefield)),
                                                  hand=state.hand[1:]), deck)):
        pytest.skip("no win with all lands")
    plan = next(p for p in plans(state, deck) if FORTUNE in str(p.steps))
    assert plan.features.wins > 0.5 and not broken(state, plan, deck)
    if set(hand) >= {ORACLE[0]} and "Demonic Tutor" not in hand:                                      # to look for the piece first is as good
        assert FORTUNE in str(played(state, deck).steps)
    # and in that turn it wins
    then = ahead.next_turn(plan.after, deck)
    assert then is not None and played(then, deck).after.won


def test_a_doubtful_win_is_weighed_against_the_loss() -> None:
    state, deck = with_red(ORACLE)
    after = cast(state, FORTUNE)
    from commander_lab.pilot.tactics.numbers import plan_of
    from commander_lab.pilot.tactics.plan import Aim
    from commander_lab.pilot.tactics.planner import _owing
    from commander_lab.pilot.tactics.search import Line
    from commander_lab.pilot.strategy.choose import worth
    bare = plan_of(state, deck, Aim.DEVELOP, "x", Line((), after))
    w = inclined("even")
    of = [worth(_owing(bare, state, deck, p), w) for p in (0.0, 0.1, 0.3, 0.6, 0.9, 1.0)]
    assert of == sorted(of) and of[0] < -WON / 2 and of[2] < 0 < of[4]


def test_in_the_last_turn_any_win_is_tried() -> None:
    """Waiting is a loss then: what is left is the best chance."""
    state, deck = with_red(ORACLE)
    then = ahead.next_turn(cast(state, FORTUNE), deck)
    assert then is not None
    for p in plans(then, deck):
        assert p.features.lost == pytest.approx(1.0 - p.features.wins)
    assert played(then, deck).after.won


# ---- between prompts ---------------------------------------------------------------------------------------------
def test_an_extra_turn_is_a_turn_of_its_own() -> None:
    known = replace_known(Knowledge(), turns=(True,)).at(5, "me", "PRECOMBAT_MAIN", "me")
    known = replace_known(known, turns=(True,), last_turn=False, casts=3, owed=("{3}{U}{U}",))
    for step in ("PRECOMBAT_MAIN", "DECLARE_ATTACKERS", "COMBAT_DAMAGE", "DECLARE_ATTACKERS", "POSTCOMBAT_MAIN", "END_TURN"):
        known = known.at(5, "me", step, "me")
        assert known.turns == (True,) and known.casts == 3 and known.nth == 0
    known = known.at(5, "me", "UPKEEP", "me")
    assert known.last_turn and not known.turns and not known.owed and not known.casts and known.nth == 1
    assert known.at(5, "me", "PRECOMBAT_MAIN", "me").last_turn
    assert not known.at(5, "you", "UPKEEP", "me").last_turn


def test_one_taken_in_the_turn_of_an_opponent_comes_after_it() -> None:
    known = replace_known(Knowledge().at(5, "you", "END_TURN", "me"), turns=(True,), owed=("{3}{U}{U}",))
    later = known.at(5, "she", "UPKEEP", "me")
    assert later.turns and later.owed and not later.last_turn
    assert known.at(5, "me", "UPKEEP", "me").last_turn


def replace_known(k: Knowledge, **more) -> Knowledge:                                                  # type: ignore[no-untyped-def]
    from dataclasses import replace as fresh
    return fresh(k, **more)


def test_what_resolved_is_remembered() -> None:
    memory = Memory.new("me", (), ())
    for name, turns, owed in ((FORTUNE, (True,), ()), ("Pact of Negation", (True,), ("{3}{U}{U}",))):
        memory._resolved(Item("x", find(name), True, "me"))
        assert (memory.known.turns, memory.known.owed) == (turns, owed)


def test_the_six_decks_have_no_other_debt() -> None:
    """Every card whose words make us lose later: an extra turn with an end, and an upkeep. A new one must be read as such."""
    owing = {n for n, c in TABLE.items() if any(isinstance(e, v.ExtraTurn) and e.lose_after or isinstance(e, v.LoseGame) for e in facts.words(c.cast))
             or any(isinstance(e, v.NextUpkeep) for e in facts.spell_words(c))}
    assert owing == {"Final Fortune", "Pact of Negation"} and len(DECKS) == 6
