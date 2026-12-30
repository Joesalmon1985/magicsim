"""Every way Hashaton's deck wins, from a made position: found, each step legal, each payment carried out by the desk's own payer."""

import json
import math
from pathlib import Path

import pytest
from desk import FIXTURES, Desk, carry_out, fixture

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS, deck_of
from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.execute.pilot import Pilot
from commander_lab.pilot.execute.send import entries
from commander_lab.pilot.model import apply
from commander_lab.pilot.model.rules import ability_cost, all_abilities, spell_cost, usable, ways
from commander_lab.pilot.model.state import LIB, Action, Kind, Side, State, Thing, replace
from commander_lab.pilot.tactics import plans
from commander_lab.pilot.tactics.planner import in_order

HASHATON, DACK, LEVELER, ORACLE = "Hashaton, Scarab's Fist", "Dack Fayden, Helping Hand", "Leveler", "Thassa's Oracle"
DIAMOND, COOKBOOK = "Lion's Eye Diamond", "The Underworld Cookbook"
LANDS = ("Underground Sea", "Tundra", "Scrubland", "Watery Grave")
LISTS = Path(__file__).parents[2] / "decks" / "benchmark"


def made(cards: list[str], hand=(), field=(), grave=(), exile=(), tapped=(), against=(), life=40) -> State:
    """Our first main phase of round 4. ``cards``: the commander, then the 99. ``against``: what the first opponent has in play."""
    boss, *deck = cards
    ids = iter(range(1, 200))

    def things(names) -> tuple[Thing, ...]:
        return tuple(Thing(f"p{next(ids)}", find(n), tapped=n in tapped, commander=n == boss) for n in names)
    used = {*hand, *field, *grave, *exile}
    assert used - {boss} <= set(deck), used - set(deck)
    unseen = frozenset(deck) - used
    me = Side("Me", life=life, hand_size=len(hand), library_size=len(unseen), battlefield=things(field), graveyard=things(grave), exile=things(exile),
              command=() if boss in used else things([boss]), id="me")
    others = tuple(Side(f"Other{k}", hand_size=0, library_size=80, id=f"o{k}", battlefield=things(against) if k == 0 else ()) for k in range(3))
    return State(me=me, hand=things(hand), others=others, round=4, active="Me", unseen=unseen,
                 colours="".join(c for c in "WUBRG" if c in find(boss).identity))


def list_of(path: str) -> list[str]:
    return [line.strip().split(" ", 1)[1] for line in (LISTS / path).read_text(encoding="utf-8").splitlines() if line[:1].isdigit()]


def paid_at_desk(state: State, cost, action: Action, spell) -> None:
    """By the entries the bridge would get. A card found on the way has no id of the engine yet, and ":" and "," mean something in an entry."""
    here = tuple(replace(t, id=t.id.replace(LIB, "found ").replace(",", "")) for t in state.me.battlefield)
    carry_out(state.with_me(battlefield=here), cost, ",".join(e.replace(LIB, "found ").replace(",", "") for e in entries(action.payment)), spell)


def carried_out(state: State, steps: tuple[Action, ...]) -> State:
    """The steps one after the other, each legal and each paid at the desk."""
    state = in_order(state)                                     # as the planner sees it: what is paid while an ability resolves hangs on it
    for a in steps:
        if a.kind in (Kind.CAST, Kind.ACTIVATE):
            t = state.thing(a.source.id)
            if a.kind is Kind.CAST:
                way = next(w for w in ways(state, t) if (w.key if w else "") == a.ability)
                cost = spell_cost(state, t, way, a.x)
            else:
                ability = next(b for b in all_abilities(state, t) if b.key == a.ability)
                assert usable(state, t, ability), str(a)
                cost = ability_cost(state, t, ability, a.x)
            paid_at_desk(state, cost, a, t.card if a.kind is Kind.CAST else None)
        state = apply(state, a)
        assert not state.stopped, (str(a), state.stopped)
    return state


def wins(state: State, deck: Deck) -> set[str]:
    """The names of the recipes with a proven win, each carried out to its end."""
    found = [p for p in plans(state, deck) if p.certain and p.after.won]
    assert all(carried_out(state, p.steps).won for p in found)
    return {p.name for p in found}


CARDS = list_of("cedh-six-v1/hashaton.txt")
DECK = next(d for d in DECKS if d.name == "Hashaton")

DISCARDED, BURIED, RAISED, CAST = "Dack discarded", "Dack buried and raised", "raised from the graveyard", "Dack cast"
EMPTIED, AFTER_DISCARD = "empty library, then Oracle", "empty library by a discard, then Oracle"

LINES = {
    "Diamond, Dack": (DISCARDED, dict(hand=(DACK,), field=(HASHATON, DIAMOND))),
    "Diamond and Hashaton still to be cast": (DISCARDED, dict(hand=(DACK, DIAMOND), field=("Tundra", "Scrubland"))),
    "Cookbook, Dack": (DISCARDED, dict(hand=(DACK,), field=(HASHATON, COOKBOOK, *LANDS[:3]))),
    "Cookbook still to be cast": (DISCARDED, dict(hand=(DACK, COOKBOOK), field=(HASHATON, *LANDS))),
    "Oracle in hand, Dack brings Leveler": (AFTER_DISCARD, dict(hand=(DACK, ORACLE), field=(HASHATON, COOKBOOK, *LANDS, "Sol Ring"))),
    "Leveler discarded, then Oracle": (AFTER_DISCARD, dict(hand=(LEVELER, ORACLE), field=(HASHATON, COOKBOOK, *LANDS, "Sol Ring"))),
    "Entomb, Reanimate": (BURIED, dict(hand=("Entomb", "Reanimate"), field=LANDS[:3])),
    "Dack in the graveyard, Reanimate": (RAISED, dict(hand=("Reanimate",), field=LANDS[:1], grave=(DACK,))),
    "Dack cast": (CAST, dict(hand=(DACK,), field=("Tundra", "Scrubland", "Ancient Tomb", "Mana Vault"))),
    "Consultation, Oracle": (EMPTIED, dict(hand=(ORACLE, "Demonic Consultation"), field=LANDS[:3])),
    "Demonic Tutor for the outlet": (DISCARDED, dict(hand=(DACK, "Demonic Tutor"), field=(HASHATON, *LANDS))),
    "Grim Tutor for the outlet": (DISCARDED, dict(hand=(DACK, "Grim Tutor"), field=(HASHATON, *LANDS))),
    "Wishclaw Talisman for the outlet": (DISCARDED, dict(hand=(DACK, "Wishclaw Talisman"), field=(HASHATON, *LANDS[:3]))),
    "Tolaria West for the Diamond": (DISCARDED, dict(hand=(DACK, "Tolaria West"), field=(HASHATON, *LANDS))),
    "Tezzeret for the outlet": (DISCARDED, dict(hand=(DACK, "Tezzeret, Cruel Captain"), field=(HASHATON, *LANDS))),
    "Entomb, Shallow Grave": (BURIED, dict(hand=("Entomb", "Shallow Grave"), field=LANDS[:3])),
    "Tainted Pact, Oracle: the lands are kept for her": (EMPTIED, dict(hand=(ORACLE, "Tainted Pact"), field=(*LANDS[:3], "Sol Ring"))),
    "Leveler cast, then Oracle": (EMPTIED, dict(hand=(LEVELER, ORACLE), field=(*LANDS, "Sol Ring", "Ancient Tomb"))),
    "Cookbook, Dack among other cards": (DISCARDED, dict(hand=(DACK, "Dispel", "Swan Song", "Mental Misstep"), field=(HASHATON, COOKBOOK, *LANDS[:3]))),
    "Demonic Tutor for Consultation: the blue is kept": (EMPTIED, dict(hand=(ORACLE, "Demonic Tutor"), field=("Ancient Tomb", *LANDS))),
}


@pytest.mark.parametrize("line", LINES)
def test_line_is_proved(line: str) -> None:
    recipe, there = LINES[line]
    assert recipe in wins(made(CARDS, **there), DECK)


# Found by nobody yet; the needs stand in docs/architecture-review/evidence/wishes.md. A line that passes moves to LINES.
WAITING = {
    "Twincast over a tutor": dict(hand=("Demonic Tutor", "Twincast"), field=(HASHATON, *LANDS)),
    "Intuition for any one of three": dict(hand=(DACK, "Intuition"), field=(HASHATON, *LANDS)),
}


def test_what_is_drawn_first_makes_a_likely_win() -> None:
    """Two cards come before two are discarded: either may be the one he looks for, so it is a plan and no proof."""
    s = made(CARDS, hand=(DACK, "Careful Study"), field=(HASHATON, *LANDS))
    best = next(p for p in plans(s, DECK) if p.after.won)
    n, k = len(s.unseen), sum(find(c).is_creature for c in s.unseen)                            # one card stays unseen in hand, one in the graveyard
    assert not best.certain and "Careful Study" in str(best.steps[0]) and best.features.wins == pytest.approx(math.comb(n - 2, k) / math.comb(n, k))


@pytest.mark.parametrize("line", WAITING)
@pytest.mark.xfail(reason="a need of wishes.md, strict only once it is met")
def test_line_waits(line: str) -> None:
    assert wins(made(CARDS, **WAITING[line]), DECK)


NEAR = {
    "no blue for the token": dict(hand=(DACK,), field=(HASHATON, COOKBOOK, "Scrubland", "Godless Shrine", "Vault of Champions")),
    "one mana short of the token": dict(hand=(DACK,), field=(HASHATON, COOKBOOK, *LANDS[:2])),
    "one land short of Hashaton": dict(hand=(DACK, DIAMOND), field=("Tundra",)),
    "no outlet": dict(hand=(DACK,), field=(HASHATON, *LANDS)),
    "Leveler in exile": dict(hand=(DACK,), field=(HASHATON, DIAMOND), exile=(LEVELER,)),
    "Oracle in exile": dict(hand=(DACK,), field=(HASHATON, DIAMOND), exile=(ORACLE,)),
    "artifacts locked": dict(hand=(DACK,), field=(HASHATON, DIAMOND, *LANDS), against=("Null Rod",)),
    "Entomb and Reanimate, one land": dict(hand=("Entomb", "Reanimate"), field=LANDS[:1]),
    "Entomb and Reanimate, one spell a turn": dict(hand=("Entomb", "Reanimate"), field=LANDS, against=("Rule of Law",)),
    "Reanimate costs the last life": dict(hand=("Reanimate",), field=LANDS[:1], grave=(DACK,), life=6),
    "one mana short of Dack": dict(hand=(DACK,), field=("Tundra", "Scrubland", "Ancient Tomb", "Watery Grave")),
    "one mana short of the Oracle": dict(hand=(ORACLE, "Demonic Consultation"), field=LANDS[:2]),
    "the Oracle needs two blue": dict(hand=(ORACLE, "Demonic Consultation"), field=("Tundra", "Scrubland", "Godless Shrine")),
    "one land short of the token after Leveler": dict(hand=(LEVELER, ORACLE), field=(HASHATON, COOKBOOK, *LANDS)),
    "our search is taken": dict(hand=(DACK, "Demonic Tutor"), field=(HASHATON, *LANDS), against=("Opposition Agent",)),
}


@pytest.mark.parametrize("near", NEAR)
def test_a_near_miss_is_no_win(near: str) -> None:
    assert not wins(made(CARDS, **NEAR[near]), DECK)


def test_the_pilot_plays_a_tutored_win_at_the_desk() -> None:
    """Prompt by prompt, as one plan: the tutor finds the card that empties the library, then the Oracle."""
    state = made(CARDS, hand=(ORACLE, "Demonic Tutor"), field=(*LANDS, "Godless Shrine", "Vault of Champions"))
    pilot = Pilot("Me", CARDS[1:], CARDS[:1], seed="1")
    pilot.memory.known = replace(pilot.memory.known, turn=(state.round, state.active))
    desk = Desk(state, sorted(state.unseen))
    assert desk.play(pilot).won
    assert desk.plays == ["Demonic Tutor", "Demonic Consultation", ORACLE]
    assert pilot.counts.plans == 1 and not pilot.counts.unplanned and not pilot.counts.broken


# ---- positions of round 24 in which the old pilot won that turn or later ----------------------------------------------
RECORDED = {"hashaton_reanimate": RAISED, "hashaton_entomb": BURIED, "hashaton_talisman": DISCARDED, "hashaton_consultation": EMPTIED}


@pytest.mark.parametrize("name", RECORDED)
def test_recorded_win_is_found(name: str) -> None:
    state, _, commanders = fixture(name)
    assert deck_of(tuple(commanders)) is DECK
    assert RECORDED[name] in wins(state, DECK)


def test_recorded_shallow_grave() -> None:
    assert wins(fixture("hashaton_shallow_grave")[0], DECK)


def test_fixtures_name_no_player() -> None:
    for f in FIXTURES.glob("hashaton_*.json"):
        assert json.loads(f.read_text(encoding="utf-8"))["player"] == "Hashaton"
