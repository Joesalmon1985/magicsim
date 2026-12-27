"""I-047 skip bench: chosen positions played by four CSI pilots, with the cost of every seat counted.

    .venv\\Scripts\\python.exe scripts\\skip_bench.py --label base [--only flood,army] [--port-base 46000] [--summary-only]

Scenarios: scenarios/skip/*.toml (the line bench's [position.<seat>] sections; ``pilot`` starts the game). Unlike the
line bench every seat is a CSI pilot (goldfish configs, or the interactive ones with mode = "ia"), because I-047 is
about what the *other* seats are asked. Per seat it reports:

* server prompts: decision callbacks the server built and sent to the seat (privileged/server_game_events.jsonl; each one
  also makes the server send a view to the other three seats and the observer);
* decisions (the seat controller's), planning calls (csi_stats m0), skips sent, seconds spent in the pilot;
* for ``expect = "window"``: whether the named card was offered to the named seat on an opponent's turn, and in the end
  step just before its own turn (or used on an opponent's turn before that).

``COMMANDER_LAB_PARAMS`` (for example ``csi_skips=0``) overrides agent parameters for an A/B run on one engine.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
from line_bench import position_text  # noqa: E402
from train_round import config_text, rot  # noqa: E402

SEATS = ["BlueFarm", "Kinnan", "RogThras", "Sisay"]
SEED = 4747


def load(only: str | None) -> list[dict]:
    out = []
    for p in sorted((ROOT / "scenarios" / "skip").glob("*.toml")):
        sc = tomllib.loads(p.read_text(encoding="utf-8"))
        sc["id"] = p.stem
        if only and not any(o in p.stem for o in only.split(",")):
            continue
        out.append(sc)
    return out


def seat_order(sc: dict) -> list[str]:
    """The pilot first; the seat whose window is checked last, so the turn before its own is an opponent's."""
    names = rot(SEATS, SEATS.index(sc["pilot"]))
    last = (sc.get("window") or {}).get("seat")
    if last:
        names = [n for n in names if n != last] + [last]
    return names


def config(sc: dict, out: Path) -> Path:
    names = seat_order(sc)
    pos = out / f"{sc['id']}.txt"
    pos.write_text(position_text(sc, sc["pilot"]), encoding="utf-8")
    text = config_text({"mode": sc.get("mode", "gf"), "games": 1, "concurrency": 1, "run_seed": SEED,
                        "rotate_seats": False, "seat_names": names, "seat_decks": names})
    turns = int(sc.get("max_turns", 8))
    text = "\n".join(f"max_turns = {turns}" if ln.startswith("max_turns") else ln for ln in text.splitlines())
    text = text.replace("[game]\n", f'[game]\nscenario_files = ["{str(pos).replace(chr(92), "/")}"]\n', 1) + "\n"
    cfg = out / f"{sc['id']}.toml"
    cfg.write_text(text, encoding="utf-8")
    return cfg


def run(scs: list[dict], label: str, port_base: int, parallel: int) -> None:
    out = ROOT / "runs" / f"skipbench-{label}"
    out.mkdir(parents=True, exist_ok=True)
    pending, running = list(scs), []
    while pending or running:
        for r in list(running):
            if r[1].poll() is not None:
                r[2].close()
                running.remove(r)
                print(f"{time.strftime('%H:%M:%S')} {r[0]['id']} done (exit {r[1].returncode})", flush=True)
        while pending and len(running) < parallel:
            sc = pending.pop(0)
            idx = next(i for i in range(parallel) if i not in {r[3] for r in running})
            env = dict(os.environ, COMMANDER_LAB_PORT_BASE=str(port_base + 200 * idx),
                       COMMANDER_LAB_GAME_SEEDS=str(SEED))
            env.setdefault("PYTHONHASHSEED", "0")
            env.setdefault("COMMANDER_LAB_DETERMINISTIC", "1")
            log = open(out / f"{sc['id']}.log", "w", encoding="utf-8")
            p = subprocess.Popen([sys.executable, "-m", "commander_lab", "sim", "--config", str(config(sc, out)), "--games",
                                  "1", "--concurrency", "1", "--seed", str(SEED), "--run-id",
                                  f"skipbench-{label}-{sc['id']}"], cwd=ROOT, env=env, stdout=log,
                                 stderr=subprocess.STDOUT)
            running.append((sc, p, log, idx))
        time.sleep(1)


def rows(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.open(encoding="utf-8") if x.strip()] if p.exists() else []


def server_prompts(game: Path) -> tuple[Counter, Counter]:
    """(prompts per seat, priority prompts per seat) the server sent."""
    allp, prio = Counter(), Counter()
    f = game / "privileged" / "server_game_events.jsonl"
    for line in f.open(encoding="utf-8") if f.exists() else ():
        if '"type":"decision"' not in line[:60]:
            continue
        r = json.loads(line)
        allp[r.get("player")] += 1
        if r.get("query_type") == "SELECT":
            prio[r.get("player")] += 1
    return allp, prio


def windows(rs: list[dict], seat: str, card: str) -> Counter:
    n: Counter = Counter()
    for r in rs:
        if r.get("decision_type") != "GAME_SELECT" or r.get("active_player") == seat:
            continue
        hit = [c for c in (r.get("legal") or {}).get("choices") or [] if c.get("name") == card]
        if hit:
            n[str(r.get("step"))] += 1
            if str((r.get("decision") or {}).get("choice")) in {str(c.get("id")) for c in hit}:
                n["used"] += 1
    return n


def summarise(scs: list[dict], label: str) -> list[dict]:
    res = []
    for sc in scs:
        run_dir = ROOT / "runs" / f"skipbench-{label}-{sc['id']}"
        games = sorted(run_dir.glob("20[0-9][0-9]*-g*"))
        if not games or not (games[-1] / "game.json").exists():
            res.append({"id": sc["id"], "result": "ERROR no game record"})
            continue
        g = games[-1]
        meta = json.loads((g / "game.json").read_text(encoding="utf-8"))
        agents = json.loads((g / "agents.json").read_text(encoding="utf-8")) if (g / "agents.json").exists() else {}
        allp, prio = server_prompts(g)
        seats = {}
        for s in meta["seats"]:
            n, i = s["name"], str(s["seat"])
            m0 = ((agents.get(i) or {}).get("csi") or {}).get("m0") or {}
            t = (meta.get("telemetry") or {}).get(i) or {}
            perf = ((meta.get("perf") or {}).get("seats") or {}).get(i) or {}
            seats[n] = {"prompts": allp[n], "priority": prio[n], "decisions": t.get("decisions"),
                        "planning": (m0.get("planning") or {}).get("total"),
                        "planning_own_wait": (m0.get("planning") or {}).get("own_wait"),
                        "skips": (m0.get("skips") or {}).get("total", 0), "agent_s": perf.get("agent_s")}
        won = meta.get("winner")
        row = {"id": sc["id"], "game": str(g.relative_to(ROOT / "runs")), "winner": won, "turns": meta.get("turns"),
               "status": meta.get("termination_reason"), "active_s": (meta.get("perf") or {}).get("active_s"),
               "seats": seats, "total": {k: sum(int(v[k] or 0) for v in seats.values())
                                         for k in ("prompts", "decisions", "planning", "skips")}}
        if sc["expect"] == "win":
            row["result"] = "PASS" if won == sc["pilot"] else "FAIL"
        else:
            w = sc["window"]
            seat = next(s["seat"] for s in meta["seats"] if s["name"] == w["seat"])
            n = windows(rows(g / "decisions" / f"seat{seat}.jsonl"), w["seat"], w["card"])
            row["windows"] = dict(n)
            # used on an opponent's turn, or offered (with end_step: in an opponent's end step as well)
            ok = n["used"] > 0 or sum(n.values()) > 0 and (not w.get("end_step") or n["END_TURN"] > 0)
            row["result"] = "PASS" if ok else "FAIL" + (" (no end-step window)" if sum(n.values()) else " (never offered)")
        res.append(row)
    return res


def table(res: list[dict]) -> str:
    L = ["| Scenario | Result | Winner (turn) | Server prompts | Decisions | Planning calls | Skips | Active s | Per seat: prompts / decisions / planning / skips |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in res:
        if "seats" not in r:
            L.append(f"| {r['id']} | {r['result']} | | | | | | | |")
            continue
        t = r["total"]
        per = "; ".join(f"{n} {s['prompts']}/{s['decisions']}/{s['planning']}/{s['skips']}" for n, s in r["seats"].items())
        extra = f" {r['windows']}" if "windows" in r else ""
        L.append(f"| {r['id']} | {r['result']}{extra} | {r['winner']} ({r['turns']}) | {t['prompts']} | {t['decisions']} | "
                 f"{t['planning']} | {t['skips']} | {r['active_s']} | {per} |")
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", required=True)
    ap.add_argument("--only")
    ap.add_argument("--port-base", type=int, default=46000)
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--summary-only", action="store_true")
    a = ap.parse_args()
    scs = load(a.only)
    if not a.summary_only:
        run(scs, a.label, a.port_base, a.parallel)
    res = summarise(scs, a.label)
    (ROOT / "runs" / f"skipbench-{a.label}").mkdir(exist_ok=True)
    (ROOT / "runs" / f"skipbench-{a.label}" / "report.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    text = table(res)
    (ROOT / "runs" / f"skipbench-{a.label}" / "report.md").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
