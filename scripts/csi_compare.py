"""Compare goldfish runs of CSI-001 and the frozen reference (brief sections 15-17) as Markdown.

    .\\.venv\\Scripts\\python.exe scripts\\csi_compare.py --ref ref-dev40 --csi csi-dev40a [--out file.md]

Each --ref/--csi value is a goldfish_gate label (several may be given, comma-separated, and are pooled). Reads only
the local runs directory; the output is meant to be committed.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__import__("os").environ.get("COMMANDER_LAB_ROOT") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(ROOT / "scripts"))

import goldfish_gate  # noqa: E402
from goldfish_gate import summarise  # noqa: E402
from pilot_report import game_report  # noqa: E402

goldfish_gate.ROOT = ROOT                     # read the runs of the checkout named by COMMANDER_LAB_ROOT

PILOT = "BlueFarm"
LIMIT = 10


def _rows(gdir: Path, seat: int) -> list[dict]:
    p = gdir / "decisions" / f"seat{seat}.jsonl"
    return [json.loads(l) for l in p.open(encoding="utf-8")] if p.exists() else []


def _details(r: dict) -> dict:
    p = r.get("plan")
    if isinstance(p, str):
        try:
            return json.loads(p)
        except json.JSONDecodeError:
            return {}
    return p if isinstance(p, dict) else {}


def breach_method(rows: list[dict]) -> str | None:
    """A win whose last turn ran the Underworld Breach loop (the gate's classifier names only the finishing line)."""
    if not rows:
        return None
    last = rows[-1].get("turn")
    text = " ".join(str(r.get("rationale") or "") for r in rows if r.get("turn") == last)
    if "Brain Freeze on ourselves" in text:
        return "Breach loop (Lion's Eye Diamond + Brain Freeze, Oracle)"
    if "[breach_loop]" in text or "escape Thassa's Oracle" in text:
        return "Breach (escape)"
    m = re.findall(r"\[csi\] verified win(?: this turn)? \(([^)]+)\)", text)
    if m:
        return f"CSI verified: {m[-1]}"
    return None


def game_metrics(gdir: Path, row: dict) -> dict:
    seat = row.get("seat", 0)
    rows = _rows(gdir, seat)
    own = []
    first_ready = first_verified = None
    for r in rows:
        if r.get("active_player") == PILOT and r["turn"] not in own:
            own.append(r["turn"])
        n = own.index(r["turn"]) + 1 if r["turn"] in own else None
        d = _details(r)
        pl = d.get("plan") or {}
        if first_ready is None and isinstance(pl, dict) and pl.get("stage") == "ready" and n:
            first_ready = n
        c = d.get("csi") or {}
        if first_verified is None and isinstance(c, dict) and (c.get("value") or 0) >= 900 and n:
            first_verified = n
    try:
        rep = game_report(gdir, PILOT)
    except Exception:  # noqa: BLE001
        rep = {"mulligans": None, "tutors": [], "turns": {}}
    hand4 = None
    turns = rep.get("turns") or {}
    if len(turns) >= 4:
        hand4 = turns[sorted(turns)[3]].get("hand")
    lat = [r.get("latency_ms") for r in rows if isinstance(r.get("latency_ms"), (int, float))]
    g = json.loads((gdir / "game.json").read_text(encoding="utf-8")) if (gdir / "game.json").exists() else {}
    opp = first_verified or first_ready
    if row.get("result") == "PASS":
        bm = breach_method(rows)
        if bm:
            row["method"] = bm
    return {"first_ready": first_ready, "first_verified": first_verified, "opportunity": opp,
            "mulligans": rep.get("mulligans"), "tutors": [f"{t['card']}->{t['target']}" for t in rep.get("tutors", [])],
            "hand_own4": hand4, "latency": lat, "duration": g.get("duration_s")}


def collect(labels: list[str]) -> list[dict]:
    out = []
    for label in labels:
        rows = summarise(label, ["bluefarm"], LIMIT)["bluefarm"]
        run_dir = ROOT / "runs" / f"gate-{label}-bluefarm"
        # one run_result.json, or one per shard of a parallel batch
        rrs = sorted(run_dir.glob("run_result*.json"))
        llm = sum(int(json.loads(r.read_text(encoding="utf-8")).get("llm_requests") or 0) for r in rrs) \
            if rrs else None
        for row in rows:
            gdir = run_dir / row["game"]
            m = game_metrics(gdir, row) if (gdir / "game.json").exists() else {}
            row.update(m, llm=llm, label=label)
            out.append(row)
    return out


def summary(games: list[dict]) -> dict:
    n = len(games)
    started = [g for g in games if g.get("why") != "no game record" and "session" not in str(g.get("why"))]
    wins = [g for g in games if g["result"] == "PASS"]
    turns = sorted(g["own_turns"] for g in wins)
    cum = {t: sum(1 for x in turns if x <= t) for t in range(1, LIMIT + 1)}
    lost = [g for g in games if "lost the game" in str(g.get("why"))]
    opp = [g for g in games if g.get("opportunity")]
    conv = [g for g in opp if g["result"] == "PASS"]
    lat = [x for g in games for x in (g.get("latency") or [])]
    dur = [g["duration"] for g in games if g.get("duration")]
    tut = Counter(t for g in games for t in (g.get("tutors") or []))
    mull = Counter(g.get("mulligans") for g in games if g.get("mulligans") is not None)
    hand4 = [g["hand_own4"] for g in games if isinstance(g.get("hand_own4"), int)]
    return {"games": n, "started": len(started), "wins": len(wins), "median": statistics.median(turns) if turns else None,
            "cum": cum, "methods": Counter(g.get("method") for g in wins), "lost": len(lost),
            "opportunities": len(opp), "converted": len(conv),
            "first_opp": Counter(g["opportunity"] for g in opp),
            "missed": [g["game"][-8:] for g in opp if g["result"] != "PASS"],
            "latency_mean": statistics.mean(lat) if lat else None,
            "latency_p95": sorted(lat)[int(0.95 * (len(lat) - 1))] if lat else None,
            "games_per_hour": 3600 / statistics.mean(dur) if dur else None, "tutors": tut, "mulligans": mull,
            "hand_own4": statistics.mean(hand4) if hand4 else None,
            "llm": sorted({g.get("llm") for g in games})}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return ((c - r) / d, (c + r) / d)


def render(named: list[tuple[str, dict]]) -> str:
    pct = lambda k, n: f"{100 * k / n:.0f}%" if n else "-"  # noqa: E731
    head = "| Metric | " + " | ".join(n for n, _ in named) + " |"
    sep = "|---|" + "---|" * len(named)
    lines = [head, sep]

    def row(label, fn):
        lines.append(f"| {label} | " + " | ".join(fn(s) for _n, s in named) + " |")

    row("Games (started)", lambda s: f"{s['games']} ({s['started']})")
    row("Won within 10 own turns", lambda s: f"{s['wins']} ({pct(s['wins'], s['games'])}; 95% CI "
        f"{100 * wilson(s['wins'], s['games'])[0]:.0f}-{100 * wilson(s['wins'], s['games'])[1]:.0f}%)")
    row("Median winning turn", lambda s: str(s["median"]))
    for t in (3, 4, 5, 6, 7, 8, 9, 10):
        row(f"Won by own turn {t}", lambda s, t=t: f"{s['cum'][t]} ({pct(s['cum'][t], s['games'])})")
    row("Win methods", lambda s: ", ".join(f"{k} {v}" for k, v in s["methods"].most_common()))
    row("Games with a recognised winning opportunity", lambda s: str(s["opportunities"]))
    row("Converted", lambda s: f"{s['converted']}/{s['opportunities']} ({pct(s['converted'], s['opportunities'])})")
    row("First opportunity (own turn: games)", lambda s: ", ".join(f"T{k}:{v}" for k, v in sorted(s["first_opp"].items())))
    row("Missed opportunities", lambda s: ", ".join(s["missed"]) or "none")
    row("Self-inflicted losses", lambda s: str(s["lost"]))
    row("Mulligans (count: games)", lambda s: ", ".join(f"{k}:{v}" for k, v in sorted(s["mulligans"].items())))
    row("Hand size at own turn 4 (mean)", lambda s: f"{s['hand_own4']:.1f}" if s["hand_own4"] else "-")
    row("Decision latency mean / p95 (ms)", lambda s: f"{s['latency_mean']:.1f} / {s['latency_p95']:.1f}"
        if s["latency_mean"] is not None else "-")
    row("Games per hour (game time only)", lambda s: f"{s['games_per_hour']:.0f}" if s["games_per_hour"] else "-")
    row("LLM requests", lambda s: ", ".join(str(x) for x in s["llm"]))
    lines.append("")
    for n, s in named:
        lines.append(f"Top tutor choices, {n}: " + ", ".join(f"{k} ({v})" for k, v in s["tutors"].most_common(8)))
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--csi", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    named = [("Reference", summary(collect(a.ref.split(",")))), ("CSI-001", summary(collect(a.csi.split(","))))]
    text = render(named)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
