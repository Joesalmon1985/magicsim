"""One report on a finished round, goldfish and interactive games kept strictly apart.

    python scripts/round_stats.py tr-r11g [--against tr-r11e] [--runs runs] [--out DIR]

Writes runs/<round>/stats/{summary.json, summary.md, quality.jsonl, cards.csv, cards.md}, and beside incidents.jsonl in runs/<round>/ scorecard.jsonl (the
places behind the scorecard of brief v9) and rules.csv (how often each rule decided); --out puts all of them into one other folder. Read-only on everything else. A game's mode (gf / ia)
and deals (seen / fresh) come from the manifest; no number in the report mixes the two modes.

Reused: round_table (winning round = the round in the winner's own last row), win_audit (wins available and not taken, and what
opponents stopped), kept_promises (promised wins), undone_casts (casts the engine undid), combo_reader (what a board can pay). Casts, activations, tutor choices and hands come from the
server's event log (privileged/server_game_events.jsonl), not from what a pilot says it meant to do. Logs are read line by line,
one process a game; each decision row is parsed once and handed to every check. It never opens a human game folder or a key.json.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import csv
import json
import re
import statistics
import sys
import time
import tomllib
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent)):
    if p not in sys.path:
        sys.path.insert(0, p)

import combo_reader                                                         # noqa: E402
import kept_promises                                                        # noqa: E402
import quality                                                              # noqa: E402
import scorecard                                                            # noqa: E402
import scorecard_v9                                                         # noqa: E402
import round_table                                                          # noqa: E402
import undone_casts                                                         # noqa: E402
import self_losses                                                              # noqa: E402
import win_audit                                                            # noqa: E402
from commander_lab.agents.competitive import roles                          # noqa: E402
from commander_lab.agents.competitive.specialists import counter_applies    # noqa: E402
from commander_lab.agents.csi import interaction                            # noqa: E402
from commander_lab.catalogue import Catalogue                               # noqa: E402

MODES = {"gf": "goldfish", "ia": "interactive"}
DECK_NAMES = {"bluefarm": "BlueFarm", "kinnan": "Kinnan", "rogthras": "RogThras", "sisay": "Sisay", "rogsi": "RogSi",
              "hashaton": "Hashaton"}
NOT_MEASURED = "not measured"
PROCS = 4       # games read at the same time by the command line
TOP = 8         # cards listed per deck under most cast / tutored / activated
ANSWERS = tuple(dict.fromkeys([*interaction.COUNTERS, *roles.COUNTERS, *roles.REDIRECTS]))
STAYS_TAPPED = ("Mana Vault", "Grim Monolith", "Basalt Monolith")           # do not untap in the untap step
SEARCH = re.compile(r"^(.+?) searches their library \(source: (.+?)(?: \[[0-9a-f]+\])?\)")
# "... from hand", "... targeting X from hand", "... with Escape from graveyard", "... without paying its mana costs ..."
CAST = re.compile(r"^(.+?) casts (.+?) \[[0-9a-f]+\](?: |$)")
ACTIVATE = re.compile(r"^(.+?) activates: .* from (.+?) \[[0-9a-f]+\]")
CARD_COLS = ("games_in_hand", "opening_hand", "casts", "cast_games", "won_when_cast", "activations", "tutored", "undone")


def load_catalogue() -> Catalogue:
    """The card types of every built catalogue (types, mana value, colours)."""
    cards: dict = {}
    for p in sorted((HERE.parent / "data" / "catalogue").glob("*.json")):
        cards.update(Catalogue.load(p).cards)
    return Catalogue(name="all", version="-", cards=cards)


def load_cats() -> dict:
    """The combo catalogues of the four decks, as win_audit and combo_reader use them."""
    return {d: combo_reader.load(d) for d in win_audit.DECKS}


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


class Undone:
    """undone_casts.undone, fed the lines of a log as they are read: the same notice and the same attribution, looked for only
    in a line that holds its words."""
    def __init__(self):
        self.found, self.last = [], None

    def see(self, raw: bytes, i: int) -> None:
        if b'"decision_type":"GAME_SELECT"' not in raw[:4000].replace(b'": ', b'":'):
            return
        low = raw.lower()
        if self.last is not None and (b"cance" in low or b"no mana source left" in low):
            hit = undone_casts.NOTICE.search(undone_casts._own(raw))
            if hit:
                r = json.loads(self.last[1])
                choice = r["decision"].get("choice")
                c = next((c for c in (r.get("legal") or {}).get("choices") or []
                          if choice is not None and str(c.get("id")) == str(choice)), None)
                if c is not None and not r.get("is_pass"):
                    self.found.append(dict(row=self.last[0], turn=r["turn"], card=c.get("name")))
        self.last = (i, raw)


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


def untapped_units(row: dict, cat) -> list:
    """The mana the seat's permanents make once untapped."""
    me, opp, _turn = combo_reader.from_row(row)
    board = [dict(p, tapped=p["tapped"] and p["name"] in STAYS_TAPPED, sick=False) for p in me["battlefield"]]
    return combo_reader.S(cat, dict(me, battlefield=board, hand=[], pool={}), opp, dict(mine=True, phase="upkeep", land_drop=False)).pay_units


def pact_payable(row: dict, cats: dict) -> bool:
    """Whether the seat's permanents, untapped next turn, can pay Pact of Negation's upkeep (a land drop comes too late)."""
    cat = cats.get(win_audit.deck_of(row.get("commander")))
    return cat is None or combo_reader.spend(untapped_units(row, cat), roles.COUNTERS["Pact of Negation"].get("upkeep")) is not None


class Untapped:
    """Which cards a seat could cast for their mana cost if everything it has were untapped; one reading per board."""
    def __init__(self, cats: dict, catalogue):
        self.cats, self.catalogue, self.units = cats, catalogue, {}

    def __call__(self, row: dict, cards) -> set[str]:
        cat = self.cats.get(win_audit.deck_of(row.get("commander")))
        cost = {c: str((self.catalogue.get(c) or {}).get("mana_cost") or "") for c in cards if "Land" not in ((self.catalogue.get(c) or {}).get("types") or ())}
        if cat is None or not any(cost.values()):
            return set()
        mine = next((b for b in row["observation"].get("board") or [] if b.get("is_you")), {})
        key = tuple(sorted((p["name"], bool(p.get("tapped")) and p["name"] in STAYS_TAPPED) for p in mine.get("battlefield") or []))
        if key not in self.units:
            self.units[key] = untapped_units(row, cat)
        return {c for c, k in cost.items() if k and combo_reader.spend(self.units[key], k) is not None}


PITCH = re.compile(r"exile (a|an|two|three) (white|blue|black|red|green) cards? from your hand", re.I)      # Force of Will; the evoke of Subtlety
FREE_COUNTERED = re.compile(r"no mana was spent to cast (?:it|them), counter", re.I)      # Vexing Bauble; it counters its controller's free spells too
COLOUR = dict(white="W", blue="U", black="B", red="R", green="G")


def hollow(row: dict, cards, cats: dict, catalogue) -> dict[str, str]:
    """Those of the offered cards that are no spell in fact, with the reason. The engine offers a card with a free cost without asking whether
    that cost can be paid, or whether a permanent counters what is cast for nothing. The mana cost, from what is untapped now, is always a way."""
    rules = lambda c: " ".join(map(str, (catalogue.get(c) or {}).get("rules") or []))      # noqa: E731
    cost = lambda c: str((catalogue.get(c) or {}).get("mana_cost") or "")                  # noqa: E731
    boards = (row.get("observation") or {}).get("board") or []
    taxed = next((p["name"] for b in boards for p in b.get("battlefield") or [] if FREE_COUNTERED.search(rules(p["name"]))), None)
    out = {}
    for c in cards:
        pitch = PITCH.search(rules(c))
        if not pitch and not (taxed and (cost(c) == "{0}" or "/P}" in cost(c) or re.search(r"without paying|rather than pay|pay \{0\}", rules(c), re.I))):
            continue
        mine = next((b for b in boards if b.get("is_you")), {})
        if pitch:
            hand = [x if isinstance(x, str) else x.get("name") for x in mine.get("hand") or []]
            if c in hand:
                hand.remove(c)
            need = {"two": 2, "three": 3}.get(pitch[1].lower(), 1)
            short = sum(COLOUR[pitch[2].lower()] in re.sub(r"[^WUBRG]", "", cost(x)) for x in hand) < need
        if not (taxed or short):
            continue
        cat = cats.get(win_audit.deck_of(row.get("commander")))
        if cat is None:
            continue
        me, opp, turn = combo_reader.from_row(row)
        units = combo_reader.S(cat, dict(me, hand=[]), opp, dict(turn, land_drop=False)).pay_units
        printed = cost(c).replace("/P}", "}").replace("{X}", "")
        if printed != "{0}" and combo_reader.spend(units, printed) is not None:
            continue
        out[c] = f"{taxed} counters it when it is free" if taxed else f"no {pitch[2].lower()} card to exile"
    return out


def unusable(answer: str, item: dict, row: dict, cats: dict, catalogue=None) -> str | None:
    """Why an offered answer is no answer: the engine offers it, but using it would not have helped."""
    if catalogue is not None and (why := hollow(row, [answer], cats, catalogue)):
        return why[answer]
    if answer in roles.REDIRECTS and item.get("ability_text"):
        return "redirect against an ability"
    if answer == "Pact of Negation" and not pact_payable(row, cats):
        return "Pact whose upkeep could not be paid"
    return None


class Disruption:
    """One losing seat of one interactive game: for every threat, what it held, what the engine offered and what it did."""
    def __init__(self, winner: str | None, win_round: int | None, lines: dict, decks: dict, catalogue, cats: dict):
        self.args, self.catalogue, self.cats, self.seen = (winner, win_round, lines, decks), catalogue, cats, {}

    def see(self, row: dict, n: int) -> None:
        if not (row.get("observation") or {}).get("stack"):
            return
        found = threats(row, *self.args)
        if not found:
            return
        obs = row["observation"]
        mine = next((b for b in obs.get("board") or [] if b.get("is_you")), {})
        hand = [x if isinstance(x, str) else x.get("name") for x in (mine.get("hand") or obs.get("your_hand") or [])]
        choices = (row.get("legal") or {}).get("choices") or []
        picked = str((row.get("decision") or {}).get("choice"))
        for key, item, kind in found:
            fit = [a for a in ANSWERS if can_stop(a, item, self.catalogue)]
            e = self.seen.setdefault(key, dict(turn=key[0], owner=key[1], card=key[2], ability=key[3], kind=kind,
                                               seat=row.get("player"), held=set(), offered=set(), void=set(), used=set(),
                                               passed_row=None))
            if kind == "win":
                e["kind"] = "win"
            e["held"].update(c for c in hand if c in fit)
            if row.get("decision_type") != "GAME_SELECT":
                continue
            usable = False
            for c in choices:
                if c.get("action") != "cast" or c.get("name") not in fit:
                    continue
                e["held"].add(c["name"])
                if str(c.get("id")) == picked and not row.get("is_pass"):
                    e["used"].add(c["name"])
                elif why := unusable(c["name"], item, row, self.cats, self.catalogue):
                    e["void"].add(f"{c['name']}: {why}")
                else:
                    e["offered"].add(c["name"])
                    usable = True
            if usable and row.get("is_pass") and e["passed_row"] is None:
                e["passed_row"] = n

    def result(self) -> list[dict]:
        out = []
        for e in self.seen.values():
            e["status"] = ("answered" if e["used"] else "passed" if e["offered"] and e["passed_row"] is not None
                           else "offered, did something else" if e["offered"] else "not a usable answer" if e["void"]
                           else "held, not offered" if e["held"] else "no answer held")
            out.append(dict(e, **{k: sorted(e[k]) for k in ("held", "offered", "void", "used")}))
        return out


def scan_seat(path: Path, winner: str | None, win_round: int | None, lines: dict, decks: dict, catalogue,
              cats: dict | None = None) -> list[dict]:
    """Disruption over one log file."""
    d = Disruption(winner, win_round, lines, decks, catalogue, cats or load_cats())
    with open(path, "rb") as fh:
        for n, raw in enumerate(fh):
            d.see(json.loads(raw), n)
    return d.result()


# ---------------------------------------------------------------- the server's events

def scan_events(path: Path) -> dict:
    """casts / activations per (player, card), tutor choices per (player, card, tutor), cards seen in each hand, the hands
    at the first decision with a step, and the turn order. `messages`, `found`: the same with their place in the game, for the scorecard; `asked`:
    every question of the engine, for the scorecard of brief v9."""
    messages, found, asked = [], [], []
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
                asked.append((ev.get("seq", 0), ev.get("player"), ev.get("query_type"), ev.get("message") or "",
                              *((None, True) if ev.get("query_type") in ("PLAY_MANA", "SELECT") else scorecard_v9.options_of(ev))))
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
                        found.append((ev.get("seq", 0), search[0], name, search[1]))
                continue
            if kind != "game_action":
                continue
            msg = ev.get("message") or ""
            messages.append((ev.get("seq", 0), msg))
            m = SEARCH.match(msg)
            search = (m[1], m[2]) if m else None
            if m := CAST.match(msg):
                casts[(m[1], m[2])] += 1
            elif m := ACTIVATE.match(msg):
                acts[(m[1], m[2])] += 1
    return dict(casts=casts, activations=acts, tutored=tutored, in_hand=in_hand, opening=opening, order=order, messages=messages, found=found, asked=asked)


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


def analyse_game(g: dict, lines: dict, catalogue, cats: dict) -> dict:
    """Everything the report needs from one game."""
    r = dict(cell=g["cell"], mode=g["mode"], seeds=g["seeds"], game_seed=g["game_seed"], k=g["k"], finished=False, winner=None,
             round=None, turns=None, position=None, missed=[], stopped=[], broken=[], stopped_promises=[], kept=0, undone=[],
             disruption=[], cards={}, notes=[], audit={}, win_line=None, events=False, losses=None, score=None, quality=([], {}), v9=None)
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
    r["events"] = ev is not None
    if ev is None:
        r["notes"].append("no server events: no card counts")
    elif winner in ev["order"]:
        r["position"] = ev["order"].index(winner) + 1

    if ev is not None:
        lost = [e for e in self_losses.game_losses(d) or [] if e["player"] in decks]
        r["losses"] = [dict(deck=decks[e["player"]], cls=e["cls"], cause=e["cause"], row=e["row"]) for e in lost if e["cls"] != self_losses.OPPONENT]

    undone, fed, watched, said_turns, halted, notes, nine = [], {}, {}, {}, collections.defaultdict(dict), {}, {}
    for n, log in logs.items():
        if not log.exists():
            r["notes"].append(f"seat {n}: decision log missing")
            continue
        name = seats[n]["name"]
        audit = fed[n] = win_audit.SeatAudit(cats, {}, win_audit.seat_order(game), name)
        answers = Disruption(winner, r["round"], lines, decks, catalogue, cats) if g["mode"] == "ia" and name != winner else None
        # a goldfish game has attempts too, but nobody to answer them: what a seat could have cast is not asked there
        watch = None if ev is None else scorecard.Watch(name, n, lambda row: pact_payable(row, cats), Untapped(cats, catalogue),
                                                              lambda row, cards: hollow(row, cards, cats, catalogue)) if g["mode"] == "ia" else \
            scorecard.Watch(name, n)
        note = notes[name] = quality.Seat(name, n)
        card = nine[name] = scorecard_v9.Seat(name, scorecard_v9.catalogue_of(cats, seats[n].get("commander")))
        said, cancelled = [], Undone()                             # said: what kept_promises needs of each row
        with open(log, "rb") as fh:
            for i, raw in enumerate(fh):
                raw = quality.cut(raw)
                cancelled.see(raw, i)
                row = json.loads(raw)
                note.see(row, i)
                card.see(row, i)
                audit.see(row)
                said.append(dict(rationale=row.get("rationale"), turn=row.get("turn")))
                if answers:
                    answers.see(row, i)
                if watch:
                    watch.see(row, i)
        for u in cancelled.found:
            undone.append((name, u["card"]))
            r["undone"].append(dict(deck=decks[name], **u))
        if watch:
            watched[name], said_turns[name] = watch, kept_promises.seat_turns(said)
        bad = kept_promises.broken(said, r["round"] if name == winner else None)
        r["kept"] += len(kept_promises.seat_turns(said)) - len(bad)
        for t, a, b, why in bad:
            entry = dict(deck=decks[name], turn=t, first_row=a, last_row=b)
            named = win_audit.plan_text(audit.rows, t) + " " + why
            if hit := win_audit.stop_of(audit.stops.all(), t, a, named, True):
                halted[name][t] = dict(by=hit["by"], stopper=hit["stopper"], card=hit["card"], row=hit["i"])
                r["stopped_promises"].append(dict(entry, by=hit["by"], stopper=hit["stopper"], card=hit["card"]))
            else:
                r["broken"].append(entry)
        if answers:
            r["disruption"] += [dict(e, deck=decks[name], owner_deck=decks.get(e["owner"])) for e in answers.result()]

    if fed:
        audited = win_audit.audit_game(str(d), cats, fed)
        counts = win_audit.build_summary([audited])
        for seat in audited["seats"]:
            r["audit"][DECK_NAMES[seat["deck"]]] = {k: counts[seat["deck"]][k] for k in AUDIT_COUNTS}
            for rec in seat["records"]:
                if seat["won"] and rec.get("taken") and rec.get("win"):
                    line = rec["first_win"].get("line") or ()
                    r["win_line"] = line if isinstance(line, str) else " + ".join(map(str, line)) or None
            for rec in seat["records"]:
                if not rec.get("failure"):
                    continue
                entry = dict(deck=DECK_NAMES[seat["deck"]], round=rec["round"], certain=rec["certain"], failure=rec["failure"],
                             weak=rec["weak"], won_later=rec.get("won_later", False))
                if rec["failure"] == "stopped":
                    det = rec["failure_detail"]
                    r["stopped"].append(dict(entry, by=det["by"], stopper=det["stopper"], card=det["card"]))
                    halted[seats[seat["seat"]]["name"]].setdefault(rec["round"], dict(
                        by=det["by"], stopper=det["stopper"], card=det["card"], row=det["rows"][0]["row"]))
                else:
                    r["missed"].append(entry)

    if watched:
        audits = {seats[n]["name"]: a for n, a in fed.items()}
        game_ = scorecard.Game(watched, decks, {s["name"]: cats.get(win_audit.deck_of(s.get("commander"))) for s in seats.values()},
                               catalogue, can_stop, scorecard.timeline(ev["messages"]), ev["found"], winner, r["round"], said_turns, halted,
                               {n: a.stops.all() for n, a in audits.items()})
        if g["mode"] == "ia":
            r["score"] = game_.result()
        judged = quality.Game(dict(cell=g["cell"], k=g["k"], mode=g["mode"], seats=notes, game=game_, score=r["score"], audited=audited, missed=r["missed"],
                                          losses=lost, undone=r["undone"], messages=ev["messages"], disruption=r["disruption"], catalogue=catalogue,
                                          winner=winner, won_round=r["round"], decks=decks))
        r["quality"] = judged.run()
        r["v9"] = scorecard_v9.of_game(g, nine, judged, r["quality"], ev["asked"], (game.get("perf") or {}).get("seats") or {}, decks,
                                       {s["name"]: n for n, s in seats.items()}, r["round"], winner)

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
        r["cards"] = dict(cards)
    return r


AUDIT_COUNTS = ("certain_available", "certain_taken", "likely_available", "likely_taken")


def self_inflicted(games: list[dict], deck: str):
    """How often `deck` left a game by its own doing (self_losses.py); "cannot tell" is counted apart."""
    if not any(g.get("losses") is not None for g in games):
        return NOT_MEASURED
    mine = [e for g in games for e in g.get("losses") or [] if e["deck"] == deck]
    own = collections.Counter(e["cause"] for e in mine if e["cls"] == self_losses.OWN)
    out = dict(own=sum(own.values()), cannot_tell=sum(e["cls"] == self_losses.UNKNOWN for e in mine))
    if own:
        out["causes"] = "; ".join(f"{c} x{n}" for c, n in own.most_common())
    return out


def by_deck(games: list[dict], interactive: bool) -> dict:
    """Each deck's own figures over one group of games of one mode (six-deck brief, section 9). A figure nothing measures
    is the words "not measured", never a zero."""
    out = {}
    for deck in sorted({x for g in games for x in g.get("decks", [])}):
        mine = [g for g in games if deck in g.get("decks", [])]            # games played: the folder is there
        won = [g for g in mine if g["finished"] and g["winner"] == deck]
        rounds = sorted(g["round"] for g in won)
        audited = [g["audit"][deck] for g in mine if deck in g["audit"]]
        cards: dict = {}
        for g in mine:
            for (d, card), x in g["cards"].items():
                if d == deck:
                    t = cards.setdefault(card, collections.Counter())
                    t.update({c: x[c] for c in ("casts", "tutored", "activations")})
        top = lambda col: (NOT_MEASURED if not any(g["events"] for g in mine) else
                           [[c, n] for c, n in sorted(((c, x[col]) for c, x in cards.items() if x[col]),
                                                      key=lambda t: (-t[1], t[0]))[:TOP]])
        e = dict(played=len(mine), wins=len(won), win_pct=round(100 * len(won) / len(mine), 1),
                 earliest_winning_turn=rounds[0] if rounds else None,
                 median_winning_turn=statistics.median(rounds) if rounds else None, mean_winning_turn=mean(rounds),
                 games_audited=len(audited), most_cast=top("casts"), most_tutored=top("tutored"),
                 most_activated=top("activations"), self_inflicted_losses=self_inflicted(mine, deck))
        if audited:
            s = {k: sum(a[k] for a in audited) for k in AUDIT_COUNTS}
            missed = [m for g in mine for m in g["missed"] if m["deck"] == deck]
            e.update(available_wins=dict(certain=s["certain_available"], likely=s["likely_available"]),
                     conversion_certain=round(s["certain_taken"] / s["certain_available"], 3) if s["certain_available"]
                     else "no certain win was available",
                     missed_wins=dict(certain=sum(m["certain"] for m in missed), likely=sum(not m["certain"] for m in missed)),
                     failed_executions=dict(missed_while_executing=sum(m["failure"] in ("execution", "engine") for m in missed),
                                            broken_promises=sum(b["deck"] == deck for g in mine for b in g["broken"])))
            lines = collections.Counter(g["win_line"] for g in won if g["win_line"])
            e["winning_combos"] = [[k, n] for k, n in lines.most_common()]
            e["wins_without_a_catalogue_line"] = sum(not g["win_line"] for g in won)
        else:
            e.update(available_wins=NOT_MEASURED, conversion_certain=NOT_MEASURED, missed_wins=NOT_MEASURED,
                     failed_executions=NOT_MEASURED, winning_combos=NOT_MEASURED, wins_without_a_catalogue_line=NOT_MEASURED)
        if interactive:
            e["missed_disruption_candidates"] = sum(x["status"] == "passed" and x["deck"] == deck
                                                    for g in mine for x in g["disruption"])
        out[deck] = e
    return out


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
                      broken_by_deck=dict(collections.Counter(b["deck"] for g in games for b in g["broken"])),
                      stopped=sum(len(g["stopped_promises"]) for g in games),
                      stopped_by=dict(collections.Counter(b["stopper"] for g in games for b in g["stopped_promises"]))),
        attempted_and_stopped=dict(
            total=sum(len(g["stopped"]) for g in games),
            by_deck=dict(collections.Counter(m["deck"] for g in games for m in g["stopped"])),
            by_card=dict(collections.Counter(m["stopper"] for g in games for m in g["stopped"]))),
        undone_casts=dict(total=sum(len(g["undone"]) for g in games),
                          by_card=dict(collections.Counter(f"{u['deck']}: {u['card']}" for g in games for u in g["undone"]))),
        by_deck=by_deck(games, interactive),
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
            not_usable_by_reason=dict(collections.Counter(v.split(": ", 1)[1] for e in es if e["status"] == "not a usable answer"
                                                          for v in e["void"])),
            missed_by_deck=dict(collections.Counter(e["deck"] for e in passed)),
            missed_by_answer=dict(collections.Counter(a for e in passed for a in e["offered"])))
    return out


_SHARED: tuple = ()         # a worker's own copy of what every game needs: (line cards, catalogue, categories)


def _share(catalogue=None) -> None:
    global _SHARED
    _SHARED = (line_cards(), catalogue or load_catalogue(), load_cats())


def _one(g: dict) -> dict:
    return analyse_game(g, *_SHARED)


def analyse_all(todo: list[dict], catalogue=None, procs: int = 1) -> list[dict]:
    """Each game on its own, in the order of ``todo`` whatever ``procs`` is; the longest logs start first."""
    if procs <= 1 or len(todo) < 2:
        _share(catalogue)
        return [_one(g) for g in todo]
    size = lambda g: sum(f.stat().st_size for f in (g["dir"] / "decisions").glob("*.jsonl")) if g["dir"] else 0  # noqa: E731
    order = sorted(range(len(todo)), key=lambda i: -size(todo[i]))
    with concurrent.futures.ProcessPoolExecutor(min(procs, len(todo)), initializer=_share) as pool:
        done = dict(zip(order, pool.map(_one, [todo[i] for i in order])))
    return [done[i] for i in range(len(todo))]


def build_of(round_id: str, runs: Path) -> str | None:
    """The commit a round was played on."""
    return scorecard_v9.incidents.manifest_build(runs / round_id / "manifest.json")


def summarise(round_id: str, runs: Path, catalogue=None, procs: int = 1) -> tuple[dict, list[dict]]:
    games = analyse_all(list(games_of(round_id, runs)), catalogue, procs)
    modes = {}
    for mode in sorted({g["mode"] for g in games}):
        mine = [g for g in games if g["mode"] == mode]
        groups = {"all": mine} | {s: [g for g in mine if g["seeds"] == s] for s in sorted({g["seeds"] for g in mine})}
        modes[mode] = {k: tally(v, mode == "ia") for k, v in groups.items()}
    detail = [{k: g[k] for k in ("cell", "mode", "seeds", "game_seed", "k", "finished", "winner", "round", "turns", "position",
                                  "missed", "stopped", "broken", "stopped_promises", "undone", "disruption", "losses", "score", "notes")} for g in games]
    ia, gf = ([g for g in games if g["mode"] == m] for m in ("ia", "gf"))
    cards = {d: scorecard.of_deck(d, [g for g in ia if d in g.get("decks", [])], [g for g in gf if d in g.get("decks", [])])
             for d in sorted({x for g in ia if g["score"] for x in g["decks"]})}
    return dict(round=round_id, modes=modes, scorecard=cards, quality=quality.tally(games, quality.reviews(runs / round_id / "verdicts")),
                v9=scorecard_v9.tally(games, scorecard_v9.came_back(games, build_of(round_id, runs))), games=detail), games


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


# what the win audit's card catalogues do not read: its "no win" is weak evidence
AUDIT_BLIND = {
    "all": "finite mana is counted once per source (no filtering, no life for mana); lines that rest on odds (large draws, wheels) "
           "are not judged; a loop or outlet missing from data/combos/ is not seen",
    "RogSi": "Ad Nauseam, wheels, Final Fortune and end-step wins; Rograkh cast only to be sacrificed; Phyrexian Tower, Jeska's Will, "
             "a tutor under Lion's Eye Diamond, Dramatic Reversal",
    "Hashaton": "split-second outlets, Borne Upon a Wind, top-of-library tutors, Tolaria West, Tezzeret, wins that need a draw",
}


def blind_note(decks) -> list[str]:
    return ["", "**The missed-win figures are a lower bound; a low number is not proof that nothing was missed.** The audit's limits: "
            + AUDIT_BLIND["all"] + "."] + [f"- {d}: {AUDIT_BLIND[d]}." for d in sorted(decks) if d in AUDIT_BLIND]


LIMITS = """## What this report cannot see

- The scorecard (scripts/scorecard.py) counts an attempt once a seat and round. A set-up for a later turn, and a line that resolved without
  the pilot saying it wins, are no attempts (a piece or tutor countered in such a round is listed as a set-up stopped); an answer given or missed in answer to them is not in its tables. It does not judge removal,
  bounce, redirection, blockers or a permanent put down in time, nor an answer whose mana was spent earlier in the turn cycle ("held, not payable").
  It knows answers in hand and Ranger-Captain only: a tutor on the battlefield that could fetch one (Wishclaw Talisman, tr-r16-ia-seen-05), a land's
  channel ability and an attack that kills are outside it. It calls an answer missed by what the winner then did, which the seat could not always know. The older table of disruption candidates
  asks less (a fitting answer passed on, whatever came of it), so its rows are not to be added to these.
- A missed win is what the combo catalogues find for a goldfish table (win_audit). In an interactive game the win might have been stopped.
- A missed disruption is a **candidate**: the engine offered a fitting counter or redirect and the seat passed. It does not prove the answer
  would have worked (a counter in reply, an uncounterable spell, a second line), nor that using it was right.
  One seat passing on several pieces of one line counts several (see seat-turns). A redirect against an ability, and a Pact whose
  upkeep the seat's permanents could not pay, are counted apart ("not usable"); the upkeep sum ignores a later land drop.
- A deck without a combo catalogue (data/combos/) has no win audit, and a deck without lines in data/cedh/lines.toml is not
  recognised as a threat: its wins pass no candidate to the seats that could have answered. Answers are the reference
  pilot's lists of counters and redirects; a newer card of RogSi or Hashaton outside them is not counted as held.
- Only counters and redirects are counted. Removal, bounce, stax pieces, graveyard hate and fog effects are not.
- Threats are stack objects that complete a line of data/cedh/lines.toml, or a card of one of the winner's lines in the winning round. A win
  through cards outside those lines, combat damage and triggers that never put a line card on the stack are missed. A seat that got no
  decision while the object was on the stack is not listed.
- "Stopped" is read from an opposing spell or ability that targets a card of the attempt, which is then gone, or Silence / Orim's
  Chant on the turn. A sweeper with no targets, or a restriction permanent, is not seen as a stop.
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
    if s.get("scorecard"):
        out += scorecard.markdown(s["scorecard"], s["games"])
    if s.get("v9"):
        out += scorecard_v9.markdown(s["v9"], s.get("v9_against"), s.get("against_round"))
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
        row("wins attempted and stopped (not missed)", lambda t: f"{t['attempted_and_stopped']['total']} "
            f"({kv(t['attempted_and_stopped']['by_card'])})")
        row("promised wins kept / broken by us / stopped", lambda t: f"{t['promises']['kept']} / {t['promises']['broken']} / "
            f"{t['promises']['stopped']}")
        row("undone casts / activations", lambda t: t["undone_casts"]["total"])
        if mode == "ia":
            row("threats x losing seats", lambda t: kv(t["disruption"]["by_status"]))
            row("missed disruption candidates", lambda t: f"{t['disruption']['missed_candidates']} "
                f"({t['disruption']['missed_against_a_win']} against the winning turn)")
            row("seat-turns with a candidate", lambda t: t["disruption"]["seat_turns_with_a_candidate"])
            row("candidates whose only answer was Pact of Negation", lambda t: t["disruption"]["pact_only"])
            row("offered but not usable (not candidates)", lambda t: kv(t["disruption"]["not_usable_by_reason"]))
            row("candidates by deck", lambda t: kv(t["disruption"]["missed_by_deck"]))
            row("answers passed on", lambda t: kv(t["disruption"]["missed_by_answer"]))
        if q := (s.get("quality") or {}).get(mode):
            out += ["", *quality.markdown(mode, q)]
        out += [*blind_note(groups["all"]["by_deck"]), "", *deck_markdown(mode, groups)]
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
    return "\n".join(out + scorecard_v9.definitions() + quality.definitions()) + "\n" + LIMITS


def shown(v) -> str:
    """A figure of by_deck as a table cell."""
    if v is None:
        return "-"
    if isinstance(v, dict):
        return ", ".join(f"{k.replace('_', ' ')} {x}" for k, x in v.items())
    if isinstance(v, list):
        return "; ".join(f"{k} x{n}" for k, n in v) or "none"
    return str(v)


DECK_ROWS = (("games played", "played"), ("wins", "wins"), ("win %", "win_pct"), ("earliest winning turn", "earliest_winning_turn"),
             ("median winning turn", "median_winning_turn"), ("mean winning turn", "mean_winning_turn"),
             ("games audited for wins", "games_audited"), ("available wins (audit)", "available_wins"),
             ("conversion (certain)", "conversion_certain"), ("missed wins", "missed_wins"),
             ("failed executions", "failed_executions"), ("missed disruption candidates", "missed_disruption_candidates"),
             ("self-inflicted losses", "self_inflicted_losses"), ("winning combos", "winning_combos"),
             ("wins without a catalogue line", "wins_without_a_catalogue_line"), ("most cast", "most_cast"),
             ("most tutored", "most_tutored"), ("most activated", "most_activated"))


def deck_markdown(mode: str, groups: dict) -> list[str]:
    names = list(groups)
    out = []
    for deck in groups["all"]["by_deck"]:
        out += [f"### {MODES.get(mode, mode).capitalize()}: {deck}", "", "| | " + " | ".join(names) + " |",
                "|---|" + "---|" * len(names)]
        for label, key in DECK_ROWS:
            if mode != "ia" and key == "missed_disruption_candidates":
                continue
            cells = [shown(groups[n]["by_deck"][deck][key]) if deck in groups[n]["by_deck"] else "not played" for n in names]
            out.append(f"| {label} | " + " | ".join(cells) + " |")
        out.append("")
    return out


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
    ap.add_argument("--procs", type=int, default=PROCS, help=f"games read at the same time (default {PROCS}); the figures do not depend on it")
    ap.add_argument("--out", type=Path, help="one folder for all files (default: the round's folder and its stats folder)")
    a = ap.parse_args(argv)
    runs, t0 = Path(a.runs), time.time()
    name = Path(a.round).name
    catalogue = load_catalogue()
    s, games = summarise(name, runs, catalogue, a.procs)
    if a.against:
        old, before = summarise(Path(a.against).name, runs, catalogue, a.procs)
        s.update(against_round=old["round"], against=against(s, old), v9_against=scorecard_v9.compare(games, before))
    rows = card_rows(games)
    out = a.out or runs / name / "stats"
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
    with open(out / "quality.jsonl", "w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for g in games for x in g["quality"][0])
    scorecard_v9.write(a.out or out.parent, games, build_of(name, runs))
    md = markdown(s)
    (out / "summary.md").write_text(md, encoding="utf-8")
    with open(out / "cards.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["mode", "seeds", "deck", "card", *CARD_COLS, "tutored_by"])
        w.writeheader()
        w.writerows(rows)
    (out / "cards.md").write_text(cards_markdown(name, rows), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(md.split("## What the scorecard of brief v9")[0])
    print(f"{len(games)} games in {time.time() - t0:.0f} s -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
