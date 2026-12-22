"""Profile JVMs of a `lab sim` run with Java Flight Recorder, then summarise each recording.

Usage:
    python scripts/profile_jfr.py --config configs/core-combat-pod-v1.toml --games 1 --run-id prof-b0 [--settings profile]
    python scripts/profile_jfr.py --summarise runs/prof-b0/jfr

The server, spectator and bridge JVMs get -XX:StartFlightRecording through COMMANDER_LAB_EXTRA_JVM, one .jfr
file per process (%p = pid). Summaries use the JDK's own `jfr view` (JDK 21): hot-methods, gc, cpu-load,
thread-cpu-load and allocation-by-class, written next to each recording as <file>.txt.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

VIEWS = ["hot-methods", "thread-cpu-load", "gc", "cpu-load-samples", "allocation-by-class", "contention-by-site"]


def jfr_tool() -> Path:
    from commander_lab.engine import find_java

    java = find_java()
    return java.parent / ("jfr.exe" if os.name == "nt" else "jfr")


def role(jfr: Path, tool: Path) -> str:
    out = subprocess.run([str(tool), "summary", str(jfr)], capture_output=True, text=True, timeout=120).stdout
    res = subprocess.run([str(tool), "print", "--events", "jdk.JVMInformation", str(jfr)], capture_output=True,
                         text=True, timeout=120).stdout
    for key, name in (("mage.server.Main", "server"), ("ObserverMain", "spectator"), ("BridgeClient", "bridge"), ("MultiSeatBridge", "bridge"),
                      ("DeckCheck", "deckcheck")):
        if key in res:
            return name
    return "other" if out else "unknown"


def inclusive(jfr: Path, tool: Path, top: int = 60, depth: int = 96) -> str:
    """Stack-inclusive CPU samples: for each method, the share of execution samples with it anywhere on the
    stack (counted once per sample), overall and per thread group. `jfr view hot-methods` shows leaf frames
    only, which hides costs such as "everything under Game.copy"."""
    from collections import Counter

    proc = subprocess.Popen([str(tool), "print", "--stack-depth", str(depth), "--events", "jdk.ExecutionSample",
                             str(jfr)], stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    total = 0
    methods: Counter[str] = Counter()
    threads: Counter[str] = Counter()
    by_thread: dict[str, Counter[str]] = {}
    thread, frames, in_stack = "?", [], False
    for line in proc.stdout:
        t = line.strip()
        if t.startswith("sampledThread ="):
            name = t.split("=", 1)[1].strip().split(" (javaThreadId")[0].strip('"')
            thread = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}|\d+", "#", name)  # group "GAME <uuid>", "pool-3-thread-7"
        elif t.startswith("stackTrace = ["):
            in_stack, frames = True, []
        elif in_stack and t == "]":
            in_stack = False
            total += 1
            threads[thread] += 1
            seen = {f.split(" line:")[0] for f in frames if f and f != "..."}
            methods.update(seen)
            by_thread.setdefault(thread, Counter()).update(seen)
        elif in_stack:
            frames.append(t)
    proc.wait()
    if not total:
        return "no execution samples\n"
    out = [f"execution samples: {total}\n\n### thread groups\n"]
    out += [f"{n:7d} {100 * n / total:5.1f}%  {th}\n" for th, n in threads.most_common(15)]
    out.append("\n### inclusive methods (all threads)\n")
    out += [f"{n:7d} {100 * n / total:5.1f}%  {m}\n" for m, n in methods.most_common(top)]
    for th, n in threads.most_common(3):
        out.append(f"\n### inclusive methods, thread group {th} ({n} samples)\n")
        out += [f"{c:7d} {100 * c / n:5.1f}%  {m}\n" for m, c in by_thread[th].most_common(top // 2)]
    return "".join(out)


def recordings(jfr_dir: Path) -> list[Path]:
    """One recording per process: its own dump-on-exit file if the JVM exited normally, else the last
    periodic jcmd dump (the runner hard-kills JVMs that do not exit within 3 s)."""
    chosen: dict[str, Path] = {}
    for f in sorted(jfr_dir.glob("*.jfr")):
        pid = f.stem.split("-")[0]
        if f.stat().st_size == 0:
            continue
        # the newest wins: a dump-on-exit file is written last if the JVM exited normally; JFR may have created
        # <pid>.jfr at start-up without ever completing it if the process was killed
        if pid not in chosen or f.stat().st_mtime > chosen[pid].stat().st_mtime:
            chosen[pid] = f
    return sorted(chosen.values())


def summarise(jfr_dir: Path) -> None:
    tool = jfr_tool()
    for f in recordings(jfr_dir):
        r = role(f, tool)
        parts = [f"# {f.name} ({r})\n"]
        for v in VIEWS:
            res = subprocess.run([str(tool), "view", "--width", "200", v, str(f)], capture_output=True, text=True,
                                 timeout=300)
            parts.append(f"\n## {v}\n{res.stdout or res.stderr}")
        if r in ("server", "spectator", "bridge"):
            parts.append("\n## inclusive (stack) samples\n" + inclusive(f, tool))
        out = f.with_suffix(f".{r}.txt")
        out.write_text("".join(parts), encoding="utf-8")
        print(f"{f.name}: {r} -> {out.name}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--games", type=int, default=1)
    ap.add_argument("--run-id")
    ap.add_argument("--settings", default="profile")
    ap.add_argument("--summarise")
    ap.add_argument("extra", nargs="*")
    a = ap.parse_args()
    if a.summarise:
        summarise(Path(a.summarise))
        return 0
    from commander_lab.config import load_config

    out_dir = Path(load_config(a.config).sim.output_dir) / a.run_id / "jfr"
    out_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    # Server, spectator and bridges only (commander_lab.runner.perf_jvm_flags); not the deck checks.
    env["COMMANDER_LAB_EXTRA_JVM"] = (f"-XX:StartFlightRecording=filename={out_dir}{os.sep}%p.jfr,"
                                      f"settings={a.settings},dumponexit=true")
    cmd = [sys.executable, str(REPO / "scripts" / "perf_bench.py"), "--config", a.config, "--games", str(a.games),
           "--concurrency", "1", "--run-id", a.run_id, "--label", "JFR profile", *a.extra]
    proc = subprocess.Popen(cmd, cwd=str(REPO), env=env)
    # The runner hard-kills JVMs that outlive a 3 s grace (no dump on exit), so dump them every 10 s.
    import threading

    import psutil

    jcmd = jfr_tool().parent / ("jcmd.exe" if os.name == "nt" else "jcmd")
    done = threading.Event()

    def dumper() -> None:
        while not done.wait(10):
            try:
                kids = psutil.Process(proc.pid).children(recursive=True)
            except psutil.Error:
                continue
            for k in kids:
                try:
                    cmdline = " ".join(k.cmdline())
                except psutil.Error:
                    continue
                if not any(key in cmdline for key in ("mage.server.Main", "ObserverMain", "BridgeClient", "MultiSeatBridge")):
                    continue
                subprocess.run([str(jcmd), str(k.pid), "JFR.dump", f"filename={out_dir / f'{k.pid}-dump.jfr'}"],
                               capture_output=True, timeout=60)

    t = threading.Thread(target=dumper, daemon=True)
    t.start()
    rc = proc.wait()
    done.set()
    summarise(out_dir)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
