"""A loss-driven pod round with varied tables (brief addendum 2, Joe 17 Dec 22:50).

48 games in seven table compositions, each run as its own sim (4 games at once, seats rotated every game):

    A  16  BlueFarm, Kinnan, RogThras, Sisay
    B   8  BlueFarm x2, Kinnan x2
    C   8  RogThras x2, Sisay x2
    D   4  BlueFarm x2, RogThras, Sisay
    E   4  Kinnan x2, RogThras, Sisay
    F   4  RogThras x2, BlueFarm, Kinnan
    G   4  Sisay x2, BlueFarm, Kinnan

Every deck has 48 seats in the batch. A duplicated deck's second seat is named <Deck>2 (seat names are unique in a
game); the analysis scripts group by deck (the name without the trailing digit).

Seeds: the round's registered seed R gives composition k (A=1 ... G=7) the sim seed R*100 + k, so a game is
reproduced from (R, composition, game index). The configs go to runs/<prefix>-<letter>.toml beside the runs.

    .venv\\Scripts\\python.exe scripts\\pod_round.py --round pod-r5 --seed 1717 [--only A,B]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "configs" / "cedh" / "pod-csi-v1.toml"
DECK = {"BlueFarm": ("decks/benchmark/cedh-pod-v1/bluefarm.txt", "configs/agents/csi-001.toml"),
        "Kinnan": ("decks/benchmark/cedh-pod-v1/kinnan.txt", "configs/agents/csi-001.toml"),
        "RogThras": ("decks/benchmark/cedh-pod-v1/rogthras.txt", "configs/agents/csi-001-basic.toml"),
        "Sisay": ("decks/benchmark/cedh-pod-v1/sisay.txt", "configs/agents/csi-001-basic.toml")}
COMPOSITIONS = {
    "A": (16, ["BlueFarm", "Kinnan", "RogThras", "Sisay"]),
    "B": (8, ["BlueFarm", "Kinnan", "BlueFarm", "Kinnan"]),
    "C": (8, ["RogThras", "Sisay", "RogThras", "Sisay"]),
    "D": (4, ["BlueFarm", "RogThras", "BlueFarm", "Sisay"]),
    "E": (4, ["Kinnan", "RogThras", "Kinnan", "Sisay"]),
    "F": (4, ["RogThras", "BlueFarm", "RogThras", "Kinnan"]),
    "G": (4, ["Sisay", "BlueFarm", "Sisay", "Kinnan"]),
}


def config_text(decks: list[str]) -> str:
    head = BASE.read_text(encoding="utf-8").split("[[seats]]")[0]
    # a duplicated deck's seats are all numbered (RogThras1, RogThras2): the bridge takes a 'has lost the game'
    # line that contains its own player name as its own death (BridgeCallbackProcessorService.handleChatMessage),
    # so with seats 'RogThras' and 'RogThras2' the death of RogThras2 stopped the living RogThras seat and the
    # engine waited on it until the stall watchdog (pod round 5, composition C: 4 of 8 games). No name may
    # contain another
    seen: dict[str, int] = {}
    seats = []
    for d in decks:
        seen[d] = seen.get(d, 0) + 1
        name = f"{d}{seen[d]}" if decks.count(d) > 1 else d
        deck, agent = DECK[d]
        seats.append(f'[[seats]]\nname = "{name}"\ntype = "competitive"\ndeck = "{deck}"\nagent_config = "{agent}"\n')
    return head + "\n".join(seats)


def check_names(decks: list[str]) -> None:
    names = [l.split('"')[1] for l in config_text(decks).splitlines() if l.startswith("name = ")][-len(decks):]
    bad = [(x, y) for x in names for y in names if x != y and x in y]
    if bad:
        raise SystemExit(f"seat names {bad}: one contains the other, the bridge would take a death for both")


def manifest(round_id: str, seed: int, letters: list[str] | None = None) -> list[dict]:
    """Every game of the round: composition, game index, run seed, the game's own seed and its seating (what
    commander_lab/sim.py derives), so a person can be seated in exactly an AI seat's deal."""
    import json
    import random
    sys.path.insert(0, str(ROOT))
    from commander_lab.config import load_config
    from commander_lab.sim import seating_for
    out = []
    old_path = ROOT / "runs" / f"{round_id}-manifest.json"
    old = json.loads(old_path.read_text(encoding="utf-8")) if letters and old_path.exists() else []
    for k, (letter, (games, decks)) in enumerate(COMPOSITIONS.items(), start=1):
        if letters and letter not in letters:
            # a composition not run now keeps its entries (and its config) as played
            out.extend(e for e in old if e["composition"] == letter)
            continue
        cfg_path = ROOT / "runs" / f"{round_id}-{letter}.toml"
        cfg_path.write_text(config_text(decks), encoding="utf-8")
        cfg = load_config(cfg_path)
        rng = random.Random(seed * 100 + k)
        seeds = [rng.randrange(2**31) for _ in range(games)]
        for idx in range(games):
            out.append({"composition": letter, "config": f"runs/{round_id}-{letter}.toml", "run_seed": seed * 100 + k,
                        "game_index": idx, "game_seed": seeds[idx],
                        "seats": [s.name for s in seating_for(cfg.seats, idx, cfg.sim.rotate_seats)]})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", required=True, help="run-id prefix, e.g. pod-r5")
    ap.add_argument("--seed", type=int, required=True, help="the round's registered seed")
    ap.add_argument("--only", help="compositions to run, e.g. A,B")
    a = ap.parse_args()
    env = dict(os.environ, COMMANDER_LAB_PORT_BASE=os.environ.get("COMMANDER_LAB_PORT_BASE", "23000"))
    letters = a.only.split(",") if a.only else list(COMPOSITIONS)
    import json
    for letter in letters:
        check_names(COMPOSITIONS[letter][1])
    (ROOT / "runs" / f"{a.round}-manifest.json").write_text(
        json.dumps(manifest(a.round, a.seed, letters if a.only else None), indent=1), encoding="utf-8")
    for k, letter in enumerate(COMPOSITIONS, start=1):
        if letter not in letters:
            continue
        games, decks = COMPOSITIONS[letter]
        cfg = ROOT / "runs" / f"{a.round}-{letter}.toml"
        cfg.write_text(config_text(decks), encoding="utf-8")
        seed = a.seed * 100 + k
        print(f"{time.strftime('%H:%M:%S')} {letter}: {games} games, {'+'.join(decks)}, seed {seed}", flush=True)
        subprocess.run([sys.executable, "-m", "commander_lab", "sim", "--config", str(cfg), "--games", str(games),
                        "--seed", str(seed), "--run-id", f"{a.round}-{letter}"], cwd=ROOT, env=env, check=False)
    print(f"{time.strftime('%H:%M:%S')} round {a.round} done", flush=True)


if __name__ == "__main__":
    main()
