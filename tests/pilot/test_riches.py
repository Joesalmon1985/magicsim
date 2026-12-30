"""Endless mana is used, a finish is found with the least X, and an attack that kills everybody is an attack on everybody."""

import re
import tomllib
from collections import Counter
from pathlib import Path

import pytest
from desk import fixture

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.actions import Wishes
from commander_lab.pilot.model.state import State, Thing, replace
from commander_lab.pilot.tactics.combat import strike
from commander_lab.pilot.tactics.plan import Aim
from commander_lab.pilot.tactics.planner import plans
from commander_lab.pilot.tactics.turns import WAYS, some_of_each

ENGINE = ("Kinnan, Bonder Prodigy", "Basalt Monolith")
LANDS = ("Forest", "Forest", "Island")


def position(hand: tuple[str, ...], board: tuple[str, ...], life: int = 40, walls: int = 0, **more) -> tuple[State, object]:
    state, deck, commanders = fixture("kinnan_chord")
    def things(names: tuple[str, ...], where: str) -> tuple[Thing, ...]:
        return tuple(Thing(f"{where}{k}", find(n)) for k, n in enumerate(names))
    unseen = frozenset(deck) - {*hand, *board, *commanders}
    me = replace(state.me, battlefield=things(board, "b"), graveyard=(), command=(), hand_size=len(hand), library_size=len(unseen))
    others = tuple(replace(o, life=life, battlefield=things(("Elvish Mystic",) * walls, o.name)) for o in state.others)
    base = dict(me=me, others=others, hand=things(hand, "h"), stack=(), pool="", step="PRECOMBAT_MAIN", unseen=unseen)
    return replace(state, **{**base, **more}), deck_of(tuple(commanders))


def wins(state: State, deck: object) -> list:
    return [p for p in plans(state, deck) if p.aim is Aim.WIN]                                        # type: ignore[arg-type]


@pytest.mark.parametrize("bodies", [("Thrasios, Triton Hero", "Elvish Mystic"), ("Elvish Mystic", "Birds of Paradise", "Fyndhorn Elves")])
def test_endless_mana_and_a_finale_win(bodies: tuple[str, ...]) -> None:
    state, deck = position(("Finale of Devastation",), (*ENGINE, *LANDS, *bodies))
    found = wins(state, deck)
    assert found and found[0].certain
    cast = found[0].steps[[str(s).startswith("cast Finale") for s in found[0].steps].index(True)]
    assert 34 <= cast.x <= 40


def test_not_after_combat_and_not_without_enough_bodies() -> None:
    state, deck = position(("Finale of Devastation",), (*ENGINE, *LANDS, "Thrasios, Triton Hero", "Elvish Mystic"))
    assert not wins(replace(state, step="POSTCOMBAT_MAIN"), deck)
    state, deck = position(("Finale of Devastation",), (*ENGINE, *LANDS, "Elvish Mystic"), walls=2)
    assert not wins(state, deck)


@pytest.mark.parametrize("engine", [ENGINE, ("Kinnan, Bonder Prodigy",)])
def test_endless_mana_is_used(engine: tuple[str, ...]) -> None:
    """A big spell is cast from the loop, and only from it."""
    state, deck = position(("Consecrated Sphinx",), (*engine, "Island", "Island"), lands_played=1)
    cast = any("cast Consecrated Sphinx" in str(s) for p in plans(state, deck) for s in p.steps)      # type: ignore[arg-type]
    assert cast == (engine == ENGINE)


@pytest.mark.parametrize("life, walls, power, kills", [(5, 0, 5, True), (6, 0, 5, False), (5, 1, 5, False)])
def test_an_attack_that_kills_everybody(life: int, walls: int, power: int, kills: bool) -> None:
    state, _ = position((), ("Elvish Mystic",) * 3, life=life, walls=walls)
    state = state.with_me(battlefield=tuple(replace(t, power=power) for t in state.me.battlefield))
    got = strike(state)
    assert bool(got) == kills
    if kills:
        assert {name for _, name in got} == {o.name for o in state.others}
        assert len({i for group, _ in got for i in group}) == 3


def test_a_creature_that_came_this_turn_does_not_attack() -> None:
    state, _ = position((), ("Elvish Mystic",) * 3, life=5)
    ours = tuple(replace(t, power=5, sick=k == 0) for k, t in enumerate(state.me.battlefield))
    assert not strike(state.with_me(battlefield=ours))


HERE = Path(__file__).parent


@pytest.mark.parametrize("path", sorted((HERE / "positions").glob("*.toml")), ids=lambda p: p.stem)
def test_a_position_takes_only_cards_of_its_deck(path: Path) -> None:
    """The engine stops without a word to us when a card is asked for that the deck does not hold."""
    position = tomllib.loads(path.read_text(encoding="utf-8"))
    folders = [HERE.parents[1] / "decks" / "benchmark" / d for d in ("cedh-pod-v1", "cedh-six-v1")]
    found = {p.stem: p for d in folders for p in d.glob("*.txt")}
    for seat, zones in position["position"].items():
        lines = re.findall(r"^(\d+) (.+?)\s*$", found[seat.lower()].read_text(encoding="utf-8"), re.M)
        deck = Counter({name: int(n) for n, name in lines})
        asked = Counter(c for zone in ("hand", "battlefield", "graveyard", "library") for c in zones.get(zone, ()))
        assert not asked - deck


def test_a_card_with_many_targets_leaves_room_for_the_others() -> None:
    state, _ = position(("Pongify", "Sol Ring"), ("Island",), walls=80)
    ways = Counter(a.source.name for a in some_of_each(state, Wishes(payments=1)))
    assert ways["Sol Ring"] == 1 and 1 < ways["Pongify"] <= WAYS


def test_no_turn_ends_with_an_empty_library() -> None:
    """The last card is not drawn for its own sake: the next draw would lose the game."""
    def draws(library: int) -> bool:
        state, deck = position((), (*ENGINE, "Prophet of Distortion"), lands_played=1)
        state = replace(state, me=replace(state.me, library_size=library))
        return any("Prophet of Distortion draw" in str(s) for p in plans(state, deck) for s in p.steps)    # type: ignore[arg-type]
    assert draws(40) and not draws(1)


@pytest.mark.parametrize("lands", [("Forest", "Island"), ("Forest", "Island", "Breeding Pool", "Tropical Island"), ("Breeding Pool", "Tropical Island", "Waterlogged Grove")])
@pytest.mark.parametrize("more", [(), ("Rhystic Study",)])
def test_an_engine_gets_its_colours_before_it_digs(lands: tuple[str, ...], more: tuple[str, ...]) -> None:
    """What makes the mana of any colour is in hand: with it the dig goes on, without it two lands end it."""
    state, deck = position(("Stonework Packbeast", *more), (*ENGINE, *lands))
    dig = next(p for p in plans(state, deck) if p.name == "all it can find")
    names = [a.source.name for a in dig.steps if a.source is not None and a.kind.value == "cast" or a.ability == "dig"]
    assert names == ["Stonework Packbeast", "Kinnan, Bonder Prodigy"]
