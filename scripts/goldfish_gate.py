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

No LLM is used (every seat is CCA-001 or inert).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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
                "rogsi": "configs/agents/csi-001-basic-goldfish.toml",        # as train_round.AGENT (tests)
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


def benchmark_table(res: dict[str, list[dict]]) -> str:
    """The absolute goldfish benchmark: each deck's own fastest wins on its fixed deals, nobody else casting."""
    lines = ["| Deck | Games | Won | Earliest own turn | Median | Mean | Not won |", "|---|---|---|---|---|---|---|"]
    for deck, rows in res.items():
        turns = sorted(r["own_turns"] for r in rows if r.get("winner") == PILOT[deck])
        other = "; ".join(r["why"] for r in rows if r.get("winner") != PILOT[deck]) or "-"
        figs = (turns[0], statistics.median(turns), round(statistics.mean(turns), 2)) if turns else ("-", "-", "-")
        lines.append(f"| {PILOT[deck]} | {len(rows)} | {len(turns)} | {figs[0]} | {figs[1]} | {figs[2]} | {other} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--decks", help="comma-separated (default: the four; --benchmark: all six)")
    ap.add_argument("--games", type=int, help=f"default 5; --benchmark: {BENCH_GAMES}")
    ap.add_argument("--benchmark", action="store_true", help="the absolute goldfish benchmark: fixed deals, csi-goldfish "
                    "pilots, each deck's own winning turns")
    ap.add_argument("--own-turns", type=int, default=10)
    ap.add_argument("--max-decisions", type=int, default=6000)
    ap.add_argument("--label", default=time.strftime("%Y%m%d-%H%M"))
    ap.add_argument("--agent-config", help="the pilot's agent config (default: the goldfish config's cca-001.toml); "
                    "csi-goldfish: each deck's pod pilot in goldfish mode")
    ap.add_argument("--seed", type=int, help="run seed for every deck (default: the deck's fixed gate seed)")
    ap.add_argument("--summary-only", metavar="RUN", help="gate-<label>: re-read a finished run")
    ap.add_argument("--shards", type=int, default=1, help="processes per deck sharing its games (parallel batch)")
    ap.add_argument("--doc", action="store_true", help="write the result table into docs/cedh/goldfish-gate.md")
    args = ap.parse_args()
    if args.benchmark:
        args.agent_config = args.agent_config or "csi-goldfish"
    args.games = args.games or (BENCH_GAMES if args.benchmark else 5)
    decks = [d.strip() for d in (args.decks or ",".join(SIX if args.benchmark else DECKS)).split(",") if d.strip()]
    label = args.summary_only[len("gate-"):] if args.summary_only else args.label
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
    if args.benchmark:
        md = benchmark_table(res) + "\n\n" + md
    print(md)
    (ROOT / "runs" / f"gate-{label}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    if args.doc:
        doc = ROOT / "docs" / "cedh" / "goldfish-gate.md"
        head = doc.read_text(encoding="utf-8").split("<!-- results -->")[0] if doc.exists() else ""
        doc.write_text(head + "<!-- results -->\n\n" + f"### Latest run: `gate-{label}`\n\n" + md + "\n",
                       encoding="utf-8")


if __name__ == "__main__":
    main()
