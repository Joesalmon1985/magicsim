"""Benchmark report for programmatic-agent runs (e.g. core-combat-pod-v1).

Usage:
    python scripts/benchmark_report.py runs/<run-id> [--out report.md] [--json stats.json]

Everything is read from files the run wrote: game.json, the per-seat decision logs, the
agents' own stats (agents.json) and the privileged engine logs (server_game_events.jsonl,
which only the observer writes). No number is estimated unless the table says so.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from commander_lab.catalogue import Catalogue  # noqa: E402

TAG = re.compile(r"<[^>]+>")
ID = r"\[([0-9a-f]{1,4})\]"
CAST = re.compile(r"^(?P<p>\w+) casts (?P<card>.+?) " + ID + r"(?: targeting .*?)? from (?P<zone>hand|command|graveyard|exile|library)")
DIED_BY = re.compile(r"^(?P<victim>.+?) " + ID + r" died by (?P<src>.+?) " + ID)
ENTER = re.compile(r"^(?P<p>\w+) puts (?P<card>.+?) " + ID + r" from (?P<zone>hand|stack) onto the Battlefield", re.I)
TOKEN = re.compile(r"^(?P<p>\w+) creates (?:a|an|\w+) (?P<card>.+?) " + ID + r" token")
ATTACKS = re.compile(r"^(?P<p>\w+) attacks (?P<d>\w+) with (?P<n>\d+) creatures?")
LOSE = re.compile(r"^(?P<p>\w+) loses (?P<n>\d+) life (?P<combat>at combat )?from (?P<src>.+?) " + ID)
BLOCKED = re.compile(r"^Attacker: (?P<a>.+?) " + ID + r" \((?P<pt>[\d/-]+)\) blocked by (?P<b>.+)$")
UNBLOCKED = re.compile(r"^Attacker: (?P<a>.+?) " + ID + r" \((?P<pt>[\d/-]+)\) unblocked")
LOST = re.compile(r"^(?P<p>\w+) has lost the game")
WON = re.compile(r"^(?P<p>\w+) has won the game")
DRAWS = re.compile(r"^(?P<p>\w+) draws (?P<n>a|one|two|three|four|five|six|seven|\d+) cards?")
NUM = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    out = []
    if not path.exists():
        return out
    for line in path.open(encoding="utf-8"):
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def analyse_game(gdir: Path, cat: Catalogue | None) -> dict[str, Any]:
    game = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    names = [s["name"] for s in game["seats"]]
    commanders = {s["name"]: s.get("commander") for s in game["seats"]}
    g: dict[str, Any] = {"game_id": game["game_id"], "status": game.get("status"), "winner": game.get("winner"),
                         "termination_reason": game.get("termination_reason"), "turns": game.get("turns"),
                         "elimination_order": game.get("elimination_order") or [], "seat_order": names,
                         "errors": game.get("errors") or [], "duration_s": None}
    try:
        from datetime import datetime
        t0 = datetime.fromisoformat(game["started_at"])
        t1 = datetime.fromisoformat(game.get("finished_at") or game.get("ended_at"))
        g["duration_s"] = round((t1 - t0).total_seconds(), 1)
    except Exception:  # noqa: BLE001
        pass
    per = {n: Counter() for n in names}
    owner: dict[str, str] = {}
    dmg_to = defaultdict(Counter)        # victim -> source player -> life lost
    cmd_dmg = defaultdict(Counter)       # victim -> commander's player -> combat damage
    last_hit: dict[str, tuple[str, str, bool]] = {}
    life_last: dict[str, int] = {}
    library_first: dict[str, int] = {}
    library_last: dict[str, int] = {}
    eliminated_turn: dict[str, int] = {}
    turn = 0
    turn_order: list[str] = []
    removal_names = set()
    observer = load_jsonl(gdir / "privileged" / "game_events.jsonl")
    if observer:
        # the observer's log is ordered and carries the full action text (casts with targets, draws, deaths)
        events = sorted(observer, key=lambda e: int(e.get("seq") or 0))
    else:
        events = load_jsonl(gdir / "privileged" / "server_game_events.jsonl")
    for ev in events:
        if ev.get("type") == "state_snapshot" and str(ev.get("turn") or "").isdigit():
            g["rounds"] = max(g.get("rounds") or 0, int(ev["turn"]))
        if ev.get("type") == "turn_change":
            turn = ev.get("turn") or turn
        st = ev.get("state") or (ev if ev.get("type") == "state_snapshot" else None)
        if st and st.get("active_player") in per and st["active_player"] not in turn_order:
            turn_order.append(st["active_player"])
        if st:
            turn = int(st.get("turn") or turn)
            for p in st.get("players", []):
                n = p.get("name")
                if n in per and n not in eliminated_turn:
                    life_last[n] = p.get("life")
                    lib = p.get("library_size", p.get("library_count"))
                    if isinstance(lib, int):
                        library_first.setdefault(n, lib)
                        library_last[n] = lib
        if ev.get("type") != "game_action":
            continue
        msg = TAG.sub("", ev.get("message") or "").strip()
        m = CAST.match(msg)
        if m:
            p, card, cid, zone = m["p"], m["card"], m[3], m["zone"]
            owner[cid] = p
            if p in per:
                per[p]["spells_cast"] += 1
                e = cat.get(card) if cat else None
                if e and "Creature" in e.get("types", []):
                    per[p]["creatures_cast"] += 1
                if zone == "command":
                    per[p]["commander_casts"] += 1
                if e and set(e.get("classes", [])) & {"targeted_removal", "mass_removal"} and "Creature" not in e.get("types", []):
                    per[p]["removal_spells"] += 1
                    removal_names.add(card)
            continue
        m = ENTER.match(msg) or TOKEN.match(msg)
        if m:
            owner.setdefault(m[3], m["p"])
            if TOKEN.match(msg) and m["p"] in per:
                per[m["p"]]["tokens_created"] += 1
            continue
        m = ATTACKS.match(msg)
        if m and m["p"] in per:
            per[m["p"]]["attack_declarations"] += 1
            per[m["p"]]["attackers_declared"] += int(m["n"])
            per[m["d"]]["times_attacked"] += 1 if m["d"] in per else 0
            continue
        m = BLOCKED.match(msg)
        if m:
            att_owner = owner.get(m[2])
            blockers = len(re.findall(ID, m["b"]))
            # the blocking player is the defender: credit blocks to whoever controls the first blocker
            bid = re.search(ID, m["b"])
            bown = owner.get(bid.group(1)) if bid else None
            if bown in per:
                per[bown]["blocks"] += blockers
            if att_owner in per:
                per[att_owner]["attackers_blocked"] += 1
            continue
        m = UNBLOCKED.match(msg)
        if m and owner.get(m[2]) in per:
            per[owner[m[2]]]["attackers_unblocked"] += 1
            continue
        m = LOSE.match(msg)
        if m and m["p"] in per:
            victim, n, src, sid, combat = m["p"], int(m["n"]), m["src"], m[5], bool(m["combat"])
            src_player = owner.get(sid)
            if src_player is None and cat is not None:
                for nm, c in commanders.items():
                    if c and src.lower().startswith(c.lower()[:12]):
                        src_player = nm
            src_player = src_player or "unattributed"
            dmg_to[victim][src_player] += n
            if src_player in per and src_player != victim:
                per[src_player]["damage_to_opponents" if combat else "life_loss_to_opponents"] += n
            if combat:
                for nm, c in commanders.items():
                    if c and src == c and src_player == nm:
                        cmd_dmg[victim][nm] += n
            last_hit[victim] = (src_player, src, combat)
            continue
        m = DIED_BY.match(msg)
        if m:
            killer = owner.get(m[4])
            victim_owner = owner.get(m[2])
            if killer in per and victim_owner != killer:
                per[killer]["removal_kills"] += 1
            continue
        m = DRAWS.match(msg)
        if m and m["p"] in per:
            per[m["p"]]["draw_messages"] += NUM.get(m["n"], int(m["n"]) if m["n"].isdigit() else 1)
            continue
        m = LOST.match(msg)
        if m and m["p"] in per:
            eliminated_turn[m["p"]] = turn
    causes = {}
    for victim in g["elimination_order"] or list(eliminated_turn):
        life = life_last.get(victim)
        cmd = max(cmd_dmg[victim].values(), default=0)
        hit = last_hit.get(victim)
        if cmd >= 21:
            cause = f"21 commander damage from {max(cmd_dmg[victim], key=cmd_dmg[victim].get)}"
        elif hit and (life is None or life <= 0):
            cause = f"{'combat damage' if hit[2] else 'life loss'} from {hit[1]} ({hit[0]})"
        elif library_last.get(victim) == 0:
            cause = "drew from an empty library"
        else:
            cause = "unknown (engine reported loss)"
        causes[victim] = {"cause": cause, "turn": eliminated_turn.get(victim), "final_life": life}
    g["eliminations"] = causes
    g["turn_order"] = turn_order or names
    g["life_final"] = life_last
    g["damage_received"] = {v: dict(c) for v, c in dmg_to.items()}
    g["commander_damage"] = {v: dict(c) for v, c in cmd_dmg.items() if c}
    for n in names:
        if n in library_first and n in library_last:
            per[n]["library_decrease"] = library_first[n] - library_last[n]
    # decision logs
    dec = {}
    for n_i, n in enumerate(names):
        rows = load_jsonl(gdir / "decisions" / f"seat{n_i}.jsonl")
        src = Counter(r.get("source") for r in rows)
        lead = Counter()
        kinds = Counter()
        lat = [r.get("latency_ms") for r in rows if r.get("source") == "generalist" and isinstance(r.get("latency_ms"), (int, float))]
        invalid = sum((len(v) if isinstance(v := r.get("invalid_attempts"), list) else int(v or 0)) for r in rows)
        engine_err = sum(1 for r in rows if r.get("engine_error"))
        llm_calls = sum(1 for r in rows if str(r.get("source", "")).startswith("llm"))
        usage_rows = sum(1 for r in rows if r.get("usage"))
        idle_by_turn: dict[Any, tuple[int, int]] = {}
        for r in rows:
            try:
                pl = json.loads(r.get("plan") or "{}")
            except Exception:  # noqa: BLE001
                pl = {}
            if pl.get("lead"):
                lead[pl["lead"]] += 1
                kinds[pl.get("kind")] += 1
            obs = r.get("observation") or {}
            if r.get("active_player") == n and r.get("step") == "POSTCOMBAT_MAIN" and r.get("is_pass"):
                me = next((p for p in obs.get("board", []) if p.get("is_you")), None)
                if me:
                    lands = sum(1 for p in me.get("battlefield", []) if p.get("is_land") or "Land" in str(p.get("type_line", ""))
                                or (cat is not None and "Land" in ((cat.get(p.get("name")) or {}).get("types") or [])))
                    if lands:
                        idle_by_turn[r.get("turn")] = (obs.get("untapped_lands") or 0, lands)
        dec[n] = {"decisions": len(rows), "sources": dict(src), "lead_specialists": dict(lead), "kinds": dict(kinds),
                  "invalid_attempts": invalid, "engine_errors": engine_err, "llm_calls": llm_calls,
                  "rows_with_token_usage": usage_rows,
                  "mean_latency_ms": round(statistics.mean(lat), 2) if lat else None,
                  "p95_latency_ms": round(sorted(lat)[int(0.95 * (len(lat) - 1))], 2) if lat else None,
                  "idle_land_samples": list(idle_by_turn.values())}
    agents = {}
    if (gdir / "agents.json").exists():
        agents = json.loads((gdir / "agents.json").read_text(encoding="utf-8"))
    g["per_player"] = {n: dict(per[n]) for n in names}
    g["decisions"] = dec
    g["agents"] = agents
    g["removal_cards_cast"] = sorted(removal_names)
    return g


def summarize(games: list[dict[str, Any]]) -> dict[str, Any]:
    done = [g for g in games if g["status"] == "completed" and g["winner"]]
    wins = Counter(g["winner"] for g in done)
    players = sorted({n for g in games for n in g["seat_order"]})
    seat_wins = Counter(g["turn_order"].index(g["winner"]) for g in done if g["winner"] in g["turn_order"])
    agg = {p: Counter() for p in players}
    dec = {p: Counter() for p in players}
    lead = {p: Counter() for p in players}
    lat = defaultdict(list)
    unsupported = Counter()
    idle = defaultdict(list)
    for g in games:
        for p, c in g["per_player"].items():
            agg[p].update(c)
        for p, d in g["decisions"].items():
            dec[p]["decisions"] += d["decisions"]
            for k, v in d["sources"].items():
                dec[p][f"source:{k}"] += v
            dec[p]["invalid_attempts"] += d["invalid_attempts"]
            dec[p]["engine_errors"] += d["engine_errors"]
            dec[p]["llm_calls"] += d["llm_calls"]
            dec[p]["rows_with_token_usage"] += d["rows_with_token_usage"]
            lead[p].update(d["lead_specialists"])
            if d["mean_latency_ms"] is not None:
                lat[p].append(d["mean_latency_ms"])
            idle[p].extend(d["idle_land_samples"])
        for seat, a in (g.get("agents") or {}).items():
            unsupported.update(a.get("unsupported", {}))
    turns = [g["turns"] for g in done if g["turns"]]
    rounds = [g.get("rounds") for g in done if g.get("rounds")]
    durs = [g["duration_s"] for g in done if g["duration_s"]]
    first_out = Counter(g["elimination_order"][0] for g in done if g["elimination_order"])
    return {"games_attempted": len(games), "games_completed": len(done),
            "failed": [{"game_id": g["game_id"], "status": g["status"], "reason": g["termination_reason"]} for g in games if g not in done],
            "wins": dict(wins), "wins_by_seat_position": {str(k): v for k, v in sorted(seat_wins.items())},
            "first_eliminated": dict(first_out),
            "turns": {"mean": round(statistics.mean(turns), 1) if turns else None, "min": min(turns, default=None),
                      "max": max(turns, default=None), "median": statistics.median(turns) if turns else None},
            "rounds": {"mean": round(statistics.mean(rounds), 1) if rounds else None, "min": min(rounds, default=None),
                       "max": max(rounds, default=None), "median": statistics.median(rounds) if rounds else None},
            "duration_s": {"mean": round(statistics.mean(durs), 1) if durs else None},
            "per_player_totals": {p: dict(c) for p, c in agg.items()},
            "decisions": {p: dict(c) for p, c in dec.items()},
            "lead_specialists": {p: dict(c.most_common()) for p, c in lead.items()},
            "mean_latency_ms": {p: round(statistics.mean(v), 2) if v else None for p, v in lat.items()},
            "mana_efficiency": {p: (round(1 - sum(u for u, _ in v) / sum(t for _, t in v), 3) if v else None) for p, v in idle.items()},
            "unsupported": dict(unsupported.most_common()),
            "llm_calls_total": sum(c["llm_calls"] for c in dec.values()),
            "rows_with_token_usage_total": sum(c["rows_with_token_usage"] for c in dec.values()),
            "invalid_total": sum(c["invalid_attempts"] for c in dec.values()),
            "engine_errors_total": sum(c["engine_errors"] for c in dec.values())}


def render(s: dict[str, Any], games: list[dict[str, Any]], title: str) -> str:
    L = [f"# {title}", ""]
    L.append(f"- Games attempted: **{s['games_attempted']}**, completed with a winner: **{s['games_completed']}**")
    if s["failed"]:
        L.append("- Failed / no winner: " + "; ".join(f"{f['game_id']} ({f['status']}, {f['reason']})" for f in s["failed"]))
    L.append(f"- LLM requests: **{s['llm_calls_total']}** (decision rows carrying token usage: {s['rows_with_token_usage_total']})")
    L.append(f"- Invalid decisions (engine-rejected attempts): {s['invalid_total']}; engine errors on decisions: {s['engine_errors_total']}")
    t, rd = s["turns"], s["rounds"]
    L.append(f"- Game length: rounds (each player's turn counted once) mean {rd['mean']}, median {rd['median']}, range {rd['min']}–{rd['max']}; "
             f"player-turns mean {t['mean']} (range {t['min']}–{t['max']}); mean wall time {s['duration_s']['mean']} s")
    L += ["", "## Results", "", "| Player | Wins | First out |", "|---|---|---|"]
    for p in sorted(s["per_player_totals"]):
        L.append(f"| {p} | {s['wins'].get(p, 0)} | {s['first_eliminated'].get(p, 0)} |")
    L.append("")
    L.append("Wins by position in the actual turn order (0 = took the first turn): " + ", ".join(f"position {k}: {v}" for k, v in s["wins_by_seat_position"].items()))
    L += ["", "## Per-game outcomes", "", "| Game | Turn order (actual) | Winner | Rounds (player-turns) | Eliminations (round: player — cause) |", "|---|---|---|---|---|"]
    for g in games:
        el = "; ".join(f"R{v['turn']}: {k} — {v['cause']}" for k, v in g["eliminations"].items())
        L.append(f"| {g['game_id'][-9:]} | {', '.join(g['turn_order'])} | {g['winner'] or '—'} | {g.get('rounds')} ({g['turns']}) | {el} |")
    L += ["", "## Play statistics (totals over all games)", "",
          "| Player | Combat dmg to opps | Other life loss to opps | Spells cast | Creatures cast | Commander casts | Tokens | "
          "Attack decls | Attackers | Unblocked | Blocks made | Removal spells | Library decrease | Mana efficiency |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for p, c in sorted(s["per_player_totals"].items()):
        L.append(f"| {p} | {c.get('damage_to_opponents', 0)} | {c.get('life_loss_to_opponents', 0)} | {c.get('spells_cast', 0)} | "
                 f"{c.get('creatures_cast', 0)} | {c.get('commander_casts', 0)} | {c.get('tokens_created', 0)} | "
                 f"{c.get('attack_declarations', 0)} | {c.get('attackers_declared', 0)} | {c.get('attackers_unblocked', 0)} | "
                 f"{c.get('blocks', 0)} | {c.get('removal_spells', 0)} | {c.get('library_decrease', 0)} | "
                 f"{s['mana_efficiency'].get(p)} |")
    L += ["", "Notes: *Library decrease* counts every card leaving the library (draws, searches, mills) and is the "
          "available proxy for cards drawn — per-turn draws are not logged by the engine. *Mana efficiency* is 1 − "
          "(untapped lands ÷ lands) sampled at the player's last pass in their own second main phase each turn. Damage is attributed through "
          "the engine's object ids; anything that could not be attributed is listed as 'unattributed' in the JSON.", ""]
    L += ["## Commander damage (per game, victim ← commander's player)", ""]
    for g in games:
        if any(g["commander_damage"].values()):
            L.append(f"- {g['game_id'][-9:]}: " + "; ".join(f"{v} ← " + ", ".join(f"{k} {n}" for k, n in c.items()) for v, c in g["commander_damage"].items()))
    L += ["", "## Decisions", "", "| Player | Decisions | Generalist | Deterministic | Fallback | Mean latency ms |", "|---|---|---|---|---|---|"]
    for p, c in sorted(s["decisions"].items()):
        L.append(f"| {p} | {c.get('decisions', 0)} | {c.get('source:generalist', 0)} | {c.get('source:deterministic', 0)} | "
                 f"{c.get('source:fallback', 0)} | {s['mean_latency_ms'].get(p)} |")
    L += ["", "Decisions by lead specialist (the specialist contributing most to the chosen action):", ""]
    for p, c in sorted(s["lead_specialists"].items()):
        L.append(f"- {p}: " + ", ".join(f"{k} {v}" for k, v in c.items()))
    L += ["", "## Unsupported decision types and unknown cards", ""]
    if s["unsupported"]:
        for k, v in s["unsupported"].items():
            L.append(f"- {k}: {v}")
    else:
        L.append("- none recorded")
    errs = [(g["game_id"], e) for g in games for e in g["errors"]]
    L += ["", "## Engine / harness errors", ""]
    L += [f"- {gid}: {str(e.get('where'))}: {str(e.get('message'))[:200]}" for gid, e in errs] or ["- none"]
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run", nargs="+")
    ap.add_argument("--catalogue", default="data/catalogue/core-combat-pod-v1.json")
    ap.add_argument("--out")
    ap.add_argument("--json")
    ap.add_argument("--title", default="Benchmark report")
    a = ap.parse_args()
    cat = Catalogue.load(a.catalogue) if Path(a.catalogue).exists() else None
    gdirs = []
    for r in a.run:
        p = Path(r)
        gdirs += [d for d in sorted(p.glob("*/")) if (d / "game.json").exists()] if not (p / "game.json").exists() else [p]
    games = [analyse_game(d, cat) for d in gdirs]
    s = summarize(games)
    md = render(s, games, a.title)
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
    else:
        sys.stdout.write(md)
    if a.json:
        Path(a.json).write_text(json.dumps({"summary": s, "games": games}, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
