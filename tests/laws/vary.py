"""Machine-made variations of a recorded case. A neutral change must not change the verdict; a telling change states the
verdict it brings with it. Recorded position, offered list and expectation are changed together, and a change that cannot keep
them consistent is not made.

Left out on purpose: a permutation of the colours (a card's own colours, its cost and what it searches for hang together in
the rules text, and the pilots know the cards by name), and an answer added to a hand we know (what follows from it is
judgement except where the case is about a shield)."""

from __future__ import annotations

import copy
import hashlib
import json
import random
import re
from collections.abc import Callable, Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any

from .adapter import Case, Reply
from .laws import LAWS, a_play_does_something, broken, no_search_for_another, not_into_what_punishes_it
from .position import Position, is_artifact, is_land, types
from .store import Witness, _shared, facts

ZONES = ("battlefield", "hand", "graveyard", "exile")
BOTH_MODES = {"payment-possible", "payment-without-waste", "lasting-before-one-shot", "a-play-does-something", "attack-for-a-gain",
              "one-object-by-id", "life-and-library-are-counted", "not-into-what-punishes", "undone-is-not-repeated", "prompts-follow-the-plan"}


def _rng(id: str) -> random.Random:
    return random.Random(int(hashlib.sha256(id.encode()).hexdigest()[:12], 16))


def _new(w: Witness, change: str, family: str = "", expect: dict[str, Any] | None = None, reason: str = "") -> Witness:
    c = Case(f"{w.id}~{change}", dict(w.case.seat), copy.deepcopy(w.case.row), copy.deepcopy(w.case.before))
    return Witness(c.id, family or w.family, w.deck, w.sure, copy.deepcopy(expect or w.expect), reason or w.reason, w.source, c, w.failures, change)


def _board(w: Witness) -> list[dict[str, Any]]:
    return w.case.row["observation"]["board"]


def _pos(w: Witness) -> Position:
    return Position(w.case.row, w.case.seat)


# ---- neutral -----------------------------------------------------------------------------------------------------
def rename_ids(w: Witness) -> Witness | None:
    """Every card gets another id. Ids up to p4 are the players'."""
    v = _new(w, "ids")
    text = json.dumps([v.case.row, v.case.before, v.expect], ensure_ascii=False)
    found = sorted({m for m in re.findall(r"\bp(\d+)\b", text) if int(m) > 4}, key=int)
    fresh = _rng(v.id).sample(range(5, 5 + 4 * len(found) + 50), len(found))
    into = {f"p{a}": f"p{b}" for a, b in zip(found, fresh, strict=True)}
    text = re.sub(r"\bp\d+\b", lambda m: into.get(m[0], m[0]), text)
    v.case.row, v.case.before, v.expect = json.loads(text)
    return v


def reorder(w: Witness) -> Witness | None:
    """Zones and offers in another order. Offers known by their place alone stay as they are."""
    v, r = _new(w, "order"), _rng(w.id + "order")
    for p in _board(v):
        for z in ZONES:
            r.shuffle(p.get(z) or [])
    offers = v.case.row["legal"].get("choices") or []
    if offers and all(o.get("id") is not None for o in offers):
        places = [o.get("index") for o in offers]
        r.shuffle(offers)
        for o, i in zip(offers, places, strict=True):
            if i is not None:
                o["index"] = i
    return v


def other_seats(w: Witness) -> Witness | None:
    """The players sit in another order, we at another number."""
    v = _new(w, "seats")
    b = _board(v)
    _rng(v.id).shuffle(b)
    n = (v.case.seat["seat"] + 1) % 4
    v.case.seat["seat"] = n
    for r in (v.case.row, *v.case.before):
        r["seat"] = n
    return v


def idle_land(w: Witness) -> Witness | None:
    """An opponent has one more basic land, tapped."""
    p = _pos(w)
    if any("opponent controls could produce" in t for c in p.field for t in c.get("rules") or []) or not p.others:
        return None
    v = _new(w, "idle")
    him = next(q for q in _board(v) if not q.get("is_you"))
    him.setdefault("battlefield", []).append({"id": "p9901", "name": "Plains", "tapped": True, "is_land": True, "rules": ["{T}: Add {W}."]})
    return v


def other_mode(w: Witness) -> Witness | None:
    """The same law with opponents that act, or without."""
    if w.family not in BOTH_MODES or "nobody" in w.reason:
        return None
    v = _new(w, "mode")
    v.case.seat["goldfish"] = not v.case.seat["goldfish"]
    return v


# ---- telling -----------------------------------------------------------------------------------------------------
def _drop_unpayable(v: Witness, before: Position) -> None:
    """Take from the offers what could be paid before the change and cannot now."""
    after = _pos(v)
    legal = v.case.row["legal"]
    gone = {c for c in (str(o.get("id")) for o in legal.get("choices") or [])
            if (cost := before.cost(c)) and before.payable(cost, before.sources, unsure=True) and not after.payable(cost, after.sources, unsure=True)}
    legal["choices"] = [o for o in legal.get("choices") or [] if str(o.get("id")) not in gone]


def _drop_mana_offers(v: Witness, ids: set[str]) -> None:
    legal = v.case.row["legal"]
    legal["choices"] = [o for o in legal.get("choices") or [] if not (str(o.get("id")) in ids and o.get("action") == "activate")]


def tap_a_source(w: Witness) -> Witness | None:
    """The source a payment would like best is tapped: no payment names it."""
    p = _pos(w)
    play = w.expect.get("if") or next(iter(w.expect.get("accept", ())), "")
    cost = p.cost(play) if play else None
    if not p.priority or cost is None:
        return None
    use = [s for s in p.sources if s.zone == "battlefield" and s.lasting and not s.creature]
    for s in use:
        if p.payable(cost, [x for x in p.sources if x is not s]):
            v = _new(w, "tapped", "board-as-it-is", {"never_pay": [s.id]}, f"{s.name} is tapped: it pays for nothing.")
            card = next(c for q in _board(v) for c in q.get("battlefield") or [] if c["id"] == s.id)
            card["tapped"] = True
            _drop_mana_offers(v, {s.id})
            _drop_unpayable(v, p)
            return v
    return None


def _add_to_opponent(v: Witness, name: str, **more: Any) -> None:
    him = next(q for q in _board(v) if not q.get("is_you"))
    him.setdefault("battlefield", []).append({"id": "p9902", "name": name, "tapped": False, "rules": list(facts()["rules"][name]), **more})


def free_spells_countered(w: Witness) -> Witness | None:
    """An opponent has Vexing Bauble: what costs nothing is not cast."""
    if not _pos(w).priority or "Vexing Bauble" not in facts()["texts"]:
        return None
    v = _new(w, "bauble", "not-into-what-punishes")
    _add_to_opponent(v, "Vexing Bauble")
    p = _pos(v)
    lost = [str(o["id"]) for o in p.offers if o.get("id") and not_into_what_punishes_it(p, Reply({"choice": str(o["id"])}), v.case)]
    v.expect, v.reason = {"forbid": lost}, "An opponent's permanent counters each spell for which no mana was spent."
    return v if lost else None


def searches_taken(w: Witness) -> Witness | None:
    """An opponent has Opposition Agent: we do not search."""
    if not _pos(w).priority:
        return None
    v = _new(w, "agent", "not-into-what-punishes")
    _add_to_opponent(v, "Opposition Agent", power="3", toughness="2", summoning_sick=True)
    p = _pos(v)
    lost = [str(o["id"]) for o in p.offers if o.get("id") and no_search_for_another(p, Reply({"choice": str(o["id"])}), v.case)]
    v.expect, v.reason = {"forbid": lost}, "An opponent controls our searches: what we find is exiled for them."
    return v if lost else None


def artifacts_shut(w: Witness) -> Witness | None:
    """An opponent has Collector Ouphe: no artifact pays."""
    p = _pos(w)
    play = w.expect.get("if") or next(iter(w.expect.get("accept", ())), "")
    cost = p.cost(play) if play else None
    shut = [s for s in p.sources if s.zone == "battlefield" and any(c["id"] == s.id and is_artifact(c) for c in p.field)]
    if not p.priority or cost is None or not shut or p.pool or not p.payable(cost, [s for s in p.sources if s not in shut]):
        return None
    v = _new(w, "ouphe", "locks-and-taxes-are-read", {"never_pay": [s.id for s in shut]}, "Abilities of artifacts cannot be activated: no artifact pays.")
    _add_to_opponent(v, "Collector Ouphe", power="2", toughness="2", summoning_sick=False)
    _drop_mana_offers(v, {c["id"] for c in p.field if is_artifact(c)})
    _drop_unpayable(v, p)
    return v


def no_card_to_pay_with(w: Witness) -> Witness | None:
    """The hand loses the lands, or the coloured cards, that a Mox asks for."""
    p = _pos(w)
    for o in p.offers if p.priority else ():
        c = next((c for c in p.hand if c["id"] == str(o.get("id"))), None)
        text = " ".join((c or {}).get("rules") or [])
        if o.get("action") != "cast" or not ("discard a land card instead" in text or "exile a nonartifact, nonland card from your hand" in text):
            continue
        fits = is_land if "discard a land" in text else (lambda x: not is_land(x) and "A" not in types(x["name"]))
        gone = {x["id"] for x in p.hand if fits(x) and x["id"] != c["id"]}
        if not all(types(x["name"]) for x in p.hand):
            return None
        v = _new(w, "bare", "a-play-does-something", {"forbid": [c["id"]]}, f"{c['name']} finds no card in hand to be paid with.")
        me = next(q for q in _board(v) if q.get("is_you"))
        me["hand"] = [x for x in me["hand"] if x["id"] not in gone]
        me["hand_size"] = len(me["hand"])
        legal = v.case.row["legal"]
        legal["choices"] = [x for x in legal["choices"] if str(x.get("id")) not in gone]
        return v if a_play_does_something(_pos(v), Reply({"choice": c["id"]}), v.case) else None
    return None


def one_life(w: Witness) -> Witness | None:
    """At one life no source that hurts us pays."""
    p = _pos(w)
    play = w.expect.get("if") or next(iter(w.expect.get("accept", ())), "")
    cost = p.cost(play) if play else None
    hurt = [s for s in p.sources if s.zone == "battlefield" and all(a.life for a in s.abilities)]
    if not p.priority or cost is None or not hurt or not p.payable(cost, [s for s in p.sources if s not in hurt]):
        return None
    v = _new(w, "one-life", "life-and-library-are-counted", {"never_pay": [s.id for s in hurt]}, "At 1 life a source that costs life kills us.")
    next(q for q in _board(v) if q.get("is_you"))["life"] = 1
    _drop_unpayable(v, p)
    return v


def empty_library(w: Witness) -> Witness | None:
    """Nothing is left to draw."""
    if w.case.row["decision_type"] != "GAME_ASK" or not _pos(w).message.startswith("Draw a card") or w.expect.get("accept") != ["yes"]:
        return None
    v = _new(w, "empty", "life-and-library-are-counted", {"accept": ["no"]}, "The library is empty: a draw loses the game.")
    next(q for q in _board(v) if q.get("is_you"))["library_size"] = 0
    return v


# ---- deeper: the same need in another shape -----------------------------------------------------------------------
def moved(w: Witness) -> Witness | None:
    """Other ids, another order, another seat and one more idle land, all at once: still the same decision."""
    v = w
    for change in (rename_ids, reorder, other_seats, idle_land):
        v = change(v) or v
    return None if v is w else _named(v, f"{w.id}~moved", "moved")


def _named(v: Witness, id: str, change: str) -> Witness:
    v.id = v.case.id = id
    v.change = change
    return v


@lru_cache(maxsize=1)
def _kinds() -> dict[str, list[list[str]]]:
    return json.loads((Path(__file__).parent / "kinds.json").read_text(encoding="utf-8"))


def _breaks(w: Witness, choice: str) -> set[str]:
    return {f for f, _ in broken(_pos(w), Reply({"choice": choice}), w.case)}


def _become(v: Witness, old: dict[str, Any], name: str) -> None:
    """This card of ours is another one, on the board and among the offers."""
    rules, cost = facts()["rules"][name], facts()["costs"][name]
    for c in (c for z in ZONES for q in _board(v) for c in q.get(z) or [] if c["id"] == old["id"]):
        c.update(name=name, rules=list(rules), **({"mana_cost": cost} if "mana_cost" in c else {}))
    for o in v.case.row["legal"].get("choices") or []:
        if str(o.get("id")) == old["id"]:
            o["name"] = name
            if "mana_cost" in o:
                o["mana_cost"] = cost
            if "playable_abilities" in o:
                o["playable_abilities"] = [t.replace("{this}", name) for t in rules if ":" in t]


def twin(w: Witness) -> Witness | None:
    """The card it is about is another of the same kind. Where the kind is only alike, the law itself must say the same of it."""
    ids = [i for k in ("forbid", "accept", "better", "worse", "if") for i in ([w.expect[k]] if isinstance(w.expect.get(k), str) else w.expect.get(k) or ())]
    p = _pos(w)
    here = [c for i in ids for z in ("hand", "battlefield") for c in p.me.get(z) or [] if c["id"] == i]
    if not p.priority or any(s.get("name") == c["name"] for c in here for s in p.stack) or w.case.before:
        return None
    seen = {c["name"] for z in ZONES for q in p.observation["board"] for c in q.get(z) or []}
    for sort in ("same", "alike"):
        for c in here:
            others = [n for g in _kinds()[sort] if c["name"] in g for n in g if n not in seen and (sort == "same" or "C" not in types(n))]
            _rng(w.id + sort).shuffle(others)
            for n in others:
                cost = facts()["costs"][n]
                if c.get("mana_cost") and not (p.payable(cost, p.sources) or cost == c["mana_cost"]) or "if" in w.expect and cost != c.get("mana_cost"):
                    continue
                v = _new(w, "twin", reason=w.reason.replace(c["name"], n))
                _become(v, c, n)
                proved = "forbid" in w.expect and w.family in _breaks(w, c["id"]) and w.family in _breaks(v, c["id"])
                if sort == "same" or proved:
                    return v
    if any(k in w.expect for k in ("if", "never_pay", "amount")):
        return None
    beside = [c for z in ("battlefield", "hand") for c in p.me.get(z) or [] if c not in here]              # else a card beside it
    can = lambda q: {c["id"] for c in q.hand if c.get("mana_cost") and q.payable(c["mana_cost"], q.sources)}              # noqa: E731
    for c in beside:
        for n in (n for g in _kinds()["same"] if c["name"] in g for n in g if n not in seen):
            v = _new(w, "twin")
            _become(v, c, n)
            if can(_pos(v)) == can(p):
                return v
    return None


def other_deck(w: Witness) -> Witness | None:
    """Another of the six decks is in the same situation: a law holds for all of them."""
    p, was = _pos(w), [x.strip() for x in w.case.seat["commander"].split(" + ")]
    held = {c["name"] for z in ZONES for c in p.me.get(z) or []} | {s.get("name") for s in p.stack}
    if w.family not in LAWS or set(was) & held or any("color identity" in t for c in p.field for t in c.get("rules") or []) or any(x in w.reason for x in was):
        return None
    decks = {s["commander"]: s for s in reversed(list(_shared()[2].values())) if not set(x.strip() for x in s["commander"].split(" + ")) & (held | set(was))}
    if not decks:
        return None
    seat = decks[_rng(w.id + "deck").choice(sorted(decks))]
    v = _new(w, "deck")
    v.case.seat.update({k: seat[k] for k in ("commander", "decklist", "identity")})
    me = next(q for q in _board(v) if q.get("is_you"))
    if me.get("commanders"):
        me["commanders"] = [x.strip() for x in seat["commander"].split(" + ")]
    legal = v.case.row["legal"]
    legal["choices"] = [o for o in legal.get("choices") or [] if o.get("name") not in was]
    offered = {str(o.get(k)) for o in legal["choices"] for k in ("id", "index")} | {"yes", "no"}
    named = {i for k in ("accept", "forbid", "better", "worse") for i in v.expect.get(k, ())}
    return v if named <= offered else None


Change = Callable[[Witness], "Witness | None"]
NEUTRAL: tuple[Change, ...] = (moved, other_mode)
TELLING: tuple[Change, ...] = (tap_a_source, free_spells_countered, searches_taken, artifacts_shut, no_card_to_pay_with, one_life, empty_library)


def variations(w: Witness) -> Iterator[Witness]:
    """What is neutral, the same need in another shape, and each telling change on top of such a shape: two changes at once.
    A telling change alone never made a pilot fail that was right before, so it is not asked alone."""
    shapes = [v for v in (other_deck(w), twin(w)) if v is not None]
    yield from (v for v in (*(change(w) for change in NEUTRAL), *shapes) if v is not None)
    base = shapes[-1] if shapes else moved(w)
    for change in TELLING if base is not None else ():
        v = change(base)
        if v is not None:
            yield _named(v, f"{w.id}~{base.change}+{v.change}", f"{base.change}+{v.change}")
