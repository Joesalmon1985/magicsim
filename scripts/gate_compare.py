"""Goldfish acceptance gate comparison (docs/briefs/training-methodology-v3.md section 5).

Usage:
    .venv\\Scripts\\python.exe scripts/gate_compare.py --old runs/tr-r07 --new runs/tr-r07g-b9rc1
        [--out gate.md] [--json gate.json] [--mode gf]
    .venv\\Scripts\\python.exe scripts/gate_compare.py --benchmark --old 762fc89 --new 363928f

--benchmark compares two builds on the goldfish benchmark (scripts/goldfish_gate.py): each deal faster, slower or the same, and the first
decision that differs. --old and --new are a stored baseline (data/training/goldfish-benchmark/<commit>.json, or its commit) or a
benchmark.json of a run. Exit code 1 when a deal got slower or was not played: such a build needs a reason written down.

Compares the same deals played by two builds. Games are paired by (cell, game_index) (the manifests carry the
same game_seed for the same pair; a seed mismatch is reported). Only pairs where BOTH builds have a finished,
decided game are compared; the rest are counted and listed as unpaired. Game folders are located through
scripts/train_report.py (load_games), so no report.json is required (a partial/in-progress round works).

Metric sources (everything is read from the game records; missing data prints 'n/a', nothing is invented):
  * Winner / winning own-turn: game.json winner + train_report.own_turn (own-turn counted from the game log
    'TURN n for X' lines; fallback decision rows).
  * Per-deck table: the deck's seats and wins over the PAIRED games of each build; 'by turn t' is the share of
    that deck's seats whose win came on own turn <= t.
  * Divergence: scripts/compare_games.compare() on the two game folders (first decision whose seat-visible
    signature differs; the earliest turn/index over all seats is shown).
  * Elimination position/turn: game.json elimination_order (winner = last) and the first 'lost the game' line in
    privileged/game_events.jsonl; the game turn is the latest 'TURN n for X' line before it.
  * Self-elimination (HEURISTIC): the seat lost the game while it was the active player on its own turn
    (life to 0 on own turn: Ad Nauseam, Final Fortune, pay-life, etc.) or lost by an empty library ('library'
    in the loss line). Losses that happen on another seat's turn are not self-eliminations. When the log gives no
    'lost the game' line for a seat, it is n/a.
  * Failed attempts (HEURISTIC): decisions whose rationale or plan text contains 'abandon', 'refused',
    'failed attempt' or 'cannot be paid' while the decision's plan state shows a line in progress (plan.plan.stage
    is not 'dormant') or the text mentions a win/verified line. Counted once per (turn, phrase).
  * Earliest win claim (HEURISTIC): the first own-turn on which one of the seat's decision records says
    'verified win', 'win this turn' or 'next-turn win' with p>=0.99 (p=1.00). Reported as the seat's own-turn
    number at that decision (opponent-turn claims count as the last own-turn started).
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

CUM_TURNS = (4, 5, 6, 7, 8, 10)
BUCKETS = [str(i) for i in range(1, 11)] + ["11+"]
NA = "n/a"

TURN_RE = re.compile(r"TURN (\d+) for <font[^>]*>([^<]+)</font>")
LOST_RE = re.compile(r"<font[^>]*>([^<]+)</font> (?:lost the game|has lost the game)(.*?)\"")
CLAIM_RE = re.compile(r"verified win|win this turn|next-turn win (?:p=)?(?:1\.00|0\.99)")
FAIL_RE = re.compile(r"abandon\w*|\brefused\b|failed attempt\w*|cannot be paid")


def deck_of(name: str) -> str:
    return re.sub(r"\d+$", "", name or "")


# ---------------------------------------------------------------- pairing / distributions (pure functions)

def pair_games(old_rows: list[dict], new_rows: list[dict], mode: str | None = "gf") -> tuple[list[tuple], dict]:
    """Pair rows by (cell, game_index). Returns ([(old,new)], info) where info counts what was left out.
    A pair is compared only when both rows are decided (status completed and a winner)."""
    def key(r):
        return (r.get("cell"), r.get("game_index"))

    def ok(r):
        return r.get("status") == "completed" and bool(r.get("winner"))

    o = {key(r): r for r in old_rows if mode is None or r.get("mode") == mode}
    n = {key(r): r for r in new_rows if mode is None or r.get("mode") == mode}
    pairs, undecided, seed_mismatch = [], [], []
    for k in sorted(o, key=lambda k: (str(k[0]), k[1] if k[1] is not None else -1)):
        if k not in n:
            continue
        if not (ok(o[k]) and ok(n[k])):
            undecided.append(k)
            continue
        if o[k].get("game_seed") != n[k].get("game_seed"):
            seed_mismatch.append(k)
        pairs.append((o[k], n[k]))
    info = {"old_games": len(o), "new_games": len(n), "in_both": len(set(o) & set(n)), "compared": len(pairs),
            "not_in_new": len(set(o) - set(n)), "not_in_old": len(set(n) - set(o)),
            "undecided_in_one_build": [list(k) for k in undecided],
            "seed_mismatch": [list(k) for k in seed_mismatch]}
    return pairs, info


def turn_distribution(turns: list[int]) -> dict:
    """Winning own-turns -> counts per bucket 1..10, 11+."""
    c = Counter("11+" if t > 10 else str(t) for t in turns if t)
    return {b: c.get(b, 0) for b in BUCKETS}


def cumulative_pct(turns: list[int], seats: int, marks=CUM_TURNS) -> dict:
    """Share of `seats` that won on own turn <= each mark (None when there are no seats)."""
    return {m: (round(100.0 * sum(1 for t in turns if t and t <= m) / seats, 1) if seats else None) for m in marks}


def deck_stats(rows: list[dict]) -> dict:
    """Per deck over decided rows: seats, wins, win rate, median/mean winning own-turn, distribution, cumulative."""
    decks = sorted({deck_of(s) for r in rows for s in r["seats"]})
    out = {}
    for d in decks:
        seats = sum(1 for r in rows for s in r["seats"] if deck_of(s) == d)
        wins = [r for r in rows if deck_of(r["winner"]) == d]
        turns = sorted(r["own_turn"] for r in wins if r.get("own_turn"))
        out[d] = {"seats": seats, "wins": len(wins),
                  "win_rate": round(len(wins) / seats, 4) if seats else None,
                  "median": statistics.median(turns) if turns else None,
                  "mean": round(statistics.mean(turns), 2) if turns else None,
                  "dist": turn_distribution(turns), "cum_pct": cumulative_pct(turns, seats), "turns": turns}
    return out


def classify(old: dict, new: dict) -> str:
    """same / faster win / slower / different winner for one pair of decided rows."""
    if old["winner"] != new["winner"]:
        return "different winner"
    a, b = old.get("own_turn"), new.get("own_turn")
    if a is None or b is None:
        return "same" if a == b else "unknown turn"
    if b < a:
        return "faster win"
    if b > a:
        return "slower"
    return "same"


# ---------------------------------------------------------------- per-game record mining

def read_events(game_dir: Path) -> list[str]:
    p = game_dir / "privileged" / "game_events.jsonl"
    if not p.exists():
        return []
    return p.read_text(encoding="utf-8", errors="replace").splitlines()


def turn_map_and_losses(game_dir: Path) -> tuple[dict, dict, bool]:
    """({game turn: active name}, {name: {turn, active, reason, line_turn}}, have_events)."""
    lines = read_events(game_dir)
    tmap: dict[int, str] = {}
    losses: dict[str, dict] = {}
    cur_turn, cur_active = None, None
    for line in lines:
        m = TURN_RE.search(line[:200])
        if m:
            cur_turn, cur_active = int(m.group(1)), m.group(2)
            tmap[cur_turn] = cur_active
            continue
        if "lost the game" in line:
            m = LOST_RE.search(line)
            if m and m.group(1) not in losses:
                losses[m.group(1)] = {"turn": cur_turn, "active": cur_active, "reason": m.group(2).strip(". ")}
            elif m and not losses[m.group(1)]["reason"] and m.group(2).strip(". "):
                losses[m.group(1)]["reason"] = m.group(2).strip(". ")
    return tmap, losses, bool(lines)


def own_turn_index(tmap: dict, name: str, game_turn: int | None) -> int | None:
    """How many turns of `name` had started by game turn `game_turn` (inclusive)."""
    if game_turn is None or not tmap:
        return None
    return sum(1 for t, a in tmap.items() if a == name and t <= game_turn)


def mine_decisions(game_dir: Path, seat_index: int, name: str, tmap: dict) -> dict:
    """Failed attempts and earliest win claim from one seat's decision log."""
    p = game_dir / "decisions" / f"seat{seat_index}.jsonl"
    res = {"failed": None, "claim_turn": None, "claim_game_turn": None, "decisions": None}
    if not p.exists():
        return res
    failed, seen, n = 0, set(), 0
    claim_game_turn = None
    with p.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            n += 1
            text = (r.get("rationale") or "") + " " + (r.get("plan") if isinstance(r.get("plan"), str)
                                                       else json.dumps(r.get("plan") or ""))
            turn = r.get("turn")
            try:
                turn = int(turn)
            except (TypeError, ValueError):
                turn = None
            if claim_game_turn is None and turn is not None and CLAIM_RE.search(text):
                claim_game_turn = turn
            for m in FAIL_RE.finditer(text):
                if not _in_progress(r, text):
                    continue
                k = (turn, m.group(0))
                if k not in seen:
                    seen.add(k)
                    failed += 1
    res["failed"], res["decisions"] = failed, n
    if claim_game_turn is not None:
        res["claim_game_turn"] = claim_game_turn
        res["claim_turn"] = own_turn_index(tmap, name, claim_game_turn) if tmap else None
    return res


def _in_progress(row: dict, text: str) -> bool:
    plan = row.get("plan")
    try:
        p = json.loads(plan) if isinstance(plan, str) else plan
    except ValueError:
        p = None
    stage = None
    if isinstance(p, dict) and isinstance(p.get("plan"), dict):
        stage = p["plan"].get("stage")
    if stage is not None and stage != "dormant":
        return True
    return bool(re.search(r"verified win|win line|\bline\b.*(step|stage)|\bwin\b", text))


def seat_records(row: dict) -> dict:
    """Per-seat facts for one game row (a train_report.load_games row)."""
    out: dict = {}
    gdir = Path(row["dir"]) if row.get("dir") else None
    if gdir is None or not (gdir / "game.json").exists():
        return out
    g = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    seats = [s["name"] for s in g.get("seats", [])] or list(row["seats"])
    order = g.get("elimination_order") or []
    tmap, losses, have_ev = turn_map_and_losses(gdir)
    for i, name in enumerate(seats):
        won = name == g.get("winner")
        pos = (order.index(name) + 1) if name in order else (len(seats) if won else None)
        loss = losses.get(name)
        rec = {"seat": name, "deck": deck_of(name), "seat_index": i, "won": won, "elim_position": pos,
               "elim_game_turn": loss["turn"] if loss else None,
               "elim_on_turn_of": loss["active"] if loss else None,
               "elim_reason": loss["reason"] if loss else None,
               "elim_own_turn": own_turn_index(tmap, name, loss["turn"]) if loss else None}
        if won:
            rec["self_elim"] = False
        elif loss:
            rec["self_elim"] = bool(loss["active"] == name or "library" in loss["reason"])
        else:
            rec["self_elim"] = None
        rec.update(mine_decisions(gdir, i, name, tmap))
        out[name] = rec
    return out


def _sort_commanders(o):
    """Partner commander order in the observation varies between JVM runs (set order); not a decision."""
    if isinstance(o, dict):
        return {k: (sorted(v) if k == "commanders" and isinstance(v, list) and all(isinstance(x, str) for x in v)
                    else _sort_commanders(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [_sort_commanders(v) for v in o]
    if isinstance(o, str):
        return re.sub(r"Unknown \([0-9a-f]{8}\)", "Unknown (<h>)", o)    # hidden-card labels hash a random id
    return o


def divergence(old: dict, new: dict) -> dict:
    try:
        import compare_games
        if not getattr(compare_games, "_gate_patched", False):
            orig = compare_games.signature
            compare_games.signature = lambda row: orig(_sort_commanders(row))
            compare_games._gate_patched = True
        rep = compare_games.compare(Path(old["dir"]), Path(new["dir"]))
    except Exception as e:  # missing decision files etc.
        return {"identical": None, "note": f"compare failed: {e}"}
    best = None
    for seat, e in rep["seats"].items():
        fd = e.get("first_difference")
        if fd and (best is None or (fd["turn"] or 0, fd["index"]) < (best[1]["turn"] or 0, best[1]["index"])):
            best = (seat, fd)
    d = {"identical": rep["identical"]}
    if best:
        d.update(seat=best[0], decision=best[1]["index"], turn=best[1]["turn"], where=best[1]["where"][:200])
    elif not rep["identical"]:
        d["note"] = "same decisions as far as recorded; games differ in length or outcome only"
    return d


# ---------------------------------------------------------------- assembly

def fmt(v, nd=None):
    if v is None:
        return NA
    return f"{v:.{nd}f}" if nd is not None and isinstance(v, float) else str(v)


def delta(a, b, nd=1):
    if a is None or b is None:
        return NA
    d = b - a
    return f"{d:+.{nd}f}" if nd else f"{d:+d}"


def load_round(path: Path) -> list[dict]:
    import train_report
    _, rows = train_report.load_games(path)
    return rows


def build(old_dir: Path, new_dir: Path, mode: str | None) -> dict:
    old_rows, new_rows = load_round(old_dir), load_round(new_dir)
    pairs, info = pair_games(old_rows, new_rows, mode)
    rep: dict = {"old": str(old_dir), "new": str(new_dir), "mode": mode, "pairing": info}
    rep["decks"] = {"old": deck_stats([p[0] for p in pairs]), "new": deck_stats([p[1] for p in pairs])}
    games, seat_rows = [], []
    for o, n in pairs:
        cls = classify(o, n)
        div = divergence(o, n)
        so, sn = seat_records(o), seat_records(n)
        games.append({"cell": o["cell"], "game_index": o["game_index"], "game_seed": o.get("game_seed"),
                      "old_game": o.get("game_id"), "new_game": n.get("game_id"),
                      "old_winner": o["winner"], "old_own_turn": o.get("own_turn"),
                      "new_winner": n["winner"], "new_own_turn": n.get("own_turn"),
                      "result": cls, "divergence": div})
        for name in sorted(set(so) | set(sn)):
            seat_rows.append({"cell": o["cell"], "game_index": o["game_index"], "seat": name,
                              "deck": deck_of(name), "old": so.get(name), "new": sn.get(name)})
    rep["games"], rep["seats"] = games, seat_rows
    rep["summary"] = summarise(games, seat_rows)
    return rep


def _sum(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) if vals else None


def summarise(games: list[dict], seat_rows: list[dict]) -> dict:
    s = {"pairs": len(games), "results": dict(Counter(g["result"] for g in games)),
         "diverged": sum(1 for g in games if g["divergence"].get("identical") is False),
         "identical_decisions": sum(1 for g in games if g["divergence"].get("identical") is True)}
    for side in ("old", "new"):
        recs = [r[side] for r in seat_rows if r.get(side)]
        s[f"self_elim_{side}"] = _sum([1 if r["self_elim"] else 0 for r in recs if r["self_elim"] is not None])
        s[f"failed_{side}"] = _sum([r["failed"] for r in recs])
    per_deck = {}
    for d in sorted({r["deck"] for r in seat_rows}):
        e = {"claims_old": 0, "claims_new": 0, "earlier": 0, "later": 0, "same": 0, "compared": 0,
             "seats_old_no_claim": 0, "seats_new_no_claim": 0}
        for r in seat_rows:
            if r["deck"] != d or not (r["old"] and r["new"]):
                continue
            a, b = r["old"].get("claim_turn"), r["new"].get("claim_turn")
            e["claims_old"] += a is not None
            e["claims_new"] += b is not None
            e["seats_old_no_claim"] += a is None
            e["seats_new_no_claim"] += b is None
            if a is not None and b is not None:
                e["compared"] += 1
                e["earlier" if b < a else "later" if b > a else "same"] += 1
            elif b is not None:       # claim only in new: closer
                e["earlier"] += 1
                e["compared"] += 1
            elif a is not None:       # claim lost in new
                e["later"] += 1
                e["compared"] += 1
        per_deck[d] = e
    s["claim_by_deck"] = per_deck
    return s


# ---------------------------------------------------------------- markdown

def markdown(rep: dict) -> str:
    L = [f"# Goldfish gate comparison", "",
         f"old: `{rep['old']}`  new: `{rep['new']}`  mode: {rep['mode'] or 'all'}", ""]
    i = rep["pairing"]
    L.append(f"Pairs compared: **{i['compared']}** (old games {i['old_games']}, new games {i['new_games']}, in both "
             f"{i['in_both']}; missing from new {i['not_in_new']}; undecided in one build "
             f"{len(i['undecided_in_one_build'])}; seed mismatches {len(i['seed_mismatch'])}).")
    L.append("")
    L.append("## 1. Per deck (paired games; wins on own turn)")
    L.append("")
    do, dn = rep["decks"]["old"], rep["decks"]["new"]
    L.append("| deck | build | seats | wins | win % | median | mean | " + " | ".join(BUCKETS) + " |")
    L.append("|---|---|---|---|---|---|---|" + "---|" * len(BUCKETS))
    for d in sorted(set(do) | set(dn)):
        for label, src in (("old", do), ("new", dn)):
            x = src.get(d)
            if not x:
                continue
            wr = fmt(round(100 * x["win_rate"], 1) if x["win_rate"] is not None else None)
            L.append(f"| {d} | {label} | {x['seats']} | {x['wins']} | {wr} | {fmt(x['median'])} | {fmt(x['mean'])} | "
                     + " | ".join(str(x["dist"][b]) for b in BUCKETS) + " |")
        a, b = do.get(d), dn.get(d)
        if a and b:
            L.append(f"| {d} | delta | | {b['wins'] - a['wins']:+d} | "
                     f"{delta(a['win_rate'] and 100 * a['win_rate'], b['win_rate'] and 100 * b['win_rate'])} | "
                     f"{delta(a['median'], b['median'])} | {delta(a['mean'], b['mean'], 2)} | "
                     + " | ".join(f"{b['dist'][k] - a['dist'][k]:+d}" for k in BUCKETS) + " |")
    L += ["", "Cumulative % of the deck's seats that had won by own turn (old -> new):", "",
          "| deck | " + " | ".join(f"by T{m}" for m in CUM_TURNS) + " |", "|---|" + "---|" * len(CUM_TURNS)]
    for d in sorted(set(do) | set(dn)):
        a, b = do.get(d), dn.get(d)
        if not (a and b):
            continue
        L.append(f"| {d} | " + " | ".join(f"{fmt(a['cum_pct'][m])} -> {fmt(b['cum_pct'][m])} "
                                          f"({delta(a['cum_pct'][m], b['cum_pct'][m])})" for m in CUM_TURNS) + " |")
    L += ["", "## 2. Per paired game", "",
          "| cell | idx | old winner (own turn) | new winner (own turn) | result | divergence |", "|---|---|---|---|---|---|"]
    for g in rep["games"]:
        dv = g["divergence"]
        if dv.get("identical") is True:
            dtxt = "identical decisions"
        elif dv.get("turn") is not None or "decision" in dv:
            dtxt = f"game diverged at decision {dv['decision']} turn {fmt(dv['turn'])} ({dv['seat']})"
        else:
            dtxt = dv.get("note", NA)
        L.append(f"| {g['cell']} | {g['game_index']} | {g['old_winner']} ({fmt(g['old_own_turn'])}) | "
                 f"{g['new_winner']} ({fmt(g['new_own_turn'])}) | {g['result']} | {dtxt} |")
    L += ["", "## 3. Per seat (all four seats; old | new). Heuristics are described in the script header", "",
          "| cell | idx | seat | elim pos | elim game turn (own turn) | self-elim (heuristic) | failed attempts (heuristic) | earliest win claim, own turn (heuristic) |",
          "|---|---|---|---|---|---|---|---|"]

    def pair(r, f, nd=None):
        o, n = r.get("old"), r.get("new")
        return f"{fmt(o.get(f) if o else None)} \\| {fmt(n.get(f) if n else None)}"

    def elim(r):
        parts = []
        for side in ("old", "new"):
            x = r.get(side)
            if not x:
                parts.append(NA)
            elif x["won"]:
                parts.append("won")
            else:
                parts.append(f"{fmt(x['elim_game_turn'])} ({fmt(x['elim_own_turn'])})")
        return " \\| ".join(parts)

    def selfe(r):
        parts = []
        for side in ("old", "new"):
            x = r.get(side)
            parts.append(NA if not x or x["self_elim"] is None else ("yes" if x["self_elim"] else "no"))
        return " \\| ".join(parts)

    for r in rep["seats"]:
        L.append(f"| {r['cell']} | {r['game_index']} | {r['seat']} | {pair(r, 'elim_position')} | {elim(r)} | "
                 f"{selfe(r)} | {pair(r, 'failed')} | {pair(r, 'claim_turn')} |")
    s = rep["summary"]
    L += ["", "## 4. Summary", "",
          f"* Pairs compared: {s['pairs']}; results: " + (", ".join(f"{k} {v}" for k, v in sorted(s["results"].items())) or NA),
          f"* Games whose decision streams diverged: {s['diverged']}; identical decision streams: {s['identical_decisions']}",
          f"* Self-eliminations (heuristic): old {fmt(s['self_elim_old'])} / new {fmt(s['self_elim_new'])}",
          f"* Failed attempts (heuristic): old {fmt(s['failed_old'])} / new {fmt(s['failed_new'])}",
          "* Earliest win claim per deck (seats with a claim in old / new; closer = claim earlier or newly present):", ""]
    L.append("| deck | seats w/ claim old | seats w/ claim new | closer | same | further |")
    L.append("|---|---|---|---|---|---|")
    for d, e in s["claim_by_deck"].items():
        L.append(f"| {d} | {e['claims_old']} | {e['claims_new']} | {e['earlier']} | {e['same']} | {e['later']} |")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- the goldfish benchmark (scripts/goldfish_gate.py --benchmark)

BASELINES = HERE.parent / "data" / "training" / "goldfish-benchmark"


def bench_load(name: str) -> tuple[dict, Path | None]:
    """(a benchmark's record, the runs folder when it was read from there)."""
    p = Path(name)
    if p.is_dir():
        p = p / "benchmark.json"
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8")), p.parent.parent if p.name == "benchmark.json" else HERE.parent / "runs"
    found = sorted(BASELINES.glob(f"{name[:7]}*.json"))
    if len(found) != 1:
        raise SystemExit(f"no baseline {name} (stored: {', '.join(x.stem for x in sorted(BASELINES.glob('*.json'))) or 'none'})")
    return json.loads(found[0].read_text(encoding="utf-8")), HERE.parent / "runs"


def _codes(text: str) -> list[bytes]:
    raw = base64.b64decode(text)
    return [raw[i:i + 2] for i in range(0, len(raw), 2)]


def first_change(old: dict, new: dict) -> dict | None:
    """The first row (from 0) that differs: ``answer``: the same question, another answer, so the pilot changed; ``question``: the game
    itself differs although every answer before was the same (another engine, or a game that does not repeat); ``length``: one log goes on."""
    a, b = old.get("rows"), new.get("rows")
    if not a or not b:
        return {"kind": "no log", "row": None}
    asked, said = (_codes(a["asked"]), _codes(b["asked"])), (_codes(a["said"]), _codes(b["said"]))
    n = min(len(asked[0]), len(asked[1]))
    for i in range(n):
        if asked[0][i] != asked[1][i]:
            return {"kind": "question", "row": i}
        if said[0][i] != said[1][i]:
            return {"kind": "answer", "row": i}
    return None if len(asked[0]) == len(asked[1]) else {"kind": "length", "row": n}


def row_at(runs: Path | None, deal: dict, row: int | None) -> dict | None:
    """The turn, question, answer and reason at a row, while the game's log is still on disk."""
    if runs is None or row is None or not deal["run"].get("dir"):
        return None
    p = runs / deal["run"]["dir"] / "decisions" / f"seat{deal['run']['seat']}.jsonl"
    if not p.exists():
        return None
    with p.open(encoding="utf-8") as f:
        line = next((x for i, x in enumerate(f) if i == row), None)
    if line is None:
        return None
    r = json.loads(line)
    pick = (r.get("decision") or {}).get("choice")
    c = next((c for c in (r.get("legal") or {}).get("choices") or [] if isinstance(c, dict) and str(c.get("id", c.get("index"))) == str(pick)), None)
    said = f"{c.get('action') or ''} {c.get('name') or c.get('description') or ''}".strip() if c else json.dumps(r.get("decision"))[:80]
    return {"turn": r.get("turn"), "asked": str(r.get("message") or "")[:70], "said": said, "why": str(r.get("rationale") or "")[:160]}


def bench_result(old: dict, new: dict) -> str:
    """One deal: a deal without a win within the limit is slower than any win."""
    if "not played" in (old["result"], new["result"]):
        return "not played"
    a, b = (d["own_turn"] if d["result"] == "won" else None for d in (old, new))
    if a == b:
        return "same"
    if b is None or a is not None and b > a:
        return "slower"
    return "faster"


def bench_compare(old: dict, new: dict, old_runs: Path | None = None, new_runs: Path | None = None) -> dict:
    if old["own_turns"] != new["own_turns"]:
        raise SystemExit(f"different limits: {old['own_turns']} and {new['own_turns']} own turns")
    a = {(d["deck"], d["deal"]): d for d in old["deals"]}
    out = []
    for n in new["deals"]:
        o = a.pop((n["deck"], n["deal"]), None)
        if o is None:
            continue
        if (o["game_seed"], o["seats"]) != (n["game_seed"], n["seats"]):
            raise SystemExit(f"{n['deck']} deal {n['deal']} is another deal in the two records")
        d = {"deck": n["deck"], "deal": n["deal"], "result": bench_result(o, n), "old": {k: o[k] for k in ("result", "own_turn", "how", "why")},
             "new": {k: n[k] for k in ("result", "own_turn", "how", "why")}, "change": first_change(o, n)}
        if d["change"]:
            d["change"].update(old=row_at(old_runs, o, d["change"]["row"]), new=row_at(new_runs, n, d["change"]["row"]))
        out.append(d)
    decks = {k: Counter(d["result"] for d in out if d["deck"] == k) for k in dict.fromkeys(d["deck"] for d in out)}
    return {"old": old["build"], "new": new["build"], "deals": out, "decks": {k: dict(v) for k, v in decks.items()},
            "figures": {k: (old["decks"][k], new["decks"][k]) for k in decks},
            "engine_differs": old["build"].get("engine_files") != new["build"].get("engine_files")}


def bench_markdown(rep: dict) -> str:
    a, b = rep["old"]["commit"][:7], rep["new"]["commit"][:7]
    t = lambda d: f"turn {d['own_turn']}" if d["result"] == "won" else d["result"]
    show = lambda v: "-" if v is None else str(v)
    L = [f"Goldfish benchmark: `{a}` (old) against `{b}` (new), {len(rep['deals'])} deals."]
    if rep["engine_differs"]:
        L += ["", "**The two were played with different engine files:** a difference need not come from the pilots."]
    L += ["", "| Deck | Faster | Same | Slower | Won | Median (won) | Mean | Certain wins missed | Wins begun and finished | Payments that failed |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for k, c in rep["decks"].items():
        o, n = rep["figures"][k]
        of = lambda f, key: f"{f[key]['n']} of {f[key]['of']}"
        L.append(f"| {k} | {c.get('faster', 0)} | {c.get('same', 0)} | {c.get('slower', 0)} | {o['won']} of {o['played']} -> {n['won']} of {n['played']} | "
                 f"{show(o['median'])} -> {show(n['median'])} | {show(o['mean'])} -> {show(n['mean'])} | "
                 + " | ".join(f"{of(o, key)} -> {of(n, key)}" for key in ("win_missed", "win_finished", "payment_failed")) + " |")
    same = [d for d in rep["deals"] if d["change"] is None]
    L += ["", f"Decision for decision the same: {len(same)} of {len(rep['deals'])} deals. The others, with the first row (from 0) that differs:", "",
          "| Deck | Deal | Old | New | Result | First difference |", "|---|---|---|---|---|---|"]
    word = {"answer": "the pilot answers otherwise", "question": "the game itself differs (engine, or not repeatable)", "length": "one game goes on",
            "no log": "no decision log"}
    for d in rep["deals"]:
        c = d["change"]
        if c is None:
            continue
        text = word[c["kind"]] + ("" if c["row"] is None else f", row {c['row']}")
        x, y = c.get("old"), c.get("new")
        if x or y:
            text += f", round {(y or x)['turn']}, \"{(y or x)['asked']}\": {x['said'] if x else '(log gone)'} -> {y['said'] if y else '(log gone)'}"
            text += f" ({y['why']})" if y else ""
        L.append(f"| {d['deck']} | {d['deal']} | {t(d['old'])} | {t(d['new'])} | {'**slower**' if d['result'] == 'slower' else d['result']} | "
                 f"{text.replace('|', '/')} |")
    return "\n".join(L) + "\n"


def bench_main(a: argparse.Namespace) -> int:
    (old, ro), (new, rn) = bench_load(str(a.old)), bench_load(str(a.new))
    rep = bench_compare(old, new, ro, rn)
    md = bench_markdown(rep)
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps(rep, indent=1), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(md)
    return int(any(d["result"] in ("slower", "not played") for d in rep["deals"]))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--old", required=True, type=Path)
    ap.add_argument("--new", required=True, type=Path)
    ap.add_argument("--out")
    ap.add_argument("--json")
    ap.add_argument("--mode", default="gf", help="game mode to compare (gf or ia, or 'all'); default gf")
    ap.add_argument("--benchmark", action="store_true", help="compare two builds' goldfish benchmarks")
    a = ap.parse_args()
    if a.benchmark:
        return bench_main(a)
    mode = None if a.mode == "all" else a.mode
    rep = build(a.old, a.new, mode)
    md = markdown(rep)
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps(rep, indent=1), encoding="utf-8")
    if not a.out:
        sys.stdout.reconfigure(encoding="utf-8")
        print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
