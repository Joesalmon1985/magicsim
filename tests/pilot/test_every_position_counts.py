"""What the search leaves out is never part of a win. The judge is the same search with nothing left out and ten times the limits:
where it wins, some recipe of the deck wins in the search as we play it (a win may not need all the pieces of its own). The hands are drawn at random around the pieces of each recipe, not chosen."""

from random import Random

import pytest
from test_model import at

from commander_lab.pilot.cards import TABLE, find
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.decks.recipe import WIN, Deck, Recipe
from commander_lab.pilot.model.state import State
from commander_lab.pilot.tactics import bound, facts, planner, search

WINS = [(d, r) for d in DECKS for r in d.recipes if r.aim == WIN]
MANA = sorted(n for n, c in TABLE.items() if facts.makes(c) and c.value <= 2 and c.identity <= {"U", "B", "R"} and not c.is_creature)
SEEKERS = sorted(n for n, c in TABLE.items() if any(facts.searches(c)) and c.value <= 2 and c.identity <= {"U", "B"} and not c.is_land)
SEEDS = range(4)


def dealt(r: Recipe, seed: int) -> State:
    """Most pieces in hand, for one perhaps a card that finds it, and mana."""
    rng = Random(f"{r.name}:{seed}")
    pieces = [rng.choice(g) for g in r.pieces]
    away = rng.choice(pieces) if rng.random() < 0.6 else ""
    hand = [n for n in pieces if n != away] + ([rng.choice(SEEKERS)] if away else []) + rng.sample(MANA, 3)
    field = rng.sample([n for n in MANA if find(n).is_permanent], 4) + ["Underground Sea", "Volcanic Island"]
    grave = rng.sample(sorted(TABLE), 8)
    return at("|".join(hand), "|".join(field), grave="|".join(grave), unseen="|".join([*r.also, *([away] if away else []), "Badlands", "Ponder", "Opt", "Snap"]),
              step="PRECOMBAT_MAIN")


def wins(state: State, deck: Deck, r: Recipe, **limits: int) -> bool:
    p = planner.of_recipe(planner.in_order(state), deck, r, **limits)
    return p is not None and p.certain and p.after.won


@pytest.mark.parametrize("deck, r", WINS, ids=lambda x: x.name)
def test_what_the_plain_search_wins_is_won(deck: Deck, r: Recipe, monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as plainly:
        plainly.setattr(bound, "enough", lambda *a: True)
        plainly.setattr(search, "_useful", lambda state, w, pieces, found: found)
        plainly.setattr(search, "_for_nothing", lambda state, a: False)
        plainly.setattr(search, "_brings", lambda state: True)
        won = [seed for seed in SEEDS if wins(dealt(r, seed), deck, r, nodes=4000, tries=6000)]
    lost = [seed for seed in won if not any(wins(dealt(r, seed), deck, q) for q in (r, *(q for d, q in WINS if d is deck and q is not r)))]
    assert not lost, f"{r.name}: {len(lost)} of {len(won)} wins"
