"""The wide matched comparison over the deck pool (docs/pool/BASELINE.md): every playable deck once in each pass as the focal deck.

A deal (cards, seats, three other decks and their pilots) is fixed beforehand and played once by each version of the focal pilot, so only that
seat's pilot differs. The other decks come from the same bracket, or two of the four from the one next to it (B2 B3 B4 B5 cEDH; cEDH never meets
B4). Pilots of the others: for one of the six decks its own old pilot, for all else the general pilot, which is also what stands in for "the old
pilot" where there is none."""

from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

LADDER = ("B2", "B3", "B4", "B5", "cEDH")
SIX = {"cEDH-kinnan": "Kinnan", "cEDH-rogthras": "RogThras", "cEDH-sisay": "Sisay", "cEDH-blue-farm": "BlueFarm", "cEDH-rogsi": "RogSi", "cEDH-hashaton": "Hashaton"}
GENERAL = {"box": "configs/agents/generalist-v1-pool.toml", "all": "configs/agents/generalist-v1-all.toml"}     # the same pilot; the second knows the cards of both sets
SETS = {"box": ("decks.json",), "all": ("decks.json", "generic.json")}               # data/pool: the first set alone, or with the 126 generic decks
BUILDS = {"A": None, "B": "v11-a", "C": "v11-c", "D": "d-4", "E": "d-5", "F": "d-6", "G": "d-7", "W": "d-7w", "J": "d-8", "K": "d-8x", "L": "d-9", "M": "d-10", "N": "d-11", "P": "d-11h", "Q": "d-12", "R": "d-12h", "S": "d-13", "H": "d-5h"}                     # A: the pilots before the new ones, from this work tree, where they never change. E and F: D as frozen next. H: the same with later turns looked at
WIDE_BASE = 60
TURNS = {"B2": 120, "B3": 120, "B4": 100}                            # of all players together; the rest keep the 60 of the base config


def pool(root: Path, which: str = "box") -> dict[str, dict]:
    """The decks by seat name, those that the engine refuses left out."""
    decks = [d for f in SETS[which] for d in json.loads((root / "data" / "pool" / f).read_text(encoding="utf-8"))["decks"]]
    return {seat_name(d["id"]): d for d in decks if "unsupported" not in d}


def seat_name(deck: str) -> str:
    bracket, slug = deck.split("-", 1)
    return (bracket + "".join(w.capitalize() for w in slug.split("-") if w != "and"))[:14]          # as long as XMage allows


def old_kind(d: dict) -> str:
    return "old" if d["id"] in SIX else "general"


def is_generic(d: dict) -> bool:
    return d["id"].split("-")[1] == "g"


def pods(decks: dict[str, dict], passes: int, rng: random.Random, focal: frozenset[str] | None = None) -> list[tuple[str, list[str], int]]:
    """(focal deck, the three others, the focal seat), pass by pass, brackets mixed, everybody met as evenly as can be.
    ``focal``: the decks that take the focal seat; all, if none are named."""
    met, seen, out = Counter(), Counter(), []
    for k in range(passes):
        order = []
        for b in LADDER:
            names = [n for n, d in decks.items() if d["bracket"] == b and (focal is None or n in focal)]
            rng.shuffle(names)
            order += [((i + rng.random()) / len(names), n) for i, n in enumerate(names)]
        for i, (_, name) in enumerate(sorted(order)):
            b = decks[name]["bracket"]
            near = [x for x in LADDER if abs(LADDER.index(x) - LADDER.index(b)) == 1 and {x, b} != {"B4", "cEDH"}]
            other = near[(i + k) % len(near)] if (i + k) % 3 == 2 else b
            chosen: list[str] = []
            for want in (b, other, other):
                kinds = {decks[x]["kind"] for x in (name, *chosen)}
                own = {tuple(decks[x]["commanders"]) for x in (name, *chosen)}
                free = [x for x, d in decks.items() if d["bracket"] == want and x != name and x not in chosen and tuple(d["commanders"]) not in own
                        and not any(x in y or y in x for y in (name, *chosen))]
                chosen.append(min(free, key=lambda x: (met[frozenset((name, x))], seen[x], decks[x]["kind"] in kinds, rng.random())))
            for x in chosen:
                met[frozenset((name, x))] += 1
                seen[x] += 1
            rng.shuffle(chosen)
            out.append((name, chosen, (i + k) % 4))
    return out


def cells(root: Path, seed: int, passes: int, versions: str, used: set[int], cell, which: str = "box") -> list[dict]:
    """``which``: "all" gives the generic decks the focal seat, against the whole pool; "box" is the first set among itself."""
    decks, base = pool(root, which), seed * 100 + WIDE_BASE
    focal = frozenset(n for n, d in decks.items() if is_generic(d)) if which == "all" else frozenset(decks)
    from commander_lab.held_out import draws
    plan = pods(decks, passes, random.Random(base), focal)
    seeds = draws(base, len(plan))
    if len(set(seeds)) != len(seeds) or set(seeds) & used:
        raise SystemExit("some of these deals have been played; register another seed")
    out = []
    for n, (name, others, seat) in enumerate(plan):
        names = [*others[:seat], name, *others[seat:]]
        b = decks[name]["bracket"]
        turn = n % len(versions)
        for v in versions[turn:] + versions[:turn]:
            pilots = [old_kind(decks[x]) for x in names]
            pilots[seat] = old_kind(decks[name]) if v == "A" else "new"
            builds = [BUILDS.get(v, v) if s == seat and v != "A" else None for s in range(4)]
            deal = f"p{n // len(focal) + 1}-{n + 1:03d}-{name}"
            c = cell(f"{deal}-{v}", f"pass{n // len(focal) + 1}", "ia", "fresh", list(names), list(names), seeds[n], {"seed": base, "draw": n})
            c |= {"deal": deal, "pilots": pilots, "seat_builds": builds, "focal": seat, "version": v, "tables": "+".join(sorted({decks[x]["bracket"] for x in names}))}
            out.append(c | ({"max_turns": TURNS[b]} if b in TURNS else {}))
    return out
