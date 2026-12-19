"""Compare two engine random traces seat by seat (engine patch 0014, docs/performance/p9-reproducibility.md).

The server writes a trace with `-Dxmage.random.trace=<file>` (add it to `[perf] jvm_flags`): one `seat` line per
player at game start, then one line per library shuffle (owner, size, resulting order of card ids) and per draw from
the top of a library (owner, card name). Card ids are seeded per player (patch 0013), so equal orders mean equal
libraries.

For each seat this prints how many shuffle and draw events the two runs share before the first difference:

    .venv\\Scripts\\python.exe scripts\\compare_seat_streams.py runs\\x\\trace-A.txt runs\\x\\trace-C.txt [--seat Kinnan]
        [--names runs\\x\\trace-B.txt]

A seat whose own decisions did not change keeps the same shuffles and draws in both runs, until the game itself
changes for it (an opponent's card that makes it shuffle or draw, a tax it pays, the game ending earlier). Exit code 0
when every seat (or the seats named with --seat) is identical over the events both runs played, else 1.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def read_trace(path: Path, known: dict[str, str] | None = None) -> tuple[dict[str, str], dict[str, list[str]]]:
    """(player id -> name, name -> [event, ...]). Only the last game in the file is kept. `known` names player ids
    for a trace without seat lines (written with -Dxmage.random.perPlayer=false); ids are seeded per player name."""
    names: dict[str, str] = dict(known or {})
    events: dict[str, list[str]] = {}
    previous = ""
    for line in path.read_text(encoding="utf-8").splitlines():
        kind, _, rest = line.partition(" ")
        if kind == "seat":
            pid, name, _key = rest.split(" ", 2)
            if previous != "seat":  # the seat lines of a new game: start again
                names, events = dict(known or {}), {}
            names[pid] = name
            events.setdefault(name, [])
        elif kind in ("shuffle", "draw"):
            pid, _, payload = rest.partition(" ")
            name = names.get(pid, pid)
            events.setdefault(name, []).append(f"{kind} {payload}")
        previous = kind
    return names, events


def first_difference(a: list[str], b: list[str]) -> int | None:
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return None


def describe(event: str) -> str:
    kind, _, payload = event.partition(" ")
    if kind == "shuffle":
        size, _, order = payload.partition(" ")
        return f"shuffle of {size} cards, order {order[:60]}..."
    return f"draw {payload}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("a", type=Path)
    ap.add_argument("b", type=Path)
    ap.add_argument("--seat", action="append", help="only judge these seats (repeatable)")
    ap.add_argument("--names", type=Path, help="take player names from this trace (same seed and players), for traces "
                                               "written with -Dxmage.random.perPlayer=false, which have no seat lines")
    args = ap.parse_args()
    known = read_trace(args.names)[0] if args.names else None
    na, ea = read_trace(args.a, known)
    nb, eb = read_trace(args.b, na or known)
    if not na and nb:
        na, ea = read_trace(args.a, nb)
    ok = True
    for name in sorted(set(ea) | set(eb)):
        a, b = ea.get(name, []), eb.get(name, [])
        diff = first_difference(a, b)
        shared = min(len(a), len(b))
        judged = not args.seat or name in args.seat
        sh = sum(1 for e in a[:shared] if e.startswith("shuffle"))
        dr = shared - sh
        if diff is None:
            tail = "" if len(a) == len(b) else f" (then run A has {len(a) - shared} more, run B {len(b) - shared} more)"
            print(f"{name}: IDENTICAL over {shared} events ({sh} shuffles, {dr} draws){tail}")
        else:
            if judged:
                ok = False
            print(f"{name}: DIFFERENT at event {diff + 1} of {shared}: A {describe(a[diff])} | B {describe(b[diff])}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
