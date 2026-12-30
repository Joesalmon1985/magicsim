"""Were the games of a set the same but for the focal pilot? python scripts/focal_check.py tr-f01 [--runs runs]

For every whole set: each seat's build as the game recorded it, and the engine's own log of the three games side by side: how far they are
the same, and who acts in the first line that differs. That may only be the focal seat, or somebody answering it."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from duel_report import result  # noqa: E402

IDS = re.compile(r"\s*\[[0-9a-f]+\]|<[^>]*>")


def told(folder: str) -> list[str]:
    rows = (json.loads(x) for x in open(Path(folder) / "privileged" / "server_game_events.jsonl", encoding="utf-8"))
    return [IDS.sub("", str(r["message"])) for r in rows if r["type"] == "game_action"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    a = ap.parse_args()
    m = json.loads((a.runs / a.round / "manifest.json").read_text(encoding="utf-8"))
    sets: dict[str, dict[str, dict]] = defaultdict(dict)
    for g in m["games"]:
        r = result(a.runs, g)
        if r["state"] == "played":
            sets[g["deal"]][g["version"]] = r
    who: Counter = Counter()
    wrong = []
    for deal, s in sets.items():
        for v, g in s.items():
            said = json.loads((Path(g["dir"]) / "agents.json").read_text(encoding="utf-8"))
            for i, b in enumerate(g["seat_builds"]):
                got = str((said.get(str(i)) or {}).get("build") or "this tree")        # not recorded where no seat has a build
                if got != b and not (b is None and got.startswith("this tree")):
                    wrong.append(f"{g['cell']} seat {i}: build {got}, meant {b}")
        for x, y in (("A", "B"), ("B", "C")):
            if x in s and y in s:
                one, two = told(s[x]["dir"]), told(s[y]["dir"])
                k = next((i for i, (p, q) in enumerate(zip(one, two)) if p != q), min(len(one), len(two)))
                line = (one[k] if k < len(one) else "") + " / " + (two[k] if k < len(two) else "")
                focal = s[x]["seats"][s[x]["focal"]]
                kind = "never" if len(one) == len(two) == k else "focal seat" if focal in line else "somebody else"
                who[x + y, kind] += 1
                if kind == "somebody else":
                    print(f"{deal} {x}{y}, focal {focal}, line {k}: {line[:230]}")
    print("first difference:", {f"{p} {k}": n for (p, k), n in sorted(who.items())})
    print("wrong builds:", wrong or "none")
    return bool(wrong)


if __name__ == "__main__":
    raise SystemExit(main())
