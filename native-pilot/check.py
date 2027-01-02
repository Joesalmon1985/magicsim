"""The pilot's set positions: every one in positions/wins.txt must come out as positions/expected.txt says.

    python native-pilot/check.py --classes FOLDER --db FOLDER --decks FOLDER [--parts 3] [--write]

The last position of every part is then thought about again with the cards the pilot cannot see put elsewhere: it must decide
the same, and thinking must leave the game and its random numbers alone. All the while two things are audited: positions that the search takes for the same
must offer the same moves and be worth the same, and every loop it cuts short is also played out by the rules and must end in the same position.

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
            java = [find_java(), "-Xmx2g", "-Xss64m", "-XX:+UseSerialGC", "-Dxmage.copy.lazyCards=true", "-Dpilot.rate=40", "-Dpilot.skill=8",
                    f"-Dpilot.combos={(ROOT / 'data/combos/base.json').as_posix()}"]
            told = subprocess.run([*java, "-Dpilot.snaps=.", "-Dpilot.passive=true", "-Dpilot.audit=true", f"@{Path(classes).resolve()}.cp", "commanderlab.arena.Puzzle",
                            str(HERE / "wins.txt"), str((Path(decks) / "bluefarm.resolved.dck").resolve()), "out.txt", "8", str(i), str(parts)],
                           cwd=home, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=600).stdout
            audits = [x for x in told.splitlines() if x.startswith("audit: ")]
            print(f"part {i}", *audits, *[x[:300] for x in told.splitlines() if x.startswith("AUDIT")][:3])
            honest = audits and audits[0].count(" 0 of them wrongly") == 2
            out = (Path(home) / "out.txt").read_text(encoding="utf-8")
            blind = subprocess.run([*java, "-Dagain.blind=2", f"@{Path(classes).resolve()}.cp", "commanderlab.arena.Again", "P1-T01.snap"],
                                   cwd=home, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600).stdout
            said = [x.split("\t")[1] for x in blind.splitlines() if x.startswith("P1-T01.snap\t")]
            return out.rstrip("\n") + f"\n{'won' if said == ['same'] else 'looked: ' + str(said)}\tblind-{i}\n{'won' if honest else 'wrong'}\taudit-{i}\n"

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
