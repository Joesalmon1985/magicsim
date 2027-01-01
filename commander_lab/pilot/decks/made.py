"""Recipes nobody wrote: from combinations that the model has carried out (scripts/combo_proof.py writes data/combos/recipes.json), so that
every deck that holds one can look for its pieces and play it with the same planner as the six decks. A combination that is only described
is not among them."""

from __future__ import annotations

import json
from collections.abc import Iterable
from functools import lru_cache
from itertools import islice, product
from pathlib import Path

from .recipe import Do, ENGINE, Recipe, Together, WIN

DATA = Path(__file__).resolve().parents[3] / "data" / "combos" / "recipes.json"
ENDS, HELPS = 1.0, 0.5                                # as in together.py: it ends the game, or brings us on
WAYS = 6                                              # of one loop, where several cards may take a place
MOST = 8                                              # of one deck: each gets a share of the thinking


def of_row(row: dict) -> Recipe:
    return Recipe(row["name"], {"win": WIN, "engine": ENGINE}[row["aim"]], tuple((n,) for n in row["pieces"]), loop=tuple(Do(**d) for d in row["loop"]),
                  loop_needs=tuple(row["needs"]), until="mana" if row["aim"] == "engine" else "", weight=row["weight"])


@lru_cache(maxsize=1)
def known() -> tuple[Recipe, ...]:
    return tuple(of_row(r) for r in json.loads(DATA.read_text(encoding="utf-8"))["recipes"]) if DATA.exists() else ()


@lru_cache(maxsize=1)
def turning() -> tuple[tuple[str, tuple[tuple[str, ...], ...], float, bool], ...]:
    """Loops that the model has turned, each piece with what may take its place: the pilot turns it again on the board before it is played."""
    said = json.loads(DATA.read_text(encoding="utf-8"))["loops"] if DATA.exists() else []
    return tuple((r["id"], tuple(tuple(p.split("|")) for p in r["pieces"]), ENDS if r["ends"] else HELPS, r.get("bare", False)) for r in said)


def loops_of(names: Iterable[str], bare: bool = False) -> tuple[Together, ...]:
    """The shortest first, those that end the game before others. ``bare``: instead those that are nothing without a card that hurts for each turn."""
    own = frozenset(names)
    return tuple(Together(i, tuple(frozenset({p}) for p in pieces), w) for i, groups, w, b in sorted(turning(), key=lambda r: (len(r[1]), -r[2])) if b is bare
                 for pieces in islice(product(*([p for p in g if p in own] for g in groups)), WAYS))


def ending(loops: Iterable[Together], outlets: frozenset[str]) -> tuple[Together, ...]:
    """A loop that ends nothing by itself, and what may: worth more than the loop alone."""
    return tuple(Together(t.name + " and an end", (*t.groups, outlets), ENDS) for t in loops if t.weight < ENDS and outlets - frozenset().union(*t.groups))


def of_list(names: Iterable[str], besides: Iterable[Recipe] = ()) -> tuple[Recipe, ...]:
    """Those this list has whole, the shortest first; not what ``besides`` does with some of the same cards."""
    own, there = frozenset(names), [(r.aim, r.pieces) for r in besides]
    fit = [r for r in known() if all(g[0] in own for g in r.pieces)
           and not any(aim == r.aim and all(any(p[0] in g for p in r.pieces) for g in pieces) for aim, pieces in there)]
    return tuple(sorted(fit, key=lambda r: (len(r.pieces), -r.weight, r.name))[:MOST])
