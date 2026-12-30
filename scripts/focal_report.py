"""One seat in three versions: what the matched games show (docs/architecture-review/THREE-WAY.md; played by train_round.py --layout focal).

    python scripts/focal_report.py tr-f01 [--runs runs] [--blocks 3] [--judge 3] [--out figures.json]

Compared are whole sets only: a deal counts once all three of its games have ended. A game that crashed, hung or reached the turn limit has
ended and is a game the seat did not win, with its reason; games not played are named and counted. ``--judge N``: also ask one and the same planner
(this tree's) at the start of each of the seat's own turns whether a certain win is there, in N processes. So readiness is
measured alike for old and new pilots, and not by what each says of itself."""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing
import re
import statistics as st
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from duel_report import by_chance, result, seat_figures, spread  # noqa: E402

NAMES = {"A": "old pilot", "B": "new, before the repairs", "C": "new, repaired"}
PAIRS = (("A", "B"), ("B", "C"), ("A", "C"))
HITS = ("own spells countered", "of these in our turn", "spells of others we countered")
CAST = re.compile(r"(\S+) casts (.+?)(?: from | targeting | with |$)")
STOPPED = re.compile(r"(.+?)\s+is countered by (.+?)$")
WORD = re.compile(r"<[^>]*>|\s*\[[0-9a-f]+\]")


def table_figures(folder: str, seat: int, name: str) -> dict[str, Any]:
    """From the engine's own log, alike for every pilot: what the seat cast in the turns of others, and which of its spells were countered."""
    active, away, ours, mine = None, 0, 0, 0
    by: dict[str, str] = {}                                # who cast the spell of this name last
    hit: Counter = Counter()
    for line in open(Path(folder) / "privileged" / "server_game_events.jsonl", encoding="utf-8"):
        e = json.loads(line)
        active = e.get("active_player") or active if e["type"] in ("turn_change", "phase_change") else active
        said = WORD.sub("", str(e.get("message") or ""))
        if e["type"] != "game_action":
            continue
        if cast := CAST.match(said):
            by[cast[2].strip()] = cast[1]
        if stop := STOPPED.match(said):
            victim, stopper = by.get(stop[1].strip()), by.get(stop[2].strip())
            hit["own spells countered"] += victim == name and stopper != name
            hit["of these in our turn"] += victim == name and stopper != name and active == name
            hit["spells of others we countered"] += stopper == name and victim != name
        if said.startswith(f"{name} casts "):
            mine += 1
            away += active not in (None, name)
        elif " casts " in said and active == name:
            ours += 1                                      # others act in our turn
    return {"casts": mine, "casts_in_others_turns": away, "others_cast_in_ours": ours, **{k: hit[k] for k in HITS}}


def errors(folder: str, seat: int) -> dict[str, int]:
    out: Counter = Counter()
    for line in open(Path(folder) / "decisions" / f"seat{seat}.jsonl", encoding="utf-8"):
        r = json.loads(line)
        out["refused by the engine"] += bool(r.get("engine_error")) or not r.get("accepted", True)
        out["invalid answers"] += len(r.get("invalid_attempts") or ())
        out["fallback answers"] += r.get("source") == "fallback"
    return dict(out)


def figures(job: tuple[str, int, str]) -> dict[str, Any]:
    f = seat_figures(job)
    ms = f.pop("ms")
    return f | table_figures(*job) | errors(job[0], job[1]) | {"ms": [round(x, 1) for x in ms]}


def judged(job: tuple[str, int, str]) -> dict[str, Any]:
    """The seat's own turns in whose first main phase, with nothing on the stack, a certain win is there."""
    sys.path[:0] = [str(ROOT / "docs/architecture-review/rca/scripts")]
    sys.argv = ["", "runs", "", "1", "1"]                  # find_or_value reads them as it is loaded
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request

    from commander_lab.pilot.tactics import plans
    folder, seat, name = job
    q, _ = pilot(Path(folder), seat)
    asked, ready, sound, failed = 0, [], [], ""
    turns: list[int] = []
    try:
        for line in open(Path(folder) / "decisions" / f"seat{seat}.jsonl", encoding="utf-8"):
            r = json.loads(line)
            state = q.memory.see(request(r), frozenset())
            if r["active_player"] != name or not isinstance(r["turn"], int):
                continue
            if r["turn"] not in turns:
                turns.append(r["turn"])
            if len(sound) == len(turns) or not r["message"].startswith("Play") or state is None or state.stack or not state.main_phase:
                continue
            while len(sound) < len(turns) - 1:
                sound.append(None)                         # a turn without such a question
            asked += 1
            win = any(p.certain and p.after.won for p in plans(state, q.deck))
            sound.append(win)
            if win:
                ready.append(len(turns))
    except Exception as exc:                               # the judge could not read this game: said, not hidden
        failed = f"{type(exc).__name__}: {exc}"[:200]
    return {"dir": folder, "own_turns": len(turns), "asked": asked, "ready": ready, "judge_failed": failed}


def told(job: tuple[str, int, str], pipe: Any) -> None:
    pipe.send(judged(job))


def judged_in_time(job: tuple[str, int, str], limit: float = 100.0) -> dict[str, Any]:
    """One slow position must not hold up the report: the judge gets so many seconds a game, and a game not judged is counted as such."""
    here, there = multiprocessing.Pipe(duplex=False)
    p = multiprocessing.Process(target=told, args=(job, there))
    p.start()
    try:
        if here.poll(limit):
            return here.recv()
    except EOFError:
        pass
    finally:
        p.kill()
        p.join()
    return {"dir": job[0], "own_turns": 0, "asked": 0, "ready": [], "judge_failed": "too slow"}


# ---- reckoning -----------------------------------------------------------------------------------------------------------
def wilson(k: int, n: int) -> str:
    if not n:
        return "-"
    z, p = 1.96, k / n
    mid, half = (p + z * z / 2 / n) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / (1 + z * z / n)
    return f"{100 * (mid - half):.0f} to {100 * (mid + half):.0f}"


def row(*cells: Any) -> str:
    return "| " + " | ".join(map(str, cells)) + " |"


def head(*cells: str) -> list[str]:
    return [row(*cells), row(*("---" for _ in cells))]


def share(k: int, n: int) -> str:
    return f"{k} of {n} ({100 * k / n:.0f} %)" if n else "-"


def quantile(xs: list[float], q: float) -> float:
    return sorted(xs)[min(len(xs) - 1, int(q * len(xs)))] if xs else math.nan


def compared(sets: list[dict[str, dict[str, Any]]], one: str, two: str) -> dict[str, Any]:
    up = [s for s in sets if s[two]["win"] and not s[one]["win"]]
    down = [s for s in sets if s[one]["win"] and not s[two]["win"]]
    mean, error = spread([float(s[two]["win"]) - float(s[one]["win"]) for s in sets])
    return {"gained": len(up), "lost": len(down), "mean": mean, "error": error, "chance": by_chance(len(up), len(down)),
            "up": [s[two]["deal"] for s in up], "down": [s[two]["deal"] for s in down]}


def written(round_id: str, m: dict[str, Any], games: list[dict[str, Any]], judge: bool) -> tuple[list[str], dict[str, Any]]:
    deals: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for g in games:
        deals[g["deal"]][g["version"]] = g
    begun = [d for d in deals.values() if any(g["state"] != "open" for g in d.values())]
    sets = [d for d in deals.values() if all(g["state"] != "open" for g in d.values())]
    decks = sorted({s["A"]["deck"] for s in sets})
    out = [f"# {round_id}: figures", "", f"Made by `scripts/focal_report.py {round_id}` from the records of the games. Commit that played: `{m.get('played_by')}`.", "",
           f"- Sets planned: {len(deals)}. Whole sets: **{len(sets)}** ({3 * len(sets)} games). Begun but not whole: {len(begun) - len(sets)}. Never begun: {len(deals) - len(begun)}.",
           *(f"  - not whole, left out of every table below: {d['A']['deal']} (played: {', '.join(v for v in 'ABC' if d[v]['state'] != 'open')})" for d in begun if d not in sets)]
    odd = [g for s in sets for g in s.values() if g["state"] == "lost" or g["winner"] is None]
    out += [f"- Games among them without a winner (they count as not won): {len(odd)}." if odd else "- Every one of these games had a winner.",
            *(f"  - {g['cell']}: {g['state']}, {g['why']}" for g in odd), ""]
    total: dict[str, Any] = {"sets": len(sets)}
    out += ["## Wins of the compared seat", "", "Four equal pilots would win 25 % each.", "", *head("Version", "Won", "95 % range")]
    for v in "ABC":
        k = sum(s[v]["win"] for s in sets)
        total[v] = k
        out.append(row(f"{v}: {NAMES[v]}", share(k, len(sets)), wilson(k, len(sets)) + " %"))
    out += ["", "## Matched: the same deal, one version against another", "",
            "Range: the change of the win rate, 95 %. Chance: how often two equal pilots would differ at least so much.", "",
            *head("From, to", "Wins gained", "Wins lost", "Change in points", "Range", "Chance")]
    for a, b in PAIRS:
        c = total[a + b] = compared(sets, a, b)
        out.append(row(f"{a} to {b}", c["gained"], c["lost"], f"{100 * c['mean']:+.0f}", f"{100 * (c['mean'] - 1.96 * c['error']):+.0f} to {100 * (c['mean'] + 1.96 * c['error']):+.0f}", f"{c['chance']:.2f}"))
    for title, key, values in (("deck", "deck", decks), ("table of the other three", "tables", ["old", "mix", "new"])):
        out += ["", f"## By {title}", "", *head(title.split()[0].capitalize(), "Sets", "A", "B", "C", "B to C: gained, lost", "A to C: gained, lost")]
        for x in values:
            part = [s for s in sets if s["A"][key] == x]
            bc, ac = compared(part, "B", "C"), compared(part, "A", "C")
            out.append(row(x, len(part), *(sum(s[v]["win"] for s in part) for v in "ABC"), f"{bc['gained']}, {bc['lost']}", f"{ac['gained']}, {ac['lost']}"))
    of = lambda v: [s[v]["f"] for s in sets if s[v].get("f")]                                                          # noqa: E731
    out += ["", "## Turn of victory", "", "Own turns of the seat, in the games it won.", "", *head("Version", "Wins", "Median", "Earliest", "Latest", "Mean")]
    for v in "ABC":
        t = [f["turn"] for f in of(v) if f["won"]]
        out.append(row(v, len(t), *((st.median(t), min(t), max(t), f"{st.mean(t):.1f}") if t else "----")))
    both = [(s["A"]["f"]["turn"], s["C"]["f"]["turn"]) for s in sets if s["A"]["win"] and s["C"]["win"]]
    out += ["", f"In the {len(both)} deals that A and C both won, C won {st.mean(c - a for a, c in both):+.1f} own turns later (minus: earlier)." if both else ""]
    if judge:
        out += ["", "## Readiness and conversion", "",
                "At the first main phase of each own turn the same planner (this tree's) was asked whether a certain win is there. It knows only what the seat could see. "
                "It is the planner of version C, so it may overlook wins that A plays; turns that only become winning later in the turn are not in it.", "",
                *head("Version", "Games ever ready", "First ready turn, median", "Turns ready", "Of these won in that turn", "Ready games won in the end", "Won without ever being ready", "Not judged")]
        for v in "ABC":
            fs = [f for f in of(v) if not f.get("judge_failed")]
            ever = [f for f in fs if f["ready"]]
            n = sum(len(f["ready"]) for f in fs)
            hit = sum(f["won"] and f["turn"] in f["ready"] for f in fs)
            out.append(row(v, share(len(ever), len(fs)), st.median(f["ready"][0] for f in ever) if ever else "-", n, share(hit, n), share(sum(f["won"] for f in ever), len(ever)),
                           sum(f["won"] and not f["ready"] for f in fs), len(sets) - len(fs)))
    out += ["", "## Failures", "", "Interface: what the engine refused, invalid answers, fallback answers. Tactical: turns in which the pilot itself had begun a win it held for certain, "
            "and did not win. Each pilot is measured by its own claim there: the old one claims less.", "",
            *head("Version", "Questions", "Refused", "Invalid", "Fallback", "Questions without a plan", "Own win begun, turns", "Of these not won")]
    for v in "ABC":
        fs = of(v)
        out.append(row(v, sum(f["prompts"] for f in fs), sum(f["refused by the engine"] for f in fs), sum(f["invalid answers"] for f in fs), sum(f["fallback answers"] for f in fs),
                       sum(f["unplanned"] for f in fs) if v != "A" else "not recorded", sum(f["sure"] for f in fs), sum(len(f["missed"]) for f in fs)))
    out += ["", "## Interaction and protection", "", "From the engine's log, a game.", "", *head("Version", "Spells cast", "Of these in turns of others", "Spells of others in our turns", *(x.capitalize() for x in HITS))]
    for v in "ABC":
        fs = of(v)
        out.append(row(v, *(f"{st.mean(f[k] for f in fs):.2f}" if fs else "-" for k in ("casts", "casts_in_others_turns", "others_cast_in_ours", *HITS))))
    out += ["", "## Time for a decision", "", "Of the pilot itself, questions it was asked. B and C answer from a process of their own, which adds a little to each.", "",
            *head("Version", "Median ms", "95 % ms", "99 % ms", "Longest s", "Above 10 s", "Seconds a game, median")]
    for v in "ABC":
        ms = [x for f in of(v) for x in f["ms"]]
        out.append(row(v, f"{quantile(ms, .5):.0f}", f"{quantile(ms, .95):.0f}", f"{quantile(ms, .99):.0f}", f"{max(ms, default=0) / 1000:.1f}", sum(x > 10000 for x in ms), f"{st.median(sum(f['ms']) / 1000 for f in of(v)):.0f}" if of(v) else "-"))
    kinds = {"improved: C won, A and B did not": lambda a, b, c: c and not a and not b, "improved by the repairs: C won, B did not": lambda a, b, c: c and not b,
             "unchanged: all three won": lambda a, b, c: a and b and c, "unchanged: none won": lambda a, b, c: not (a or b or c),
             "made worse by the repairs: B won, C did not": lambda a, b, c: b and not c, "still behind: A won, B and C did not": lambda a, b, c: a and not b and not c}
    out += ["", "## Games to look at", "", "The first of each kind in the order of play, not picked by hand.", "", *head("Kind", "How many", "First", "A", "B", "C")]
    word = lambda g: f"won, turn {g['f']['turn']}" if g["win"] else g["winner"] or g["why"]                          # noqa: E731
    total["examples"] = {}
    for kind, holds in kinds.items():
        those = [s for s in sets if holds(*(s[v]["win"] for v in "ABC"))]
        total["examples"][kind] = [s["A"]["deal"] for s in those]
        out.append(row(kind, len(those), those[0]["A"]["deal"], *(word(those[0][v]) for v in "ABC")) if those else row(kind, 0, "-", "-", "-", "-"))
    out += ["", "## Every set", "", *head("Set", "Table", "Seat", "A", "B", "C")]
    out += [row(s["A"]["deal"], s["A"]["tables"], s["A"]["focal"] + 1, *(word(s[v]) for v in "ABC")) for s in sets]
    return out, total


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--judge", type=int, default=0, metavar="N")
    ap.add_argument("--processes", type=int, default=2)
    ap.add_argument("--blocks", type=int, default=0, metavar="N", help="only the first N blocks of 18 sets, which are balanced")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    m = json.loads((a.runs / a.round / "manifest.json").read_text(encoding="utf-8"))
    games = [result(a.runs, g) for g in m["games"]]
    if a.blocks:
        games = [g for g in games if int(g["cell"][1:g["cell"].index("-")]) <= a.blocks]
    for g in games:
        g["deck"] = g["seats"][g["focal"]]
        g["win"] = g["state"] == "played" and g["winner"] == g["deck"]
    jobs = [(g["dir"], g["focal"], g["deck"]) for g in games if g["state"] == "played"]
    with ProcessPoolExecutor(a.processes) as pool:
        found = {f["dir"]: f for f in pool.map(figures, jobs)}
    if a.judge:
        with ThreadPoolExecutor(a.judge) as pool:
            for f in pool.map(judged_in_time, jobs):
                found[f["dir"]] |= f
    for g in games:
        g["f"] = found.get(g.get("dir", ""))
    text, total = written(a.round, m, games, bool(a.judge))
    print("\n".join(text))
    if a.out:
        keep = [{k: v for k, v in g.items() if k not in ("dir", "f")} | {"figures": {k: v for k, v in (g["f"] or {}).items() if k not in ("ms", "dir")}} for g in games]
        a.out.write_text(json.dumps({"round": a.round, "played_by": m.get("played_by"), "versions": m.get("versions"), "total": total, "games": keep}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
