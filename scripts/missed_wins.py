"""The missed wins of docs/pool/MISSED-WINS.md as positions in the real engine, the present pilot at the seat and three that do nothing beside it.

    python scripts/missed_wins.py --label now [--deck B4-araumi] [--port 47000]

Each must be won. The positions are in scenarios/missed-wins.json: cards of the deck's own list, never the recorded game."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from combo_engine import POOL, ROOT, config, result


def lacking(sc: dict, file: str) -> list[str]:
    """The engine puts down only what the deck holds, and a game with more would stand still."""
    held = {m[2].strip(): int(m[1]) for m in re.finditer(r"^(\d+) (.+)$", (ROOT / file).read_text(encoding="utf-8"), re.M)}
    asked = Counter([*sc["hand"], *sc["battlefield"], *sc["graveyard"]])
    return [n for n, k in asked.items() if k > held.get(n, 0)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--deck", action="append", default=[])
    ap.add_argument("--port", type=int, default=47000)
    a = ap.parse_args()
    every = [s for s in json.loads((ROOT / "scenarios" / "missed-wins.json").read_text(encoding="utf-8")) if not a.deck or s["deck"] in a.deck]
    files = {d["id"]: d["file"] for f in ("decks.json", "generic.json") for d in json.loads((POOL / f).read_text(encoding="utf-8"))["decks"]}
    if short := {s["id"]: x for s in every if (x := lacking(s, files[s["deck"]]))}:
        raise SystemExit(f"not in the deck so often: {short}")
    bad = 0
    for k, deck in enumerate(dict.fromkeys(s["deck"] for s in every)):
        mine, run = [s for s in every if s["deck"] == deck], f"missed-{a.label}-{deck}"
        out = ROOT / "runs" / f"missed-{a.label}" / deck
        out.mkdir(parents=True, exist_ok=True)
        with (out / "log.txt").open("w", encoding="utf-8") as log:
            subprocess.run([sys.executable, "-m", "commander_lab", "sim", "--config", str(config(deck, mine, out)), "--games", str(len(mine)), "--run-id", run, "--seed", "4242"],
                           cwd=ROOT, env=dict(os.environ, COMMANDER_LAB_PORT_BASE=str(a.port + 40 * k)), stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, check=False)
        got = {int(m[1]) - 1: result(g, mine[int(m[1]) - 1]) for g in (ROOT / "runs" / run).glob("20[0-9]*")
               if (m := re.search(r"-g(\d+)-", g.name)) and (g / "game.json").exists()}
        for i, sc in enumerate(mine):
            r = got.get(i, {"result": "no game"})
            bad += r["result"] != "won"
            print(f"{'PASS' if r['result'] == 'won' else 'FAIL'} {sc['id']} {r}", flush=True)
    return int(bad > 0)


if __name__ == "__main__":
    raise SystemExit(main())
