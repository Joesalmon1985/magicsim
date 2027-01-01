"""Each specialist against D on the same deals (docs/briefs/specialist-parity-1jan.md; played by train_round.py --layout parity).

    python scripts/parity_report.py tr-p01 [--versions AQ] [--runs runs] [--judge 4] [--out figures.json]

A game that crashed, hung, was drawn or reached a limit has ended and is one the seat did not win; its reason is counted. Speed is told as the share of ALL
games won by the seat's own turn N, so that a pilot which wins seldom but early is not called fast. A deal counts once all versions have ended it.
``--judge N``: one and the same planner (this tree's) says for every pilot on which own turns a certain win was there, in N processes."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from duel_report import by_chance, result, spread  # noqa: E402
from focal_report import figures, head, judged_in_time, quantile, row, share, wilson  # noqa: E402

BY_TURN = (2, 3, 4, 5, 6, 8, 10)
RESOURCES = (3, 5)                                         # own turns at whose end permanents, lands and hand are counted
MARGIN = 5.0                                               # points: the first proposal for non-inferiority
Game = dict[str, Any]


def own_turns(folder: str, seat: int, name: str) -> dict[str, Any]:
    """The seat's own turns, and what it had at the last question of some of them."""
    turns: list[int] = []
    had: dict[int, dict[str, int]] = {}
    for line in open(Path(folder) / "decisions" / f"seat{seat}.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r.get("active_player") != name or not isinstance(r.get("turn"), int):
            continue
        if r["turn"] not in turns:
            turns.append(r["turn"])
        me = next((b for b in (r.get("observation") or {}).get("board") or [] if b.get("name") == name), None)
        if me and len(turns) in RESOURCES:
            field = me.get("battlefield") or []
            had[len(turns)] = {"permanents": len(field), "mana sources": sum(any("Add {" in x or "Add one mana" in x for x in c.get("rules") or []) for c in field),
                               "hand": me.get("hand_size", me.get("hand_count", 0)) or 0}
    return {"own_turns": turns, "had": had}


def measured(job: tuple[str, int, str]) -> Game:
    f = figures(job)
    return f | own_turns(*job)


def told(sets: list[dict[str, Game]], versions: str) -> tuple[list[str], dict[str, Any]]:
    """The figures of one group of deals."""
    out, data = [], {}
    n = len(sets)
    out += head("", *versions)
    rows = [("wins", lambda g: g["win"])] + [(f"won by own turn {t}", lambda g, t=t: g["win"] and g["at"] <= t) for t in BY_TURN]
    for name, f in rows:
        k = {v: sum(bool(f(s[v])) for s in sets) for v in versions}
        data[name] = k
        out.append(row(name, *(share(k[v], n) for v in versions)))
    ends = {v: Counter(s[v]["why"] if not s[v]["win"] and s[v]["winner"] is None else "won" if s[v]["win"] else "another won" for s in sets) for v in versions}
    out.append(row("games nobody won", *(", ".join(f"{k} {c}" for k, c in ends[v].items() if k not in ("won", "another won")) or "0" for v in versions)))
    for name, key in (("certain wins begun", "sure"), ("begun and not won", "missed_n"), ("answers refused", "refused by the engine"), ("unplanned questions", "unplanned"),
                      ("own spells countered", "own spells countered"), ("spells of others countered", "spells of others we countered")):
        out.append(row(name, *(sum(s[v].get(key) or 0 for s in sets) for v in versions)))
    for t in RESOURCES:
        for what in ("mana sources", "permanents"):
            out.append(row(f"{what}, own turn {t}", *(f"{spread([s[v]['had'][t][what] for s in sets if t in s[v].get('had', {})])[0]:.1f}" for v in versions)))
    ms = {v: [x for s in sets for x in s[v].get("ms", ())] for v in versions}
    out.append(row("thinking, s a game", *(f"{sum(ms[v]) / 1000 / n:.1f}" for v in versions)))
    out.append(row("one decision, ms: median, 99 %", *(f"{quantile(ms[v], .5):.0f}, {quantile(ms[v], .99):.0f}" for v in versions)))
    if any("ready" in s[v] for s in sets for v in versions):
        ready = {v: [s for s in sets if s[v].get("ready")] for v in versions}
        out.append(row("games with a certain win on an own turn (same judge)", *(share(len(ready[v]), n) for v in versions)))
        out.append(row("of these won", *(share(sum(s[v]["win"] for s in ready[v]), len(ready[v])) for v in versions)))
        out.append(row("not judged", *(sum(bool(s[v].get("judge_failed")) for s in sets) for v in versions)))
    return out, data


def matched(sets: list[dict[str, Game]], a: str, b: str) -> list[Any]:
    up, down = sum(s[b]["win"] and not s[a]["win"] for s in sets), sum(s[a]["win"] and not s[b]["win"] for s in sets)
    mean, error = spread([100.0 * (s[b]["win"] - s[a]["win"]) for s in sets])
    fast = sum(s[a]["win"] and s[b]["win"] and s[b]["at"] < s[a]["at"] for s in sets), sum(s[a]["win"] and s[b]["win"] and s[a]["at"] < s[b]["at"] for s in sets)
    low = mean - 1.645 * error
    return [down, up, f"{by_chance(up, down):.2f}", f"{mean:+.0f} ± {error:.0f}", "yes" if low > -MARGIN else "not shown", f"{fast[0]} / {fast[1]}"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rounds", nargs="+", help="the first round, then rounds of the same deals with other versions")
    ap.add_argument("--versions", default="AQ")
    ap.add_argument("--runs", type=Path, default=Path("runs"))
    ap.add_argument("--judge", type=int, default=0)
    ap.add_argument("--processes", type=int, default=4)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    games = [result(a.runs, g) for r in a.rounds for g in json.loads((a.runs / r / "manifest.json").read_text(encoding="utf-8"))["games"] if g["version"] in a.versions]
    for g in games:
        g["deck"] = g["seats"][g["focal"]]
        g["win"] = g["winner"] == g["deck"]
    played = [g for g in games if g["state"] == "played"]
    jobs = [(g["dir"], g["focal"], g["deck"]) for g in played]
    with ProcessPoolExecutor(a.processes) as pool:
        for g, f in zip(played, pool.map(measured, jobs, chunksize=4)):
            g.update({k: v for k, v in f.items() if k not in ("dir", "seat", "won")}, missed_n=len(f["missed"]), at=len(f["own_turns"]))
    if a.judge:
        with ThreadPoolExecutor(a.judge) as threads:
            for g, f in zip(played, threads.map(judged_in_time, jobs)):
                g.update(ready=f["ready"], judge_failed=f["judge_failed"])
    by: dict[str, dict[str, Game]] = defaultdict(dict)
    for g in games:
        if g["state"] != "open":
            by[g["deal"]][g["version"]] = g
    sets = [s for s in by.values() if set(s) == set(a.versions)]
    print(f"{len(sets)} of {len({g['deal'] for g in games})} deals finished by all of {', '.join(a.versions)}.\n")
    decks = sorted({s[a.versions[0]]["deck"] for s in sets})
    figures_out: dict[str, Any] = {}
    print("\n".join(head("focal deck", "deals", *(f"{v} wins" for v in a.versions), *(f"{v} likely %" for v in a.versions))))
    for deck in [*decks, "all"]:
        part = [s for s in sets if deck in ("all", s[a.versions[0]]["deck"])]
        k = [sum(s[v]["win"] for s in part) for v in a.versions]
        print(row(deck, len(part), *k, *(wilson(x, len(part)) for x in k)))
    for v in a.versions[1:]:
        print(f"\n{a.versions[0]} and {v}, the same deals:\n")
        print("\n".join(head("deck", "mode", f"only {a.versions[0]} won", f"only {v} won", "chance between equals", "difference, points", f"at most {MARGIN:.0f} points worse", f"both won: {v} / {a.versions[0]} earlier")))
        for deck in decks:
            for mode in ("ia", "gf"):
                part = [s for s in sets if s[v]["deck"] == deck and s[v]["mode"] == mode]
                if part:
                    print(row(deck, {"ia": "interactive", "gf": "goldfish"}[mode], *matched(part, a.versions[0], v)))
    for deck in decks:
        for mode in ("ia", "gf"):
            part = [s for s in sets if s[a.versions[0]]["deck"] == deck and s[a.versions[0]]["mode"] == mode]
            if part:
                lines, figures_out[f"{deck} {mode}"] = told(part, a.versions)
                print(f"\n### {deck}, {'interactive' if mode == 'ia' else 'goldfish'}, {len(part)} deals\n\n" + "\n".join(lines))
    if a.out:
        a.out.write_text(json.dumps({"figures": figures_out, "games": [{k: g.get(k) for k in ("deal", "version", "deck", "mode", "seeds", "state", "win", "winner", "why", "at", "turns", "dir",
                                     "missed", "ready", "judge_failed")} for g in games]}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
