"""The M3 gameplay check: interaction casts, holds and RISKY waits in goldfish games (docs/cedh/architecture/AUDIT.md M3).

Reads the goldfish assertion (``csi.m0.goldfish``, written by csi/goldfish.audit) of every goldfish seat of a training
round and prints the counts per deck. Exit status 1 when any count is not 0, or when a goldfish game has no assertion
record (the pilot did not run in goldfish mode).

    .\\.venv\\Scripts\\python.exe scripts\\goldfish_audit.py runs\\tr-r09m3
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

KEYS = ("interaction_casts", "holds", "risky_waits", "interaction_recs")


def audit(round_dir: Path) -> tuple[dict[str, dict], list[str]]:
    import train_report as tr
    manifest, rows = tr.load_games(round_dir)
    per: dict[str, dict] = {}
    problems: list[str] = []
    for r in rows:
        if r["mode"] != "gf":
            continue
        if r["status"] != "completed":
            problems.append(f"{r['game_id']}: status {r['status']} (not audited)")
            continue
        m0s = tr.load_m0(r)
        for seat in r["seats"]:
            deck = tr.deck_of(seat)
            a = per.setdefault(deck, {"seats": 0, "audited": 0, **{k: 0 for k in KEYS}, "samples": []})
            a["seats"] += 1
            g = (m0s.get(seat) or {}).get("goldfish")
            if g is None:
                problems.append(f"{r['game_id']} {seat}: no goldfish assertion record")
                continue
            a["audited"] += 1
            for k in KEYS:
                a[k] += g.get(k, 0)
            for x in g.get("samples") or []:
                if len(a["samples"]) < 8:
                    a["samples"].append(dict(x, game=r["game_id"], seat=seat))
    return per, problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("round_dir", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    per, problems = audit(a.round_dir)
    bad = bool(problems)
    print(f"{'deck':10} {'seats':>5} {'audited':>7} " + " ".join(f"{k:>17}" for k in KEYS))
    for d, v in sorted(per.items()):
        print(f"{d:10} {v['seats']:5} {v['audited']:7} " + " ".join(f"{v[k]:17}" for k in KEYS))
        bad = bad or any(v[k] for k in KEYS)
        for x in v["samples"]:
            print(f"    {x['game']} {x['seat']} t{x['turn']} {x['what']}: {x['detail']}")
    for p in problems[:10]:
        print("PROBLEM", p)
    if a.json:
        a.json.write_text(json.dumps({"per_deck": per, "problems": problems}, indent=1), encoding="utf-8")
    print("FAIL" if bad else "PASS: all counts 0")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
