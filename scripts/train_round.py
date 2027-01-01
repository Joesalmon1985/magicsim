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

LAYOUT gf24 (methodology v5, docs/briefs/goldfish-architecture-v5.md section 8; PROGRAMME.md "Round layout v5"):
    --layout gf24        24 goldfish games, every one a single pod with one of each deck (no duplicate pods). A deal is
                         (game seed, seat order); each game is its own 1-game cell played with the game seed forced
                         (COMMANDER_LAB_GAME_SEEDS). The seat order of a deal is BASE_ORDER rotated left by k (k = 0..3):
                         each deck sits in each seat 6 times over the round. 12 deals are SEEN (already played: chosen
                         from earlier rounds' goldfish single-pod games, see seen_deals), 12 are UNSEEN: game i of
                         Random(R*100+50) (R = --seed, a newly registered seed), seat rotation (i + N) % 4.
    --seen-from IDS     comma-separated round ids, newest first, to pick seen deals from (default: every earlier round
                         tr-rNN of the same series, newest first). A gf24 round is itself a source: its 24 deals count.
LAYOUT mix24 (methodology v6; PROGRAMME.md "Round layout v6"):
    --layout mix24       24 one-game cells, one of each deck in each: 6 goldfish seen, 6 goldfish unseen, 6 interactive seen,
                         6 interactive unseen. Six games cannot use four seat rotations equally, so the unseen six take two of
                         them twice and the seen six the other two: in each mode every deck sits in each seat 3 times. Unseen
                         deals: games 0-5 (goldfish) and 6-11 (interactive) of Random(R*100+60), refused when any manifest
                         under runs/ already holds the seed. Interactive seen deals come first from earlier interactive
                         games of these rounds, then from goldfish ones; no deal is played twice in a round.
LAYOUT dev24 (methodology v8; docs/cedh/training/METHOD.md):
    --layout dev24       24 one-game cells over the six decks: 6 goldfish and 18 interactive, half of each seen and half
                         unseen. In each mode every deck sits equally often in each seat (goldfish once, interactive three
                         times); how often two decks meet is even within the round and over the rounds. Seen deals are the
                         previous round's unseen ones with their own pods; what a six24 round lacks for that comes from
                         earlier rounds, marked "note" in the origin. Unseen deals: draws 0-2 (goldfish) and 3-11
                         (interactive) of Random(R*100+80), refused when any manifest under runs/ already holds the seed.
LAYOUT dev48 (from round 21, asked for on 25 December 2026):
    --layout dev48       two dev24 blocks: 12 goldfish and 36 interactive games, each block with its own equal seats. The unseen
                         deals are draws 0-11 and 12-23 of Random(R*100+80). The seen deals of the blocks are the two halves of
                         the previous round's unseen ones; after a dev24 round the second block's come from earlier rounds.
LAYOUT dev96 and val192 (brief v9, 26 December 2026):
    --layout dev96       96 one-game cells: 24 goldfish seen, 24 goldfish unseen, 24 interactive seen, 24 interactive unseen
    --layout val192      the same four groups of 48; its unseen deals come from a seed registered as a validation, closed to all else
LAYOUT eval60 (methodology v8): the tournament after every fifth development round.
    --layout eval60      60 interactive one-game cells: each of the 15 sets of four of the six decks four times, every deck
                         once in every seat of its set, and every deck once right after each of the other three. Deals:
                         draws 0-59 of Random(R*100+90), R a seed registered for this tournament alone. These deals are held
                         out (commander_lab/held_out.py): every other layout and --replay-of refuse them until R is spent.
    --frozen BUILD       with eval60: the same deals, seats and cell names with that build (data/training/frozen-builds.json)
                         in all four seats.
    --odd new|old        with --frozen: mixed tables, one new pilot against three old ones, or one old against three new:
                         30 of the 60 deals, two of each set, every deck five times the odd one, in the seats as evenly as
                         can be. Both directions use the same 30 deals and the same odd seat.
LAYOUT duel96 (docs/architecture-review/ROUNDS.md): the new pilots against the old ones.
    --layout duel96      48 deals, half seen and half unseen, each played twice: 96 one-game cells. Goldfish: 24 deals, four per deck,
                         once in every seat, against three seats that do nothing: once the new pilot (-new), once the old one (-old).
                         Interactive: 24 deals, every deck four times in every seat, two seats new and two old, and again with new
                         and old exchanged (-a, -b). Seen deals are the previous round's unseen ones; unseen ones are draws 0-11
                         (goldfish) and 12-23 (interactive) of Random(R*100+35), refused if any checkout's runs/ holds them.
                         Refused unless commander_lab/agents is that of tag v11-round24-stop (but for opening.py) and, before a game,
                         unless the tree is as committed: play from a worktree of its own (--build-root). Every one of the 96 is
                         kept: a crash is a result with its reason (runs/<round>/lost/). Report: scripts/duel_report.py.
    --replay-of ROUND   replay ROUND's exact deals and seats (every game of its manifest, any layout) under the new
                         --round id; --seed/--number default to the source's.

Files: runs/<round>/cfg/<cell>.toml, runs/<round>/manifest.json (written before anything is launched),
runs/<round>/logs/<cell>.log; the sims' run folders are runs/<round>-<cell>/ (glob runs/<round>-*).

The cells are played by --max-games long-lived workers (commander_lab/pool.py), longest known deal first; each keeps its
server, spectator and bridges from cell to cell. --fresh-engines starts new ones for every cell, as rounds did before.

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
from collections import Counter
import itertools
import json
import os
import queue
import random
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "configs" / "cedh" / "pod-csi-v1.toml"
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import parity_layout  # noqa: E402
import wide_layout  # noqa: E402
from commander_lab.agents.frozen import frozen_build  # noqa: E402
from commander_lab.held_out import (TOURNAMENT_BASE, VALIDATION_BASE, HeldOut, draws, refuse, refuse_run, register, tournament_deals,
                                     validation_deals)  # noqa: E402

DECKS = {"BlueFarm": "decks/benchmark/cedh-pod-v1/bluefarm.txt", "Kinnan": "decks/benchmark/cedh-pod-v1/kinnan.txt",
         "RogThras": "decks/benchmark/cedh-pod-v1/rogthras.txt", "Sisay": "decks/benchmark/cedh-pod-v1/sisay.txt",
         "RogSi": "decks/benchmark/cedh-six-v1/rogsi.txt", "Hashaton": "decks/benchmark/cedh-six-v1/hashaton.txt"}
AGENT = {("ia", "BlueFarm"): "configs/agents/csi-001.toml", ("ia", "Kinnan"): "configs/agents/csi-001.toml",
         ("ia", "RogThras"): "configs/agents/csi-001-basic.toml", ("ia", "Sisay"): "configs/agents/csi-001-basic.toml",
         ("gf", "BlueFarm"): "configs/agents/csi-001-goldfish.toml", ("gf", "Kinnan"): "configs/agents/csi-001-goldfish.toml",
         ("gf", "RogThras"): "configs/agents/csi-001-basic-goldfish.toml",
         ("gf", "Sisay"): "configs/agents/csi-001-basic-goldfish.toml",
         # RogSi's lines are found by the card model (csi/turbo.py), Hashaton's by its own module without it
         ("ia", "RogSi"): "configs/agents/csi-001.toml", ("gf", "RogSi"): "configs/agents/csi-001-goldfish.toml",
         ("ia", "Hashaton"): "configs/agents/csi-001-basic.toml",
         ("gf", "Hashaton"): "configs/agents/csi-001-basic-goldfish.toml"}
BASE_ORDER = ["BlueFarm", "Kinnan", "RogThras", "Sisay"]   # = configs/cedh/pod-csi-v1.toml = runs/pod-r5-A.toml
PAIRINGS = [("BlueFarm", "Kinnan"), ("BlueFarm", "RogThras"), ("BlueFarm", "Sisay"),
            ("Kinnan", "RogThras"), ("Kinnan", "Sisay"), ("RogThras", "Sisay")]
SEEN_SINGLE_SEED = {"gf": 1716, "ia": 171701}
SEEN_DUP_BASE = {"gf": 180000, "ia": 180100}
MODES = ("gf", "ia")
DEAL_LAYOUTS = ("gf24", "mix24", "six24", "dev24", "dev48", "dev96", "val192", "eval60", "duel96", "swap96", "table96", "mono96", "twin48", "late", "focal", "parity", "wide", "replay")   # every game a chosen deal in a cell of its own
SEEDS = ("seen", "fresh")
EARLIER: list[Path] = []   # other checkouts' runs/ folders: a duel96 round looks there for earlier rounds and played deals
RUNS = ROOT / "runs"   # --runs-dir replaces it (dry runs into a scratch folder)
EVAL_EVERY = 5
SEEN_PER_GROUP = 3     # v4: games per group of the 24-game layout
MAX_SIMS = 6          # concurrent sims: port bases 200 apart keep the bridge (20000 + port % 1000 * 5) and the
                      # health (26000 + port % 1000 * 2) ranges of different sims apart (checked in commander_lab/engine.py)
MAX_WORKERS = 10       # pool workers: 100 ports apart (bridges 500 apart, health ports 200 apart)
POOL_PORT_STEP = 100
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


def check_seed(seed: int, layout: str) -> None:
    """A round's seed is registered, and for its own purpose: a tournament's never serves a development round."""
    rows = [r for r in register() if seed in r.seeds]
    if not rows:
        raise SystemExit(f"seed {seed} is not in docs/cedh/seeds.md; register it before any game")
    if {"tournament": "eval60", "validation": "val192"}.get(next((r.kind for r in rows if r.kind in ("tournament", "validation")), ""), "") != \
            (layout if layout in ("eval60", "val192") else ""):
        raise SystemExit(f"seed {seed} is registered for something else: {rows[0].use}")
    if layout == "eval60" and any(r.spent for r in rows):
        print(f"WARNING: tournament seed {seed} is spent; what it shows is not a measure of unseen deals.", file=sys.stderr)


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


def layout_of(size: int, eval_: bool, layout: str = "default") -> str:
    if layout in DEAL_LAYOUTS:
        return layout
    return "v4-eval48" if eval_ else ("v3-48" if size == 48 else "v4-24")


# ---------------------------------------------------------------- methodology v5: the 24-game goldfish layout

GF24_SEEN = 12
GF24_FRESH_BASE = 50      # unseen deals: Random(R*100 + 50); 1-30 are taken by the v3/v4 cells
ROUND_SEEDS = {n: 1717 + n for n in range(1, 9)}   # the registered seed of tr-r01..tr-r08 (docs/cedh/seeds.md)


def seat_rotation(seat_decks: list[str]) -> int:
    """k such that seat_decks == rot(BASE_ORDER, k)."""
    for k in range(len(BASE_ORDER)):
        if rot(BASE_ORDER, k) == list(seat_decks):
            return k
    raise ValueError(f"{seat_decks} is not a rotation of {BASE_ORDER}")


def round_number(round_id: str) -> tuple[str, int] | None:
    m = re.match(r"^(.*?)(\d+)$", round_id)
    return (m.group(1), int(m.group(2))) if m else None


def round_games(round_id: str) -> list[dict]:
    """The manifest games of an earlier round: its manifest if runs/ holds it, else regenerated (rounds 1-8)."""
    refuse_run(round_id, "train_round")
    mp = RUNS / round_id / "manifest.json"
    if mp.exists():
        return json.loads(mp.read_text(encoding="utf-8"))["games"]
    rn = round_number(round_id)
    if rn and rn[1] in ROUND_SEEDS:
        return manifest_games(cell_defs(ROUND_SEEDS[rn[1]], rn[1], size=48 if rn[1] < 8 else 24), round_id)
    raise SystemExit(f"no manifest for round {round_id} under {RUNS} and it is not a regenerable round (1-8)")


def default_seen_from(round_id: str, number: int) -> list[str]:
    rn = round_number(round_id)
    prefix = rn[0] if rn else round_id
    width = len(round_id) - len(prefix)
    return [f"{prefix}{n:0{width}d}" for n in range(number - 1, 0, -1)]


def deal_pool(round_ids: list[str], modes: tuple[str, ...] = ("gf",)) -> list[dict]:
    """Candidate seen deals, in preference order: per round (newest first as given) the goldfish single-pod games with
    one of each deck, a gf24/replay round's previously unseen deals before its seen ones; duplicates (same game seed)
    dropped. Each deal: {game_seed, seat_decks, origin}."""
    pool, seen_seeds = [], set()
    for rid in round_ids:
        games = [g for g in round_games(rid) if g["mode"] in modes and sorted(deck_of(x) for x in g["seats"]) == sorted(BASE_ORDER)]
        games = [g for g in games if g["table"] == "single"]
        games.sort(key=lambda g: g["seeds"] != "fresh")        # stable: unseen-in-that-round first
        for g in games:
            if g["game_seed"] in seen_seeds:
                continue
            seen_seeds.add(g["game_seed"])
            pool.append({"game_seed": g["game_seed"], "seat_decks": [deck_of(x) for x in g["seats"]],
                         "origin": {"round": rid, "cell": g["cell"], "game_index": g["game_index"]}})
    return pool


def seen_deals(pool: list[dict], count: int = GF24_SEEN) -> list[dict]:
    """The seen rule: walk the pool in order; take a deal if its seat rotation has been taken fewer than count/4 times.
    Keeps the deals as played (same seed, same seats) while balancing the seats."""
    cap = count // len(BASE_ORDER)
    taken, per_k = [], Counter()
    for d in pool:
        k = seat_rotation(d["seat_decks"])
        if per_k[k] < cap:
            per_k[k] += 1
            taken.append(dict(d, rotation=k))
        if len(taken) == count:
            return taken
    raise SystemExit(f"only {len(taken)} balanced seen deals in the pool ({dict(per_k)}); add earlier rounds with --seen-from")


def cell_defs_gf24(seed: int, number: int, seen: list[dict]) -> list[dict]:
    """24 one-game cells: the 12 seen deals, then 12 unseen deals from Random(seed*100+50). Cells alternate seen/unseen
    so a partial round is balanced; game_seed is forced on the sim."""
    rng = random.Random(seed * 100 + GF24_FRESH_BASE)
    fresh = []
    for i in range(GF24_SEEN):
        k = (i + number) % len(BASE_ORDER)
        fresh.append({"game_seed": rng.randrange(2**31), "seat_decks": rot(BASE_ORDER, k), "rotation": k,
                      "origin": {"seed": seed * 100 + GF24_FRESH_BASE, "draw": i}})
    out = []
    for i in range(GF24_SEEN):
        for kind, d in (("seen", seen[i]), ("fresh", fresh[i])):
            out.append(_deal_cell(f"gf24-{kind}-{i + 1:02d}", f"gf24-{kind}", "gf", kind, d["seat_decks"],
                                  list(d["seat_decks"]), d["game_seed"], d["origin"]))
    for c in out:
        check_names(c["seat_names"])
    return out


MIX_GROUP = 6
MIX_FRESH_BASE = 60       # unseen deals of both modes: Random(R*100 + 60)


def used_game_seeds(runs: Path, but: str, but_seed: int | None = None) -> set[int]:
    """Every game seed in a manifest under ``runs``, except the round's own and those of tournaments with ``but_seed``
    (the same deals with other pilots)."""
    out: set[int] = set()
    for p in runs.glob("*/manifest.json"):
        if p.parent.name == but or p.parent.name.startswith("human-"):      # reserved games stay closed
            continue
        try:
            man = json.loads(p.read_text(encoding="utf-8"))
            games = man.get("games") if (man.get("layout"), man.get("seed")) != ("eval60", but_seed) else None
        except (OSError, ValueError, AttributeError):
            continue
        out |= {g["game_seed"] for g in games or [] if isinstance(g, dict) and "game_seed" in g}
    return out


def balanced(pool: list[dict], want: Counter, taken: set[int]) -> list[dict]:
    """The first deals of the pool that fill ``want`` (seat rotation -> games); a deal in ``taken`` is not used again."""
    want, out = Counter(want), []
    for d in pool:
        k = seat_rotation(d["seat_decks"])
        if want[k] > 0 and d["game_seed"] not in taken:
            want[k] -= 1
            taken.add(d["game_seed"])
            out.append(dict(d, rotation=k))
    if +want:
        raise SystemExit(f"not enough seen deals: seat rotations still wanted {dict(+want)}; add earlier rounds with --seen-from")
    return out


def cell_defs_mix24(seed: int, number: int, pools: dict[str, list[dict]], used: set[int]) -> list[dict]:
    """24 one-game cells, the four groups in turn, so that a partial round is balanced. ``pools``: mode -> seen deals in order."""
    rng = random.Random(seed * 100 + MIX_FRESH_BASE)
    n = len(BASE_ORDER)
    fresh = {m: [{"game_seed": rng.randrange(2**31), "seat_decks": rot(BASE_ORDER, (i + number + 2 * j) % n),
                  "origin": {"seed": seed * 100 + MIX_FRESH_BASE, "draw": j * MIX_GROUP + i}} for i in range(MIX_GROUP)]
             for j, m in enumerate(MODES)}
    new = [d["game_seed"] for m in MODES for d in fresh[m]]
    if len(set(new)) != len(new) or set(new) & used:
        raise SystemExit(f"unseen deals already played: {sorted(set(new) & used)}; register another seed")
    taken: set[int] = set()
    seen = {}
    for m in MODES:
        have = Counter(seat_rotation(d["seat_decks"]) for d in fresh[m])
        seen[m] = balanced(pools[m], Counter({k: 2 * MIX_GROUP // n - have[k] for k in range(n)}), taken)
    out = []
    for i in range(MIX_GROUP):
        for m in MODES:
            for kind, d in (("seen", seen[m][i]), ("fresh", fresh[m][i])):
                out.append(_deal_cell(f"{m}-{kind}-{i + 1:02d}", f"{m}-{kind}", m, kind, d["seat_decks"],
                                      list(d["seat_decks"]), d["game_seed"], d["origin"]))
    for c in out:
        check_names(c["seat_names"])
    return out


# ---------------------------------------------------------------- six decks (docs/briefs/six-deck-training-v7.md)

SIX_DECKS = ["BlueFarm", "Kinnan", "RogThras", "Sisay", "RogSi", "Hashaton"]
SIX_FRESH_BASE = 70       # unseen deals of both modes: Random(R*100 + 70), 0-5 goldfish, 6-11 interactive
SIX_GROUPS = (("gf", "seen"), ("gf", "fresh"), ("ia", "seen"), ("ia", "fresh"))
SEEN_NEW_POD = "seen seed, new pod"


def six_candidates() -> list[tuple]:
    """Every way to lay out one group of six games: each deck four times, once in each seat. Game i seats
    [p[(i + o) % 6] for o in seats] for a circular order p of the six decks and four of its six offsets."""
    out, seen = [], set()
    for rest in itertools.permutations(SIX_DECKS[1:]):
        p = (SIX_DECKS[0], *rest)
        for offsets in itertools.combinations(range(6), 4):
            games = tuple(tuple(p[(i + o) % 6] for o in offsets) for i in range(6))
            key = frozenset(games)
            if key not in seen:
                seen.add(key)
                out.append(games)
    return out


def left_out(games) -> list[tuple]:
    """The pair of decks each game does without (a pod is four of the six)."""
    return [tuple(d for d in SIX_DECKS if d not in g) for g in games]


def six_groups(number: int, fixed: list[tuple], history: Counter, free: int) -> list[tuple]:
    """``free`` groups that even out how often two decks meet: in this round (with the ``fixed`` groups already chosen)
    first, then over the earlier rounds (``history``: games each pair sat out). Deterministic: coordinate descent over
    every candidate group in an order shuffled by the round number."""
    cands = six_candidates()
    random.Random(number).shuffle(cands)
    omit = [Counter(left_out(c)) for c in cands]
    pairs = list(itertools.combinations(SIX_DECKS, 2))
    base = Counter(p for g in fixed for p in left_out(g))
    was = [history[p] for p in pairs]
    chosen: list[int] = []

    def best(others: list[int]) -> int:
        now = [base[p] + sum(omit[i][p] for i in others) for p in pairs]

        def cost(i: int) -> tuple:
            vals = [a + omit[i][p] for a, p in zip(now, pairs)]
            return (sum(v * v for v in vals), sum((a + b) ** 2 for a, b in zip(was, vals)))
        return min(range(len(cands)), key=cost)

    for _ in range(free):
        chosen.append(best(chosen))
    for _ in range(3):
        for k in range(free):
            chosen[k] = best(chosen[:k] + chosen[k + 1:])
    return [cands[i] for i in chosen]


def cell_defs_six24(seed: int, number: int, previous: dict[str, list[dict]] | None, used: set[int],
                    old_deals: dict[str, list[dict]] | None = None, history: Counter | None = None) -> list[dict]:
    """24 one-game cells: goldfish/interactive x seen/unseen, six of each, every deck once in each seat of each group.

    ``previous``: mode -> the six unseen deals of the previous six24 round, played again as they were (seed and pod).
    Without one (the first six-deck round) ``old_deals``: mode -> earlier registered deals, whose game seeds are played
    with new pods and marked so."""
    rng = random.Random(seed * 100 + SIX_FRESH_BASE)
    seeds = [rng.randrange(2**31) for _ in range(2 * MIX_GROUP)]
    if len(set(seeds)) != len(seeds) or set(seeds) & used:
        raise SystemExit(f"unseen deals already played: {sorted(set(seeds) & used)}; register another seed")
    history = Counter(history or {})
    seen: dict[str, list[dict]] = {}
    if previous:
        for m in MODES:
            if len(previous[m]) != MIX_GROUP:
                raise SystemExit(f"the previous round has {len(previous[m])} unseen {m} deals, not {MIX_GROUP}")
            seen[m] = previous[m]
        fixed = [tuple(tuple(d["seat_decks"]) for d in seen[m]) for m in MODES]
        fresh_pods = dict(zip(MODES, six_groups(number, fixed, history, 2)))
    else:
        groups = six_groups(number, [], history, 4)
        fresh_pods = {m: groups[2 * j + 1] for j, m in enumerate(MODES)}
        taken: set[int] = set()
        for j, m in enumerate(MODES):
            deals = []
            for d in (old_deals or {}).get(m, ()):
                if len(deals) < MIX_GROUP and d["game_seed"] not in taken:
                    taken.add(d["game_seed"])
                    deals.append(d)
            if len(deals) < MIX_GROUP:
                raise SystemExit(f"only {len(deals)} earlier {m} game seeds; add earlier rounds with --seen-from")
            seen[m] = [{"game_seed": d["game_seed"], "seat_decks": list(pod),
                        "origin": dict(d["origin"], note=SEEN_NEW_POD)} for d, pod in zip(deals, groups[2 * j])]
    fresh = {m: [{"game_seed": seeds[j * MIX_GROUP + i], "seat_decks": list(fresh_pods[m][i]),
                  "origin": {"seed": seed * 100 + SIX_FRESH_BASE, "draw": j * MIX_GROUP + i}} for i in range(MIX_GROUP)]
             for j, m in enumerate(MODES)}
    out = []
    for i in range(MIX_GROUP):
        for m, kind in SIX_GROUPS:
            d = (seen if kind == "seen" else fresh)[m][i]
            out.append(_deal_cell(f"{m}-{kind}-{i + 1:02d}", f"{m}-{kind}", m, kind, list(d["seat_decks"]),
                                  list(d["seat_decks"]), d["game_seed"], d["origin"]))
    for c in out:
        check_names(c["seat_names"])
    return out


def six_earlier(round_ids: list[str]) -> tuple[dict[str, list[dict]] | None, Counter]:
    """(the unseen deals by mode of the newest six24 round among ``round_ids`` (newest first) or None, the games each
    pair of decks has sat out in all of them)."""
    previous, history = None, Counter()
    for rid in round_ids:
        mp = RUNS / rid / "manifest.json"
        man = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {}
        if man.get("layout") != "six24":
            continue
        history.update(p for g in man["games"] for p in left_out([[deck_of(x) for x in g["seats"]]]))
        if previous is None:
            previous = {m: [{"game_seed": g["game_seed"], "seat_decks": [deck_of(x) for x in g["seats"]],
                             "origin": {"round": rid, "cell": g["cell"], "game_index": g["game_index"]}}
                            for g in man["games"] if g["mode"] == m and g["seeds"] == "fresh"] for m in MODES}
    return previous, history


# ---------------------------------------------------------------- methodology v8: development rounds (METHOD.md)

DEV_FRESH_BASE = 80       # unseen deals of both modes: Random(R*100 + 80), 0-2 goldfish, 3-11 interactive
DEV_HALF = {"gf": 3, "ia": 9}       # seen deals of a mode, and as many unseen ones
DEV_PER_SEAT = {"gf": 1, "ia": 3}   # games of each deck in each seat, a mode, a round
DEV_OLDER = 24            # earlier deals looked at when the previous round has too few
SEEN_OLDER = "from an earlier round: the previous one has too few unseen deals of this mode"
SIX_PAIRS = list(itertools.combinations(SIX_DECKS, 2))


def seat_counts(pods: list) -> Counter:
    return Counter((d, s) for pod in pods for s, d in enumerate(pod))


def dev_seen(mode: str, previous: list[dict], older: list[dict]) -> list[dict]:
    """The seen half of a mode: the previous round's unseen deals. With too many of them (after a six24 round) the ones
    that spread decks and seats best, with too few the best spread ones of ``older`` (newest first) added and marked."""
    n = DEV_HALF[mode]
    base = previous if len(previous) < n else []
    pool = older[:DEV_OLDER] if base or not previous else previous
    if len(base) + len(pool) < n:
        raise SystemExit(f"only {len(base) + len(pool)} earlier six-deck {mode} deals, not {n}; add earlier rounds with --seen-from")
    half = DEV_PER_SEAT[mode] / 2

    def uneven(pick: tuple[int, ...]) -> tuple:
        got = seat_counts([d["seat_decks"] for d in base] + [pool[i]["seat_decks"] for i in pick])
        return sum((got[d, s] - half) ** 2 for d in SIX_DECKS for s in range(4)), pick
    pick = min(itertools.combinations(range(len(pool)), n - len(base)), key=uneven)
    added = [pool[i] for i in pick]
    if pool is not previous:
        added = [dict(d, origin=dict(d["origin"], note=SEEN_OLDER)) for d in added]
    return base + added


def pair_sets(sits_out: dict[str, int]) -> list[tuple]:
    """Every choice of pairs of decks (a game does without one pair) in which each deck sits out as often as given."""
    out: list[tuple] = []

    def go(k: int, left: dict[str, int], got: tuple) -> None:
        if not any(left.values()):
            out.append(got)
            return
        for j in range(k, len(SIX_PAIRS)):
            x, y = SIX_PAIRS[j]
            if left[x] > 0 and left[y] > 0:
                go(j, {**left, x: left[x] - 1, y: left[y] - 1}, (*got, SIX_PAIRS[j]))
    if min(sits_out.values()) >= 0:
        go(0, dict(sits_out), ())
    return out


def seat_pods(pods: list[tuple], want: Counter, rng: random.Random) -> list[tuple] | None:
    """Seat every pod so that deck d sits in seat s exactly want[d, s] times; None when that cannot be done."""
    left, out = Counter(want), []
    orders = [rng.sample(list(itertools.permutations(p)), 24) for p in pods]

    def go(i: int) -> bool:
        if i == len(pods):
            return True
        for o in orders[i]:
            if all(left[d, s] > 0 for s, d in enumerate(o)):
                for s, d in enumerate(o):
                    left[d, s] -= 1
                out.append(o)
                if go(i + 1):
                    return True
                out.pop()
                for s, d in enumerate(o):
                    left[d, s] += 1
        return False
    return out if go(0) else None


def dev_fresh_pods(number: int, seen: dict[str, list[tuple]], history: Counter) -> dict[str, list[tuple]]:
    """The pods of the unseen halves: they complete the seen ones to equal seats for every deck, and even out how often
    two decks meet, in the round first, then over the rounds, then in its interactive games (``history``: games each pair
    sat out, less the seen deals of this round; an unseen deal is played twice, now and in the next round). Every way to choose the pairs that sit out is compared; the round number breaks ties."""
    rng = random.Random(number)
    want, sets = {}, {}
    for m in MODES:
        got = seat_counts(seen[m])
        want[m] = Counter({(d, s): DEV_PER_SEAT[m] - got[d, s] for d in SIX_DECKS for s in range(4)})
        sets[m] = pair_sets({d: DEV_HALF[m] - sum(want[m][d, s] for s in range(4)) for d in SIX_DECKS}) \
            if min(want[m].values()) >= 0 else []
        rng.shuffle(sets[m])
    out_now = {m: Counter(left_out(seen[m])) for m in MODES}
    was = [history[p] - sum(out_now[m][p] for m in MODES) for p in SIX_PAIRS]
    vec = {m: [[out_now[m][p] + c[p] for p in SIX_PAIRS] for c in map(Counter, sets[m])] for m in MODES}
    ranked = []
    for i, g in enumerate(vec["gf"]):
        for j, a in enumerate(vec["ia"]):
            now = [x + y for x, y in zip(g, a)]
            ranked.append((sum(v * v for v in now), sum((h + 2 * v) ** 2 for h, v in zip(was, now)), sum(v * v for v in a), i, j))
    for *_, i, j in sorted(ranked):
        pods = {}
        for m, k in (("gf", i), ("ia", j)):
            games = [tuple(d for d in SIX_DECKS if d not in p) for p in sets[m][k]]
            rng2 = random.Random(number * 1000 + k)
            rng2.shuffle(games)
            pods[m] = seat_pods(games, want[m], rng2)
        if all(pods.values()):
            return pods
    raise SystemExit("no unseen pods complete these seen deals to equal seats; name other rounds with --seen-from")


def dev_earlier(round_ids: list[str]) -> tuple[str | None, dict[str, list[dict]], dict[str, list[dict]], Counter]:
    """(the newest six-deck round among ``round_ids`` (newest first), its unseen deals by mode, every other earlier
    six-deck deal by mode, newest first and each once, the games each pair of decks has sat out in all of them)."""
    newest, history = None, Counter()
    previous: dict[str, list[dict]] = {m: [] for m in MODES}
    older: dict[str, list[dict]] = {m: [] for m in MODES}
    known: set[int] = set()
    for rid in round_ids:
        mp = next((p for p in (d / rid / "manifest.json" for d in (RUNS, *EARLIER)) if p.exists()), RUNS / rid / "manifest.json")
        man = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {}
        if man.get("layout") not in ("six24", "dev24", "dev48", "dev96", "duel96"):
            continue
        first, newest = newest is None, newest or rid
        for g in sorted(man["games"], key=lambda g: g["seeds"] != "fresh"):
            seats = [deck_of(x) for x in g["seats"]]
            if g["game_seed"] in known and "pilots" in g:
                continue                                   # the same deal with the pilots exchanged
            history.update(left_out([seats]))
            if g["game_seed"] in known:
                continue
            known.add(g["game_seed"])
            (previous if first and g["seeds"] == "fresh" else older)[g["mode"]].append(
                {"game_seed": g["game_seed"], "seat_decks": seats,
                 "origin": {"round": rid, "cell": g["cell"], "game_index": g["game_index"]}, **({"focal": g["focal"]} if "focal" in g else {})})
    return newest, previous, older, history


def cell_defs_dev24(seed: int, number: int, previous: dict[str, list[dict]], older: dict[str, list[dict]],
                    history: Counter, used: set[int], block: int = 0) -> list[dict]:
    """24 one-game cells: 3 goldfish and 9 interactive deals seen before, and as many unseen. ``block`` 1: the second 24 of dev48."""
    rng, size = random.Random(seed * 100 + DEV_FRESH_BASE), sum(DEV_HALF.values())
    seeds = [rng.randrange(2**31) for _ in range(size * (block + 1))][size * block:]
    if len(set(seeds)) != len(seeds) or set(seeds) & used:
        raise SystemExit(f"unseen deals already played: {sorted(set(seeds) & used)}; register another seed")
    seen = {m: dev_seen(m, previous[m], older[m]) for m in MODES}
    pods = dev_fresh_pods(number, {m: [tuple(d["seat_decks"]) for d in seen[m]] for m in MODES}, history)
    draws = {"gf": range(0, DEV_HALF["gf"]), "ia": range(DEV_HALF["gf"], len(seeds))}
    fresh = {m: [{"game_seed": seeds[k], "seat_decks": list(pod), "origin": {"seed": seed * 100 + DEV_FRESH_BASE, "draw": size * block + k}}
                 for k, pod in zip(draws[m], pods[m])] for m in MODES}
    out = []
    for i in range(DEV_HALF["ia"]):                       # one goldfish pair, then three interactive pairs, and so on
        for m, j in ((("gf", i // 3),) if i % 3 == 0 else ()) + (("ia", i),):
            for kind, deals in (("seen", seen), ("fresh", fresh)):
                d = deals[m][j]
                out.append(_deal_cell(f"{m}-{kind}-{DEV_HALF[m] * block + j + 1:02d}", f"{m}-{kind}", m, kind, list(d["seat_decks"]),
                                      list(d["seat_decks"]), d["game_seed"], d["origin"]))
    for c in out:
        check_names(c["seat_names"])
    if len({c["game_seed"] for c in out}) != len(out):
        raise SystemExit("a deal would be played twice in this round")
    return out


def cell_defs_dev48(seed: int, number: int, previous: dict[str, list[dict]], older: dict[str, list[dict]],
                    history: Counter, used: set[int]) -> list[dict]:
    """48 cells: two dev24 blocks. Each takes its half of the previous round's unseen deals; one with none takes older deals."""
    out: list[dict] = []
    history, used = Counter(history), set(used)
    for block in (0, 1):
        taken = {c["game_seed"] for c in out}
        mine = {m: previous[m][DEV_HALF[m] * block:DEV_HALF[m] * (block + 1)] for m in MODES}
        rest = {m: [d for d in older[m] if d["game_seed"] not in taken] for m in MODES}
        cells = cell_defs_dev24(seed, number, mine, rest, history, used, block)
        out += cells
        history.update(left_out([c["seat_decks"] for c in cells if c["seeds"] == "fresh"]))
        used |= {c["game_seed"] for c in cells if c["seeds"] == "fresh"}
    if len({c["game_seed"] for c in out}) != len(out):
        raise SystemExit("a deal would be played twice in this round")
    return out


# ---------------------------------------------------------------- brief v9: 96 games in four equal groups, and 192 to validate

EVEN_FRESH_BASE = 45      # unseen deals: Random(R*100 + 45), goldfish first; a validation's are Random(R*100 + 95) (held_out.py)
EVEN_EACH = {"dev96": 24, "val192": 48}      # games of each group: goldfish or interactive, seen or unseen


def even_seen(previous: list[dict], older: list[dict], n: int) -> list[dict]:
    """``n`` earlier deals: the previous round's unseen ones first, then those of ``older`` that spread decks and seats best."""
    if len(previous) + len(older) < n:
        raise SystemExit(f"only {len(previous) + len(older)} earlier six-deck deals of a mode, not {n}; add earlier rounds with --seen-from")
    base, pool = (list(previous), older) if len(previous) <= n else ([], previous)
    each, got, chosen = n / 6, seat_counts([d["seat_decks"] for d in base]), []

    def cost(i: int, sign: int = 1) -> float:
        return sum((got[d, s] + sign - each) ** 2 - (got[d, s] - each) ** 2 for s, d in enumerate(pool[i]["seat_decks"]))

    def turn(i: int, sign: int) -> None:
        for s, d in enumerate(pool[i]["seat_decks"]):
            got[d, s] += sign
    while len(base) + len(chosen) < n:
        i = min((i for i in range(len(pool)) if i not in chosen), key=lambda i: (cost(i), i))
        chosen.append(i)
        turn(i, 1)
    for _ in range(200):                                  # one deal for another while that spreads them better
        best = None
        for i in chosen:
            less = cost(i, -1)
            turn(i, -1)
            for j in range(len(pool)):
                if j not in chosen and (c := less + cost(j)) < -1e-9 and (best is None or (c, i, j) < best):
                    best = (c, i, j)
            turn(i, 1)
        if best is None:
            break
        _, i, j = best
        chosen[chosen.index(i)] = j
        turn(i, -1)
        turn(j, 1)
    added = [pool[i] for i in sorted(chosen)]
    return base + ([dict(d, origin=dict(d["origin"], note=SEEN_OLDER)) for d in added] if pool is not previous else added)


def even_pairs(sits_out: dict[str, int], was: Counter) -> list[tuple]:
    """The pairs of decks that sit out, each deck as often as given, no pair much oftener than another (``was``: how often before)."""
    left, pairs = dict(sits_out), []
    while any(left.values()):
        a = max(SIX_DECKS, key=lambda d: (left[d], -SIX_DECKS.index(d)))
        b = min((d for d in SIX_DECKS if d != a and left[d] > 0), key=lambda d: (-left[d], was[tuple(sorted((a, d), key=SIX_DECKS.index))], SIX_DECKS.index(d)), default=None)
        if b is None:
            raise SystemExit("no set of pods completes these seen deals; name other rounds with --seen-from")
        pairs.append(tuple(sorted((a, b), key=SIX_DECKS.index)))
        left[a] -= 1
        left[b] -= 1
    n = Counter(pairs)

    def cost(c: Counter) -> int:
        return sum(4 * (was[p] + c[p]) ** 2 + c[p] ** 2 for p in SIX_PAIRS)
    better = True
    while better:
        better = False
        for p, q in itertools.product(SIX_PAIRS, SIX_PAIRS):
            for x, y in (((p[0], q[0]), (p[1], q[1])), ((p[0], q[1]), (p[1], q[0]))):
                if x[0] == x[1] or y[0] == y[1]:
                    continue
                m = Counter(n)
                m.subtract([p, q])
                m.update(tuple(sorted(z, key=SIX_DECKS.index)) for z in (x, y))
                if min(m.values()) >= 0 and cost(m) < cost(n):
                    n, better = m, True
    return sorted(n.elements(), key=SIX_PAIRS.index)


def even_seats(pods: list[tuple], want: Counter, rng: random.Random) -> list[list[str]]:
    """Seat every pod so that deck d sits in seat s exactly want[d, s] times: one seat after another by matching, tried again in another order."""
    for _ in range(400):
        seats: list[list[str]] = [[] for _ in pods]
        rest = [rng.sample(p, 4) for p in pods]
        for s in range(4):
            has: dict[str, list[int]] = {d: [] for d in SIX_DECKS}

            def place(g: int, tried: set) -> bool:
                for d in rest[g]:
                    if d in tried or not want[d, s]:
                        continue
                    tried.add(d)
                    if len(has[d]) < want[d, s]:
                        has[d].append(g)
                        return True
                    for k, h in enumerate(has[d]):
                        if place(h, tried):
                            has[d][k] = g
                            return True
                return False
            if not all(place(g, set()) for g in rng.sample(range(len(pods)), len(pods))):
                break
            for d, gs in has.items():
                for g in gs:
                    seats[g].append(d)
                    rest[g].remove(d)
        else:
            return seats
    raise SystemExit("no seating completes these seen deals to equal seats; name other rounds with --seen-from")


def cell_defs_even(layout: str, seed: int, number: int, previous: dict[str, list[dict]], older: dict[str, list[dict]],
                   history: Counter, used: set[int]) -> list[dict]:
    """Four groups of EVEN_EACH games. In each mode every deck sits equally often in every seat; the seen deals keep their pods."""
    n, rng = EVEN_EACH[layout], random.Random(number)
    seeds = validation_deals(seed) if layout == "val192" else draws(seed * 100 + EVEN_FRESH_BASE, 2 * n)
    if len(set(seeds)) != len(seeds) or set(seeds) & used:
        raise SystemExit(f"unseen deals already played: {sorted(set(seeds) & used)}; register another seed")
    base = seed * 100 + (VALIDATION_BASE if layout == "val192" else EVEN_FRESH_BASE)
    history, deals = Counter(history), {}
    for k, m in enumerate(MODES):
        seen = even_seen(previous[m], older[m], n)
        got = seat_counts([d["seat_decks"] for d in seen])
        want = Counter({(d, s): n // 3 - got[d, s] for d in SIX_DECKS for s in range(4)})
        if min(want.values()) < 0:
            raise SystemExit(f"the seen {m} deals are too uneven to be completed; name other rounds with --seen-from")
        pairs = even_pairs({d: n - sum(want[d, s] for s in range(4)) for d in SIX_DECKS}, history)
        rng.shuffle(pairs)
        pods = even_seats([tuple(d for d in SIX_DECKS if d not in p) for p in pairs], want, rng)
        history.update(pairs)
        deals[m, "seen"] = seen
        deals[m, "fresh"] = [{"game_seed": seeds[n * k + i], "seat_decks": pod, "origin": {"seed": base, "draw": n * k + i}} for i, pod in enumerate(pods)]
    out = [_deal_cell(f"{m}-{kind}-{i + 1:02d}", f"{m}-{kind}", m, kind, list(d["seat_decks"]), list(d["seat_decks"]), d["game_seed"], d["origin"])
           for i in range(n) for kind in SEEDS for m in MODES for d in (deals[m, kind][i],)]
    for c in out:
        check_names(c["seat_names"])
    if len({c["game_seed"] for c in out}) != len(out):
        raise SystemExit("a deal would be played twice in this round")
    return out


# ---------------------------------------------------------------- new pilots against old ones (docs/architecture-review/ROUNDS.md)

DUEL_FRESH_BASE = 35
OLD_PILOTS = "v11-round24-stop"
OLD_MAY_DIFFER = {"commander_lab/agents/opening.py"}      # the runner's hand switch, no pilot
NEW_PILOT = "configs/agents/pilot-v11.toml"
# How a pooled round runs XMage (docs/performance/REGISTER.md, P-07 to P-11): the class folder beside the checkouts, the [perf] switches, games at once.
# "classic" is what rounds used until 1 January 2027, kept as reference and fallback: three JVMs for each game, as the classes of that day.
ENGINES = {"fast": ("CommanderAILab-engine-classes/eng30", "reuse_seats=true,one_process=true", 10),
           "classic": ("CommanderAILab-engine-classes/eng26", "", 4)}
DUEL_CLASSES, _, DUEL_GAMES = ENGINES["fast"]
FREE_GB = 10.0                                             # no game is started with less left on the disk (a round takes about 8)
SPLITS = ((0, 1), (0, 2), (0, 3))                          # the seats that are new in the first game of an interactive deal, in turn


def focused(deals: list[dict], rng: random.Random) -> list[dict]:
    """Twelve of these goldfish deals with the deck that plays (``focal``, its seat): each deck twice, in two seats, each seat three times.
    The deals of an earlier duel96 round keep theirs."""
    if deals and all("focal" in d for d in deals):
        return deals
    for _ in range(4000):
        decks, seats, places, out = Counter(), Counter(), set(), []
        for d in rng.sample(deals, len(deals)):
            open_ = [s for s, x in enumerate(d["seat_decks"]) if decks[x] < 2 and seats[s] < 3 and (x, s) not in places]
            if open_ and len(out) < 12:
                s = min(open_, key=lambda s: (decks[d["seat_decks"][s]], seats[s], s))
                decks[d["seat_decks"][s]] += 1
                seats[s] += 1
                places.add((d["seat_decks"][s], s))
                out.append(dict(d, focal=s))
        if len(out) == 12:
            return out
    raise SystemExit("no twelve of the seen goldfish deals give every deck two seats; name other rounds with --seen-from")


def cell_defs_duel96(seed: int, number: int, previous: dict[str, list[dict]], older: dict[str, list[dict]], history: Counter,
                     used: set[int]) -> list[dict]:
    """The 96 cells: 48 deals, each in two cells with the same ``deal``. ``pilots`` says who sits where: new, old or inert."""
    rng, base = random.Random(number), seed * 100 + DUEL_FRESH_BASE
    seeds = draws(base, 24)
    if len(set(seeds)) != 24 or set(seeds) & used:
        raise SystemExit(f"unseen deals already played: {sorted(set(seeds) & used)}; register another seed")
    fresh = [{"game_seed": g, "origin": {"seed": base, "draw": i}} for i, g in enumerate(seeds)]
    gf = focused(previous["gf"], rng)
    left = [(d, s) for d in SIX_DECKS for s in range(4) if (d, s) not in {(x["seat_decks"][x["focal"]], x["focal"]) for x in gf}]
    if len(gf) != 12 or len(left) != 12:
        raise SystemExit(f"{len(gf)} seen goldfish deals leave {len(left)} places for the 12 unseen ones; name other rounds with --seen-from")
    beside: Counter = Counter()                            # how often each deck looks on in the unseen deals
    new_gf = []
    for (deck, s), d in zip(left, fresh[:12]):
        others = sorted((x for x in SIX_DECKS if x != deck), key=lambda x: (beside[x], rng.random()))[:3]
        beside.update(others)
        pod = rng.sample(others, 3)
        new_gf.append(dict(d, seat_decks=[*pod[:s], deck, *pod[s:]], focal=s))
    seen = even_seen(previous["ia"], older["ia"], 12)
    got = seat_counts([d["seat_decks"] for d in seen])
    want = Counter({(d, s): 4 - got[d, s] for d in SIX_DECKS for s in range(4)})
    if min(want.values()) < 0:
        raise SystemExit("the seen interactive deals are too uneven to be completed; name other rounds with --seen-from")
    pairs = even_pairs({d: 12 - sum(want[d, s] for s in range(4)) for d in SIX_DECKS}, history)
    rng.shuffle(pairs)
    pods = even_seats([tuple(d for d in SIX_DECKS if d not in p) for p in pairs], want, rng)
    new_ia = [dict(d, seat_decks=pod) for d, pod in zip(fresh[12:], pods)]
    out = []
    for i in range(12):
        for m, kind, d in (("gf", "seen", gf[i]), ("ia", "seen", seen[i]), ("gf", "fresh", new_gf[i]), ("ia", "fresh", new_ia[i])):
            name, two = f"{m}-{kind}-{i + 1:02d}", SPLITS[(i + (kind == "fresh")) % 3]
            for tag in ("new", "old") if m == "gf" else ("a", "b"):
                pilots = [tag if s == d["focal"] else "inert" for s in range(4)] if m == "gf" else \
                    ["new" if (s in two) == (tag == "a") else "old" for s in range(4)]
                cell = _deal_cell(f"{name}-{tag}", f"{m}-{kind}", m, kind, list(d["seat_decks"]), list(d["seat_decks"]), d["game_seed"], d["origin"])
                out.append(cell | {"deal": name, "pilots": pilots} | ({"focal": d["focal"]} if m == "gf" else {}))
    if len({c["game_seed"] for c in out}) != 48:
        raise SystemExit("a deal would serve twice in this round")
    return out


SWAP_AT = 3                                                # own turn of a seat as which the second pilot takes over
SWAP_FROM = "tr-r25"


def cell_defs_swap96(seed: int, used: set[int]) -> list[dict]:
    """The swap test (docs/architecture-review/SWAP.md): at each table two seats are opened by an old pilot and finished by a new one, the
    other two the other way about, and again with the pairs exchanged. The 24 interactive deals of round A, and the same 24 pods on unseen deals."""
    found = next(d / SWAP_FROM / "manifest.json" for d in (RUNS, *EARLIER) if (d / SWAP_FROM / "manifest.json").exists())
    known = [c for c in json.loads(found.read_text(encoding="utf-8"))["cells"] if c["mode"] == "ia"]
    seeds = draws(seed * 100 + DUEL_FRESH_BASE, 24)
    if len(set(seeds)) != 24 or set(seeds) & used:
        raise SystemExit(f"unseen deals already played: {sorted(set(seeds) & used)}; register another seed")
    of = dict(zip(sorted({c["deal"] for c in known}), seeds))
    out = []
    for kind in ("seen", "fresh"):
        for c in known:
            name = f"ia-{kind}-{1 + sorted(of).index(c['deal']):02d}"
            pilots = [{"new": "old>new", "old": "new>old"}[p] for p in c["pilots"]]
            game = c["game_seed"] if kind == "seen" else of[c["deal"]]
            origin = {"seen": c["deal"]} if kind == "seen" else {"seed": seed * 100 + DUEL_FRESH_BASE, "draw": sorted(of).index(c["deal"])}
            cell = _deal_cell(f"{name}-{c['id'][-1]}", f"ia-{kind}", "ia", kind, list(c["seat_names"]), list(c["seat_names"]), game, origin)
            out.append(cell | {"deal": name, "pilots": pilots})
    return out


def cell_defs_table96(seed: int, used: set[int]) -> list[dict]:
    """New against old pilots on 48 unseen interactive deals, each played twice with the pairs exchanged (gate G3 of
    docs/architecture-review/v12/PREMORTEM.md): every deck sits eight times in every seat."""
    base = seed * 100 + DUEL_FRESH_BASE
    seeds, rng = draws(base, 48), random.Random(base)
    if len(set(seeds)) != 48 or set(seeds) & used:
        raise SystemExit(f"unseen deals already played: {sorted(set(seeds) & used)}; register another seed")
    pairs = even_pairs({d: 16 for d in SIX_DECKS}, Counter())
    rng.shuffle(pairs)
    pods = even_seats([tuple(d for d in SIX_DECKS if d not in p) for p in pairs], Counter({(d, s): 8 for d in SIX_DECKS for s in range(4)}), rng)
    out = []
    for i, (game, pod) in enumerate(zip(seeds, pods)):
        for tag in ("a", "b"):
            pilots = ["new" if (s in SPLITS[i % 3]) == (tag == "a") else "old" for s in range(4)]
            cell = _deal_cell(f"ia-fresh-{i + 1:02d}-{tag}", "ia-fresh", "ia", "fresh", list(pod), list(pod), game, {"seed": base, "draw": i})
            out.append(cell | {"deal": f"ia-fresh-{i + 1:02d}", "pilots": pilots})
    return out


FOCAL_BLOCKS = 6                                           # three were asked for (162 games); the others are played only as far as there is time
FOCAL_TABLES = ("old", "new", "mix")
FOCAL_BEFORE, FOCAL_AFTER = "v11-a", "v11-c"               # the new pilot before and after the repairs of 30 December
FOCAL_VERSIONS = {"A": ("old", None), "B": ("new", FOCAL_BEFORE), "C": ("new", FOCAL_AFTER)}
FOCAL_LATER = {"D": ("new", "d-4"), "E": ("new", "d-5"), "F": ("new", "d-6"), "G": ("new", "d-7"), "W": ("new", "d-7w"), "J": ("new", "d-8"), "K": ("new", "d-8x"), "L": ("new", "d-9"), "M": ("new", "d-10"), "N": ("new", "d-11"), "P": ("new", "d-11h"), "Q": ("new", "d-12"), "R": ("new", "d-12h"), "S": ("new", "d-13"), "H": ("new", "d-5h")}                        # generations of the continuous programme, asked for with --versions


def cell_defs_focal(seed: int, used: set[int], versions: str = "ABC") -> list[dict]:
    """One seat in three versions (docs/architecture-review/THREE-WAY.md): each unseen deal is played three times, and only the pilot of
    the ``focal`` seat differs. A block has every deck once at each kind of table: the three others old, new (the frozen build from before
    the repairs), or mixed. Played block by block, so that what is finished when time runs out is as even as it can be."""
    base = seed * 100 + DUEL_FRESH_BASE
    seeds, rng = draws(base, 18 * FOCAL_BLOCKS), random.Random(base)
    if len(set(seeds)) != len(seeds) or set(seeds) & used:
        raise SystemExit(f"unseen deals already played: {sorted(set(seeds) & used)}; register another seed")
    met: Counter = Counter()                               # how often two decks have met, the focal one first
    seen: Counter = Counter()                              # how often a deck has been one of the others
    out = []
    for block in range(FOCAL_BLOCKS):
        plan = [(d, t) for d in range(6) for t in range(3)]
        rng.shuffle(plan)
        for k, (d, t) in enumerate(plan):
            n, deck, table = 18 * block + k, SIX_DECKS[d], FOCAL_TABLES[t]
            others = sorted((x for x in SIX_DECKS if x != deck), key=lambda x: (met[deck, x], seen[x], rng.random()))[:3]
            met.update((deck, x) for x in others)
            seen.update(others)
            seat, pod = (d + t + 3 * block) % 4, rng.sample(others, 3)
            decks = [*pod[:seat], deck, *pod[seat:]]
            olds = {"old": 3, "new": 0, "mix": 1 + (d + block) % 2}[table]
            kinds = rng.sample(["old"] * olds + ["new"] * (3 - olds), 3)
            name, turn = f"b{block + 1}-{n + 1:02d}-{deck}-{table}", n % len(versions)
            order = versions[turn:] + versions[:turn]
            for v in order:
                kind, build = (FOCAL_VERSIONS | FOCAL_LATER)[v]
                pilots = [*kinds[:seat], kind, *kinds[seat:]]
                builds = [build if s == seat else FOCAL_BEFORE if x == "new" else None for s, x in enumerate(pilots)]
                cell = _deal_cell(f"{name}-{v}", f"block{block + 1}", "ia", "fresh", list(decks), list(decks), seeds[n], {"seed": base, "draw": n})
                out.append(cell | {"deal": name, "pilots": pilots, "seat_builds": builds, "focal": seat, "version": v, "tables": table})
    return out


def cell_defs_twin48(source: str) -> list[dict]:
    """The unseen deals of the swap test ``source`` with the pilots that opened them, each playing on to the end: round A has the same for the
    known deals. Such a game and its swap game run alike up to the handover (docs/architecture-review/v12/scripts/same_start.py)."""
    found = next((d / source / "manifest.json" for d in (RUNS, *EARLIER) if (d / source / "manifest.json").exists()), None)
    if found is None:
        raise SystemExit(f"no manifest of {source}")
    cells = [c for c in json.loads(found.read_text(encoding="utf-8"))["cells"] if c["seeds"] == "fresh"]
    return [_deal_cell(c["id"], c["group"], "ia", "fresh", list(c["seat_names"]), list(c["seat_names"]), c["game_seed"],
                       {"same as": f"{source} {c['id']}"}) | {"deal": c["deal"], "pilots": [p.split(">")[0] for p in c["pilots"]]} for c in cells]


def cell_defs_late(sources: str) -> list[dict]:
    """Every game that a seat won on its own turn W with one kind of pilot, played again with that ONE seat handed to the other kind: as W begins
    (-w0), and as its own turn one and two before that begins (-w1, -w2). All else stays as it was, so the game runs alike up to there, and what is not won from there
    is the doing of that pilot. The game ends one round after the turn that won."""
    out = []
    for back in (0, 1, 2):
        for source in sources.split(","):
            found = next(d for d in (RUNS, *EARLIER) if (d / source / "manifest.json").exists())
            for c in json.loads((found / source / "manifest.json").read_text(encoding="utf-8"))["cells"]:
                if c["mode"] != "ia":
                    continue
                played = [p for p in sorted((found / f"{source}-{c['id']}").glob("20*/game.json")) if json.loads(p.read_text(encoding="utf-8")).get("status") == "completed"]
                game = json.loads(played[-1].read_text(encoding="utf-8")) if played else {}
                if game.get("winner_seat") is None:
                    continue
                seat = int(game["winner_seat"])
                name, turns, row = c["seat_names"][seat], [], None
                for line in (played[-1].parent / "decisions" / f"seat{seat}.jsonl").open(encoding="utf-8"):
                    row = json.loads(line)
                    if row["active_player"] == name and row["turn"] not in turns:
                        turns.append(row["turn"])
                if row is None or row["active_player"] != name or len(turns) <= back:
                    continue                                        # won on another's turn: no turn of its own to hand over
                was, at = c["pilots"][seat], len(turns) - back
                pilots = [f"{was}>{'old' if was == 'new' else 'new'}@{at}" if s == seat else p for s, p in enumerate(c["pilots"])]
                cell = _deal_cell(f"{source[3:]}-{c['id']}-w{back}", f"w{back}", "ia", c["seeds"], list(c["seat_names"]), list(c["seat_names"]), c["game_seed"],
                                  {"same as": f"{source} {c['id']}"})
                out.append(cell | {"deal": c["deal"], "pilots": pilots, "focal": seat, "max_turns": int(game["turns"]) + 4})
    return out


def with_rest(cells: list[dict], build: str) -> list[dict]:
    """The handed over seat alone has today's new pilot; the other new ones at the table are those of ``build``, so that the game runs up to
    the handover as it did in the source round."""
    return [dict(c, seat_builds=[build if p == "new" else None for p in c["pilots"]]) for c in cells]


def cell_defs_mono96(source: str) -> list[dict]:
    """The deals of the swap test ``source`` once with four new pilots and once with four old ones (-new, -old): at such a table there is
    nothing to exchange, a second game would be the same one."""
    found = next((d / source / "manifest.json" for d in (RUNS, *EARLIER) if (d / source / "manifest.json").exists()), None)
    if found is None:
        raise SystemExit(f"no manifest of {source}")
    cells = [c for c in json.loads(found.read_text(encoding="utf-8"))["cells"] if c["id"].endswith("-a")]
    return [_deal_cell(f"{c['deal']}-{kind}", c["group"], "ia", c["seeds"], list(c["seat_names"]), list(c["seat_names"]), c["game_seed"],
                       {"same as": f"{source} {c['deal']}"}) | {"deal": c["deal"], "pilots": [kind] * 4} for c in cells for kind in ("new", "old")]


def old_pilots_differ() -> list[str]:
    """Files of the old pilots that are not those of the tag, committed or not. Empty: they are exactly the tag's."""
    def git(*a: str) -> list[str]:
        r = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"cannot compare the old pilots with {OLD_PILOTS}: {r.stderr.strip()}")
        return r.stdout.splitlines()
    agents = "commander_lab/agents"
    own = sorted({c for c in AGENT.values()})
    return sorted({*git("diff", "--name-only", OLD_PILOTS, "--", agents, *own), *git("ls-files", "-o", "--exclude-standard", "--", agents)} - OLD_MAY_DIFFER)


def use_engine(name: str) -> None:
    """Every worker of this run gets the classes and the switches of this engine. Switches given in COMMANDER_LAB_PERF are added and win."""
    global DUEL_CLASSES, DUEL_GAMES
    DUEL_CLASSES, switches, DUEL_GAMES = ENGINES[name]
    given = os.environ.get("COMMANDER_LAB_PERF", "")
    named = {x.split("=")[0].strip() for x in given.split(",")}
    perf = ",".join([*(x for x in switches.split(",") if x and x.split("=")[0] not in named), *([given] if given else [])])
    if perf:
        os.environ["COMMANDER_LAB_PERF"] = perf
    if name == "fast":             # the one process is a class of this folder
        os.environ.setdefault("COMMANDER_LAB_PATCH_CLASSES", str(Path(__file__).resolve().parents[2] / DUEL_CLASSES))


def ready_for_duel(earlier: dict | None) -> None:
    """Before any game: the same code for all 96, the engine classes and the draws of round 24."""
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "commander_lab", "configs", "decks", "data"], cwd=ROOT, capture_output=True, text=True).stdout
    if dirty.strip():
        raise SystemExit("the tree is not as committed, so the games would not be those of one build; play from a worktree of its own "
                         f"(--build-root):\n{dirty}")
    head = build_stamp()["head"]
    begun = (earlier or {}).get("played_by")
    if begun and subprocess.run(["git", "diff", "--quiet", begun, head, "--", "commander_lab", "configs", "decks", "data"], cwd=ROOT).returncode:
        raise SystemExit(f"this round was begun by {begun[:8]}, and the pilots have changed since: go on with that commit, or name a new --round")
    classes = Path(os.environ.setdefault("COMMANDER_LAB_PATCH_CLASSES", str(Path(__file__).resolve().parents[2] / DUEL_CLASSES)))
    if not classes.is_dir() or classes.name != Path(DUEL_CLASSES).name:
        raise SystemExit(f"COMMANDER_LAB_PATCH_CLASSES must be the engine classes {DUEL_CLASSES}, not {classes}")
    if os.environ.setdefault("COMMANDER_LAB_CHOICE", "explore") != "explore":
        raise SystemExit("COMMANDER_LAB_CHOICE must be explore, as in round 24")


def disk_full() -> str:
    """Why no further game may start, or nothing."""
    free = shutil.disk_usage(RUNS).free / 1e9
    return f"STOPPED: only {free:.1f} GB free on the disk of {RUNS}, and {FREE_GB:.0f} are kept. Make room, then give the same command again" if free < FREE_GB else ""


def lost_file(round_id: str, cell_id: str) -> Path:
    return RUNS / round_id / "lost" / f"{cell_id}.json"


def wait_for_person() -> None:
    """Nothing starts while a person plays."""
    from interface_test import owner_is_playing
    while (who := owner_is_playing()) is not None:
        stamp(f"a person plays; waiting: {who[:80]}")
        time.sleep(60)


# ---------------------------------------------------------------- methodology v8: the tournament (METHOD.md)

EVAL_SETS = list(itertools.combinations(SIX_DECKS, 4))
EVAL_SEATINGS = ((0, 1, 3, 2), (1, 2, 0, 3), (2, 3, 1, 0), (3, 0, 2, 1))   # each once in each seat, each once right after each other


def eval_cell_id(i: int) -> str:
    return f"ia-eval-{i // 4 + 1:02d}{'abcd'[i % 4]}"


def cell_defs_eval60(seed: int) -> list[dict]:
    """The tournament's 60 cells: set 01a, 02a, ... 15a, 01b, ..., so that a part of it is balanced too."""
    seeds = tournament_deals(seed)
    if len(set(seeds)) != len(seeds):
        raise SystemExit(f"seed {seed} gives the same deal twice; register another seed")
    rng = random.Random(seed)
    out = []
    for i, decks in enumerate(EVAL_SETS):
        order = rng.sample(decks, 4)
        for j, seating in enumerate(EVAL_SEATINGS):
            pod = [order[k] for k in seating]
            out.append(_deal_cell(eval_cell_id(4 * i + j), "ia-eval", "ia", "fresh", pod, list(pod), seeds[4 * i + j],
                                  {"seed": seed * 100 + TOURNAMENT_BASE, "draw": 4 * i + j}))
    out.sort(key=lambda c: c["id"][-1])
    for c in out:
        check_names(c["seat_names"])
    return out


def odd_seats(cells: list[dict]) -> dict[str, int]:
    """The mixed tables: cell id -> the seat of the odd pilot, for two of each set's four games. Every deck is the odd one
    five times, never twice in one set; its seats and the seats in all are as even as they come. Deterministic."""
    by_set: dict[tuple, list[dict]] = {}
    for c in sorted(cells, key=lambda c: c["id"]):
        by_set.setdefault(tuple(sorted(c["seat_decks"])), []).append(c)
    rng = random.Random(60)
    best = None
    for _ in range(400):
        decks, where, seats, pick = Counter(), Counter(), Counter(), {}
        for key in rng.sample(sorted(by_set), len(by_set)):
            opts = [((a["id"], i), (b["id"], j)) for a, b in itertools.combinations(by_set[key], 2) for i in range(4) for j in range(4)
                    if a["seat_decks"][i] != b["seat_decks"][j]]
            rng.shuffle(opts)
            of = {c["id"]: c["seat_decks"] for c in by_set[key]}

            def cost(o) -> tuple:
                return (sum(decks[of[c][s]] for c, s in o), sum(where[of[c][s], s] for c, s in o), sum(seats[s] for _, s in o))
            for c, s in min(opts, key=cost):
                pick[c] = s
                decks[of[c][s]] += 1
                where[of[c][s], s] += 1
                seats[s] += 1
        score = (sum(v * v for v in decks.values()), sum(v * v for v in where.values()), sum(v * v for v in seats.values()))
        if best is None or score < best[0]:
            best = (score, pick)
        if score == (6 * 5**2, 18 + 6 * 2**2, 2 * 7**2 + 2 * 8**2):          # 30 games cannot be spread more evenly
            break
    return best[1]


def with_builds(cells: list[dict], build: str, odd: str | None) -> list[dict]:
    """The tournament's cells with the frozen ``build`` in all seats, or at mixed tables (``odd``: the lone pilot is the
    "new" or the "old" one). ``seat_builds`` says who sits where: None is this work tree's pilot."""
    if odd is None:
        return [dict(c, seat_builds=[build] * 4) for c in cells]
    lone = odd_seats(cells)
    a, b = (None, build) if odd == "new" else (build, None)
    return [dict(c, seat_builds=[a if s == lone[c["id"]] else b for s in range(4)], odd_seat=lone[c["id"]]) for c in cells if c["id"] in lone]


def _deal_cell(cid: str, group: str, mode: str, seeds: str, decks: list[str], names: list[str], game_seed: int,
               origin: dict) -> dict:
    comp = "+".join(BASE_ORDER) if sorted(decks) == sorted(BASE_ORDER) else "+".join(decks)
    return {"id": cid, "group": group, "mode": mode, "seeds": seeds, "table": "single", "composition": comp,
            "pairing": None, "games": 1, "run_seed": game_seed, "game_seed": game_seed, "rotate_seats": False,
            "seat_decks": decks, "seat_names": names, "origin": origin}


def parity_sources() -> list[str]:
    """The six-deck training rounds on this machine, newest first."""
    return sorted({p.parent.name for d in (RUNS, *EARLIER) for p in d.glob("tr-r*/manifest.json") if re.fullmatch(r"tr-r\d+", p.parent.name)}, key=lambda x: -int(x[4:]))


def declared_again(source: str | None, seed: int, layout: str = "wide") -> set[int]:
    """wide, parity: the deals of an earlier round that a new one says it plays again (games spoiled by the harness, or another version on them)."""
    if not source:
        return set()
    m = json.loads((RUNS / source / "manifest.json").read_text(encoding="utf-8"))
    if (m.get("layout"), m.get("seed")) != (layout, seed):
        raise SystemExit(f"{source} is a round of layout {m.get('layout')}, seed {m.get('seed')}: its deals are not those of seed {seed}")
    return {g["game_seed"] for g in m["games"]}


def cell_defs_replay(source_id: str) -> list[dict]:
    """One 1-game cell per game of the source round: its exact game seed and seating."""
    out = []
    for g in round_games(source_id):
        names = list(g["seats"])
        out.append(_deal_cell(f"rp-{g['cell']}-g{g['game_index'] + 1}", f"rp-{g['group']}", g["mode"], g["seeds"],
                              [deck_of(n) for n in names], names, g["game_seed"],
                              {"round": source_id, "cell": g["cell"], "game_index": g["game_index"]}))
    for c in out:
        check_names(c["seat_names"])
    return out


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
    if "pilots" in cell:
        kind = {"inert": lambda d: 'type = "inert"\n', "general": lambda d: f'type = "generalist"\nagent_config = "{AGENT["ia", d]}"\n', "new": lambda d: f'type = "competitive"\nagent_config = "{NEW_PILOT}"\n',
                "old": lambda d: f'type = "competitive"\nagent_config = "{AGENT[cell["mode"], d]}"\n'}
        relay = lambda first, then: lambda d: kind[first](d) + f'relay = "{NEW_PILOT if then == "new" else AGENT[cell["mode"], d]}"\nrelay_at = {SWAP_AT}\n'  # noqa: E731
        kind |= {"old>new": relay("old", "new"), "new>old": relay("new", "old")}
        late = lambda p: lambda d: relay(*p.split("@")[0].split(">"))(d).replace(f"relay_at = {SWAP_AT}", f"relay_at = {int(p.split('@')[1])}")  # noqa: E731
        kind |= {p: late(p) for p in cell["pilots"] if "@" in p}
        if "max_turns" in cell:
            lines = [re.sub(r"^max_turns\s*=\s*\d+", f"max_turns = {cell['max_turns']}", ln) for ln in lines]
        seats = [f'[[seats]]\nname = "{n}"\ndeck = "{DECKS[d]}"\n{kind[p](d)}' + (f'build = "{b}"\n' if b else "")
                 for n, d, p, b in zip(cell["seat_names"], cell["seat_decks"], cell["pilots"], cell.get("seat_builds") or [None] * 4)]
        return "\n".join(lines).rstrip() + "\n\n" + "\n".join(seats)
    seats = [f'[[seats]]\nname = "{n}"\ntype = "competitive"\ndeck = "{DECKS[d]}"\n'
             f'agent_config = "{AGENT[(cell["mode"], d)]}"\n' + (f'build = "{b}"\n' if b else "")
             for n, d, b in zip(cell["seat_names"], cell["seat_decks"], cell.get("seat_builds") or [None] * 4)]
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
        if "game_seed" in c:                                      # a chosen deal (gf24, replay): one forced game seed
            seeds = [c["game_seed"]]
        class _S:                                                 # seating_for only reorders
            def __init__(self, name): self.name = name
        for idx in range(c["games"]):
            seats = [s.name for s in seating_for([_S(n) for n in c["seat_names"]], idx, c["rotate_seats"])]
            games.append({"cell": c["id"], "group": c["group"], "mode": c["mode"], "seeds": c["seeds"],
                          "table": c["table"], "composition": c["composition"], "pairing": c["pairing"],
                          "run_seed": c["run_seed"], "game_index": idx, "game_seed": seeds[idx], "seats": seats,
                          "run_id": f"{round_id}-{c['id']}", **{k: c[k] for k in ("origin", "seat_builds", "odd_seat", "deal", "pilots", "focal", "max_turns", "version", "tables") if k in c}})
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
    for d in sorted(run_dir.glob("20[0-9][0-9]*-g*")):
        try:
            g = json.loads((d / "game.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if g.get("finished_at"):
            out.append(g)
    return out


def cell_done(round_id: str, cell: dict) -> bool:
    d = RUNS / f"{round_id}-{cell['id']}"
    if "pilots" in cell and lost_file(round_id, cell["id"]).exists():
        return True                                        # a result as well: --force plays it again
    return d.exists() and len([g for g in finished_games(d) if g.get("status") != "interrupted"]) >= cell["games"]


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
                if "game_seed" in c:
                    env["COMMANDER_LAB_GAME_SEEDS"] = str(c["game_seed"])
                else:
                    env.pop("COMMANDER_LAB_GAME_SEEDS", None)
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


def sim_env(port_base: int) -> dict[str, str]:
    """The environment of a sim: its own ports, and exact replays (see run_cells for the reasons)."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("COMMANDER_LAB_SHARD", "COMMANDER_LAB_GAMES", "COMMANDER_LAB_GAME_SEEDS")}
    env["COMMANDER_LAB_PORT_BASE"] = str(port_base)
    env.setdefault("PYTHONHASHSEED", "0")
    env.setdefault("COMMANDER_LAB_DETERMINISTIC", "1")
    return env


def expected_s(cell: dict) -> float | None:
    """How long this deal took in the round it comes from (None for a new deal)."""
    o = cell.get("origin") or {}
    if "round" not in o:
        return None
    for d in sorted((RUNS / f"{o['round']}-{o['cell']}").glob(f"20*-g{o['game_index'] + 1:02d}-*")):
        try:
            return float(json.loads((d / "game.json").read_text(encoding="utf-8"))["perf"]["active_s"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def longest_first(cells: list[dict]) -> list[dict]:
    """Launch order: the deals that took longest first, so a round does not end waiting for one long game alone. A deal
    without a record counts as the median of the known ones. The order changes nothing in the games."""
    est = {c["id"]: expected_s(c) for c in cells}
    known = sorted(v for v in est.values() if v is not None)
    mid = known[len(known) // 2] if known else 0.0
    return sorted(cells, key=lambda c: -(c["games"] * (est[c["id"]] if est[c["id"]] is not None else mid)))


class PoolWorker:
    """One commander_lab.pool process and the job it is playing."""

    def __init__(self, idx: int, port_base: int, round_dir: Path, answers: "queue.Queue"):
        self.idx = idx
        self.job: dict | None = None
        self.t0 = 0.0
        self.err = open(round_dir / "logs" / f"worker-{idx}.log", "a", encoding="utf-8")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "commander_lab.pool", "--dir", str(round_dir / "workers" / f"w{idx}")], cwd=ROOT,
            env=sim_env(port_base + POOL_PORT_STEP * idx), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err,
            text=True, encoding="utf-8")
        threading.Thread(target=self._read, args=(answers,), daemon=True).start()

    def _read(self, answers: "queue.Queue") -> None:
        for line in self.proc.stdout:
            answers.put((self, json.loads(line)))
        answers.put((self, None))                          # the process ended

    def give(self, cell: dict, job: dict) -> None:
        self.job, self.t0 = cell, time.time()
        self.proc.stdin.write(json.dumps(job) + "\n")
        self.proc.stdin.flush()

    def finish(self) -> None:
        """No more jobs: the worker stops its engine processes and exits."""
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(60)
        except subprocess.TimeoutExpired:
            kill_tree(self.proc.pid)
        self.err.close()


# What the process of a frozen seat commits at its peak, measured offline (scripts/frozen_check.py; in a game: agents.json, peak_mb):
# 55 to 250 MB; RogSi's search keeps more, 150 to 352 MB in r18 and above 1.2 GB in r16 (that run was stopped, its peak is not known)
FROZEN_GB = {("r16", "RogSi"): 1.5}
FROZEN_GB_OTHER = {"RogSi": 0.4}


def frozen_gb(cell: dict) -> float:
    """What the old pilots of a cell need beside its engine."""
    return sum(FROZEN_GB.get((b, d), FROZEN_GB_OTHER.get(d, 0.2))
               for d, b in zip(cell.get("seat_decks") or [], cell.get("seat_builds") or []) if b)


def fitting_workers(want: int, extra_gb: float, commit: tuple[float, float] | None = None) -> int:
    """pool.workers_that_fit, with ``extra_gb`` more for each worker (the processes of old pilots)."""
    from commander_lab.pool import commit_gb, workers_that_fit

    commit = commit or commit_gb()
    if not extra_gb or commit is None:
        return workers_that_fit(want, commit)
    for n in range(want, 1, -1):
        if workers_that_fit(n, (commit[0] + n * extra_gb, commit[1])) >= n:
            return n
    return 1


YOUNG_S = 300.0           # a worker this young has not committed its memory yet: all of it is counted as still to come


def room_for_one_more(young: int, extra_gb: float) -> bool:
    """Whether the machine can promise memory to one more worker now, with what ``young`` running ones will still take."""
    from commander_lab.pool import RESERVE_GB, commit_gb, worker_gb

    commit = commit_gb()
    return commit is None or commit[1] - commit[0] - RESERVE_GB >= (young + 1) * (worker_gb() + extra_gb)


def run_pool(round_id: str, cells: list[dict], max_games: int, port_base: int, round_dir: Path) -> None:
    """The round's cells on `max_games` long-lived workers (commander_lab/pool.py), each reusing its engine processes. With
    too little memory for that many it begins with fewer, looks again after every game and adds one when there is room."""
    (round_dir / "logs").mkdir(exist_ok=True)
    pending = list(cells) if any("version" in c for c in cells) else longest_first(cells)      # matched games one after the other
    tries: dict[str, int] = {}
    answers: queue.Queue = queue.Queue()
    workers: list[PoolWorker] = []
    stopped: list[str] = []
    born: dict[int, float] = {}                            # worker number -> when its processes were started
    extra_gb = max((frozen_gb(c) for c in cells), default=0.0)

    def start(idx: int) -> PoolWorker:
        born[idx] = time.monotonic()
        workers.append(PoolWorker(idx, port_base, round_dir, answers))
        return workers[-1]

    def next_job(w: PoolWorker) -> bool:
        if not pending:
            return False
        if "pilots" in pending[0]:
            wait_for_person()
            if why := disk_full() or ("STOPPED: asked to by the file 'stop' in the round's folder" if (round_dir / "stop").exists() else ""):
                stopped.append(why)
                stamp(why)
                pending.clear()                            # the games that run are played to their end
                return False
        c = dict(pending.pop(0), concurrency=1)
        lost_file(round_id, c["id"]).unlink(missing_ok=True)
        set_aside(round_dir, RUNS / f"{round_id}-{c['id']}")
        cfg = round_dir / "cfg" / f"{c['id']}.toml"
        cfg.write_text(config_text(c), encoding="utf-8")
        w.give(c, {"config": str(cfg), "games": c["games"], "seed": c["run_seed"], "run_id": f"{round_id}-{c['id']}",
                   "log": str(round_dir / "logs" / f"{c['id']}.log"),
                   **({"game_seeds": [c["game_seed"]]} if "game_seed" in c else {})})
        stamp(f"START {c['id']}: {c['games']} game(s), seed {c['run_seed']}, worker {w.idx}")
        return True

    try:
        want = min(max_games, MAX_WORKERS, len(pending))
        fit = fitting_workers(want, extra_gb)
        if fit < want:
            stamp(f"memory: {fit} workers fit, not {want} (commander_lab/pool.py, workers_that_fit)")
        for i in range(fit):
            next_job(start(i))
        while any(w.job for w in workers):
            w, res = answers.get()
            if w not in workers:
                continue                                   # a retired worker's process has ended, as it should
            c, w.job = w.job, None
            if res is not None and c is not None:
                done = len(finished_games(RUNS / f"{round_id}-{c['id']}"))
                stamp(f"END   {c['id']}: {done}/{c['games']} games finished, {(time.time() - w.t0) / 60:.1f} min"
                      + ("" if res["ok"] else f" ({res['error']})"))
            if c is not None and (res is None or not res["ok"]):
                tries[c["id"]] = tries.get(c["id"], 0) + 1
                if "pilots" in c:                          # a crash is a result: it is kept, and no second try hides it
                    tries[c["id"]] = 2
                    why = "the worker's process ended" if res is None else str(res["error"])
                    lost_file(round_id, c["id"]).parent.mkdir(exist_ok=True)
                    lost_file(round_id, c["id"]).write_text(json.dumps({"cell": c["id"], "reason": why, "minutes": round((time.time() - w.t0) / 60, 1),
                                                                        "time": time.strftime("%Y-%m-%dT%H:%M:%S")}), encoding="utf-8")
                stamp(f"LOST  {c['id']}: worker {w.idx} {'ended' if res is None else 'could not play it'}"
                      + ("; playing it again" if tries[c["id"]] < 2 else "; given up"))
                if tries[c["id"]] < 2:
                    pending.insert(0, c)
            if res is None or (res is not None and not res["ok"]):
                w.finish()
                workers.remove(w)
                if pending:
                    w = start(w.idx)
                else:
                    continue
            if not next_job(w):
                threading.Thread(target=w.finish).start()  # frees its memory and cores for the games still running
                workers.remove(w)
            young = sum(time.monotonic() - born[x.idx] < YOUNG_S for x in workers)
            if pending and len(workers) < min(max_games, MAX_WORKERS) and room_for_one_more(young, extra_gb):
                new = start(next(i for i in range(MAX_WORKERS) if i not in {x.idx for x in workers}))
                stamp(f"memory: room for one more now, worker {new.idx} added: {len(workers)} games at once")
                next_job(new)
    except KeyboardInterrupt:
        for w in workers:
            stamp(f"interrupted: stopping worker {w.idx} (pid {w.proc.pid}, started by this script)")
            kill_tree(w.proc.pid)
        raise
    if stopped:
        raise SystemExit(stopped[0])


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
    ap.add_argument("--seed", type=int, help="the round's registered seed R (required unless --replay-of)")
    ap.add_argument("--number", type=int, help="round number N, 1 for the first round (required unless --replay-of)")
    ap.add_argument("--layout", choices=("default", "gf24", "mix24", "six24", "dev24", "dev48", "dev96", "val192", "eval60", "duel96", "swap96", "table96", "mono96", "twin48", "late", "focal", "parity", "wide"), default="default",
                    help="default = by --size/--eval; gf24 = 24 goldfish single-pod games, 12 seen + 12 unseen (v5); mix24 = 6 of each: "
                         "goldfish/interactive x seen/unseen (v6); six24 = the same four groups over the six decks (v7); dev24 = 6 goldfish + 18 interactive over the six decks, half seen (v8); eval60 = the tournament; duel96 = new pilots against old ones on 48 deals, each played twice")
    ap.add_argument("--passes", type=int, default=1, help="wide: how often every deck is the focal one")
    ap.add_argument("--pool", choices=("box", "all"), default="box", help="wide: the Battle Box alone, or the generic decks in the focal seat against all")
    ap.add_argument("--versions", default="ABC", help="wide and focal: which versions of the focal pilot play each deal")
    ap.add_argument("--earlier", type=Path, action="append", help="duel96: a runs/ folder with earlier rounds (default: those of all CommanderAILab* checkouts beside this one)")
    ap.add_argument("--seen-from", help="gf24: comma-separated round ids to pick seen deals from, newest first; wide: the round whose deals are played again")
    ap.add_argument("--frozen", metavar="BUILD", help="eval60: this frozen build in all four seats (data/training/frozen-builds.json)")
    ap.add_argument("--odd", choices=("new", "old"), help="with --frozen: 30 mixed tables with one new pilot, or one old one")
    ap.add_argument("--replay-of", help="replay this round's exact deals and seats under the new --round id")
    ap.add_argument("--max-games", type=int, default=4, help="games in progress at once (a single cell uses min(this, 4))")
    ap.add_argument("--only", help="comma-separated cell ids (or group names such as gf-seen-dup) to run")
    ap.add_argument("--manifest-only", action="store_true", help="write the configs and manifest, launch nothing")
    ap.add_argument("--fresh-engines", action="store_true",
                    help="start a new process, server, spectator and bridges for every cell (the way before the pool)")
    ap.add_argument("--port-base", type=int, default=23000, help="first COMMANDER_LAB_PORT_BASE; sims use +200 each")
    ap.add_argument("--force", action="store_true", help="play the selected cells again even if finished")
    ap.add_argument("--size", type=int, choices=(24, 48), default=24,
                    help="24 = v4 layout (default); 48 = the original v3 layout (rounds 1-7)")
    ap.add_argument("--eval", dest="eval_", action="store_true",
                    help="the 48-game unseen-only evaluation (every fifth round); ignores --size")
    ap.add_argument("--rest", metavar="BUILD", help="late: the new pilots that are not handed a seat are those of this frozen build")
    ap.add_argument("--build-root", type=Path,
                    help="run the round's sims, configs and runs/ in this checkout (e.g. a worktree detached at a tag) "
                         "instead of the one holding this script; the layout code stays this script's (accept_gate.py)")
    ap.add_argument("--runs-dir", type=Path, help="with --manifest-only: write configs and manifest here instead of runs/")
    ap.add_argument("--again", help="parity: the round whose unseen deals this one plays again, with other versions")
    ap.add_argument("--engine", choices=tuple(ENGINES), default="fast", help="how XMage runs: one kept process a worker, or the way before it")
    a = ap.parse_args()
    use_engine("classic" if a.fresh_engines else a.engine)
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
    if a.replay_of:
        if a.layout != "default" or a.eval_ or a.seen_from:
            raise SystemExit("--replay-of replays an existing round as is: no --layout, --eval or --seen-from")
        try:
            refuse_run(a.replay_of, "--replay-of")
        except HeldOut as exc:
            raise SystemExit(str(exc)) from None
        src = RUNS / a.replay_of / "manifest.json"
        sm = json.loads(src.read_text(encoding="utf-8")) if src.exists() else None
        rn = round_number(a.replay_of)
        a.seed = a.seed if a.seed is not None else (sm["seed"] if sm else ROUND_SEEDS.get(rn[1] if rn else 0))
        a.number = a.number if a.number is not None else (sm["number"] if sm else (rn[1] if rn else None))
    if a.seed is None or a.number is None:
        raise SystemExit("--seed and --number are required (except with --replay-of)")
    layout = layout_of(a.size, a.eval_, "replay" if a.replay_of else a.layout)
    if layout in DEAL_LAYOUTS and a.eval_:
        raise SystemExit(f"--layout {layout} and --eval are separate layouts")
    if layout in DEAL_LAYOUTS:
        pass                                     # no evaluation-round nag: the v5 rounds are goldfish training rounds
    elif is_eval_round(a.number) and not a.eval_:
        print(f"WARNING: round {a.number} is an evaluation round (every {EVAL_EVERY}th): the 48-game unseen-only "
              f"evaluation is --eval; this one plays layout {layout}.", file=sys.stderr)
    if (a.frozen and layout != "eval60") or (a.odd and not a.frozen):
        raise SystemExit("--frozen belongs to --layout eval60, and --odd to --frozen")
    if a.rest and layout != "late":
        raise SystemExit("--rest belongs to --layout late")
    if layout in ("dev24", "dev48", "dev96", "val192", "eval60", "duel96", "swap96", "table96", "mono96", "twin48", "late", "focal", "parity", "wide"):
        check_seed(a.seed, layout)
    if a.eval_ and not is_eval_round(a.number):
        print(f"note: round {a.number} is not a fifth round; --eval used anyway.", file=sys.stderr)
    seen_meta = None
    if a.replay_of:
        try:
            cells = cell_defs_replay(a.replay_of)
        except HeldOut as exc:
            raise SystemExit(str(exc)) from None
    elif layout == "gf24":
        src_ids = [x.strip() for x in a.seen_from.split(",") if x.strip()] if a.seen_from else default_seen_from(a.round, a.number)
        chosen = seen_deals(deal_pool(src_ids))
        cells = cell_defs_gf24(a.seed, a.number, chosen)
        seen_meta = {"seen_from": src_ids, "fresh_seed": a.seed * 100 + GF24_FRESH_BASE,
                     "seen_rule": "walk the pool (rounds newest first; per round goldfish single-pod games, that round's unseen "
                                  "deals first; same game seed once); take a deal while its seat rotation has been taken < 3 times"}
    elif layout == "mix24":
        src_ids = [x.strip() for x in a.seen_from.split(",") if x.strip()] if a.seen_from else default_seen_from(a.round, a.number)
        src_ids = [r for r in src_ids if a.seen_from or (RUNS / r / "manifest.json").exists()]
        gf = deal_pool(src_ids)
        cells = cell_defs_mix24(a.seed, a.number, {"gf": gf, "ia": deal_pool(src_ids, ("ia",)) + gf},
                                used_game_seeds(RUNS, a.round))
        seen_meta = {"seen_from": src_ids, "fresh_seed": a.seed * 100 + MIX_FRESH_BASE,
                     "seen_rule": "rounds newest first, that round's unseen deals first; interactive: earlier interactive deals, "
                                  "then goldfish ones; the seat rotations the unseen deals of that mode leave open"}
    elif layout == "six24":
        src_ids = [x.strip() for x in a.seen_from.split(",") if x.strip()] if a.seen_from else default_seen_from(a.round, a.number)
        src_ids = [r for r in src_ids if a.seen_from or (RUNS / r / "manifest.json").exists()]
        previous, history = six_earlier(src_ids)
        old = None
        if previous is None:        # the first six-deck round: earlier four-deck game seeds, new pods
            gf = deal_pool(src_ids)
            old = {"gf": gf, "ia": deal_pool(src_ids, ("ia",)) + gf}
        cells = cell_defs_six24(a.seed, a.number, previous, used_game_seeds(RUNS, a.round), old, history)
        seen_meta = {"seen_from": src_ids, "fresh_seed": a.seed * 100 + SIX_FRESH_BASE,
                     "seen_rule": "the previous six24 round's unseen deals with their own pods" if previous
                                  else f"earlier game seeds with new pods ({SEEN_NEW_POD})"}
    elif layout in ("dev24", "dev48", "dev96", "val192"):
        src_ids = [x.strip() for x in a.seen_from.split(",") if x.strip()] if a.seen_from else default_seen_from(a.round, a.number)
        newest, previous, older, history = dev_earlier(src_ids)
        rn = round_number(newest or "")
        if not a.seen_from and (rn is None or rn[1] != a.number - 1):
            raise SystemExit(f"the seen deals come from round {a.number - 1}, but the newest six-deck manifest is {newest}'s")
        try:
            refuse((d["game_seed"] for pool in (previous, older) for m in MODES for d in pool[m]), f"round {a.round}, seen deals")
        except HeldOut as exc:
            raise SystemExit(str(exc)) from None
        if layout in EVEN_EACH:
            cells = cell_defs_even(layout, a.seed, a.number, previous, older, history, used_game_seeds(RUNS, a.round))
        else:
            cells = (cell_defs_dev48 if layout == "dev48" else cell_defs_dev24)(a.seed, a.number, previous, older, history, used_game_seeds(RUNS, a.round))
        seen_meta = {"seen_from": src_ids, "fresh_seed": a.seed * 100 + {"dev96": EVEN_FRESH_BASE, "val192": VALIDATION_BASE}.get(layout, DEV_FRESH_BASE),
                     "seen_rule": f"the unseen deals of {newest} with their own pods; where it has too few of a mode, the "
                                  "best spread deals of earlier six-deck rounds, marked in the origin"}
    elif layout == "duel96":
        if not re.fullmatch(r"tr-r\d+", a.round):
            raise SystemExit("a duel96 round is called tr-r and a number: the laws find its records by that name")
        if changed := old_pilots_differ():
            raise SystemExit(f"the old pilots are not those of {OLD_PILOTS}; nothing is played:\n  " + "\n  ".join(changed))
        if a.max_games > DUEL_GAMES:
            raise SystemExit(f"a duel96 round plays at most {DUEL_GAMES} games at once")
        if a.fresh_engines:
            raise SystemExit("a duel96 round is played by the pool of workers, not with --fresh-engines")
        EARLIER[:] = a.earlier or sorted(p for p in Path(__file__).resolve().parents[2].glob("CommanderAILab*/runs") if p != RUNS)
        src_ids = [x.strip() for x in a.seen_from.split(",") if x.strip()] if a.seen_from else default_seen_from(a.round, a.number)
        newest, previous, older, history = dev_earlier(src_ids)
        rn = round_number(newest or "")
        if not a.seen_from and (rn is None or rn[1] != a.number - 1):
            raise SystemExit(f"the seen deals come from round {a.number - 1}, but the newest six-deck manifest is {newest}'s")
        cells = cell_defs_duel96(a.seed, a.number, previous, older, history, set().union(*(used_game_seeds(d, a.round) for d in (RUNS, *EARLIER))))
        seen_meta = {"seen_from": [newest], "fresh_seed": a.seed * 100 + DUEL_FRESH_BASE, "old_pilots": OLD_PILOTS,
                     "seen_rule": f"twelve unseen deals of each mode from {newest}, chosen for equal seats"}
    elif layout in ("swap96", "table96", "mono96", "twin48", "late", "focal", "parity", "wide"):
        if changed := old_pilots_differ():
            raise SystemExit("the old pilots have changed:\n  " + "\n  ".join(changed))
        if a.max_games > DUEL_GAMES or a.fresh_engines:
            raise SystemExit(f"a {layout} round is played by the pool of workers, at most {DUEL_GAMES} games at once")
        EARLIER[:] = a.earlier or sorted(p for p in Path(__file__).resolve().parents[2].glob("CommanderAILab*/runs") if p != RUNS)
        if layout == "swap96":
            cells = cell_defs_swap96(a.seed, set().union(*(used_game_seeds(d, a.round) for d in (RUNS, *EARLIER))))
            seen_meta = {"seen_from": [SWAP_FROM], "fresh_seed": a.seed * 100 + DUEL_FRESH_BASE, "old_pilots": OLD_PILOTS, "swap_at": SWAP_AT}
        elif layout == "focal":
            cells = cell_defs_focal(a.seed, set().union(*(used_game_seeds(d, a.round) for d in (RUNS, *EARLIER))), a.versions)
            seen_meta = {"seen_from": [], "fresh_seed": a.seed * 100 + DUEL_FRESH_BASE, "old_pilots": OLD_PILOTS,
                         "versions": {v: {"pilot": k, "build": frozen_build(b) if b else OLD_PILOTS} for v, (k, b) in (FOCAL_VERSIONS | FOCAL_LATER).items() if v in a.versions}}
        elif layout == "parity":
            unseen = a.number == 2                         # 1: development (half of the deals seen before); 2: validation, all unseen
            ids = [] if unseen else [x.strip() for x in a.seen_from.split(",") if x.strip()] if a.seen_from else parity_sources()
            _, previous, older, _ = dev_earlier(ids)
            used = set().union(*(used_game_seeds(d, a.round) for d in (RUNS, *EARLIER))) - declared_again(a.again, a.seed, "parity")
            cells = parity_layout.cells(a.seed, list(SIX_DECKS), {m: previous[m] + older[m] for m in MODES}, used, a.versions, FOCAL_VERSIONS | FOCAL_LATER, draws, _deal_cell, unseen)
            seen_meta = {"seen_from": ids, "fresh_seed": a.seed * 100 + parity_layout.BASE, "old_pilots": OLD_PILOTS,
                         "versions": {v: {"pilot": k, "build": frozen_build(b) if b else OLD_PILOTS} for v, (k, b) in (FOCAL_VERSIONS | FOCAL_LATER).items() if v in a.versions}}
        elif layout == "wide":
            for name, d in wide_layout.pool(ROOT, a.pool).items():
                DECKS[name] = d["file"]
                AGENT["ia", name] = AGENT["ia", wide_layout.SIX[d["id"]]] if d["id"] in wide_layout.SIX else wide_layout.GENERAL[a.pool]
            again = declared_again(a.seen_from, a.seed)
            cells = wide_layout.cells(ROOT, a.seed, a.passes, a.versions, set().union(*(used_game_seeds(d, a.round) for d in (RUNS, *EARLIER))) - again, _deal_cell, a.pool)
            seen_meta = {"seen_from": [a.seen_from] if a.seen_from else [], "fresh_seed": a.seed * 100 + wide_layout.WIDE_BASE, "old_pilots": OLD_PILOTS, "passes": a.passes,
                         "versions": {v: {"build": frozen_build(b) if (b := wide_layout.BUILDS.get(v, v)) else OLD_PILOTS} for v in a.versions}}
        elif layout == "table96":
            cells = cell_defs_table96(a.seed, set().union(*(used_game_seeds(d, a.round) for d in (RUNS, *EARLIER))))
            seen_meta = {"seen_from": [], "fresh_seed": a.seed * 100 + DUEL_FRESH_BASE, "old_pilots": OLD_PILOTS}
        else:
            source = a.seen_from or "tr-s01"
            cells = {"twin48": cell_defs_twin48, "late": cell_defs_late}.get(layout, cell_defs_mono96)(source)
            seen_meta = {"seen_from": [source], "old_pilots": OLD_PILOTS} | ({"rest": a.rest} if a.rest else {})
            cells = with_rest(cells, a.rest) if a.rest else cells
    elif layout == "eval60":
        cells = cell_defs_eval60(a.seed)
        played = {c["game_seed"] for c in cells} & used_game_seeds(RUNS, a.round, but_seed=a.seed)
        if played:
            raise SystemExit(f"tournament deals already played in another round: {sorted(played)}")
        if a.frozen:
            cells = with_builds(cells, a.frozen, a.odd)
        seen_meta = {"fresh_seed": a.seed * 100 + TOURNAMENT_BASE, "frozen": a.frozen, "odd": a.odd}
    else:
        cells = cell_defs(a.seed, a.number, a.size, a.eval_)
    if layout != "eval60":
        try:
            refuse((g["game_seed"] for g in manifest_games(cells, a.round) if layout != "val192" or g["seeds"] == "seen"), f"round {a.round}")
        except HeldOut as exc:
            raise SystemExit(str(exc)) from None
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
    if old and (old.get("frozen"), old.get("odd")) != (a.frozen, a.odd):
        raise SystemExit(f"{mpath} is for frozen build {old.get('frozen')}, odd {old.get('odd')}; use a new --round")
    now = build_stamp()
    builds = (old or {}).get("builds") or []
    if not builds or builds[-1]["head"] != now["head"] or builds[-1]["dirty"] != now["dirty"]:
        builds.append(now)
    extra = {}
    if layout != "v3-48":        # rounds 1-7 manifests keep their original keys
        extra = {"layout": layout, "size": len(games), "eval": a.eval_, "eval_round": is_eval_round(a.number)}
        if layout in DEAL_LAYOUTS:
            extra["size"] = len(games)
            extra["eval_round"] = False
        if layout == "gf24":
            extra.update(seen_meta)
            extra["seat_balance"] = {d: dict(Counter(g["seats"].index(d) for g in games)) for d in BASE_ORDER}
        if layout == "mix24":
            extra.update(seen_meta)
            extra["seat_balance"] = {m: {d: dict(Counter(g["seats"].index(d) for g in games if g["mode"] == m))
                                         for d in BASE_ORDER} for m in MODES}
        if layout == "six24":
            extra.update(seen_meta)
            extra["seat_balance"] = {f"{m}-{k}": {d: dict(Counter(g["seats"].index(d) for g in games
                                                  if (g["mode"], g["seeds"]) == (m, k) and d in g["seats"]))
                                                  for d in SIX_DECKS} for m, k in SIX_GROUPS}
        if layout in ("dev24", "dev48", "dev96", "val192"):
            extra.update(seen_meta)
            extra["seat_balance"] = {m: {d: dict(Counter(g["seats"].index(d) for g in games if g["mode"] == m and d in g["seats"]))
                                         for d in SIX_DECKS} for m in MODES}
        if layout == "duel96":
            extra.update(seen_meta)
            extra["seat_balance"] = {f"{m}-{p}": {d: dict(sorted(Counter(s for g in games if g["mode"] == m for s, x in enumerate(g["seats"])
                                                                          if x == d and g["pilots"][s] == p).items())) for d in SIX_DECKS}
                                     for m in MODES for p in ("new", "old")}
            if (old or {}).get("played_by"):
                extra["played_by"] = old["played_by"]
            elif not a.manifest_only:
                ready_for_duel(None)
                extra["played_by"] = now["head"]
        if layout in ("swap96", "table96", "mono96", "twin48", "late", "focal", "parity", "wide"):
            extra.update(seen_meta)
            if (old or {}).get("played_by"):
                extra["played_by"] = old["played_by"]
            elif not a.manifest_only:
                ready_for_duel(None)
                extra["played_by"] = now["head"]
        if layout == "eval60":
            extra.update(seen_meta)
            extra["seat_balance"] = {d: dict(Counter(g["seats"].index(d) for g in games if d in g["seats"])) for d in SIX_DECKS}
        if layout == "replay":
            extra["replay_of"] = a.replay_of
        if layout == "v4-24":
            extra["dup_rotation"] = {g: [PAIRINGS[i][0] + "+" + PAIRINGS[i][1] for i in idx]
                                     for g, idx in dup_rotation(a.number).items()}
    mpath.write_text(json.dumps({
        "round": a.round, "seed": a.seed, "number": a.number, **extra, "build": builds[0], "builds": builds,
        "cells": [{k: c[k] for k in ("id", "group", "mode", "seeds", "table", "composition", "pairing", "games",
                                     "run_seed", "rotate_seats", "seat_names")}
                  | {k: c[k] for k in ("game_seed", "origin", "seat_builds", "odd_seat", "deal", "pilots", "focal", "max_turns", "version", "tables") if k in c} for c in cells],
        "games": games}, indent=1), encoding="utf-8")
    stamp(f"manifest: {len(games)} games in {len(cells)} cells -> {mpath} (build {now['head'][:8]}"
          f"{' dirty' if now['dirty'] else ''})")
    if a.manifest_only:
        return
    if layout in ("duel96", "swap96", "table96", "mono96", "twin48", "late", "focal", "parity", "wide"):
        ready_for_duel(old)
    sel = None
    if a.only:
        sel = {x.strip() for x in a.only.split(",") if x.strip()}
        unknown = {x for x in sel if not any(x in (c["id"], c["group"]) for c in cells)}
        if unknown:
            raise SystemExit(f"unknown cell(s) {sorted(unknown)}")
    pooled = (ROOT / "commander_lab" / "pool.py").exists()      # an older checkout (--build-root) has no pool
    todo = []
    for c in cells:
        if sel is not None and c["id"] not in sel and c["group"] not in sel:
            continue
        if cell_done(a.round, c) and not a.force:
            stamp(f"SKIP  {c['id']}: already finished")
            continue
        todo.append(c)
    try:
        (run_cells if a.fresh_engines or not pooled else run_pool)(a.round, todo, a.max_games, a.port_base, round_dir)
    except KeyboardInterrupt:
        stamp("interrupted")
    print(summary_line(a.round, games), flush=True)


if __name__ == "__main__":
    main()
