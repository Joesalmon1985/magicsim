"""Reads the cases: witnesses and pairs, with their rules texts, card facts and seats put back in place."""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from .adapter import Case

HERE = Path(__file__).parent
HELD = HERE / "held_back"


@dataclass
class Witness:
    id: str
    family: str
    deck: str
    sure: str                                    # high or medium
    expect: dict[str, Any]
    reason: str
    source: str
    case: Case
    failures: list[str] = field(default_factory=list)
    change: str = ""                             # the variation it comes from


def held_back(id: str) -> bool:
    """One quarter of all ids, always the same ones."""
    return int(hashlib.sha256(id.encode()).hexdigest(), 16) % 4 == 0


@lru_cache(maxsize=1)
def _shared() -> tuple[list[str], dict[str, Any], dict[str, Any]]:
    read = lambda n: json.loads((HERE / n).read_text(encoding="utf-8"))          # noqa: E731
    return read("texts.json"), read("cards.json"), read("seats.json")


def _expand(x: Any, texts: list[str]) -> Any:
    if isinstance(x, dict):
        return {k: [texts[i] for i in v] if k == "rules" and isinstance(v, list) else _expand(v, texts) for k, v in x.items()}
    return [_expand(v, texts) for v in x] if isinstance(x, list) else x


@lru_cache(maxsize=1)
def facts() -> dict[str, Any]:
    texts, cards, _ = _shared()
    return {"texts": {n: " ".join(texts[i] for i in c.get("rules", [])) for n, c in cards.items()},
            "rules": {n: [texts[i] for i in c.get("rules", [])] for n, c in cards.items()},
            "legends": {n for n, c in cards.items() if c.get("legendary")}, "costs": {n: c.get("cost", "") for n, c in cards.items()}}


def load(held: bool = False) -> list[Witness]:
    """The open cases, or those held back. The caller may change what it gets."""
    texts, _, seats = _shared()
    out = []
    for name in ("witnesses.jsonl", "pairs.jsonl"):
        for line in ((HELD if held else HERE) / name).read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if "withdrawn" in r:                                     # it judged wrongly; it stays in the file with the reason
                continue
            case = Case(r["id"], {**copy.deepcopy(seats[r["seat"]]), **{k: facts()[k] for k in ("texts", "legends", "costs")}}, _expand(r["row"], texts), _expand(r.get("before", []), texts))
            out.append(Witness(r["id"], r["family"], r["deck"], r["sure"], r["expect"], r["reason"], r["source"], case, r.get("failures", [])))
    return out
