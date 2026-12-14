"""SCS-001 performance and influence measurement: replay recorded competitive decisions offline, SCS off vs on.

For every recorded decision of a competitive seat (runs with full recording: decisions/seat<i>.jsonl), the same
seat-visible request is fed to two fresh CCA-001 agents, one with ``scs_enabled = 0`` and one with
``scs_enabled = 1``. Reports per-decision agent latency for both, the difference, SCS activation frequency,
recommendations generated, decisions that differ, process memory of the registry, and an estimated games/hour
impact using the measured decisions per game.

    python scripts/staple_perf.py <run dir or game dir> [...] [--json docs/staple/perf.json] [--repeat 1]

No engine is started; this measures the agent alone (the engine-side cost of SCS is zero: it adds no requests).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from agent_replay import request_from_row  # noqa: E402
from commander_lab.agents.competitive import CompetitivePlayer  # noqa: E402
from commander_lab.agents.generalist.core import AgentConfig  # noqa: E402
from commander_lab.catalogue import Catalogue  # noqa: E402
from commander_lab.deterministic import try_resolve  # noqa: E402
from commander_lab.players.base import SeatInfo  # noqa: E402


def game_dirs(paths: list[str]) -> list[Path]:
    out = []
    for p in map(Path, paths):
        if (p / "game.json").exists():
            out.append(p)
        else:
            out += sorted(d for d in p.iterdir() if (d / "game.json").exists() and (d / "decisions").exists())
    return out


def make(seat: dict, game: dict, i: int, scs: bool, cat: Catalogue) -> CompetitivePlayer:
    cfg = AgentConfig.load(ROOT / "configs/agents/cca-001.toml")
    cfg.params["scs_enabled"] = 1.0 if scs else 0.0
    if scs:
        staple = AgentConfig.load(ROOT / "configs/agents/staple-v1.toml")
        for k, v in staple.params.items():
            cfg.params.setdefault(k, v)
    p = CompetitivePlayer(config=cfg, catalogue=cat)
    p.on_game_start(SeatInfo(game_id=game["game_id"], seat=i, name=seat["name"], commander=seat.get("commander") or "",
                             decklist=seat.get("decklist") or [], deck_name=seat.get("deck_name") or "",
                             opponents=[]))
    return p


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--catalogue", default=str(ROOT / "data/catalogue/lab-decks-v1.json"))
    a = ap.parse_args()
    cat = Catalogue.load(a.catalogue)
    tracemalloc.start()
    m0 = tracemalloc.get_traced_memory()[0]
    from commander_lab.agents.staple import build_registry
    reg = build_registry()
    reg_bytes = tracemalloc.get_traced_memory()[0] - m0
    tracemalloc.stop()
    tot = {"decisions": 0, "off_s": 0.0, "on_s": 0.0, "differ": 0, "activations": 0, "recommendations": 0,
           "scs_ms": 0.0, "games": 0, "errors": {}}
    examples = []
    per_game = []
    for g in game_dirs(a.paths):
        game = json.loads((g / "game.json").read_text(encoding="utf-8"))
        tot["games"] += 1
        n_game = 0
        for i, seat in enumerate(game["seats"]):
            f = g / "decisions" / f"seat{i}.jsonl"
            if seat.get("type") != "competitive" or not f.exists():
                continue
            off, on = make(seat, game, i, False, cat), make(seat, game, i, True, cat)
            for line in f.open(encoding="utf-8"):
                row = json.loads(line)
                req = request_from_row(row)
                if try_resolve(req) is not None:
                    continue
                t0 = time.perf_counter()
                d_off = off.decide(req)
                t1 = time.perf_counter()
                d_on = on.decide(req)
                t2 = time.perf_counter()
                tot["off_s"] += t1 - t0
                tot["on_s"] += t2 - t1
                tot["decisions"] += 1
                n_game += 1
                if d_off.params != d_on.params:
                    tot["differ"] += 1
                    if len(examples) < 40:
                        examples.append({"game": g.name, "seat": seat["name"], "turn": row.get("turn"),
                                         "message": (row.get("message") or "")[:100], "off": d_off.params,
                                         "on": d_on.params, "off_why": d_off.rationale[:160],
                                         "on_why": d_on.rationale[:200]})
            st = on.memory.__dict__.get("scs_stats") or {}
            tot["activations"] += st.get("activations", 0)
            tot["recommendations"] += st.get("recommendations", 0)
            tot["scs_ms"] += st.get("time_ms", 0.0)
            for k, v in (st.get("errors") or {}).items():
                tot["errors"][k] = tot["errors"].get(k, 0) + v
        per_game.append(n_game)
    n = max(1, tot["decisions"])
    off_ms, on_ms = tot["off_s"] / n * 1000, tot["on_s"] / n * 1000
    dpg = sum(per_game) / max(1, len(per_game))
    res = {"games": tot["games"], "decisions": tot["decisions"], "registry_advisers": len(reg),
           "registry_bytes": reg_bytes, "off_ms_per_decision": round(off_ms, 3), "on_ms_per_decision": round(on_ms, 3),
           "added_ms_per_decision": round(on_ms - off_ms, 3),
           "scs_specialist_ms_per_decision": round(tot["scs_ms"] / n, 3),
           "activation_rate": round(tot["activations"] / n, 3),
           "recommendations_per_decision": round(tot["recommendations"] / n, 3),
           "decisions_changed": tot["differ"], "changed_rate": round(tot["differ"] / n, 4),
           "decisions_per_game_replayed": round(dpg, 1),
           "added_agent_seconds_per_game": round((on_ms - off_ms) * dpg / 1000, 3),
           "errors": tot["errors"], "examples": examples}
    print(json.dumps({k: v for k, v in res.items() if k != "examples"}, indent=1))
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
