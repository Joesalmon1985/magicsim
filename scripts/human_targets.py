"""Deals a person won, as targets for the pilots: data/training/human-targets.json.

    python scripts/human_targets.py                        D of this tree on every target
    python scripts/human_targets.py --build d-11           a frozen build instead
    python scripts/human_targets.py --only teneb --label x

The pilot gets the person's seat, deck and cards, against the same frozen opponents. A target is met when it wins on the person's own turn or
before. The cards are the same, the games are not: opponents answer what the pilot does. So one met target proves little by itself: each comes
with ``others``, deals of the same deck that nobody has played, to show that what was learnt is the deck and not this deal. Nothing in the pilot
may know a target's seed, hand or moves."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from line_bench import own_turns  # noqa: E402

TARGETS = ROOT / "data" / "training" / "human-targets.json"
ENGINE = ROOT.parent / "CommanderAILab-engine-classes" / "eng30"
AGENT, SEAT = "configs/agents/pilot-v11.toml", "Pilot"


def config(t: dict, seed: int, build: str | None, out: Path) -> str:
    text = (f'[game]\nmax_runtime_minutes = 45\nstall_minutes = 10\nengine_seed = true\nmax_turns = {t.get("max_turns", 60)}\nmax_decisions_per_seat = 6000\n'
            f'bridge_max_interactions_per_turn = 3000\n\n[sim]\ngames = 1\nconcurrency = 1\nseed = {seed}\nrotate_seats = false\noutput_dir = "{out.as_posix()}"\n'
            f'\n[perf]\nrecording = "full"\n')
    for s in t["seats"]:
        mine = s["name"] == SEAT
        b = build if mine else t["opponents"]
        text += f'\n[[seats]]\nname = "{s["name"]}"\ntype = "competitive"\ndeck = "{s["deck"]}"\nagent_config = "{AGENT}"\n' + (f'build = "{b}"\n' if b else "")
    return text


def deals(t: dict) -> list[tuple[str, int]]:
    return [(t["id"], t["game_seed"]), *((f"{t['id']}-other{k}", s) for k, s in enumerate(t.get("others") or [], 1))]


def outcome(run: Path, t: dict) -> dict:
    found = sorted(run.glob("2*/game.json"))
    if not found:
        return {"status": "no game"}
    j = json.loads(found[-1].read_text(encoding="utf-8"))
    seat = [s["name"] for s in t["seats"]].index(SEAT)
    return {"status": j.get("status"), "why": j.get("termination_reason"), "winner": j.get("winner"), "own_turn": own_turns(found[-1].parent, SEAT, seat)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build")
    ap.add_argument("--only", default="")
    ap.add_argument("--label", default="now")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    todo = [(t, n, s) for t in json.loads(TARGETS.read_text(encoding="utf-8"))["targets"] if a.only in t["id"] for n, s in deals(t)]
    out = ROOT / "runs" / f"targets-{a.label}"
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONUTF8="1", COMMANDER_LAB_DETERMINISTIC="1")
    env.setdefault("COMMANDER_LAB_PATCH_CLASSES", str(ENGINE))
    live: list[subprocess.Popen] = []
    for k, (t, name, seed) in enumerate(todo):
        if len(live) >= a.workers:
            live.pop(0).wait()
        cfg = out / f"{name}.toml"
        cfg.write_text(config(t, seed, a.build, out), encoding="utf-8")
        with open(out / f"{name}.log", "w", encoding="utf-8") as log:
            live.append(subprocess.Popen([sys.executable, "-m", "commander_lab", "sim", "--config", str(cfg), "--games", "1", "--run-id", name], cwd=ROOT,
                                         env=dict(env, COMMANDER_LAB_PORT_BASE=str(46000 + 100 * (k % 40))), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT))
    for p in live:
        p.wait()
    wins = []
    for t, name, _s in todo:
        r = outcome(out / name, t)
        won = r.get("winner") == SEAT
        wins += [r["own_turn"]] if won else []
        goal = f"  target own turn {t['own_turn']}: {'MET' if won and r['own_turn'] <= t['own_turn'] else 'not met'}" if name == t["id"] else ""
        print(f"{name:28} {'WON' if won else 'not won'} at own turn {r.get('own_turn')}  ({r.get('why') or r['status']}, winner {r.get('winner')}){goal}")
    print(f"{len(wins)} of {len(todo)} won" + (f", median own turn {statistics.median(wins)}" if wins else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
