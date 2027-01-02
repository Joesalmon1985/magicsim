"""The pilot that lives in the engine (native-pilot/) among the cEDH specialists, beside D and a specialist in the same seat of the same deal.

    python scripts/native_match.py --label nm-1 --seed 1780 --tables 6 --arms s,e,d [--skill 8] [--workers 3]
    python scripts/native_match.py --label nm-1 --report

A table is four of the six decks, drawn by the seed. Arm s: all four seats are the specialists (one game: a comparison for every seat). Arms e and d: the
seat of the focal deck (one of four, by turns; --all-seats: each of them) is the native pilot or D, the other three stay specialists. A game that was broken
off is counted as not won and named."""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(os.environ.get("LAB_ENGINES", ROOT.parent / "CommanderAILab-engine-classes")) / os.environ.get("NATIVE_ENGINE", "eng32")
if not (ENGINE / "commanderlab" / "pilot").is_dir():
    raise SystemExit(f"no native pilot in {ENGINE}: set LAB_ENGINES and NATIVE_ENGINE")
DECKS = {"bluefarm": ("cedh-pod-v1", "csi-001"), "kinnan": ("cedh-pod-v1", "csi-001"), "sisay": ("cedh-pod-v1", "csi-001-basic"), "rogthras": ("cedh-pod-v1", "csi-001-basic"),
         "rogsi": ("cedh-six-v1", "csi-001-basic"), "hashaton": ("cedh-six-v1", "csi-001-basic")}
PILOT = "commanderlab.pilot.NativePilot"


def config(g: dict, out: Path) -> str:
    head = (ROOT / "configs/cedh/pod-six-v1.toml").read_text(encoding="utf-8").split("[[seats]]")[0]
    head = head.replace("games = 48", "games = 1").replace("concurrency = 4 ", "concurrency = 1 ").replace("seed = 1\n", f'seed = {g["seed"]}\noutput_dir = "{out.as_posix()}"\n').replace("rotate_seats = true", "rotate_seats = false")
    for k, d in enumerate(g["decks"]):
        folder, agent = DECKS[d]
        deck = f'deck = "decks/benchmark/{folder}/{d}.txt"'
        if k != g["focal"] or g["arm"] == "s":
            head += f'\n[[seats]]\nname = "{d.capitalize()}"\ntype = "competitive"\n{deck}\nagent_config = "configs/agents/{agent}.toml"\n'
        elif g["arm"] == "d":
            head += f'\n[[seats]]\nname = "{d.capitalize()}"\ntype = "competitive"\n{deck}\nagent_config = "configs/agents/pilot-v11.toml"\n'
        else:
            head += f'\n[[seats]]\nname = "{d.capitalize()}"\ntype = "native"\nnative_ai = "COMPUTER_MONTE_CARLO"\n{deck}\n'
    return head


def found(out: Path, g: dict) -> dict | None:
    for f in sorted((out / g["id"]).glob("2*/game.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        if r.get("winner") or r.get("completed") or r.get("status") == "completed":
            return r
    return None


def report(out: Path) -> None:
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    won: dict[str, dict] = {}
    for g in plan:
        r = found(out, g)
        if r is None:
            continue
        w = r.get("winner")
        for k, d in enumerate(g["decks"]):
            if g["arm"] == "s" or k == g["focal"]:
                won.setdefault(f"{g['table']}/{d}", {})[g["arm"]] = (w == d.capitalize(), r.get("turns") or r.get("final_turn"), w)
    arms = [x for x in "sed" if any(x in v for v in won.values())]
    both = {k: v for k, v in sorted(won.items()) if all(x in v for x in arms)}
    for k, v in both.items():
        print(f"{k:16}", "  ".join(f"{x}: {'WON' if v[x][0] else 'lost'} T{v[x][1]} ({v[x][2]})" for x in arms))
    print(len(both), "matched;", ", ".join(f"{x} {sum(v[x][0] for v in both.values())}" for x in arms))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", required=True)
    ap.add_argument("--seed", type=int, default=1780)
    ap.add_argument("--tables", type=int, default=6)
    ap.add_argument("--arms", default="s,e,d")
    ap.add_argument("--all-seats", action="store_true")
    ap.add_argument("--skill", type=int, default=8)
    ap.add_argument("--rate", type=int, default=100, help="moves a second: thinking is counted in moves, so that a busy machine plays as well as an idle one; 0: by the clock")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--port", type=int, default=55000)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    out = ROOT / "runs" / a.label
    if a.report:
        report(out)
        return 0
    out.mkdir(parents=True, exist_ok=True)
    (out / "pid.txt").write_text(f"{os.getpid()} {int(time.time())}\n")       # to stop exactly this run
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8")) if (out / "plan.json").exists() else []
    have = {g["id"] for g in plan}
    for t in range(a.tables):
        decks = random.Random(f"{a.seed}/{t}").sample(sorted(DECKS), 4)
        for arm in a.arms.split(","):
            for k in [0] if arm == "s" else range(4) if a.all_seats else [t % 4]:
                g = {"id": f"t{t:02d}-{arm}{'' if arm == 's' else k}", "table": f"t{t:02d}", "arm": arm, "decks": decks, "focal": k, "seed": a.seed * 1000 + t}
                if g["id"] not in have:
                    plan.append(g)
    (out / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    todo = [g for g in plan if found(out, g) is None]
    lock = threading.Lock()

    def work(w: int) -> None:
        while True:
            with lock:
                if not todo:
                    return
                g = todo.pop(0)
            file = out / f"{g['id']}.toml"
            file.write_text(config(g, out), encoding="utf-8")
            env = dict(os.environ, COMMANDER_LAB_PORT_BASE=str(a.port + 200 * w), PYTHONHASHSEED="0", PYTHONIOENCODING="utf-8", COMMANDER_LAB_PATCH_CLASSES=str(ENGINE),
                       COMMANDER_LAB_GAME_SEEDS=str(g["seed"]), COMMANDER_LAB_AI_SKILL=str(a.skill), COMMANDER_LAB_NATIVE_PILOT=PILOT,
                       COMMANDER_LAB_SERVER_JVM=f"-Dpilot.skill={a.skill} -Dpilot.rate={a.rate} -Dpilot.log=true -Dpilot.logfile={(out / (g['id'] + '.pilot.txt')).as_posix()} -Dxmage.copy.lazyCards=true -Dpilot.combos={(ROOT / 'data/combos/base.json').as_posix()}")
            with (out / f"{g['id']}.log").open("w", encoding="utf-8") as log:
                subprocess.run([sys.executable, "-m", "commander_lab", "sim", "--config", str(file), "--games", "1", "--run-id", g["id"]], cwd=ROOT, env=env, stdout=log,
                               stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, check=False)
            r = found(out, g)
            print(g["id"], "winner", r and r.get("winner"), flush=True)

    threads = [threading.Thread(target=work, args=(w,)) for w in range(a.workers)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    report(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
