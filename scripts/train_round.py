"""A training round of four-player games crossing three dimensions (layouts below; default v4 = 24 games).

LAYOUTS (methodology v4, docs/briefs/training-methodology-v4.md; PROGRAMME.md "Round layout v4"):

    --size 24 (default)  8 groups of 3 games: mode (gf, ia) x seeds (seen, fresh) x table (single, dup).
                         single cells play 3 games; dup cells are 3 one-game pods each. Seen single = games 1-3 of the
                         registered seen seeds (1716 gf / 171701 ia). The 6 duplicate-deck pairings rotate across rounds
                         (dup_rotation): round n takes the window of 3 pairings starting at (n-1) % 6 for one half and the
                         complementary 3 for the other, so over any 6 consecutive rounds every dup group plays every
                         pairing 3 times. Recorded in the manifest ("dup_rotation").
    --size 48            the original v3 layout described next (rounds 1-7 regenerate identically with it).
    --eval               the 48-game evaluation, unseen seeds only (12 games per mode x table); every fifth round
                         (number % 5 == 0) is flagged "eval_round" in the manifest, and a warning is printed when such a
                         round is started without --eval.

THE v3 LAYOUT (--size 48): 48 four-player games, 8 groups of 6, crossing three dimensions.

    mode   gf  active goldfish (every seat on its goldfish agent config)  |  ia  interactive (the normal configs)
    seeds  seen  fixed regression deals, identical every round             |  fresh  from the round's registered seed R
    table  single  one of each deck, 6 games in one sim                    |  dup  the six 2+2 pairings, one 1-game sim each

4 single cells (6 games each) + 24 dup cells (1 game each) = 28 sims = 48 games. Every deck has 48 seats and every
pairing 4 games. A duplicated deck's seats are <Deck>1 and <Deck>2 (no seat name may contain another: the bridge
takes a 'has lost the game' line that contains its own player name as its own death, scripts/pod_round.py).

Seeds (the registered scheme; commander_lab/sim.py derives game seeds as Random(sim seed).randrange(2**31) per game
index and rotates the written seat order left by game_index % 4 when rotate_seats is on):

    gf-seen-single           1716      base seat order, rotate (the deals of pod round 4 games 1-6)
    ia-seen-single           171701    base seat order, rotate (the deals of pod round 5 composition A games 1-6)
    gf-seen-dup  pairing p   180000+p  [X1, Y1, X2, Y2], 1 game
    ia-seen-dup  pairing p   180100+p  [X1, Y1, X2, Y2], 1 game
    gf-fresh-single          R*100+1   base order rotated left by (2N) mod 4, then the sim's rotation
    ia-fresh-single          R*100+2   same
    gf-fresh-dup pairing p   R*100+10+p  [X1, Y1, X2, Y2] rotated left by N mod 4, 1 game
    ia-fresh-dup pairing p   R*100+20+p  same
    (R = --seed, N = --number, 1 for the first round; p = 1..6 in the PAIRINGS order below)

    --eval only (unseen): gf-eval-single R*100+1 and ia-eval-single R*100+2, 12 games each (rotate); dup pairing p twice:
    gf R*100+10+p (rotation N) and R*100+30+p (rotation N+2), ia R*100+20+p and R*100+40+p, 1 game each.

Files: runs/<round>/cfg/<cell>.toml, runs/<round>/manifest.json (written before anything is launched),
runs/<round>/logs/<cell>.log; the sims' run folders are runs/<round>-<cell>/ (glob runs/<round>-*).

Resuming: a cell whose run folder already holds all its games with a finished game.json is skipped, so a re-run (or
--only) continues a round. A cell with fewer finished games is moved to runs/<round>/partial/ and played again.
--force plays the named cells again even if finished (the old folder is moved to runs/<round>/partial/ too).
Only processes this script started are ever stopped (Ctrl-C ends this script's own sims and their children).

    .venv\\Scripts\\python.exe scripts\\train_round.py --round tr-r01 --seed 1718 --number 1 [--max-games 4]
        [--only gf-seen-single,ia-fresh-dup-BlueFarm+Kinnan] [--manifest-only] [--port-base 23000]
        [--size 24|48] [--eval] [--runs-dir DIR]
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "configs" / "cedh" / "pod-csi-v1.toml"
sys.path.insert(0, str(ROOT))

DECKS = {"BlueFarm": "decks/benchmark/cedh-pod-v1/bluefarm.txt", "Kinnan": "decks/benchmark/cedh-pod-v1/kinnan.txt",
         "RogThras": "decks/benchmark/cedh-pod-v1/rogthras.txt", "Sisay": "decks/benchmark/cedh-pod-v1/sisay.txt"}
AGENT = {("ia", "BlueFarm"): "configs/agents/csi-001.toml", ("ia", "Kinnan"): "configs/agents/csi-001.toml",
         ("ia", "RogThras"): "configs/agents/csi-001-basic.toml", ("ia", "Sisay"): "configs/agents/csi-001-basic.toml",
         ("gf", "BlueFarm"): "configs/agents/csi-001-goldfish.toml", ("gf", "Kinnan"): "configs/agents/csi-001-goldfish.toml",
         ("gf", "RogThras"): "configs/agents/csi-001-basic-goldfish.toml",
         ("gf", "Sisay"): "configs/agents/csi-001-basic-goldfish.toml"}
BASE_ORDER = ["BlueFarm", "Kinnan", "RogThras", "Sisay"]   # = configs/cedh/pod-csi-v1.toml = runs/pod-r5-A.toml
PAIRINGS = [("BlueFarm", "Kinnan"), ("BlueFarm", "RogThras"), ("BlueFarm", "Sisay"),
            ("Kinnan", "RogThras"), ("Kinnan", "Sisay"), ("RogThras", "Sisay")]
SEEN_SINGLE_SEED = {"gf": 1716, "ia": 171701}
SEEN_DUP_BASE = {"gf": 180000, "ia": 180100}
MODES = ("gf", "ia")
SEEDS = ("seen", "fresh")
RUNS = ROOT / "runs"   # --runs-dir replaces it (dry runs into a scratch folder)
EVAL_EVERY = 5
SEEN_PER_GROUP = 3     # v4: games per group of the 24-game layout
MAX_SIMS = 6          # concurrent sims: port bases 200 apart keep the bridge (20000 + port % 1000 * 5) and the
                      # health (26000 + port % 1000 * 2) ranges of different sims apart (checked in commander_lab/engine.py)
MODE_LINE = {"gf": "MODE: active goldfish (no disruption expected)", "ia": "MODE: interactive"}


def rot(seq: list, k: int) -> list:
    k %= len(seq)
    return list(seq[k:]) + list(seq[:k])


def deck_of(seat_name: str) -> str:
    return re.sub(r"\d+$", "", seat_name)


def cell_defs_v3(seed: int, number: int) -> list[dict]:
    """The 28 cells of a round, in launch order (the long single cells first)."""
    out: list[dict] = []
    for seeds in SEEDS:
        for mode in MODES:
            if seeds == "seen":
                run_seed = SEEN_SINGLE_SEED[mode]
                order = list(BASE_ORDER)
            else:
                run_seed = seed * 100 + (1 if mode == "gf" else 2)
                order = rot(BASE_ORDER, 2 * number)
            out.append({"id": f"{mode}-{seeds}-single", "group": f"{mode}-{seeds}-single", "mode": mode,
                        "seeds": seeds, "table": "single", "composition": "+".join(BASE_ORDER), "pairing": None,
                        "games": 6, "run_seed": run_seed, "rotate_seats": True,
                        "seat_decks": order, "seat_names": list(order)})
    for seeds in SEEDS:
        for mode in MODES:
            for p, (x, y) in enumerate(PAIRINGS, start=1):
                if seeds == "seen":
                    run_seed = SEEN_DUP_BASE[mode] + p
                    k = 0
                else:
                    run_seed = seed * 100 + (10 if mode == "gf" else 20) + p
                    k = number
                decks = rot([x, y, x, y], k)
                names = rot([f"{x}1", f"{y}1", f"{x}2", f"{y}2"], k)
                out.append({"id": f"{mode}-{seeds}-dup-{x}+{y}", "group": f"{mode}-{seeds}-dup", "mode": mode,
                            "seeds": seeds, "table": "dup", "composition": f"{x}x2+{y}x2", "pairing": f"{x}+{y}",
                            "games": 1, "run_seed": run_seed, "rotate_seats": False,
                            "seat_decks": decks, "seat_names": names})
    for c in out:
        check_names(c["seat_names"])
    return out


def dup_rotation(number: int) -> dict:
    """Which dup pairings (indices into PAIRINGS) each dup group plays in round `number` (1-based).

    Window S = three consecutive pairings starting at (number-1) % 6, C = the other three. gf-seen and ia-fresh take S,
    gf-fresh and ia-seen take C. Over 6 consecutive rounds every group plays each pairing exactly 3 times, and in every
    round each pairing is played once by goldfish and once by interactive (seen or fresh)."""
    start = (number - 1) % len(PAIRINGS)
    win = [(start + j) % len(PAIRINGS) for j in range(SEEN_PER_GROUP)]
    comp = [(start + SEEN_PER_GROUP + j) % len(PAIRINGS) for j in range(SEEN_PER_GROUP)]
    return {"gf-seen": win, "gf-fresh": comp, "ia-seen": comp, "ia-fresh": win}


def _dup_cell(mode: str, seeds: str, p: int, run_seed: int, k: int, suffix: str = "") -> dict:
    x, y = PAIRINGS[p - 1]
    return {"id": f"{mode}-{seeds}-dup-{x}+{y}{suffix}", "group": f"{mode}-{seeds}-dup", "mode": mode, "seeds": seeds,
            "table": "dup", "composition": f"{x}x2+{y}x2", "pairing": f"{x}+{y}", "games": 1, "run_seed": run_seed,
            "rotate_seats": False, "seat_decks": rot([x, y, x, y], k),
            "seat_names": rot([f"{x}1", f"{y}1", f"{x}2", f"{y}2"], k)}


def cell_defs_v4(seed: int, number: int) -> list[dict]:
    """The 24-game layout: 8 cells of 3 games (see the module docstring)."""
    out: list[dict] = []
    for seeds in SEEDS:
        for mode in MODES:
            if seeds == "seen":
                run_seed, order = SEEN_SINGLE_SEED[mode], list(BASE_ORDER)
            else:
                run_seed, order = seed * 100 + (1 if mode == "gf" else 2), rot(BASE_ORDER, 2 * number)
            out.append({"id": f"{mode}-{seeds}-single", "group": f"{mode}-{seeds}-single", "mode": mode,
                        "seeds": seeds, "table": "single", "composition": "+".join(BASE_ORDER), "pairing": None,
                        "games": SEEN_PER_GROUP, "run_seed": run_seed, "rotate_seats": True,
                        "seat_decks": order, "seat_names": list(order)})
    rotation = dup_rotation(number)
    for seeds in SEEDS:
        for mode in MODES:
            for idx in rotation[f"{mode}-{seeds}"]:
                p = idx + 1
                if seeds == "seen":
                    out.append(_dup_cell(mode, seeds, p, SEEN_DUP_BASE[mode] + p, 0))
                else:
                    out.append(_dup_cell(mode, seeds, p, seed * 100 + (10 if mode == "gf" else 20) + p, number))
    for c in out:
        check_names(c["seat_names"])
    return out


def cell_defs_eval(seed: int, number: int) -> list[dict]:
    """The 48-game evaluation, unseen seeds only: 12 games per mode x table."""
    out: list[dict] = []
    for mode in MODES:
        order = rot(BASE_ORDER, 2 * number)
        out.append({"id": f"{mode}-eval-single", "group": f"{mode}-eval-single", "mode": mode, "seeds": "fresh",
                    "table": "single", "composition": "+".join(BASE_ORDER), "pairing": None, "games": 12,
                    "run_seed": seed * 100 + (1 if mode == "gf" else 2), "rotate_seats": True,
                    "seat_decks": order, "seat_names": list(order)})
    for mode in MODES:
        for rep, (base, k) in enumerate(((10 if mode == "gf" else 20, number), (30 if mode == "gf" else 40, number + 2)), 1):
            for p in range(1, len(PAIRINGS) + 1):
                c = _dup_cell(mode, "fresh", p, seed * 100 + base + p, k, suffix=f"-s{rep}")
                c["id"] = c["id"].replace("-fresh-", "-eval-")
                c["group"] = f"{mode}-eval-dup"
                out.append(c)
    for c in out:
        check_names(c["seat_names"])
    return out


def is_eval_round(number: int) -> bool:
    return number % EVAL_EVERY == 0


def cell_defs(seed: int, number: int, size: int = 24, eval_: bool = False) -> list[dict]:
    """Cells of a round. size 24 = v4 layout, 48 = the original v3 layout, eval_ = the unseen-only 48-game evaluation."""
    if eval_:
        return cell_defs_eval(seed, number)
    if size == 48:
        return cell_defs_v3(seed, number)
    if size == 24:
        return cell_defs_v4(seed, number)
    raise SystemExit(f"--size must be 24 or 48, not {size}")


def layout_of(size: int, eval_: bool) -> str:
    return "v4-eval48" if eval_ else ("v3-48" if size == 48 else "v4-24")


def check_names(names: list[str]) -> None:
    bad = [(x, y) for x in names for y in names if x != y and x in y]
    if bad or len(set(names)) != len(names):
        raise SystemExit(f"seat names {names}: not unique, or one contains another ({bad}); the bridge would take a "
                         f"death for both")


def config_text(cell: dict) -> str:
    """The base pod config with this cell's [sim] settings and seats."""
    head = BASE.read_text(encoding="utf-8").split("[[seats]]")[0]
    sim = {"games": cell["games"], "concurrency": cell.get("concurrency", 1), "seed": cell["run_seed"],
           "rotate_seats": "true" if cell["rotate_seats"] else "false"}
    lines, in_sim = [], False
    for ln in head.splitlines():
        s = ln.strip()
        if s.startswith("["):
            in_sim = s == "[sim]"
        m = re.match(r"(\w+)\s*=", s) if in_sim else None
        if m and m.group(1) in sim:
            lines.append(f"{m.group(1)} = {sim[m.group(1)]}")
            continue
        lines.append(ln)
    seats = [f'[[seats]]\nname = "{n}"\ntype = "competitive"\ndeck = "{DECKS[d]}"\n'
             f'agent_config = "{AGENT[(cell["mode"], d)]}"\n' for n, d in zip(cell["seat_names"], cell["seat_decks"])]
    return "\n".join(lines).rstrip() + "\n\n" + "\n".join(seats)


def slots_for(cell: dict, max_games: int) -> int:
    return min(max_games, 4, cell["games"]) if cell["table"] == "single" else 1


def manifest_games(cells: list[dict], round_id: str) -> list[dict]:
    """Every game: what commander_lab/sim.py derives from (sim seed, game index): the game seed and the seating."""
    from commander_lab.sim import seating_for
    games = []
    for c in cells:
        rng = random.Random(c["run_seed"])
        seeds = [rng.randrange(2**31) for _ in range(c["games"])]
        class _S:                                                 # seating_for only reorders
            def __init__(self, name): self.name = name
        for idx in range(c["games"]):
            seats = [s.name for s in seating_for([_S(n) for n in c["seat_names"]], idx, c["rotate_seats"])]
            games.append({"cell": c["id"], "group": c["group"], "mode": c["mode"], "seeds": c["seeds"],
                          "table": c["table"], "composition": c["composition"], "pairing": c["pairing"],
                          "run_seed": c["run_seed"], "game_index": idx, "game_seed": seeds[idx], "seats": seats,
                          "run_id": f"{round_id}-{c['id']}"})
    return games


def build_stamp() -> dict:
    def git(*a: str) -> str:
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = [l for l in git("status", "--porcelain").splitlines() if l.strip()]
    return {"head": git("rev-parse", "HEAD"), "dirty": bool(dirty), "dirty_files": len(dirty),
            "time": time.strftime("%Y-%m-%dT%H:%M:%S")}


def stamp(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def finished_games(run_dir: Path) -> list[dict]:
    out = []
    for d in sorted(run_dir.glob("2026*")):
        try:
            g = json.loads((d / "game.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if g.get("finished_at"):
            out.append(g)
    return out


def cell_done(round_id: str, cell: dict) -> bool:
    d = RUNS / f"{round_id}-{cell['id']}"
    return d.exists() and len(finished_games(d)) >= cell["games"]


def set_aside(round_dir: Path, run_dir: Path) -> None:
    if run_dir.exists():
        dest = round_dir / "partial"
        dest.mkdir(exist_ok=True)
        run_dir.rename(dest / f"{run_dir.name}-{time.strftime('%Y%m%d-%H%M%S')}")


def kill_tree(pid: int) -> None:
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)


def run_cells(round_id: str, cells: list[dict], max_games: int, port_base: int, round_dir: Path) -> None:
    (round_dir / "logs").mkdir(exist_ok=True)
    pending = list(cells)
    running: list[dict] = []
    used = 0
    try:
        while pending or running:
            for r in list(running):
                rc = r["proc"].poll()
                if rc is None:
                    continue
                r["log"].close()
                running.remove(r)
                used -= r["slots"]
                done = len(finished_games(RUNS / f"{round_id}-{r['cell']['id']}"))
                stamp(f"END   {r['cell']['id']}: exit {rc}, {done}/{r['cell']['games']} games finished, "
                      f"{(time.time() - r['t0']) / 60:.1f} min")
            while pending and used + slots_for(pending[0], max_games) <= max_games and len(running) < MAX_SIMS:
                c = pending.pop(0)
                slots = slots_for(c, max_games)
                idx = next(i for i in range(MAX_SIMS) if i not in {r["idx"] for r in running})
                env = {k: v for k, v in os.environ.items() if k not in ("COMMANDER_LAB_SHARD", "COMMANDER_LAB_GAMES")}
                env["COMMANDER_LAB_PORT_BASE"] = str(port_base + 200 * idx)
                # Reproducible replays: the pilots run in the sim's Python process, and some of their tie-breaks iterate
                # sets of strings (the colour to pay first, for one), whose order follows Python's per-process string
                # hash seed. Fixed here, two runs of a seed play the same game decision for decision with engine patch
                # 0013 (docs/performance/p9-reproducibility.md). An explicit PYTHONHASHSEED in the environment wins.
                env.setdefault("PYTHONHASHSEED", "0")
                # ... and no wall-clock limit decides a game action (planner cuts, Kinnan's dig): counted instead
                # (commander_lab/replay_mode.py); COMMANDER_LAB_DETERMINISTIC=0 in the environment restores wall time
                env.setdefault("COMMANDER_LAB_DETERMINISTIC", "1")
                run_dir = RUNS / f"{round_id}-{c['id']}"
                set_aside(round_dir, run_dir)
                c = dict(c, concurrency=slots if c["table"] == "single" else 1)
                cfg = round_dir / "cfg" / f"{c['id']}.toml"
                cfg.write_text(config_text(c), encoding="utf-8")
                log = open(round_dir / "logs" / f"{c['id']}.log", "a", encoding="utf-8")
                proc = subprocess.Popen(
                    [sys.executable, "-m", "commander_lab", "sim", "--config", str(cfg), "--games", str(c["games"]),
                     "--concurrency", str(c["concurrency"]), "--seed", str(c["run_seed"]),
                     "--run-id", f"{round_id}-{c['id']}"], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
                running.append({"cell": c, "proc": proc, "log": log, "slots": slots, "idx": idx, "t0": time.time()})
                used += slots
                stamp(f"START {c['id']}: {c['games']} game(s), seed {c['run_seed']}, {slots} slot(s), "
                      f"port base {port_base + 200 * idx}")
            time.sleep(2)
    except KeyboardInterrupt:
        for r in running:
            stamp(f"interrupted: stopping {r['cell']['id']} (pid {r['proc'].pid}, started by this script)")
            kill_tree(r["proc"].pid)
        raise


def summary_line(round_id: str, games: list[dict]) -> str:
    ok = bad = 0
    for g in games:
        d = RUNS / g["run_id"]
        found = None
        for fg in finished_games(d) if d.exists() else []:
            m = re.search(r"-g(\d+)-", fg.get("game_id", ""))
            if m and int(m.group(1)) == g["game_index"] + 1:
                found = fg
        if found and found.get("status") == "completed":
            ok += 1
        else:
            bad += 1
    return f"ROUND DONE: finished {ok}/{len(games)}, stalled or failed {bad}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--round", required=True, help="round id and run-id prefix, e.g. tr-r01")
    ap.add_argument("--seed", type=int, required=True, help="the round's registered seed R")
    ap.add_argument("--number", type=int, required=True, help="round number N (1 for the first round)")
    ap.add_argument("--max-games", type=int, default=4, help="games in progress at once (a single cell uses min(this, 4))")
    ap.add_argument("--only", help="comma-separated cell ids (or group names such as gf-seen-dup) to run")
    ap.add_argument("--manifest-only", action="store_true", help="write the configs and manifest, launch nothing")
    ap.add_argument("--port-base", type=int, default=23000, help="first COMMANDER_LAB_PORT_BASE; sims use +200 each")
    ap.add_argument("--force", action="store_true", help="play the selected cells again even if finished")
    ap.add_argument("--size", type=int, choices=(24, 48), default=24,
                    help="24 = v4 layout (default); 48 = the original v3 layout (rounds 1-7)")
    ap.add_argument("--eval", dest="eval_", action="store_true",
                    help="the 48-game unseen-only evaluation (every fifth round); ignores --size")
    ap.add_argument("--build-root", type=Path,
                    help="run the round's sims, configs and runs/ in this checkout (e.g. a worktree detached at a tag) "
                         "instead of the one holding this script; the layout code stays this script's (accept_gate.py)")
    ap.add_argument("--runs-dir", type=Path, help="with --manifest-only: write configs and manifest here instead of runs/")
    a = ap.parse_args()
    if a.max_games < 1:
        raise SystemExit("--max-games must be at least 1")
    global ROOT, BASE, RUNS
    if a.build_root:
        ROOT = a.build_root.resolve()
        BASE = ROOT / "configs" / "cedh" / "pod-csi-v1.toml"
        RUNS = ROOT / "runs"
        sys.path.insert(0, str(ROOT))
    if a.runs_dir:
        if not a.manifest_only:
            raise SystemExit("--runs-dir is for --manifest-only dry runs (the sims write to runs/ themselves)")
        RUNS = a.runs_dir
    layout = layout_of(a.size, a.eval_)
    if is_eval_round(a.number) and not a.eval_:
        print(f"WARNING: round {a.number} is an evaluation round (every {EVAL_EVERY}th): the 48-game unseen-only "
              f"evaluation is --eval; this one plays layout {layout}.", file=sys.stderr)
    if a.eval_ and not is_eval_round(a.number):
        print(f"note: round {a.number} is not a fifth round; --eval used anyway.", file=sys.stderr)
    cells = cell_defs(a.seed, a.number, a.size, a.eval_)
    round_dir = RUNS / a.round
    (round_dir / "cfg").mkdir(parents=True, exist_ok=True)
    for c in cells:
        c1 = dict(c, concurrency=min(a.max_games, 4) if c["table"] == "single" else 1)
        (round_dir / "cfg" / f"{c['id']}.toml").write_text(config_text(c1), encoding="utf-8")
    games = manifest_games(cells, a.round)
    mpath = round_dir / "manifest.json"
    old = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else None
    if old and (old.get("seed"), old.get("number")) != (a.seed, a.number):
        raise SystemExit(f"{mpath} is for seed {old.get('seed')} number {old.get('number')}; use a new --round")
    now = build_stamp()
    builds = (old or {}).get("builds") or []
    if not builds or builds[-1]["head"] != now["head"] or builds[-1]["dirty"] != now["dirty"]:
        builds.append(now)
    extra = {}
    if layout != "v3-48":        # rounds 1-7 manifests keep their original keys
        extra = {"layout": layout, "size": len(games), "eval": a.eval_, "eval_round": is_eval_round(a.number)}
        if layout == "v4-24":
            extra["dup_rotation"] = {g: [PAIRINGS[i][0] + "+" + PAIRINGS[i][1] for i in idx]
                                     for g, idx in dup_rotation(a.number).items()}
    mpath.write_text(json.dumps({
        "round": a.round, "seed": a.seed, "number": a.number, **extra, "build": builds[0], "builds": builds,
        "cells": [{k: c[k] for k in ("id", "group", "mode", "seeds", "table", "composition", "pairing", "games",
                                     "run_seed", "rotate_seats", "seat_names")} for c in cells],
        "games": games}, indent=1), encoding="utf-8")
    stamp(f"manifest: {len(games)} games in {len(cells)} cells -> {mpath} (build {now['head'][:8]}"
          f"{' dirty' if now['dirty'] else ''})")
    if a.manifest_only:
        return
    sel = None
    if a.only:
        sel = {x.strip() for x in a.only.split(",") if x.strip()}
        unknown = {x for x in sel if not any(x in (c["id"], c["group"]) for c in cells)}
        if unknown:
            raise SystemExit(f"unknown cell(s) {sorted(unknown)}")
    todo = []
    for c in cells:
        if sel is not None and c["id"] not in sel and c["group"] not in sel:
            continue
        if cell_done(a.round, c) and not a.force:
            stamp(f"SKIP  {c['id']}: already finished")
            continue
        todo.append(c)
    try:
        run_cells(a.round, todo, a.max_games, a.port_base, round_dir)
    except KeyboardInterrupt:
        stamp("interrupted")
    print(summary_line(a.round, games), flush=True)


if __name__ == "__main__":
    main()
