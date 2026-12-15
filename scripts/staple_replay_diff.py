"""Replay a recorded round with the current agent code and list the decisions that now come out differently.

    python scripts/staple_replay_diff.py runs/scs-round1 [--config configs/agents/cca-001-scs.toml]

Used after a fix found by the diagnostic round to see exactly which recorded decisions it changes (the rest of the
game after the first change is counterfactual, so later differences are indicative only)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import staple_round_report as R  # noqa: E402
from agent_replay import request_from_row  # noqa: E402
from commander_lab.catalogue import Catalogue  # noqa: E402
from commander_lab.deterministic import try_resolve  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--config", default=str(ROOT / "configs/agents/cca-001-scs.toml"))
    a = ap.parse_args()
    cat = Catalogue.load(ROOT / "data/catalogue/lab-decks-v1.json")
    diffs = []
    for g in sorted(Path(a.run).iterdir()):
        if not (g / "game.json").exists():
            continue
        game = json.loads((g / "game.json").read_text(encoding="utf-8"))
        for i, seat in enumerate(game["seats"]):
            p = R.make(seat, game, i, Path(a.config), True, cat)
            for line in (g / "decisions" / f"seat{i}.jsonl").open(encoding="utf-8"):
                row = json.loads(line)
                req = request_from_row(row)
                if try_resolve(req) is not None:
                    continue
                d = p.decide(req)
                if d.params != row.get("decision"):
                    diffs.append((g.name, seat["name"], row["turn"], row["step"],
                                  R.choice_name(req, row["decision"]), R.choice_name(req, d.params)))
    print(f"{len(diffs)} decisions differ")
    seen = set()
    for x in diffs:
        if (x[1], x[4], x[5]) not in seen:
            seen.add((x[1], x[4], x[5]))
            print(f"  {x[0][-8:]} {x[1]} T{x[2]} {x[3]}: recorded {x[4]!r} -> now {x[5]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
