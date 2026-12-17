"""The goldfish gate of a loss-driven round (brief addendum 4 and 5, Joe 17 Dec 22:50).

48 goldfish per deck: 24 on the fixed regression seeds (the gate's per-deck seeds, reused every round) and 24 on a
fresh registered seed (docs/cedh/seeds.md, registered before use). Each deck's pod pilot plays in pure goldfish mode
(configs/agents/*-goldfish.toml: the same win engine, the multiplayer executioners off) against three inert seats,
to its own finish (own turn 10 at most), one game per deck at a time (four XMage sessions: the memory cap).

    run:      python scripts/goldfish_round.py run --build b5 --fresh-seed 181701
              (runs/gate-gf-b5-fixed-<deck>, runs/gate-gf-b5-s181701-<deck>; --part fixed|fresh for one half)
    compare:  python scripts/goldfish_round.py compare <old gate json>... -- <new gate json>...
              (each side: the fixed and fresh runs' runs/gate-<label>.json; games paired by run and game index)

Run from a worktree checked out at a build to gate that build: the runs then land in that worktree's runs/.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAMES = 24


def run(build: str, fresh_seed: int, part: str | None) -> None:
    gate = [sys.executable, str(ROOT / "scripts" / "goldfish_gate.py"), "--games", str(GAMES), "--agent-config",
            "csi-goldfish"]
    if part in (None, "fixed"):
        subprocess.run(gate + ["--label", f"gf-{build}-fixed"], cwd=ROOT, check=False)
    if part in (None, "fresh"):
        subprocess.run(gate + ["--label", f"gf-{build}-s{fresh_seed}", "--seed", str(fresh_seed)], cwd=ROOT,
                       check=False)


def _load(paths: list[str]) -> dict[str, dict[tuple[str, int], dict]]:
    """deck -> (seed set, game index) -> row. The seed set is 'fixed' or the fresh seed from the label."""
    out: dict[str, dict[tuple[str, int], dict]] = {}
    for p in paths:
        label = Path(p).stem
        m = re.search(r"-(fixed|s\d+)$", label)
        part = m.group(1) if m else label
        for deck, rows in json.loads(Path(p).read_text(encoding="utf-8")).items():
            for r in rows:
                g = re.search(r"-g(\d+)-", r["game"])
                out.setdefault(deck, {})[(part, int(g.group(1)) if g else len(out.get(deck, {})))] = r
    return out


def _turn(r: dict) -> int | None:
    return r.get("own_turns") if r.get("result") == "PASS" else None


def stats(rows: list[dict]) -> dict:
    wins = [_turn(r) for r in rows if _turn(r) is not None]
    n = len(rows) or 1
    lost = [r for r in rows if "pilot lost the game" in str(r.get("why"))]
    return {"games": len(rows), "by_turn": [100 * sum(1 for t in wins if t <= k) / n for k in range(1, 11)],
            "median": statistics.median(wins) if wins else None,
            "mean": round(statistics.mean(wins), 2) if wins else None,
            "no_win": len(rows) - len(wins), "self_inflicted": len(lost),
            "cut": sum(1 for r in rows if "cut off" in str(r.get("why")))}


def compare(old: list[str], new: list[str]) -> str:
    a, b = _load(old), _load(new)
    lines = []
    for deck in sorted(set(a) | set(b)):
        keys = sorted(set(a.get(deck, {})) & set(b.get(deck, {})))
        so, sn = stats([a[deck][k] for k in keys]), stats([b[deck][k] for k in keys])
        lines += [f"### {deck} ({len(keys)} paired games)", "",
                  "| Build | " + " | ".join(f"T{k}" for k in range(1, 11)) + " | Median | Mean | No win | Lost to the inert seats | Cut off |",
                  "|---|" + "---|" * 15]
        for name, s in (("old", so), ("new", sn)):
            lines.append(f"| {name} | " + " | ".join(f"{v:.0f}%" for v in s["by_turn"]) +
                         f" | {s['median']} | {s['mean']} | {s['no_win']} | {s['self_inflicted']} | {s['cut']} |")
        diff = []
        for k in keys:
            to, tn = _turn(a[deck][k]), _turn(b[deck][k])
            if to != tn:
                kind = ("improved" if (tn is not None and (to is None or tn < to)) else "regressed")
                diff.append(f"| {k[0]} g{k[1]:02d} | {to or '-'} | {tn or '-'} | {kind} | "
                            f"{a[deck][k].get('why')} -> {b[deck][k].get('why')} |")
        lines.append("")
        if diff:
            lines += ["| Seed | Old win turn | New win turn | | Old -> new |", "|---|---|---|---|---|"] + diff
        else:
            lines.append("Same own-turn result on every paired seed.")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--build", required=True)
    r.add_argument("--fresh-seed", type=int, required=True)
    r.add_argument("--part", choices=("fixed", "fresh"))
    c = sub.add_parser("compare")
    c.add_argument("paths", nargs="+", help="old gate jsons, then --, then new gate jsons")
    a, rest = ap.parse_known_args()
    if a.cmd == "run":
        run(a.build, a.fresh_seed, a.part)
        return
    allp = a.paths + rest
    if "--" in allp:
        i = allp.index("--")
        old, new = allp[:i], allp[i + 1:]
    else:
        half = len(allp) // 2
        old, new = allp[:half], allp[half:]
    print(compare(old, new))


if __name__ == "__main__":
    main()
