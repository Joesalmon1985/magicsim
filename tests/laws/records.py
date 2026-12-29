"""Every own decision of recorded rounds as a case: what a law, the old answers and a pilot can be held against.
The records are not in the repository: LAWS_RUNS names the folder, by default runs/ of the checkout that played them."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any

from .adapter import Case
from .store import facts

ROOT = Path(__file__).resolve().parents[2]
RUNS = Path(os.environ.get("LAWS_RUNS") or ROOT.parent / "CommanderAILab-perfbase" / "runs")
KEEP = ("schema", "game_id", "decision_id", "seat", "player", "turn", "step", "active_player", "context", "game_seq", "decision_type", "message",
        "observation", "legal", "decision")


def files(rounds: tuple[int, ...] = (23, 24)) -> list[str]:
    return [f.as_posix() for r in rounds for f in sorted(RUNS.glob(f"tr-r{r}-*/20*/decisions/seat*.jsonl"))]


def place(file: str) -> str:
    """r24:ia-seen-01:2 - round, cell and seat. Of other games what stands before the cell."""
    m = re.search(r"tr-(r\d+)-([^/]+)/.*seat(\d)\.jsonl$", file) or re.search(r"/([^/]+)-((?:gf|ia)-[^/]+)/.*seat(\d)\.jsonl$", file)
    assert m, file
    return f"{m[1]}:{m[2]}:{m[3]}"


@lru_cache(maxsize=8)
def _game(folder: str) -> list[dict[str, Any]]:
    return json.loads((Path(folder) / "game.json").read_text(encoding="utf-8"))["seats"]


def seat_of(file: str) -> dict[str, Any]:
    folder, n = file.rsplit("/decisions/", 1)[0], int(file[-7])
    seats = _game(folder)
    s = seats[n]
    colours = {c for x in s["commander"].split(" + ") for c in _cards().get(x.strip(), {}).get("identity", "")}
    return {"name": s["name"], "seat": n, "commander": s["commander"], "decklist": s.get("decklist") or [], "identity": "".join(c for c in "WUBRG" if c in colours),
            "opponents": [{"name": x["name"], "commander": x["commander"]} for i, x in enumerate(seats) if i != n], "goldfish": ":gf-" in place(file), **{k: facts()[k] for k in ("texts", "legends", "costs")}}


@lru_cache(maxsize=1)
def _cards() -> dict[str, Any]:
    return json.loads((Path(__file__).parent / "cards.json").read_text(encoding="utf-8"))


def cases(file: str) -> Iterator[Case]:
    """The decisions of one seat in one game. ``before``: those of the same turn, with what was sent."""
    seat, at, before = seat_of(file), place(file), []
    with open(file, encoding="utf-8") as lines:
        for n, line in enumerate(lines, 1):
            r = json.loads(line)
            row = {k: r[k] for k in KEEP if k in r}
            if before and before[-1]["turn"] != row["turn"]:
                before = []
            yield Case(f"{at}:{n}", seat, row, before)
            before = [*before, row]
