"""Run a `lab sim` batch under a resource sampler and write perf.json next to the run.

Usage:
    python scripts/perf_bench.py --config configs/core-combat-pod-v1.toml --games 4 --concurrency 2 \
        --seed 2026 --run-id perf-b0-c2 [--sample-s 0.5] [-- extra sim args]

The sampler walks every descendant process of the `lab sim` child every `--sample-s` seconds and keeps,
per process: its role (server, spectator, bridge, orchestrator), last seen CPU time, and peak RSS. It also
keeps the aggregate RSS of all descendants at each sample (peak and mean) and system CPU %. CPU seconds of a
process are its last sampled user+system time, so a process can be under-counted by up to one interval
before it exits; perf.json states the interval so the bound is explicit.

Wall-clock figures come from the batch (start to end of the child) and from each game.json; concurrent
process CPU times are summed only as CPU-seconds, never presented as wall time.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

REPO = Path(__file__).resolve().parents[1]


def role_of(proc: psutil.Process) -> str:
    try:
        cmd = " ".join(proc.cmdline())
    except (psutil.Error, OSError):
        return "unknown"
    if "mage.server.Main" in cmd:
        return "server"
    if "ObserverMain" in cmd:
        return "spectator"
    if "BridgeClient" in cmd or "MultiSeatBridge" in cmd:
        return "bridge"
    if "DeckCheck" in cmd:
        return "deck_check"
    if "commanderlab.DirectGame" in cmd or "DirectGameMain" in cmd:
        return "direct_engine"
    if "python" in proc.name().lower():
        return "python"
    if "java" in proc.name().lower():
        return "java_other"
    return proc.name()


def machine_facts() -> dict:
    facts = {"platform": platform.platform(), "python": sys.version.split()[0],
             "logical_cpus": psutil.cpu_count(logical=True), "physical_cpus": psutil.cpu_count(logical=False),
             "ram_total_gb": round(psutil.virtual_memory().total / 2**30, 1),
             "ram_available_gb_at_start": round(psutil.virtual_memory().available / 2**30, 1)}
    try:
        if os.name == "nt":
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "(Get-CimInstance Win32_Processor).Name"], capture_output=True, text=True,
                                 timeout=30).stdout.strip()
            facts["cpu"] = out
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        sys.path.insert(0, str(REPO))
        from commander_lab.engine import find_java
        java = find_java()
        facts["java"] = subprocess.run([str(java), "-version"], capture_output=True, text=True,
                                       timeout=30).stderr.strip().splitlines()[0]
    except Exception as exc:  # noqa: BLE001
        facts["java"] = f"unknown ({exc})"
    return facts


class Sampler(threading.Thread):
    def __init__(self, root_pid: int, interval: float):
        super().__init__(daemon=True)
        self.root = psutil.Process(root_pid)
        self.interval = interval
        self.stop_evt = threading.Event()
        self.procs: dict[int, dict] = {}
        self.agg_rss: list[float] = []
        self.sys_cpu: list[float] = []
        self.t0 = time.time()
        self.series: list[dict] = []  # P4: memory over the batch, per role (seconds since start, MB)
        self.handles: dict[int, psutil.Process] = {}
        psutil.cpu_percent(None)

    def run(self) -> None:
        while not self.stop_evt.is_set():
            self.sample()
            self.stop_evt.wait(self.interval)
        self.sample()

    def sample(self) -> None:
        try:
            kids = [self.root] + self.root.children(recursive=True)
        except psutil.Error:
            kids = []
        total = 0
        by_role: dict[str, float] = {}
        counts: dict[str, int] = {}
        for p in kids:
            h = self.handles.setdefault(p.pid, p)
            try:
                with h.oneshot():
                    ct = h.cpu_times()
                    rss = h.memory_info().rss
            except psutil.Error:
                continue
            rec = self.procs.get(p.pid)
            if rec is None:
                rec = {"pid": p.pid, "role": role_of(h), "cpu_s": 0.0, "peak_rss_mb": 0.0,
                       "first_seen": time.time(), "last_seen": time.time()}
                self.procs[p.pid] = rec
            rec["cpu_s"] = ct.user + ct.system
            rec["peak_rss_mb"] = max(rec["peak_rss_mb"], rss / 2**20)
            rec["last_seen"] = time.time()
            total += rss
            by_role[rec["role"]] = by_role.get(rec["role"], 0.0) + rss / 2**20
            counts[rec["role"]] = counts.get(rec["role"], 0) + 1
        self.agg_rss.append(total / 2**20)
        self.series.append({"t": round(time.time() - self.t0, 1), "rss_mb": round(total / 2**20),
                            **{k: round(v) for k, v in by_role.items()},
                            "n": {k: v for k, v in counts.items() if k in ("server", "spectator", "bridge")}})
        self.sys_cpu.append(psutil.cpu_percent(None))


def pct(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def derived_perf(gdir: Path, g: dict) -> dict:
    """For games recorded without the P2 instrumentation (B0): startup = game start to first decision,
    active = first to last decision, from the recorded timestamps. Marked derived."""
    from datetime import datetime

    ts = []
    for f in (gdir / "decisions").glob("seat*.jsonl"):
        with open(f, encoding="utf-8") as fh:
            first = fh.readline()
            last = first
            for line in fh:
                last = line
        for line in (first, last):
            try:
                ts.append(datetime.fromisoformat(json.loads(line)["ts"]).timestamp())
            except (ValueError, KeyError):
                pass
    try:
        start = datetime.fromisoformat(g["started_at"]).timestamp()
    except (KeyError, ValueError):
        return {}
    if not ts:
        return {}
    return {"derived": True, "startup_s": round(min(ts) - start, 1), "active_s": round(max(ts) - min(ts), 1)}


def summarise_run(run_dir: Path) -> dict:
    games = []
    for gj in sorted(run_dir.glob("*/game.json")):
        try:
            g = json.loads(gj.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        tel = g.get("telemetry") or {}
        decisions = sum((t.get("decisions") or 0) for t in tel.values())
        size = sum(f.stat().st_size for f in gj.parent.rglob("*") if f.is_file())
        perf = g.get("perf") or derived_perf(gj.parent, g)
        games.append({"game_id": g.get("game_id"), "status": g.get("status"),
                      "reason": g.get("termination_reason"), "turns": g.get("turns"),
                      "duration_s": g.get("duration_s"), "decisions": decisions,
                      "disk_bytes": size, "perf": perf})
    return {"games": games}


def stats_block(games: list[dict], wall_s: float, concurrency: int) -> dict:
    done = [g for g in games if g["status"] == "completed"]
    durs = [g["duration_s"] for g in done if g["duration_s"]]
    actives = [g["perf"].get("active_s") for g in done if g["perf"].get("active_s")]
    startups = [g["perf"].get("startup_s") for g in done if g["perf"].get("startup_s")]
    turns = sum(g["turns"] or 0 for g in done)
    decisions = sum(g["decisions"] for g in done)
    out = {
        "games": len(games), "completed": len(done), "failed": len(games) - len(done),
        "statuses": {s: sum(1 for g in games if g["status"] == s) for s in {g["status"] for g in games}},
        "reasons": {s: sum(1 for g in games if g["reason"] == s) for s in {g["reason"] for g in games}},
        "batch_wall_s": round(wall_s, 1),
        "completed_games_per_hour": round(len(done) / wall_s * 3600, 1) if wall_s else None,
        "duration_mean_s": round(statistics.mean(durs), 1) if durs else None,
        "duration_median_s": round(statistics.median(durs), 1) if durs else None,
        "duration_p95_s": round(pct(durs, 0.95), 1) if durs else None,
        "active_mean_s": round(statistics.mean(actives), 1) if actives else None,
        "active_median_s": round(statistics.median(actives), 1) if actives else None,
        "startup_mean_s": round(statistics.mean(startups), 1) if startups else None,
        "turns_total": turns, "decisions_total": decisions,
        "mean_turns": round(turns / len(done), 1) if done else None,
        "mean_decisions": round(decisions / len(done), 1) if done else None,
        # per game, from its own duration (not divided across concurrent games)
        "player_turns_per_s_per_game": round(turns / sum(durs), 3) if durs else None,
        "decisions_per_s_per_game": round(decisions / sum(durs), 1) if durs else None,
        "disk_mb_per_game": round(statistics.mean(g["disk_bytes"] for g in games) / 2**20, 1) if games else None,
    }
    return out


def resummarise(run_dir: Path) -> None:
    """Recompute the game statistics of an existing perf.json from the run's game.json files (e.g. after
    adding a derived field). The sampled process figures (CPU, memory, wall time) are kept as measured."""
    path = run_dir / "perf.json"
    perf = json.loads(path.read_text(encoding="utf-8"))
    run = summarise_run(run_dir)
    perf["stats"] = stats_block(run["games"], perf["stats"]["batch_wall_s"], perf["concurrency"])
    perf["games"] = run["games"]
    path.write_text(json.dumps(perf, indent=1), encoding="utf-8")
    print(f"{path}: {perf['stats']['completed']}/{perf['stats']['games']} completed, re-summarised")


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == "--resummarise":
        for d in sys.argv[2:]:
            resummarise(Path(d))
        return 0
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--games", type=int, required=True)
    ap.add_argument("--concurrency", type=int, default=1)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--sample-s", type=float, default=0.5)
    ap.add_argument("--label", default="")
    ap.add_argument("extra", nargs="*")
    a = ap.parse_args()

    facts = machine_facts()
    cmd = [sys.executable, "-m", "commander_lab", "sim", "--config", a.config, "--games", str(a.games),
           "--concurrency", str(a.concurrency), "--seed", str(a.seed), "--run-id", a.run_id, *a.extra]
    print("running:", " ".join(cmd), flush=True)
    t0 = time.time()
    child = subprocess.Popen(cmd, cwd=str(REPO))
    sampler = Sampler(child.pid, a.sample_s)
    sampler.start()
    rc = child.wait()
    wall = time.time() - t0
    sampler.stop_evt.set()
    sampler.join(timeout=10)

    sys.path.insert(0, str(REPO))
    from commander_lab.config import load_config
    out_dir = Path(load_config(a.config).sim.output_dir) / a.run_id
    run = summarise_run(out_dir)
    by_role: dict[str, dict] = {}
    for rec in sampler.procs.values():
        r = by_role.setdefault(rec["role"], {"processes": 0, "cpu_s": 0.0, "peak_rss_mb_max": 0.0,
                                              "peak_rss_mb_mean": []})
        r["processes"] += 1
        r["cpu_s"] += rec["cpu_s"]
        r["peak_rss_mb_max"] = max(r["peak_rss_mb_max"], rec["peak_rss_mb"])
        r["peak_rss_mb_mean"].append(rec["peak_rss_mb"])
    for r in by_role.values():
        r["cpu_s"] = round(r["cpu_s"], 1)
        r["peak_rss_mb_max"] = round(r["peak_rss_mb_max"], 0)
        r["peak_rss_mb_mean"] = round(statistics.mean(r["peak_rss_mb_mean"]), 0)
    total_cpu = sum(rec["cpu_s"] for rec in sampler.procs.values())
    stats = stats_block(run["games"], wall, a.concurrency)
    n_games = max(1, len(run["games"]))
    perf = {
        "label": a.label, "run_id": a.run_id, "config": a.config, "games_requested": a.games,
        "concurrency": a.concurrency, "seed": a.seed, "exit_code": rc, "machine": facts,
        "sample_interval_s": a.sample_s,
        "stats": stats,
        "cpu_seconds_total": round(total_cpu, 1),
        "cpu_seconds_per_game_attempted": round(total_cpu / n_games, 1),
        "cpu_utilisation_of_machine_mean_pct": round(statistics.mean(sampler.sys_cpu), 1) if sampler.sys_cpu else None,
        "aggregate_rss_mb_peak": round(max(sampler.agg_rss), 0) if sampler.agg_rss else None,
        "aggregate_rss_mb_mean": round(statistics.mean(sampler.agg_rss), 0) if sampler.agg_rss else None,
        "rss_series": sampler.series,
        "aggregate_rss_mb_per_concurrent_game_peak": round(max(sampler.agg_rss) / a.concurrency, 0) if sampler.agg_rss else None,
        "by_role": by_role,
        "games": run["games"],
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "perf.json").write_text(json.dumps(perf, indent=1), encoding="utf-8")
    print(json.dumps({k: perf[k] for k in ("stats", "cpu_seconds_per_game_attempted", "aggregate_rss_mb_peak",
                                            "cpu_utilisation_of_machine_mean_pct")}, indent=1))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
