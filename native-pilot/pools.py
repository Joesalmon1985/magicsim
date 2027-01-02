"""Writes data/native/pools.tsv: what decks are made of, for guessing what an opponent may hold (commanders, bracket, cards; a deck a line).

    python native-pilot/pools.py

From every list in decks/benchmark. The pilot never uses the lists that have the same commander as the opponent it is guessing about: its guess comes from
decks of like colours that hold the cards it has already seen, never from the opponent's own list."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(f: Path) -> tuple[list[str], list[str]]:
    parts: dict[str, list[str]] = {"commander": [], "deck": []}
    at = "deck"
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.lower().rstrip(":") in ("commander", "commanders", "deck", "main", "mainboard"):
            at = "commander" if line.lower().startswith("commander") else "deck"
        elif m := re.match(r"(\d+)x?\s+(.+?)(?:\s+\([A-Z0-9]+\).*)?$", line):
            parts[at] += [m[2]] * int(m[1])
    return parts["commander"], parts["deck"]


def main() -> None:
    lines = []
    for f in sorted((ROOT / "decks/benchmark").rglob("*.txt")):
        who, cards = read(f)
        kind = f.parent.name if f.parent.name in ("B2", "B3", "B4", "B5", "cEDH") else "cEDH" if "cedh" in f.parent.name else ""
        if who and kind and len(cards) + len(who) == 100:
            lines.append("\t".join(("|".join(who), kind, "|".join(cards))))
    out = ROOT / "data/native/pools.tsv"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(len(lines), "decks")


if __name__ == "__main__":
    main()
