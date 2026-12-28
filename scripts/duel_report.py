"""What a round of new pilots against old ones shows (docs/architecture-review/ROUNDS.md; played by scripts/train_round.py --layout duel96).

    python scripts/duel_report.py tr-r25 [--runs runs] [--no-laws] [--most 40] [--processes 3] [--out figures.json]

Every one of the 96 games is in it: one that crashed or stopped at the turn limit is a game nobody won, with its reason. Of games not
played yet it says how many. A figure that only the new pilot records is shown as "not recorded" for the old one, never as nought."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

KINDS = ("new", "old")
FINDINGS = "wip/arch-mig"                                  # the branch with what was done about each finding of round 24
FOLDER = "docs/cedh/training/round-24"


# ---- games -------------------------------------------------------------------------------------------------------------
def result(runs: Path, g: dict[str, Any]) -> dict[str, Any]:
    """The game with ``state``: played, lost (with ``why``) or open."""
    found = None
    for d in sorted((runs / g["run_id"]).glob("20*")):
        if (d / "game.json").exists():
            x = json.loads((d / "game.json").read_text(encoding="utf-8"))
            if x.get("finished_at") and x.get("status") != "interrupted":
                found = {"state": "played", "dir": str(d), "winner": x.get("winner"), "why": x.get("termination_reason") or x.get("status"), "turns": x.get("turns")}
    lost = runs / g["run_id"].removesuffix("-" + g["cell"]) / "lost" / f"{g['cell']}.json"
    if found is None and lost.exists():
        found = {"state": "lost", "winner": None, "why": json.loads(lost.read_text(encoding="utf-8"))["reason"]}
    return {**g, **(found or {"state": "open", "winner": None, "why": "not played yet"})}


def seat_figures(job: tuple[str, int, str]) -> dict[str, Any]:
    """What one seat's own record says."""
    from pilot_games import certain_wins, of_seat
    folder, seat, name = job
    game = {**json.loads((Path(folder) / "game.json").read_text(encoding="utf-8")), "dir": Path(folder)}
    o = of_seat(game, name)
    notes = [json.loads(r["plan"]) if (r.get("plan") or "").startswith("{") else {} for r in o["rows"]]
    said = [n for n in notes if n.get("kind")]
    sure, missed = certain_wins(o["rows"], o["won"])
    begun = {}                                             # the old pilot's word for it: a committed plan of rank "win"
    for r, n in zip(o["rows"], notes):
        plan = n.get("committed_win")
        if isinstance(plan, dict) and plan.get("rank") == "win":
            begun.setdefault(r["turn"], " > ".join(map(str, plan.get("route", [])[:3])))
    last = o["rows"][-1]["turn"] if o["rows"] else 0
    missed += [f"turn {t}: {what}" for t, what in begun.items() if not (o["won"] and t == last)]
    return {"dir": folder, "seat": seat, "won": o["won"], "turn": o["turn"], "prompts": len(o["rows"]), "ms": o["ms"], "agent_s": o["agent_s"],
            "unplanned": sum(n["kind"] == "unplanned" and bool(n.get("counted")) for n in said), "lost": sum(bool(n.get("lost")) for n in said),
            "refused": sum(not r["accepted"] or r["source"] == "fallback" for r in o["rows"]), "sure": sure + len(begun), "missed": missed}


# ---- reckoning ---------------------------------------------------------------------------------------------------------
def spread(xs: list[float]) -> tuple[float, float]:
    """Mean and its standard error."""
    if not xs:
        return 0.0, math.nan
    m = sum(xs) / len(xs)
    return m, math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1) / len(xs)) if len(xs) > 1 else math.nan


def by_chance(better: int, worse: int) -> float:
    """How often two equal pilots would differ on so many deals at least so much (sign test, both ways)."""
    n, k = better + worse, max(better, worse)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n) if n else 1.0


def exchanged(games: list[dict[str, Any]]) -> dict[str, Any]:
    """Interactive deals of which both games are there: wins of the new seats less wins of the old ones, deal by deal."""
    deals: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for g in games:
        if g["mode"] == "ia" and g["state"] != "open":
            deals[g["deal"]].append(g)
    side = lambda g: next((p for s, p in zip(g["seats"], g["pilots"]) if s == g["winner"]), None)                       # noqa: E731
    whole = {d: [side(g) for g in two] for d, two in deals.items() if len(two) == 2}
    diff = [sum((s == "new") - (s == "old") for s in two) for two in whole.values()]
    wins = Counter(s for two in whole.values() for s in two)
    mean, error = spread([float(x) for x in diff])
    up, down = sum(x > 0 for x in diff), sum(x < 0 for x in diff)
    return {"pairs": len(whole), "new": wins["new"], "old": wins["old"], "nobody": wins[None], "mean": mean, "error": error,
            "pairs for new": up, "pairs for old": down, "by chance": by_chance(up, down)}


def goldfish(games: list[dict[str, Any]], seats: dict[tuple[str, int], dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Per deck its deals: the own turn in which new and old won, or why they did not."""
    deals: dict[str, dict[str, Any]] = {}
    for g in games:
        if g["mode"] == "gf":
            f = seats.get((g.get("dir", ""), g["focal"]))
            d = deals.setdefault(g["deal"], {"deck": g["seats"][g["focal"]], "deal": g["deal"]})
            d[g["pilots"][g["focal"]]] = f["turn"] if f and f["won"] else g["why"] if g["state"] != "played" or g["winner"] is None else f"{g['winner']} won"
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for d in deals.values():
        out[d["deck"]].append(d)
    return dict(sorted(out.items()))


# ---- the findings of round 24 ------------------------------------------------------------------------------------------
def repaired() -> list[dict[str, Any]]:
    """The findings of round 24 that count as repaired: number, failure, and the law that states it, if one does."""
    git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, encoding="utf-8")                  # noqa: E731
    names = [n for n in git("ls-tree", "--name-only", FINDINGS, FOLDER + "/").stdout.split() if "/R24-DONE-" in n]
    if not names:
        raise SystemExit(f"no R24-DONE-*.jsonl on {FINDINGS}")
    law = json.loads((ROOT / "tests/laws/described.json").read_text(encoding="utf-8"))
    rows = [json.loads(x) for n in names for x in git("show", f"{FINDINGS}:{n}").stdout.splitlines() if x.strip()]
    once = {(r["n"], r["failure"]): r for r in rows if r.get("verdict") == "repaired"}
    return [{"n": n, "failure": f, "cause": r.get("cause", ""), "law": law.get(f, "")} for (n, f), r in once.items()]


def again(rows: list[Any], who: dict[str, str]) -> dict[tuple[str, str], set[str]]:
    """(law, new or old) -> games in which that kind of pilot broke it. ``rows`` as scan.py gives them, ``who`` by round:cell:seat."""
    out: dict[tuple[str, str], set[str]] = defaultdict(set)
    for r in rows:
        place = r[0].rsplit(":", 1)[0]
        for name in r[6]:
            out[name, who[place]].add(place.rsplit(":", 1)[0])
    return out


# ---- the report --------------------------------------------------------------------------------------------------------
def laws(games: list[dict[str, Any]], runs: Path, most: int, processes: int) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    os.environ["LAWS_RUNS"] = str(runs.resolve())          # read by tests/laws/records.py, here and in its processes
    from tests.laws import records, scan
    who, files = {}, []
    for g in games:
        for i, p in enumerate(g["pilots"]):
            f = (Path(g.get("dir", "")) / "decisions" / f"seat{i}.jsonl").as_posix()
            if g["state"] == "played" and p != "inert" and Path(f).exists():
                who[records.place(f)] = p
                files.append(f)
    findings = repaired()                                  # first: without them nothing need be read
    rows = scan.scan("recorded", files, processes, most)
    tables = {p: scan.table([r for r in rows if who[r[0].rsplit(":", 1)[0]] == p]) for p in KINDS}
    at = again(rows, who)
    return tables, [{**f, **{p: sorted(at.get((f["law"], p), ())) for p in KINDS}} for f in findings]


def shown(x: Any) -> str:
    return str(x) if isinstance(x, int) else f"({x})"


def write(round_id: str, games: list[dict[str, Any]], seats: dict[tuple[str, int], dict[str, Any]], held: Any) -> dict[str, Any]:
    states = Counter(g["state"] for g in games)
    print(f"{round_id}: {states['played']} of {len(games)} games played, {states['lost']} lost to a crash, {states['open']} not played yet")
    for g in games:
        if g["state"] == "lost" or g["state"] == "played" and g["winner"] is None:
            print(f"  nobody won {g['cell']}: {g['why']}" + (f", {g['turns']} turns" if g.get("turns") else ""))
    fish = goldfish(games, seats)
    print("\nGoldfish: own winning turn on equal deals, new/old")
    for deck, deals in fish.items():
        both = [d["new"] - d["old"] for d in deals if isinstance(d.get("new"), int) and isinstance(d.get("old"), int)]
        m, e = spread(both)
        print(f"  {deck:9} " + "  ".join(f"{shown(d.get('new', '-'))}/{shown(d.get('old', '-'))}" for d in deals)
              + (f"   new less old {m:+.2f}" + (f" (standard error {e:.2f})" if len(both) > 1 else "") + f" on the {len(both)} won by both" if both else ""))
    ex = exchanged(games)
    print(f"\nInteractive, {ex['pairs']} deals played both ways: wins new {ex['new']}, old {ex['old']}, nobody {ex['nobody']}. New less old per deal {ex['mean']:+.2f} "
          f"(standard error {ex['error']:.2f}); better on {ex['pairs for new']} deals, worse on {ex['pairs for old']}; two equal pilots differ as much in {100 * ex['by chance']:.0f}% of rounds")
    decks = Counter((s, p, s == g["winner"]) for g in games if g["mode"] == "ia" and g["state"] != "open" for s, p in zip(g["seats"], g["pilots"]))
    for deck in sorted({k[0] for k in decks}):
        print(f"  {deck:9} " + ", ".join(f"{p} {decks[deck, p, True]} of {decks[deck, p, True] + decks[deck, p, False]}" for p in KINDS))
    figures: dict[str, Any] = {}
    kind = {(g["dir"], i): p for g in games if g["state"] == "played" for i, p in enumerate(g["pilots"])}
    for p in KINDS:
        own = [s for k, s in seats.items() if kind[k] == p]
        ms = sorted(x for s in own for x in s["ms"])
        prompts = sum(s["prompts"] for s in own)
        figures[p] = {"seats": len(own), "prompts": prompts, "median ms": ms[len(ms) // 2] if ms else None, "99% ms": ms[int(.99 * (len(ms) - 1))] if ms else None,
                      "most ms": ms[-1] if ms else None, "seconds per game": round(sum(s["agent_s"] for s in own) / max(1, len(own)), 1),
                      "unplanned prompts": sum(s["unplanned"] for s in own) if p == "new" else "not recorded",
                      "answers lost": sum(s["lost"] for s in own) if p == "new" else "not recorded", "refused plays": sum(s["refused"] for s in own),
                      "wins called certain": sum(s["sure"] for s in own), "of them not won": sum(len(s["missed"]) for s in own)}
    print(f"\n{'':22}{'new':>14}{'old':>14}")
    for k in figures["new"]:
        print(f"{k:22}{figures['new'][k]!s:>14}{figures['old'][k]!s:>14}")
    for (folder, i), s in seats.items():
        for what in s["missed"]:
            print(f"  certain and not won ({kind[folder, i]}): {Path(folder).parent.name} seat {i}: {what[:200]}")
    out = {"round": round_id, "games": states, "goldfish": fish, "interactive": ex, "figures": figures}
    if held is not None:
        tables, findings = held
        print(f"\nLaws: decisions that break one / to which it applies\n{'':32}{'new':>18}{'old':>18}")
        for f in tables["new"]:
            print(f"{f:32}" + "".join(f"{tables[p][f]['broken']:>9} /{tables[p][f]['applies']:>7}" for p in KINDS))
        can = [f for f in findings if f["law"]]
        print(f"\nFindings of round 24 counted as repaired: {len(findings)}; a law states {len(can)}, on the others the laws are silent (reviewers must look).\n"
              "A law says that the same kind of mistake is made, not that it is the same position.")
        for f in sorted(can, key=lambda f: (f["law"], f["n"])):
            print(f"  {f['n']!s:>4} {f['failure']} {f['law']}: " + ", ".join(f"{p} {'kept' if not f[p] else f'broken in {len(f[p])} games'}" for p in KINDS))
        print("  broken again: " + ", ".join(f"{p} {sum(bool(f[p]) for f in can)} of {len(can)}" for p in KINDS))
        out |= {"laws": tables, "findings": findings}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("round")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--no-laws", action="store_true")
    ap.add_argument("--most", type=int, default=40, help="decisions of one turn that are held against the laws; 0: all")
    ap.add_argument("--processes", type=int, default=3)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    man = json.loads((a.runs / a.round / "manifest.json").read_text(encoding="utf-8"))
    if man.get("layout") != "duel96":
        raise SystemExit(f"{a.round} is no round of new against old")
    games = [result(a.runs, g) for g in man["games"]]
    jobs = [(g["dir"], i, g["seats"][i]) for g in games if g["state"] == "played" for i, p in enumerate(g["pilots"]) if p != "inert"]
    with ProcessPoolExecutor(a.processes) as pool:
        seats = {(s["dir"], s["seat"]): s for s in pool.map(seat_figures, jobs)}
    out = write(a.round, games, seats, None if a.no_laws else laws(games, a.runs, a.most, a.processes))
    if a.out:
        a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
