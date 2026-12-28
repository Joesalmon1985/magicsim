"""Asks a pilot every case and says, by family, what it got right.

    python tests/laws/run.py [--adapter FILE.py:CLASS | MODULE:CLASS] [--processes 3] [--cases witnesses|all] [--family NAME]
                             [--out scores.json] [--show] [--held-back]

Without --adapter the new pilot answers. --held-back is for the reviewer (held_back/README.md): counts alone are printed."""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests.laws import records, scan  # noqa: E402
from tests.laws.adapter import Reply  # noqa: E402
from tests.laws.judge import judge  # noqa: E402
from tests.laws.laws import broken  # noqa: E402
from tests.laws.position import Position  # noqa: E402
from tests.laws.store import Witness, held_back, load  # noqa: E402
from tests.laws.vary import NEUTRAL, variations  # noqa: E402

_adapter: Any = None
_cases: dict[bool, dict[str, Witness]] = {}


def adapter(spec: str) -> Any:
    where, _, name = spec.rpartition(":")
    if where.endswith(".py"):
        s = importlib.util.spec_from_file_location("laws_adapter", (ROOT / where) if not Path(where).is_absolute() else where)
        assert s and s.loader
        module = importlib.util.module_from_spec(s)
        s.loader.exec_module(module)
    else:
        module = importlib.import_module(where)
    return getattr(module, name)()


def _start(spec: str) -> None:
    global _adapter
    _adapter = adapter(spec)


def cases(held: bool, vary: bool) -> list[Witness]:
    """Open: the open witnesses and those of their variations that are not held back. Held back: the rest."""
    out = []
    for w in load(False):
        out += [*([] if held else [w]), *(v for v in variations(w) if vary and held_back(v.id) == held)]
    if held:
        for w in load(True):
            out += [w, *(variations(w) if vary else ())]
    return out


def with_past(w: Witness) -> None:
    """A case that is a recorded decision is asked with what that seat had seen in its game. Made ones, and all others, have no past."""
    at = re.fullmatch(r"tr-r(\d+) (\S+) seat (\d) row (\d+)", w.source)
    if w.change or not at or not scan.REMEMBERS or not hasattr(_adapter, "follow"):
        return
    file = _files().get(f"r{at[1]}:{at[2]}:{at[3]}")
    for case in records.cases(file) if file else ():                 # without the records it is asked as it stands
        if int(case.id.rsplit(":", 1)[1]) >= int(at[4]) - len(w.case.before):
            return
        w.case.memory = _adapter.follow(case, w.case.memory)


@lru_cache(maxsize=1)
def _files() -> dict[str, str]:
    return {records.place(f): f for f in records.files()}


def ask(w: Witness) -> dict[str, Any]:
    t = time.perf_counter()
    try:
        with_past(w)
        a = _adapter.ask(w.case)
    except Exception as e:                                           # a pilot that fails on a prompt has not answered it
        a = Reply({}, fault=f"{type(e).__name__}: {e}"[:200])
    try:
        laws = [] if a.fault else broken(Position(w.case.row, w.case.seat), a, w.case)
    except Exception as e:
        laws = [("law failed", f"{type(e).__name__}: {e}"[:200])]
    kind = "pairs" if "better" in w.expect else "witnesses"
    return dict(id=w.id, family=w.family, deck=w.deck, sure=w.sure, change=w.change, kind=kind, verdict=judge(w.expect, w.case, a), sent=a.params,
                fault=a.fault, laws=laws, reason=w.reason, seconds=round(time.perf_counter() - t, 2))


def table(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    neutral = {"moved", "mode", "deck", "twin"}
    for name, part in (("witnesses", [r for r in rows if r["kind"] == "witnesses" and not r["change"]]),
                       ("pairs", [r for r in rows if r["kind"] == "pairs" and not r["change"]]),
                       ("neutral", [r for r in rows if r["change"] in neutral]), ("telling", [r for r in rows if r["change"] and r["change"] not in neutral])):
        by: dict[str, Counter[str]] = defaultdict(Counter)
        for r in part:
            by[r["family"]][r["verdict"]] += 1
            by["ALL"][r["verdict"]] += 1
        out[name] = {f: {v: c.get(v, 0) for v in ("pass", "fail", "moot")} for f, c in sorted(by.items())}
    out["laws broken in any answer"] = dict(Counter(f for r in rows for f in {f for f, _ in r["laws"]}).most_common())
    base = {r["id"]: r["verdict"] for r in rows if not r["change"]}
    turned = [r for r in rows if r["change"] in neutral and base.get(r["id"].rsplit("~", 1)[0]) == "pass"]
    out["right on the case, wrong after a neutral change"] = [sum(r["verdict"] == "fail" for r in turned), len(turned)]
    out["faults"] = sum(bool(r["fault"]) for r in rows)
    return out


def show(t: dict[str, Any]) -> None:
    names = sorted({f for k in ("witnesses", "pairs", "neutral", "telling") for f in t[k]} - {"ALL"}) + ["ALL"]
    print(f"{'family':34}" + "".join(f"{k:>22}" for k in ("witnesses", "pairs", "neutral", "telling")) + "    (pass/asked, moot)")
    for f in names:
        cells = []
        for k in ("witnesses", "pairs", "neutral", "telling"):
            c = t[k].get(f)
            cells.append(f"{c['pass']}/{c['pass'] + c['fail']} ({c['moot']})" if c else "")
        print(f"{f:34}" + "".join(f"{c:>22}" for c in cells))
    for k in ("laws broken in any answer", "right on the case, wrong after a neutral change", "faults"):
        print(f"{k}: {t[k]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", default="tests.laws.adapter_pilot:PilotAdapter")
    ap.add_argument("--processes", type=int, default=3)
    ap.add_argument("--cases", choices=("witnesses", "all"), default="all")
    ap.add_argument("--family", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--show", action="store_true", help="list the failed cases (never with --held-back)")
    ap.add_argument("--held-back", action="store_true")
    a = ap.parse_args()
    todo = [w for w in cases(a.held_back, a.cases == "all") if a.family in ("", w.family)]
    start = time.perf_counter()
    with ProcessPoolExecutor(a.processes, initializer=_start, initargs=(a.adapter,)) as pool:
        rows = list(pool.map(ask, todo, chunksize=4))
    t = table(rows)
    print(f"{a.adapter}: {len(rows)} cases{' held back' if a.held_back else ''} in {time.perf_counter() - start:.0f} s")
    show(t)
    if a.show and not a.held_back:
        for r in rows:
            if r["verdict"] == "fail":
                print(f"{r['family']} | {r['id']} | sent {json.dumps(r['sent'])[:150]} {r['fault']} | {r['reason']}")
    if a.out:
        Path(a.out).write_text(json.dumps(t if a.held_back else {**t, "cases": rows}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
