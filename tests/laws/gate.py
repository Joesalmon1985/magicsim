"""Holds two versions of the pilot against each other before a repair is taken in.

    python tests/laws/gate.py [OLD] [NEW] [--rounds 24] [--most 12] [--processes 3] [--show 5] [--out gate.json]

OLD and NEW are commits or "work" (the files as they are now); by default HEAD and work. It says
  (a) which cases (witnesses, pairs, their variations) and which laws, on recorded decisions, are broken by NEW and not by OLD,
  (b) which recorded decisions are answered otherwise, by family and aim,
  (c) wins lost: a decision on which OLD, or any version before it (wins.jsonl), held a certain win of this turn and NEW holds none.
Exit code 0: nothing newly broken and no win lost; 1: something is; 2: NEW fails on a prompt on which OLD does not.
Answers of a commit are kept, so OLD is asked only once. Held-back cases are neither asked nor counted here."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests.laws import records, run, scan, wins  # noqa: E402


def _start(folder: str) -> None:
    scan.start(folder)
    run._adapter = scan._pilot


def cases(folder: Path, processes: int) -> dict[str, dict[str, Any]]:
    with ProcessPoolExecutor(processes, initializer=_start, initargs=(str(folder),)) as pool:
        return {r["id"]: r for r in pool.map(run.ask, run.cases(False, True), chunksize=8)}


def same(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """The same play, paid from the same sources."""
    clean = lambda p: {k: sorted(str(v).split(",")) if k in ("mana_plan", "attackers") else str(v) for k, v in p.items()}     # noqa: E731
    return clean(a) == clean(b)


def families(old: Any, new: Any) -> list[str]:
    """The laws that have something to say about either answer."""
    return sorted({f for r in (old, new) for f, _ in r[4]}) or ["(no law speaks)"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("old", nargs="?", default="HEAD")
    ap.add_argument("new", nargs="?", default="work")
    ap.add_argument("--rounds", type=int, nargs="+", default=[24])
    ap.add_argument("--most", type=int, default=12, help="decisions of one turn that are read; 0: all")
    ap.add_argument("--processes", type=int, default=3)
    ap.add_argument("--show", type=int, default=5, help="examples of each group")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    os.environ["PYTHONHASHSEED"] = "0"
    began, files = time.perf_counter(), records.files(tuple(a.rounds))
    folders = [scan.frozen(v) for v in (a.old, a.new)]
    judged = [cases(f, a.processes) for f in folders]
    told = [{r[0]: r for r in scan.scan(str(f), files, a.processes, a.most)} for f in folders]

    lost = [r for i, r in judged[1].items() if r["verdict"] == "fail" and judged[0][i]["verdict"] != "fail"]
    won = [r for i, r in judged[1].items() if r["verdict"] == "pass" and judged[0][i]["verdict"] == "fail"]
    laws, mended = defaultdict(list), Counter()                      # type: ignore[var-annotated]
    changed, faults = defaultdict(list), []                          # type: ignore[var-annotated]
    for i, new in told[1].items():
        old = told[0][i]
        if new[5] and not old[5]:
            faults.append((i, new[5]))
        bad, was = dict(x for x in new[4] if x[1]), dict(x for x in old[4] if x[1])
        for f in bad.keys() - was.keys():
            laws[f].append((i, new[1], bad[f]))
        mended.update(was.keys() - bad.keys())
        if not same(old[2], new[2]):
            for f in families(old, new):
                changed[f, f"{old[3] or 'pass'} -> {new[3] or 'pass'}"].append((i, new[1], old[2], new[2]))
    faults += [(r["id"], r["fault"]) for i, r in judged[1].items() if r["fault"] and not judged[0][i]["fault"]]

    listed = wins.listed()
    aimed = {i for told_ in told for i, r in told_.items() if r[3] == "win" or r[7]}
    held = [wins.known(str(f), rows, aimed | listed.keys(), a.processes) for f, rows in zip(folders, told)]
    right = {i for i in held[0].keys() | listed.keys() if not listed.get(i, {}).get("false")}
    gone = {i: held[0].get(i) or listed[i]["steps"] for i in sorted(right) if not held[1].get(i) and (held[0].get(i) or i in listed and not listed[i].get("missing"))}
    debts = [i for i in sorted(right & listed.keys()) if not held[1].get(i) and i not in gone]

    print(f"{a.old} -> {a.new}: {len(judged[1])} cases, {len(told[1])} recorded decisions, {time.perf_counter() - began:.0f} s")
    print(f"\n(a) cases: {len(lost)} newly wrong, {len(won)} newly right")
    for f, n in Counter(r["family"] for r in lost).most_common():
        print(f"  {f}: {n}")
        for r in [r for r in lost if r["family"] == f][:a.show]:
            print(f"    {r['id']} ({r['deck']}) sent {json.dumps(r['sent'])[:120]} | {r['reason']}")
    print(f"    laws on recorded decisions: {sum(map(len, laws.values()))} newly broken, {sum(mended.values())} no longer")
    for f, x in sorted(laws.items(), key=lambda t: -len(t[1])):
        print(f"  {f}: {len(x)}")
        for i, deck, what in x[:a.show]:
            print(f"    {i} ({deck}) {what[:160]}")
    different = {i for x in changed.values() for i, *_ in x}
    print(f"\n(b) {len(different)} recorded decisions answered otherwise (family, aim before -> after)")
    for (f, aim), x in sorted(changed.items(), key=lambda t: -len(t[1])):
        print(f"  {len(x):5} {f:32} {aim:32} e.g. {', '.join(i for i, *_ in x[:min(2, a.show)])}")
    print(f"\n(c) wins lost: {len(gone)}")
    for i, steps in gone.items():
        print(f"    {i} {'' if held[0].get(i) else '(on the list; OLD had none either) '}{steps[:300]}")
    if debts:
        print(f"    lost before and still missing, no failure of NEW: {', '.join(debts)}")
    if fresh := [i for i in sorted(aimed) if held[1].get(i) and i not in listed]:
        print(f"    not on the list yet (python tests/laws/wins.py {a.new}): {', '.join(fresh)}")
    for i, why in faults[:a.show]:
        print(f"FAULT {i}: {why}")
    if a.out:
        Path(a.out).write_text(json.dumps({"cases newly wrong": lost, "cases newly right": [r["id"] for r in won], "laws newly broken": laws, "faults": faults, "wins lost": gone, "wins still missing": debts,
                                           "changed": {" | ".join(k): v for k, v in changed.items()}}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 2 if faults else 1 if lost or laws or gone else 0


if __name__ == "__main__":
    sys.exit(main())
