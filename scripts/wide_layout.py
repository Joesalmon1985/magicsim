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
GENERAL = "configs/agents/generalist-v1-pool.toml"
BUILDS = {"A": None, "B": "v11-a", "C": "v11-c", "D": "d-1"}                     # A: the pilots before the new ones, from this work tree, where they never change
WIDE_BASE = 60
TURNS = {"B2": 120, "B3": 120, "B4": 100}                            # of all players together; the rest keep the 60 of the base config


def pool(root: Path) -> dict[str, dict]:
    """The decks by seat name, those that the engine refuses left out."""
    decks = json.loads((root / "data" / "pool" / "decks.json").read_text(encoding="utf-8"))["decks"]
    return {seat_name(d["id"]): d for d in decks if "unsupported" not in d}


def seat_name(deck: str) -> str:
    bracket, slug = deck.split("-", 1)
    return (bracket + "".join(w.capitalize() for w in slug.split("-") if w != "and"))[:14]          # as long as XMage allows


def old_kind(d: dict) -> str:
    return "old" if d["id"] in SIX else "general"


def pods(decks: dict[str, dict], passes: int, rng: random.Random) -> list[tuple[str, list[str], int]]:
    """(focal deck, the three others, the focal seat), pass by pass, brackets mixed, everybody met as evenly as can be."""
    met, seen, out = Counter(), Counter(), []
    for k in range(passes):
        order = []
        for b in LADDER:
            names = [n for n, d in decks.items() if d["bracket"] == b]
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


def cells(root: Path, seed: int, passes: int, versions: str, used: set[int], cell) -> list[dict]:
    decks, base = pool(root), seed * 100 + WIDE_BASE
    from commander_lab.held_out import draws
    plan = pods(decks, passes, random.Random(base))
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
            deal = f"p{n // len(decks) + 1}-{n + 1:03d}-{name}"
            c = cell(f"{deal}-{v}", f"pass{n // len(decks) + 1}", "ia", "fresh", list(names), list(names), seeds[n], {"seed": base, "draw": n})
            c |= {"deal": deal, "pilots": pilots, "seat_builds": builds, "focal": seat, "version": v, "tables": "+".join(sorted({decks[x]["bracket"] for x in names}))}
            out.append(c | ({"max_turns": TURNS[b]} if b in TURNS else {}))
    return out
