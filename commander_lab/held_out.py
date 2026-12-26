"""Deals that no development tool may use: the tournaments' (until their seed is spent) and reserved human games.

The only source is the seed register, docs/cedh/seeds.md: a table row whose use begins with "tournament" names a tournament
seed R, whose deals are the first 60 draws of Random(R*100 + 90) (scripts/train_round.py, layout eval60), one that begins with
"validation" the first 96 of Random(R*100 + 95) (layout val192); a row whose use
begins with "reserved human" names game seeds themselves, or a base seed whose games are its draws. Such a row is closed until its state begins with "spent".
A tool that picks deals calls ``refuse(game_seeds, "what for")`` before it uses them, and ``refuse_run(name)`` before it opens
a run by name: runs whose folder begins with "human-" are never opened, whatever the register says.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

REGISTER = Path(__file__).resolve().parents[1] / "docs" / "cedh" / "seeds.md"
TOURNAMENT_BASE = 90
TOURNAMENT_GAMES = 60
VALIDATION_BASE = 95       # a validation round (layout val192): 48 goldfish, then 48 interactive deals
VALIDATION_GAMES = 96
CLOSED_RUNS = ("human-",)


class HeldOut(ValueError):
    pass


@dataclass(frozen=True)
class Row:
    seeds: tuple[int, ...]
    games: int
    use: str
    state: str

    @property
    def spent(self) -> bool:
        return self.state.lower().startswith("spent")

    @property
    def kind(self) -> str:
        u = self.use.lower()
        return "tournament" if u.startswith("tournament") else "validation" if u.startswith("validation") else "human" if u.startswith("reserved human") else "other"


def register(path: Path | None = None) -> list[Row]:
    """Every row of the register's tables that names whole numbers as seeds."""
    out = []
    for line in (path or REGISTER).read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) != 4:
            continue
        seeds = tuple(int(x) for x in re.findall(r"\d+", re.sub(r"\(.*?\)", "", cells[0])))
        if seeds:
            games = re.match(r"\d+", cells[1])
            out.append(Row(seeds, int(games.group()) if games else 0, cells[2], cells[3]))
    return out


def draws(base: int, n: int) -> list[int]:
    rng = random.Random(base)
    return [rng.randrange(2**31) for _ in range(n)]


def tournament_deals(seed: int) -> list[int]:
    """The game seeds of the tournament with registered seed R, in order."""
    return draws(seed * 100 + TOURNAMENT_BASE, TOURNAMENT_GAMES)


def validation_deals(seed: int) -> list[int]:
    """The unseen game seeds of the validation round with registered seed R, in order."""
    return draws(seed * 100 + VALIDATION_BASE, VALIDATION_GAMES)


def closed_deals(rows: list[Row] | None = None) -> dict[int, str]:
    """Game seed -> whose it is, for every closed deal."""
    out: dict[int, str] = {}
    for r in register() if rows is None else rows:
        if r.spent or r.kind == "other":
            continue
        for s in r.seeds:
            if r.kind in ("tournament", "validation"):
                out.update({g: f"{r.kind} seed {s}" for g in (tournament_deals if r.kind == "tournament" else validation_deals)(s)})
            else:
                rng = random.Random(s)
                out.update({g: f"reserved human games, seed {s}" for g in [s, *(rng.randrange(2**31) for _ in range(r.games))]})
    return out


def refuse(game_seeds: Iterable[int], purpose: str, rows: list[Row] | None = None) -> None:
    """Raise HeldOut when a deal is closed."""
    closed = closed_deals(rows)
    bad = sorted({(closed[g], g) for g in game_seeds if g in closed})
    if bad:
        raise HeldOut(f"{purpose}: held-out deals may not be used ({len(bad)}, the first is {bad[0][1]} of {bad[0][0]}; docs/cedh/seeds.md)")


def refuse_run(name: str, purpose: str = "this tool") -> None:
    if name.startswith(CLOSED_RUNS):
        raise HeldOut(f"{purpose}: {name} is a reserved human game and stays closed")
