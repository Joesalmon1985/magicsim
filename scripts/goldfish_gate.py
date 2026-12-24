"""Goldfish gate: can each deck's CCA-001 pilot win alone within 10 of its own turns?

Each deck plays against three inert seats (they never cast, attack or block). The game is cut off once the engine's
turn count passes 4 x the own-turn limit (every own turn of the pilot up to the limit is inside that) or when a seat
reaches the decision cap (6000 a seat; the bridge's own per-turn loop cut-off is raised to half that, since a
Sisay kill takes about 34 decisions per Mount Doom ping). A game PASSES only if the pilot wins by the end of its own turn N (default 10). A loss to
the inert seats (self-kill, decking), the turn cut-off or the decision cap is a FAIL. Every game is recorded in full.

Seeds are fixed per deck, so runs compare. Decks run at the same time, each on its own ports and its own run.

    .venv\\Scripts\\python.exe scripts\\goldfish_gate.py                         (all decks, 5 games each)
    .venv\\Scripts\\python.exe scripts\\goldfish_gate.py --decks sisay --games 5
    .venv\\Scripts\\python.exe scripts\\goldfish_gate.py --summary-only gate-<label>   (re-read a finished run)
    .venv\\Scripts\\python.exe scripts\\goldfish_gate.py --doc                    (also rewrite docs/cedh/goldfish-gate.md)
    .venv\\Scripts\\python.exe scripts\\goldfish_gate.py --benchmark --build HEAD --store
        (the benchmark: each of the six decks alone on its 12 fixed deals, played by the export of a commit; the figures are kept
         as that build's baseline and compared with another's by scripts\\gate_compare.py --benchmark; docs/cedh/goldfish-gate.md)

No LLM is used (every seat is CCA-001 or inert).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import random
import re
import statistics
import subprocess
import sys
import threading
import time
import tomllib
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
PY = sys.executable
DECKS = ("bluefarm", "kinnan", "sisay", "rogthras")            # the four-deck gate (the default)
SIX = DECKS + ("rogsi", "hashaton")
PILOT = {"bluefarm": "BlueFarm", "kinnan": "Kinnan", "sisay": "Sisay", "rogthras": "RogThras", "rogsi": "RogSi",
         "hashaton": "Hashaton"}
SEEDS = {"bluefarm": 7100, "kinnan": 7200, "sisay": 7300, "rogthras": 7400, "rogsi": 7500, "hashaton": 7600}
BENCH_GAMES = 12        # --benchmark: fixed deals a deck (run seed SEEDS[deck]) with the config's three inert seats
CSI_GOLDFISH = {"bluefarm": "configs/agents/csi-001-goldfish.toml", "kinnan": "configs/agents/csi-001-goldfish.toml",
                "rogthras": "configs/agents/csi-001-basic-goldfish.toml",
                "sisay": "configs/agents/csi-001-basic-goldfish.toml",
                "rogsi": "configs/agents/csi-001-goldfish.toml",        # as train_round.AGENT (tests)
                "hashaton": "configs/agents/csi-001-basic-goldfish.toml"}
MAX_SHARDS = 4               # parallel XMage sessions at once (about 2.5 GB each)
PORT_BASE = 17600            # 17600, 17640, ...: clear of the lab default (17171) and cedh_iterate (17400+)


def gate_config(deck: str, out: Path, own_turns: int, max_decisions: int, games: int,
                agent_config: str | None = None) -> Path:
    text = (ROOT / "configs" / "cedh" / f"goldfish-{deck}.toml").read_text(encoding="utf-8")
    if agent_config == "csi-goldfish":
        # loss-driven brief addendum 4: each deck's pod pilot in pure goldfish mode (configs/agents/*-goldfish.toml)
        agent_config = CSI_GOLDFISH[deck]
    if agent_config:
        # the pilot's agent (e.g. configs/agents/cca-001-scs.toml, the Staple Card Specialist on)
        text = re.sub(r'^agent_config = "[^"]*"', f'agent_config = "{agent_config}"', text,      # the one pilot seat
                      count=1, flags=re.M)
        assert agent_config in text, "the gate could not set the pilot's agent config"
    text = text.replace('recording = "benchmark"', 'recording = "full"')
    text = re.sub(r"^\[game\]\n", "[game]\n"
                  f"max_turns = {4 * own_turns}              # goldfish gate: {own_turns} own turns of the pilot\n"
                  f"max_decisions_per_seat = {max_decisions}\n"
                  f"bridge_max_interactions_per_turn = {max_decisions // 2}   # one engine turn may run a long loop\n",
                  text, count=1, flags=re.M)
    # a loop turn of 1300 decisions takes over 5 minutes (gate run g3, Kinnan g01-e839 stopped by the watchdog
    # mid-loop); the turn and decision caps bound the game, so the watchdog only catches a real hang
    text = re.sub(r"^stall_minutes = .*$", "", text, flags=re.M)
    text = re.sub(r"^\[game\]\n", "[game]\nstall_minutes = 30\n", text, count=1, flags=re.M)
    text = re.sub(r"^games = \d+", f"games = {games}", text, count=1, flags=re.M)
    text = re.sub(r"^concurrency = \d+", "concurrency = 1", text, count=1, flags=re.M)
    assert "stop_on_seat_limit = true" in text, "the gate needs stop_on_seat_limit"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return out


def run(label: str, decks: list[str], games: int, own_turns: int, max_decisions: int,
        agent_config: str | None = None, seed: int | None = None, shards: int = 1) -> None:
    """Each deck in its own process(es): with `shards` > 1, that many processes per deck share its games (game i in
    shard i % shards, with the run's own seeds), each on its own port range, so a batch runs in parallel. One
    process per shard rather than threads: the pilot's search is Python and would share one interpreter lock."""
    procs = []
    for i, deck in enumerate(decks):
        cfg = gate_config(deck, ROOT / "runs" / f"gate-{label}-configs" / f"{deck}.toml", own_turns, max_decisions,
                          games, agent_config)
        for k in range(shards):
            base = PORT_BASE + 40 * i if shards == 1 else PORT_BASE + 100 * (shards * i + k)
            env = dict(os.environ, COMMANDER_LAB_PORT_BASE=str(base))
            env.setdefault("PYTHONHASHSEED", "0")                 # the same deal plays the same way again
            env.setdefault("COMMANDER_LAB_DETERMINISTIC", "1")
            name = f"gate-{label}-{deck}.log" if k == 0 else f"gate-{label}-{deck}-{k}.log"
            if shards > 1:
                env["COMMANDER_LAB_SHARD"] = f"{k}/{shards}"
            log = open(ROOT / "runs" / name, "w", encoding="utf-8")
            cmd = [PY, "-m", "commander_lab", "sim", "--config", str(cfg), "--games", str(games),
                   "--run-id", f"gate-{label}-{deck}", "--seed", str(seed if seed is not None else SEEDS[deck])]
            procs.append((f"{deck}/{k}", subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT),
                          log))
            print(f"{time.strftime('%H:%M:%S')} started {deck} shard {k + 1}/{shards} (seed "
                  f"{seed if seed is not None else SEEDS[deck]}, ports from {base})", flush=True)
            time.sleep(20 if shards == 1 else 4)       # stagger the deck checks and server starts
    for deck, p, log in procs:
        p.wait()
        log.close()
        print(f"{time.strftime('%H:%M:%S')} {deck} finished (exit {p.returncode})", flush=True)


# ---- reading a finished game ----------------------------------------------------------------------------------------

def own_turns(game_dir: Path, pilot: str, seat: int | None = None) -> int:
    """How many turns the pilot started: each change of active player to the pilot in the game log counts once, or
    the rounds in which the pilot's own decisions show it active, whichever is more. Gate run g9 (RogThras
    g05-cf39): the pilot moved first and its first turn left no state in the game log, so the log alone said 9."""
    rounds: set[int] = set()
    dec = game_dir / "decisions" / f"seat{seat}.jsonl"
    if seat is not None and dec.exists():
        with dec.open(encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if r.get("active_player") == pilot and isinstance(r.get("turn"), int):
                    rounds.add(r["turn"])
    return max(len(rounds), _log_turns(game_dir, pilot))


def _log_turns(game_dir: Path, pilot: str) -> int:
    n, last = 0, None
    path = game_dir / "privileged" / "game_events.jsonl"
    if not path.exists():
        return 0
    with path.open(encoding="utf-8") as f:
        for line in f:
            if '"active_player"' not in line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            ap = e.get("active_player")
            if ap and ap != last:
                if ap == pilot:
                    n += 1
                last = ap
    return n


def win_method(game_dir: Path, pilot_seat: int) -> str:
    """The pilot's win, from its decision rationales in its last turn: a named combo line, or combat."""
    path = game_dir / "decisions" / f"seat{pilot_seat}.jsonl"
    if not path.exists():
        return "unknown"
    rows = [json.loads(l) for l in path.open(encoding="utf-8") if l.strip()]
    if not rows:
        return "unknown"
    last_turn = rows[-1].get("turn")
    text = " ".join(str(r.get("rationale") or "") for r in rows if r.get("turn") == last_turn)
    m = re.search(r"\[win_planner\] (\w+): \S+ trigger on the stack, cast ([^;]+?) in response", text)
    if m:
        return f"combo: {m.group(1)}"
    if "Mount Doom ping" in text:
        return "combo: Mount Doom pings (Sisay engine)"
    if "Finale as the finisher" in text:
        return "Finale of Devastation + combat"
    m = re.search(r"\[win_planner\] (\w+): start the line", text)
    if m:
        return f"combo: {m.group(1)}"
    if "attack" in text:
        return "combat"
    return "other"


def _loss(game_dir: Path, pilot: str) -> str:
    """How the pilot lost, from the engine's game log: life, an empty library, or other."""
    path = game_dir / "privileged" / "game_events.jsonl"
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    m = re.search(re.escape(pilot) + r"</font> lost the game due ([^\"<]+)", text)
    if m:
        return m.group(1).strip()
    return "eliminated"


def summarise(label: str, decks: list[str], own_limit: int) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for deck in decks:
        pilot = PILOT[deck]
        rows = []
        run_dir = ROOT / "runs" / f"gate-{label}-{deck}"
        for gdir in sorted(p for p in run_dir.glob("20[0-9][0-9]*") if p.is_dir()) if run_dir.exists() else []:
            gj = gdir / "game.json"
            if not gj.exists():
                rows.append({"game": gdir.name, "result": "FAIL", "why": "no game record"})
                continue
            g = json.loads(gj.read_text(encoding="utf-8"))
            seats = g.get("seats") or []
            if isinstance(seats, str):
                seats = []
            seat = next((s.get("seat") for s in seats if s.get("name") == pilot), None)
            if seat is None:
                seat = next((int(k) for k, v in json.loads((gdir / "agents.json").read_text(encoding="utf-8")).items()
                             if (v.get("agent") or {}).get("kind") == "competitive"), 0)
            n = own_turns(gdir, pilot, seat)
            winner, status, reason = g.get("winner"), g.get("status"), g.get("termination_reason")
            tele = g.get("telemetry") or {}
            if isinstance(tele, str):
                tele = {}
            lat = [r.get("latency_ms") for r in (json.loads(l) for l in (gdir / "decisions" / f"seat{seat}.jsonl")
                                                  .open(encoding="utf-8") if l.strip())
                   if isinstance(r.get("latency_ms"), (int, float))] if (gdir / "decisions" / f"seat{seat}.jsonl").exists() else []
            row = {"game": gdir.name, "seat": seat, "own_turns": n, "winner": winner, "status": status,
                   "reason": reason, "decisions": len(lat),
                   "latency_mean": round(statistics.mean(lat), 2) if lat else None,
                   "latency_p95": round(sorted(lat)[int(0.95 * (len(lat) - 1))], 2) if lat else None}
            if winner == pilot and n <= own_limit:
                row.update(result="PASS", method=win_method(gdir, seat), why=f"won on own turn {n}")
            elif winner == pilot:
                row.update(result="FAIL", method=win_method(gdir, seat), why=f"won late, own turn {n}")
            elif pilot in (g.get("elimination_order") or []) or status == "completed":
                row.update(result="FAIL", method="-", why=f"pilot lost the game at own turn {n} ({_loss(gdir, pilot)})")
            else:
                row.update(result="FAIL", method="-", why=f"cut off: {reason} at own turn {n}")
            rows.append(row)
        out[deck] = rows
    return out


def table(res: dict[str, list[dict]], own_limit: int) -> str:
    lines = [f"| Deck | Passed | Median win turn (passes) | Win methods | Fails |", "|---|---|---|---|---|"]
    for deck, rows in res.items():
        passed = [r for r in rows if r["result"] == "PASS"]
        med = statistics.median(r["own_turns"] for r in passed) if passed else None
        methods: dict[str, int] = {}
        for r in passed:
            methods[r["method"]] = methods.get(r["method"], 0) + 1
        fails = "; ".join(r["why"] for r in rows if r["result"] != "PASS") or "-"
        lines.append(f"| {deck} | {len(passed)} / {len(rows)} | {med if med is not None else '-'} | "
                     f"{', '.join(f'{k} {v}' for k, v in sorted(methods.items())) or '-'} | {fails} |")
    lines.append("")
    lines.append("| Deck | Game | Seat | Result | Own turns | Method / reason | Decisions | Latency mean / p95 (ms) |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for deck, rows in res.items():
        for r in rows:
            lines.append(f"| {deck} | {r['game']} | {r.get('seat', '-')} | {r['result']} | {r.get('own_turns', '-')} | "
                         f"{r.get('method', '-') if r['result'] == 'PASS' else r['why']} | {r.get('decisions', '-')} | "
                         f"{r.get('latency_mean', '-')} / {r.get('latency_p95', '-')} |")
    return "\n".join(lines)

# ---- the benchmark: each deck alone on its 12 fixed deals (docs/cedh/goldfish-gate.md) --------------------------------------

BENCH_BASE = ROOT / "configs" / "cedh" / "pod-csi-v1.toml"       # the rounds' engine settings and caps
BASELINES = ROOT / "data" / "training" / "goldfish-benchmark"
BENCH_WORKERS = 6            # engines at once, fewer when the memory does not hold them (commander_lab.pool.workers_that_fit)
BENCH_PORTS = 47000          # the rounds use 46000 and below


def bench_cells(decks: list[str], games: int = BENCH_GAMES) -> list[dict]:
    """One cell a deal, in the form of a round's manifest: game i of a deck has the i-th seed of Random(SEEDS[deck]) and the
    config's seats rotated i places, so each deck sits three times in every seat."""
    out = []
    for deck in decks:
        with (ROOT / "configs" / "cedh" / f"goldfish-{deck}.toml").open("rb") as f:
            seats = [{k: s[k] for k in ("name", "type", "deck")} for s in tomllib.load(f)["seats"]]
        rng = random.Random(SEEDS[deck])
        for i in range(games):
            k = i % len(seats)
            at = seats[k:] + seats[:k]
            seed = rng.randrange(2**31)
            out.append({"id": f"{deck}-{i + 1:02d}", "deck": deck, "deal": i + 1, "pilot": PILOT[deck], "group": deck, "mode": "gf",
                        "seeds": "seen", "table": "single", "composition": PILOT[deck], "pairing": None, "games": 1, "run_seed": seed,
                        "game_seed": seed, "rotate_seats": False, "seats": at, "seat_names": [s["name"] for s in at],
                        "origin": {"seed": SEEDS[deck], "draw": i}})
    return out


def bench_config(cell: dict, own_limit: int, runs: Path) -> str:
    """The cell's lab config. Deck and agent paths stay relative, so that a build plays its own files."""
    head = BENCH_BASE.read_text(encoding="utf-8").split("[[seats]]")[0]
    for key, val in (("max_turns", 4 * own_limit), ("games", 1), ("concurrency", 1), ("seed", cell["run_seed"]), ("rotate_seats", "false")):
        head, n = re.subn(rf"^{key} = .*$", f"{key} = {val}", head, count=1, flags=re.M)
        assert n == 1, f"{BENCH_BASE.name} has no {key}"
    head = head.replace("[sim]\n", f"[sim]\noutput_dir = '{runs.resolve().as_posix()}'\n", 1)
    seats = [f'[[seats]]\nname = "{s["name"]}"\ntype = "{s["type"]}"\ndeck = "{s["deck"]}"\n'
             + (f'agent_config = "{CSI_GOLDFISH[cell["deck"]]}"\n' if s["type"] != "inert" else "") for s in cell["seats"]]
    return head.rstrip() + "\n\n" + "\n".join(seats)


def known_seconds() -> dict[str, float]:
    """How long each deal took in the newest stored baseline that has it."""
    out: dict[str, float] = {}
    for p in sorted(BASELINES.glob("*.json"), key=lambda p: json.loads(p.read_text(encoding="utf-8")).get("time") or ""):
        for d in json.loads(p.read_text(encoding="utf-8"))["deals"]:
            if d["run"].get("active_s"):
                out[f"{d['deck']}-{d['deal']:02d}"] = d["run"]["active_s"]
    return out


def next_cell(pending: list[dict], table: tuple | None, secs: dict[str, float]) -> dict:
    """The longest deal of the worker's own table (its engine and bridges are kept from game to game), else the longest of all."""
    mine = [c for c in pending if tuple(sorted(c["seat_names"])) == table] or pending
    best = max(mine, key=lambda c: (secs.get(c["id"], 60.0), c["id"]))
    pending.remove(best)
    return best


def is_play(command: str) -> bool:
    """A command line that is a person's game or race (a test file named ..._race.py is not one)."""
    return bool(re.search(r"commander_lab play\b|(?:^|[\\/\s\"'])race\.py\b", command))


def people_playing() -> list[str]:
    """A person's game or race on this machine: the benchmark does not start beside one."""
    if os.name != "nt":
        return []
    ps = "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | ForEach-Object { \"$($_.ProcessId) $($_.CommandLine)\" }"
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    if r.returncode or not r.stdout.strip():            # this process is one of them, so an empty list is a failed reading
        raise SystemExit(f"could not read the process list, nothing started: {r.stderr[:200]}")
    return [ln[:160] for ln in r.stdout.splitlines() if is_play(ln)]


def engine_files() -> str:
    """A mark of the built engine: every class file's path, size and time. Another engine can change a game as a pilot can."""
    h, up = hashlib.sha1(), (ROOT / "upstream" / "mage-bench").resolve()
    for base in sorted([*up.glob("*/target/classes"), *up.glob("Mage.Server.Plugins/*/target/classes"), (ROOT / "engine-tools" / "target" / "classes").resolve()]):
        for folder, dirs, files in os.walk(base):
            dirs.sort()
            for f in sorted(files):
                st = os.stat(os.path.join(folder, f))
                h.update(f"{base.parent.parent.name}/{os.path.relpath(folder, base)}/{f} {st.st_size} {int(st.st_mtime)}\n".encode())
    return h.hexdigest()[:12]


def play_benchmark(label: str, cells: list[dict], tree: Path, build: dict, own_limit: int, workers: int, runs: Path,
                   ports: int = BENCH_PORTS) -> None:
    """Every cell not yet finished, on workers that keep their engines (commander_lab/pool.py of ``tree``)."""
    import queue

    import train_round as tr
    from commander_lab.pool import workers_that_fit

    tr.RUNS = runs
    top = runs / label
    for d in ("cfg", "logs", "workers"):
        (top / d).mkdir(parents=True, exist_ok=True)
    man = top / "manifest.json"
    want = {"round": label, "layout": "goldfish-benchmark", "own_turns": own_limit, "build": build, "cells": cells,
            "games": [dict({k: c[k] for k in ("group", "mode", "seeds", "table", "composition", "pairing", "run_seed", "game_seed", "origin")},
                           cell=c["id"], game_index=0, seats=c["seat_names"], run_id=f"{label}-{c['id']}") for c in cells]}
    if man.exists():
        have = json.loads(man.read_text(encoding="utf-8"))
        if have["build"] != build or have["own_turns"] != own_limit:
            raise SystemExit(f"{label} was begun with {have['build']}, {have['own_turns']} own turns, not {build}, {own_limit}: take another --label")
        names = {c["id"] for c in have["cells"]}
        for key in ("cells", "games"):
            want[key] = have[key] + [c for c in want[key] if c.get("id", c.get("cell")) not in names]
    man.write_text(json.dumps(want, indent=1), encoding="utf-8")
    pending = [c for c in cells if not tr.cell_done(label, c)]
    secs, answers, tries = known_seconds(), queue.Queue(), {}
    pids: list[int] = []                                 # what this run started, for whoever has to stop it

    class Worker(tr.PoolWorker):
        def __init__(self, idx: int):
            self.idx, self.job, self.t0, self.table = idx, None, 0.0, None
            self.err = open(top / "logs" / f"worker-{idx}.log", "a", encoding="utf-8")
            env = dict(tr.sim_env(ports + tr.POOL_PORT_STEP * idx), PYTHONPATH=str(tree))
            self.proc = subprocess.Popen([sys.executable, "-m", "commander_lab.pool", "--dir", str(top / "workers" / f"w{idx}")], cwd=tree,
                                         env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=self.err, text=True, encoding="utf-8",
                                         creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
            threading.Thread(target=self._read, args=(answers,), daemon=True).start()
            pids.append(self.proc.pid)
            (top / "pids.json").write_text(json.dumps({"benchmark": os.getpid(), "workers": pids}), encoding="utf-8")

        def next(self) -> bool:
            if not pending:
                return False
            c = next_cell(pending, self.table, secs)
            self.table = tuple(sorted(c["seat_names"]))
            tr.set_aside(top, runs / f"{label}-{c['id']}")
            cfg = top / "cfg" / f"{c['id']}.toml"
            cfg.write_text(bench_config(c, own_limit, runs), encoding="utf-8")
            self.give(c, {"config": str(cfg), "games": 1, "seed": c["run_seed"], "run_id": f"{label}-{c['id']}", "game_seeds": [c["game_seed"]],
                          "log": str(top / "logs" / f"{c['id']}.log")})
            return True

    crew: list[Worker] = []
    try:
        for i in range(workers_that_fit(min(workers, tr.MAX_WORKERS, len(pending))) if pending else 0):
            crew.append(Worker(i))
            crew[-1].next()
        tr.stamp(f"{label}: {len(pending) + len(crew)} of {len(cells)} deals to play, {len(crew)} workers, build {build['commit'][:7]}")
        while any(w.job for w in crew):
            w, res = answers.get()
            if w not in crew:
                continue                                 # a worker sent home has ended
            c, w.job = w.job, None
            if c is not None:
                tr.stamp(f"{c['id']}: {(time.time() - w.t0) / 60:.1f} min" + ("" if res and res["ok"] else f", lost ({res and res['error']})"))
                if not (res and res["ok"]) and tries.get(c["id"], 0) < 1:
                    tries[c["id"]] = 1
                    pending.append(c)
            if res is None:                              # its process died: a new one takes its place
                crew.remove(w)
                w.finish()
                if pending:
                    crew.append(Worker(w.idx))
                    crew[-1].next()
            elif not w.next():
                crew.remove(w)
                w.finish()
    finally:
        for w in crew:
            if w.job is not None and w.proc.poll() is None:
                tr.kill_tree(w.proc.pid)                 # started here; only after an error or Ctrl-C
            w.finish()


# ---- what a finished game says ---------------------------------------------------------------------------------------------

LOSES = re.compile(r"^(\S+) (?:lost the game due (.+)|has lost the game\.)$")
DAMAGED = re.compile(r"^(\S+) loses \d+ life( at combat)? from (.+?) \[[0-9a-f]{3}\]")
LEFT_LIBRARY = re.compile(r"^(\S+) (?:puts|moves) .+? from library (?:to|into) .*?(?:graveyard|exile zone).*?\(source: (.+?) \[[0-9a-f]{3}\]\)")
WINS_BY = re.compile(r"^(\S+) - Ability triggers: (.+?) \[[0-9a-f]{3}\] - .*\byou win the game\b", re.I)
CASTS = re.compile(r"^(\S+) casts (.+?) \[[0-9a-f]{3}\]")


def how_won(msgs: list[str], pilot: str) -> str:
    """The pilot's win from the engine's own log: a card that says we win, with what emptied the library; combat; a card's damage;
    or players who drew from an empty library."""
    said, emptied, last, reasons, big = None, None, {}, {}, None
    for m in msgs:
        if (x := WINS_BY.match(m)) and x[1] == pilot:
            said = x[2]
        elif (x := LEFT_LIBRARY.match(m)) and x[1] == pilot:
            emptied = x[2]
        elif x := DAMAGED.match(m):
            last[x[1]] = "combat" if x[2] else f"damage: {x[3]}"
        elif (x := CASTS.match(m)) and x[1] == pilot and x[2] in ("Finale of Devastation", "Craterhoof Behemoth", "Overwhelming Stampede"):
            big = x[2]
        elif (x := LOSES.match(m)) and x[1] != pilot:
            reasons.setdefault(x[1], x[2] or "")
    if not reasons:
        return "unknown"
    if not any(reasons.values()) and said:                # nobody died of anything: the card won the game
        return f"{said}, library emptied by {emptied}" if emptied else said
    end = list(reasons)[-1]
    if "library" in reasons[end]:
        return "opponents decked"
    how = last.get(end, "unknown")
    return f"combat after {big}" if how == "combat" and big else how


def _pack(xs: list[str]) -> str:
    return base64.b64encode(bytes.fromhex("".join(x[:4] for x in xs))).decode()


def read_deal(job: tuple[str, dict, int, str]) -> dict:
    """The record of one deal: result, own turn, how, wins missed, wins begun and finished, payments that failed, and a digest of
    every question and answer (gate_compare.py finds the first difference with it, also when the older game's log is gone)."""
    import compare_games as cg
    import gate_compare as gc
    import kept_promises as kp
    import self_losses as sl
    import undone_casts as uc
    import win_audit as wa

    runs, cell, own_limit = Path(job[0]), job[1], job[2]
    pilot = cell["pilot"]
    out = {"deck": cell["deck"], "deal": cell["deal"], "game_seed": cell["game_seed"], "seats": cell["seat_names"], "result": "not played",
           "own_turn": None, "how": None, "why": None, "run": {}}
    done = [d for d in sorted((runs / f"{job[3]}-{cell['id']}").glob("20[0-9][0-9]*")) if (d / "game.json").exists()]
    if not done:
        return dict(out, why="no finished game on disk")
    gdir = done[-1]
    g = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    seat = next(s["seat"] for s in g["seats"] if s["name"] == pilot)
    log = gdir / "decisions" / f"seat{seat}.jsonl"
    out["run"] = {"dir": gdir.relative_to(runs).as_posix(), "seat": seat, "active_s": (g.get("perf") or {}).get("active_s"), "engine": g.get("engine")}
    if not log.exists():
        return dict(out, why=f"no decision log ({g.get('termination_reason')})")
    audit = wa.SeatAudit({cell["deck"]: wa.cr.load(cell["deck"])}, {}, wa.seat_order(g), pilot)
    light, asked, said, own_rounds, casts = [], [], [], set(), 0
    with log.open(encoding="utf-8") as f:
        for k, line in enumerate(x for x in f if x.strip()):
            r = json.loads(line)
            audit.see(r)
            light.append({"turn": r.get("turn"), "rationale": r.get("rationale")})
            if r.get("active_player") == pilot and isinstance(r.get("turn"), int):
                own_rounds.add(r["turn"])
            pick = (r.get("decision") or {}).get("choice")
            casts += any(c.get("action") in ("cast", "activate") and str(c.get("id")) == str(pick)
                         for c in (r.get("legal") or {}).get("choices") or [] if isinstance(c, dict))
            sig = cg.signature(gc._sort_commanders(cg._first_decision(r) if k == 0 else r))
            said.append(cg.digest(sig["decision"]))
            asked.append(cg.digest({k: v for k, v in sig.items() if k not in ("decision", "accepted")}))
    n = max(len(own_rounds), _log_turns(gdir, pilot))
    order = sorted(own_rounds)
    won = g.get("winner") == pilot and g.get("status") == "completed"
    end = max((r["turn"] for r in light if isinstance(r["turn"], int)), default=None)
    others = {s["seat"]: wa.SeatAudit({}, {}, (), s["name"]) for s in g["seats"] if s["seat"] != seat}     # inert: nothing to audit
    seen = wa.audit_game(gdir, {cell["deck"]: audit.cats[cell["deck"]]}, {seat: audit, **others})["seats"]
    wins = [r for s in seen if s["seat"] == seat for r in s["records"] if r["win"]]
    begun = kp.seat_turns(light)
    out.update(decisions=len(light), casts=casts, rows={"asked": _pack(asked), "said": _pack(said)},
               wins=[{"round": r["round"], "own_turn": sum(t <= r["round"] for t in order), "sure": bool(r["certain"] and not r["weak"]),
                      "taken": bool(r["taken"]), "kind": r.get("failure"), "row": r["first_win"]["i"], "line": [str(x) for x in r["first_win"]["line"]][:3]}
                     for r in wins],
               begun=[{"round": t, "row": a, "finished": won and t == end, "why": w} for t, (a, _b, w) in sorted(begun.items())],
               undone=[{"row": u["row"], "round": u["turn"], "card": u["card"], "notice": u["notice"][:120]} for u in uc.undone(log)])
    if won and n <= own_limit:
        return dict(out, result="won", own_turn=n, how=how_won(sl.messages(gdir / "privileged" / "server_game_events.jsonl"), pilot))
    if won:
        return dict(out, result="not won", why=f"won late, own turn {n}")
    if pilot in (g.get("elimination_order") or []) or g.get("status") == "completed":
        return dict(out, result="not won", why=f"lost at own turn {n} ({_loss(gdir, pilot)})")
    if g.get("status") == "failed":
        return dict(out, why=f"the game failed: {g.get('termination_reason')}")
    return dict(out, result="not won", why=f"no win by {g.get('termination_reason')} at own turn {n}")


def figures(deals: list[dict], own_limit: int) -> dict:
    """One deck's figures. Every count has its own denominator; a deal that was not played is in none of them."""
    played = [d for d in deals if d["result"] != "not played"]
    turns = sorted(d["own_turn"] for d in played if d["result"] == "won")
    every = statistics.median([d["own_turn"] if d["result"] == "won" else math.inf for d in played]) if played else None
    wins = [w for d in played for w in d.get("wins", [])]
    sure, maybe = [w for w in wins if w["sure"]], [w for w in wins if not w["sure"]]
    begun = [b for d in played for b in d.get("begun", [])]
    late = [d for d in played if any(w["sure"] and not w["taken"] for w in d.get("wins", []))]
    return {"deals": len(deals), "played": len(played), "won": len(turns), "median": statistics.median(turns) if turns else None,
            "mean": round(statistics.mean(turns), 2) if turns else None, "earliest": turns[0] if turns else None, "latest": turns[-1] if turns else None,
            "median_all": f">{own_limit}" if every == math.inf else every, "turns": turns,
            "how": dict(Counter(d["how"] for d in played if d["result"] == "won").most_common()),
            "not_won": [{"deal": d["deal"], "why": d["why"]} for d in played if d["result"] != "won"],
            "not_played": [{"deal": d["deal"], "why": d["why"]} for d in deals if d["result"] == "not played"],
            "win_missed": {"n": sum(not w["taken"] for w in sure), "of": len(sure), "deals": len(late),
                           "unseen": sum(d["result"] == "won" and not any(w["taken"] for w in d.get("wins", [])) for d in played)},
            "win_missed_suspected": {"n": sum(not w["taken"] for w in maybe), "of": len(maybe)},
            "win_finished": {"n": sum(b["finished"] for b in begun), "of": len(begun)},
            "payment_failed": {"n": sum(len(d.get("undone", [])) for d in played), "of": sum(d.get("casts", 0) for d in played)}}


def benchmark_table(rep: dict) -> str:
    """The figures of one build, then every deal."""
    of = lambda x: f"{x['n']} of {x['of']}"
    b = rep["build"]
    L = [f"Build `{b['commit'][:7]}`, engine `{(b.get('engine') or {}).get('engine_commit', '?')[:7]}`; "
         f"limit: own turn {rep['own_turns']}.", "",
         "| Deck | Won | Median (won) | Median (all deals) | Mean | Earliest | Latest | How it won |", "|---|---|---|---|---|---|---|---|"]
    show = lambda v: "-" if v is None else str(v)
    for deck, f in rep["decks"].items():
        L.append(f"| {PILOT[deck]} | {f['won']} of {f['played']} | {show(f['median'])} | {show(f['median_all'])} | {show(f['mean'])} | {show(f['earliest'])} | "
                 f"{show(f['latest'])} | {'; '.join(f'{k} {v}' for k, v in f['how'].items()) or '-'} |")
    L += ["", "| Deck | Certain wins missed | in deals | Wins made that the audit did not see | Possible wins missed (suspected) | Wins begun and finished | Payments that failed |",
          "|---|---|---|---|---|---|---|"]
    for deck, f in rep["decks"].items():
        L.append(f"| {PILOT[deck]} | {of(f['win_missed'])} | {f['win_missed']['deals']} of {f['played']} | {f['win_missed']['unseen']} of {f['won']} | {of(f['win_missed_suspected'])} | "
                 f"{of(f['win_finished'])} | {of(f['payment_failed'])} |")
    odd = [f"- {PILOT[deck]} deal {x['deal']}: {word}, {x['why']}" for deck, f in rep["decks"].items()
           for key, word in (("not_won", "not won"), ("not_played", "**not played**")) for x in f[key]]
    if odd:
        L += ["", *odd]
    L += ["", "| Deck | Deal | Own turn | How | Certain win first at | Wins begun, finished | Payments failed | Decisions |", "|---|---|---|---|---|---|---|---|"]
    for d in rep["deals"]:
        first = next((w for w in d.get("wins", []) if w["sure"]), None)
        L.append(f"| {PILOT[d['deck']]} | {d['deal']} | {show(d['own_turn'])} | {d['how'] or d['why']} | "
                 f"{'-' if first is None else 'turn ' + str(first['own_turn']) + ', row ' + str(first['row'])} | {len(d.get('begun', []))}, "
                 f"{sum(b['finished'] for b in d.get('begun', []))} | {len(d.get('undone', []))} | {d.get('decisions', '-')} |")
    return "\n".join(L)


def read_benchmark(label: str, runs: Path, jobs: int = 4) -> dict:
    man = json.loads((runs / label / "manifest.json").read_text(encoding="utf-8"))
    todo = [(str(runs), c, man["own_turns"], label) for c in man["cells"]]
    with ProcessPoolExecutor(max(1, min(jobs, len(todo)))) as ex:
        deals = list(ex.map(read_deal, todo))
    deals.sort(key=lambda d: (SIX.index(d["deck"]), d["deal"]))
    engine = next((d["run"]["engine"] for d in deals if d["run"].get("engine")), None)
    return {"schema": 1, "label": label, "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "build": dict(man["build"], engine=engine), "own_turns": man["own_turns"],
            "decks": {k: figures([d for d in deals if d["deck"] == k], man["own_turns"]) for k in SIX if any(d["deck"] == k for d in deals)}, "deals": deals}


def benchmark(args: argparse.Namespace, decks: list[str]) -> None:
    runs = Path(args.runs_dir) if args.runs_dir else ROOT / "runs"
    if args.summary_only:
        label = args.summary_only
    else:
        from commander_lab.exports import export_build, full_hash

        commit = full_hash(args.build)
        label = args.label or f"gf-bench-{commit[:7]}"
        cells = bench_cells(decks, args.games)
        if args.manifest_only:
            print("\n".join(f"{c['id']} seed {c['game_seed']} {' '.join(c['seat_names'])}" for c in cells))
            return
        busy = people_playing()
        if busy:
            raise SystemExit("a person is playing, nothing started:\n" + "\n".join(busy))
        tree = export_build(commit, engine=True)         # never this tree: it may hold uncommitted edits
        build = {"commit": commit, "engine_files": engine_files()}
        t0 = time.time()
        play_benchmark(label, cells, tree, build, args.own_turns, args.workers, runs, args.port_base)
        print(f"played in {(time.time() - t0) / 60:.1f} min")
    rep = read_benchmark(label, runs)
    (runs / label / "benchmark.json").write_text(json.dumps(rep), encoding="utf-8")
    md = benchmark_table(rep)
    (runs / label / "benchmark.md").write_text(md + "\n", encoding="utf-8")
    print(md)
    if args.store:
        missing = [f"{d['deck']}-{d['deal']:02d}" for d in rep["deals"] if d["result"] == "not played"]
        if missing or len(rep["deals"]) != len(SIX) * BENCH_GAMES:
            raise SystemExit(f"not stored: a baseline has all {len(SIX) * BENCH_GAMES} deals (not played: {', '.join(missing) or 'whole decks'})")
        BASELINES.mkdir(parents=True, exist_ok=True)
        dest = BASELINES / f"{rep['build']['commit'][:7]}.json"
        dest.write_text(json.dumps(rep, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
        print(f"stored: {dest}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--decks", help="comma-separated (default: the four; --benchmark: all six)")
    ap.add_argument("--games", type=int, help=f"default 5; --benchmark: {BENCH_GAMES}")
    ap.add_argument("--benchmark", action="store_true", help="the absolute goldfish benchmark: fixed deals, csi-goldfish "
                    "pilots, each deck's own winning turns")
    ap.add_argument("--own-turns", type=int, default=10)
    ap.add_argument("--max-decisions", type=int, default=6000)
    ap.add_argument("--label", help="default: the time; --benchmark: gf-bench-<commit>")
    ap.add_argument("--agent-config", help="the pilot's agent config (default: the goldfish config's cca-001.toml); "
                    "csi-goldfish: each deck's pod pilot in goldfish mode")
    ap.add_argument("--seed", type=int, help="run seed for every deck (default: the deck's fixed gate seed)")
    ap.add_argument("--summary-only", metavar="RUN", help="gate-<label>, or a benchmark's label: re-read a finished run")
    ap.add_argument("--shards", type=int, default=1, help="processes per deck sharing its games (parallel batch)")
    ap.add_argument("--doc", action="store_true", help="write the result table into docs/cedh/goldfish-gate.md")
    ap.add_argument("--build", default="HEAD", help="--benchmark: the commit whose pilots play, from its export (commander_lab/exports.py)")
    ap.add_argument("--workers", type=int, default=BENCH_WORKERS, help="--benchmark: engines at once, as far as the memory holds them")
    ap.add_argument("--port-base", type=int, default=BENCH_PORTS, help="--benchmark: the first worker's ports, 100 apart")
    ap.add_argument("--store", action="store_true", help="--benchmark: keep the result as the build's baseline (data/training/goldfish-benchmark)")
    ap.add_argument("--manifest-only", action="store_true", help="--benchmark: print the deals and start nothing")
    ap.add_argument("--runs-dir", help="--benchmark: where the games go (default: runs)")
    args = ap.parse_args()
    args.games = args.games or (BENCH_GAMES if args.benchmark else 5)
    decks = [d.strip() for d in (args.decks or ",".join(SIX if args.benchmark else DECKS)).split(",") if d.strip()]
    if args.benchmark:
        return benchmark(args, decks)
    label = args.summary_only[len("gate-"):] if args.summary_only else args.label or time.strftime("%Y%m%d-%H%M")
    if not args.summary_only:
        shards = max(1, args.shards)
        cap = int(os.environ.get("COMMANDER_LAB_MAX_SHARDS") or MAX_SHARDS)
        if shards * len(decks) > cap:
            # each shard is a whole XMage session (~2.5 GB): eight nearly exhausted a 32 GB machine (16 Dec 2026)
            print(f"--shards {shards} x {len(decks)} deck(s) is over the memory cap of {cap} sessions; using "
                  f"{max(1, cap // len(decks))} (COMMANDER_LAB_MAX_SHARDS raises it)", flush=True)
            shards = max(1, cap // len(decks))
        for j in range(0, len(decks), cap):          # no more decks at once than the memory cap of sessions
            run(label, decks[j:j + cap], args.games, args.own_turns, args.max_decisions, args.agent_config, args.seed,
                shards)
    res = summarise(label, decks, args.own_turns)
    md = table(res, args.own_turns)
    print(f"\n## Goldfish gate gate-{label} (limit: own turn {args.own_turns})\n")
    print(md)
    (ROOT / "runs" / f"gate-{label}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    if args.doc:
        doc = ROOT / "docs" / "cedh" / "goldfish-gate.md"
        head = doc.read_text(encoding="utf-8").split("<!-- results -->")[0] if doc.exists() else ""
        doc.write_text(head + "<!-- results -->\n\n" + f"### Latest run: `gate-{label}`\n\n" + md + "\n",
                       encoding="utf-8")


if __name__ == "__main__":
    main()
