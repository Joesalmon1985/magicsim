"""Builds the SCS-001 adviser registry from the category modules and checks it against the catalogue.

``build_registry`` is cached: the registry is immutable card metadata, built once per process.
``coverage`` joins it with ``data/staple/staple-knowledge-v1.toml`` for the coverage matrix and its test.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore

from .framework import Registry

ROOT = Path(__file__).resolve().parents[3]
CATALOGUE = ROOT / "data" / "staple" / "staple-knowledge-v1.toml"
VERSION = "SCS-001"

MODULES = ("mana", "cards", "interaction", "control", "combo", "creatures", "opponent")


@lru_cache(maxsize=1)
def build_registry() -> Registry:
    import importlib
    reg = Registry()
    for m in MODULES:
        try:
            mod = importlib.import_module(f"{__package__}.categories.{m}")
        except ModuleNotFoundError:
            continue
        reg_fn = getattr(mod, "register", None)
        if reg_fn is not None:
            reg_fn(reg)
    return reg


@lru_cache(maxsize=1)
def load_catalogue(path: str | None = None) -> dict[str, Any]:
    p = Path(path) if path else CATALOGUE
    if not p.exists():
        return {"meta": {}, "card": []}
    return tomllib.loads(p.read_text(encoding="utf-8"))


def coverage(path: str | None = None) -> list[dict[str, Any]]:
    reg = build_registry()
    rows = []
    for c in load_catalogue(path).get("card", []):
        r = reg.registration(c["name"])
        rows.append({"name": c["name"], "selection": c.get("selection", []), "game_changer": c.get("game_changer"),
                     "xmage": c.get("xmage"), "adviser": r.adviser.id if r else None,
                     "category": r.category if r else None, "kind": r.kind if r else None,
                     "hooks": sorted(r.adviser.hooks) if r else [], "summary": r.summary if r else ""})
    return rows
