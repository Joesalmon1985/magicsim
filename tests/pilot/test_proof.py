"""No plan says "certain" unless the checker has walked it. Here the checker itself is held to the rules, by plain counting that asks
the model as little as possible, on made positions of all six decks: with locks, sick creatures and casts already made this turn."""

from dataclasses import replace as fresh_copy
from functools import lru_cache
from pathlib import Path
from random import Random

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.decks import DECKS, Deck
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.legal import refused
from commander_lab.pilot.model.mana import abilities_of
from commander_lab.pilot.model.move import steps_of
from commander_lab.pilot.model.state import Kind, PASS, Ref, Side, Spend, State, Tap, Thing, replace
from commander_lab.pilot.tactics import Plan, plans
from commander_lab.pilot.tactics.proof import prove

FOLDERS = [Path(__file__).parents[2] / "decks" / "benchmark" / d for d in ("cedh-pod-v1", "cedh-six-v1")]
LISTS = {p.stem: [n.strip()[2:] for n in p.read_text(encoding="utf-8").splitlines() if n.startswith("1 ")] for d in FOLDERS for p in d.glob("*.txt")}
LOCKS = ("", "Rule of Law", "Deafening Silence", "Cursed Totem", "Collector Ouphe", "Drannith Magistrate", "Grafdigger's Cage", "The One Ring")
SEEDS = 6
ONE_A_TURN = {"Rule of Law": lambda c: True, "Deafening Silence": lambda c: not c.is_creature}


def cards_of(deck: Deck) -> list[str]:
    return next(names for names in LISTS.values() if deck.commanders <= set(names))


def position(deck: Deck, seed: int) -> State:
    """The pieces of one way to win and other cards of the deck, in hand and in play; one creature in three came this turn."""
    dice = Random(f"{deck.name} {seed}")
    names = [n for n in cards_of(deck) if n not in deck.commanders]
    recipe = dice.choice(deck.recipes)
    pieces = [dice.choice(g) for g in recipe.pieces]
    others = [n for n in names if n not in pieces]
    dice.shuffle(others)
    lands = [n for n in others if find(n).is_land][:5]
    stays = [n for n in others if n not in lands and find(n).is_permanent][:5]
    rest = [n for n in others if n not in lands and n not in stays]
    field = [n for n in pieces if find(n).is_permanent and dice.random() < 0.7] + lands + stays
    hand = [n for n in dict.fromkeys((*pieces, *recipe.also)) if n not in field and n in names] + rest[:3]

    def zone(where: str, cards: list[str]) -> tuple[Thing, ...]:
        return tuple(Thing(f"{where}{k}", find(n), sick=where == "b" and dice.random() < 0.33, tapped=where == "b" and dice.random() < 0.1,
                           commander=n in deck.commanders) for k, n in enumerate(cards))
    lock, casts, theirs = dice.choice(LOCKS), dice.choice((0, 0, 1, 2)), dice.choice((40, 40, 3))
    held, board, grave = zone("h", hand), zone("b", field), zone("g", rest[3:9])
    seen = {t.card.name for t in (*held, *board, *grave)}
    unseen = frozenset(names) - seen
    me = Side("me", 40, len(held), len(unseen), board, grave, command=zone("c", sorted(deck.commanders - seen)), id="me")
    sides = tuple(Side(f"o{k}", theirs, 0, 90, zone("o", [lock]) if lock and not k else (), id=f"o{k}") for k in range(3))
    return State(me, held, sides, round=4, active="me", unseen=unseen, casts=casts, table_casts=casts, pool="C" * dice.choice((0, 0, 9)),
                 colours="".join(c for c in "WUBRG" if any(c in find(n).identity for n in deck.commanders)))


@lru_cache(maxsize=None)
def offers(deck: Deck, seed: int) -> tuple[Plan, ...]:
    return plans(position(deck, seed), deck)


def by_the_rules(state: State, plan: Plan) -> str:
    """What a judge with paper and pencil would object to; "" if nothing."""
    locks = [t.card.name for o in state.others for t in o.battlefield if t.card.name in ONE_A_TURN]
    lands, counted = state.lands_played, dict.fromkeys(locks, state.casts)
    now, library = state, state.me.library_size
    shown = {t.card.name for t in (*state.hand, *state.me.battlefield, *state.me.graveyard, *state.me.command)}
    for a in plan.steps:
        shown |= {r.name for p in a.picks if p.what == "search" for r in p.refs}
        if a.source is not None and a.source.name not in shown and (library or state.me.library_size != len(state.unseen)):
            return f"{a}: drawn, but nobody could know it by then"          # only an empty library, counted card by card, tells what we drew
        if a.kind is Kind.PASS and not now.stack:
            break
        if a.kind is Kind.LAND:
            lands += 1
            if lands > 1 + sum(s.n for s, who in now.statics if isinstance(s, v.MoreLandDrops) and who == "me"):
                return f"{a}: too many lands"
        if a.kind is Kind.CAST:
            for lock in locks:
                card = find(a.source.name)
                if ONE_A_TURN[lock](card):
                    counted[lock] += 1
                    if counted[lock] > 1:
                        return f"{a} under {lock}"
        spends = [s.colour for s in steps_of(a.payment) if isinstance(s, Spend)]
        taps = [s for s in steps_of(a.payment) if isinstance(s, Tap)]
        there = {t.id: t for t in now.me.battlefield}
        for s in taps:
            if (t := there.get(s.source.id)) is None or t.tapped and any(isinstance(c, v.TapSelf) for c in abilities_of(now, t)[s.ability].extra):
                return f"{a}: {s.source.name} is tapped or gone"
        if len({s.source.id for s in taps}) < len(taps):
            return f"{a}: a source twice"
        made = now.pool + "".join(s.makes for s in taps)
        if any(spends.count(c) > made.count(c) for c in set(spends)):
            return f"{a}: mana from nowhere"
        now = apply(now, a)
        if now.lost or now.stopped and "no name yet" not in now.stopped:
            return f"{a}: {now.stopped or 'we lose'}"
        library = now.me.library_size
        shown |= {t.card.name for t in (*now.me.battlefield, *now.me.graveyard, *now.me.command)}
    if now.stopped:
        return f"the end: {now.stopped}"
    if plan.after.won and not now.won:                                    # so it says that an attack wins
        able = [t for t in now.me.battlefield if t.card.is_creature and not t.tapped]
        spells = [find(a.source.name) for a in plan.steps if a.kind is Kind.CAST]
        haste = any("haste" in getattr(s, "keywords", ()) for s, who in now.statics if who == "me") or any(
            isinstance(e, v.Boost) for c in spells for x in c.cast for e in (x.then if isinstance(x, v.If) else (x,)))
        able = [t for t in able if not t.sick or haste or "haste" in t.card.keywords]
        if len(able) < len(now.others) or any(t.card.name == "The One Ring" for o in now.others for t in o.battlefield):
            return "nobody to attack with"
    return ""


@pytest.mark.parametrize("deck", DECKS, ids=lambda d: d.name)
def test_what_is_certain_stands_before_the_rules(deck: Deck) -> None:
    for seed in range(SEEDS):
        state = position(deck, seed)
        for p in offers(deck, seed):
            assert not p.certain or not by_the_rules(state, p), (seed, p.name, by_the_rules(state, p))


@pytest.mark.parametrize("deck", DECKS, ids=lambda d: d.name)
def test_one_function_says_what_is_legal(deck: Deck) -> None:
    """Whatever is listed is allowed, and what comes of it stands no longer once its card is gone or its mana is spent."""
    for seed in range(SEEDS):
        state = position(deck, seed)
        for a in list(actions(state, Wishes(wants=frozenset(n for g in deck.recipes[0].pieces for n in g))))[:80]:
            assert not refused(state, a), (seed, str(a), refused(state, a))
            assert refused(apply(state, a), a) or a.kind is Kind.ACTIVATE and not a.payment.steps or a.source.id in {t.id for t in state.me.battlefield}, str(a)


@pytest.mark.parametrize("deck", DECKS, ids=lambda d: d.name)
def test_a_plan_that_was_tampered_with_is_refused(deck: Deck) -> None:
    seen = 0
    for seed in range(SEEDS):
        state = position(deck, seed)
        for p in offers(deck, seed):
            paid = [k for k, a in enumerate(p.steps) if any(isinstance(s, Tap) for s in a.payment.steps)]
            if not p.certain or not paid:
                continue
            k, seen = paid[0], seen + 1
            a = p.steps[k]
            free = replace(a, payment=replace(a.payment, steps=()))
            gone = replace(a, source=Ref("nowhere", a.source.name))
            for b in (free, gone):
                got = prove(state, (*p.steps[:k], b, *p.steps[k + 1:]))
                assert not got.legal and not got.certain and not got.won, (seed, p.name, str(b))
            used = {s.source.id for s in a.payment.steps if isinstance(s, Tap)}
            if not used & {t.id for t in state.me.battlefield}:                        # lands that the plan fetches first: nothing to tap beforehand
                continue
            bare = state.with_me(battlefield=tuple(replace(t, tapped=True) if t.id in used else t for t in state.me.battlefield))
            assert not prove(bare, p.steps).certain, (seed, p.name)
    assert seen


def test_waiting_is_never_a_proof_and_the_end_is_judged_here() -> None:
    state = position(DECKS[0], 1)
    calm = replace(state, me=replace(state.me, battlefield=()))
    assert not prove(calm, (PASS,)).won
    assert not prove(replace(calm, stopped="a draw"), ()).certain


def test_nothing_is_certain_with_a_card_that_is_not_read_whole() -> None:
    """A land whose mana may be spent on some spells only, with words we could not read: they may be about that."""
    unread = fresh_copy(find("Cavern of Souls"), static=(v.Unsaid("something"),))
    me = Side("me", 40, 1, 0, (Thing("b0", unread, of_type="Wizard"), Thing("b1", find("Island"))), id="me")
    state = State(me, (Thing("h", find("Thassa's Oracle")),), (Side("o", id="o"),), active="me", colours="U")
    a = next(iter(actions(state)))
    assert prove(state, (a, PASS, PASS)).won and not prove(state, (a, PASS, PASS)).certain
    two = state.with_me(battlefield=tuple(Thing(f"b{k}", find("Island")) for k in range(2)))
    assert prove(two, (next(iter(actions(two))), PASS, PASS)).certain


def test_a_card_drawn_without_a_name_goes_with_the_hand() -> None:
    """Two cards are left, one of them wins. The first is drawn, the hand is given up, the second is drawn: which one is it?"""
    island, grove, diamond = find("Island"), find("Waterlogged Grove"), find("Lion's Eye Diamond")
    me = Side("me", 40, 1, 2, (Thing("g", grove), Thing("d", diamond), Thing("i", island)), id="me")
    start = State(me, (Thing("b", find("Borne Upon a Wind")),), (Side("o", id="o"),), active="me", colours="U", pool="UUUUUU",
                  unseen=frozenset(("Thassa's Oracle", "Ponder")))
    steps, state = [], start
    for name, kind in (("Borne Upon a Wind", Kind.CAST), ("Waterlogged Grove", Kind.ACTIVATE), ("", Kind.PASS), ("Lion's Eye Diamond", Kind.MANA), ("", Kind.PASS)):
        a = PASS if kind is Kind.PASS else next((x for x in actions(replace(state, stopped="")) if x.source is not None and x.source.name == name and x.kind is kind), None)
        assert a is not None, name
        steps.append(a)
        state = apply(state, a)
    assert state.me.library_size == 0 and state.drawn == 1 and state.milled == 1 and not state.hand and state.stopped
    oracle = replace(state, stopped="", hand=(Thing("lib:Thassa's Oracle", find("Thassa's Oracle")),))
    cast = next(x for x in actions(oracle) if x.source is not None and x.source.name == "Thassa's Oracle" and x.kind is Kind.CAST)
    assert not prove(start, (*steps, cast, PASS, PASS)).certain


def walked(state: State, *plays: tuple[str, str]) -> tuple:
    """These plays one after the other; of each card the way that is aimed at us or finds what is said."""
    steps, now = [], state
    for name, wanted in plays:
        ways = [a for a in actions(replace(now, stopped=""), Wishes(wants=frozenset({wanted}))) if a.source and a.source.name == name] if name else [PASS]
        ways.sort(key=lambda a: wanted not in {r.name for r in (*a.targets, *(r for p in a.picks for r in p.refs))})
        steps.append(ways[0])
        now = apply(now, ways[0])
    return tuple(steps)


@pytest.mark.parametrize("missing", [0, 1])
def test_a_card_that_may_lie_elsewhere_proves_nothing(missing: int) -> None:
    """Three cards of ours have not been seen. With two in the library one of them is somewhere else, and it may be the one we need."""
    grave = tuple(Thing(f"g{k}", find(n)) for k, n in enumerate(("Forest", "Sol Ring", "Mox Opal", "Chrome Mox", "Arcane Signet", "Mox Amber")))
    unseen = frozenset({"Thassa's Oracle", "Ponder", "Island"})
    done: tuple[tuple[str, str], ...] = (("Thassa's Oracle", ""), ("", ""), ("", ""))
    freeze = State(Side("me", 40, 1, 3 - missing, (Thing("b", find("Underworld Breach")),), grave, id="me"), (Thing("h", find("Brain Freeze")),),
                   (Side("o", id="o"),), active="me", pool="U" * 8, colours="UBR", unseen=unseen)
    steps = walked(freeze, ("Brain Freeze", "me"), ("", ""), ("", ""), *done)
    assert prove(freeze, steps).won and prove(freeze, steps).certain == (not missing)
    tutor = State(Side("me", 40, 2, 3 - missing, id="me"), (Thing("h0", find("Demonic Tutor")), Thing("h1", find("Demonic Consultation"))),
                  (Side("o", id="o"),), active="me", pool="U" * 4 + "B" * 4, colours="UBR", unseen=unseen)
    steps = walked(tutor, ("Demonic Tutor", "Thassa's Oracle"), ("", ""), ("Demonic Consultation", ""), ("", ""), *done)
    assert prove(tutor, steps).won and prove(tutor, steps).certain == (not missing)


def test_what_was_milled_beside_a_card_without_a_name_is_a_guess() -> None:
    """One card of three is drawn, the others are milled: the Oracle lies in the graveyard only perhaps, though the game would be won."""
    grave = tuple(Thing(f"g{k}", find(n)) for k, n in enumerate(("Forest", "Sol Ring", "Mox Opal", "Chrome Mox", "Arcane Signet", "Mox Amber")))
    field = (Thing("b", find("Underworld Breach")), Thing("w", find("Waterlogged Grove")))
    start = State(Side("me", 40, 1, 3, field, grave, id="me"), (Thing("h", find("Brain Freeze")),), (Side("o", id="o"),), active="me",
                  pool="U" * 9, colours="UBR", unseen=frozenset({"Thassa's Oracle", "Ponder", "Island"}))
    steps = walked(start, ("Waterlogged Grove", ""), ("", ""), ("Brain Freeze", "me"), ("", ""), ("", ""), ("Thassa's Oracle", ""), ("", ""), ("", ""))
    proof = prove(start, steps)
    assert proof.legal and proof.won and not proof.certain
    assert proof.clear and proof.after.chance == pytest.approx(2 / 3), "one of the three is the one drawn"
