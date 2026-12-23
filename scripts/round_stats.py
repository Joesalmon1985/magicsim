"""One report on a finished round, goldfish and interactive games kept strictly apart.

    python scripts/round_stats.py tr-r11g [--against tr-r11e] [--runs runs]

Writes runs/<round>/stats/{summary.json, summary.md, cards.csv, cards.md}. Read-only on everything else. A game's mode (gf / ia)
and deals (seen / fresh) come from the manifest; no number in the report mixes the two modes.

Reused: round_table (winning round = the round in the winner's own last row), win_audit (wins available and not taken),
kept_promises (promised wins), undone_casts (casts the engine undid). Casts, activations, tutor choices and hands come from the
server's event log (privileged/server_game_events.jsonl), not from what a pilot says it meant to do. Logs are read line by line,
one process. It never opens a human game folder or a key.json.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import sys
import time
import tomllib
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent)):
    if p not in sys.path:
        sys.path.insert(0, p)

import kept_promises                                                        # noqa: E402
import round_table                                                          # noqa: E402
import undone_casts                                                         # noqa: E402
import win_audit                                                            # noqa: E402
from commander_lab.agents.competitive import roles                          # noqa: E402
from commander_lab.agents.competitive.specialists import counter_applies    # noqa: E402
from commander_lab.agents.csi import interaction                            # noqa: E402
from commander_lab.catalogue import Catalogue                               # noqa: E402

MODES = {"gf": "goldfish", "ia": "interactive"}
DECK_NAMES = {"bluefarm": "BlueFarm", "kinnan": "Kinnan", "rogthras": "RogThras", "sisay": "Sisay"}
ANSWERS = tuple(dict.fromkeys([*interaction.COUNTERS, *roles.COUNTERS, *roles.REDIRECTS]))
PROMISE = re.compile(rb"wins this turn|verified win|committed win", re.I)
SEARCH = re.compile(r"^(.+?) searches their library \(source: (.+?)(?: \[[0-9a-f]+\])?\)")
CAST = re.compile(r"^(.+?) casts (.+?) \[[0-9a-f]+\] from ")
ACTIVATE = re.compile(r"^(.+?) activates: .* from (.+?) \[[0-9a-f]+\]")
CARD_COLS = ("games_in_hand", "opening_hand", "casts", "cast_games", "won_when_cast", "activations", "tutored", "undone")


def load_catalogue() -> Catalogue:
    """The card types of every built catalogue (types, mana value, colours)."""
    cards: dict = {}
    for p in sorted((HERE.parent / "data" / "catalogue").glob("*.json")):
        cards.update(Catalogue.load(p).cards)
    return Catalogue(name="all", version="-", cards=cards)


def line_cards() -> dict[str, set[str]]:
    """deck -> every card of a winning or engine line in data/cedh/lines.toml (pieces, outlets, cards its steps cast)."""
    with open(HERE.parent / "data" / "cedh" / "lines.toml", "rb") as f:
        data = tomllib.load(f)
    out: dict[str, set[str]] = collections.defaultdict(set)
    for ln in data.get("lines", []):
        if ln.get("outcome") not in ("win", "engine"):
            continue
        d = out[DECK_NAMES.get(ln.get("deck"), ln.get("deck"))]
        d.update(ln.get("pieces", []))
        d.update(ln.get("outlets", []))
        d.update(x for step in ln.get("steps", []) for x in step.split(":")[1:])
    return out


# ---------------------------------------------------------------- missed disruption

def can_stop(answer: str, item: dict, catalogue) -> bool:
    """Whether `answer` can target the stack object `item`, by the repository's own scope tables."""
    if answer in roles.REDIRECTS:
        return not roles.REDIRECTS[answer].get("body") and len(item.get("targets") or []) == 1
    name = str(item.get("name") or "")
    if not item.get("ability_text") and answer in interaction.COUNTERS:
        return interaction.can_counter(answer, name, catalogue)
    return answer in roles.COUNTERS and counter_applies(SimpleNamespace(catalogue=catalogue), answer, item)


def threats(row: dict, winner: str | None, win_round: int | None, lines: dict, decks: dict) -> list[tuple[tuple, dict, str]]:
    """[(key, stack item, kind)] for the opposing objects on this row's stack that complete a line, or are a line card
    used by the eventual winner in the winning round."""
    obs, me = row.get("observation") or {}, row.get("player")
    stack = obs.get("stack") or []
    board = {b.get("name"): {p["name"] for p in b.get("battlefield") or []} for b in obs.get("board") or []}
    out = []
    for it in stack:
        owner = it.get("owner")
        if not owner or owner == me:
            continue
        name, ability = str(it.get("name") or ""), bool(it.get("ability_text"))
        if ability and str(it["ability_text"]).startswith("At the beginning"):
            continue                                        # upkeep and draw-step housekeeping of a line card
        card = str(it.get("source_card") or name)
        kind = None
        if not ability:
            others = {str(x.get("source_card") or x.get("name")) for x in stack if x is not it and x.get("owner") == owner}
            if interaction.completes_combo(name, board.get(owner, set()) | others):
                kind = "combo"
        if owner == winner and row.get("turn") == win_round and card in lines.get(decks.get(owner), ()):
            kind = "win"
        if kind:
            out.append(((row.get("turn"), owner, card, ability), it, kind))
    return out


def scan_seat(path: Path, winner: str | None, win_round: int | None, lines: dict, decks: dict, catalogue) -> list[dict]:
    """One losing seat of one interactive game: for every threat, what it held, what the engine offered and what it did."""
    seen: dict[tuple, dict] = {}
    with open(path, "rb") as fh:
        for n, raw in enumerate(fh):
            if b'"stack":[{' not in raw.replace(b'"stack": [{', b'"stack":[{'):
                continue
            row = json.loads(raw)
            found = threats(row, winner, win_round, lines, decks)
            if not found:
                continue
            obs = row["observation"]
            mine = next((b for b in obs.get("board") or [] if b.get("is_you")), {})
            hand = [x if isinstance(x, str) else x.get("name") for x in (mine.get("hand") or obs.get("your_hand") or [])]
            choices = (row.get("legal") or {}).get("choices") or []
            picked = str((row.get("decision") or {}).get("choice"))
            for key, item, kind in found:
                fit = [a for a in ANSWERS if can_stop(a, item, catalogue)]
                e = seen.setdefault(key, dict(turn=key[0], owner=key[1], card=key[2], ability=key[3], kind=kind,
                                              seat=row.get("player"), held=set(), offered=set(), used=set(), passed_row=None))
                if kind == "win":
                    e["kind"] = "win"
                e["held"].update(c for c in hand if c in fit)
                if row.get("decision_type") != "GAME_SELECT":
                    continue
                for c in choices:
                    if c.get("action") != "cast" or c.get("name") not in fit:
                        continue
                    e["held"].add(c["name"])
                    e["offered"].add(c["name"])
                    if str(c.get("id")) == picked and not row.get("is_pass"):
                        e["used"].add(c["name"])
                    elif row.get("is_pass") and e["passed_row"] is None:
                        e["passed_row"] = n
    out = []
    for e in seen.values():
        e["status"] = ("answered" if e["used"] else "passed" if e["offered"] and e["passed_row"] is not None
                       else "offered, did something else" if e["offered"] else "held, not offered" if e["held"] else "no answer held")
        out.append(dict(e, held=sorted(e["held"]), offered=sorted(e["offered"]), used=sorted(e["used"])))
    return out


# ---------------------------------------------------------------- the server's events

def scan_events(path: Path) -> dict:
    """casts / activations per (player, card), tutor choices per (player, card, tutor), cards seen in each hand, the hands
    at the first decision with a step, and the turn order."""
    casts, acts, tutored = collections.Counter(), collections.Counter(), collections.Counter()
    in_hand: dict[str, set] = collections.defaultdict(set)
    opening: dict[str, list] = {}
    order: list[str] = []
    search = None                                               # (player, tutor) while its library search is being chosen
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            ev = json.loads(line)
            kind = ev.get("type")
            if kind == "decision":
                state = ev.get("state") or {}
                if state.get("step"):
                    active = state.get("active_player")
                    if active and active not in order:
                        order.append(active)
                    for p in state.get("players") or []:
                        names = [c.get("name") for c in p.get("hand") or []]
                        in_hand[p["name"]].update(names)
                        opening.setdefault(p["name"], names)
                if search and ev.get("query_type") == "PICK_TARGET" and ev.get("player") == search[0]:
                    name = (ev.get("response") or {}).get("name")
                    if name:
                        tutored[(search[0], name, search[1])] += 1
                continue
            if kind != "game_action":
                continue
            msg = ev.get("message") or ""
            m = SEARCH.match(msg)
            search = (m[1], m[2]) if m else None
            if m := CAST.match(msg):
                casts[(m[1], m[2])] += 1
            elif m := ACTIVATE.match(msg):
                acts[(m[1], m[2])] += 1
    return dict(casts=casts, activations=acts, tutored=tutored, in_hand=in_hand, opening=opening, order=order)


# ---------------------------------------------------------------- one round

def games_of(round_id: str, runs: Path) -> list[dict]:
    """Every game of the manifest: {cell, mode, seeds, game_seed, dir (None when not played)}."""
    if round_id.lower().startswith("human"):
        raise SystemExit("human games are not read")
    man = json.loads((runs / round_id / "manifest.json").read_text(encoding="utf-8"))
    out = []
    for c in man.get("cells") or []:
        folder = runs / f"{man.get('round', round_id)}-{c['id']}"
        dirs = sorted(p.parent for p in folder.glob("20*/game.json"))
        for k in range(max(int(c.get("games") or 1), len(dirs))):
            out.append(dict(cell=c["id"], mode=c.get("mode") or "unknown", seeds=c.get("seeds") or "unknown",
                            game_seed=c.get("game_seed", c.get("run_seed")), k=k, dir=dirs[k] if k < len(dirs) else None))
    return out


def analyse_game(g: dict, lines: dict, catalogue) -> dict:
    """Everything the report needs from one game."""
    r = dict(cell=g["cell"], mode=g["mode"], seeds=g["seeds"], game_seed=g["game_seed"], k=g["k"], finished=False, winner=None,
             round=None, turns=None, position=None, missed=[], broken=[], kept=0, undone=[], disruption=[], cards={}, notes=[])
    d = g["dir"]
    if d is None:
        r["notes"].append("not played")
        return r
    game = json.loads((d / "game.json").read_text(encoding="utf-8"))
    seats = {s["seat"]: s for s in game.get("seats") or []}
    decks = {s["name"]: DECK_NAMES.get(win_audit.deck_of(s.get("commander")), s["name"]) for s in seats.values()}
    r.update(turns=game.get("turns"), decks=sorted(decks.values()))
    logs = {n: d / "decisions" / f"seat{n}.jsonl" for n in seats}
    ws = game.get("winner_seat")
    winner = None
    if ws is not None:
        winner = seats[ws]["name"]
        if logs[ws].exists():
            r["round"] = round_table.last_row(logs[ws])["turn"]
        else:
            r["round"] = -(-int(game["turns"]) // 4)
            r["notes"].append("winning round from the turn count: log pruned")
        r.update(finished=True, winner=decks[winner])

    events = d / "privileged" / "server_game_events.jsonl"
    ev = scan_events(events) if events.exists() else None
    if ev is None:
        r["notes"].append("no server events: no card counts")
    elif winner in ev["order"]:
        r["position"] = ev["order"].index(winner) + 1

    undone = []
    for n, log in logs.items():
        if not log.exists():
            r["notes"].append(f"seat {n}: decision log missing")
            continue
        name = seats[n]["name"]
        for u in undone_casts.undone(log):
            undone.append((name, u["card"]))
            r["undone"].append(dict(deck=decks[name], card=u["card"], turn=u["turn"], row=u["row"]))
        with open(log, "rb") as fh:                                 # only the rows that can hold a promise are parsed
            rows = [json.loads(x) if PROMISE.search(x) else {} for x in fh]
        won = r["round"] if name == winner else None
        bad = kept_promises.broken(rows, won)
        r["kept"] += len(kept_promises.seat_turns(rows)) - len(bad)
        r["broken"] += [dict(deck=decks[name], turn=t, first_row=a, last_row=b) for t, a, b, _why in bad]
        if g["mode"] == "ia" and name != winner:
            r["disruption"] += [dict(e, deck=decks[name], owner_deck=decks.get(e["owner"]))
                                for e in scan_seat(log, winner, r["round"], lines, decks, catalogue)]

    if any(p.exists() for p in logs.values()):
        for seat in win_audit.audit_game(str(d))["seats"]:
            for rec in seat["records"]:
                if rec.get("failure"):
                    r["missed"].append(dict(deck=DECK_NAMES[seat["deck"]], round=rec["round"], certain=rec["certain"],
                                            failure=rec["failure"], weak=rec["weak"], won_later=rec.get("won_later", False)))

    if ev:
        cards: dict = collections.defaultdict(lambda: dict.fromkeys(CARD_COLS, 0) | {"tutored_by": collections.Counter()})
        for player, names in ev["in_hand"].items():
            for c in names:
                cards[(decks[player], c)]["games_in_hand"] = 1
        for player, names in ev["opening"].items():
            for c in names:
                cards[(decks[player], c)]["opening_hand"] = 1
        for (player, c), n in ev["casts"].items():
            x = cards[(decks[player], c)]
            x.update(casts=n, cast_games=1, won_when_cast=int(player == winner))
        for (player, c), n in ev["activations"].items():
            cards[(decks[player], c)]["activations"] = n
        for (player, c, tutor), n in ev["tutored"].items():
            x = cards[(decks[player], c)]
            x["tutored"] += n
            x["tutored_by"][tutor] += n
        for player, c in undone:
            cards[(decks[player], c)]["undone"] += 1
        r["cards"] = cards
    return r


def mean(xs: list) -> float | None:
    return round(sum(xs) / len(xs), 2) if xs else None


def tally(games: list[dict], interactive: bool) -> dict:
    """The figures of one group of games of one mode."""
    won = [g for g in games if g["finished"]]
    decks = sorted({x for g in games for x in g.get("decks", [])})
    missed = [m for g in games for m in g["missed"]]
    out = dict(
        games=len(games), won=len(won), not_finished=len(games) - len(won),
        wins_per_deck={d: sum(g["winner"] == d for g in won) for d in decks},
        winning_rounds=sorted(g["round"] for g in won), mean_winning_round=mean([g["round"] for g in won]),
        player_turns=sorted(g["turns"] for g in won if g["turns"]), mean_player_turns=mean([g["turns"] for g in won if g["turns"]]),
        wins_per_position={str(p): sum(g["position"] == p for g in won) for p in (1, 2, 3, 4)},
        missed_wins=dict(certain=sum(m["certain"] for m in missed), likely=sum(not m["certain"] for m in missed),
                         certain_by_deck=dict(collections.Counter(m["deck"] for m in missed if m["certain"])),
                         likely_by_deck=dict(collections.Counter(m["deck"] for m in missed if not m["certain"])),
                         certain_by_failure=dict(collections.Counter(m["failure"] for m in missed if m["certain"]))),
        promises=dict(kept=sum(g["kept"] for g in games), broken=sum(len(g["broken"]) for g in games),
                      broken_by_deck=dict(collections.Counter(b["deck"] for g in games for b in g["broken"]))),
        undone_casts=dict(total=sum(len(g["undone"]) for g in games),
                          by_card=dict(collections.Counter(f"{u['deck']}: {u['card']}" for g in games for u in g["undone"]))),
    )
    if interactive:
        es = [e for g in games for e in g["disruption"]]
        passed = [e for e in es if e["status"] == "passed"]
        out["disruption"] = dict(
            threat_seat_pairs=len(es), by_status=dict(collections.Counter(e["status"] for e in es)),
            missed_candidates=len(passed), missed_against_a_win=sum(e["kind"] == "win" for e in passed),
            seat_turns_with_a_candidate=len({(g["cell"], g["k"], e["seat"], e["turn"]) for g in games for e in g["disruption"]
                                             if e["status"] == "passed"}),
            pact_only=sum(e["offered"] == ["Pact of Negation"] for e in passed),
            missed_by_deck=dict(collections.Counter(e["deck"] for e in passed)),
            missed_by_answer=dict(collections.Counter(a for e in passed for a in e["offered"])))
    return out


def summarise(round_id: str, runs: Path, catalogue=None) -> tuple[dict, list[dict]]:
    catalogue = catalogue or load_catalogue()
    lines = line_cards()
    games = []
    for g in games_of(round_id, runs):
        games.append(analyse_game(g, lines, catalogue))
    modes = {}
    for mode in sorted({g["mode"] for g in games}):
        mine = [g for g in games if g["mode"] == mode]
        groups = {"all": mine} | {s: [g for g in mine if g["seeds"] == s] for s in sorted({g["seeds"] for g in mine})}
        modes[mode] = {k: tally(v, mode == "ia") for k, v in groups.items()}
    detail = [{k: g[k] for k in ("cell", "mode", "seeds", "game_seed", "finished", "winner", "round", "turns", "position",
                                  "missed", "broken", "undone", "disruption", "notes")} for g in games]
    return dict(round=round_id, modes=modes, games=detail), games


def card_rows(games: list[dict]) -> list[dict]:
    total: dict = {}
    for g in games:
        for (deck, card), x in g["cards"].items():
            t = total.setdefault((g["mode"], g["seeds"], deck, card),
                                 dict.fromkeys(CARD_COLS, 0) | {"tutored_by": collections.Counter()})
            for c in CARD_COLS:
                t[c] += x[c]
            t["tutored_by"] += x["tutored_by"]
    return [dict(mode=k[0], seeds=k[1], deck=k[2], card=k[3], **{c: v[c] for c in CARD_COLS},
                 tutored_by="; ".join(f"{t} x{n}" for t, n in v["tutored_by"].most_common())) for k, v in sorted(total.items())]


def against(new: dict, old: dict) -> dict:
    """mode -> old and new headline figures, and the deals (matched by game seed) won faster, the same or slower."""
    out = {}
    for mode in new["modes"]:
        if mode not in old["modes"]:
            continue
        table = lambda s: {f"{g['cell']} ({g['game_seed']})" if g["game_seed"] is None else str(g["game_seed"]):
                           ((g["winner"], g["round"]) if g["finished"] else None) for g in s["games"] if g["mode"] == mode}
        a, b = table(old), table(new)
        shared = set(a) & set(b)
        cells = {str(g["game_seed"]): g["cell"] for g in new["games"] if g["mode"] == mode}
        cmp = round_table.compare({k: a[k] for k in shared}, {k: b[k] for k in shared})
        groups = {}
        for s in new["modes"][mode]:
            if s in old["modes"][mode]:
                o, n = old["modes"][mode][s], new["modes"][mode][s]
                groups[s] = {k: [o_, n_] for k, o_, n_ in (
                    ("won", o["won"], n["won"]), ("mean_winning_round", o["mean_winning_round"], n["mean_winning_round"]),
                    ("certain_missed", o["missed_wins"]["certain"], n["missed_wins"]["certain"]),
                    ("broken_promises", o["promises"]["broken"], n["promises"]["broken"]),
                    ("undone_casts", o["undone_casts"]["total"], n["undone_casts"]["total"]))}
        out[mode] = dict(groups=groups, shared_deals=len(shared),
                         deals={k: sorted(cells.get(x, x) for x in v) for k, v in cmp.items()})
    return out


# ---------------------------------------------------------------- report

def kv(d: dict) -> str:
    return ", ".join(f"{k} {v}" for k, v in sorted(d.items(), key=lambda t: str(t[0]))) or "none"


LIMITS = """## What this report cannot see

- A missed win is what the combo catalogues find for a goldfish table (win_audit). In an interactive game the win might have been stopped.
- A missed disruption is a **candidate**: the engine offered a fitting counter or redirect and the seat passed. It does not prove the answer
  would have worked (a counter in reply, an uncounterable spell, a second line), nor that using it was right.
  One seat passing on several pieces of one line counts several (see seat-turns). A Pact of Negation is offered whether or not its
  upkeep could be paid.
- Only counters and redirects are counted. Removal, bounce, stax pieces, graveyard hate and fog effects are not.
- Threats are stack objects that complete a line of data/cedh/lines.toml, or a card of one of the winner's lines in the winning round. A win
  through cards outside those lines, combat damage and triggers that never put a line card on the stack are missed. A seat that got no
  decision while the object was on the stack is not listed.
- "Mana or an alternative cost" is the engine's own offer of the cast; a held card that was not offered is counted apart.
- Broken promises rest on the pilot's words ("verified win", "wins this turn"); a failed combo that promised nothing is not counted.
- Cards: "in hand" means seen in the hand at some decision, so a card that came and went between two is missed. "Opening hand" is the hand
  at the first decision of the game: for the player who goes first it includes the turn-1 draw. A tutor is a "searches their library" event
  followed by a chosen target (fetch lands included, under their own name); look-and-pick effects are not tutors.
- Casts and activations are the server's messages. Mana abilities are not logged as activations. An undone cast is not among the casts;
  "undone" counts casts and activations the engine cancelled.
"""


def markdown(s: dict) -> str:
    out = [f"# Round {s['round']}: statistics", ""]
    for mode, groups in s["modes"].items():
        out += [f"## {MODES.get(mode, mode).capitalize()} games", ""]
        names = list(groups)
        out += ["| | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]

        def row(label, f):
            out.append(f"| {label} | " + " | ".join(str(f(groups[n])) for n in names) + " |")
        row("games", lambda t: t["games"])
        row("won / not finished", lambda t: f"{t['won']} / {t['not_finished']}")
        row("wins per deck", lambda t: kv(t["wins_per_deck"]))
        row("mean winning round", lambda t: t["mean_winning_round"])
        row("winning rounds", lambda t: " ".join(map(str, t["winning_rounds"])))
        row("mean player turns", lambda t: t["mean_player_turns"])
        row("player turns", lambda t: " ".join(map(str, t["player_turns"])))
        row("wins by turn-order position", lambda t: kv(t["wins_per_position"]))
        row("missed wins, certain", lambda t: f"{t['missed_wins']['certain']} ({kv(t['missed_wins']['certain_by_deck'])})")
        row("missed wins, likely", lambda t: f"{t['missed_wins']['likely']} ({kv(t['missed_wins']['likely_by_deck'])})")
        row("promised wins kept / broken", lambda t: f"{t['promises']['kept']} / {t['promises']['broken']}")
        row("undone casts / activations", lambda t: t["undone_casts"]["total"])
        if mode == "ia":
            row("threats x losing seats", lambda t: kv(t["disruption"]["by_status"]))
            row("missed disruption candidates", lambda t: f"{t['disruption']['missed_candidates']} "
                f"({t['disruption']['missed_against_a_win']} against the winning turn)")
            row("seat-turns with a candidate", lambda t: t["disruption"]["seat_turns_with_a_candidate"])
            row("candidates whose only answer was Pact of Negation", lambda t: t["disruption"]["pact_only"])
            row("candidates by deck", lambda t: kv(t["disruption"]["missed_by_deck"]))
            row("answers passed on", lambda t: kv(t["disruption"]["missed_by_answer"]))
        all_ = groups["all"]
        out += ["", f"Broken promises by deck: {kv(all_['promises']['broken_by_deck'])}.",
                f"Undone casts: {kv(all_['undone_casts']['by_card'])}.",
                f"Certain misses by failure: {kv(all_['missed_wins']['certain_by_failure'])}.", ""]
        if a := (s.get("against") or {}).get(mode):
            out += [f"### Against {s['against_round']} ({a['shared_deals']} deals in both)", "", "| group | figure | before | now |",
                    "|---|---|---|---|"]
            out += [f"| {g} | {k} | {v[0]} | {v[1]} |" for g, figs in a["groups"].items() for k, v in figs.items()]
            out += [""] + [f"- {k}: {len(v)}" + (f" ({', '.join(v)})" if v and k != "same" else "") for k, v in a["deals"].items()] + [""]
    notes = sorted({f"{g['cell']}: {n}" for g in s["games"] for n in g["notes"]})
    if notes:
        out += ["## Gaps in the data", ""] + [f"- {n}" for n in notes] + [""]
    return "\n".join(out) + "\n" + LIMITS


def cards_markdown(round_id: str, rows: list[dict]) -> str:
    out = [f"# Round {round_id}: cards", "", "Seen and unseen deals together (cards.csv splits them). Only cards that were cast, "
           "activated, tutored or undone.", ""]
    merged: dict = {}
    for r in rows:
        t = merged.setdefault((r["mode"], r["deck"], r["card"]), dict.fromkeys(CARD_COLS, 0) | {"by": collections.Counter()})
        for c in CARD_COLS:
            t[c] += r[c]
        for part in filter(None, r["tutored_by"].split("; ")):
            tutor, n = part.rsplit(" x", 1)
            t["by"][tutor] += int(n)
    for mode, deck in sorted({k[:2] for k in merged}):
        out += [f"## {MODES.get(mode, mode).capitalize()}: {deck}", "",
                "| card | in hand (games) | opening | casts | cast games | won when cast | activations | tutored | by | undone |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        mine = [(k[2], v) for k, v in merged.items() if k[:2] == (mode, deck)
                and (v["casts"] or v["activations"] or v["tutored"] or v["undone"])]
        for card, v in sorted(mine, key=lambda t: (-t[1]["casts"] - t[1]["activations"] - t[1]["tutored"], t[0])):
            out.append(f"| {card} | {v['games_in_hand']} | {v['opening_hand']} | {v['casts']} | {v['cast_games']} | {v['won_when_cast']} | "
                       f"{v['activations']} | {v['tutored']} | {'; '.join(f'{t} x{n}' for t, n in v['by'].most_common())} | {v['undone']} |")
        out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("round")
    ap.add_argument("--against", help="an older round to compare with, deal by deal")
    ap.add_argument("--runs", default=str(HERE.parent / "runs"))
    a = ap.parse_args(argv)
    runs, t0 = Path(a.runs), time.time()
    name = Path(a.round).name
    catalogue = load_catalogue()
    s, games = summarise(name, runs, catalogue)
    if a.against:
        old, _ = summarise(Path(a.against).name, runs, catalogue)
        s.update(against_round=old["round"], against=against(s, old))
    rows = card_rows(games)
    out = runs / name / "stats"
    out.mkdir(exist_ok=True)
    (out / "summary.json").write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
    md = markdown(s)
    (out / "summary.md").write_text(md, encoding="utf-8")
    with open(out / "cards.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["mode", "seeds", "deck", "card", *CARD_COLS, "tutored_by"])
        w.writeheader()
        w.writerows(rows)
    (out / "cards.md").write_text(cards_markdown(name, rows), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(md.split("## What this report")[0])
    print(f"{len(games)} games in {time.time() - t0:.0f} s -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
