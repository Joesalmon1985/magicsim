"""Plans the pilot calls certain on recorded decisions, carried out without the search: by the rules as tests/pilot/test_proof.py counts them,
and as the link sends them (tests/pilot/sent.py).

    python tests/laws/false_proofs.py [--round 24] [--each 50] [--seed 20261229] [--processes 3] [--out FILE] [--again FILE]

Three lots, drawn before anything is asked. "any": of each deck so many decisions out of all in which something may be played. "near": of each
deck so many out of the turns in which a win was found or the seat won the game. "listed": all of wins.jsonl. Held-back cases are left out.
--again asks only the decisions of an earlier --out that held a win. The records are found by LAWS_RUNS (records.py).
The commit is that of the tree it is run in. A false one is written with what a judge objects to."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "pilot")]

from tests.laws import records, scan  # noqa: E402
from tests.laws.position import Position  # noqa: E402
from tests.laws.wins import listed  # noqa: E402


def _rows(file: str) -> tuple[str, list[tuple[str, int]], bool]:
    """Deck, the decisions of priority where something is offered with their turn, and whether this seat won the game."""
    seat, hidden, out = records.seat_of(file), scan.hidden(), []
    for case in records.cases(file):
        if case.id not in hidden and Position(case.row).priority and case.row["legal"].get("choices"):
            out.append((case.id, case.row["turn"]))
    game = json.loads((Path(file).parents[1] / "game.json").read_text(encoding="utf-8"))
    return seat["name"], out, seat["name"] == str((game.get("result") or game).get("winner"))


def draw(rounds: tuple[int, ...], each: int, seed: int, processes: int) -> dict[str, str]:
    """id -> lot."""
    any_, near = defaultdict(list), defaultdict(list)
    wins = {i for i in listed() if int(i[1:3]) in rounds}
    with ProcessPoolExecutor(processes) as pool:
        for deck, rows, won in pool.map(_rows, records.files(rounds), chunksize=4):
            turns = {t for i, t in rows if i in wins} | ({rows[-1][1]} if won and rows else set())
            any_[deck] += [i for i, _ in rows]
            near[deck] += [i for i, t in rows if t in turns]
    dice, lots = Random(seed), dict.fromkeys(sorted(wins), "listed")
    for name, pool_ in (("any", any_), ("near", near)):
        for deck in sorted(pool_):
            left = sorted(i for i in pool_[deck] if i not in lots)
            print(f"{name:5} {deck:10} {min(each, len(left))} of {len(left)}", flush=True)
            lots.update(dict.fromkeys(dice.sample(left, min(each, len(left))), name))
    return lots


def check(job: tuple[str, list[str]]) -> list[dict[str, Any]]:
    """What the pilot offers at these decisions of one seat, and what is wrong with the certain ones."""
    from commander_lab.pilot.execute import pilot as p
    from sent import as_sent
    from test_proof import by_the_rules
    from test_sent import won
    file, ids = job
    real, seen, out = getattr(p, "plans_as_made", p.plans), [], []
    p.plans_as_made = real                                             # type: ignore[attr-defined]

    def watched(state: Any, *a: Any, **k: Any) -> Any:
        made = real(state, *a, **k)
        seen.append((state, made))
        return made
    p.plans = watched
    for case in scan.cases(file):
        if case.id not in ids:
            continue
        seen.clear()
        began = time.perf_counter()
        reply = scan.reply_to(case)
        row: dict[str, Any] = {"id": case.id, "deck": case.seat["name"], "fault": reply.fault, "certain": 0, "wins": 0, "false": [], "seconds": round(time.perf_counter() - began, 2)}
        for state, made in seen:
            for plan in made:
                if not plan.certain:
                    continue
                row["certain"] += 1
                row["wins"] += plan.after.won
                steps = " > ".join(map(str, plan.steps))
                try:
                    said = by_the_rules(state, plan)
                except Exception as e:
                    said = f"{type(e).__name__}: {e}"
                if said:
                    row["false"].append(["rules", plan.name, plan.after.won, said, steps])
                if not plan.after.won:
                    continue
                try:
                    after, _ = as_sent(state, plan.steps)
                    said = "" if won(state, plan.steps, after) else f"no win as it is sent: {after.stopped}"
                except Exception as e:
                    said = f"{type(e).__name__}: {e}"
                if said:
                    row["false"].append(["sent", plan.name, True, said[:600], steps])
        out.append(row)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--round", type=int, default=24)
    ap.add_argument("--each", type=int, default=50)
    ap.add_argument("--seed", type=int, default=20261229)
    ap.add_argument("--processes", type=int, default=3)
    ap.add_argument("--out", default="")
    ap.add_argument("--again", default="")
    a = ap.parse_args()
    if a.again:
        before = map(json.loads, Path(a.again).read_text(encoding="utf-8").splitlines())
        lots = {r["id"]: r["lot"] for r in before if r["wins"]}
    else:
        lots = draw((a.round,), a.each, a.seed, a.processes)
    files = {records.place(f): f for f in records.files((a.round,))}
    jobs = defaultdict(list)
    for i in lots:
        jobs[files[i.rsplit(":", 1)[0]]].append(i)
    rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(a.processes, initializer=scan.start, initargs=(str(ROOT),)) as pool:
        for part in pool.map(check, sorted(jobs.items())):
            for r in part:
                rows.append({**r, "lot": lots[r["id"]]})
                if a.out:
                    with open(a.out, "a", encoding="utf-8", newline="\n") as f:
                        f.write(json.dumps(rows[-1], ensure_ascii=False) + "\n")
    for lot in ("any", "near", "listed"):
        mine = [r for r in rows if r["lot"] == lot]
        print(f"{lot:6} {len(mine)} decisions, {sum(r['certain'] for r in mine)} certain plans, {sum(r['wins'] for r in mine)} of them wins at "
              f"{sum(bool(r['wins']) for r in mine)} decisions, {sum(bool(r['false']) for r in mine)} decisions with a false one, faults {Counter(r['fault'] for r in mine if r['fault'])}")
    for r in rows:
        for f in r["false"]:
            print(r["id"], r["deck"], r["lot"], *f[:4])
    return int(any(r["false"] or r["fault"] for r in rows))


if __name__ == "__main__":
    sys.exit(main())
