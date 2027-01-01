"""The present pilot against XMage's own AI (COMPUTER_MAD), one seat to three, four decks of one bracket to a table.

    python scripts/against_xmage_ai.py --decks <folder with B2..B5/*.txt> --label xai-1 --seed 1776 [--tables B2,B3,B3,B4,B4,B5] [--workers 3]
    python scripts/against_xmage_ai.py --label xai-1 --report

The decks are drawn by the seed, never chosen. Every table is played four times with the same seed, the pilot with each of the four decks once:
nobody has the better deck or seat, and as strong as the others means one win in four. The same command goes on where it stopped.

--skill: how strong XMage's AI is. 1, what the lab gives it otherwise, looks four plays ahead for three seconds at most; 10, the most its menu offers, looks ten ahead for
thirty. It thinks against a clock: do not run this beside other heavy work. Cards the pilot has no text of: build a catalogue of the decks
(python -m commander_lab.catalogue build --name more <lists>) and name it in COMMANDER_LAB_MORE_CARDS."""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import threading
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(os.environ.get("LAB_ENGINES", ROOT.parent / "CommanderAILab-engine-classes")) / "eng31"
US = "Pilot"


def config(decks: list[str], mine: int, seed: int, out: Path) -> str:
    text = (f'[game]\nmax_runtime_minutes = 180\nstall_minutes = 15\nengine_seed = true\nmax_turns = 80\nmax_decisions_per_seat = 6000\n'
            f'bridge_max_interactions_per_turn = 3000\n\n[sim]\ngames = 1\nconcurrency = 1\nseed = {seed}\nrotate_seats = false\noutput_dir = "{out.as_posix()}"\n')
    for k, d in enumerate(decks):
        text += (f'\n[[seats]]\nname = "{US}"\ntype = "competitive"\ndeck = "{d}"\nagent_config = "configs/agents/pilot-v11.toml"\n' if k == mine else
                 f'\n[[seats]]\nname = "XMage{k + 1}"\ntype = "native"\nnative_ai = "COMPUTER_MAD"\ndeck = "{d}"\n')
    return text


def drawn(folder: Path, tables: list[str], seed: int) -> list[list[str]]:
    rng, packs, out = random.Random(seed), {}, []
    for b in tables:
        if b not in packs:
            packs[b] = sorted(p.resolve().as_posix() for p in folder.glob(f"**/{b}/*.txt"))
            rng.shuffle(packs[b])
        out.append([packs[b].pop() for _ in range(4)])
    return out


def out_of_it(game: Path) -> bool:
    """Our seat had lost already when the game broke off: a loss, whoever would have won."""
    last, told = None, game.parent / "privileged" / "game_events.jsonl"
    if not told.exists():                                                                # it never began
        return False
    for line in told.open(encoding="utf-8", errors="replace"):
        if '"players"' in line:
            last = line
    try:
        return any(p["name"] == US and p.get("has_left") for p in json.loads(last or "{}").get("players", ()))
    except ValueError:                                                                   # the last line of a game that was killed
        return False


def settled(game: Path) -> bool:
    """Nothing more to learn from playing it again."""
    status = json.loads(game.read_text(encoding="utf-8")).get("status")
    return status == "completed" or status == "failed" and out_of_it(game)


def report(out: Path) -> None:
    plan, rows = json.loads((out / "plan.json").read_text(encoding="utf-8")), []
    for g in plan:
        found = sorted((out / g["id"]).glob("2*/game.json"))
        j = json.loads(found[-1].read_text(encoding="utf-8")) if found else {}
        rows.append({**g, "status": j.get("status"), "why": j.get("termination_reason"), "winner": j.get("winner"), "turns": j.get("turns"),
                     "settled": bool(found) and settled(found[-1])})
    done = [r for r in rows if r["settled"]]
    for r in rows:
        print(f"{r['id']:10} {r['bracket']} {Path(r['decks'][r['mine']]).stem:45.45} {r['status'] or '-':10} {'WON' if r['winner'] == US else 'lost, out before the game broke off' if r['settled'] and r['status'] == 'failed' else 'lost to ' + Path(r['decks'][int(r['winner'][5:]) - 1]).stem if r['winner'] else r['why'] or ''} {r['turns'] or ''}")
    n, w = len(done), sum(r["winner"] == US for r in done)
    if n:
        print(f"{w} of {n} won; as strong as XMage's AI would be {n / 4:.1f}; chance of so many or more by luck {sum(comb(n, k) * .25 ** k * .75 ** (n - k) for k in range(w, n + 1)):.2g}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--decks", type=Path)
    ap.add_argument("--label", required=True)
    ap.add_argument("--seed", type=int, default=1776)
    ap.add_argument("--tables", default="B2,B3,B3,B4,B4,B5")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--port", type=int, default=53000)
    ap.add_argument("--skill", type=int, default=10)
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    out = ROOT / "runs" / a.label
    if a.report:
        report(out)
        return 0
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "plan.json").exists():
        tables = a.tables.split(",")
        plan = [{"id": f"t{t + 1}-{k + 1}", "bracket": tables[t], "decks": decks, "mine": k, "seed": a.seed * 1000 + t}
                for t, decks in enumerate(drawn(a.decks, tables, a.seed)) for k in range(4)]
        (out / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    if a.plan_only:
        return 0
    todo = [g for g in sorted(plan, key=lambda g: (g["mine"], g["id"])) if not any(settled(f) for f in (out / g["id"]).glob("2*/game.json"))]
    lock = threading.Lock()

    def work(w: int) -> None:
        while True:
            with lock:
                if not todo:
                    return
                g = todo.pop(0)
            file = out / f"{g['id']}.toml"
            file.write_text(config(g["decks"], g["mine"], g["seed"], out), encoding="utf-8")
            env = dict(os.environ, COMMANDER_LAB_PORT_BASE=str(a.port + 200 * w), PYTHONHASHSEED="0", COMMANDER_LAB_PATCH_CLASSES=str(ENGINE), COMMANDER_LAB_GAME_SEEDS=str(g["seed"]), COMMANDER_LAB_AI_SKILL=str(a.skill))
            with (out / f"{g['id']}.log").open("w", encoding="utf-8") as log:
                subprocess.run([sys.executable, "-m", "commander_lab", "sim", "--config", str(file), "--games", "1", "--run-id", g["id"]], cwd=ROOT, env=env, stdout=log,
                               stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, check=False)
            print(f"{g['id']} done", flush=True)

    threads = [threading.Thread(target=work, args=(w,)) for w in range(a.workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    report(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
