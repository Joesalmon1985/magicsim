"""Print the engine's text of cards, or the cards of a list of decks that nobody has described yet."""

import sys
from pathlib import Path

from . import TABLE
from .generic import catalogue

DECKS = Path(__file__).resolve().parents[3] / "decks" / "benchmark"


def deck_names() -> list[str]:
    names = set()
    for f in [*DECKS.glob("cedh-pod-v1/*.txt"), *DECKS.glob("cedh-six-v1/*.txt")]:
        for line in f.read_text(encoding="utf-8").splitlines():
            count, _, rest = line.replace("SB:", "").strip().partition(" ")
            if count.isdigit():
                names.add(rest.split("] ")[-1].strip())
    return sorted(names)


def main(names: list[str]) -> None:
    if not names:
        missing = [n for n in deck_names() if n not in TABLE]
        print(f"{len(TABLE)} described, {len(missing)} of {len(deck_names())} missing:", "; ".join(missing))
    for n in names:
        row = catalogue().get(n)
        if row is None:
            print(f"{n}: not in the catalogue")
            continue
        print(f"{n}  {row['mana_cost']}  {' '.join([*row['supertypes'], *row['types']])} - {' '.join(row['subtypes'])}"
              f"  {row['power']}/{row['toughness']}")
        for r in row["rules"]:
            print("   ", r)


if __name__ == "__main__":
    main(sys.argv[1:])
