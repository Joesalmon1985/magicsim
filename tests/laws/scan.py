"""Holds every recorded decision of whole rounds against every law: the answers as recorded, or those a pilot gives now.

    python tests/laws/scan.py [--answers recorded | VERSION] [--rounds 23 24] [--processes 3] [--most 40] [--out scan.json]

VERSION is a commit of this repository, "work" (the files as they are now) or a folder made by an earlier run. A pilot is asked afresh at each priority, and at a
question from the last priority on; it remembers what this seat was shown in the game before that (LAWS_PAST=0: it does not). Positions that serve as held-back cases are left out."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import subprocess
import sys
import tarfile
import tempfile
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests.laws import records  # noqa: E402
from tests.laws.adapter import Case, Reply  # noqa: E402
from tests.laws.laws import LAWS, culprits, verdicts  # noqa: E402
from tests.laws.position import Position  # noqa: E402
from tests.laws.store import HELD  # noqa: E402

PARTS = ("commander_lab", "data/catalogue", "decks")            # what a pilot is made of and reads

REMEMBERS = os.environ.get("LAWS_PAST") != "0"                   # 0: each decision is asked as if the game began there

_pilot: Any = None
_hidden: frozenset[str] = frozenset()


def frozen(version: str) -> Path:
    """A folder with commander_lab as it is in ``version``, so that work going on in the tree does not disturb a run."""
    git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], check=True, capture_output=True).stdout                # noqa: E731
    if Path(version).is_dir():                                       # a frozen copy made before
        return Path(version).resolve()
    if version == "work":
        names = [n for n in git("ls-files", "-co", "--exclude-standard", *PARTS).decode().split("\n") if n and (ROOT / n).is_file()]
        files = {n: (ROOT / n).read_bytes() for n in sorted(set(names))}
        mark = hashlib.sha256(b"".join(n.encode() + b"\0" + x for n, x in files.items())).hexdigest()[:12]
        here = Path(tempfile.gettempdir()) / f"laws-work-{mark}"     # the same files: the same folder, and its answers
        if not (here / "done").exists():
            for n, x in files.items():
                (here / n).parent.mkdir(parents=True, exist_ok=True)
                (here / n).write_bytes(x)
            (here / "done").touch()
        return here
    sha = git("rev-parse", "--verify", version + "^{commit}").decode().strip()
    trees = b"".join(git("rev-parse", f"{sha}:{part}") for part in PARTS)
    here = Path(tempfile.gettempdir()) / f"laws-{hashlib.sha256(trees).hexdigest()[:12]}"      # a commit that leaves the pilot alone: the same folder
    if not (here / "done").exists():
        here.mkdir(exist_ok=True)
        with tempfile.TemporaryFile() as f:
            f.write(git("archive", sha, *PARTS))
            f.seek(0)
            with tarfile.open(fileobj=f) as t:
                t.extractall(here, filter="data")
        (here / "done").touch()
    return here


def start(folder: str) -> None:
    global _pilot, _hidden
    _hidden = hidden()
    if folder:
        sys.path.insert(0, folder)
        from tests.laws.adapter_pilot import PilotAdapter
        import commander_lab
        assert Path(commander_lab.__file__).is_relative_to(folder), commander_lab.__file__
        _pilot = PilotAdapter()


def hidden() -> frozenset[str]:
    """Places of the held-back cases, written as records.py writes them."""
    out = set()
    for name in ("witnesses.jsonl", "pairs.jsonl"):
        for line in (HELD / name).read_text(encoding="utf-8").splitlines():
            w = json.loads(line)["source"].split()
            if w[0].startswith("tr-r"):
                out.add(f"{w[0][3:]}:{w[1]}:{w[3]}:{w[5]}")
    return frozenset(out)


class Past:
    """All that one seat was asked in one game, in order, and what a pilot remembers of it. It is walked only as far as somebody asks."""

    def __init__(self) -> None:
        self.cases: list[Case] = []
        self.at, self.memory = 0, None                               # type: ignore[var-annotated]

    def before(self, n: int) -> Any:
        assert self.at <= n
        for case in self.cases[self.at:n]:
            self.memory = _pilot.follow(case, self.memory)
        self.at = n
        return self.memory


def cases(file: str) -> Iterator[Case]:
    """The recorded decisions, each with the way to what the seat had seen before it."""
    past = Past()
    for case in records.cases(file):
        past.cases.append(case)
        case.memory = past if REMEMBERS else None
        yield case


def reply_to(case: Case) -> Reply:
    if _pilot is None:
        return Reply(case.row["decision"])
    if not asked(case):
        return Reply({"choice": "no"})                               # nothing is on offer
    before: list[dict[str, Any]] = []
    if not Position(case.row).priority:
        last = next((i for i in range(len(case.before) - 1, -1, -1) if Position(case.before[i]).priority), None)
        before = [] if last is None else case.before[last:]
    try:
        memory = case.memory
        if isinstance(memory, Past):
            memory = memory.before(int(case.id.rsplit(":", 1)[1]) - 1 - len(before))
        return _pilot.ask(Case(case.id, case.seat, case.row, before, memory))
    except Exception as e:                                           # it has not answered
        return Reply({}, fault=f"{type(e).__name__}: {e}"[:200])


def asked(case: Case) -> bool:
    """Is there anything to decide?"""
    return bool(case.row["legal"].get("choices")) or not Position(case.row).priority


def read(file: str, saved: str = "", most: int = 0) -> list[tuple[str, str, dict[str, Any], str, list[tuple[str, str]], str, list[str], str | None]]:
    """(id, deck, answer, aim, verdicts, fault, broken laws, certain win) for each decision. ``saved``: a folder of answers, read if there, else written.
    ``most``: of each turn only so many; a turn that repeats a loop has thousands."""
    out, turns = [], Counter()                                       # type: ignore[var-annotated]
    kept = Path(saved) / f"{records.place(file).replace(':', '_')}-{most}{'-past' if REMEMBERS else ''}.pickle" if saved else None
    told: dict[str, Reply] = pickle.loads(kept.read_bytes()) if kept and kept.exists() else {}
    known = len(told)
    for case in cases(file):
        turns[case.row["turn"]] += asked(case)
        if case.id in _hidden or most and turns[case.row["turn"]] > most:
            continue
        a = told[case.id] = told[case.id] if case.id in told else reply_to(case)
        found = [] if a.fault else verdicts(Position(case.row, case.seat), a, case)
        names = culprits(Position(case.row, case.seat), a, case) if any(w for _, w in found) else []
        out.append((case.id, case.seat["name"], a.params, a.aim, found, a.fault, names, a.win))
    if kept and len(told) > known:
        kept.write_bytes(pickle.dumps(told))
    return out


def scan(answers: str, files: list[str], processes: int = 3, most: int = 0) -> list[Any]:
    """Answers are kept beside the frozen copy, so that a law may be changed without asking again."""
    folder = "" if answers == "recorded" else str(frozen(answers))
    saved = str(Path(folder) / "answers") if folder else ""
    if saved:
        Path(saved).mkdir(exist_ok=True)
    with ProcessPoolExecutor(processes, initializer=start, initargs=(folder,)) as pool:
        return [r for part in pool.map(partial(read, saved=saved, most=most), files, chunksize=2) for r in part]


def table(rows: list[Any]) -> dict[str, dict[str, Any]]:
    applies, breaks, places = Counter(), Counter(), {}               # type: ignore[var-annotated]
    for id, deck, _a, _aim, found, *_ in rows:
        for family in {f for f, _ in found}:
            applies[family] += 1
            if what := next((w for f, w in found if f == family and w), ""):
                breaks[family] += 1
                places.setdefault(family, []).append([id, deck, what])
    return {f: {"applies": applies[f], "broken": breaks[f], "per 10,000": round(1e4 * breaks[f] / applies[f], 1) if applies[f] else None,
                "places": places.get(f, [])} for f in LAWS}


def returned(rows: list[Any]) -> dict[str, list[str]]:
    """Repaired failures (described.json: those that a law here states) -> the games in which that law is broken all the same."""
    at: dict[str, set[str]] = {}
    for r in rows:
        for name in r[6]:
            at.setdefault(name, set()).add(r[0].rsplit(":", 2)[0])
    said = json.loads((Path(__file__).parent / "described.json").read_text(encoding="utf-8"))
    return {id: sorted(at.get(law, ())) for id, law in said.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--answers", default="recorded")
    ap.add_argument("--rounds", type=int, nargs="+", default=[23, 24])
    ap.add_argument("--processes", type=int, default=3)
    ap.add_argument("--most", type=int, default=40, help="decisions of one turn that are read; 0: all")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    os.environ["PYTHONHASHSEED"] = "0"
    began = time.perf_counter()
    rows = scan(a.answers, records.files(tuple(a.rounds)), a.processes, a.most)
    t = table(rows)
    print(f"{a.answers}: {len(rows)} decisions in {time.perf_counter() - began:.0f} s, faults {Counter(r[5] for r in rows if r[5]).most_common(5)}")
    for f, x in t.items():
        print(f"{f:32}{x['applies']:>8}{x['broken']:>7}{x['per 10,000'] if x['per 10,000'] is not None else '-':>9}")
    back = returned(rows)
    print(f"repaired failures that a law states: {len(back)}; the law is broken all the same for {sum(map(bool, back.values()))}: "
          + ", ".join(f"{i} ({len(g)} games)" for i, g in back.items() if g))
    if a.out:
        Path(a.out).write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
