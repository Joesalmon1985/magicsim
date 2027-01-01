"""The matched games of the specialist parity programme (docs/briefs/specialist-parity-1jan.md; played by train_round.py --layout parity).

Each of the six cEDH decks sits in the focal seat of 48 deals, twelve of each kind: interactive or goldfish, seen before or unseen. A deal is played once
by each version (A = the deck's own specialist; the others are frozen builds of D), and nothing but the pilot of the focal seat differs. The others at the table
are the specialists of their decks; in a goldfish game they do nothing."""

from __future__ import annotations

import random
from collections import Counter
from typing import Any, Callable

PER_KIND = 12                                              # deals for each deck and kind: three in every seat
BASE = 36                                                  # unseen deals: draws of Random(seed * 100 + 36)
GROUPS = (("ia", "seen"), ("ia", "fresh"), ("gf", "seen"), ("gf", "fresh"))


def seen_deals(known: list[dict[str, Any]], decks: list[str], per_seat: int, rng: random.Random) -> dict[tuple[str, int], list[dict[str, Any]]]:
    """``per_seat`` earlier deals for every deck in every seat, no deal twice: the rarest place chooses first."""
    left = {d["game_seed"]: d for d in known if sorted(set(d["seat_decks"])) == sorted(d["seat_decks"]) and set(d["seat_decks"]) <= set(decks)}
    got: dict[tuple[str, int], list[dict[str, Any]]] = {(d, s): [] for d in decks for s in range(4)}
    while any(len(v) < per_seat for v in got.values()):
        fits = {p: [g for g, d in left.items() if d["seat_decks"][p[1]] == p[0]] for p, v in got.items() if len(v) < per_seat}
        place = min(fits, key=lambda p: (len(fits[p]) / (per_seat - len(got[p])), decks.index(p[0]), p[1]))
        if not fits[place]:
            raise SystemExit(f"not enough earlier deals with {place[0]} in seat {place[1]}")
        got[place].append(left.pop(rng.choice(sorted(fits[place]))))
    return got


def cells(seed: int, decks: list[str], earlier: dict[str, list[dict[str, Any]]], used: set[int], versions: str, kinds: dict[str, tuple[str, str | None]],
          draws: Callable[[int, int], list[int]], deal_cell: Callable[..., dict[str, Any]], unseen_only: bool = False) -> list[dict[str, Any]]:
    """``kinds``: version -> (pilot kind, frozen build). ``unseen_only``: a validation, every deal from the draws of ``seed``."""
    base, rng = seed * 100 + BASE, random.Random(seed * 100 + BASE)
    groups = [(m, "fresh") for m, _ in GROUPS] if unseen_only else list(GROUPS)
    new = draws(base, PER_KIND * len(decks) * sum(k == "fresh" for _, k in groups))
    if len(set(new)) != len(new) or set(new) & used:
        raise SystemExit(f"unseen deals already played: {sorted(set(new) & used)}; register another seed")
    seeds, met = iter(enumerate(new)), Counter[tuple[str, str]]()
    seen = {} if unseen_only else {m: seen_deals(earlier[m], decks, PER_KIND // 4, rng) for m in ("ia", "gf")}
    deals = []
    for g, (mode, kind) in enumerate(groups):
        for n in range(PER_KIND):
            for deck in decks:
                seat = (n + decks.index(deck) + g) % 4
                if kind == "seen":
                    d = seen[mode][deck, seat].pop()
                    pod, game, origin = list(d["seat_decks"]), d["game_seed"], d["origin"]
                else:
                    others = sorted((x for x in decks if x != deck), key=lambda x: (met[deck, x], rng.random()))[:3]
                    met.update((deck, x) for x in others)
                    pod = rng.sample(others, 3)
                    pod.insert(seat, deck)
                    k, game = next(seeds)
                    origin = {"seed": base, "draw": k}
                deals.append((n, f"{mode}-{kind}{g if unseen_only else ''}-{deck}-{n + 1:02d}", mode, kind, seat, pod, game, origin))
    out = []
    for i, (_, name, mode, kind, seat, pod, game, origin) in enumerate(sorted(deals, key=lambda x: x[0])):     # what is played when time runs out is even
        turn = i % len(versions)
        for v in versions[turn:] + versions[:turn]:
            pilot, build = kinds[v]
            pilots = [pilot if s == seat else "inert" if mode == "gf" else "old" for s in range(4)]
            cell = deal_cell(f"{name}-{v}", f"{mode}-{kind}", mode, kind, list(pod), list(pod), game, origin)
            out.append(cell | {"deal": name, "pilots": pilots, "seat_builds": [build if s == seat else None for s in range(4)], "focal": seat, "version": v,
                               "tables": "goldfish" if mode == "gf" else "specialists"})
    if len({c["game_seed"] for c in out}) * len(versions) != len(out):
        raise SystemExit("a deal would serve twice in this round")
    return out
