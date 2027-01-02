"""Play matched games in the arena and count them.

    python native-pilot/match.py plan  <out folder> --focal PILOT[:skill] --others PILOT[:skill] --seed 1778 --games 24 --decks a,b,c,.. [--focal-decks a,b] --deck-dir DIR
    python native-pilot/match.py run   <out folder> --classes FOLDER --db FOLDER --workers 6 [--java "-D..."]
    python native-pilot/match.py count <out folder> [...]

In game i the focal pilot sits in seat i % 4 with focal deck (i // 4) % n; the others' decks are drawn from the seed alone, so two
plans with the same seed and decks are the same games with another pilot in the focal seat.
"""
import argparse
import json
import os
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PILOTS = {"e": "commanderlab.pilot.NativePilot"}


def pilot(s: str) -> str:
    k, _, skill = s.partition(":")
    return f"{PILOTS.get(k, k)}:{skill or 4}"


def plan(a) -> None:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    decks, lines = a.decks.split(","), []
    focal = (a.focal_decks or a.decks).split(",")
    path = lambda d: str((Path(a.deck_dir) / f"{d}.resolved.dck").resolve()).replace("\\", "/")  # noqa: E731
    for i in range(a.games):
        r = random.Random(f"{a.seed}/{i}")
        mine = focal[i // 4 % len(focal)]
        rest = r.sample([d for d in decks if d != mine], 3)
        if a.duel:      # two against two; each deal twice, the second time with the roles changed
            r = random.Random(f"{a.seed}/{i // 2}")
            four = r.sample(decks, 4)
            seats = [f"{pilot(a.focal if k % 2 == i % 2 else a.others)}|{path(d)}" for k, d in enumerate(four)]
            lines.append("\t".join([f"{a.seed}-{i:03d}", str(a.seed * 1000000 + i // 2), str(a.turns), str(a.minutes), *seats]))
            continue
        seats = [f"{pilot(a.others)}|{path(d)}" for d in rest]
        seats.insert(i % 4, f"{pilot(a.focal)}|{path(mine)}")
        lines.append("\t".join([f"{a.seed}-{i:03d}", str(a.seed * 1000000 + i), str(a.turns), str(a.minutes), *seats]))
    (out / "jobs.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def snaps(folder: Path, wanted: bool) -> list[str]:
    if not wanted:
        return []
    folder.mkdir(exist_ok=True)
    return [f"-Dpilot.snaps={folder.resolve().as_posix()}"]


def run(a) -> None:
    from commander_lab.engine import find_java
    out = Path(a.out)
    (out / "pid.txt").write_text(f"{os.getpid()} {int(time.time())}\n")       # to stop exactly this run
    classes = Path(a.classes).resolve()
    done = set()
    for f in out.glob("result-*.jsonl"):
        done |= {json.loads(x)["id"] for x in f.read_text(encoding="utf-8").splitlines() if x}
    jobs = [x for x in (out / "jobs.txt").read_text(encoding="utf-8").splitlines() if x.split("\t")[0] not in done]
    lock = threading.Lock()

    def worker(w: int) -> None:
        home = out / f"worker-{w}"
        (home / "db").mkdir(parents=True, exist_ok=True)
        db = home / "db" / "cards.h2.mv.db"
        if not db.exists():
            db.write_bytes((Path(a.db) / "cards.h2.mv.db").read_bytes())
        while True:
            with lock:
                if not jobs:
                    return
                job = jobs.pop(0)
            name = job.split("\t")[0]
            (home / "job.txt").write_text(job + "\n", encoding="utf-8")
            with open(out / f"{name}.log", "w", encoding="utf-8") as log:       # a process for each game: MAD counts its nodes in a static field
                subprocess.run([find_java(), "-Xmx3g", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=4", "-Dxmage.copy.lazyCards=true", "-Dpilot.log=true", *snaps(out / name, a.snaps),
                                f"-Dpilot.combos={(ROOT / 'data/combos/base.json').as_posix()}", *a.java.split(), f"@{classes}.cp",
                                "commanderlab.arena.Arena", "job.txt", str((out / f"result-{w}.jsonl").resolve())],
                               cwd=home, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)

    ts = [threading.Thread(target=worker, args=(w,)) for w in range(a.workers)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    count([a.out])


def results(folder: str) -> dict:
    res = {}
    for f in sorted(Path(folder).glob("result-*.jsonl")):
        for x in f.read_text(encoding="utf-8").splitlines():
            g = json.loads(x)
            res[g["id"]] = g
    return res


def duel(name: str, res: dict) -> None:
    """Two against two: wins of each side, and the deals that one side won from both places."""
    side = {i: None if not g["winner"] else "old" if g["seats"][g["winner"] - 1]["pilot"].startswith("old") else "new" for i, g in res.items()}
    new, old = sum(v == "new" for v in side.values()), sum(v == "old" for v in side.values())
    pairs = [(side[i], side.get(f"{i[:-3]}{int(i[-3:]) + 1:03d}")) for i in side if int(i[-3:]) % 2 == 0 and f"{i[:-3]}{int(i[-3:]) + 1:03d}" in side]
    print(f"{name}: new {new}, old {old}, neither {len(res) - new - old}; of {len(pairs)} deals played from both places new won both {pairs.count(('new', 'new'))}, old {pairs.count(('old', 'old'))}")


def count(folders) -> None:
    for folder in folders:
        res = results(folder)
        if any(g["seats"][0]["pilot"].startswith("old") != g["seats"][1]["pilot"].startswith("old") and len(g["seats"]) == 4 for g in res.values()):
            duel(Path(folder).name, res)
            continue
        won, turns, per, ends, errors = 0, [], {}, {}, 0
        for i, g in res.items():
            seat = int(i.split("-")[-1]) % 4
            w = g["winner"] == seat + 1
            d = per.setdefault(g["seats"][seat]["deck"], [0, 0])
            d[0] += w
            d[1] += 1
            won += w
            errors += g["errors"]
            ends[g["end"][:30]] = ends.get(g["end"][:30], 0) + 1
            if w:
                turns.append((g["turns"] + 3) // 4)
        print(f"{Path(folder).name}: {won} of {len(res)} won; own winning turns {sorted(turns)}; ends {ends}; engine errors {errors}; "
              + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(per.items())))


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="what", required=True)
    s = sub.add_parser("plan")
    s.add_argument("out")
    for n in ("--focal", "--others", "--decks", "--deck-dir"):
        s.add_argument(n, required=True)
    s.add_argument("--focal-decks")
    s.add_argument("--duel", action="store_true", help="focal and others two against two, each deal from both places (others 'old': see arena.Variant)")
    s.add_argument("--seed", type=int, required=True)
    s.add_argument("--games", type=int, required=True)
    s.add_argument("--turns", type=int, default=60)
    s.add_argument("--minutes", type=float, default=5)
    s = sub.add_parser("run")
    s.add_argument("out")
    s.add_argument("--classes", required=True)
    s.add_argument("--db", required=True)
    s.add_argument("--workers", type=int, default=6)
    s.add_argument("--java", default="")
    s.add_argument("--snaps", action="store_true", help="keep the whole game at each of the pilot's main phases (arena.Again)")
    s = sub.add_parser("count")
    s.add_argument("out", nargs="+")
    a = p.parse_args()
    {"plan": plan, "run": run, "count": lambda a: count(a.out)}[a.what](a)


if __name__ == "__main__":
    main()
