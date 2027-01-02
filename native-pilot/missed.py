"""Wins that were there and not taken: every kept position of a match is thought about again with more time.

    python native-pilot/missed.py <match folder> --classes FOLDER --db FOLDER [--skill 30] [--workers 4] [--all]

Only games the pilot did not win are looked at, unless --all. A line with a win says: this turn could have ended the game.
"""
import argparse
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "native-pilot")]


def main() -> None:
    from commander_lab.engine import find_java
    from match import results
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--classes", required=True)
    p.add_argument("--db", required=True)
    p.add_argument("--skill", type=int, default=30)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--all", action="store_true")
    p.add_argument("--java", default="")
    a = p.parse_args()
    out, games = Path(a.out).resolve(), results(a.out)
    lost = [i for i, g in sorted(games.items()) if a.all or g["winner"] != int(i.split("-")[-1]) % 4 + 1]

    def again(game: str) -> str:
        snaps = sorted((out / game).glob("*.snap"))
        if not snaps:
            return f"{game}: nothing kept\n"
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
            (Path(home) / "db").mkdir()
            (Path(home) / "db" / "cards.h2.mv.db").write_bytes((Path(a.db) / "cards.h2.mv.db").read_bytes())
            r = subprocess.run([find_java(), "-Xmx3g", "-Xss64m", "-XX:+UseSerialGC", "-Dxmage.copy.lazyCards=true", f"-Dpilot.skill={a.skill}",
                                f"-Dpilot.combos={(ROOT / 'data/combos/base.json').as_posix()}", *a.java.split(), f"@{Path(a.classes).resolve()}.cp",
                                "commanderlab.arena.Again", *map(str, snaps)], cwd=home, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", stdin=subprocess.DEVNULL)
        lines = [x for x in r.stdout.splitlines() if ".snap\t" in x]
        (out / game / "again.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        wins = [x[:400] for x in lines if "-> 10000.0" in x]
        return f"{game} {games[game]['seats'][int(game.split('-')[-1]) % 4]['deck']}: {len(lines)} of {len(snaps)} positions, {len(wins)} with a win\n" + "".join(f"    {x}\n" for x in wins)

    with ThreadPoolExecutor(a.workers) as pool:
        for text in pool.map(again, lost):
            print(text, end="", flush=True)


if __name__ == "__main__":
    main()
