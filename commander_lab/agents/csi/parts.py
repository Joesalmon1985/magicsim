"""Which of the shared parts of brief v9 are switched on: configs/agents/parts.toml, or COMMANDER_LAB_PARTS for one run.

One setting for the whole process, read once: many readers of a card are cached by its name, so two pilots in one process could
not differ. To compare, run the other side in its own process (a frozen build, or the same build with the variable set).
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

FILE = Path(__file__).resolve().parents[3] / "configs" / "agents" / "parts.toml"
VARIABLE = "COMMANDER_LAB_PARTS"


def read(text: str, variable: str = "") -> dict[str, bool]:
    out = {k: v for k, v in tomllib.loads(text)["parts"].items()}
    for item in filter(None, (x.strip() for x in variable.split(","))):
        name, _, value = item.partition("=")
        if name not in out or value not in ("on", "off"):
            raise ValueError(f"{VARIABLE}: '{item}' is not one of {', '.join(out)} with =on or =off")
        out[name] = value == "on"
    return out


ON = read(FILE.read_text(encoding="utf-8"), os.environ.get(VARIABLE, ""))


def on(name: str) -> bool:
    return ON[name]
