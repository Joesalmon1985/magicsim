"""Wins that a version of the pilot has proved on a recorded decision: wins.jsonl, a list that only grows.

    python tests/laws/wins.py VERSION [VERSION ...]          # asks these versions, adds what they prove and the list lacks

Each line: the decision, the deck, the version that proved it first, its steps. ``false``: the judge found the proof wrong, with the
reason; nobody is held to it. ``missing``: a version of ours had already lost it when it was listed; it is shown each time and is a debt,
not a failure. The gate asks all of them."""

from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests.laws import records, scan  # noqa: E402

LIST = Path(__file__).parent / "wins.jsonl"


def listed() -> dict[str, dict[str, Any]]:
    return {w["id"]: w for w in map(json.loads, LIST.read_text(encoding="utf-8").splitlines())} if LIST.exists() else {}


def _ask(job: tuple[str, list[str]]) -> dict[str, str]:
    file, ids = job
    return {c.id: scan.reply_to(c).win or "" for c in records.cases(file) if c.id in ids}


def ask(version: str, ids: set[str], processes: int = 3) -> dict[str, str]:
    """For each decision the steps of the win that this version is certain of, or nothing."""
    if not ids:
        return {}
    by = {records.place(f): f for f in records.files(tuple(sorted({int(i[1:3]) for i in ids})))}
    jobs = [(by[p], sorted(i for i in ids if i.rsplit(":", 1)[0] == p)) for p in sorted({i.rsplit(":", 1)[0] for i in ids})]
    with ProcessPoolExecutor(processes, initializer=scan.start, initargs=(str(scan.frozen(version)),)) as pool:
        return {i: w for part in pool.map(_ask, jobs) for i, w in part.items()}


def known(version: str, rows: dict[str, Any], also: set[str], processes: int = 3) -> dict[str, str]:
    """The wins among the rows of a scan, and what the version says to the decisions in ``also``. Answers kept from before this was
    noted do not say whether a win was certain: those that aim at one are asked again."""
    told = {i: r[7] for i, r in rows.items() if r[7] is not None}
    return {**told, **ask(version, {i for i, r in rows.items() if r[7] is None and r[3] == "win"} | also - told.keys(), processes)}


def main() -> int:
    versions, have = sys.argv[1:], listed()
    rows = [{r[0]: r for r in scan.scan(v, records.files((24,)), 3, 12)} for v in versions]
    aimed = {i for told in rows for i, r in told.items() if r[3] == "win" or r[7]} | have.keys()
    wins = [known(v, told, aimed) for v, told in zip(versions, rows)]
    new = 0
    for i in sorted(aimed - have.keys()):
        first = next((k for k, w in enumerate(wins) if w.get(i)), None)
        if first is None:
            continue
        line = {"id": i, "deck": rows[first][i][1] if i in rows[first] else "", "by": versions[first], "steps": wins[first][i]}
        if not wins[-1].get(i):
            line["missing"] = versions[-1]
        with LIST.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
        new += 1
    print(f"{new} added, {len(have) + new} in all")
    for v, w in zip(versions, wins):
        print(f"{v}: {sum(1 for i in aimed if w.get(i))} wins")
    return 0


if __name__ == "__main__":
    sys.exit(main())
