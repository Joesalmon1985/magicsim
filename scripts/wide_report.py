"""What a wide round shows (train_round.py --layout wide; docs/pool/BASELINE.md): wins of each version of the focal pilot on the same deals.

    python scripts/wide_report.py tr-w01 tr-w01r [--versions ABC] [--runs runs] [--out figures.json]

A later round named after the first replaces whole deals of it: those that were played again because the harness spoiled them, or that another
version played as well. Only deals that every version has finished are compared, and how each game ended is told, so that nothing is left out
in silence."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from duel_report import by_chance, result
from focal_report import head, row, share, wilson

BRACKETS = ("B2", "B3", "B4", "B5", "cEDH")
Game = dict[str, Any]


def bracket(deck: str) -> str:
    return next(b for b in BRACKETS if deck.startswith(b))


def joined(rounds: list[list[Game]]) -> dict[str, dict[str, Game]]:
    """The deals by version. A version of a deal played later stands for the earlier one."""
    deals: dict[str, dict[str, Game]] = defaultdict(dict)
    for games in rounds:
        for g in games:
            if g["state"] != "open" or g["version"] not in deals[g["deal"]]:
                deals[g["deal"]][g["version"]] = g
    return deals


def played(runs: Path, round_id: str) -> list[Game]:
    out = []
    for g in json.loads((runs / round_id / "manifest.json").read_text(encoding="utf-8"))["games"]:
        x = result(runs, g)
        deck = x["seats"][x["focal"]]
        out.append(x | {"deck": deck, "win": x["winner"] == deck, "round": round_id})
    return out


def written(deals: dict[str, dict[str, Game]], versions: str) -> tuple[list[str], dict[str, Any]]:
    whole = {d: v for d, v in deals.items() if all(x in v and v[x]["state"] != "open" for x in versions)}
    sets = list(whole.values())
    out = [f"{len(whole)} of {len(deals)} deals finished by all of {', '.join(versions)}. One seat in four wins a quarter of the games if all play alike.", ""]
    out += head("bracket of the focal deck", "deals", *(f"{v} wins" for v in versions))
    for b in (*BRACKETS, "all"):
        some = [s for s in sets if b in ("all", bracket(s[versions[0]]["deck"]))]
        out.append(row(b, len(some), *(f"{share(k := sum(s[v]['win'] for s in some), len(some))}, likely {wilson(k, len(some))} %" for v in versions)))
    pairs = {}
    out += ["", *head("pair", "only the first won", "only the second won", "chance of so much between equals")]
    for i, one in enumerate(versions):
        for two in versions[i + 1:]:
            down, up = (sum(s[a]["win"] and not s[b]["win"] for s in sets) for a, b in ((one, two), (two, one)))
            pairs[one + two] = [down, up, round(by_chance(up, down), 3)]
            out.append(row(f"{one} and {two}", down, up, f"{by_chance(up, down):.2f}"))
    out += ["", *head("how the games ended", *versions)]
    ends = {v: Counter(str(s[v]["why"]) for s in sets) for v in versions}
    out += [row(w, *(ends[v][w] for v in versions)) for w in sorted({w for c in ends.values() for w in c})]
    seats = {v: Counter("no winner" if s[v]["winner"] not in s[v]["seats"] else (s[v]["seats"].index(s[v]["winner"]) - s[v]["focal"]) % 4 for s in sets) for v in versions}
    out += ["", *head("winner's seat, counted from the focal one", *versions)]
    out += [row({0: "the focal seat", 1: "next to play", 2: "opposite", 3: "played before it"}.get(k, k), *(seats[v][k] for v in versions)) for k in (0, 1, 2, 3, "no winner")]
    lost = sorted((s[versions[0]]["deal"], [v for v in versions if s[v]["win"]]) for s in sets if len({s[v]["win"] for v in versions}) > 1)
    out += ["", "Deals that not all versions won or lost alike: " + ", ".join(f"{d} ({''.join(w)})" for d, w in lost) + "."]
    return out, {"deals": len(whole), "wins": {v: sum(s[v]["win"] for s in sets) for v in versions}, "pairs": pairs,
                 "won_by": {d: "".join(v for v in versions if s[v]["win"]) for d, s in whole.items()}}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("rounds", nargs="+")
    ap.add_argument("--versions", default="ABC")
    ap.add_argument("--runs", type=Path, default=Path("runs"))
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    lines, figures = written(joined([played(a.runs, r) for r in a.rounds]), a.versions)
    print("\n".join(lines))
    if a.out:
        a.out.write_text(json.dumps(figures, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
