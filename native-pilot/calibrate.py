"""How far the pilot's stated chance to win the race can be believed: what it said at the start of its turns against what happened.

    python native-pilot/calibrate.py [<match folder>...] [--lab <runs folder>...]

A match folder is one of match.py's, a runs folder one of scripts/native_match.py's (its <label>.txt lies two folders up).
"""
import argparse
import json
import re
from pathlib import Path

SAID = re.compile(r"^\[(\w+) T(\d+) Upkeep\] own win in ([\d.]+) turns .*?first of the others \S+ in ([\d.]+) .*?; chance (\d+)%")


def turns(log: Path, seat: str, won: bool, last: int) -> list[tuple]:
    """(chance, own turns, turns of the first of the others, whether it won, rounds until the game was over) for each of its turns."""
    res = []
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        m = SAID.match(re.sub(r"<[^>]*>", "", line))
        if m and m[1] == seat:
            res.append((int(m[5]), float(m[3]), float(m[4]), won, (last - int(m[2])) / 4))
    return res


def native(folder: Path) -> list[tuple]:
    res = []
    for f in folder.glob("result-*.jsonl"):
        for line in f.read_text(encoding="utf-8").splitlines():
            g = json.loads(line)
            for n, s in enumerate(g["seats"], 1):
                if g["end"] == "won" and ("NativePilot" in s["pilot"] or s["pilot"].startswith("old")):
                    res += turns(folder / f"{g['id']}.log", f"P{n}", g["winner"] == n, g["turns"])
    return res


def lab(runs: Path) -> list[tuple]:
    res, told = [], (runs.parent.parent / f"{runs.name}.txt").read_text(encoding="utf-8", errors="replace")
    for log in runs.glob("*.pilot.txt"):
        winner = re.search(re.escape(log.name.removesuffix(".pilot.txt")) + r" winner (\w+)", told)
        said = re.findall(r"^\[(\w+) T(\d+) ", log.read_text(encoding="utf-8", errors="replace"), re.M)
        if winner and winner[1] != "None" and said:
            res += turns(log, said[0][0], winner[1].lower() == said[0][0].lower(), max(int(t) for _, t in said))
    return res


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("matches", nargs="*")
    p.add_argument("--lab", nargs="*", default=[])
    a = p.parse_args()
    rows = [r for m in a.matches for r in native(Path(m).resolve())] + [r for m in a.lab for r in lab(Path(m).resolve())]
    print(len(rows), "turns")
    for lo, hi in ((0, 10), (10, 25), (25, 50), (50, 75), (75, 90), (90, 101)):
        r = [x for x in rows if lo <= x[0] < hi]
        if r:
            print(f"said {lo}-{min(hi, 100)}%: {len(r)} turns, won {100 * sum(x[3] for x in r) / len(r):.0f}%")
    for lo, hi in ((0, 2), (2, 4), (4, 6), (6, 8), (8, 13)):
        r = [x[4] for x in rows if not x[3] and lo <= x[2] < hi]
        if r:
            print(f"others said to win in {lo}-{hi} rounds: {len(r)} turns of lost games, {sum(r) / len(r):.1f} in fact")


if __name__ == "__main__":
    main()
