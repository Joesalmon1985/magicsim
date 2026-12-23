"""Extract one finished game as a turn-by-turn record, for writing up how each AI decided.

    python scripts/game_story.py <game folder or run folder> --out <file.md> [--brief <short file.md>]

Read only; no engine. It reads ``decisions/seat*.jsonl``, ``game.json`` and ``privileged/server_game_events.jsonl``
(all four hands), and refuses any folder under ``runs/human-*`` (games the owner has not played).
Rows are cited as ``s<seat>:<line number>`` of that seat's decision file, and engine events as ``#<seq>``.
Where the logs do not hold something, the output says so; nothing is inferred to fill the gap.
"""

from __future__ import annotations

import argparse
import html
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

NOISE = re.compile(r"has started watching|has stopped watching|library is shuffled|skip attack|has joined|has left the table")
MAX_OPTIONS = 14
#: plan keys written out by their own code; every other dictionary a pilot logs is printed as it stands
OWN_HANDLING = {"controller", "strategy", "csi", "m0", "contributions", "rejected"}
#: card types of every catalogued deck card; the engine events type only some permanents
CATALOGUE = Path(__file__).resolve().parents[1] / "data" / "catalogue" / "lab-decks-v1.json"
COMMAND_CAST = re.compile(r"^(\w+) casts (.+?)(?: using .*?| without paying .*?)?(?: targeting .*?)? from command")
BRIEF_LINES = 250


def refuse_human(path: Path) -> None:
    if any(part.lower().startswith("human-") for part in path.resolve().parts):
        raise SystemExit("refused: runs/human-* holds games the owner has not played")


def game_dir(path: Path) -> Path:
    refuse_human(path)
    if (path / "decisions").is_dir():
        return path
    found = sorted(p for p in path.iterdir() if (p / "decisions").is_dir())
    if len(found) != 1:
        raise SystemExit(f"{path}: expected one game folder, found {len(found)}")
    refuse_human(found[0])
    return found[0]


def clean(text: object) -> str:
    """Engine text without markup and short object ids."""
    s = html.unescape(re.sub(r"<[^>]+>", "", str(text or "")))
    return re.sub(r" \[[0-9a-f]{3}\]", "", s).strip()


def jloads(text: object) -> dict:
    if not text:
        return {}
    try:
        v = json.loads(text) if isinstance(text, str) else text
    except ValueError:
        return {}
    return v if isinstance(v, dict) else {}


def card_names(cards: list) -> list[str]:
    return [c if isinstance(c, str) else str(c.get("name", "?")) for c in cards or []]


def counted(names: list[str]) -> str:
    c = Counter(names)
    return ", ".join(n if k == 1 else f"{k}x {n}" for n, k in c.items()) or "none"


# ------------------------------------------------------------------ reading

def load_rows(folder: Path, rules: dict[str, list[str]]) -> list[dict]:
    """Every decision row, slimmed. ``rules`` collects card text seen in any observation."""
    rows = []
    for path in sorted((folder / "decisions").glob("seat*.jsonl")):
        with path.open(encoding="utf-8") as fh:
            for number, line in enumerate(fh, 1):
                r = json.loads(line)
                obs = r.pop("observation", None) or {}
                r.pop("next_observation", None)
                for p in obs.get("board", []):
                    for zone in ("battlefield", "hand", "graveyard", "exile"):
                        for c in p.get(zone) or []:
                            if isinstance(c, dict) and c.get("rules") and c.get("name") not in rules:
                                rules[c["name"]] = c["rules"]
                me = next((p for p in obs.get("board", []) if p.get("is_you")), {})
                r["own_pool"] = me.get("mana_pool")
                r["row"] = f"s{r['seat']}:{number}"
                r["plan"] = jloads(r.get("plan"))
                rows.append(r)
    return rows


def load_events(folder: Path) -> list[dict]:
    path = folder / "privileged" / "server_game_events.jsonl"
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


# ------------------------------------------------------------------ merging

def merge(events: list[dict], rows: list[dict]) -> tuple[list[tuple[str, dict, dict | None]], list[dict]]:
    """One timeline in engine order: ``(kind, event, row)``; rows with no matching engine event come back too.

    A row joins the decision event with its ``game_seq`` and player whose message begins the same way. Rows that
    share a key join in time order. A row that matches nothing is placed after its ``game_seq``, as ``orphan``.
    """
    waiting: dict[tuple, list[dict]] = defaultdict(list)
    for r in sorted(rows, key=lambda r: str(r.get("ts"))):
        waiting[(r.get("game_seq"), r.get("player"))].append(r)
    timeline: list[tuple[str, dict, dict | None]] = []
    for e in sorted(events, key=lambda e: e.get("seq", 0)):
        if e.get("type") == "decision":
            queue = waiting.get((e.get("seq"), e.get("player"))) or []
            hits = [r for r in queue if str(r.get("message", ""))[:20] == str(e.get("message", ""))[:20]]
            for r in hits:
                queue.remove(r)
                timeline.append(("decision", e, r))
            if not hits:
                timeline.append(("state", e, None))
        else:
            timeline.append((str(e.get("type")), e, None))
    orphans = [r for q in waiting.values() for r in q]
    for r in sorted(orphans, key=lambda r: (r.get("game_seq") or 0, str(r.get("ts")))):
        at = next((i for i, (_, e, _r) in enumerate(timeline) if e.get("seq", 0) > (r.get("game_seq") or 0)),
                  len(timeline))
        timeline.insert(at, ("orphan", {"seq": r.get("game_seq")}, r))
    return timeline, orphans


# ------------------------------------------------------------------ board reading

def mana_source(name: str, rules: dict[str, list[str]]) -> bool:
    return any(": Add" in clean(t) for t in rules.get(name, []))


def permanent(p: dict) -> str:
    notes = []
    creature = p.get("toughness") not in (None, 0, "0")
    if p.get("power") is not None and creature:
        notes.append(f"{p['power']}/{p['toughness']}")
    if p.get("tapped"):
        notes.append("tapped")
    if p.get("summoning_sick") and creature:
        notes.append("sick")
    if p.get("loyalty"):
        notes.append(f"loyalty {p['loyalty']}")
    if p.get("counters"):
        notes.append(f"counters {p['counters']}")
    if p.get("face_down"):
        notes.append("face down")
    return p.get("name", "?") + (f" ({', '.join(notes)})" if notes else "")


def catalogue_lands(path: Path = CATALOGUE) -> set[str]:
    if not path.is_file():
        return set()
    cards = json.loads(path.read_text(encoding="utf-8")).get("cards", {}).values()
    return {n for c in cards if "Land" in (c.get("types") or []) for n in (c.get("name"), c.get("engine_name")) if n}


def is_land(p: dict, lands: set[str]) -> bool:
    """By the engine's type line, or for an event without one: a basic, or a name the catalogue types as a land."""
    name = str(p.get("name"))
    return ("Land" in str(p.get("typeLine", "")) or name in lands or name.startswith("Snow-Covered ")
            or name in ("Plains", "Island", "Swamp", "Mountain", "Forest"))


def commanders_at(state: dict, player: dict, casts: Counter) -> str:
    """The commanders in the zone now. The engine lists a commander there even while it is elsewhere."""
    away = {str(c) for p in state.get("players", []) for zone in ("battlefield", "hand", "graveyard", "exile")
            for c in card_names(p.get(zone))}
    away |= {str(x.get("name")) for x in state.get("stack") or []}
    here, gone = [], []
    for name in card_names(player.get("command_zone")):
        n = casts[(player.get("name"), name)]
        taxed = f"{name} (cast from there {n}x, so tax {{{2 * n}}})" if n else name
        (gone if name in away else here).append(taxed)
    text = f"command zone now: {', '.join(here) or 'empty'}"
    return text + (f"; out of it: {', '.join(gone)}" if gone else "")


def opening_state(timeline: list) -> dict | None:
    """The state once every hand is kept, before the first draw: that of the last mulligan prompt, without the card
    that the prompt itself then put on the bottom."""
    last = None
    for _kind, e, row in timeline:
        message = str(e.get("message", ""))
        if (e.get("state") or {}).get("players") and ("ulligan" in message or "bottom of your library" in message):
            last = (e, row)
    if last is None:
        return None
    e, row = last
    state = json.loads(json.dumps(e["state"]))
    if "bottom of your library" in str(e.get("message")):
        put = (e.get("response") or {}).get("name")
        for p in state["players"]:
            if p.get("name") == e.get("player"):
                i = next((i for i, c in enumerate(p.get("hand") or []) if c.get("name") == put), None)
                if i is not None:
                    p["hand"].pop(i)
    return state


def board_lines(state: dict, rules: dict[str, list[str]], shown: dict, lands: set[str] = frozenset(),
                casts: Counter | None = None) -> list[str]:
    """Each player at the start of a turn. Graveyard and exile print only when they changed."""
    out = []
    for p in state.get("players", []):
        name = p.get("name")
        field = p.get("battlefield") or []
        land = [x for x in field if is_land(x, lands)]
        other = [x for x in field if not is_land(x, lands)]
        untapped = [x for x in field if not x.get("tapped") and mana_source(x.get("name", ""), rules)]
        out.append(f"- **{name}**: life {p.get('life')}, library {p.get('library_size')}, "
                   f"{commanders_at(state, p, casts if casts is not None else Counter())}; "
                   f"untapped mana permanents {len(untapped)}")
        out.append(f"  - hand ({len(p.get('hand') or [])}): {counted(card_names(p.get('hand')))}")
        out.append(f"  - lands: {', '.join(permanent(x) for x in land) or 'none'}")
        out.append(f"  - other permanents: {', '.join(permanent(x) for x in other) or 'none'}")
        for zone in ("graveyard", "exile"):
            names = card_names(p.get(zone))
            if names != shown.get((name, zone), []):
                shown[(name, zone)] = names
                out.append(f"  - {zone} now: {counted(names)}")
    return out


def stack_line(state: dict) -> str:
    return "; ".join(f"{s.get('name')} ({s.get('controller')})" for s in state.get("stack") or [])


# ------------------------------------------------------------------ choices and the idle-pass filter

def options(row: dict) -> list[dict]:
    return (row.get("legal") or {}).get("choices") or []


def option_name(c: dict) -> str:
    label = clean(c.get("name") or c.get("description") or c.get("id") or c.get("index"))
    action = c.get("action") or c.get("target_type")
    return f"{label} [{action}]" if action else label


def named(row: dict, pick: object) -> str:
    for c in options(row):
        if pick is not None and str(pick) in (str(c.get("id")), str(c.get("index"))):
            return option_name(c)
    return str(pick)


def chosen(row: dict) -> str:
    d = row.get("decision") or {}
    pick = d.get("choice")
    if pick == "no" and row.get("decision_type") == "GAME_SELECT":
        return "pass"
    if any(str(pick) in (str(c.get("id")), str(c.get("index"))) for c in options(row)):
        return named(row, pick)
    return ", ".join(f"{k}={v}" for k, v in d.items()) or "nothing recorded"


def held_answers(row: dict) -> list[str]:
    """Answers the pilot named as held that the engine offered as castable at this moment."""
    held = set(((row.get("plan") or {}).get("strategy") or {}).get("answers") or [])
    return sorted({c["name"] for c in options(row) if c.get("name") in held and c.get("action") != "land"})


def keep(row: dict) -> str | None:
    """'decision', 'held' (a pass with a castable held answer) or None (forced pass, idle window, mana tap)."""
    if row.get("decision_type") != "GAME_SELECT":
        return "decision"
    if not row.get("is_pass"):
        return None if str(row.get("message", "")).startswith("Pay ") else "decision"
    if row.get("source") != "deterministic" and held_answers(row):
        return "held"
    return None


def next_step(plan: dict) -> str | None:
    """The next step a pilot wrote down, so a reader can set it beside what then happened."""
    out = []
    for key, v in plan.items():
        if not isinstance(v, dict) or key in ("controller", "strategy", "m0"):
            continue
        dev = v.get("develop")
        step = v.get("next") or (dev.get("next") if isinstance(dev, dict) else None)
        if not step and isinstance(v.get("now"), list) and v["now"]:
            step = v["now"][0]
        if step:
            out.append(f"{clean(step)} ({key})")
    return "; ".join(out) or None


# ------------------------------------------------------------------ writing

def reason_lines(row: dict, shown: dict) -> list[str]:
    """The pilot's own words and numbers. A clock or threat list prints in full only when it changed for the seat."""
    p, out, seat = row.get("plan") or {}, [], row.get("seat")
    out.append(f"  - rationale: {clean(row.get('rationale')) or 'not logged'}")
    if not p:
        out.append("  - plan: not logged for this decision")
        return out

    def changed(key: str, value: object) -> bool:
        if shown.get((seat, key)) == value:
            return False
        shown[(seat, key)] = value
        return True

    ctl = p.get("controller") or {}
    if ctl:
        out.append(f"  - in charge: {ctl.get('chose')} ({clean(ctl.get('why'))})")
        for v in ctl.get("vetoes") or []:
            out.append(f"    - vetoed by {v.get('part')}: {named(row, (v.get('action') or {}).get('choice'))}: "
                       f"{clean(v.get('why'))}")
        props = [f"{x.get('part')}: {'/'.join(x.get('cards') or []) or x.get('for')} score {x.get('score')} "
                 f"({clean(x.get('why'))})" for x in ctl.get("proposals") or []]
        if len(props) > 1:
            out.append("    - proposals: " + " | ".join(props))
    st = p.get("strategy") or {}
    if st:
        held = ", ".join(st.get("answers") or []) or "none"
        text = f"strategy {st.get('name')}: {clean(st.get('reason'))}; answers held: {held}"
        if changed("strategy", (text, st.get("threats"))):
            out.append(f"  - {text}")
            for t in st.get("threats") or []:
                out.append(f"    - threat {t.get('opp')} {t.get('score')}: {clean(t.get('why'))} (target {t.get('target')})")
        else:
            out.append(f"  - strategy {st.get('name')} (threats and held answers unchanged for this seat)")
    clock = ctl.get("clock") or []
    if clock:
        if changed("clock", clock):
            for c in clock:
                out.append(f"  - believes {c.get('seat')}: {c.get('turns')} turns from {c.get('line')}, missing "
                           f"{', '.join(c.get('missing') or []) or 'nothing'}; pressure {c.get('pressure')} "
                           f"({clean(c.get('why'))})")
        else:
            out.append("  - opponent clocks unchanged")
    if ctl.get("own_clock"):
        out.append(f"  - own clock: {json.dumps(ctl['own_clock'])}")
    csi = p.get("csi") or {}
    if csi:
        out.append(f"  - win model: plan {csi.get('plan')}, chance of winning next turn p={csi.get('p_next')}, "
                   f"value {csi.get('value')}, obstacle: {clean(csi.get('obstacle'))}; candidates "
                   f"{csi.get('candidates')}")
    for key, v in p.items():
        if key not in OWN_HANDLING and isinstance(v, dict) and v:
            slim = {k: x for k, x in v.items() if k not in ("lines", "nodes") and x not in (None, [], "", {})}
            if changed(key, slim):
                out.append(f"  - {key}: {clean(json.dumps(slim, ensure_ascii=False))[:900]}")
    rejected = [f"{named(row, (r.get('action') or {}).get('choice'))} ({r.get('problem')})" for r in p.get("rejected") or []]
    if rejected:
        out.append("  - passed over: " + "; ".join(rejected[:6]))
    step = next_step(p)
    if step:
        out.append(f"  - plan's next step: {step}")
    return out


def decision_lines(row: dict, event: dict, kind: str, shown: dict) -> list[str]:
    state = event.get("state") or {}
    opts = [option_name(c) for c in options(row)]
    offered = "; ".join(opts[:MAX_OPTIONS]) + (f"; and {len(opts) - MAX_OPTIONS} more" if len(opts) > MAX_OPTIONS else "")
    if not opts:
        offered = clean((row.get("legal") or {}).get("respond_with")) or "not logged"
    head = "HELD AN ANSWER AND PASSED" if kind == "held" else f"chose **{chosen(row)}**"
    out = [f"- [{row['row']}] **{row.get('player')}** ({state.get('step', row.get('step'))}): "
           f"\"{clean(row.get('message'))}\" -> {head}"]
    if kind == "held":
        out.append(f"  - could have cast: {', '.join(held_answers(row))}")
    if stack_line(state):
        out.append(f"  - on the stack: {stack_line(state)}")
    out.append(f"  - offered: {offered}")
    out.extend(reason_lines(row, shown))
    pool = row.get("own_pool")
    if pool and (not isinstance(pool, dict) or any(pool.values())):
        out.append(f"  - mana floating: {pool}")
    if row.get("accepted") is False or row.get("engine_error") or row.get("invalid_attempts"):
        out.append(f"  - NOT ACCEPTED or retried: {row.get('engine_error') or row.get('invalid_attempts')}")
    return out


def shape(text: str) -> str:
    """A line or reason with its numbers taken out, so that two steps of one loop read alike."""
    return re.sub(r"\d+", "#", text)


class Repeats:
    """Steps of a loop or a committed plan that were already written out in full this turn."""

    def __init__(self, out: list[str]) -> None:
        self.out, self.rows, self.what, self.seen, self.lines, self.last = out, [], Counter(), set(), set(), None

    def is_repeat(self, row: dict, stack: str) -> bool:
        why = clean(row.get("rationale"))
        key = (row.get("seat"), row.get("message"), chosen(row), shape(why), shape(stack))
        again = key == self.last or ("committed" in why and key in self.seen)
        self.seen.add(key)
        self.last = key
        if again:
            self.rows.append(row["row"])
            self.what[f"{row.get('player')}: {chosen(row)}"] += 1
        return again

    def engine(self, text: str) -> None:
        """An engine line; inside a repeated stretch, one already printed this turn is only counted."""
        key = shape(re.sub(r" \(#\d+\)$", "", text))
        if self.rows and key in self.lines:
            return
        self.flush()
        self.lines.add(key)
        self.out.append(f"- > {text}")

    def flush(self) -> None:
        if self.rows:
            done = "; ".join(f"{name} x{n}" for name, n in self.what.most_common())
            self.out.append(f"- ...{len(self.rows)} more steps of the same kind, for the same reasons (engine lines "
                            f"that differ only in numbers left out): {done}. Rows {self.rows[0]} to {self.rows[-1]}.")
        self.rows, self.what = [], Counter()


def story(game: dict, timeline: list, rows: list[dict], rules: dict, lands: set[str]) -> list[str]:
    round_of: dict = {}
    for _kind, e, r in timeline:
        if r is not None and e.get("state"):
            round_of.setdefault(e["state"].get("turn"), r.get("turn"))
    names = [s.get("name") for s in game.get("seats", [])]
    out = [f"# Game story: {game.get('game_id')}",
           "",
           f"Seats in order: {', '.join(names)}. Winner: {game.get('winner')}. Eliminated in order: "
           f"{', '.join(game.get('elimination_order') or []) or 'none'}. Engine turns: {game.get('turns')}.",
           "",
           "Reading notes: rows are `s<seat>:<line>` of decisions/seat<seat>.jsonl; `#n` is the engine event. Numbers "
           "are the pilot's own. No pilot records the board it expected after an action: `plan's next step` is what it "
           "wrote down, to set beside what the engine then reported. A win probability exists only where a `win model` "
           "line appears; other pilots record turns estimates, or nothing. The opponent clock logged by each pilot has "
           "no entry for its own seat, and none has been worked out here (the clock code reads opponents, whose hands "
           "are unknown to it). 'Untapped mana permanents' counts permanents, not mana. Forced passes, idle windows and "
           "mana taps are left out and counted per turn."]
    shown: dict = {}
    zones: dict = {}
    casts: Counter = Counter()
    opening = opening_state(timeline)
    turn, idle, held_seen, again = None, 0, set(), Repeats(out)
    life: dict[str, int] = {}

    def close_turn() -> None:
        nonlocal idle
        again.flush()
        if turn is not None:
            out.extend(["", f"_{idle} forced passes / idle windows / mana taps left out this turn._"])
        idle = 0

    for kind, e, row in timeline:
        state = e.get("state") or {}
        if state.get("players") and state.get("turn") != turn and kind != "game_end":
            close_turn()
            turn = state.get("turn")
            held_seen, shown, again = set(), {}, Repeats(out)
            head = state
            if turn == 1:
                head = opening or state
                active = next((x["state"].get("active_player") for _k, x, _r in timeline
                               if (x.get("state") or {}).get("turn") == 1 and x["state"].get("active_player")), None)
            else:
                active = state.get("active_player")
            out += ["", f"## Turn {turn} (round {round_of.get(turn, 'not logged')}): {active or 'not logged'}", ""]
            if turn == 1 and opening:
                out.append("Hands here are the kept opening hands, after mulligans and before the first draw.")
            out += board_lines(head, rules, zones, lands, casts)
            out += ["", "### What happened", ""]
            life = {p["name"]: p.get("life") for p in state["players"]}
        for p in (state.get("players", []) if kind != "game_end" else []):
            if p.get("name") in life and p.get("life") != life[p["name"]]:
                if not again.rows:
                    out.append(f"- life: {p['name']} {life[p['name']]} -> {p.get('life')}")
                    life[p["name"]] = p.get("life")
        if kind == "game_action":
            text = clean(e.get("message"))
            cast = COMMAND_CAST.match(text)
            if cast:
                casts[cast.groups()] += 1
            if text and not NOISE.search(text):
                again.engine(f"{text} (#{e.get('seq')})")
        elif row is not None:
            what = keep(row)
            if what is None:
                idle += 1
                continue
            if what == "held":
                key = (row.get("seat"), tuple(held_answers(row)), shape(stack_line(state)),
                       shape(clean(row.get("rationale"))))
                if key in held_seen:
                    idle += 1
                    continue
                held_seen.add(key)
            elif again.is_repeat(row, stack_line(state)):
                continue
            again.flush()
            if kind == "orphan":
                out.append("- (the next row matched no engine event; placed by game_seq, no stack or step from the engine)")
            out += decision_lines(row, e, what, shown)
    close_turn()
    out += ending(game, timeline, rows)
    return out


def ending(game: dict, timeline: list, rows: list[dict]) -> list[str]:
    actions = [clean(e.get("message")) for k, e, _ in timeline if k == "game_action"]
    out = ["", "## Opening hands and mulligans", ""]
    first = next((e["state"] for _k, e, _r in timeline if (e.get("state") or {}).get("players")), {})
    for r in rows:
        if "ulligan" in str(r.get("message")) or "bottom of your library" in str(r.get("message")):
            out.append(f"- [{r['row']}] {r.get('player')}: \"{clean(r.get('message'))}\" -> {chosen(r)}; "
                       f"{clean(r.get('rationale'))}")
    kept = opening_state(timeline) or first
    for p in kept.get("players", []):
        out.append(f"- kept opening hand of {p['name']}: {counted(card_names(p.get('hand')))}")
    out += ["", "## Winner and how", "", f"Winner: {game.get('winner')} (termination: {game.get('termination_reason')}).",
            "Engine lines about losing or winning, then its last 25 lines:", ""]
    out += [f"- {a}" for a in actions if re.search(r"has lost|lost the game|wins the game|you win|is the winner", a, re.I)]
    out += ["", *[f"- {a}" for a in actions[-25:]]]
    held = {a for r in rows for a in ((r.get("plan") or {}).get("strategy") or {}).get("answers") or []}
    out += ["", "## Answers used", "",
            "Engine-log casts of any card that some pilot named as a held answer (what each one hit is known only if "
            "the line says so):", ""]
    used = [a for a in actions if any(re.search(rf" casts {re.escape(n)}\b", a) for n in held)]
    out += [f"- {a}" for a in used] or ["- none"]
    out += ["", "## Countered", ""]
    out += [f"- {a}" for a in actions if re.search(r"\bcounter(ed|s spell| target)|is countered", a, re.I)] or \
           ["- no engine line reports a countered spell"]
    out += ["", "## Slowest choices", ""]
    for r in sorted(rows, key=lambda r: -(r.get("latency_ms") or 0))[:10]:
        out.append(f"- [{r['row']}] {r.get('player')}, round {r.get('turn')}: {r.get('latency_ms')} ms, {chosen(r)}")
    out += ["", "## Decklists", ""]
    for s in game.get("seats", []):
        out += [f"### {s.get('name')} ({s.get('commander')}; {s.get('deck_name')})",
                "; ".join(s.get("decklist") or ["not logged"]), ""]
    return out


# ------------------------------------------------------------------ the short file

def plays(actions: list[str]) -> list[str]:
    """What resolved or was countered, from the engine's lines."""
    out, countered = [], set()
    for text in actions:
        hit = re.match(r"^(.+?) is countered by (.+)$", text)
        if hit:
            countered.add(hit.group(1))
            out.append(f"{hit.group(1)} COUNTERED by {hit.group(2)}")
            continue
        hit = re.match(r"^(\w+) puts (.+?) from (?:hand|stack) (?:onto the Battlefield|into (?:their )?graveyard)", text)
        if hit and hit.group(2) not in countered:
            out.append(f"{hit.group(1)}: {hit.group(2)}")
        elif re.search(r"has lost the game|wins the game", text):
            out.append(text)
    return [f"{x} x{n}" if n > 1 else x for x, n in Counter(out).items()]


def notable(row: dict, what: str) -> tuple[int, str] | None:
    """(priority, label) for a decision the short file keeps: smaller is kept first."""
    p = row.get("plan") or {}
    ctl = p.get("controller") or {}
    pick = chosen(row)
    held = (p.get("strategy") or {}).get("answers") or []
    if pick.endswith("[cast]") and pick[:-len(" [cast]")] in held:
        return 0, "ANSWER USED"
    dropped = re.search(r"(?:abandoned|switched from)[^\"\]}]{0,100}", clean(row.get("rationale")) + " " + json.dumps(p))
    if dropped:
        return 1, f"PLAN DROPPED ({dropped.group(0)})"
    if str(ctl.get("chose")) == "win":
        return 2, "WIN TRIED"
    parts = {x.get("part"): x.get("action") for x in ctl.get("proposals") or []}
    split = "develop" in parts and "interact" in parts and parts["develop"] != parts["interact"]
    vetoes = [named(row, (v.get("action") or {}).get("choice")) for v in ctl.get("vetoes") or []
              if v.get("part") == "interact"]
    if ctl.get("chose") == "interact" or split or vetoes:
        said = [f"interact vetoed {', '.join(vetoes[:3])}"] if vetoes else []
        if split:
            said.append(f"interact proposed {named(row, (parts['interact'] or {}).get('choice'))}")
        said.append(f"{ctl.get('chose')} decided")
        return 3, f"DEVELOP/INTERACT DISAGREED ({'; '.join(said)})"
    if what == "held":
        return 4, f"ANSWER HELD BACK ({', '.join(held_answers(row))})"
    return None


def brief_lines(game: dict, timeline: list, lands: set[str], limit: int = BRIEF_LINES) -> list[str]:
    turns: list[dict] = []
    casts: Counter = Counter()
    seen: set = set()
    opening = opening_state(timeline)
    for _kind, e, row in timeline:
        state = e.get("state") or {}
        if state.get("players") and e.get("type") != "game_end" and (not turns or state.get("turn") != turns[-1]["turn"]):
            head = opening if state.get("turn") == 1 and opening else state
            board = []
            for p in head.get("players", []):
                field = p.get("battlefield") or []
                land = [x.get("name") for x in field if is_land(x, lands)]
                other = [x.get("name") for x in field if not is_land(x, lands)]
                zone = commanders_at(head, p, casts).replace("command zone now", "zone").replace("cast from there ", "")
                board.append(f"- {p.get('name')} {p.get('life')} | hand: {counted(card_names(p.get('hand')))} | lands: "
                             f"{counted(land)} | other: {counted(other)} | {zone}")
            turns.append({"turn": state.get("turn"), "round": None, "active": None, "board": board,
                          "actions": [], "picks": [], "also": []})
        if not turns:
            continue
        now = turns[-1]
        now["active"] = now["active"] or state.get("active_player")
        if e.get("type") == "game_action":
            text = clean(e.get("message"))
            cast = COMMAND_CAST.match(text)
            if cast:
                casts[cast.groups()] += 1
            now["actions"].append(text)
        if row is not None:
            now["round"] = now["round"] or row.get("turn")
            what = keep(row)
            hit = notable(row, what) if what else None
            if hit:
                pri, label = hit
                # one win attempt a seat a turn; held and disputed choices once per card
                key = (now["turn"], row.get("player"), pri) + (() if pri == 2 else (chosen(row), label))
                if key not in seen:
                    seen.add(key)
                    if pri >= 3:
                        now["also"].append(f"[{row['row']}] {row.get('player')} {label}: {chosen(row)}")
                    else:
                        why = clean(row.get("rationale"))[:110]
                        now["picks"].append((pri, row["row"],
                                             f"  * [{row['row']}] {row.get('player')} {label}: {chosen(row)} -- {why}"))
    head = [f"# Brief: {game.get('game_id')} - winner {game.get('winner')}; out in order: "
            f"{', '.join(game.get('elimination_order') or []) or 'none'}",
            "Board lines are at the start of each turn (turn 1: kept opening hands). [s<seat>:<line>] is the decision row."]
    fixed = len(head) + 1 + sum(1 + len(t["board"]) + bool(plays(t["actions"])) + bool(t["also"]) for t in turns)
    ranked = sorted((pri, i, j) for i, t in enumerate(turns) for j, (pri, _r, _l) in enumerate(t["picks"]))
    chosen_picks = {(i, j) for _p, i, j in ranked[:max(0, limit - fixed)]}
    out = head
    left = []
    for i, t in enumerate(turns):
        out.append(f"## T{t['turn']} r{t['round'] or '?'} {t['active'] or 'not logged'}")
        out += t["board"]
        done = plays(t["actions"])
        if done:
            text = "; ".join(done)
            out.append("- plays: " + (text if len(text) <= 500 else text[:500] + " ..."))
        for j, (_pri, ref, line) in enumerate(t["picks"]):
            if (i, j) in chosen_picks:
                out.append(line)
            else:
                left.append(ref)
        if t["also"]:       # held back, and develop against interact: one line a turn, so that none crowds out
            text = "; ".join(t["also"])
            out.append("  * held or disputed: " + (text if len(text) <= 600 else
                       f"{text[:600]} ... ({len(t['also'])} in this turn, see the full story)"))
    if left:
        out.append(f"Left out for length, {len(left)} more such decisions: {', '.join(left[:80])}"
                   f"{' ...' if len(left) > 80 else ''}")
    return out


def run(folder: Path, out_path: Path, brief_path: Path | None = None) -> dict:
    folder = game_dir(folder)
    refuse_human(out_path)
    rules: dict[str, list[str]] = {}
    game = json.loads((folder / "game.json").read_text(encoding="utf-8"))
    rows = load_rows(folder, rules)
    events = load_events(folder)
    lands = catalogue_lands() | {str(c.get("name")) for e in events for p in (e.get("state") or {}).get("players", [])
                                 for c in p.get("battlefield") or [] if "Land" in str(c.get("typeLine", ""))}
    timeline, orphans = merge(events, rows)
    text = "\n".join(story(game, timeline, rows, rules, lands)) + "\n"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    brief_count = None
    if brief_path:
        refuse_human(brief_path)
        brief = brief_lines(game, timeline, lands)
        brief_path.parent.mkdir(parents=True, exist_ok=True)
        brief_path.write_text("\n".join(brief) + "\n", encoding="utf-8")
        brief_count = len(brief)
    kept = Counter(keep(r) for r in rows)
    return {"rows": len(rows), "kept": kept["decision"], "held_passes": kept["held"], "left_out": kept[None],
            "rows_without_event": len(orphans), "lines": text.count("\n"), "bytes": len(text.encode("utf-8")), "brief_lines": brief_count}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--brief", type=Path, help=f"also write a short file of at most about {BRIEF_LINES} lines")
    a = ap.parse_args()
    print(json.dumps(run(a.folder, a.out, a.brief)))


if __name__ == "__main__":
    main()
