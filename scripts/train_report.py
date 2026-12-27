"""Training round report: wins per deck and mode by the winner's own turn, split by table, seeds and pairing.

    .venv\\Scripts\\python.exe scripts\\train_report.py runs\\tr-r01 [--out FILE.md] [--json FILE.json]

Reads runs/<round>/manifest.json (written by scripts/train_round.py) and each game's game.json from the run folders
runs/<round>-<cell>/. The winner's OWN turn is the number of turns the winner itself had taken when the game ended,
counted from the engine's game log (privileged/game_events.jsonl: 'TURN n for <player>' lines, plus turn 1, which has
no such line, for the starting player); if that log is absent, the highest turn among the winner's own decision rows.
A game with no winner (stalled, timed out, failed, drawn) is listed separately and never counted as a loss or as seats
played. Deck = seat name without its trailing digit.

M0 metrics (docs/cedh/architecture/AUDIT.md section 5; csi/metrics.py): each game's agents.json csi.m0 per seat, summed
per deck and mode: planning calls, plans committed / completed / abandoned (by reason), unexpected prompts, rolled-back
casts and hidden abilities, module and loop runs, winning-position recognition, conversion and missed wins. Losses are
classified from the engine's 'lost the game due ...' lines: decked, or life lost on the seat's own turn (self-inflicted
in goldfish, where opponents never act on our turn).
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECK_ORDER = ["BlueFarm", "Kinnan", "RogThras", "Sisay"]
BUCKETS = [str(i) for i in range(1, 11)] + ["11+"]


def deck_of(seat_name: str) -> str:
    return re.sub(r"\d+$", "", seat_name)


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def own_turn(game_dir: Path, winner: str, winner_seat: int | None) -> tuple[int | None, bool | None, str]:
    """(the winner's own turn number at the end, whether the game ended on its own turn, source)."""
    ev = game_dir / "privileged" / "game_events.jsonl"
    if ev.exists():
        first = None
        n = 0
        last = None
        turn1 = False       # the log sometimes has a 'TURN 1' line: then the first active player is not added again
        with ev.open(encoding="utf-8") as f:
            for line in f:
                if first is None and '"state_snapshot"' in line:
                    try:
                        first = json.loads(line).get("active_player")
                    except ValueError:
                        pass
                    continue
                if "TURN " in line[:60]:
                    m = re.search(r"TURN (\d+) for <font[^>]*>([^<]+)</font>", line)
                    if m:
                        last = m.group(2)
                        n += m.group(2) == winner
                        turn1 = turn1 or m.group(1) == "1"
        if first is not None:
            n += first == winner and not turn1
            last = last or first
            return n, last == winner, "game log"
    if winner_seat is not None:
        p = game_dir / "decisions" / f"seat{winner_seat}.jsonl"
        if p.exists():
            turns = []
            with p.open(encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if r.get("active_player") == winner and r.get("turn"):
                        turns.append(int(r["turn"]))
            if turns:
                return max(turns), None, "decision rows"
    return None, None, "unknown"


def find_game_dir(run_dir: Path, game_index: int) -> Path | None:
    best = None
    for d in sorted(run_dir.glob(f"20[0-9][0-9]*-g{game_index + 1:02d}-*")):
        if (d / "game.json").exists():
            best = d                                           # a replayed game: the latest record wins
    return best


def load_games(round_dir: Path) -> tuple[dict, list[dict]]:
    manifest = json.loads((round_dir / "manifest.json").read_text(encoding="utf-8"))
    runs = round_dir.parent
    rows = []
    for m in manifest["games"]:
        row = dict(m, game_id=None, status="missing", termination_reason=None, winner=None, winner_deck=None,
                   game_turns=None, own_turn=None, own_turn_on_own_turn=None, own_turn_source=None,
                   started_at=None, finished_at=None, duration_s=None, dir=None)
        d = find_game_dir(runs / m["run_id"], m["game_index"])
        if d is not None:
            g = json.loads((d / "game.json").read_text(encoding="utf-8"))
            row.update(game_id=d.name, dir=str(d), status=g.get("status") if g.get("finished_at") else "running",
                       termination_reason=g.get("termination_reason"), winner=g.get("winner"),
                       game_turns=g.get("turns"), started_at=g.get("started_at"), finished_at=g.get("finished_at"),
                       duration_s=g.get("duration_s"))
            if g.get("winner") and g.get("status") == "completed":
                row["winner_deck"] = deck_of(g["winner"])
                row["own_turn"], row["own_turn_on_own_turn"], row["own_turn_source"] = own_turn(
                    d, g["winner"], g.get("winner_seat"))
        rows.append(row)
    return manifest, rows


def _events(game_dir: Path):
    priv = game_dir / "privileged"
    for name in ("server_game_events.jsonl", "server_game_events.jsonl.gz"):
        f = priv / name
        if f.exists():
            opener = gzip.open if f.suffix == ".gz" else open
            with opener(f, "rt", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if '"turn_change"' in line or "lost the game due" in line:
                        try:
                            yield json.loads(line)
                        except ValueError:
                            continue
            return


LOSS_RE = re.compile(r"^(?P<name>\S+) lost the game due (?P<why>.+)$")


def losses(game_dir: Path) -> dict[str, dict]:
    """{seat name: {why, turn, active, self_inflicted}} from the engine's loss lines."""
    out: dict[str, dict] = {}
    active, turn = None, None
    for e in _events(game_dir):
        if e.get("type") == "turn_change":
            active, turn = e.get("active_player"), e.get("turn")
            continue
        m = LOSS_RE.match(str(e.get("message") or ""))
        if not m or m.group("name") in out:
            continue
        why = m.group("why").strip()
        kind = "decked" if "library" in why else ("own_turn_life" if active == m.group("name") and "life" in why
                                                  else "other")
        out[m.group("name")] = {"why": why, "turn": turn, "active": active, "kind": kind}
    return out


def load_m0(row: dict) -> dict[str, dict]:
    """{seat name: csi.m0} for the game (seats in played order = agents.json's seat indices)."""
    if not row.get("dir"):
        return {}
    f = Path(row["dir"]) / "agents.json"
    if not f.exists():
        return {}
    try:
        agents = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    g = json.loads((Path(row["dir"]) / "game.json").read_text(encoding="utf-8"))
    names = {str(s.get("seat")): s.get("name") for s in g.get("seats") or []}
    out = {}
    for idx, a in agents.items():
        m0 = ((a or {}).get("csi") or {}).get("m0")
        if m0 and names.get(idx):
            out[names[idx]] = m0
    return out


def _merge(d: dict, add: dict) -> None:
    for k, v in (add or {}).items():
        d[k] = d.get(k, 0) + v


def m0_for(rows: list[dict], deck: str) -> dict:
    """The M0 counters of every seat of `deck` in `rows`, summed."""
    agg = {"seats": 0, "seats_with_m0": 0, "planning_calls": 0, "planning_by_name": {}, "planning_while_live": 0,
           "max_planning_per_decision": 0, "turns_with_planning": 0,
           "plans_committed": 0, "plans_completed": 0, "plans_handed_over": 0, "plans_abandoned": {},
           "unexpected_prompts": 0, "unexpected_by_kind": {}, "unexpected_samples": [],
           "rolled_back_casts": 0, "rolled_back_cards": {}, "hidden_abilities": 0, "hidden_by_ability": {},
           "modules": {}, "win_seen_seats": 0, "converted": 0, "missed_win_turns": 0, "seats_with_missed_win": 0,
           "first_win_seen": [], "losses": {}, "self_inflicted_losses": 0,
           "goldfish_audited_seats": 0, "goldfish": {"interaction_casts": 0, "holds": 0, "risky_waits": 0,
                                                     "interaction_recs": 0}, "goldfish_samples": [],
           "coord_prompts": 0, "coord_handled": {}, "coord_unexpected": 0, "coord_unexpected_by_key": {},
           "coord_unexpected_samples": [], "coord_abandoned": 0, "coord_abandoned_by_objective": {},
           "coord_ends": {"explained": 0, "silent": 0, "turn_ended_live": 0}, "coord_silent_samples": []}
    for r in rows:
        if r["status"] == "missing":
            continue
        m0s = r.get("_m0") or {}
        lost = r.get("_losses") or {}
        for s in r["seats"]:
            if deck_of(s) != deck:
                continue
            agg["seats"] += 1
            if s in lost:
                k = lost[s]["kind"]
                agg["losses"][k] = agg["losses"].get(k, 0) + 1
                if k == "decked" or (k == "own_turn_life" and r["mode"] == "gf"):
                    agg["self_inflicted_losses"] += 1
            m = m0s.get(s)
            if not m:
                continue
            agg["seats_with_m0"] += 1
            pl = m.get("planning") or {}
            agg["planning_calls"] += pl.get("total", 0)
            _merge(agg["planning_by_name"], pl.get("by_name"))
            agg["planning_while_live"] += pl.get("while_live", 0)
            agg["max_planning_per_decision"] = max(agg["max_planning_per_decision"], pl.get("max_per_decision", 0))
            agg["turns_with_planning"] += len(pl.get("by_turn") or {})
            p = m.get("plans") or {}
            agg["plans_committed"] += p.get("committed", 0)
            agg["plans_completed"] += p.get("completed", 0)
            agg["plans_handed_over"] += p.get("handed_over", 0)
            _merge(agg["plans_abandoned"], p.get("abandoned"))
            u = m.get("unexpected") or {}
            agg["unexpected_prompts"] += u.get("count", 0)
            _merge(agg["unexpected_by_kind"], u.get("by_kind"))
            for x in (u.get("samples") or [])[:3]:
                if len(agg["unexpected_samples"]) < 10:
                    agg["unexpected_samples"].append(dict(x, game=r["game_id"], seat=s))
            rb = m.get("rolled_back") or {}
            agg["rolled_back_casts"] += rb.get("count", 0)
            _merge(agg["rolled_back_cards"], rb.get("cards"))
            h = m.get("hidden") or {}
            agg["hidden_abilities"] += h.get("count", 0)
            _merge(agg["hidden_by_ability"], h.get("by_ability"))
            for name, mod in (m.get("modules") or {}).items():
                a = agg["modules"].setdefault(name, {"started": 0, "runs": 0, "completed": 0, "failed": 0, "ended": {}})
                for k in ("started", "runs", "completed", "failed"):
                    a[k] += mod.get(k, 0)
                _merge(a["ended"], mod.get("ended"))
            g = m.get("goldfish")
            if g is not None:                                  # M3: goldfish.audit's last-line assertion
                agg["goldfish_audited_seats"] += 1
                for k in agg["goldfish"]:
                    agg["goldfish"][k] += g.get(k, 0)
                for x in (g.get("samples") or [])[:3]:
                    if len(agg["goldfish_samples"]) < 10:
                        agg["goldfish_samples"].append(dict(x, game=r["game_id"], seat=s))
            c = m.get("coord")                                 # M4: the stack coordinator's counters
            if c is not None:
                agg["coord_prompts"] += c.get("prompts", 0)
                _merge(agg["coord_handled"], c.get("handled"))
                cu = c.get("unexpected") or {}
                agg["coord_unexpected"] += cu.get("count", 0)
                _merge(agg["coord_unexpected_by_key"], cu.get("by_key"))
                for x in (cu.get("samples") or [])[:3]:
                    if len(agg["coord_unexpected_samples"]) < 10:
                        agg["coord_unexpected_samples"].append(dict(x, game=r["game_id"], seat=s))
                ca = c.get("abandoned") or {}
                agg["coord_abandoned"] += ca.get("count", 0)
                for obj, reasons in (ca.get("by_objective") or {}).items():
                    _merge(agg["coord_abandoned_by_objective"].setdefault(obj, {}), reasons)
                ce = c.get("ends") or {}
                for k in agg["coord_ends"]:
                    agg["coord_ends"][k] += ce.get(k, 0)
                for x in (ce.get("samples") or [])[:3]:
                    if len(agg["coord_silent_samples"]) < 10:
                        agg["coord_silent_samples"].append(dict(x, game=r["game_id"], seat=s))
            w = m.get("wins") or {}
            if w.get("seen_turns"):
                agg["win_seen_seats"] += 1
                agg["first_win_seen"].append(w.get("first_seen"))
            agg["converted"] += bool(w.get("converted"))
            missed = w.get("missed_turns") or []
            agg["missed_win_turns"] += len(missed)
            agg["seats_with_missed_win"] += bool(missed)
    agg["conversion_rate"] = round(agg["converted"] / agg["win_seen_seats"], 3) if agg["win_seen_seats"] else None
    return agg


def decided(r: dict) -> bool:
    return r["status"] == "completed" and bool(r["winner"])


def stats_for(rows: list[dict], deck: str) -> dict:
    seats = sum(1 for r in rows if decided(r) for s in r["seats"] if deck_of(s) == deck)
    wins = [r for r in rows if decided(r) and r["winner_deck"] == deck]
    turns = sorted(r["own_turn"] for r in wins if r["own_turn"])
    dist = Counter("11+" if t > 10 else str(t) for t in turns)
    return {"seats": seats, "wins": len(wins), "win_rate": round(len(wins) / seats, 4) if seats else None,
            "own_turns": turns, "dist": {b: dist.get(b, 0) for b in BUCKETS},
            "median": statistics.median(turns) if turns else None,
            "mean": round(statistics.fmean(turns), 2) if turns else None,
            "earliest": turns[0] if turns else None, "latest": turns[-1] if turns else None}


SPLITS = {"overall": lambda r: "all", "table": lambda r: r["table"], "seeds": lambda r: r["seeds"],
          "table+seeds": lambda r: f"{r['table']}/{r['seeds']}",
          "pairing": lambda r: r["pairing"] or "single (all four decks)"}


def build(manifest: dict, rows: list[dict]) -> dict:
    out: dict = {"round": manifest["round"], "seed": manifest["seed"], "number": manifest["number"],
                 "build": manifest.get("build"), "splits": {}}
    for name, key in SPLITS.items():
        sp: dict = {}
        for mode in ("gf", "ia"):
            for val in sorted({key(r) for r in rows if r["mode"] == mode}):
                sub = [r for r in rows if r["mode"] == mode and key(r) == val]
                sp.setdefault(val, {})[mode] = {d: stats_for(sub, d) for d in DECK_ORDER}
        out["splits"][name] = sp
    nowin = [r for r in rows if not decided(r)]
    for r in rows:
        r["_m0"] = load_m0(r)
        r["_losses"] = losses(Path(r["dir"])) if r.get("dir") else {}
    out["m0"] = {mode: {d: m0_for([r for r in rows if r["mode"] == mode], d) for d in DECK_ORDER}
                 for mode in ("gf", "ia") if any(r["mode"] == mode for r in rows)}
    out["no_winner"] = {"by_reason": dict(Counter(f"{r['status']}/{r['termination_reason']}" for r in nowin)),
                        "games": [{k: r[k] for k in ("cell", "game_id", "status", "termination_reason", "game_turns")}
                                  for r in nowin]}
    out["counts"] = {"games": len(rows), "decided": sum(decided(r) for r in rows), "no_winner": len(nowin),
                     "missing": sum(r["status"] == "missing" for r in rows)}
    # throughput
    cells: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        cells[r["cell"]].append(r)
    cell_rows = []
    for cid, rs in cells.items():
        st = [_t(r["started_at"]) for r in rs if r["started_at"]]
        en = [_t(r["finished_at"]) for r in rs if r["finished_at"]]
        wall = (max(en) - min(st)).total_seconds() if st and en else None
        cell_rows.append({"cell": cid, "games": len(rs), "finished": sum(1 for r in rs if r["finished_at"]),
                          "wall_s": round(wall, 1) if wall is not None else None,
                          "game_s": [r["duration_s"] for r in rs]})
    all_st = [_t(r["started_at"]) for r in rows if r["started_at"]]
    all_en = [_t(r["finished_at"]) for r in rows if r["finished_at"]]
    span = (max(all_en) - min(all_st)).total_seconds() if all_st and all_en else None
    nfin = sum(1 for r in rows if r["finished_at"])
    out["throughput"] = {"cells": cell_rows, "round_wall_s": round(span, 1) if span else None,
                         "finished_games": nfin,
                         "games_per_hour": round(nfin / (span / 3600), 2) if span else None,
                         "note": "round wall time is first game start to last game end; it includes idle gaps if the "
                                 "round was run in several sittings"}
    out["games"] = [{"cell": r["cell"], "game_id": r["game_id"], "mode": r["mode"], "seeds": r["seeds"],
                     "table": r["table"], "seats": r["seats"], "winner": r["winner"], "winner_deck": r["winner_deck"],
                     "game_turns": r["game_turns"], "own_turn": r["own_turn"],
                     "ended_on_winners_turn": r["own_turn_on_own_turn"], "own_turn_source": r["own_turn_source"],
                     "status": r["status"], "termination_reason": r["termination_reason"]} for r in rows]
    return out


def fmt_row(label: str, s: dict) -> str:
    rate = f"{s['win_rate'] * 100:.0f}%" if s["win_rate"] is not None else "-"
    return (f"| {label} | {s['seats']} | {s['wins']} | {rate} | " + " | ".join(str(s["dist"][b]) for b in BUCKETS) +
            f" | {s['median'] if s['median'] is not None else '-'} | {s['mean'] if s.get('mean') is not None else '-'} | {s['earliest'] or '-'} | {s['latest'] or '-'} |")


def markdown(rep: dict) -> str:
    b = rep.get("build") or {}
    L = [f"# Training round {rep['round']}", "",
         f"seed {rep['seed']}, number {rep['number']}; build {str(b.get('head'))[:8]}"
         f"{' (dirty tree)' if b.get('dirty') else ''}; {rep['counts']['decided']}/{rep['counts']['games']} games "
         f"with a winner, {rep['counts']['no_winner']} without ({rep['counts']['missing']} never recorded).", "",
         "Winner's own turn: turns the winner itself had taken (not game turns / 4). Win rate = wins / seats played in "
         "games that had a winner.", ""]
    head = "| Deck | Seats | Wins | Rate | " + " | ".join(BUCKETS) + " | Median | Mean | Earliest | Latest |"
    sep = "|---|---|---|---|" + "---|" * (len(BUCKETS) + 4)
    names = {"overall": "Overall", "table": "By table class", "seeds": "By seeds class",
             "table+seeds": "By table class and seeds class", "pairing": "By pairing"}
    for sname, sp in rep["splits"].items():
        L += [f"## {names[sname]}", ""]
        for val in sp:
            for mode in ("gf", "ia"):
                if mode not in sp[val]:
                    continue
                title = f"mode {mode}" + ("" if sname == "overall" else f", {val}")
                L += [f"### {title}", "", head, sep]
                L += [fmt_row(d, sp[val][mode][d]) for d in DECK_ORDER]
                L.append("")
    L += m0_markdown(rep.get("m0") or {})
    nw = rep["no_winner"]
    L += ["## Games with no winner (not counted as losses)", ""]
    if nw["games"]:
        L += ["by reason: " + ", ".join(f"{k} x{v}" for k, v in nw["by_reason"].items()), "",
              "| Cell | Game | Status | Reason | Game turns |", "|---|---|---|---|---|"]
        L += [f"| {g['cell']} | {g['game_id'] or '-'} | {g['status']} | {g['termination_reason']} | {g['game_turns']} |"
              for g in nw["games"]]
    else:
        L.append("none")
    t = rep["throughput"]
    L += ["", "## Throughput", "",
          f"{t['finished_games']} finished games in {t['round_wall_s']} s wall: {t['games_per_hour']} games/hour. "
          f"{t['note']}.", "", "| Cell | Games | Finished | Wall s | Game s |", "|---|---|---|---|---|"]
    L += [f"| {c['cell']} | {c['games']} | {c['finished']} | {c['wall_s']} | {c['game_s']} |" for c in t["cells"]]
    L += ["", "## Games", "",
          "| Cell | Game | Seats (played order) | Winner | Deck | Game turns | Own turn | Status |",
          "|---|---|---|---|---|---|---|---|"]
    for g in rep["games"]:
        own = g["own_turn"] if g["own_turn"] is not None else "-"
        if g["ended_on_winners_turn"] is False:
            own = f"{own} (won on an opponent's turn)"
        L.append(f"| {g['cell']} | {g['game_id'] or '-'} | {', '.join(g['seats'])} | {g['winner'] or '-'} | "
                 f"{g['winner_deck'] or '-'} | {g['game_turns'] if g['game_turns'] is not None else '-'} | {own} | "
                 f"{g['status']}{'/' + str(g['termination_reason']) if g['status'] != 'completed' else ''} |")
    return "\n".join(L) + "\n"


def _top(d: dict, n: int = 4) -> str:
    return "; ".join(f"{k} x{v}" for k, v in sorted(d.items(), key=lambda kv: -kv[1])[:n]) or "-"


def m0_markdown(m0: dict) -> list[str]:
    if not m0:
        return []
    L = ["## M0 metrics (csi/metrics.py; AUDIT.md section 5)", "",
         "Per deck, summed over its seats. Planning = strategic-context builds are in csi_stats; here: win searches, "
         "valuations and deck simulator runs. While live = planning calls made while a plan or loop was running. "
         "Recognised = seats where a verified win (model or deck simulator kill) was found; converted = won on that "
         "turn; missed = turns with a verified win the seat did not win on. Self-inflicted = decked, or (goldfish) "
         "died on its own turn.", ""]
    for mode, decks in m0.items():
        L += [f"### mode {mode}", "",
              "| Deck | Seats (m0) | Planning calls | While live | Max/decision | Plans c/done/abandoned | Unexpected "
              "prompts | Rolled back | Hidden | Recognised | Converted | Missed turns | Self-inflicted |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for d in DECK_ORDER:
            a = decks.get(d)
            if not a:
                continue
            ab = sum(a["plans_abandoned"].values())
            L.append(f"| {d} | {a['seats']} ({a['seats_with_m0']}) | {a['planning_calls']} | {a['planning_while_live']} | "
                     f"{a['max_planning_per_decision']} | {a['plans_committed']}/{a['plans_completed']}/{ab} | "
                     f"{a['unexpected_prompts']} | {a['rolled_back_casts']} | {a['hidden_abilities']} | "
                     f"{a['win_seen_seats']} | {a['converted']} | {a['missed_win_turns']} | {a['self_inflicted_losses']} |")
        L.append("")
        for d in DECK_ORDER:
            a = decks.get(d)
            if not a or not a["seats_with_m0"]:
                continue
            mods = "; ".join(f"{n}: {x['started']} started, {x['runs']} turns, {x['completed']} won, {x['failed']} not "
                             f"(ended: {_top(x['ended'], 3)})" for n, x in a["modules"].items()
                             if x["started"] or x["runs"] or x["ended"]) or "-"
            L += [f"- **{d}** planning by name: {_top(a['planning_by_name'], 6)}. Plans abandoned: "
                  f"{_top(a['plans_abandoned'])}. Modules: {mods}. Unexpected prompts by kind: "
                  f"{_top(a['unexpected_by_kind'])}. Rolled back: {_top(a['rolled_back_cards'])}. Hidden: "
                  f"{_top(a['hidden_by_ability'])}. Losses: {_top(a['losses'])}."]
            L.append(f"  - Stack coordinator (M4): {a['coord_prompts']} prompts during a live step, handled by "
                     f"{_top(a['coord_handled'], 5)}; unexpected prompts {a['coord_unexpected']} "
                     f"({_top(a['coord_unexpected_by_key'], 6)}); abandonments {a['coord_abandoned']} "
                     f"({'; '.join(o + ': ' + _top(r, 3) for o, r in a['coord_abandoned_by_objective'].items()) or '-'}); "
                     f"executor ends explained {a['coord_ends']['explained']}, silent {a['coord_ends']['silent']}, "
                     f"turn ended with the loop live {a['coord_ends']['turn_ended_live']}.")
            if a.get("goldfish_audited_seats"):
                gg = a["goldfish"]
                L.append(f"  - Goldfish assertion ({a['goldfish_audited_seats']} seats): interaction casts "
                         f"{gg['interaction_casts']}, holds {gg['holds']}, RISKY waits {gg['risky_waits']}, interaction "
                         f"recommendations {gg['interaction_recs']}." + "".join(
                             f" [{x['game']} {x['seat']} t{x['turn']} {x['what']}: {x['detail']}]"
                             for x in a["goldfish_samples"][:3]))
        L.append("")
    return L


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("round_dir", help="runs/<round>")
    ap.add_argument("--out")
    ap.add_argument("--json")
    a = ap.parse_args()
    manifest, rows = load_games(Path(a.round_dir))
    rep = build(manifest, rows)
    md = markdown(rep)
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps(rep, indent=1), encoding="utf-8")
    if not a.out:
        sys.stdout.reconfigure(encoding="utf-8")
        print(md)


if __name__ == "__main__":
    main()
