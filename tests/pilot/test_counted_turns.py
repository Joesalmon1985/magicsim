"""A turn of an endless loop that was walked twice is counted from then on: what comes out is what walking all of them gives."""

import pytest
from places import PLACES

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import Cost, cost_of
from commander_lab.pilot.decks.recipe import ENGINE
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.legal import refused
from commander_lab.pilot.model.state import PASS, Payment, State, Thing, replace
from commander_lab.pilot.tactics import ahead, loops, plans, riches

NEEDS = ("", "{9}", "{4}{U}{U}{R}", "{W}{U}{B}{R}{G}", "{25}{G}{G}")


@pytest.mark.parametrize("place", PLACES)
def test_counting_turns_is_walking_them(place: str, monkeypatch: pytest.MonkeyPatch) -> None:
    state, deck = PLACES[place]()
    state = replace(state, stack=())
    engines = [r for r in deck.recipes if r.aim == ENGINE and loops.can_start(state, r)]
    if not engines:
        pytest.skip("no engine stands")

    def all_of() -> list[loops.Turned | None]:
        out = []
        for r in engines:
            for words in NEEDS:
                need: Cost = cost_of(words)
                out.append(loops.run(state, r, lambda s, n=need: loops.covers(s.pool, n) and bool(n.value) or len(s.pool) > 30, most=60, need=need))    # type: ignore[misc]
        return out
    counted = all_of()
    monkeypatch.setattr(loops, "_counted", lambda state, *_: (0, state))
    assert counted == all_of()


@pytest.mark.parametrize("place", PLACES)
def test_a_finish_that_was_counted_can_be_walked(place: str) -> None:
    """Every play of it, one after the other, ends where the finish says it ends."""
    state, deck = PLACES[place]()
    state = replace(state, stack=(), others=tuple(replace(o, life=life) for o, life in zip(state.others, (40, 33, 57))))
    line = riches.finish(state, riches.endless(deck, state), deck) if state.main_phase else None
    if line is None:
        pytest.skip("no finish here")
    for a in line.steps:
        assert (a.kind is PASS.kind or not refused(state, a)) and not state.over, a
        state = apply(state, a)
    assert replace(state, won=True) == line.after                       # an attack that wins is not walked: a State does not show how creatures grew


@pytest.mark.parametrize("lives", ((), (40, 33, 57), (7, 12, 3)))
@pytest.mark.parametrize("place", PLACES)
def test_a_finish_that_is_counted_is_the_one_that_is_walked(place: str, lives: tuple[int, ...], monkeypatch: pytest.MonkeyPatch) -> None:
    """The same plays, one for one: no round is repeated that makes mana the next one would not need. Only which colour pays for any mana may differ."""
    def finish() -> tuple[list, State] | None:
        state, deck = PLACES[place]()
        state = replace(state, stack=(), others=tuple(replace(o, life=n) for o, n in zip(state.others, lives or [o.life for o in state.others])))
        line = riches.finish(state, riches.endless(deck, state), deck) if state.main_phase else None
        return ([replace(a, payment=Payment()) for a in line.steps], replace(line.after, pool="C" * len(line.after.pool))) if line is not None else None
    counted = finish()
    monkeypatch.setattr(loops, "repeated", lambda line, rounds: line)
    monkeypatch.setattr(loops, "_counted", lambda state, *_: (0, state))
    assert counted == finish()


def test_a_finish_that_repeats_is_counted() -> None:
    """The law above says something: this one kills nobody by an attack, and most of its rounds are counted."""
    state, deck = PLACES["sisay_ioreth"]()
    then = ahead.next_turn(replace(state, stack=(), pool=""), deck)
    built = next(p.after for p in plans(then, deck) if p.name == "Ioreth and Marvin")                    # type: ignore[arg-type]
    asked: list[loops.Line] = []
    walked = riches._all_played
    with pytest.MonkeyPatch.context() as m:
        m.setattr(riches, "_all_played", lambda line, *rest: asked.append(line) or walked(line, *rest))
        line = riches.finish(built, None, deck)
    assert line is not None and line.after.won and len(asked) < 20 < min(o.life for o in built.others)
    state = built
    for a in line.steps:
        assert not refused(state, a) or a.kind is PASS.kind, a
        state = apply(state, a)
    assert state == line.after


def test_equal_tokens_and_plays_that_only_tap_are_not_tried_one_by_one() -> None:
    """More tokens at the table bring no more work to a turn of the loop, and the same turn comes out."""
    state, deck = PLACES["sisay: Derevi, the Vault, Kinnan"]()
    engine = next(r for r in deck.recipes if r.aim == ENGINE and loops.can_start(state, r))
    apply_, tried = loops.apply, []

    def turn(tokens: int) -> tuple[int, tuple]:
        army = tuple(Thing(f"t{k}", find("Elvish Mystic"), token=True) for k in range(tokens))
        there = replace(state, others=(replace(state.others[0], battlefield=army), *state.others[1:]))
        tried.clear()
        with pytest.MonkeyPatch.context() as m:
            m.setattr(loops, "apply", lambda s, a: tried.append(a) or apply_(s, a))
            line = loops.once(there, engine.loop, engine)
        assert line is not None
        return len(tried), line.steps
    assert turn(12) == turn(1)
