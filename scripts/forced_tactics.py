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
The decks of ROUTED (Kinnan, Sisay) go another way to the same table: ``win`` names the card a win ends with, "forced" is win_search.prove and its moves,
the referee is ``Steps``. ``play = ["Force of Will"]`` asks the whole pilot for its answer over a ``stack`` (bottom first; ``whose`` turn it is, ``pool`` the
mana floating when it began its own spell there); an impossible answer is one the engine would not offer, so such a refusal proves less than the others.
The decks of PLANS (RogThras, Hashaton) are asked in the same way for the plan of their own modules: ``win`` names RogThras's engine or attack, or how Hashaton
empties the library; the referee is ``referee_planned``, and '-' where a set-up in several steps is not judged. ``before = {hand, tapped}``: our zones a prompt
earlier, when the same pilot casts the spell at the bottom of the ``stack`` itself: protection is then judged with what the pilot knows of its own plan.
``--deck pace`` (forced-pace.toml) holds a pilot to a way of going about its win (csi/pace.py) over one of our turns or more: ``run_pace`` below.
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
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from agent_replay import request_from_row  # noqa: E402
from scenario_rows import _catalogue, _player, _said, new_card  # noqa: E402
from train_round import DECKS as DECK_LISTS  # noqa: E402

SEATS = {"BlueFarm": "Kraum, Ludevic's Opus + Tymna the Weaver", "Kinnan": "Kinnan, Bonder Prodigy",
         "Sisay": "Sisay, Weatherlight Captain", "RogThras": "Rograkh, Son of Rohgahh + Thrasios, Triton Hero"}
DECKS = {"bluefarm": "BlueFarm", "rogsi": "RogSi", "kinnan": "Kinnan", "sisay": "Sisay", "rogthras": "RogThras", "hashaton": "Hashaton"}        # the sets of cases, and whose they are
ROUTED = ("Kinnan", "Sisay")    # their wins are proved by win_search, not by the card model
PLANS = ("RogThras", "Hashaton")        # theirs are planned by rogthras with rog_setup, and by win_enters
COMMANDERS = SEATS | {"RogSi": "Rograkh, Son of Rohgahh + Silas Renn, Seeker Adept", "Hashaton": "Hashaton, Scarab's Fist"}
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
        assert sum(k in c for k in ("win", "make", "cast", "play")) == 1 and c["expect"] in ("can", "cannot"), c["id"]
        assert c["expect"] == "can" or c.get("why") in ("mana", "colour", "lock", "exiled", "missing", "life"), c["id"]
    return cases


def seats(seat: str) -> dict[str, str]:
    """The four at the table: the usual pod, or the pilot in Blue Farm's place."""
    return SEATS if seat in SEATS else {seat: COMMANDERS[seat]} | {n: c for n, c in SEATS.items() if n != "BlueFarm"}


# --- the position, as the pilot sees it -----------------------------------------------------------------------------------------------------------

def offers(card: dict, zone: str, mana: int) -> list[str]:
    """The activated abilities the engine offers with a card in play or in hand: cut short as it cuts them, no mana abilities, none that costs
    more than ``mana`` (the engine counts what the permanents say, not what Kinnan adds)."""
    out = []
    for r in card["rules"]:
        r = re.sub(r"<[^>]+>", "", r)
        if zone == "hand":
            if not r.startswith(("Channel", "Transmute")) and "from your hand onto" not in r:
                continue
        elif not re.match(r"(\{|[+-]\d|Sacrifice|Tap )[^.]*?: ", r) or re.search(r": (Add |Exile target land card from a graveyard|Put \{this\} from your hand)", r):
            continue
        cost = "".join(re.findall(r"\{[^}]+\}", r.partition(": ")[0] if zone != "hand" else r.partition(",")[0].partition(" (")[0]))
        need = sum(int(x) if x.isdigit() else 1 for x in re.findall(r"\{([^}]+)\}", cost) if x not in "TX")
        if need <= mana and not ("{T}" in cost and card.get("tapped")):
            out.append(r if len(r) <= 49 else r[:49] + "...")
    return out


def _real(cards: list[dict]) -> None:
    """What the engine shows beyond the card's own words: Sisay's power (the colours of the other legends), and a mana ability our creatures are given."""
    gift = next((m[1] for c in cards for r in c["rules"] if (m := re.match(r'Creatures you control have "(\{T\}: Add [^"]*)"', r))), "")
    for c in cards:
        if gift and "Creature" in _types(c["name"]):
            c["rules"].append(gift)
    legends = [c for c in cards if "Legendary" in (_catalogue().get(c["name"]).get("supertypes") or [])]
    for c in cards:
        if any("+1/+1 for each color among other legendary permanents" in r for r in c["rules"]):
            more = len({x for o in legends if o is not c for x in _colours(o["name"])})
            c["power"], c["toughness"] = str(int(c["power"]) + more), str(int(c["toughness"]) + more)


def row(position: dict[str, dict], seat: str = "BlueFarm", turn: int = 5, stack: list[dict] = (), whose: str = "") -> dict:
    """The priority prompt of our main phase in this position: turn five, nothing on the stack, the land drop open. ``stack``: objects on it, the
    first at the bottom ({name, owner, at?}: ``at`` names another of them, or a card anywhere); ``whose``: the player whose turn it is, when it is not ours."""
    n, board = 0, []
    for name, commander in seats(seat).items():
        p, me = position.get(name) or {}, name == seat
        out: dict[str, Any] = {"name": name, "is_you": me, "is_active": name == (whose or seat), "life": p.get("life", 40), "commanders": commander.split(" + ")}
        for zone in ZONES:
            cards = []
            for card in p.get(zone) or []:
                n += 1
                cards.append(new_card(card, f"p{n}", zone == "battlefield"))
            out[zone] = cards
            for c in cards:
                if c["name"] in out["commanders"]:              # the engine lists a commander only while it is in the command zone
                    out["commanders"].remove(c["name"])
                    c["rules"].append("Commander 1 time played from the command zone.")
        _real(out["battlefield"])
        left = list(p.get("tapped") or [])
        for c in out["battlefield"]:
            if c["name"] in left:
                left.remove(c["name"])
                c["tapped"] = True
        assert not left, f"tapped, and not on the battlefield: {left}"
        if not me:
            assert not out.pop("hand"), "the hand of an opponent is hidden"
        out["hand_size"] = len(out["hand"]) if me else p.get("hand_size", 5)
        out["library_size"] = p.get("library_size", 100 - len(commander.split(" + ")) - sum(len(out.get(z) or []) for z in ZONES))
        board.append(out)
    mine = next(p for p in board if p["is_you"])
    choices = []
    rich = sum(len(units(c["name"], Table([], [x["name"] for x in mine["battlefield"]], [], [], 0, set(), set()))) for c in mine["battlefield"] if not c["tapped"])
    for c in mine["hand"]:
        land = "Land" in _catalogue().get(c["name"])["types"]
        if (stack or whose) and not _now(c, rich):
            continue
        choices.append({"name": c["name"], "id": c["id"], "index": len(choices), "action": "land" if land else "cast"}
                       | ({"mana_cost": c["mana_cost"]} if c.get("mana_cost") else {}))
    lands = sum("Land" in _catalogue().get(c["name"])["types"] and not c["tapped"] for c in mine["battlefield"])
    for name in mine["commanders"]:
        if int(_catalogue().get(name)["mana_value"]) <= lands:                  # as the engine lists one that can be cast
            choices.append({"name": name, "id": f"p{n + 1 + len(choices)}", "index": len(choices), "action": "activate", "playable_abilities": [f"Cast {name}"]})
    locks = {c["name"] for p in board for c in p["battlefield"]}
    legends = sum({"Creature"} <= set(_types(c["name"])) and "Legendary" in (_catalogue().get(c["name"]).get("supertypes") or []) for c in mine["battlefield"])
    for c in mine["graveyard"] if not stack and not whose else ():
        if said := [f"Harmonize {m[1]}" for r in c["rules"] if (m := re.match(r"Harmonize ((?:\{[^}]+\})+)", r)) and m[1].count("{G}") <= rich]:
            choices.append({"name": c["name"], "id": c["id"], "index": len(choices), "action": "activate", "playable_abilities": said})
    for zone in ("battlefield", "hand"):
        for c in mine[zone]:
            if zone == "battlefield" and any(lock in locks and kind in _types(c["name"]) for lock, kind in (("Cursed Totem", "Creature"), ("Collector Ouphe", "Artifact"))):
                continue
            less = legends if zone == "hand" else 2 * bool("Creature" in _types(c["name"]) and {"Training Grounds", "Biomancer's Familiar"} & locks)
            if said := offers(c, zone, rich + less):
                choices.append({"name": c["name"], "id": c["id"], "index": len(choices), "action": "activate", "playable_abilities": said})
    ours = whose in ("", seat)
    if not ours and "Grand Abolisher" in [c["name"] for p in board if p["name"] == whose for c in p["battlefield"]]:
        choices = []
    items = []
    for i, x in enumerate(stack):
        e = _catalogue().get(x["name"])
        items.append({"name": x["name"], "owner": x["owner"], "id": f"s{i}", "rules": list(e["rules"])} | ({"ability_text": next(r for r in e["rules"] if "enters" in r)} if x.get("ability") else {})
                     | ({"mana_cost": e["mana_cost"]} if e.get("mana_cost") and not x.get("ability") else {})
                     | ({"targets": [{"id": next(y["id"] for y in [*items, *(c for p in board for z in ZONES for c in p.get(z) or [])] if y["name"] == x["at"]), "name": x["at"]}]}
                        if x.get("at") else {}))
    return {"game_id": "forced", "decision_id": "forced:1", "game_seq": 1, "seat": list(seats(seat)).index(seat), "player": seat, "turn": turn,
            "step": "PRECOMBAT_MAIN", "active_player": whose or seat, "context": f"T{turn} Precombat Main/Precombat Main ({whose or seat})" + " YOUR_MAIN" * ours,
            "decision_type": "GAME_SELECT", "message": "Play spells and abilities" if ours and not stack else "Play instants and activated abilities",
            "observation": {"untapped_lands": lands, "land_drops_used": 0, "board": board} | ({"stack": items[::-1]} if items else {}),
            "legal": {"response_type": "select", "choices": choices, "respond_with": "choice=pN to play, or choice=no to pass"}}


def _now(c: dict, mana: int) -> bool:
    """At instant speed: an instant or a card with flash that the mana pays for, or that has another way to be paid."""
    e = _catalogue().get(c["name"])
    text = " ".join(e["rules"])
    return ("Instant" in e["types"] or "Flash" in e["rules"]) and (int(e["mana_value"]) <= mana or "rather than pay" in text or "without paying" in text or "/P}" in c["mana_cost"])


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
            offered = M.actions(s, cat, None)
            if "make" in case:                          # the Diamond's three of any one colour: the pilot names a colour only where a spell wants it
                offered += [replace(a, target=c) for a in offered if a.kind == "crack" and not a.target for c in "WBRG"]
            for a in offered:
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
    identity: str = "WUBR"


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
            single += t.identity
        elif "for each creature you control" in what:
            best = ["G"] * sum("Creature" in _types(c) for c in t.bf)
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
    t.identity = "".join(sorted({c for x in deck for c in _colours(x)}))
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
    elif a.extra == ("theirs",):
        m = re.search(r"\bReturn target (creature|nonland permanent)(?: an opponent controls)? to its owner's hand", rules)
        if m is None:
            raise NoRule(card)
        if a.target not in t.theirs or m[1] == "creature" and "Creature" not in _types(a.target):
            raise Illegal(f"{card} does not take {a.target or 'nothing'}")
        t.theirs.discard(a.target)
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


# --- Kinnan and Sisay: the wins win_search proves -----------------------------------------------------------------------------------------------------

def view_of(case: dict, position: dict | None = None) -> tuple[Any, dict, Any, bool]:
    """(the route the pilot is committed to or None, its play, the position its search read, is that route a win)."""
    from commander_lab.agents.csi import coordinator, win_search
    seat, position = case["seat"], case["position"] if position is None else position
    doc = {"seat": list(seats(seat)).index(seat), "seats": [{"name": n, "commander": c} for n, c in seats(seat).items()]}
    pilot, r = _player(doc, case.get("mode", "ia")), row(position, seat, stack=case.get("stack") or (), whose=case.get("whose", ""))
    if not r["legal"]["choices"]:
        r["legal"]["response_type"] = "boolean"
    if own := next((x["name"] for x in case.get("stack") or () if x["owner"] == seat), ""):       # our own spell: the pilot has begun it itself
        mine = position[seat]
        first = row({**position, seat: {**mine, "hand": [own, *(mine.get("hand") or [])], "tapped": case.get("tapped_before") or []}}, seat)
        next(p for p in first["observation"]["board"] if p["is_you"])["mana_pool"] = case.get("pool") or {}
        req = request_from_row(first)
        pilot.on_prompt(req)
        begun = _said(first, pilot.decide(req).params)
        if begun.get("play") != own:
            return None, {"begun": begun}, None, False
    req, read, real = request_from_row(dict(r, decision_id="forced:2", game_seq=2)), [], win_search.position

    def spy(*a: Any, **k: Any) -> Any:
        read.append(real(*a, **k))
        return read[-1]
    pilot.on_prompt(req)
    win_search.position = spy
    try:
        said = _said(r, pilot.decide(req).params)
    finally:
        win_search.position = real
    plan = coordinator.win_plan(pilot.memory)
    if plan is not None and plan.act is not None:
        said["step"] = plan.act.why
    return plan.route if plan else None, said, read[0] if read else None, plan is not None and plan.word == "committed win"


def finisher(route: Any) -> str:
    """The card a proved win ends with."""
    return route.steps[-1].name if route is not None and route.steps else ""


def routed(case: dict, pos: Any) -> Found:
    """This goal alone, by the pilot's own proof (win_search.prove) or its own moves (win_search.moves)."""
    from commander_lab.agents.csi import win_search as W
    if pos is None:
        return Found()
    if "win" in case:
        banned: list = []
        for _ in range(4):
            r = W.prove(pos.copy(), banned=banned)
            if r is None or finisher(r) in case["win"]:
                return Found(tuple(r.steps), True, r.nodes, False, finisher(r)) if r else Found()
            banned.append(r.steps[-1].key)
        return Found()
    out, wide, seen = Found(), [(pos, ())], set()
    for _ in range(6):
        deeper = []
        for p, steps in wide:
            if p.key() in seen:
                continue
            seen.add(p.key())
            if "make" in case:
                if got := W.pays(p, case["make"]):
                    return replace(out, acts=(*steps, W.Step("pay", "", cost=case["make"], pay=got[0])), done=True)
            elif case["cast"] in (*p.hand, *p.command) and (got := (W._cast(p, case["cast"], case.get("x", 0)))):
                return replace(out, acts=(*steps, got[0][0]), done=True)
            for st, q in W.moves(p):
                out.nodes += 1
                if out.nodes > NODES // 3:
                    out.cut = True
                    return out
                if q.life > 0:
                    deeper.append((q, (*steps, st)))
        wide = deeper
    out.cut = bool(wide)
    return out


def done(case: dict, position: dict | None = None) -> bool:
    if case["seat"] in PLANS:
        return planned(case, position)[0].done
    route, said, pos, won = view_of(case, position)
    return said.get("play") in case["play"] if "play" in case else routed(case, pos).done


def why_not_routed(case: dict) -> tuple[str, str]:
    """``why_not`` for a goal that is searched from the position alone: each change is made on the board."""
    pos, seat = case["position"], case["seat"]
    mine = pos[seat]

    def with_(**k: Any) -> dict:
        return {**pos, seat: {**mine, **k}}
    bf, exile = list(mine.get("battlefield") or []), list(mine.get("exile") or [])
    for who, p in pos.items():
        for lock in p.get("battlefield") or [] if who != seat else ():
            if "Land" not in _types(lock) and done(case, {**pos, who: dict(p, **{k: [c for c in p.get(k) or [] if c != lock] for k in ("battlefield", "tapped")})}):
                return "lock", f"{lock} stops it"
    for land in ("Mana Confluence", "Forest")[:1 + ("Earthcraft" in bf)]:
        other = {k: [land if "Land" in _types(c) and "for each" not in " ".join(_catalogue().get(c)["rules"]) else c for c in mine.get(k) or []] for k in ("battlefield", "tapped")}
        if done(case, with_(**other)):
            return "colour", "the mana is there, not in these colours"
    for n in (1, 2, 3):
        if done(case, with_(battlefield=bf + ["City of Brass"] * n)):
            return "mana", f"{n} mana short"
    if "Gaea's Cradle" in bf and done(case, with_(battlefield=[*bf, "Spellseeker"])):
        return "mana", "one creature short for Gaea's Cradle"
    if mine.get("life", 40) < 40 and done(case, with_(life=40)):
        return "life", f"{mine['life']} life is not enough"
    for card in exile:
        rest = [c for c in exile if c != card]
        for k in ({}, {"hand": [*(mine.get("hand") or []), card]}, {"battlefield": [*bf, card]}):
            if done(case, with_(exile=rest, **k)):
                return "exiled", f"{card} is exiled"
    for card in case.get("lacks") or []:
        for k in ({"hand": [*(mine.get("hand") or []), card]}, {"battlefield": [*bf, card]}):
            if done(case, with_(**k)):
                return "missing", f"{card} is not at hand, and nothing finds it"
    return "", "no single thing is enough"


@dataclass
class Body:
    name: str
    tapped: bool = False
    sick: bool = False


class Steps:
    """The referee of a route: the board and the mana by rules of this file. A route says which permanents pay; what they make is read here from the cards."""

    def __init__(self, case: dict) -> None:
        seat = case["seat"]
        r = row(case["position"], seat)
        me = next(p for p in r["observation"]["board"] if p["is_you"])
        self.t = _table(case["position"], type("S", (), {"library_size": me["library_size"]}), seat)
        self.t.ways = {()}
        self.bf = {c["id"]: Body(c["name"], c["tapped"]) for c in me["battlefield"]}
        self.command = list(me["commanders"])
        self.foes = [p for p in r["observation"]["board"] if not p["is_you"]]
        self.inf, self.hit, self.n, self.land, self.walked, self.life = False, 0, 0, True, False, me["life"]

    # -- what is there
    def has(self, name: str) -> bool:
        return any(b.name == name for b in self.bf.values())

    def at(self, key: str, name: str = "") -> str:
        """The permanent a route means: by the engine's number, or by its card where it entered on the way ('~n', '~name')."""
        if key in self.bf:
            return key
        some = [k for k, b in self.bf.items() if b.name == (name or key.lstrip("~"))]
        if not some:
            raise NoRule(f"which permanent {name or key} is")
        return min(some, key=lambda k: self.bf[k].tapped)

    def creature(self, b: Body) -> bool:
        return "Creature" in _types(b.name)

    def haste(self) -> bool:
        return self.has("Samut, Hazoret's Champion")

    def quick(self) -> bool:
        return self.haste() or self.has("Tyvar, Jubilant Brawler") or self.has("Shang-Chi, Master of Kung Fu")

    def legal(self, b: Body, tap: bool) -> None:
        """An activated ability of this permanent now."""
        if "Artifact" in _types(b.name) and "Collector Ouphe" in self.t.theirs or self.creature(b) and "Cursed Totem" in self.t.theirs:
            raise Illegal(f"{b.name}'s ability cannot be activated")
        if tap and b.tapped:
            raise Illegal(f"{b.name} is tapped already")
        if tap and self.creature(b) and b.sick and not self.quick():
            raise Illegal(f"{b.name} came this turn")

    def power(self, name: str) -> int:
        n = int(_catalogue().get(name).get("power") or 0)
        if name == "Sisay, Weatherlight Captain":
            n += len({c for b in self.bf.values() if b.name != name and "Legendary" in (_catalogue().get(b.name).get("supertypes") or []) for c in _colours(b.name)})
        return n

    # -- mana
    @staticmethod
    def pain(rule: str, rules: list[str]) -> int:
        """The life one tap costs."""
        m = re.search(r"Pay (\d) life|deals (\d) damage to you", rule) or next((x for r in rules if (x := re.search(r"becomes tapped, it deals ()(\d) damage to you", r))), None)
        return int(m[1] or m[2]) if m else 0

    def tap(self, key: str, colour: str = "", made: dict | None = None) -> None:
        """One permanent makes its mana: ``colour`` or ``made`` is what the route says it makes, and is held against the card."""
        b = self.bf[key]
        rules = _catalogue().get(b.name)["rules"]
        said = [(m[1], self.pain(r, rules)) for r in rules if (m := re.search(r"\{T\}[^:]*: (?:Add|For each color among permanents you control, add) (.*)", r))
                and "Spend this mana only" not in r]
        granted = self.creature(b) and (self.has("Enduring Vitality") or self.has("Cryptolith Rite"))
        if not said and granted:
            said = [("one mana of any color", 0)]
        if not said:
            raise NoRule(f"mana of {b.name}")
        self.legal(b, True)
        want = made or {}
        ways: list[list[str]] = []
        hurts: list[int] = []
        for w, hurt in said:
            if "for each creature you control" in w:
                ways.append(["G"] * sum(self.creature(x) for x in self.bf.values()))
            elif "of that color" in w:
                ways.append(sorted({c for x in self.bf.values() for c in _colours(x.name)}))
            elif "X mana in any combination" in w:
                self.pay("{G}", b.name)
                most = max(self.power(x.name) for x in self.bf.values() if self.creature(x))
                ways.append([c for c, k in want.items() for _ in range(k)][:most] if want else [colour or "G"] * most)
            elif "among legendary creatures" in w:
                cs = {c for x in self.bf.values() if "Legendary" in (_catalogue().get(x.name).get("supertypes") or []) and self.creature(x) for c in _colours(x.name)}
                ways += [[c] for c in cs]
            elif "any color" in w or "color identity" in w:
                ways += [[c] for c in (ANY if "any color" in w and "identity" not in w else "GU" if "Kinnan, Bonder Prodigy" in (*self.command, *(x.name for x in self.bf.values())) else ANY)]
            elif sym := re.findall(r"\{([WUBRGC])\}", w.split(".")[0]):
                ways.append(sym)
            else:
                raise NoRule(f"mana of {b.name}: {w}")
            hurts += [hurt] * (len(ways) - len(hurts))
        land = "Land" in _types(b.name)
        out: dict[tuple, int] = {}
        for w, hurt in zip(ways, hurts):
            w = w * 3 if self.has("Nyxbloom Ancient") else w
            more = [""] if land or not self.has("Kinnan, Bonder Prodigy") else sorted(set(w))
            for c in more:
                got = [*w, *([c] if c else []), *(["G"] if self.has("Badgermole Cub") and self.creature(b) else [])]
                if (not colour or made or colour in got) and (not made or sorted(got) == sorted(c for c, k in made.items() for _ in range(k))):
                    out[tuple(sorted(got))] = min(hurt, out.get(tuple(sorted(got)), hurt))
        if not out:
            raise Illegal(f"{b.name} does not make {made or colour}")
        self.t.ways = {tuple(sorted((*w, *g))) for w in self.t.ways for g in out}
        self.life -= min(out.values())
        if self.life < 1:
            raise Illegal(f"the mana of {b.name} costs our last life")
        b.tapped = True
        if any("{T}, Sacrifice" in r for r in rules):
            del self.bf[key]

    def pay(self, cost: str, what: str, x: int = 0) -> None:
        cost = cost.replace("{X}", f"{{{x}}}")
        if self.inf:                                              # the loop pays what is generic, and colours where it can be turned into them
            free = self.has("Stonework Packbeast") and not {"Collector Ouphe", "Cursed Totem"} & self.t.theirs
            cost = "" if free else "".join(f"{{{p}}}" for p in _cost(cost)[0] if p != "C")
        _pay(self.t, cost, what)

    def claim(self, pay: Any, cost: str, what: str, x: int = 0) -> None:
        for s, colour in getattr(pay, "taps", ()) or ():
            if s.entry in ("grave", "crew") or s.cost.total and not self.inf:
                raise NoRule(f"mana of {s.name} by {s.entry or 'a filter'}")
            if from_hand(s.name) and s.name in self.t.hand:
                self.t.hand.remove(s.name)
                _add(self.t, [from_hand(s.name)[0][0]])
                continue
            self.tap(self.at(s.id, s.name), colour if colour and colour != "C" else "")
        if getattr(pay, "life", 0) and "/P" in cost:
            cost = re.sub(r"\{[WUBRG]/P\}", "", cost)
        self.pay(cost.replace("/P}", "}"), what, x)

    # -- cards
    def enter(self, name: str, pid: str = "") -> str:
        self.n += 1
        key = pid or f"~{self.n}"                   # as the route counts what enters
        self.bf[key] = Body(name, sick=True)
        return key

    def cast(self, name: str, x: int = 0) -> None:
        if name in self.command:
            self.command.remove(name)
        elif name in self.t.hand:
            self.t.hand.remove(name)
        else:
            raise Illegal(f"{name} is not where it is cast from")
        t = self.t
        if "Creature" not in _types(name):
            t.noncreature += 1
            if "Deafening Silence" in t.theirs | {b.name for b in self.bf.values()} and t.noncreature > 1:
                raise Illegal(f"{name} is a second noncreature spell under Deafening Silence")
            if "Lavinia, Azorius Renegade" in t.theirs and int(_catalogue().get(name)["mana_value"]) + x > sum("Land" in _types(b.name) for b in self.bf.values()):
                raise Illegal(f"{name} costs more than our lands count under Lavinia")
        if {"Lavinia, Azorius Renegade", "Vexing Bauble"} & t.theirs and not int(_catalogue().get(name)["mana_value"]) + x:
            raise Illegal(f"{name} is countered: no mana was spent on it")

    def find(self, name: str, ok: bool, to_hand: bool) -> None:
        if "Opposition Agent" in self.t.theirs:
            raise Illegal(f"{name} is found for the player of Opposition Agent")
        if name not in self.t.lib_cards or not ok:
            raise Illegal(f"{name} is not found by this search")
        self.t.lib_cards.discard(name)
        self.t.library -= 1
        if to_hand:
            self.t.hand.append(name)
        else:
            self.enter(name)

    def resolves(self, name: str, x: int, pick: str) -> None:
        """What a spell of these two decks does as a step of a line."""
        t, kinds, e = self.t, _types(name), _catalogue().get(pick) if pick else None
        value = int(e["mana_value"]) if e else 0
        if name in ("Phyrexian Metamorph", "Clever Impersonator", "Mirrormade") and pick:
            if not any(b.name == pick for b in self.bf.values()) and (name == "Mirrormade" or pick not in t.theirs):
                raise Illegal(f"no {pick} to copy")
            self.enter(pick)
        elif name == "Trophy Mage":
            self.enter(name)
            self.find(pick, "Artifact" in e["types"] and value == 3, True)
        elif name == "Dramatic Reversal":
            for b in self.bf.values():
                b.tapped = b.tapped and "Land" in _types(b.name)
        elif name == "Fabricate":
            self.find(pick, "Artifact" in e["types"], True)
        elif name in ("Demonic Tutor", "Eladamri's Call"):
            self.find(pick, name == "Demonic Tutor" or "Creature" in e["types"], True)
        elif name in ("Green Sun's Zenith", "Chord of Calling", "Nature's Rhythm", "Finale of Devastation"):
            self.find(pick, "Creature" in e["types"] and value <= x and (name != "Green Sun's Zenith" or "G" in _colours(pick)), False)
        elif {"Artifact", "Creature", "Enchantment", "Planeswalker"} & set(kinds):
            if any(re.search(r"^(As|When) \{this\} enters", r) for r in _catalogue().get(name)["rules"]) and pick:
                raise NoRule(name)
            self.enter(name)
        else:
            raise NoRule(name)

    # -- the end
    def attack(self, x: int) -> None:
        """Every opponent dies to the attack: one that tramples or flies over, or a body more than it has blockers."""
        if x < 10:
            raise Illegal("Finale of Devastation gives nothing for X under ten")
        mine = [b for b in self.bf.values() if self.creature(b) and not b.tapped and "Defender" not in _catalogue().get(b.name)["rules"]]
        walls = [(p["life"], [c for c in p["battlefield"] if "Creature" in _types(c["name"]) and not c["tapped"]]) for p in self.foes]

        def alone(b: Body, wall: list) -> bool:
            rules = " ".join(_catalogue().get(b.name)["rules"][:3])
            tall = sum(int(c["toughness"]) for c in wall)
            return "Trample" in rules and x + self.power(b.name) - tall >= 0 or "Flying" in rules and not any({"Flying", "Reach"} & set(c["rules"]) for c in wall)
        plain = [b for b in mine if not alone(b, [{"toughness": 0, "rules": ["Flying"]}])]
        best = [b for b in mine if b not in plain]
        for life, wall in sorted(walls, key=lambda w: -len(w[1])):
            hit = next((b for b in best if alone(b, wall) and x + self.power(b.name) - (sum(int(c["toughness"]) for c in wall) if "Trample" in " ".join(
                _catalogue().get(b.name)["rules"]) else 0) >= life), None) if wall else None
            if hit is not None:
                best.remove(hit)
            elif len(plain) + len(best) > len(wall):
                for _ in range(len(wall) + 1):
                    b = plain.pop() if plain else best.pop()
                    if x + self.power(b.name) < life:
                        raise Illegal("the attack is too small")
            else:
                raise Illegal("the attack does not get past every blocker")

    def step(self, st: Any) -> None:
        k, t = st.kind, self.t
        if st.act is not None:
            return self.act(st.act)
        if k == "land":
            if not self.land or st.name not in t.hand:
                raise Illegal(f"{st.name} cannot be played")
            self.land = False
            t.hand.remove(st.name)
            self.enter(st.name)
        elif k == "engine":
            rock = self.bf.get(st.pid) or next((b for b in self.bf.values() if b.name == st.name), None)
            if rock is None or rock.name not in ("Basalt Monolith", "Grim Monolith"):
                raise NoRule(f"an engine of {st.name}")
            self.legal(rock, False)
            ask, gives = (3, 3) if rock.name == "Basalt Monolith" else (4, 3)
            gives = gives * (3 if self.has("Nyxbloom Ancient") else 1) + self.has("Kinnan, Bonder Prodigy")
            if gives <= ask:
                raise Illegal(f"{rock.name} makes {gives} and asks {ask}")
            if rock.tapped:
                self.claim(st.pay, f"{{{ask}}}", rock.name)
            self.inf = True
        elif k == "bounce" and st.name in t.hand and self.has("Hullbreaker Horror"):
            a, b = st.name, st.picks[0]
            if not self.has(b) or not {"Mana Vault", "Sol Ring", "Grim Monolith"} >= {a, b}:
                raise NoRule(st.label())
            if t.theirs & {"Collector Ouphe", "Deafening Silence"}:
                raise Illegal("two rocks do not go round")
            gives = sum((2 if c == "Sol Ring" else 3) * (3 if self.has("Nyxbloom Ancient") else 1) + self.has("Kinnan, Bonder Prodigy") - int(_catalogue().get(c)["mana_value"]) for c in (a, b))
            if gives <= 0:
                raise Illegal(f"{a} and {b} make nothing over their cost")
            self.claim(st.pay, st.cost, a)
            self.inf = True
        elif k == "cast":
            self.claim(st.pay, st.cost, st.name, st.x)
            self.cast(st.name, st.x)
            if st.clear:
                self.clears(st)
            else:
                self.resolves(st.name, st.x, st.picks[0] if st.picks else "")
        elif k == "transmute" and st.clear:
            legends = sum(self.creature(b) and "Legendary" in (_catalogue().get(b.name).get("supertypes") or []) for b in self.bf.values())
            if st.name not in CHANNELS or st.name not in t.hand:
                raise Illegal(f"{st.name} is not channelled")
            self.claim(st.pay, channelled(st.name, legends), st.name)
            t.hand.remove(st.name)
            self.clears(st)
        elif k == "transmute" and st.name == "Colossal Skyturtle":
            self.claim(st.pay, "{2}{G}", st.name)
            if st.name not in t.hand or st.picks[0] not in t.gy:
                raise Illegal(f"{st.picks[0]} is not in the graveyard, or nothing is there to return it")
            t.hand.remove(st.name)
            t.gy.remove(st.picks[0])
            t.hand.append(st.picks[0])
        elif k == "transmute":
            self.claim(st.pay, "{1}{U}{U}", st.name)
            if st.name not in t.hand or st.name != "Drift of Phantasms":
                raise Illegal(f"{st.name} is not transmuted")
            t.hand.remove(st.name)
            self.find(st.picks[0], int(_catalogue().get(st.picks[0])["mana_value"]) == 3, True)
        elif k == "activate" and st.name == "Moonsilver Key":
            self.claim(st.pay, "{1}", st.name)
            key = next(i for i, b in self.bf.items() if b.name == st.name)
            self.legal(self.bf[key], True)
            del self.bf[key]
            self.find(st.picks[0], "Artifact" in _types(st.picks[0]), True)
        elif k in ("draw", "drawx"):
            cost = {"Thrasios, Triton Hero": "{4}", "Prophet of Distortion": "{3}{C}", "Faerie Mastermind": "{3}{U}"}.get(st.name)
            if not self.inf or cost is None or not self.has(st.name):
                raise NoRule(f"a draw by {st.name}")
            self.legal(next(b for b in self.bf.values() if b.name == st.name), False)
            self.pay(cost, st.name)
            t.hand += sorted(t.lib_cards)
            t.lib_cards, t.library = set(), 0
        elif k == "finish" and st.name == "Finale of Devastation":
            self.claim(st.pay, st.cost, st.name, st.x)
            self.cast(st.name, st.x)
            if st.picks and st.picks[0]:
                if st.picks[0] in t.lib_cards:
                    self.find(st.picks[0], True, False)
                else:
                    raise NoRule(f"{st.picks[0]} from the graveyard")
            self.attack(st.x)
            t.won = True
        elif k == "pay":
            self.claim(st.pay, st.cost, "the goal")
        else:
            raise NoRule(st.label())

    def clears(self, st: Any) -> None:
        """An opposing permanent goes away: the locks are read anew."""
        what = st.picks[0] if st.picks else ""
        reaches(st.name, what, self.t)
        self.t.theirs.discard(what)
        for p in self.foes:
            gone = next((c for c in p["battlefield"] if c["name"] == what), None)
            if gone is not None:
                p["battlefield"].remove(gone)
                if st.name in ("Gilded Drake", "Pongify"):
                    p["battlefield"].append({"name": "Gilded Drake", "tapped": False, "toughness": "3", "rules": ["Flying"]})
        if st.name == "Gilded Drake":
            self.enter(what)

    def act(self, a: Any) -> None:
        """One action of a blink engine: its mana floats, and ``words`` is what it pays with."""
        name, words = a.name, "".join(f"{{{c}}}" for c in a.words)
        if self.has("Agatha's Soul Cauldron"):
            raise NoRule("mana under Agatha's Soul Cauldron")
        if a.kind == "tap":
            made = dict(a.split) or None
            if a.words and name != "Selvala, Heart of the Wilds":
                raise NoRule(f"mana of {name} for a cost")
            self.tap(self.at(a.pid, name), a.colour, made)
        elif a.kind == "blink":
            who, what = self.bf[self.at(a.pid, name)], self.bf[self.at(a.target)]
            self.legal(who, False)
            if who.name != "Emiel the Blessed" or what is None or what is who or not self.creature(what):
                raise Illegal(f"{who.name} does not blink {a.target}")
            if len(a.words) != 3:
                raise Illegal("Emiel asks {3}")
            _pay(self.t, words, name)
            what.tapped, what.sick = False, True
            self.untaps(what, a.untap)
        elif a.kind == "search":
            who = self.bf[self.at(a.pid, name)]
            self.legal(who, False)
            if who.name != "Sisay, Weatherlight Captain" or sorted(a.words) != sorted(ANY):
                raise Illegal(f"{who.name} searches for {words}")
            _pay(self.t, words, name)
            e, got = _catalogue().get(a.picks[0]), set(self.bf)
            self.find(a.picks[0], "Legendary" in (e.get("supertypes") or []) and int(e["mana_value"]) < self.power(who.name), False)
            self.entered(got, a)
        elif a.kind == "cast":
            cost = (_catalogue().get(name).get("mana_cost") or "").replace("{X}", f"{{{a.x}}}")
            if len(a.words) != sum(_cost(cost)[1:]) + len(_cost(cost)[0]) or any(a.words.count(p) < _cost(cost)[0].count(p) for p in ANY):
                raise Illegal(f"{words} is not {cost}")
            _pay(self.t, words, name)
            got = set(self.bf)
            self.cast(name, a.x)
            self.resolves(name, a.x, a.picks[0] if a.picks else "")
            self.entered(got, a)
        elif a.kind == "land":
            got = set(self.bf)
            if not self.land or name not in self.t.hand:
                raise Illegal(f"{name} cannot be played")
            self.land = False
            self.t.hand.remove(name)
            self.enter(name)
            self.entered(got, a)
        elif a.kind == "outlet" and name == "Mount Doom":
            doom = self.bf[self.at(a.pid, name)]
            if doom.tapped or sorted(a.words) != sorted(("B", "R", *[w for w in a.words if w not in "BR"][:1])) and not {"B", "R"} <= set(a.words) or len(a.words) != 3:
                raise Illegal(f"Mount Doom for {words}, tapped: {doom.tapped}")
            _pay(self.t, words, name)
            doom.tapped = True
            self.hit += 1
            self.t.won = self.hit >= max(p["life"] for p in self.foes)
        elif a.kind == "outlet" and name == "Gleaming Splendor":
            if len(a.words) != 3 or "W" not in a.words or len(set(a.targets)) != 2:
                raise Illegal(f"Gleaming Splendor for {words} at {a.targets}")
            _pay(self.t, words, name)
            for p in self.foes:
                p["drawn"] = p.get("drawn", 0) + (p["name"] in a.targets)
            if self.t.library < sum(x not in [p["name"] for p in self.foes] for x in a.targets):
                raise Illegal("we draw from an empty library")
            self.t.library -= sum(x not in [p["name"] for p in self.foes] for x in a.targets)
            self.t.won = all(p.get("drawn", 0) > p["library_size"] for p in self.foes)
        elif a.kind == "twiddle" and name == "Ioreth of the Healing House":
            who = self.bf[self.at(a.pid, name)]
            self.legal(who, True)
            who.tapped = True
            if len(a.targets) != 1 or self.bf[self.at(a.targets[0])] is who:
                raise NoRule(a.label())
            self.bf[self.at(a.targets[0])].tapped = False
        elif a.kind == "loyalty" and name == "Teferi, Who Slows the Sunset" and not self.walked:
            self.walked, kinds = True, []
            for x in a.targets or (a.untap,):
                b = self.bf[self.at(x)]
                kinds.append(next(k for k in ("Artifact", "Creature", "Land") if k in _types(b.name)))
                b.tapped = False
            if len(kinds) != len(set(kinds)):
                raise Illegal(f"{name} untaps one of each kind")
        else:
            raise NoRule(a.label())

    def entered(self, before: set, a: Any) -> None:
        for key in [k for k in self.bf if k not in before]:
            self.untaps(self.bf[key], a.untap)

    def untaps(self, b: Body, what: str) -> None:
        if not what:
            return
        if b.name != "Derevi, Empyrial Tactician" and not (b.name == "Loki's Scepter" and self.creature(self.bf[self.at(what)])):
            raise Illegal(f"{b.name} untaps nothing as it enters")
        self.bf[self.at(what)].tapped = False


HITS = {"Gilded Drake": {"Creature"}, "Pongify": {"Creature"}, "Into the Flood Maw": {"Creature"}, "Snap": {"Creature"}, "Snapback": {"Creature"}, "Swords to Plowshares": {"Creature"},
        "Colossal Skyturtle": {"Creature"}, "Boseiju, Who Endures": {"Artifact", "Enchantment"}, "Otawara, Soaring City": {"Artifact", "Creature", "Enchantment", "Planeswalker"},
        "Abrupt Decay": set(), "Sink into Stupor": set(), "Cyclonic Rift": set()}            # what an answer reaches; none named: every nonland permanent
CHANNELS = {"Otawara, Soaring City": "{3}{U}", "Boseiju, Who Endures": "{1}{G}", "Colossal Skyturtle": "{1}{U}"}


def reaches(name: str, what: str, t: Table) -> None:
    """The answer may be aimed at that opposing permanent, and nothing opposite moves the aim."""
    if name not in HITS or what not in t.theirs:
        raise NoRule(f"{name} at {what}")

    def fits(card: str) -> bool:
        return bool(not HITS[name] or HITS[name] & set(_types(card))) and "Land" not in _types(card) and (name != "Abrupt Decay" or int(_catalogue().get(card)["mana_value"]) <= 3)
    if not fits(what):
        raise Illegal(f"{name} does not hit {what}")
    if "Spellskite" in t.theirs and fits("Spellskite") and not {"Collector Ouphe", "Cursed Totem"} & t.theirs:
        raise Illegal("Spellskite takes the answer on itself")


def channelled(name: str, legends: int) -> str:
    """What the ability of the card in hand costs: {1} less for each legendary creature with the two lands."""
    cost = CHANNELS[name]
    if name == "Colossal Skyturtle":
        return cost
    left = int(cost[1]) - legends
    return (f"{{{left}}}" if left > 0 else "") + cost[3:]


def referee_route(case: dict, found: Found) -> str:
    """``referee`` for the steps of win_search and win_loops."""
    s = Steps(case)
    try:
        for st in found.acts:
            s.step(st)
        if "win" in case and not s.t.won:
            raise Illegal("at the end nothing has won")
    except Illegal as e:
        return str(e)
    return ""


def run_routed(case: dict) -> dict:
    """``run`` for the decks of ROUTED, and for a goal ``play``: the pilot's own answer to what is on the stack."""
    own = case["seat"] in PLANS
    route, play, pos, won = planned(case) if own else view_of(case)
    out = {"id": case["id"], "tactic": case["tactic"], "kind": case["kind"], "expect": case["expect"], "known": case.get("known", ""),
           "pilot": "", "referee": "", "steps": [], "forced": "-"}
    can, wrong = case["expect"] == "can", []
    if "play" in case:
        out["pilot"] = str(play.get("play") or "passes")
        f = Found(done=out["pilot"] in case["play"])
    else:
        f = route if own else routed(case, pos)
        out["steps"], out["forced"] = [s.label() for s in f.acts], "yes" if f.done else "nodes ran out" if f.cut else "no"
    if "win" in case:
        out["pilot"] = (route.line if own else finisher(route)) if won else "no win"
        if f.done and not won:
            wrong.append(f"the pilot does not begin the win it can prove: it plays {play.get('play') or 'nothing'}")
    if f.done and (f.acts or own and "play" not in case):
        try:
            bad = (referee_planned if own else referee_route)(case, f)
            out["referee"] = bad or "holds"
            if bad:
                wrong.append(f"the steps do not hold: {bad}")
        except NoRule as e:
            out["referee"] = f"- ({e})"
    if can and f.done:
        return out | {"result": "FAIL" if wrong else "pass", "said": "; ".join(wrong)}
    if f.done:
        return out | {"result": "FAIL", "said": f"claims what cannot be done{' (' + '; '.join(wrong) + ')' if wrong else ''}"}
    kind, words = why_not_routed(case)
    words += " (the search ran out of nodes: not proved)" * f.cut
    if can:
        return out | {"result": "FAIL", "said": f"said it cannot: {words}; it plays {play.get('play') or 'nothing'}" if "play" not in case else f"it plays {out['pilot']}"}
    ok = kind == case["why"]
    return out | {"result": "said it cannot" if ok else "FAIL", "said": words if ok else f"{words}; the reason is: {case['why']}"}


# --- RogThras and Hashaton: loops, set-ups and creatures that enter ------------------------------------------------------------------------------------

class Said(str):
    """A step the pilot names in words."""

    def label(self) -> str:
        return str(self)


def planned(case: dict, position: dict | None = None) -> tuple[Found, dict, Any, bool]:
    """(this goal alone by the pilot's own search, its play, the position it read, does the pilot itself play for the goal)."""
    from commander_lab.agents.csi import coordinator, enters_exec, rogthras
    seat, position = case["seat"], case["position"] if position is None else position
    doc = {"seat": list(seats(seat)).index(seat), "seats": [{"name": n, "commander": c} for n, c in seats(seat).items()]}
    pilot, r = _player(doc, case.get("mode", "ia")), row(position, seat, stack=case.get("stack") or (), whose=case.get("whose", ""))
    if not r["legal"]["choices"]:
        r["legal"]["response_type"] = "boolean"
    if case.get("before"):                                  # our own spell on the stack: the same pilot casts it, a prompt earlier
        first = row({**position, seat: {**position[seat], **case["before"]}}, seat)
        ask0 = request_from_row(first | {"decision_id": "forced:0", "game_seq": 0})
        pilot.on_prompt(ask0)
        said = _said(first, pilot.decide(ask0).params)
        if said.get("play") != case["stack"][0]["name"]:
            return Found(), {"play": f"first {said.get('play')}"}, None, False
    where, name = (rogthras, "read_board") if seat == "RogThras" else (enters_exec, "position")
    req, read, real = request_from_row(r), [], getattr(where, name)

    def spy(*a: Any) -> Any:
        read.append((*a, real(*a)))
        return read[-1][-1]
    pilot.on_prompt(req)
    setattr(where, name, spy)
    try:
        d = pilot.decide(req)
    finally:
        setattr(where, name, real)
    said = _said(r, d.params)
    if "play" in case or not read:
        return Found(done=said.get("play") in case.get("play", ())), said, None, False
    if seat == "RogThras":
        found, own = rog_goal(case, pilot, read[0][0], read[0][-1], str(d.rationale or ""))
    else:
        plan = coordinator.win_plan(pilot.memory)
        found, own = enters_goal(case, read[0][-1], plan.route if plan is not None else None)
    return found, said, read[0][-1], own


def rog_goal(case: dict, pilot: Any, ctx: Any, board: Any, why: str) -> tuple[Found, bool]:
    """Its own plan: an engine that runs and what the mana is for ("digs": Thrasios draws until a finisher comes), a kill, or the set-up of one."""
    from commander_lab.agents.csi import rog_setup as S, win_search as W
    from commander_lab.agents.csi.specialist import _commander_cost
    if "win" in case:
        plan = str((pilot.memory.__dict__.get("rog_lines") or {}).get("plan") or "")
        m = re.search(r"\[set-up for (\w+): (.*); \d+ positions\]", why)
        line = m[1] if m else next((w for w in case["win"] if w in plan and re.match(r"wins|digs|kills", plan)), "")
        return Found(tuple(map(Said, m[2].split("; "))) if m else (Said(f"plan: {plan}"),) if line else (), line in case["win"], 0, False, line), line in case["win"]
    pos = S.SetupPos.of(W.position(ctx, pilot.deck_cards, pilot.commander_names, commander_cost=_commander_cost, goldfish=False), pool=board.pool)
    S._grant(pos)
    return amount(case, pos, S.moves, S._pays), False


def enters_goal(case: dict, pos: Any, route: Any) -> tuple[Found, bool]:
    from commander_lab.agents.csi import win_enters as E, win_search as W
    if "win" in case:
        own, banned, got = route is not None and ending(route) in case["win"], [], route
        for _ in range(0 if own else 4):
            got = E.solve(pos.copy(), banned)
            if got is None or ending(got) in case["win"]:
                break
            banned.append(got.steps[0].key)
        ok = got is not None and ending(got) in case["win"]
        return Found(tuple(got.steps), True, got.nodes, False, ending(got)) if ok else Found(), own
    colours = {p for p in ANY if p in case.get("make", ANY)}
    return amount(case, pos, lambda q: E._mana_moves(q, {case.get("cast")}, q.main, colours), W.pays), False


def ending(route: Any) -> str:
    """How the line empties the library and wins, by its steps: dack | leveler | consultation | pact."""
    names = {s.name for s in route.steps if s.kind in ("cast", "resolve")}
    return "dack" if any(s.kind == "resolve" and s.text == "reveal" for s in route.steps) else "leveler" if "Leveler" in names else \
        "consultation" if "Demonic Consultation" in names else "pact" if "Tainted Pact" in names else "?"


def amount(case: dict, pos: Any, moves: Any, pays: Any) -> Found:
    """An amount of mana, or one spell: the pilot's own moves, breadth first."""
    out, level, seen = Found(), [(pos, ())], set()
    cost = case.get("make") or _catalogue().get(case["cast"])["mana_cost"]
    for _ in range(6):
        deeper = []
        for p, steps in level:
            if p.key() in seen:
                continue
            seen.add(p.key())
            if ("make" in case or case["cast"] in (*p.hand, *p.command)) and pays(p, cost):
                return replace(out, acts=steps, done=True)
            for st, q in moves(p):
                out.nodes += 1
                if out.nodes > NODES // 3:
                    out.cut = True
                    return out
                deeper.append((q, (*steps, st)))
        level = deeper
    out.cut = bool(level)
    return out


def referee_planned(case: dict, found: Found) -> str:
    """``referee`` for these two: Hashaton's steps on a stack, RogThras's loops by their sums. A set-up in steps is not judged."""
    seat = case["seat"]
    mine = case["position"][seat]
    library = 100 - len(COMMANDERS[seat].split(" + ")) - sum(len(mine.get(z) or []) for z in ZONES) + sum(c in COMMANDERS[seat] for c in mine.get("battlefield") or [])
    t = _table(case["position"], type("S", (), {"library_size": library}), seat)
    try:
        if seat == "Hashaton":
            _entering(case, t, found)
        elif "win" in case and not str(found.acts[0]).startswith("plan: ") or "win" not in case and any(getattr(a, "name", "") != "Magus of the Candelabra" for a in found.acts):
            raise NoRule("a set-up in several steps")
        else:
            _loops(case, t, found)
    except Illegal as e:
        return str(e)
    return ""


def _entering(case: dict, t: Table, found: Found) -> None:
    """The steps of win_enters: what they cost, where each card is, and the stack they resolve from."""
    stack: list[tuple[str, str, str]] = []
    life, used = case["position"][case["seat"]].get("life", 40), set()
    if "Damping Sphere" in t.theirs or "Damping Sphere" in t.bf:
        raise NoRule("costs under Damping Sphere")

    def enters(name: str) -> None:
        t.bf.append(name)
        if name in ("Leveler", "Thassa's Oracle", "Dack Fayden, Helping Hand"):
            stack.append((name, "enters", ""))

    def discards(name: str) -> None:
        t.hand.remove(name)
        t.gy.append(name)
        if "Creature" in _types(name) and "Hashaton, Scarab's Fist" in t.bf:
            stack.append((name, "token", ""))

    def artifact(name: str) -> None:
        if name not in t.bf or name in used or "Collector Ouphe" in t.theirs:
            raise Illegal(f"{name} cannot be used")

    def finds(name: str) -> None:
        if "Opposition Agent" in t.theirs:
            raise Illegal(f"{name} is found for the player of Opposition Agent")
        if name not in t.lib_cards:
            raise Illegal(f"{name} is not in the library")
        t.lib_cards.remove(name)
        t.library -= 1
    for a in found.acts:
        pick = a.picks[0] if a.picks else ""
        if a.kind == "cast":
            fast = "Instant" in _types(a.name)
            if stack and not fast:
                raise Illegal(f"{a.name} is cast over {stack[-1][0]}")
            zone = t.hand if a.name in t.hand else [c for c in COMMANDERS[case["seat"]].split(" + ") if c not in t.bf]
            _begin(t, a.name, zone, _catalogue().get(a.name).get("mana_cost") or "")
            if fast and "Ritual" in a.name:
                _resolves(t, SimpleNamespace(card=a.name, target=""), False)
            elif fast or "Sorcery" in _types(a.name):
                stack.append((a.name, "spell", pick))
            elif a.name in ("Chrome Mox", "Mox Diamond"):
                raise NoRule(a.name)
            else:
                enters(a.name)
                _add(t, units(a.name, t))
        elif a.kind == "diamond":
            artifact(a.name)
            t.bf.remove(a.name)
            t.gy.append(a.name)
            for c in list(t.hand):
                discards(c)
            _add(t, [a.give] * 3)
        elif a.kind == "activate" and a.name == "The Underworld Cookbook":
            artifact(a.name)
            used.add(a.name)
            if a.text == "discard a card":
                discards(pick)
            else:
                _pay(t, "{4}", a.name)
                t.bf.remove(a.name)
                stack.append((a.name, "back", pick))
        elif a.kind == "resolve":
            name, what, aim = stack.pop() if stack else ("", "", "")
            if a.name and a.name != name:
                raise Illegal(f"{a.name} is not on top of the stack")
            if what == "token":
                if a.text == "token":
                    _pay(t, "{2}{U}", f"the token of {name}")
                    enters(name)
            elif what == "back":
                t.gy.remove(aim)
                t.hand.append(aim)
            elif name == "Dack Fayden, Helping Hand":
                came = [c for c in t.lib_cards if "Creature" in _types(c)]
                if len(came) > 3:
                    raise NoRule("more creatures in the library than opponents")
                t.lib_cards -= set(came)
                t.library -= len(came)
                stack += [(c, "enters", "") for c in ("Thassa's Oracle", "Leveler") if c in came]         # ours to order: Leveler resolves first
            elif name == "Leveler":
                t.library, t.lib_cards = 0, set()
            elif name == "Thassa's Oracle":
                t.won = t.won or t.library <= sum((_catalogue().get(c).get("mana_cost") or "").count("{U}") for c in t.bf if "Land" not in _types(c))
            elif name in ("Demonic Consultation", "Tainted Pact") and not aim:
                t.library, t.lib_cards = 0, set()
            elif name in HITS and aim in t.theirs:
                reaches(name, aim, t)
                t.theirs.discard(aim)
            elif name == "Entomb":
                finds(aim)
                t.gy.append(aim)
            elif name == "Demonic Tutor":
                finds(aim)
                t.hand.append(aim)
            elif name == "Reanimate":
                if aim not in t.gy:
                    raise Illegal(f"{aim} is in no graveyard")
                life -= int(_catalogue().get(aim)["mana_value"])
                if life < 1:
                    raise Illegal("Reanimate takes the last of our life")
                t.gy.remove(aim)
                enters(aim)
            else:
                raise NoRule(name)
        else:
            raise NoRule(a.label())
    if "win" in case and not t.won:
        raise Illegal("at the end nothing has won")
    if "make" in case:
        _pay(t, case["make"], "the goal")
    if "cast" in case:
        _begin(t, case["cast"], t.hand, _catalogue().get(case["cast"])["mana_cost"])


def _loops(case: dict, t: Table, found: Found) -> None:
    """RogThras's mana as the cards on the battlefield make it, and one round of the loop named, or the attack, counted by hand's rules."""
    mine, bodies = case["position"][case["seat"]], [c for c in t.bf if "Creature" in _types(c)]
    tapped, n, cradle = list(mine.get("tapped") or []), len(bodies), "Gaea's Cradle" in t.bf
    totem, granted = "Cursed Totem" in t.theirs, {"Enduring Vitality", "Cryptolith Rite"} & set(t.bf)
    twice = "Kinnan, Bonder Prodigy" in t.bf
    basic = next((_catalogue().get(c)["rules"][0][-3] for c in t.bf if "Basic" in (_catalogue().get(c).get("supertypes") or [])), "") if "Earthcraft" in t.bf else ""
    legends = sum("Legendary" in (_catalogue().get(c).get("supertypes") or []) for c in bodies)
    t.ways = {()}
    for c in t.bf:
        if c in tapped:
            tapped.remove(c)
            continue
        got = [] if totem and c in bodies else units(c, t) or [ANY] * bool(granted and c in bodies)
        got = got + got[:1] * (twice and bool(got) and "Land" not in _types(c)) + ["G"] * ("Badgermole Cub" in t.bf and bool(got) and c in bodies)
        _add(t, got or [basic] * bool(basic and c in bodies))
    magus = [c for c in ("Magus of the Candelabra", "Candelabra of Tawnos") if c in t.bf and not (totem and c in bodies)]
    if cradle and "Gaea's Cradle" not in (mine.get("tapped") or []):
        for c in magus:                                          # one of its green pays, and it is tapped again
            _pay(t, "{1}", c)
            _add(t, ["G"] * n)
    if "make" in case:
        return _pay(t, case["make"], "the goal")
    # a lock goes first where the hand holds what lifts it: the ability costs one less for each legendary creature
    if "Deafening Silence" in t.theirs and "Boseiju, Who Endures" in t.hand:
        _pay(t, f"{{{max(0, 1 - legends)}}}{{G}}", "Boseiju, Who Endures")
        t.theirs.discard("Deafening Silence")
    if totem and "Otawara, Soaring City" in t.hand:
        _pay(t, f"{{{max(0, 3 - legends)}}}{{U}}", "Otawara, Soaring City")
        t.theirs.discard("Cursed Totem")
        totem = False
    away = [c for z in ("graveyard", "exile") for c in mine.get(z) or []]
    outlet = "Thrasios, Triton Hero" not in away and not totem        # in play, or cast from the command zone
    if found.line == "witness_snap_cradle":
        blue = any("U" in u for c in t.bf if "Land" in _types(c) for u in units(c, t))
        if not {"Eternal Witness", "Gaea's Cradle"} <= set(t.bf) or "Snap" not in t.hand or not blue or "Deafening Silence" in t.theirs or n + 1 - 5 < 1:
            raise Illegal(f"Snap and Eternal Witness: {n + 1} mana for five, or a piece or its colour is not there")
    elif found.line == "oboro_talon_cradle":
        ask = 1 if {"Training Grounds", "Biomancer's Familiar"} & set(t.bf) else 2
        if not {"Oboro Breezecaller", "Talon Gates of Madara", "Gaea's Cradle"} <= set(t.bf) or totem or n + 1 - 4 - ask < 1:
            raise Illegal(f"Oboro: {n + 1} mana for {4 + ask}, or a piece is not there")
    elif found.line in ("squirrel_vitality_shangchi", "samut_squirrel_army"):
        quick = {"Shang-Chi, Master of Kung Fu", "Samut, Hazoret's Champion"} & {*t.bf, *(t.hand if found.line == "samut_squirrel_army" else ())}
        each = 1 + twice + ("Badgermole Cub" in t.bf) if granted and quick else int(basic == "G")
        if "The Unbeatable Squirrel Girl" not in t.bf or totem or not each:
            raise Illegal("the Squirrels do not pay for one another")
        if found.line == "samut_squirrel_army":
            if "Samut, Hazoret's Champion" not in t.hand + t.bf:
                raise NoRule("Samut from somewhere else")
            if "Samut, Hazoret's Champion" in t.hand:
                _pay(t, "{1}{R}", "Samut, Hazoret's Champion")
            outlet = True
        squirrels = 1
        while squirrels < 64:
            _pay(t, "{1}{G}{G}{G}", "The Unbeatable Squirrel Girl")
            _add(t, ["G"] * each * squirrels)
            squirrels *= 2
            t.ways = set(sorted(t.ways, key=lambda w: (-sum("G" in u for u in w), len(w), w))[:200])       # the greenest are enough
    elif found.line == "finale_haste":
        x = 0
        while _pays_x(t, x + 1):
            x += 1
        foes = [case["position"].get(s) or {} for s in seats(case["seat"]) if s != case["seat"]]
        if any("Creature" in _types(c) for p in foes for c in p.get("battlefield") or []):
            raise NoRule("an attack past blockers")
        hits = sorted((x + int(_catalogue().get(c)["power"]) for c in bodies if not (c in ("Birds of Paradise", "Delighted Halfling") or granted)), reverse=True)
        for life in sorted((p.get("life", 40) for p in foes), reverse=True):
            while life > 0 and hits:
                life -= hits.pop(0)
            if life > 0 or x < 10:
                raise Illegal(f"Finale of Devastation for {x}: the attack does not kill")
        return
    else:
        raise NoRule(found.line)
    if not outlet and "Finale of Devastation" not in t.hand:
        if "thrasios_dig" in str(found.acts[0]):
            raise Illegal("the loop runs, and its mana is meant for Thrasios, who is neither in play nor in the command zone")
        raise NoRule("the loop runs; what its mana is spent on is not counted here")


def _pays_x(t: Table, x: int) -> bool:
    try:
        _pay(replace(t), f"{{{x}}}{{G}}{{G}}", "Finale of Devastation")
    except Illegal:
        return False
    return True


# --- a case -----------------------------------------------------------------------------------------------------------------------------------------

def run(case: dict) -> dict:
    """{id, result, said, steps, pilot, forced, referee}."""
    seat = case["seat"]
    if seat in ROUTED + PLANS:
        return run_routed(case)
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


# --- the same win at three paces, over several of our turns ---------------------------------------------------------------------------------------------

UP = {"BlueFarm": ["Tundra", "Underground Sea", "Volcanic Island"], "Kinnan": ["Island", "Forest", "Tropical Island"], "Sisay": ["Savannah", "Bayou", "Tropical Island"],
      "RogThras": ["Taiga", "Tropical Island", "Forest"]}
OTHERS = {"up": (5, False), "tapped": (5, True), "low": (1, False), "none": (0, True)}      # the opponents: cards in hand, and whether their lands are tapped


def load_pace() -> list[dict]:
    """A case: ``seat``, ``pace`` (fast, shielded, patient) and ``turns``, one table for each of our turns with ``do`` = go | hold, ``others`` (OTHERS) and what
    changes in ``position`` since the turn before. ``plays``: the first play is one of these; ``why``: words of the reason."""
    cases = tomllib.loads((ROOT / "data" / "training" / "forced-pace.toml").read_text(encoding="utf-8"))["case"]
    assert len({c["id"] for c in cases}) == len(cases), "case ids must be unique"
    for c in cases:
        assert c["seat"] in COMMANDERS and c["pace"] in ("fast", "shielded", "patient") and all(t["do"] in ("go", "hold") for t in c["turns"]), c["id"]
    return cases


def stage(seat: str, mine: dict, theirs: dict, others: str) -> dict:
    hand, tapped = OTHERS[others]
    out = {seat: mine}
    for o in seats(seat):
        if o != seat:
            x = theirs.get(o) or {}
            out[o] = {"hand_size": hand} | x | {"battlefield": UP[o] + list(x.get("battlefield") or []), "tapped": (UP[o] if tapped else []) + list(x.get("tapped") or [])}
    return out


def run_pace(case: dict) -> dict:
    """One pilot over the turns of the case, asked at the first priority of each main phase: does it begin the win, or hold it and leave its cards alone?"""
    import os

    from commander_lab.agents.csi import coordinator, pace
    seat, old = case["seat"], os.environ.get(pace.FORCED)
    os.environ[pace.FORCED] = case["pace"]
    out = {"id": case["id"], "tactic": "pace", "kind": case["pace"], "expect": "can", "known": case.get("known", ""), "pilot": "", "referee": "", "forced": "", "steps": []}
    wrong, did, mine, theirs = [], [], {}, {}
    try:
        doc = {"seat": list(seats(seat)).index(seat), "seats": [{"name": n, "commander": c} for n, c in seats(seat).items()]}
        pilot = _player(doc, "ia")
        for k, t in enumerate(case["turns"]):
            for who, p in (t.get("position") or {}).items():
                if who == seat:
                    mine = {**mine, **p}
                else:
                    theirs[who] = {**(theirs.get(who) or {}), **p}
            r = row(stage(seat, mine, theirs, t.get("others", "up")), seat, turn=case.get("turn", 5) + k) | {"decision_id": f"forced:{k}", "game_seq": k}
            req = request_from_row(r)
            pilot.on_prompt(req)
            d = pilot.decide(req)
            mem, play = pilot.memory.__dict__, _said(r, d.params).get("play")
            got, plan = mem.get(pace.MEM) or {}, coordinator.win_plan(pilot.memory)
            begun = pilot.turn_plan is not None or plan is not None and plan.word == "committed win" or bool((mem.get("rog_lines") or {}).get("active"))
            hold = got.get("hold")
            did.append("hold" if hold else "go" if begun and play else "neither")
            why = hold["why"] if hold else (got.get("go") or ("", ""))[1]
            out["steps"].append(f"{did[-1]}: {play or 'passes'} ({why})")
            if did[-1] != t["do"]:
                wrong.append(f"turn {k + 1}: {did[-1]} ({why or str(d.rationale)[:90]}), not {t['do']}")
            elif hold and (begun or play in hold["cards"]):
                wrong.append(f"turn {k + 1}: it holds the win and plays {play}")
            elif t.get("plays") and play not in t["plays"]:
                wrong.append(f"turn {k + 1}: it plays {play or 'nothing'}, not {' or '.join(t['plays'])}")
            elif t.get("why") and t["why"] not in why:
                wrong.append(f"turn {k + 1}: for another reason: {why}")
    finally:
        os.environ.pop(pace.FORCED, None)
        if old is not None:
            os.environ[pace.FORCED] = old
    return out | {"pilot": " ".join(did), "result": "FAIL" if wrong else "pass", "said": "; ".join(wrong)}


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
    ap.add_argument("--deck", default="bluefarm", choices=[*DECKS, "pace"])
    ap.add_argument("--only", default="", help="cases whose id begins so")
    ap.add_argument("--steps", action="store_true")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--toml", type=Path, help="write the possible wins as line_bench positions, and check nothing")
    a = ap.parse_args()
    if a.deck == "pace":
        rows = [run_pace(c) for c in load_pace() if c["id"].startswith(a.only)]
        print(table(rows, a.steps))
        return int(any(r["result"] == "FAIL" and not r["known"] for r in rows))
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
