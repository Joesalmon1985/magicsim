"""The pilot's set positions: every one in positions/wins.txt must come out as positions/expected.txt says.

    python native-pilot/check.py --classes FOLDER --db FOLDER --decks FOLDER [--parts 3] [--write]

Thinking time is counted in moves (pilot.rate), so the same build gives the same answers on any machine.
"""
import argparse
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent / "positions"
sys.path.insert(0, str(ROOT))


def verdicts(classes: str, db: str, decks: str, parts: int = 3) -> dict[str, str]:
    from commander_lab.engine import find_java

    def part(i: int) -> str:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
            (Path(home) / "db").mkdir()
            (Path(home) / "db" / "cards.h2.mv.db").write_bytes((Path(db) / "cards.h2.mv.db").read_bytes())
            subprocess.run([find_java(), "-Xmx2g", "-XX:+UseSerialGC", "-Dxmage.copy.lazyCards=true", "-Dpilot.rate=40",
                            f"-Dpilot.combos={(ROOT / 'data/combos/base.json').as_posix()}", f"@{Path(classes).resolve()}.cp", "commanderlab.arena.Puzzle",
                            str(HERE / "wins.txt"), str((Path(decks) / "bluefarm.resolved.dck").resolve()), "out.txt", "8", str(i), str(parts)],
                           cwd=home, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=600)
            return (Path(home) / "out.txt").read_text(encoding="utf-8")

    with ThreadPoolExecutor(parts) as pool:
        return {x.split("\t")[1]: x.split("\t")[0] for text in pool.map(part, range(parts)) for x in text.splitlines() if x}


def main() -> int:
    p = argparse.ArgumentParser()
    for n in ("--classes", "--db", "--decks"):
        p.add_argument(n, required=True)
    p.add_argument("--parts", type=int, default=3)
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    got = verdicts(a.classes, a.db, a.decks, a.parts)
    if a.write:
        (HERE / "expected.txt").write_text("".join(f"{k}\t{v}\n" for k, v in sorted(got.items())), encoding="utf-8")
    want = dict(x.split("\t") for x in (HERE / "expected.txt").read_text(encoding="utf-8").splitlines() if x)
    worse = [k for k, v in want.items() if v == "won" and got.get(k) != "won"]
    print(f"{sum(v == 'won' for v in got.values())} of {len(got)} won" + (f"; no longer won: {worse}" if worse else "")
          + (f"; newly won: {[k for k, v in got.items() if v == 'won' and want.get(k) != 'won']}" if got != want else ""))
    return 1 if worse else 0


if __name__ == "__main__":
    sys.exit(main())
