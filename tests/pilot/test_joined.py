"""What we have, joined to a win: a draw that repeats goes through the library, the spell that wins is not spent on the way, a lock we can remove
is removed first, and X counts in what a lock forbids. Each with the position where it must not happen."""

from __future__ import annotations

from pathlib import Path

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import kinnan, rogthras
from commander_lab.pilot.cards.card import cost_of
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.legal import refused
from commander_lab.pilot.model.pay import pays
from commander_lab.pilot.model.rules import forbidden
from commander_lab.pilot.model.state import Kind, Payment, Side, Spend, State, Tap, Thing, replace
from commander_lab.pilot.tactics import goodturn, planner, plans, riches
from commander_lab.pilot.tactics.plan import Plan

FINALE = "Finale of Devastation"
LANDS = "Forest|Taiga|Tropical Island|Command Tower|Breeding Pool"
KLANDS = "Forest|Island|Breeding Pool|Tropical Island|Command Tower"
BOARD = f"Enduring Vitality|Shang-Chi, Master of Kung Fu|Thrasios, Triton Hero|{LANDS}"
MONOLITH = f"Kinnan, Bonder Prodigy|Basalt Monolith|Birds of Paradise|Llanowar Elves|Elvish Mystic|{KLANDS}"


def at(deck: str, hand: str = "", field: str = "", other: str = "", squirrels: int = 0, without: str = "", life: int = 40, exile: str = "") -> State:
    d = {"kinnan": kinnan.DECK, "rogthras": rogthras.DECK}[deck]
    names = {ln[2:].strip() for ln in Path(f"decks/benchmark/cedh-pod-v1/{deck}.txt").read_text(encoding="utf-8").splitlines() if ln.startswith("1 ")}

    def zone(text: str) -> tuple[Thing, ...]:
        return tuple(Thing(n, find(n), commander=n in d.commanders) for n in text.split("|") if n)
    held, here, gone = zone(hand), zone(field), zone(exile)
    here += tuple(Thing(f"s{k}", find("Squirrel"), token=True) for k in range(squirrels))
    unseen = frozenset(names - {t.card.name for t in (*held, *here, *gone)} - set(without.split("|")) - d.commanders)
    command = zone("|".join(sorted(d.commanders - {t.card.name for t in (*here, *gone)})))
    others = tuple(Side(f"o{k}", life, 0, 90, zone(other) if k == 0 else (), id=f"o{k}") for k in range(3))
    return State(Side("me", 40, len(held), len(unseen), here, exile=gone, command=command, id="me"), held, others, round=4, active="me",
                 colours="GU" if deck == "kinnan" else "URG", unseen=unseen)


def best(deck: str, state: State) -> Plan | None:
    return max(plans(state, {"kinnan": kinnan.DECK, "rogthras": rogthras.DECK}[deck]), key=lambda p: (p.features.wins, p.certain))


def cast(p: Plan | None) -> list[str]:
    return [a.source.name for a in p.steps if a.source is not None] if p is not None else []


@pytest.mark.parametrize("outlet", ["Thrasios, Triton Hero", "Prophet of Distortion", "Faerie Mastermind"])
def test_endless_mana_goes_through_the_library(outlet: str) -> None:
    p = best("kinnan", at("kinnan", field=f"{outlet}|Nyxbloom Ancient|Grim Monolith|{KLANDS}", exile="Kinnan, Bonder Prodigy"))
    assert p is not None and p.features.wins >= 0.8 and not p.after.won and outlet in cast(p)


def test_what_puts_them_into_play_comes_first() -> None:
    """Kinnan's dig before the draw of Thrasios, though that sees more cards."""
    state = at("kinnan", field=f"Kinnan, Bonder Prodigy|Thrasios, Triton Hero|Basalt Monolith|Birds of Paradise|Simic Signet|{KLANDS}")
    engine = riches.endless(kinnan.DECK, state)
    line = riches.dug(state, engine) if engine is not None else None
    assert line is not None and [a.source.name for a in line.steps if a.source is not None][-1] == "Kinnan, Bonder Prodigy"


def test_mana_that_stands_on_the_board_pays_too() -> None:
    p = best("rogthras", at("rogthras", field=f"The Unbeatable Squirrel Girl|{BOARD}", squirrels=4))
    assert p is not None and p.features.wins >= 0.6 and cast(p)[-1] == "Thrasios, Triton Hero"


@pytest.mark.parametrize("field, without", [
    (f"Thrasios, Triton Hero|Nyxbloom Ancient|Grim Monolith|{KLANDS}", FINALE),          # nothing in the library wins
    (f"Thrasios, Triton Hero|Grim Monolith|{KLANDS}", ""),                                # the mana is not endless
    (f"Rhystic Study|Nyxbloom Ancient|Grim Monolith|{KLANDS}", ""),                       # what draws cannot be used
])
def test_no_way_through_the_library(field: str, without: str) -> None:
    ps = plans(at("kinnan", field=field, without=without, exile="Kinnan, Bonder Prodigy"), kinnan.DECK)
    assert not any(p.name == "all it can find" for p in ps)


def test_what_wins_is_not_spent_as_a_tutor() -> None:
    field = f"{BOARD}|Ragavan, Nimble Pilferer|Rograkh, Son of Rohgahh|Faerie Mastermind|Birds of Paradise|Badgermole Cub|Sol Ring|Gaea's Cradle"
    p = best("rogthras", at("rogthras", hand=f"Chord of Calling|{FINALE}", field=field))
    assert p is not None and p.features.wins == 1.0 and "Chord of Calling" in cast(p) and FINALE not in cast(p)


def test_alone_it_may_still_fetch() -> None:
    """With no other tutor it does build the engine: better than to hold it."""
    ps = plans(at("kinnan", hand=FINALE, field=MONOLITH.replace("Birds of Paradise|", "")), kinnan.DECK)
    assert any(FINALE in cast(p) for p in ps)


@pytest.mark.parametrize("hand, other, wins", [
    (f"{FINALE}|Pongify", "Collector Ouphe", True),
    (FINALE, "Collector Ouphe", False),                                                     # nothing to remove it with
    (f"{FINALE}|Swan Song", "Collector Ouphe", False),                                    # and this does not
])
def test_a_lock_is_removed_first(hand: str, other: str, wins: bool) -> None:
    p = best("kinnan", at("kinnan", hand=hand, field=MONOLITH, other=other))
    assert p is not None and (p.certain and p.after.won) == wins
    if wins:
        assert cast(p)[0] == "Pongify" and p.steps[0].targets[0].name == other


def test_no_removal_without_a_lock() -> None:
    p = best("kinnan", at("kinnan", hand=f"{FINALE}|Pongify", field=MONOLITH, other="Birds of Paradise"))
    assert p is not None and p.after.won and "Pongify" not in cast(p)


@pytest.mark.parametrize("x, stopped", [(0, False), (3, False), (4, True), (10, True)])
def test_x_counts_for_what_a_lock_forbids(x: int, stopped: bool) -> None:
    """Five lands: Lavinia lets us cast what costs five, so {X}{G}{G} with X = 3."""
    s = at("rogthras", hand=FINALE, field=LANDS, other="Lavinia, Azorius Renegade")
    assert forbidden(s, "cast", s.hand[0].card, x=x) == stopped
    assert not forbidden(at("rogthras", hand=FINALE, field=LANDS), "cast", s.hand[0].card, x=x)


def test_no_win_that_a_lock_forbids() -> None:
    assert not any(p.after.won for p in plans(at("kinnan", hand=FINALE, field=MONOLITH, other="Lavinia, Azorius Renegade"), kinnan.DECK))
    assert any(p.after.won for p in plans(at("kinnan", hand=FINALE, field=MONOLITH), kinnan.DECK))


def test_a_filter_pays_twice() -> None:
    """The Packbeast asks for mana alone: {2} for green, {2} for blue. The proof took that for one source used twice, and the turn was lost."""
    state = at("kinnan", field="Stonework Packbeast|Mana Vault|Treasure Vault")
    kinnan_cast = next(a for a in actions(state, Wishes(only=frozenset({"Kinnan, Bonder Prodigy"}))) if a.kind is Kind.CAST)
    assert sum(isinstance(s, Tap) and s.source.name == "Stonework Packbeast" for s in kinnan_cast.payment.steps) == 2
    assert refused(state, kinnan_cast) == ""


def test_what_is_tapped_pays_once() -> None:
    state = at("kinnan", field="Birds of Paradise|Mana Vault|Treasure Vault")
    birds = next(t.ref for t in state.me.battlefield if t.card.name == "Birds of Paradise")
    twice = Payment((Tap(birds, 0, "G"), Spend("G"), Tap(birds, 0, "U"), Spend("U")))
    assert not pays(state, cost_of("{G}{U}"), twice)


def test_the_first_play_of_a_turn_is_offered() -> None:
    """Six cards at the risk of an answer, or nothing: so the pilot waited. The first play is worth it alone."""
    state = at("kinnan", hand="Simic Signet|Rhystic Study|Fyndhorn Elves", field=f"Birds of Paradise|{KLANDS}")
    state = replace(state, others=tuple(replace(o, hand_size=5) for o in state.others))
    ps = plans(state, kinnan.DECK)
    turn, first = (next((p for p in ps if p.name == n), None) for n in ("a good turn", "the first of a good turn"))
    assert turn is not None and turn.features.risk > 0
    assert first is not None and first.steps == turn.steps[:len(first.steps)] and len(cast(first)) < len(cast(turn)) and first.features.gain > 0


def test_a_turn_that_is_refused_costs_no_other(monkeypatch: pytest.MonkeyPatch) -> None:
    state = at("kinnan", hand="Simic Signet|Rhystic Study", field=f"Birds of Paradise|{KLANDS}")
    was, asked = goodturn.plan_of, []

    def once(*a: object, **k: object) -> Plan | None:
        if a[3] == "a good turn" and not asked:
            asked.append(a)
            return None
        return was(*a, **k)                                                                                    # type: ignore[arg-type]
    monkeypatch.setattr(goodturn, "plan_of", once)
    assert planner.develop(state, kinnan.DECK) is not None and asked
