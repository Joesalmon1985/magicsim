"""Loops hold what they claim: carried out one by one they give what ``run`` says, one that loses is refused, and more of anything
never makes a won position less won."""

import pytest
from desk import Desk, fixture
from test_riches import ENGINE, LANDS, position, wins

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks.recipe import Do, ENGINE as AIM, Recipe
from commander_lab.pilot.execute.pilot import Pilot
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.legal import refused
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.state import Action, Kind, Pick, State, Thing, replace
from commander_lab.pilot.tactics import loops, riches
from commander_lab.pilot.tactics.combat import Growth, strike
from commander_lab.pilot.tactics.proof import prove

KINNAN, MONOLITH, FINALE = "Kinnan, Bonder Prodigy", "Basalt Monolith", "Finale of Devastation"
UNTAP = Do("use", MONOLITH, key="untap", itself=True)


def made(*loop: Do, needs: tuple[str, ...]) -> Recipe:
    return Recipe("made", AIM, tuple((n,) for n in needs), loop=loop, loop_needs=needs, until="mana")


# a loop, what stands for it, and whether it gains
LOOPS = [
    ("its own mana, one more from the commander", made(UNTAP, needs=(KINNAN, MONOLITH)), (KINNAN, MONOLITH), True),
    ("floated, then untapped", made(Do("tap", MONOLITH), Do("use", MONOLITH, key="untap"), needs=(KINNAN, MONOLITH)), (KINNAN, MONOLITH), True),
    ("nothing left over", made(UNTAP, needs=(MONOLITH,)), (MONOLITH,), False),
    ("a filter eats its mana", made(Do("tap", "Stonework Packbeast"), needs=("Stonework Packbeast",)), ("Stonework Packbeast", "Forest", "Island"), False),
    ("sacrificed once", made(Do("tap", "Lotus Petal"), needs=("Lotus Petal",)), ("Lotus Petal",), False),
]


@pytest.mark.parametrize("name, recipe, board, gains", LOOPS, ids=[x[0] for x in LOOPS])
@pytest.mark.parametrize("more", [(), ("Forest", "Island"), ("Elvish Mystic", "Sol Ring", "Birds of Paradise")])
def test_what_run_claims_is_so(name: str, recipe: Recipe, board: tuple[str, ...], gains: bool, more: tuple[str, ...]) -> None:
    state, _ = position((), (*board, *more))
    line = loops.run(state, recipe, lambda s: len(s.pool) >= 30, most=60)
    assert (line is not None) == gains
    if line is None:
        return
    now = state
    for a in line.steps:
        assert not refused(now, a), str(a)
        now = apply(now, a)
    assert now == line.after and len(now.pool) >= 30 and not now.stopped
    for r in line.repeats:                                                    # each turn alike, each with the gain it claims
        assert line.steps[r.at:r.at + r.times * len(r.turn)] == r.turn * r.times
        there = state
        for a in line.steps[:r.at]:
            there = apply(there, a)
        for _ in range(r.times):
            before = loops.measure(there)
            for a in r.turn:
                there = apply(there, a)
            assert tuple(b - a for a, b in zip(before, loops.measure(there))) == r.gain


def test_the_mana_comes_in_the_colours_of_the_cost() -> None:
    """The loop makes no colour; a filter paid with its mana does."""
    state, deck = position((FINALE,), (*ENGINE, "Stonework Packbeast", "Elvish Mystic", "Llanowar Elves"))
    state = state.with_me(battlefield=tuple(replace(t, tapped=t.card.name in ("Elvish Mystic", "Llanowar Elves")) for t in state.me.battlefield))
    engine = riches.endless(deck, state)                                       # type: ignore[arg-type]
    cost = find(FINALE).cost
    assert engine is not None and cost is not None
    line = riches._filled(state, engine, cost.with_x(12), frozenset())
    assert line is not None and loops.covers(line.after.pool, cost.with_x(12))


# ---- a margin ----------------------------------------------------------------------------------------------------
BODIES = ("Elvish Mystic", "Birds of Paradise", "Fyndhorn Elves", "Llanowar Elves", "Delighted Halfling", "Faerie Mastermind", "Badgermole Cub", "Endurance")


def after(state: State, steps: tuple) -> tuple[State, object]:
    """The position once all is carried out, and what the last spell gives our creatures."""
    now, more = state, None
    for a in steps:
        if a.source is not None and a.source.name == FINALE:
            more = Growth()                                                    # the model lets them grow as it resolves
        now = apply(now, a)
    return now, more


@pytest.mark.parametrize("walls", (0, 1))
def test_with_endless_mana_one_blocker_more_changes_nothing(walls: int) -> None:
    state, deck = position((FINALE,), (*ENGINE, *LANDS, *BODIES), walls=walls)
    won = wins(state, deck)
    assert won and won[0].certain
    now, more = after(state, won[0].steps)
    wall = Thing("late", find("Elvish Mystic"))
    assert strike(replace(now, others=tuple(replace(o, battlefield=(*o.battlefield, replace(wall, id=f"late {o.name}"))) for o in now.others)), more)   # type: ignore[arg-type]


@pytest.mark.parametrize("hand, board", [((), ()), (("Sol Ring",), ()), ((), ("Elvish Mystic",)), ((), ("Forest", "Forest")), (("Endurance",), ("Mana Vault",)),
                                         ((), ("Prophet of Distortion",)), ((), ("Stonework Packbeast",))])
@pytest.mark.parametrize("pool", ("", "CCC", "GG"))
def test_more_never_makes_it_less_won(hand: tuple[str, ...], board: tuple[str, ...], pool: str) -> None:
    for had, stood in (((FINALE,), (*ENGINE, *LANDS, *BODIES[:3])), ((), (*ENGINE, *LANDS, "Thrasios, Triton Hero", *BODIES[:3]))):
        state, deck = position((*had, *hand), (*stood, *board), pool=pool)
        state = state.with_me(library_size=len(state.unseen))
        assert wins(state, deck) and wins(state, deck)[0].certain


def test_creatures_that_alone_make_the_colour_may_be_tapped_for_it() -> None:
    """They attack if something else makes it; if nothing does, one stays at home and the rest still win."""
    state, deck = position((FINALE,), (*ENGINE, *BODIES))
    won = wins(state, deck)
    assert won and won[0].certain


# ---- the whole library -------------------------------------------------------------------------------------------
def test_endless_mana_and_a_draw_is_the_whole_library() -> None:
    """One plan, certain, though no card drawn on the way has a name."""
    state, deck = position((), (*ENGINE, *LANDS, "Prophet of Distortion", *BODIES[:3]))
    size = len(state.unseen)
    state = state.with_me(library_size=size)
    won = wins(state, deck)
    assert won and won[0].certain
    assert sum(a.source is not None and a.source.name == "Prophet of Distortion" for a in won[0].steps) == size
    assert prove(state, won[0].steps).certain


def test_without_a_finish_the_library_stays() -> None:
    state, deck = position((), (*ENGINE, *LANDS, "Prophet of Distortion", *BODIES[:3]))
    gone = Thing("x", find(FINALE))
    state = replace(state, unseen=state.unseen - {FINALE, "Colossal Skyturtle"}, me=replace(state.me, exile=(gone,)) if hasattr(state.me, "exile") else state.me)
    state = state.with_me(library_size=len(state.unseen))
    assert riches.finish(state, riches.endless(deck, state), deck) is None    # type: ignore[arg-type]


def test_a_card_not_accounted_for_proves_nothing() -> None:
    """More unseen than the library holds: one of them lies elsewhere, and it may be the one we need."""
    state, deck = position((), (*ENGINE, *LANDS, "Prophet of Distortion", *BODIES[:3]))
    state = state.with_me(library_size=len(state.unseen) - 1)
    assert not any(p.certain for p in wins(state, deck))


def drawn_dry() -> tuple[State, tuple]:
    state, deck = position((), (*ENGINE, *LANDS, "Prophet of Distortion", *BODIES[:3]))
    state = state.with_me(library_size=len(state.unseen))
    line = riches.finish(state, riches.endless(deck, state), deck)            # type: ignore[arg-type]
    assert line is not None and prove(state, line.steps).certain
    return state, line.steps


def test_near_misses_of_the_whole_library_prove_nothing() -> None:
    state, steps = drawn_dry()
    size = state.me.library_size
    exiled = replace(state, unseen=state.unseen - {FINALE})
    lent = replace(exiled, others=(replace(state.others[0], battlefield=(Thing("theirs", find(FINALE)),)), *state.others[1:]))
    for wrong in (state.with_me(library_size=size + 1), state.with_me(library_size=size - 1), exiled, exiled.with_me(library_size=size - 1),
                  lent.with_me(library_size=size - 1), lent):
        got = prove(wrong, steps)
        assert not got.certain and not got.won
    cast = next(k for k, a in enumerate(steps) if a.source is not None and a.source.name == FINALE)
    draws = [k for k, a in enumerate(steps) if a.source is not None and a.source.name == "Prophet of Distortion"]
    early = (*steps[:draws[-1]], steps[cast], *steps[draws[-1]:cast], *steps[cast + 1:])
    twice = (*steps[:cast + 2], steps[cast], *steps[cast + 1:])
    more = (*steps[:draws[-1] + 2], *steps[draws[-1]:])                       # the last card, and once more
    fewer = (*steps[:draws[-1]], *steps[draws[-1] + 2:])
    for wrong_steps in (early, twice, more, fewer):
        got = prove(state, wrong_steps)
        assert not got.certain and not got.won


# ---- at the table ------------------------------------------------------------------------------------------------
class Open(Desk):
    """What is drawn has its name at once, in the true order of the library."""
    lie: int = 0                                                              # after so many cards an opponent takes one of ours away

    def _real(self, state: State) -> State:
        if state.drawn:
            names, self.library = self.library[:state.drawn], self.library[state.drawn:]
            state = replace(state, drawn=0, stopped="", unseen=state.unseen - set(names), hand=(*state.hand, *(Thing("lib:" + n, find(n)) for n in names)))
        state = super()._real(state)
        if self.lie and len(state.hand) == self.lie:
            self.lie = 0
            state = replace(state, hand=state.hand[1:], me=replace(state.me, graveyard=(*state.me.graveyard, state.hand[0])))
        return state

    def _float(self, pilot: Pilot, id: str) -> None:
        """A land or a creature tapped at priority: which colour is what the pilot has decided."""
        made = next(m for m in sources(self.state) if m.ref.id == id)
        said = pilot.current.pick("colour") if pilot.current is not None and len(made.makes) > 1 else None
        word = said.word if said is not None else made.makes[0]
        assert word in made.makes and (said is not None or len(made.makes) == 1)
        thing = self.state.thing(id)
        assert thing is not None
        self.state = apply(self.state, Action(Kind.MANA, made.ref, thing.card.mana_abilities[0].key, picks=(Pick("colour", word=word),)))
        self.plays.append(f"mana {made.ref.name}")

    def _observe(self) -> dict:
        seen = super()._observe()
        for i in seen["stack"]:
            if i.get("source_card") == "Prophet of Distortion":
                i["ability_text"] = "{3}{C}: Draw a card."
        return seen


def sat(lie: int = 0) -> tuple[Open, Pilot]:
    state, _ = position((), (*ENGINE, *LANDS, "Prophet of Distortion", *BODIES[:3]))
    state = state.with_me(library_size=len(state.unseen))
    library = sorted(state.unseen - {FINALE}) + [FINALE]                       # the finish lies at the bottom
    _, deck, commanders = fixture("kinnan_chord")
    pilot = Pilot(state.me.name, deck, commanders, seed="1")
    pilot.memory.known = replace(pilot.memory.known, turn=(state.round, state.active))
    desk = Open(state, library)
    desk.lie = lie
    return desk, pilot


def cast(state: State) -> bool:
    return any(i.card.name == FINALE for i in state.stack)


def test_the_library_is_drawn_with_one_plan() -> None:
    desk, pilot = sat()
    desk.play(pilot, most=3000, until=cast)
    assert FINALE in desk.plays and pilot.counts.plans == 1 and not pilot.counts.broken


def test_a_difference_on_the_way_is_judged() -> None:
    """A card lost while we draw is seen at once. The rest of the plan wins without it, so it goes on, and does win."""
    desk, pilot = sat(lie=5)
    desk.play(pilot, most=3000, until=cast)
    assert pilot.counts.seen["differs"] == 1 and pilot.counts.judged == {"the same": 1} and pilot.counts.plans == 1 and FINALE in desk.plays
