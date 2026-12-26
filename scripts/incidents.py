"""Lists the possible mistakes of a round's interactive games, for the reviewers to look at first.

    python scripts/incidents.py tr-r18 [--runs DIR] [--out DIR]

Reads runs/<round>/stats/ (quality.jsonl when it is there, summary.json otherwise) and the decision logs, and writes
runs/<round>/incidents.jsonl and incidents.md. One incident is one behaviour of one seat in one game, however many rows show it:
{id, cell, seat, deck, kind, turn, rows, sure, signature, failure, note}. Rows are lines of decisions/seatN.jsonl, the first is 1; the turn
is the table round of those logs. The signature names the behaviour (kind | what | card) and never the deal, so that rounds can be compared;
`failure` is the entry of data/training/failures.json with a pattern in its "signatures" that matches, or null.

An incident is a place to look, not a verdict: "confirmed" means that the log shows it happened, not that it was wrong to do.
Games of a person against the pilots are never read.
"""
from __future__ import annotations

import argparse
import collections
import ctypes
import fnmatch
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import failures  # noqa: E402

KINDS = {
    "missed_win": "Missed wins", "self_inflicted_loss": "Self-inflicted losses", "abandoned_win": "Abandoned verified wins",
    "counter_war": "Counter wars", "missed_protection": "Missed protection", "missed_disruption": "Missed disruption",
    "wrong_target_or_mode": "Target or mode against the reason", "failed_payment": "Failed payments",
    "plan_change": "Unexpected changes of plan", "wasted_action": "Repeated or wasteful actions",
}
# What quality.jsonl calls it, and the words of the signature.
QUALITY = {"win_missed": "missed_win", "win_misverified": "abandoned_win", "win_abandoned": "abandoned_win", "protection": "missed_protection",
           "disruption": "missed_disruption", "unforced_loss": "self_inflicted_loss", "payment_failed": "failed_payment",
           "wrong_target_or_mode": "wrong_target_or_mode", "wasted_action": "wasted_action"}

RITUALS = {"Dark Ritual", "Cabal Ritual", "Rite of Flame", "Culling the Weak", "Infernal Plunge", "Jeska's Will", "Seething Song"}
INSTANT_TOP = {"Vampiric Tutor", "Enlightened Tutor", "Mystical Tutor", "Worldly Tutor"}     # one card, put on top of the library
TOP_TUTORS = INSTANT_TOP | {"Imperial Seal"}
ANSWER_LANDS = {"Boseiju, Who Endures", "Otawara, Soaring City"}
WHEELS = {"Windfall", "Wheel of Fortune", "Timetwister", "Echo of Eons"}
FREE_ANSWERS = {"Force of Will", "Force of Negation", "Fierce Guardianship", "Deflecting Swat", "Mindbreak Trap", "Mental Misstep", "Pact of Negation",
                "Flusterstorm", "Swan Song", "Silence", "An Offer You Can't Refuse", "Snapback", "Commandeer"}
COUNTERS = {"Force of Will", "Force of Negation", "Fierce Guardianship", "Mindbreak Trap", "Mental Misstep", "Pact of Negation", "Flusterstorm", "Swan Song",
            "An Offer You Can't Refuse", "Dispel", "Strix Serenade", "Red Elemental Blast", "Pyroblast", "Commandeer", "Spell Pierce", "Stern Scolding"}
REDIRECTS = {"Deflecting Swat", "Misdirection", "Redirect Lightning"}
PIECES = {"Thassa's Oracle", "Demonic Consultation", "Tainted Pact", "Underworld Breach", "Ad Nauseam", "Finale of Devastation"}
LINE = re.compile(r"\[win\]|\[set-up\]|verified win|committed|loop")
AGAINST = (  # an adviser's note on the card just chosen, that says not to
    (re.compile(r"wait for their end step|the end of their turn is better|better flashed in at|its flash is wasted"), "main phase, its note says the end step"),
    (re.compile(r"(?<!protection)\bhold$|: hold:"), "its note says hold"),
    (re.compile(r"held for its line|not scripted|only with .* style lines"), "its note says only with its line"),
    (re.compile(r"\bkeep it (?:in hand|for)|makes mana with nothing to spend it on"), "its note says keep it"),
)
STATED = (
    re.compile(r"\[removal\] removal (?P<card>[^;\[\]]+?) on (?P<aim>[^:;(]+?) \(value"),
    re.compile(r"\[staple\] (?P<card>[^;:\[\]]+?): (?:channel to (?:bounce|destroy)|remove|answer) (?P<aim>[^:;(]+?)(?: now)? \("),
)


# ---- reading a game

def _low_priority() -> str:
    """Below normal, and whether it took effect."""
    if sys.platform != "win32":
        return "not Windows: priority left alone"
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetPriorityClass.argtypes, k.GetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong], [ctypes.c_void_p]
    k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)
    return "below normal priority" if k.GetPriorityClass(k.GetCurrentProcess()) == 0x4000 else "PRIORITY NOT LOWERED"


def row(raw: dict, i: int) -> dict:
    """What the detectors need of one line of a decision log."""
    o, dec = raw.get("observation") or {}, raw.get("decision") or {}
    ch = (raw.get("legal") or {}).get("choices") or []
    want = str(dec.get("choice"))
    pick = next((c for c in ch if str(c.get("id")) == want or str(c.get("index")) == want), None) or {}
    me = next((b for b in o.get("board") or [] if b.get("is_you")), {})
    return dict(i=i, seq=raw.get("game_seq") or 0, turn=raw.get("turn"), step=raw.get("step") or "", mine=raw.get("active_player") == raw.get("player"),
                type=(raw.get("decision_type") or "").replace("GAME_", ""), msg=raw.get("message") or "", pick=pick.get("name"), act=pick.get("action"),
                pid=pick.get("id"), amount=dec.get("amount"), why=raw.get("rationale") or "", passed=bool(raw.get("is_pass")),
                names=[c.get("name") for c in ch], lands=[c.get("name") for c in ch if c.get("action") == "land"], me=raw.get("player"),
                stack=[(s.get("owner"), s.get("name"), bool(s.get("ability_text")), s.get("targets") or []) for s in o.get("stack") or []],
                life=me.get("life") or 0, hand=[c if isinstance(c, str) else c.get("name") for c in me.get("hand") or []],
                board=[p.get("name") for p in me.get("battlefield") or []])


def rows_of(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return [row(json.loads(line), i) for i, line in enumerate(fh, 1)]


def events_of(game: Path) -> list[tuple]:
    """[(seq, message)] of the engine's log."""
    f = game / "privileged" / "server_game_events.jsonl"
    if not f.exists():
        return []
    with open(f, encoding="utf-8") as fh:
        return [(e.get("seq") or 0, e.get("message") or "") for e in (json.loads(x) for x in fh if '"game_action"' in x)]


# ---- detectors over one seat's rows: each yields (kind, what, card, [rows], sure, note)

def acts(r: dict) -> bool:
    return r["type"] == "SELECT" and not r["passed"] and bool(r["pick"])


def answers_to(rows: list[dict], k: int, card: str, types: tuple, span: int = 6):
    """The prompts our own `card` asks after row k, until something else is chosen."""
    for r in rows[k + 1:k + 1 + span]:
        if acts(r):
            return
        if r["type"] in types and r["stack"] and r["stack"][0][:2] == (r["me"], card):
            yield r


def aims(rows):
    for k, r in enumerate(rows):
        if not acts(r) or LINE.search(r["why"]):
            continue
        m = None if "[csi] disrupt" in r["why"].split(";")[0] else next((m for rx in STATED for m in [rx.search(r["why"])] if m and m["card"] == r["pick"]), None)
        if m:
            t = next(answers_to(rows, k, r["pick"], ("TARGET",)), None)
            if t and t["pick"] and t["pick"] != m["aim"]:
                there = m["aim"] in t["names"]
                yield ("wrong_target_or_mode", "aimed at another permanent than its reason", r["pick"], [r["i"], t["i"]], "confirmed" if there else "suspected",
                       f"reason {m['aim']}, target {t['pick']}" + ("" if there else f"; {m['aim']} was not offered"))
        if re.search(r"\[csi\] (?:counter |stop a win: .*counter )", r["why"]):
            t = next(answers_to(rows, k, r["pick"], ("CHOOSE_ABILITY",)), None)
            if t and re.search(r"mode/ability:\s*(?:destroy|return)", t["why"]):
                yield "wrong_target_or_mode", "cast to counter, mode destroys", r["pick"], [r["i"], t["i"]], "confirmed", "the mode chosen does not counter"


def searches(rows):
    """A tutor whose stated card is not the one it takes."""
    for k, r in enumerate(rows):
        m = acts(r) and re.search(r"\[csi\] progress: cast (?P<a>.+?) -> (?P<b>.+?) \(", r["why"].split(";")[0])
        if not m or LINE.search(r["why"].split(";")[0]) or m["a"] != r["pick"] or r["pick"] in ("Chrome Mox", "Mox Diamond"):
            continue
        aim = m["b"]
        t = next((t for t in answers_to(rows, k, r["pick"], ("TARGET",), 8) if re.search(r"Select an? .*card", t["msg"])), None)
        if t and t["pick"] and t["pick"] != aim and aim in t["names"]:
            yield "plan_change", "search takes another card than its reason", r["pick"], [r["i"], t["i"]], "suspected", f"reason {aim}, took {t['pick']}"


def setups(rows):
    """A set-up of several casts, dropped before its last one in the turn that began it."""
    seen = {}
    for k, r in enumerate(rows):
        m = acts(r) and r["mine"] and re.search(r"\[set-up\] set-up: \(.*?\) (?P<steps>.+?); committed set-up", r["why"])
        if not m:
            continue
        steps = re.findall(r"cast ([^;]+?)(?: -> [^;]+)?(?:;|$)", m["steps"])
        rest = [x for x in rows[k:] if x["turn"] == r["turn"] and x["mine"] and acts(x)]
        steps = [re.sub(r" X=\d+$", "", x.strip()) for x in steps]
        done = collections.Counter(x["pick"] for x in rest)
        left = [s for s in steps if not done[s]]
        end = rest[-1]
        if left and r["turn"] not in seen and not any("[win]" in x["why"] for x in rest):
            seen[r["turn"]] = 1
            yield "plan_change", "set-up dropped before its last cast", left[0], [r["i"], end["i"]], "confirmed", "planned " + " then ".join(steps) + "; not cast: " + ", ".join(left)


def notes_against(rows):
    for r in rows:
        if not acts(r) or not r["mine"] or r["pick"] in INSTANT_TOP or "unless mana is idle" in r["why"] or r["step"].upper().startswith(("END", "CLEANUP")):
            continue
        parts = [p.strip() for p in r["why"].split(";")]
        if LINE.search(parts[0]) or parts[0].count("[csi]"):
            continue                                   # the planner outranks a note on purpose
        for rx, what in AGAINST:
            hit = next((p for p in parts if rx.search(p) and "|" not in p), None)
            if hit:
                yield "plan_change", "cast against its own note: " + what, r["pick"], [r["i"]], "suspected", hit[:140]
                break


def repeats(rows):
    worn, same = {}, collections.defaultdict(list)
    for k, r in enumerate(rows):
        if not acts(r):
            continue
        if "equip" in r["why"].split(";")[0]:
            t = next((t for t in rows[k + 1:k + 4] if t["type"] == "TARGET"), None)
            if t and t["pid"]:
                if worn.get(r["pid"]) == t["pid"]:
                    yield "wasted_action", "equips the creature that wears it", r["pick"], [r["i"], t["i"]], "confirmed", f"on {t['pick']} again"
                worn[r["pid"]] = t["pid"]
        if "cast from an alternative zone" in r["why"].split(";")[0]:
            yield "wasted_action", "borrowed or exiled card cast because it can be", "*", [r["i"]], "suspected", r["pick"]
        if r["act"] == "activate" and not LINE.search(r["why"]) and not re.search(r"mana|untap|pay # life|pay \d+ life", r["why"].split(";")[0]):
            same[(r["turn"], r["pid"], r["pick"], re.sub(r"\d+(?:\.\d+)?", "#", r["why"].split(";")[0]))].append(r)
    for (_t, _p, card, why), rs in same.items():
        if len(rs) >= 4 and len({tuple(sorted(x["hand"])) for x in rs}) == 1 and len({tuple(sorted(x["board"])) for x in rs}) == 1:
            yield "wasted_action", "same ability again and again, hand and board unchanged", card, [x["i"] for x in rs], "suspected", f"{len(rs)} times: {why[:90]}"


def spent_for_nothing(rows):
    for k, r in enumerate(rows):
        if r["type"] == "GET_AMOUNT":
            if r["amount"] == 0 and "{X}" in r["msg"] and not re.search(r"\[csi\]|\[win\]", r["why"].split(";")[0]) and r["stack"]:
                yield "wasted_action", "cast for X = 0", r["stack"][0][1], [r["i"]], "suspected", r["why"][:140]
        if not acts(r) or r["act"] != "cast":
            continue
        rest = [x for x in rows[k + 1:] if x["turn"] == r["turn"] and x["mine"] == r["mine"]]
        if r["pick"] in RITUALS and not any(acts(x) for x in rest):
            yield "wasted_action", "ritual with nothing after it", r["pick"], [r["i"]], "suspected", "nothing else is cast or activated that turn"
        if r["pick"] == "Chrome Mox":
            asked = [x for x in rows[k + 1:k + 40] if "imprint" in (x["msg"] + x["why"]).lower()]
            took = [x for x in asked if x["type"] == "TARGET" and x["pick"]]
            if not took and any(x["turn"] != r["turn"] or "Chrome Mox" in x["board"] for x in rows[k + 1:]):
                yield "wasted_action", "imprint rock with nothing imprinted", r["pick"], [r["i"]], "suspected", "no card is put under it"
        if r["pick"] in WHEELS and not LINE.search(r["why"].split(";")[0]):
            lost = sorted(set(r["hand"]) & FREE_ANSWERS)
            if len(lost) >= 2:
                yield "wasted_action", "wheel throws away our own answers", r["pick"], [r["i"]], "suspected", ", ".join(lost)


def given_up(rows):
    """A card that wins by itself or with one other is discarded, exiled or put on the bottom as the least useful."""
    for r in rows:
        if r["type"] == "TARGET" and r["pick"] in PIECES:
            m = re.search(r"most expendable \(hand\)|\[sacrifice\] (?P<how>discard|bottom): (?P<card>.+?) is the least useful|gives up", r["why"].split(";")[0])
            if m:
                yield "wasted_action", "win piece given up: " + ("put on the bottom" if m["how"] == "bottom" else "discarded or exiled"), r["pick"], [r["i"]], "suspected", r["why"][:140]


def held_back(rows):
    """Cards that were there and not used for what they are, and cards used too early."""
    turns = collections.defaultdict(list)
    for r in rows:
        if r["mine"]:
            turns[r["turn"]].append(r)
    for rs in turns.values():
        offered = [r for r in rs if r["type"] == "SELECT" and "Ad Nauseam" in r["names"]]
        if offered and offered[0]["life"] >= 20 and not any(acts(r) and (r["pick"] == "Ad Nauseam" or re.search(r"verified win|committed win", r["why"])) for r in rs):
            yield "missed_win", "castable in our own turn at 20 life or more and not cast", "Ad Nauseam", [r["i"] for r in offered][:3], "suspected", f"life {offered[0]['life']}"
        for r in rs:
            if acts(r) and r["act"] == "land" and r["pick"] in ANSWER_LANDS and set(r["lands"]) - ANSWER_LANDS and not LINE.search(r["why"].split(";")[0]):
                yield "wasted_action", "land that is an answer is played with another land in hand", r["pick"], [r["i"]], "suspected", "also " + ", ".join(sorted(set(r["lands"]) - ANSWER_LANDS))
            if not acts(r) or r["act"] != "cast" or LINE.search(r["why"].split(";")[0]):
                continue
            if r["pick"] in INSTANT_TOP and not r["step"].upper().startswith(("UPKEEP", "END", "CLEANUP")):
                took = next((t["pick"] for t in answers_to(rows, r["i"] - 1, r["pick"], ("TARGET",))), None)
                if not (took and any(took in x["hand"] for x in rs if x["i"] > r["i"])):
                    yield "wasted_action", "instant tutor for the top of the library in our own turn, after the draw", r["pick"], [r["i"]], "suspected", f"took {took}; not drawn this turn"
            if r["pick"] in ("Tainted Pact", "Demonic Consultation") and "Thassa's Oracle" in r["hand"]:
                yield "wasted_action", "half of a win is cast as a search with the other half in hand", r["pick"], [r["i"]], "suspected", r["why"][:140]
    for r in rows:
        if re.search(r"same optional question .* times this step: decline", r["why"]) and not r["msg"].startswith("Change this"):
            yield "plan_change", "a repeat guard declines the question", "*", [r["i"]], "suspected", r["msg"][:100]


def top_card(rows, events):
    """The card a tutor of ours put on top is shuffled away before it is drawn."""
    for k, r in enumerate(rows):
        if r["type"] != "TARGET" or not r["pick"] or not r["stack"] or r["stack"][0][0] != r["me"] or r["stack"][0][1] not in TOP_TUTORS:
            continue
        own = [q for q, m in events if q > r["seq"] and m.startswith(f"{r['me']}'s library is shuffled")]
        # The first shuffle is the tutor's own; the next one counts when the card has not reached the hand before it.
        if len(own) < 2:
            continue
        before = [x for x in rows[k + 1:] if x["seq"] < own[1]]
        if any(r["pick"] in x["hand"] for x in before) or any(x["turn"] != r["turn"] and x["mine"] for x in before):
            continue
        cause = next((x for x in reversed(before) if acts(x)), None)
        yield "wasted_action", "card put on top is shuffled away", r["stack"][0][1], [r["i"]] + ([cause["i"]] if cause else []), "confirmed", \
            f"{r['pick']}" + (f", by {cause['pick']}" if cause else "")


SEAT = (aims, searches, setups, notes_against, repeats, spent_for_nothing, given_up, held_back)

CASTS = re.compile(r"^(?P<who>\S+) casts (?P<card>.+?) \[(?P<id>\w+)\](?P<rest>.*)")
PITCHED = re.compile(r"^(?P<who>\S+) moves (?P<card>.+?) \[\w+\] from hand to the exile zone \(source: (?P<by>.+?) \[(?P<byid>\w+)\]")
LEFT = re.compile(r"^\S+ (?:puts|moves) .+? \[(?P<id>\w+)\] from stack ")
COUNTERED = re.compile(r"^(?P<card>.+?) \[(?P<id>\w+)\] is countered by (?P<by>.+?) \[(?P<byid>\w+)\]")


def wars(events: list[tuple]) -> list[tuple]:
    """From the engine's log: a win piece given for a pitch cost, counters of ours on our own spell, and fights of two counters or more, for the seats that lost them. [(player, kind, what, card, [seqs], sure, note)]"""
    cast, order, out, stack, given = {}, [], [], set(), {}
    for q, m in events:
        x = PITCHED.match(m)
        if x:
            given[x["byid"]] = x["card"]
        if x and x["card"] in PIECES:
            out.append((x["who"], "wasted_action", "win piece exiled to pay for another card", x["card"], [q], "suspected", f"for {x['by']}"))
        c = CASTS.match(m)
        if c:
            aim = re.search(r" targeting .*?\[(\w+)\]", c["rest"])
            cast[c["id"]] = dict(who=c["who"], card=c["card"], aim=aim and aim[1], seq=q, id=c["id"])
            order.append(cast[c["id"]])
            if cast[c["id"]]["aim"] not in stack:              # a permanent: no fight over that spell any more
                cast[c["id"]]["aim"] = None
            stack.add(c["id"])
            own = cast.get(cast[c["id"]]["aim"])
            if own and own["who"] == c["who"] and c["card"] in COUNTERS:
                out.append((c["who"], "wasted_action", "our counterspell is aimed at our own spell", c["card"], [q], "confirmed", own["card"]))
        gone = LEFT.match(m)
        if gone:
            stack.discard(gone["id"])
            trap = cast.get(gone["id"])
            if trap and trap["card"] == "Mindbreak Trap" and trap["aim"] in cast and "lost" not in trap and not any(
                    s["aim"] == trap["id"] and s["card"] in REDIRECTS and "lost" not in s for s in order):
                cast[trap["aim"]].setdefault("lost", trap["card"])         # it exiles its target, and the log does not say so
        d = COUNTERED.match(m)
        if d and d["id"] in cast and d["id"] != d["byid"] and not d["card"].startswith("Ability ("):
            s, by = cast[d["id"]], cast.get(d["byid"])
            s["lost"] = d["by"]
            if by and by["who"] == s["who"] and by["card"] not in COUNTERS:      # aimed at it is said above; turned onto it by a redirect is no choice of ours
                out.append((s["who"], "wasted_action", "our own spell is countered by our own permanent", d["by"], [by["seq"]], "confirmed", s["card"]))
    def head(s):
        seen = set()
        while s["aim"] in cast and s["id"] not in seen:
            seen.add(s["id"])
            s = cast[s["aim"]]
        return s
    fights = collections.defaultdict(list)
    for s in order:
        if s["aim"] in cast and head(s) is not s:
            fights[head(s)["id"]].append(s)
    for h, spells in fights.items():
        if len(spells) < 2:
            continue
        top = cast[h]
        names = " > ".join([f"{top['card']} ({top['who']})"] + [f"{s['card']} ({s['who']}" + (f", {given[s['id']]} given for it)" if s["id"] in given else ")") for s in spells])
        for who in dict.fromkeys(s["who"] for s in spells):
            mine = [s for s in spells if s["who"] == who]
            ours, lost = top["who"] == who, "lost" in top
            if ours == lost:
                what = ("two counters or more spent, " if len(mine) >= 2 else "one counter spent, ") + ("our spell is lost" if ours else "their spell resolves")
                out.append((who, "counter_war", what, "*", [s["seq"] for s in mine], "suspected", names))
    return out


# ---- what the round's own statistics say

def from_quality(path: Path) -> list[dict]:
    return from_items([json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()])


def from_items(said: list[dict], mode: str = "ia") -> list[dict]:
    """The items of quality.py that are incidents, in the games of one mode."""
    out = []
    won = {(q["cell"], q["seat"], q.get("turn")) for q in said if q.get("metric") == "win_done"}
    for q in said:
        kind = QUALITY.get(q.get("metric"))
        if "its own Pact could not have been paid" in (q.get("note") or "") or \
                q.get("result") == "after an opposing answer" and (q["cell"], q["seat"], q.get("turn")) in won:
            continue                                       # a Pact we cannot pay for loses the game, and a win that went on was not given up
        if not kind or q.get("mode") != mode or (q["metric"] in ("protection", "disruption") and q.get("result") != "missed") or \
                q.get("result") == "cannot tell":
            continue
        out.append(dict(cell=q["cell"], seat=q["seat"], deck=q.get("deck"), kind=kind, turn=q.get("turn"), rows=q.get("rows") or [], sure=q.get("sure") or "suspected",
                        what=f"{q['metric']}: {q.get('result')}", card=q.get("card") or "*", note=q.get("note") or ""))
    return out


def from_summary(d: dict, seats: dict) -> list[dict]:
    """The same from summary.json, while a round has no quality.jsonl. `seats`: {(cell, deck): seat}."""
    out = []

    def put(g, x, kind, what, card="*", rows=(), sure="suspected", note="", turn=None):
        seat = x.get("seat") if isinstance(x.get("seat"), int) else seats.get((g["cell"], x["deck"]))
        out.append(dict(cell=g["cell"], seat=seat, deck=x["deck"], kind=kind, turn=turn if turn is not None else x.get("turn", x.get("round")),
                        rows=[r for r in rows if r], sure=sure, what=what, card=card or "*", note=note))

    for g in d.get("games") or []:
        if not g["cell"].startswith("ia"):
            continue
        for x in g.get("missed") or []:
            put(g, x, "missed_win", f"win not taken: {x.get('failure')}", sure="confirmed" if x.get("certain") else "suspected", note="won later" if x.get("won_later") else "")
        for x in g.get("broken") or []:
            put(g, x, "abandoned_win", "verified win broken off", rows=(x["first_row"] + 1, x["last_row"] + 1), sure="confirmed")
        for x in (x for x in g.get("losses") or [] if x.get("cls", "own") == "own"):
            put(g, x, "self_inflicted_loss", re.sub(r" with .*", "", x["cause"]), rows=((x.get("row") if x.get("row") is not None else -1) + 1,), sure="confirmed", note=x["cause"])
        for x in g.get("undone") or []:
            put(g, x, "failed_payment", "cast undone, payment failed", x["card"], (x["row"] + 1,), "confirmed")
        for x in g.get("disruption") or []:
            if x.get("status") == "passed":
                put(g, x | {"seat": None}, "missed_disruption", f"{x['kind']} piece not answered", (x["held"] or ["*"])[0], ((x.get("passed_row") or -1) + 1,),
                    note=f"{x['owner']}: {x['card']}; held {', '.join(x['held'])}")
        s = g.get("score") or {}
        for x in s.get("attempts") or []:
            if x.get("guard") == "payable, not cast":
                put(g, x, "missed_protection", "win begun without a payable shield", (x.get("guard_cards") or ["*"])[0], (x.get("row"),), note=x["outcome"])
        for x in s.get("met") or []:
            if x.get("status") == "missed":
                put(g, x, "missed_disruption", "win attempt not answered", x.get("answer") or "*", (x.get("row"),), note=f"{x['against']}: {x.get('why') or ''}")
    return out


# ---- the list

def signature(kind: str, what: str, card: str) -> str:
    return f"{kind} | {what} | {card or '*'}"


def match(sig: str, ledger: list[dict]) -> str | None:
    """The entry whose pattern fits; the longest pattern wins, so that an entry for one card goes before one for all."""
    best = max(((len(p), e["id"]) for e in ledger for p in e.get("signatures") or [] if fnmatch.fnmatchcase(sig, p)), default=None)
    return best[1] if best else None


def fill_turns(raw: list[dict], turns: dict) -> None:
    """The turn of a finding that names a row only. `turns`: {(cell, seat): [turn of each row]}."""
    for x in raw:
        t = turns.get((x["cell"], x["seat"]))
        if x["turn"] is None and x["rows"] and t and x["rows"][0] <= len(t):
            x["turn"] = t[x["rows"][0] - 1]


def merge(raw: list[dict], ledger: list[dict]) -> list[dict]:
    """One incident for each signature, cell and seat; ids in the order of the games."""
    out = {}
    for x in raw:
        sig = signature(x["kind"], x["what"], x["card"])
        e = out.setdefault((x["cell"], x["seat"], sig), dict(id="", cell=x["cell"], seat=x["seat"], deck=x["deck"], kind=x["kind"], turn=x["turn"], rows=[], sure=x["sure"],
                                                          signature=sig, failure=match(sig, ledger), note=x["note"]))
        e["rows"] = sorted(set(e["rows"]) | set(x["rows"]))
        if x["sure"] == "confirmed":
            e["sure"] = "confirmed"
        if x["turn"] is not None and (e["turn"] is None or x["turn"] < e["turn"]):
            e["turn"] = x["turn"]
        if x["note"] and x["note"] not in e["note"] and len(e["note"]) < 200:
            e["note"] = f"{e['note']}; {x['note']}" if e["note"] else x["note"]
    done = sorted(out.values(), key=lambda e: (e["cell"], e["seat"] if e["seat"] is not None else 9, e["turn"] or 0, e["signature"]))
    for n, e in enumerate(done, 1):
        e["id"] = f"I-{n:03d}"
    return done


def manifest_build(path: Path) -> str | None:
    """The commit a round was played on, from its manifest: a round the ledger does not know yet still shows which fixes it had."""
    if not path.exists():
        return None
    return (json.loads(path.read_text(encoding="utf-8")).get("build") or {}).get("head")


def page(round_id: str, found: list[dict], ledger: list[dict], build: str | None, source: str, holds=failures.in_build) -> str:
    by_id = {e["id"]: e for e in ledger}

    def where(x):
        return f"{x['cell']} s{x['seat']} T{x['turn']}" + (f" r{x['rows'][0]}" + (f"-{x['rows'][-1]}" if len(x["rows"]) > 1 else "") if x["rows"] else "")

    new, known = collections.defaultdict(list), collections.defaultdict(list)
    for x in found:
        (known[x["failure"]] if x["failure"] else new[x["signature"]]).append(x)
    back = {f for f in known if failures.reopens(by_id[f], build, holds)}
    sure = sum(x["sure"] == "confirmed" for x in found)
    out = [f"# Incidents of {round_id}", "",
           f"Made by `scripts/incidents.py` from the interactive games and {source}. {len(found)} incidents, {sure} of them certain to have happened; {len(new)} signatures are in no "
           "entry of the ledger, " f"{len(known)} entries of the ledger are seen again. An incident is a place to look, not a verdict: the list has false alarms and misses mistakes of judgement.",
           "", f"## NEW signatures ({len(new)})", ""]
    rank = list(KINDS)
    for sig, xs in sorted(new.items(), key=lambda t: (rank.index(t[1][0]["kind"]), -len(t[1]), t[0])):
        _k, what, card = sig.split(" | ")
        first = xs[0]
        note = first["note"].replace("|", "/")[:170]
        out.append(f"* **{KINDS[first['kind']]}**: {what}" + (f", {card}" if card != "*" else "") + f" ({first['sure']}, {len(xs)}x, {', '.join(sorted({str(x['deck']) for x in xs}))}): "
                   + "; ".join(where(x) for x in xs[:4]) + (f"; {len(xs) - 4} more" if len(xs) > 4 else "") + (f". {note}" if note else ""))
    if not new:
        out.append("None.")
    out += ["", f"## Known failures seen again ({len(known)})", "", "| id | failure | status | incidents | first places |", "|---|---|---|---|---|"]
    for f, xs in sorted(known.items(), key=lambda t: (t[0] not in back, -len(t[1]), t[0])):
        e = by_id[f]
        status = "**fixed in this build, look again**" if f in back else e["status"] + (", not in this build" if e["status"] == "fixed" else "")
        out.append(f"| {f} | {e['title'].replace('|', '/')} | {status} | {len(xs)} | " + "; ".join(where(x) for x in xs[:4]) + " |")
    out += ["", "## By kind", "", "| kind | incidents | certain | new |", "|---|---|---|---|"]
    for k, name in KINDS.items():
        xs = [x for x in found if x["kind"] == k]
        out.append(f"| {name} | {len(xs)} | {sum(x['sure'] == 'confirmed' for x in xs)} | {sum(not x['failure'] for x in xs)} |")
    return "\n".join(out) + "\n"


def of_game(cell: str, seats: dict[int, list[dict]], events: list[tuple]) -> list[dict]:
    """The detectors' own finds in one game."""
    out, player = [], {rows[0]["me"]: s for s, rows in seats.items() if rows}
    for s, rows in seats.items():
        for det in SEAT:
            out += [(s, rows, x) for x in det(rows)]
        out += [(s, rows, x) for x in top_card(rows, events)]
    for who, *x in wars(events):
        if who in player:
            rows = seats[player[who]]
            at = [max((r["i"] for r in rows if acts(r) and r["seq"] <= q), default=None) for q in x[3]]
            out.append((player[who], rows, (*x[:3], [i for i in at if i], *x[4:])))
    return [dict(cell=cell, seat=s, deck=rows[0]["me"], kind=x[0], what=x[1], card=x[2], rows=x[3], sure=x[4], note=x[5],
                 turn=rows[x[3][0] - 1]["turn"] if x[3] else None) for s, rows, x in out]


def beside(raw: list[dict], said: list[dict]) -> list[dict]:
    """The detectors' finds, and what quality.py says of other rows."""
    mine = {(x["cell"], x["seat"], x["kind"], r) for x in raw if x["kind"] in ("wasted_action", "wrong_target_or_mode") for r in x["rows"]}
    return raw + [x for x in said if not any((x["cell"], x["seat"], x["kind"], r) in mine for r in x["rows"])]


PLAYED = ("ia-", "rp-ia-")            # a round's interactive games; those of a round played again (train_round --replay-of)


def of_round(round_id: str, runs: Path, stats: Path | None = None) -> tuple[list[dict], str]:
    raw, seats, turns = [], {}, {}
    for d in sorted(p for k in PLAYED for p in runs.glob(f"{round_id}-{k}*/2*/") if p.is_dir()):
        cell = d.parent.name[len(round_id) + 1:]
        game = {int(f.stem[-1]): rows_of(f) for f in sorted((d / "decisions").glob("seat?.jsonl"))}
        seats |= {(cell, rows[0]["me"]): s for s, rows in game.items() if rows}
        turns |= {(cell, s): [r["turn"] for r in rows] for s, rows in game.items()}
        raw += of_game(cell, game, events_of(d))
    stats = stats or runs / round_id / "stats"
    source = "nothing else (the round has no stats)"
    if (stats / "quality.jsonl").exists():
        raw = beside(raw, from_quality(stats / "quality.jsonl"))
        source = "quality.jsonl"
    elif (stats / "summary.json").exists():
        raw += from_summary(json.loads((stats / "summary.json").read_text(encoding="utf-8")), seats)
        source = "summary.json"
    fill_turns(raw, turns)
    return raw, source


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--out", type=Path, help="folder for the two files (default: the round's folder)")
    ap.add_argument("--stats", type=Path, help="folder with quality.jsonl or summary.json (default: the round's stats)")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[a-z]{2}-r\w+|tr-v\d\w*", a.round):         # tr-v9: a round played again by a version under test
        ap.error("a training round is wanted, such as tr-r18; games with a person are never read")
    print(_low_priority())
    if not any(list(a.runs.glob(f"{a.round}-{k}*")) for k in PLAYED):
        print(f"no interactive games of {a.round} under {a.runs}")
        return 2
    led = failures.load()
    raw, source = of_round(a.round, a.runs, a.stats)
    found = merge(raw, led["failures"])
    build = ((led.get("rounds") or {}).get(a.round) or {}).get("ia") or manifest_build(a.runs / a.round / "manifest.json")
    out = a.out or a.runs / a.round
    out.mkdir(parents=True, exist_ok=True)
    (out / "incidents.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in found), encoding="utf-8", newline="\n")
    (out / "incidents.md").write_text(page(a.round, found, led["failures"], build, source), encoding="utf-8", newline="\n")
    print(f"{len(found)} incidents, {sum(not x['failure'] for x in found)} with no entry in the ledger, from {source}: {out / 'incidents.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
