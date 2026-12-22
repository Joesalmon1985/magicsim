"""Did two rounds play the same games? Pairs their games by deal (game seed and seats) and compares each pair.

Usage:
    python scripts/compare_rounds.py perf-base perf-new [--show]

Two levels per pair, both over every seat:
    exact   every recorded decision: what the seat saw, what it was offered, what it chose (scripts/compare_games.py)
    acts    every decision that was not a pass, in order, with the same content except the engine's message counter and
            the numbers in its short ids (relabel). For a
            change that lets the server pass more priorities itself: the passes may be fewer, the plays may not differ.
Winner, turns and elimination order are compared as well. Exit code 0 when every pair has the same outcome and acts and no
game is missing or unfinished in the second round.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import compare_games as cg  # noqa: E402


def deals(round_id: str) -> dict[tuple, Path]:
    man = json.loads((ROOT / "runs" / round_id / "manifest.json").read_text(encoding="utf-8"))
    out = {}
    for g in man["games"]:
        for d in sorted((ROOT / "runs" / g["run_id"]).glob(f"20*-g{g['game_index'] + 1:02d}-*")):
            if (d / "game.json").exists():
                out[(g["game_seed"], tuple(g["seats"]))] = d
    return out


KEEP = ("turn", "step", "decision_type", "message", "observation", "legal", "decision", "accepted", "is_pass")
SHORT_ID = re.compile(r"\bp\d+\b|(?<=Unknown \()[0-9a-f]{8}(?=\))")   # and the start of an object id in a target the bridge cannot name


def relabel(rows: list[dict]) -> list[dict]:
    """The engine's short ids (p17) numbered by first appearance to this seat. The engine hands them out as it builds views,
    so a build that skips views nobody reads numbers the same objects differently; one name must still mean one object."""
    names: dict[str, str] = {}
    return [json.loads(SHORT_ID.sub(lambda m: names.setdefault(m[0], f"#{len(names) + 1}"), json.dumps(r))) for r in rows]


def acts(game: Path) -> dict[str, list[dict]]:
    out = {}
    for f in sorted((game / "decisions").glob("seat*.jsonl")):
        with open(f, encoding="utf-8") as fh:
            rows = [json.loads(x) for x in fh if x.strip()]
        rows = relabel([{k: r.get(k) for k in KEEP} for r in rows if not (r.get("is_pass") and r.get("decision_type") == "GAME_SELECT")])
        out[f.stem] = [{k: v for k, v in cg.signature(cg._first_decision(r) if i == 0 else r).items() if k != "game_seq"}
                       for i, r in enumerate(rows)]
    return out


def pair(key: tuple, a: Path, b: Path) -> dict:
    rep = cg.compare(a, b)
    res = {"deal": key[0], "seats": "/".join(key[1]), "same_outcome": rep["outcome_a"] == rep["outcome_b"],
           "exact": rep["identical"], "a": f"{rep['outcome_a']['winner']} T{rep['outcome_a']['turns']} {rep['outcome_a']['status']}",
           "b": f"{rep['outcome_b']['winner']} T{rep['outcome_b']['turns']} {rep['outcome_b']['status']}",
           "n": [sum(s[k] for s in rep["seats"].values()) for k in ("decisions_a", "decisions_b")], "acts": True}
    if rep["identical"]:
        return res
    firsts = [(s["first_difference"]["turn"] or 0, seat, s["first_difference"]) for seat, s in rep["seats"].items() if "first_difference" in s]
    if firsts:
        t, seat, d = min(firsts, key=lambda x: (x[0], x[1]))
        res["first"] = f"turn {t} {seat} #{d['index']}: {d['where']}"[:300]
    x, y = acts(a), acts(b)
    for seat in sorted(set(x) | set(y)):
        p, q = x.get(seat, []), y.get(seat, [])
        if p != q:
            res["acts"] = False
            i = next((i for i, (m, n) in enumerate(zip(p, q)) if m != n), min(len(p), len(q)))
            res["first_act"] = f"{seat} act #{i} of {len(p)}/{len(q)}: " + (cg.first_diff(p[i], q[i]) if i < min(len(p), len(q)) else "one list ends")[:300]
            break
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--show", action="store_true", help="a line per pair, not only for the pairs that differ")
    args = ap.parse_args()
    a, b = deals(args.a), deals(args.b)
    keys = [k for k in a if k in b]
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(pair, keys, [a[k] for k in keys], [b[k] for k in keys]))
    for r in res:
        if args.show or not (r["acts"] and r["same_outcome"]):
            print(f"{r['deal']:>11} {r['seats']}: {r['a']} | {r['b']}  decisions {r['n'][0]}/{r['n'][1]}  "
                  f"{'exact' if r['exact'] else 'same acts' if r['acts'] else 'DIFFERENT'}")
            for k in ("first", "first_act"):
                if k in r and not r["acts"]:
                    print(f"      {k}: {r[k]}")
    missing = [k for k in a if k not in b]
    unfinished = [r for r in res if "completed" not in r["b"]]
    print(f"{args.a} against {args.b}: {len(res)} pairs; same outcome {sum(r['same_outcome'] for r in res)}, "
          f"exact {sum(r['exact'] for r in res)}, same acts {sum(r['acts'] for r in res)}; decisions "
          f"{sum(r['n'][0] for r in res)} -> {sum(r['n'][1] for r in res)}; missing {len(missing)}, unfinished {len(unfinished)}")
    return 0 if all(r["same_outcome"] and r["acts"] for r in res) and not missing and not unfinished else 1


if __name__ == "__main__":
    raise SystemExit(main())
