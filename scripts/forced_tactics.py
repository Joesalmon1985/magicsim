"""Forced tactics (brief v10, section 7; design: docs/cedh/training/TACTICS.md, "Forced tests"): a pilot is told what to do in a position, not whether
to. It does it, or says that it cannot be done and why. Offline, no engine.

    .venv\\Scripts\\python.exe scripts\\forced_tactics.py                         # every case of Blue Farm
    .venv\\Scripts\\python.exe scripts\\forced_tactics.py --only bf-m --steps      # some of them, with the steps found
    .venv\\Scripts\\python.exe scripts\\forced_tactics.py --toml OUT               # the possible wins as positions for line_bench --dir OUT

A case (data/training/forced-<deck>.toml) is a position in line_bench's words and one goal:
    win = ["oracle_consultation"]   a win by one of these lines        make = "{3}{B}{B}"   this much mana at once        cast = "Ad Nauseam"   this spell
``expect``: can | cannot; ``why`` for cannot: mana, colour, lock, exiled or missing. Every case goes through
  pilot    (wins) the deck's whole pilot is asked at that priority: does its search see the win, and does its play begin it?
  forced   the pilot's own actions and rules (bf_model.actions, bf_model.apply), searched for this goal alone, whatever it is worth
  referee  the steps found, checked by rules of this file: the zone each card is in, every way to pay, timing, locks, the library's count at the end.
It shares no code with the pilot's model and reads the card catalogue. "-": the steps hold something it has no rule for.
Results: pass | said it cannot (as expected, for the right reason) | FAIL. ``known`` in a case names a failure found and not mended yet; the exit code is 1
only for a failure that is new."""
from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from agent_replay import request_from_row  # noqa: E402
from scenario_rows import _catalogue, _player, _said, new_card  # noqa: E402
from train_round import DECKS as DECK_LISTS  # noqa: E402

SEATS = {"BlueFarm": "Kraum, Ludevic's Opus + Tymna the Weaver", "Kinnan": "Kinnan, Bonder Prodigy",
         "Sisay": "Sisay, Weatherlight Captain", "RogThras": "Rograkh, Son of Rohgahh + Thrasios, Triton Hero"}
DECKS = {"bluefarm": "BlueFarm", "rogsi": "RogSi"}        # the sets of cases, and whose they are
COMMANDERS = SEATS | {"RogSi": "Rograkh, Son of Rohgahh + Silas Renn, Seeker Adept"}
ZONES = ("battlefield", "graveyard", "exile", "hand")
PIECES = ("Thassa's Oracle", "Demonic Consultation", "Tainted Pact", "Underworld Breach", "Lion's Eye Diamond", "Brain Freeze", "Grinding Station")
NODES = 6000                    # of one forced search; a "cannot" that ran out of them is no proof
ANY = "WUBRG"


def load(deck: str = "bluefarm") -> list[dict]:
    cases = tomllib.loads((ROOT / "data" / "training" / f"forced-{deck}.toml").read_text(encoding="utf-8"))["case"]
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "case ids must be unique"
    for c in cases:
        c["seat"] = DECKS[deck]
        assert sum(k in c for k in ("win", "make", "cast")) == 1 and c["expect"] in ("can", "cannot"), c["id"]
        assert c["expect"] == "can" or c.get("why") in ("mana", "colour", "lock", "exiled", "missing"), c["id"]
    return cases


def seats(seat: str) -> dict[str, str]:
    """The four at the table: the usual pod, or the pilot in Blue Farm's place."""
    return SEATS if seat in SEATS else {seat: COMMANDERS[seat]} | {n: c for n, c in SEATS.items() if n != "BlueFarm"}


# --- the position, as the pilot sees it -----------------------------------------------------------------------------------------------------------

def row(position: dict[str, dict], seat: str = "BlueFarm", turn: int = 5) -> dict:
    """The priority prompt of our main phase in this position: turn five, nothing on the stack, the land drop open."""
    n, board = 0, []
    for name, commander in seats(seat).items():
        p, me = position.get(name) or {}, name == seat
        out: dict[str, Any] = {"name": name, "is_you": me, "is_active": me, "life": p.get("life", 40), "commanders": commander.split(" + ")}
        for zone in ZONES:
            cards = []
            for card in p.get(zone) or []:
                n += 1
                cards.append(new_card(card, f"p{n}", zone == "battlefield"))
            out[zone] = cards
        left = list(p.get("tapped") or [])
        for c in out["battlefield"]:
            if c["name"] in left:
                left.remove(c["name"])
                c["tapped"] = True
        assert not left, f"tapped, and not on the battlefield: {left}"
        if not me:
            assert not out.pop("hand"), "the hand of an opponent is hidden"
        out["hand_size"] = len(out["hand"]) if me else 5
        out["library_size"] = p.get("library_size", 100 - len(out["commanders"]) - sum(len(out.get(z) or []) for z in ZONES))
        board.append(out)
    mine = next(p for p in board if p["is_you"])
    choices = []
    for c in mine["hand"]:
        land = "Land" in _catalogue().get(c["name"])["types"]
        choices.append({"name": c["name"], "id": c["id"], "index": len(choices), "action": "land" if land else "cast"}
                       | ({"mana_cost": c["mana_cost"]} if c.get("mana_cost") else {}))
    lands = sum("Land" in _catalogue().get(c["name"])["types"] and not c["tapped"] for c in mine["battlefield"])
    for name in mine["commanders"]:
        if int(_catalogue().get(name)["mana_value"]) <= lands:                  # as the engine lists one that can be cast
            choices.append({"name": name, "id": f"p{n + 1 + len(choices)}", "index": len(choices), "action": "activate", "playable_abilities": [f"Cast {name}"]})
    return {"game_id": "forced", "decision_id": "forced:1", "game_seq": 1, "seat": list(seats(seat)).index(seat), "player": seat, "turn": turn,
            "step": "PRECOMBAT_MAIN", "active_player": seat, "context": f"T{turn} Precombat Main/Precombat Main ({seat}) YOUR_MAIN",
            "decision_type": "GAME_SELECT", "message": "Play spells and abilities",
            "observation": {"untapped_lands": lands, "land_drops_used": 0, "board": board},
            "legal": {"response_type": "select", "choices": choices, "respond_with": "choice=pN to play, or choice=no to pass"}}


def ask(position: dict[str, dict], seat: str = "BlueFarm", mode: str = "gf") -> tuple[Any, dict, Any]:
    """(what the pilot's search sees: planner.SearchResult, its play in the game's words, the state it read)."""
    doc = {"seat": list(seats(seat)).index(seat), "seats": [{"name": n, "commander": c} for n, c in seats(seat).items()]}
    pilot, r = _player(doc, mode), row(position, seat)
    req = request_from_row(r)
    pilot.on_prompt(req)
    said = _said(r, pilot.decide(req).params)
    return pilot.csi_last.base.win_now, said, pilot.csi_last.state


# --- one goal, searched with the pilot's own actions ------------------------------------------------------------------------------------------------

@dataclass
class Found:
    acts: tuple = ()
    done: bool = False
    nodes: int = 0
    cut: bool = False               # the nodes ran out: finding nothing proves nothing
    line: str = ""


def reached(case: dict, act: Any, s: Any) -> bool:
    from commander_lab.agents.csi.model import parse, pay
    if "win" in case:
        return s.won in case["win"]
    if "make" in case:
        return pay(s, parse(case["make"])) is not None
    return act is not None and act.kind in ("cast", "escape", "flashback") and act.card == case["cast"]


def forced(case: dict, start: Any, nodes: int = NODES, depth: int = 7) -> Found:
    """The shortest way to the goal, each depth in turn; a win by another line is no answer, and the way goes on past nothing that has won."""
    from commander_lab.agents.csi import bf_model as M
    cat, out = _catalogue(), Found()
    if reached(case, None, start):
        return Found(done=True)
    wide: list[tuple[Any, tuple]] = [(start, ())]
    seen = {_key(start)}
    for _ in range(depth):
        deeper: list[tuple[Any, tuple]] = []
        for s, acts in wide:
            for a in M.actions(s, cat, None):
                if "win" not in case and a.kind not in ("land", "fetch", "guide", "crack") and not _makes(a.card, case):
                    continue
                if out.nodes >= nodes:
                    out.cut = True
                    return out
                out.nodes += 1
                nxt = M.apply(s, a, cat)
                if nxt is None:
                    continue
                if reached(case, a, nxt):
                    out.acts, out.done, out.line = (*acts, a), True, nxt.won
                    return out
                if not nxt.won and (k := _key(nxt)) not in seen:
                    seen.add(k)
                    deeper.append((nxt, (*acts, a)))
        wide = deeper
    out.cut = bool(wide)
    return out


def _key(s: Any) -> Any:
    return replace(s, trail=())


def _makes(card: str, case: dict) -> bool:
    """For a mana goal only what makes mana, and the spell asked for, is played."""
    return card == case.get("cast") or any("Add " in r or "gain \"Sacrifice" in r for r in _catalogue().get(card)["rules"])


# --- why not ----------------------------------------------------------------------------------------------------------------------------------------

def why_not(case: dict, s: Any, seat: str = "BlueFarm") -> tuple[str, str]:
    """(the kind, the reason in words): the first single thing with which the goal is reached. ("", ...) where no single thing is enough."""
    from commander_lab.agents.csi.model import Src

    def ok(x: Any) -> bool:
        return forced(case, x, NODES // 3).done
    pos = case["position"]
    theirs = [c for n, p in pos.items() if n != seat for c in p.get("battlefield") or []]
    for lock in theirs:
        less = {n: p if n == seat else dict(p, battlefield=[c for c in p.get("battlefield") or [] if c != lock]) for n, p in pos.items()}
        if ok(ask(less, seat)[2]):
            return "lock", f"{lock} stops it"
    if "win" not in case and ok(replace(s, sources=tuple(replace(x, colours=ANY) for x in s.sources))):
        return "colour", "the mana is there, not in these colours"
    for n in (1, 2, 3):
        if ok(replace(s, sources=s.sources + tuple(Src(f"more mana {i}", ANY, one_shot=True) for i in range(n)))):
            return "mana", f"{n} mana short"
    for zone, kind in ((s.exile, "exiled"), (s.library, "missing")):
        for card in PIECES if "win" in case else [c for c in (case.get("cast"),) if c]:
            if card in zone and ok(replace(s, hand=(*s.hand, card), exile=s.exile - {card}, library=s.library - {card})):
                return kind, f"{card} is {'exiled' if kind == 'exiled' else 'not at hand, and nothing finds it'}"
    return "", "no single thing is enough"


# --- the referee ------------------------------------------------------------------------------------------------------------------------------------

class Illegal(Exception):
    """A step the rules do not allow, or an end that is no win."""


class NoRule(Exception):
    """This file does not know what the step does."""


@dataclass
class Table:
    hand: list[str]
    bf: list[str]
    gy: list[str]
    exile: list[str]
    library: int
    lib_cards: set[str]
    theirs: set[str]
    ways: set[tuple[str, ...]] = field(default_factory=set)      # every way the mana may lie after the payments so far: colours of each unit left
    casts: int = 0
    noncreature: int = 0
    trigger: bool = False                                        # Thassa's Oracle has entered, and her trigger waits
    land: bool = True
    breach: bool = False
    won: bool = False


def _types(card: str) -> list[str]:
    return _catalogue().get(card)["types"]


def _cost(cost: str) -> tuple[list[str], int]:
    pips, generic = [], 0
    for sym in re.findall(r"\{([^}]+)\}", cost or ""):
        if sym.isdigit():
            generic += int(sym)
        elif sym in ANY + "C":
            pips.append(sym)
        else:
            raise NoRule(f"a cost of {{{sym}}}")
    return pips, generic


def units(card: str, t: Table, imprint: str = "") -> list[str]:
    """The units one tap (or the sacrifice) of a permanent makes, from its own words; each as the colours it may be."""
    if "Artifact" in _types(card) and "Collector Ouphe" in t.theirs or card == "Lion's Eye Diamond":
        return []
    if card == "Mox Opal" and sum("Artifact" in _types(c) for c in t.bf) < 3:
        return []
    single, best = "", []
    for r in _catalogue().get(card)["rules"]:
        if not (m := re.search(r"\{T\}[^:]*: Add (.*)", r)) or r.startswith("{U}"):
            continue
        what = m[1]
        if "exiled card's colors" in what:
            single += "".join(_colours(imprint)) if imprint else ""
        elif "Spend this mana only" in what or "a land an opponent controls" in what:
            continue                                  # counted for nothing: the narrow reading
        elif "commander's color identity" in what:
            single += "WUBR"
        elif "one mana of any color" in what:
            single += ANY
        else:
            made = re.findall(r"\{([WUBRGC])\}", what.split(".")[0])
            if len(made) == 1:
                single += made[0]
            elif len(made) > len(best):
                best = made
    return best or (["".join(sorted(set(single)))] if single else [])


def _colours(card: str) -> set[str]:
    return set(re.findall(r"[WUBRG]", _catalogue().get(card).get("mana_cost") or ""))


def _add(t: Table, new: list[str]) -> None:
    t.ways = {tuple(sorted((*w, *new))) for w in t.ways}


def _pay(t: Table, cost: str, what: str) -> None:
    pips, generic = _cost(cost)
    ways = t.ways
    for p in pips + ["any"] * generic:
        ways = {w[:i] + w[i + 1:] for w in ways for i, u in enumerate(w) if p == "any" or p in u}
        if not ways:
            raise Illegal(f"{cost} for {what} cannot be paid")
    t.ways = ways


def _table(position: dict, state: Any, seat: str) -> Table:
    p = position[seat]
    t = Table(list(p.get("hand") or []), list(p.get("battlefield") or []), list(p.get("graveyard") or []), list(p.get("exile") or []),
              state.library_size, set(), {c for n, q in position.items() if n != seat for c in q.get("battlefield") or []})
    deck = {re.sub(r"^\d+ ", "", x).split(" (")[0].strip() for x in (ROOT / DECK_LISTS[seat]).read_text(encoding="utf-8").splitlines()
            if x[:1].isdigit()}
    t.lib_cards = deck - {c for z in (t.hand, t.bf, t.gy, t.exile) for c in z} - set(COMMANDERS[seat].split(" + "))
    t.breach = "Underworld Breach" in t.bf
    tapped = list(p.get("tapped") or [])
    t.ways = {()}
    for c in t.bf:
        if c in tapped:
            tapped.remove(c)
        else:
            _add(t, units(c, t))
    for c in t.hand:
        _add(t, from_hand(c))
    return t


def from_hand(card: str) -> list[str]:
    """What a card pays from the hand by being exiled (Simian Spirit Guide): marked "h", for it is there only while the card is."""
    m = re.search(r"Exile \{this\} from your hand: Add \{([WUBRG])\}", " ".join(_catalogue().get(card)["rules"]))
    return [m[1] + "h"] if m else []


def _leaves(t: Table, card: str) -> None:
    """The card leaves the hand by another way: the mana it would have paid from there is gone, and was not spent."""
    t.hand.remove(card)
    for u in from_hand(card):
        t.ways = {w[:i] + w[i + 1:] for w in t.ways if u in w for i in [w.index(u)]}
        if not t.ways:
            raise Illegal(f"{card} has paid from the hand already")


def _begin(t: Table, card: str, from_zone: list[str], cost: str) -> None:
    """The spell is cast: zone, locks, timing, cost."""
    if card not in from_zone:
        raise Illegal(f"{card} is not where it is cast from")
    creature, instant = "Creature" in _types(card), "Instant" in _types(card) or "Flash" in _catalogue().get(card)["rules"]
    if t.trigger and (not instant or "Teferi, Time Raveler" in t.theirs):
        raise Illegal(f"{card} is cast while Thassa's Oracle's trigger is on the stack")
    if not creature:
        t.noncreature += 1
        if "Deafening Silence" in t.theirs and t.noncreature > 1:
            raise Illegal(f"{card} is a second noncreature spell under Deafening Silence")
        lands = sum("Land" in _types(c) for c in t.bf)
        if "Lavinia, Azorius Renegade" in t.theirs and int(_catalogue().get(card)["mana_value"]) > lands:
            raise Illegal(f"{card} costs more than our lands count under Lavinia")
    free = not any(_cost(cost)[0]) and not _cost(cost)[1]
    if free and {"Lavinia, Azorius Renegade", "Vexing Bauble"} & t.theirs:
        raise Illegal(f"{card} is countered: no mana was spent on it")
    _pay(t, cost, card)
    from_zone.remove(card)
    t.casts += 1


def _enters(t: Table, card: str, a: Any) -> None:
    t.bf.append(card)
    if card == "Thassa's Oracle":
        t.trigger = True
    elif card == "Underworld Breach":
        t.breach = True
    elif card == "Mox Diamond":
        if a.target not in t.hand or "Land" not in _types(a.target):
            raise Illegal("Mox Diamond discards a land")
        t.hand.remove(a.target)
        t.gy.append(a.target)
    elif card == "Chrome Mox" and a.target:
        if a.target not in t.hand or {"Land", "Artifact"} & set(_types(a.target)):
            raise Illegal(f"{a.target} cannot be imprinted")
        _leaves(t, a.target)
        t.exile.append(a.target)
    opal = "Mox Opal" in t.bf and card != "Mox Opal" and "Artifact" in _types(card) and sum("Artifact" in _types(c) for c in t.bf) == 3
    _add(t, units(card, t, a.target if card == "Chrome Mox" else "") + (units("Mox Opal", t) if opal else []))


def _resolves(t: Table, a: Any, last: bool) -> None:
    card, rules = a.card, " ".join(_catalogue().get(a.card)["rules"])
    if {"Artifact", "Creature", "Enchantment", "Planeswalker"} & set(_types(card)):
        return _enters(t, card, a)
    seven = len(t.gy) >= 7
    t.gy.append(card)
    if card in ("Demonic Consultation", "Tainted Pact"):
        if a.target:
            raise NoRule(f"{card} as a search")
        t.library, t.lib_cards = 0, set()              # a name that is not there; a deck of single cards
    elif card == "Culling the Weak":
        body = next((c for c in t.bf if "Creature" in _types(c)), None)
        if body is None:
            raise Illegal("Culling the Weak has no creature to sacrifice")
        t.bf.remove(body)
        t.gy.append(body)
        _add(t, list("BBBB"))
    elif card == "Rain of Filth":
        _add(t, ["B" for c in t.bf if "Land" in _types(c)])
    elif m := re.search(r"Add ((?:\{[WUBRGC]\})+)", rules):
        made = re.findall(r"\{(.)\}", m[1])
        more = re.search(r"Add ((?:\{[WUBRGC]\})+) instead if seven or more", rules)
        _add(t, re.findall(r"\{(.)\}", more[1]) if more and seven else made)
    elif card in ("Demonic Tutor", "Gamble", "Vampiric Tutor", "Imperial Seal"):
        if card != "Demonic Tutor":
            raise NoRule(f"{card}: a random discard, or a card on top")
        if a.target not in t.lib_cards:
            raise Illegal(f"{a.target} is not in the library")
        if "Opposition Agent" in t.theirs:
            raise Illegal(f"{a.target} is found for the player of Opposition Agent")
        t.lib_cards.remove(a.target)
        t.library -= 1
        t.hand.append(a.target)
    elif card == "Sevinne's Reclamation":
        if a.target not in t.gy or int(_catalogue().get(a.target)["mana_value"]) > 3:
            raise Illegal(f"Sevinne's Reclamation does not return {a.target}")
        t.gy.remove(a.target)
        _enters(t, a.target, a)
    elif card == "Flash Photography" and "Thassa's Oracle" in t.bf:
        _enters(t, "Thassa's Oracle", a)
    elif not last:
        raise NoRule(card)


def _breach_loop(t: Table) -> None:
    """Lion's Eye Diamond and Brain Freeze escaped in turn: {U}{U}{U} a time, {1}{U} of it for the Freeze, three cards milled for each spell cast this
    turn; six other cards of the graveyard a time; then Thassa's Oracle for {U}{U}, escaped with three more."""
    led, freeze, oracle = "Lion's Eye Diamond", "Brain Freeze", "Thassa's Oracle"
    here = set(t.hand) | set(t.gy) | set(t.bf)
    if not t.breach or not {led, freeze} <= here or {"Collector Ouphe", "Deafening Silence", "Teferi, Time Raveler", "Lavinia, Azorius Renegade",
                                                      "Vexing Bauble"} & t.theirs:
        raise Illegal("the Breach loop does not run")
    if oracle not in here | t.lib_cards:
        raise Illegal("no Thassa's Oracle to end the loop with")
    keeps = {led, freeze, oracle}
    fuel, ready, blue = sum(c not in keeps for c in t.gy), led in t.bf, 0
    t.casts += led in t.hand
    ready |= led in t.hand
    held = sum(c not in keeps for c in t.hand)

    def freezes() -> None:
        nonlocal fuel
        t.casts += 1
        milled = min(t.library, 3 * t.casts)
        t.library -= milled
        fuel += milled - (oracle in t.lib_cards)
        t.lib_cards.discard(oracle)
    if freeze in t.hand and fuel + held < 3:
        _pay(t, "{1}{U}", "a first Brain Freeze from the hand")
        freezes()
    while t.library > 0:
        fuel -= 0 if ready else 3
        t.casts += not ready
        fuel, held, ready = fuel + held - 3, 0, False
        if fuel < 0:
            raise Illegal("the Breach loop runs out of cards to exile")
        blue += 1
        freezes()
    if fuel < (3 if blue >= 2 else 6):
        raise Illegal("the library is empty, and Thassa's Oracle cannot escape")
    t.won = True


def _station_loop(t: Table) -> None:
    """Grinding Station sacrifices Lotus Petal, which escapes for three of the cards milled and untaps it, until the library is empty; Thassa's Oracle from the hand."""
    petal = "Lotus Petal"
    if not t.breach or "Grinding Station" not in t.bf or petal not in t.bf + t.hand or "Thassa's Oracle" not in t.hand:
        raise NoRule("a Station loop on another card, or without Thassa's Oracle in hand")
    if t.theirs & {"Collector Ouphe", "Deafening Silence", "Lavinia, Azorius Renegade", "Vexing Bauble"}:
        raise Illegal("the Station loop does not run")
    fuel = len(t.gy)
    while t.library > 0:
        milled = min(3, t.library)
        t.library -= milled
        fuel += milled - 3
        if fuel < 0:
            raise Illegal("the Station loop runs out of cards to exile")
    if petal in t.hand:
        _add(t, [ANY])                                 # one Petal is there at the end; on the battlefield it is counted already
    _pay(t, "{U}{U}", "Thassa's Oracle")
    t.won = True


def referee(case: dict, state: Any, found: Found, seat: str = "BlueFarm") -> str:
    """"" where the steps hold; else what is wrong. Raises NoRule where this file cannot say."""
    t = _table(case["position"], state, seat)
    try:
        for i, a in enumerate(found.acts):
            last = i == len(found.acts) - 1
            if a.kind == "land":
                if a.card not in t.hand or not t.land:
                    raise Illegal(f"{a.card} cannot be played")
                t.land = False
                t.hand.remove(a.card)
                if a.target:
                    basics = re.findall(r"Plains|Island|Swamp|Mountain|Forest", " ".join(_catalogue().get(a.card)["rules"]))
                    if a.target not in t.lib_cards or not set(basics) & set(_catalogue().get(a.target).get("subtypes") or basics):
                        raise Illegal(f"{a.card} does not find {a.target}")
                    t.lib_cards.remove(a.target)
                    t.library -= 1
                    t.gy.append(a.card)
                t.bf.append(a.target or a.card)
                # (City of Traitors goes with the next land; tapped in reply, its mana floats through the phase, so the units stay)
                _add(t, units(a.target or a.card, t))
            elif a.kind == "guide":
                if a.card not in t.hand:
                    raise Illegal(f"{a.card} is not in hand")
                _leaves(t, a.card)
                t.exile.append(a.card)
                _add(t, ["R"])
            elif a.kind == "commander":
                command = [c for c in COMMANDERS[seat].split(" + ") if c not in t.bf]
                _begin(t, a.card, command, _catalogue().get(a.card).get("mana_cost") or "")
                _enters(t, a.card, a)
            elif a.kind == "crack":
                if "Lion's Eye Diamond" not in t.bf or "Collector Ouphe" in t.theirs:
                    raise Illegal("no Lion's Eye Diamond to crack")
                t.bf.remove("Lion's Eye Diamond")
                t.gy.append("Lion's Eye Diamond")
                for c in list(t.hand):
                    if from_hand(c) and not any(from_hand(c)[0] in w for w in t.ways):
                        t.hand.remove(c)                    # it has paid already, and is in exile
                        t.exile.append(c)
                    else:
                        _leaves(t, c)
                        t.gy.append(c)
                _add(t, [a.target or "U"] * 3)              # (the model cracks for blue where it names no colour)
            elif a.kind == "cast" and not (a.extra and a.target != "pile"):
                _begin(t, a.card, t.hand, _catalogue().get(a.card).get("mana_cost") or "")
                _resolves(t, a, last)
            elif a.kind == "escape":
                if not t.breach:
                    raise Illegal("nothing escapes without Underworld Breach")
                _begin(t, a.card, t.gy, _catalogue().get(a.card).get("mana_cost") or "")
                spare = [c for c in t.gy if c not in PIECES] + [c for c in t.gy if c in PIECES]
                if len(spare) < 3:
                    raise Illegal(f"{a.card} has no three cards to exile")
                for c in spare[:3]:
                    t.gy.remove(c)
                    t.exile.append(c)
                _resolves(t, a, last)
            elif a.kind == "flashback":
                cost = re.search(r"Flashback ((?:\{[^}]+\})+)", " ".join(_catalogue().get(a.card)["rules"]))
                if not cost:
                    raise Illegal(f"{a.card} has no flashback")
                _begin(t, a.card, t.gy, cost[1])
                _resolves(t, a, last)
                t.gy.remove(a.card)
                t.exile.append(a.card)
            else:
                raise NoRule(f"{a.kind} {a.card}")
        if "make" in case:
            _pay(t, case["make"], "the goal")
        if "win" in case:
            if found.line in ("breach_led_brainfreeze",):
                _breach_loop(t)
            elif found.line == "breach_grinding_station":
                _station_loop(t)
            elif t.trigger:
                blue = sum((_catalogue().get(c).get("mana_cost") or "").count("{U}") for c in t.bf)
                t.won = blue >= t.library
            if not t.won:
                raise Illegal("at the end nothing has won")
    except Illegal as e:
        return str(e)
    return ""


# --- a case -----------------------------------------------------------------------------------------------------------------------------------------

def run(case: dict) -> dict:
    """{id, result, said, steps, pilot, forced, referee}."""
    seat = case["seat"]
    seen, play, state = ask(case["position"], seat)
    out = {"id": case["id"], "tactic": case["tactic"], "kind": case["kind"], "expect": case["expect"], "known": case.get("known", ""),
           "pilot": "", "referee": ""}
    own = "win" in case and seen.won in case["win"]
    f = Found(tuple(seen.acts), True, seen.nodes, False, seen.won) if own else forced(case, state)
    out["steps"], out["forced"] = [a.label() for a in f.acts], "yes" if f.done else "nodes ran out" if f.cut else "no"
    wrong = []
    if "win" in case:
        out["pilot"] = seen.won or "no win"
        if own and seen.acts and play.get("play") != seen.acts[0].card:
            wrong.append(f"the pilot sees the win and plays {play.get('play') or 'nothing'}")
        if f.done and not seen.won:
            wrong.append("the pilot's own search does not see it")
    if f.done:
        try:
            bad = referee(case, state, f, seat)
            out["referee"] = bad or "holds"
            if bad:
                wrong.append(f"the steps do not hold: {bad}")
        except NoRule as e:
            out["referee"] = f"- ({e})"
    if case["expect"] == "can":
        if not f.done:
            kind, words = why_not(case, state, seat)
            wrong.append(f"said it cannot: {words}")
        out["result"] = "FAIL" if wrong else "pass"
        out["said"] = "; ".join(wrong)
        return out
    if f.done:
        out.update(result="FAIL", said="claims what cannot be done" + (f" ({'; '.join(wrong)})" if wrong else ""))
        return out
    kind, words = why_not(case, state, seat)
    if f.cut:
        words += " (the search ran out of nodes: not proved)"
    if seen.won and "win" in case:
        words += f" (another win is there: {seen.won})"
    out.update(result="said it cannot" if kind == case["why"] else "FAIL", said=words if kind == case["why"] else f"{words}; the reason is: {case['why']}")
    return out


def table(rows: list[dict], steps: bool = False) -> str:
    lines = [f"{'case':<26}{'kind':<12}{'expect':<8}{'pilot':<26}{'forced':<8}{'referee':<9}result"]
    for r in rows:
        ref = r["referee"] if len(r["referee"]) < 8 else r["referee"][:1] if r["referee"][:1] == "-" else "refuses"
        lines.append(f"{r['id']:<26}{r['kind']:<12}{r['expect']:<8}{r['pilot']:<26}{r['forced'][:6]:<8}{ref:<9}{r['result']}" + (" (known)" if r["result"] == "FAIL" and r["known"] else "")
                     + (f": {r['said']}" if r["said"] else ""))
        if steps and r["steps"]:
            lines.append("    " + " ; ".join(r["steps"]) + (f"   referee {r['referee']}" if ref == "-" else ""))
    count = {k: sum(r["result"] == k for r in rows) for k in ("pass", "FAIL", "said it cannot")}
    return "\n".join([*lines, f"{len(rows)} cases: {count['pass']} pass, {count['FAIL']} fail, {count['said it cannot']} said it cannot"])


def to_toml(case: dict) -> str:
    """The same case for line_bench: the engine plays it. Only what the bench can judge: a win that is possible."""
    def names(v: list[str]) -> str:
        return "[" + ", ".join(json.dumps(x, ensure_ascii=False) for x in v) + "]"
    out = [f'id = "{case["id"]}"', f'line = "{case["win"][0]}"', "level = 0", 'expect = "win"', "own_turns = 1", f"note = {json.dumps(case['note'], ensure_ascii=False)}"]
    for who, p in case["position"].items():
        out.append(f"[position.{who}]")
        out += [f"{k} = {names(v) if isinstance(v, list) else v}" for k, v in p.items()]
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--deck", default="bluefarm", choices=list(DECKS))
    ap.add_argument("--only", default="", help="cases whose id begins so")
    ap.add_argument("--steps", action="store_true")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--toml", type=Path, help="write the possible wins as line_bench positions, and check nothing")
    a = ap.parse_args()
    cases = [c for c in load(a.deck) if c["id"].startswith(a.only)]
    if a.toml:
        a.toml.mkdir(parents=True, exist_ok=True)
        some = [c for c in cases if "win" in c and c["expect"] == "can"]
        for c in some:
            (a.toml / f"{c['id']}.toml").write_text(to_toml(c), encoding="utf-8")
        print(f"{len(some)} positions in {a.toml}")
        return 0
    rows = [run(c) for c in cases]
    print(table(rows, a.steps))
    if a.json:
        a.json.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    return int(any(r["result"] == "FAIL" and not r["known"] for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
