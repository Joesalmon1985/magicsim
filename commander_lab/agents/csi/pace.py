"""How a seat goes about its win: as fast as it can, behind a shield, or when the others have spent their answers.

The owner, 27 Dec 2026: deck pilots must be able to "execute all aspects of a strategy (i.e. holding on to a win to try later once they have protection or
opponents have fewer cards or going for a win as fast as possible)". Which of the three is a strategy call, so it is not decided here: ``choice.ask`` draws the
question `pace` once a game from its seed, and the seat keeps it. What this page knows is how each is carried out, for all six decks:

  fast      no win waits for a shield, and one that may fail is tried as soon as its chance passes the owner's bar (choice.LEAST_CHANCE)
  shielded  a win that somebody could answer is held; protection is looked for, and the win goes when that is payable beside it
  patient   it is held until the others have few cards, no mana up, or have spent answers; the mana of our own answers stays up meanwhile

``holds`` is asked where a win was found and would begin. While it says yes, ``guard`` keeps the cards, the one-shot mana and the untapped rocks of that win from
being spent, and the card model plans as if no win were there this turn (``Valuer.holding``), so that nothing begins the win by another door. A held win ends
its waiting (``_must``) when nobody can answer it, when an opponent is about to win and cannot be stopped, when a piece is in danger, when what it is made of
does not last until our next turn, and after BOUND own turns. RogSi is a turbo deck: one own turn at most, and none that would let turn three pass.

Under the policy ``baseline`` nothing is asked and nothing changes. ``COMMANDER_LAB_PACE`` names the pace for a test or a position of the engine.
Everything read is public, or our own; the facts about opponents come through port.py."""
from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable
from typing import Any

from ..generalist.core import choice_key
from . import choice, port, resources

FORCED = "COMMANDER_LAB_PACE"
MEM = "csi_pace"
PACES = choice.QUESTIONS["pace"]
WAITS = "the win is held"
LITTLE = .05                    # a chance of an answer below this is none
LOW = .5                        # the others are low: about four cards that nobody has seen among those with mana up, eight without
SPENT = .2                      # the chance of an answer has fallen by this much since we began to wait: answers have been spent
BETTER = .03                    # waiting has to better the chance by more than this
RESIDUE = .15                   # of that chance is left behind a shield (interact/protect.py counts with the same)
BOUND = {"shielded": 2, "patient": 3}
TURBO, TURBO_BOUND, TURBO_TURN = "rogsi", 1, 3
SETUPS = 2                      # own turns a set-up gives way to a held answer, in a game
BREACH = frozenset({"Underworld Breach", "Lion's Eye Diamond", "Brain Freeze", "Thassa's Oracle", "Grinding Station", "Lotus Petal"})      # the loop's own cards: a plan names its first
OPTIONS = (choice.Option("fast", {"daring": 1.0, "immediacy": 1.0}), choice.Option("shielded", {"daring": -1.0, "immediacy": .25}),
           choice.Option("patient", {"immediacy": -1.0, "daring": -.5}))


# ---- the call ----------------------------------------------------------------------------------------------------------------------------------------

def of(ctx: Any) -> str:
    """This seat's pace; "" where nothing is asked: under the policy of today, and in a game whose opponents do nothing."""
    forced = os.environ.get(FORCED, "")
    if not forced and choice.policy() == "baseline" or ctx.p("csi_goldfish", 0):
        return ""
    if forced:
        if forced not in PACES:
            raise ValueError(f"{FORCED}={forced}: one of {', '.join(PACES)}")
        return forced
    return choice.put(ctx, "pace", "fast", lambda: OPTIONS, game=True)


def _part(ctx: Any) -> Any:
    """The interaction part: the seat's own from its first decision on, before its specialist has spoken."""
    return getattr(ctx, "csi_interact", None) or port.part(ctx)


def _mem(ctx: Any) -> dict[str, Any]:
    """turns: our own turns on which a win was held; setups: a set-up; risks: the chance of an answer on each of those turns."""
    return ctx.memory.__dict__.setdefault(MEM, {"turns": [], "setups": [], "risks": [], "go": None, "hold": None})


def _now(ctx: Any) -> tuple:
    return ctx.view.turn, str(ctx.view.active_player or ""), bool(ctx.view.my_turn)


def held(ctx: Any) -> dict[str, Any] | None:
    """What was decided about the win of this turn: {"cards", "sources", "why", "kind", ...}; None: nothing is held."""
    got = ctx.memory.__dict__.get(MEM)
    h = got["hold"] if got else None
    return h if h is not None and h["at"] == _now(ctx) else None


def still(ctx: Any) -> dict[str, Any] | None:
    """The win held on this turn, or on our last one while the others take theirs: its cards are kept until we can go for it again."""
    got = ctx.memory.__dict__.get(MEM)
    h = held(ctx) or (got["hold"] if got else None)
    if h is None or h["at"] == _now(ctx):
        return h
    return h if h["kind"] == "win" and not ctx.view.my_turn and int(ctx.view.turn or 0) - int(h["at"][0] or 0) <= 1 else None


def waits(ctx: Any) -> bool:
    """A win is held at this moment, on what is still so. When something that matters has changed, it is weighed again where it is found again."""
    h = held(ctx)
    return h is not None and h["kind"] == "win" and h["matters"] == _matters(ctx)


def kept(ctx: Any) -> tuple[str, ...]:
    """The permanents whose mana a held win needs, for the book of payments (ledger.py), until our next turn is over."""
    got = ctx.memory.__dict__.get(MEM)
    h = got["hold"] if got else None
    return tuple(sorted(h["sources"])) if h is not None and int(ctx.view.turn or 0) - int(h["at"][0] or 0) <= 1 else ()


def record(ctx: Any) -> dict[str, Any] | None:
    got = ctx.memory.__dict__.get(MEM)
    if not got:
        return None
    h, out = held(ctx), {"pace": of(ctx)}
    if h is not None:
        out |= {"held": h["kind"], "why": h["why"], "cards": sorted(h["cards"]), "risk": h["risk"], "own_turns": len(got["turns"])}
    elif got["go"] and got["go"][0] == _now(ctx):
        out |= {"goes": got["go"][1]}
    return out if len(out) > 1 else None


def _matters(ctx: Any) -> tuple:
    v = ctx.view
    return (tuple(sorted(h.name for h in v.hand)), tuple(sorted(str(p.id) for p in v.me.battlefield)), tuple(sorted(str(p.id) for p in v.me.battlefield if p.tapped)),
            tuple((o.name, int(o.hand_size or 0), sum(not p.tapped for p in o.battlefield), len(o.battlefield)) for o in v.opponents if getattr(o, "alive", True)))


# ---- a win was found: now, or held ------------------------------------------------------------------------------------------------------------------------

def holds(ctx: Any, cards: Iterable[str], *, chance: float = 1.0, beside: Callable[[str], bool] | None = None, covered: str = "",
          sources: Iterable[str] = ()) -> bool:
    """Whether the win just found is held. ``cards``: what it is made of, by name; ``chance``: that it works when nobody answers; ``beside(cost)``: whether this
    mana can be paid and the win still goes; ``covered``: the shield it already goes behind; ``sources``: permanents whose mana it needs to be there."""
    pace = of(ctx)
    if not pace:
        return False
    mem = _mem(ctx)
    if mem["go"] and mem["go"][0] == _now(ctx):
        return False                                    # begun, or found good to go: it is not thought over in the middle
    part = _part(ctx)
    facts = part.against_win(ctx)
    if facts is None:
        return False
    ours = {h.name for h in ctx.view.hand} | {p.name for p in ctx.view.me.battlefield}
    pieces = frozenset(c for c in cards if c in ours)
    why = "as fast as it can" if pace == "fast" else _must(ctx, part, facts, pieces, mem)
    if not why:
        covered = covered or part.covered_by(ctx, pieces, beside or (lambda _cost: False))
        why = f"behind {covered}" if covered else ""
    n = _before(ctx, mem["turns"])
    if not why and n >= (TURBO_BOUND if _turbo(ctx) else BOUND[pace]):
        why = f"held for {n} of our turns already"
    wait = ""
    if not why:
        why, wait = (_shielded if pace == "shielded" else _patient)(ctx, part, facts, pieces, mem, chance)
    if not wait:
        mem["go"], mem["hold"] = (_now(ctx), why), None
        return False
    keep = {str(p.id) for p in ctx.view.me.battlefield if p.name in pieces and not p.is_land or _once(p)} | {str(s) for s in sources}
    mem["hold"] = {"at": _now(ctx), "kind": "win", "cards": pieces, "sources": frozenset(keep), "why": wait, "risk": facts["risk"], "pace": pace, "matters": _matters(ctx)}
    _count(ctx, mem["turns"], mem["risks"], facts["risk"])
    return True


def _count(ctx: Any, turns: list, risks: list | None = None, risk: float = 0.0) -> None:
    if ctx.view.my_turn and ctx.view.turn not in turns:
        turns.append(ctx.view.turn)
        if risks is not None:
            risks.append(risk)


def _before(ctx: Any, turns: list) -> int:
    """The own turns already given away, this one not counted."""
    return sum(t != ctx.view.turn for t in turns)


def _must(ctx: Any, part: Any, facts: dict, pieces: frozenset, mem: dict) -> str:
    """Why the win goes now whatever the pace; "" where it may wait."""
    if facts["risk"] < LITTLE:
        return "nobody can answer it"
    if leaves := _passing(ctx):
        return leaves
    if _turbo(ctx) and ctx.view.my_turn and int(ctx.view.turn or 0) == TURBO_TURN:
        return "a turbo deck tries by its third turn"
    if lost := part.beaten(ctx, pieces):
        return lost
    return danger(ctx, pieces, mem)


def _turbo(ctx: Any) -> bool:
    from .decks import new_deck_of
    return new_deck_of((getattr(ctx, "csi_deck", None) or ((), ()))[1] or ()) == TURBO


def _shielded(ctx: Any, part: Any, facts: dict, pieces: frozenset, mem: dict, chance: float) -> tuple[str, str]:
    """(why it goes, "") or ("", why it waits): by the chance that protection is there and paid within the turns we give it."""
    in_hand, left, search = part.cover_ahead(ctx, pieces)
    turns = max(1, BOUND["shielded"] - _before(ctx, mem["turns"]))
    if in_hand and _more_mana(ctx):
        get, how = 1.0, "the protection in hand is payable next turn"
    elif search:
        get, how = .9, "a search brings protection"
    else:
        library = max(1, int(ctx.view.me.library_size or 1))
        get, how = 1.0 - (1.0 - min(1.0, left / library)) ** turns, f"{left} cards of our library protect it"
    now, later = 1.0 - facts["risk"], 1.0 - facts["later"] * (1.0 - get * (1.0 - RESIDUE))
    if chance * (later - now) <= BETTER:
        return f"waiting for a shield does not better its chance ({now:.0%} now, {later:.0%} later)", ""
    return "", f"held for a shield: {', '.join(facts['who'])} may answer it ({now:.0%} now, {later:.0%} behind one); {how}"


def _patient(ctx: Any, part: Any, facts: dict, pieces: frozenset, mem: dict, chance: float) -> tuple[str, str]:
    risk, seen = facts["risk"], [r for t, r in zip(mem["turns"], mem["risks"]) if t != ctx.view.turn]
    if risk <= LOW:
        return f"the others are low: {facts['cards']} cards among those who could answer", ""
    if not facts["open"]:
        return "the others are tapped out", ""
    if seen and risk <= max(seen) - SPENT:
        return f"the others have spent their answers ({max(seen):.0%}, now {risk:.0%})", ""
    if len(seen) >= 2 and risk >= min(seen) - BETTER:
        return f"waiting no longer betters its chance ({min(seen):.0%} against {risk:.0%} answered)", ""
    return "", f"held until the others are low: {', '.join(facts['who'])} hold {facts['cards']} cards, {facts['open']} with mana up ({risk:.0%} answered now)"


def _more_mana(ctx: Any) -> bool:
    from .tax_ways import mana
    now, later = mana(ctx)
    return later > now


# ---- what does not wait ------------------------------------------------------------------------------------------------------------------------------------
ENDS = re.compile(r"at the beginning of (?:the|your|each) (?:next )?end step, (?:sacrifice|exile|return) (?:\{this\}|it|this|that)", re.I)
ONCE = re.compile(r"(?:sacrifice (?:\{this\}|this)|remove (?:a|an|one) [\w-]+ counter)[^:]*: add |doesn't untap during your untap step", re.I)
HITS = re.compile(r"(?:destroy|exile|gain control of|return|tap) (?:up to one |another )?target (?:nonland |noncreature |attacking )?(creature|artifact|enchantment|permanent|planeswalker)", re.I)
EMPTIES = re.compile(r"(?:each (?:player|opponent)|target (?:player|opponent)) discards?\b", re.I)
LOOKS = re.compile(r"scry|draw|reveal the top|look at the top", re.I)        # an ability that only looks for more cards: it starts nothing
GIVES = re.compile(r"\bto (?:discard|sacrifice)\b|^discard\b|^sacrifice\b", re.I)
CHANNEL = re.compile(r"channel|discard (?:\{this\}|this card)", re.I)
YARD = re.compile(r"exile (?:all cards from )?(?:target player's|target opponent's|each opponent's|all) graveyards?|exile all graveyards", re.I)


def _said(p: Any) -> list[str]:
    return [re.sub(r"<[^>]+>", " ", str(r)) for r in p.rules or (getattr(p, "card", None) or {}).get("rules") or ()]


def _once(p: Any) -> bool:
    """Its mana is there once: it is sacrificed for it, or stays tapped after it."""
    return any(ONCE.search(r) for r in _said(p)) or "Treasure" in p.name


def _passing(ctx: Any) -> str:
    """What of this win is gone by our next turn: mana that floats, Underworld Breach, a turn that ends with our loss."""
    if held(ctx) is None and sum(resources.floating(ctx).values()):      # (what floats after we chose to wait was made for something else)
        return "the mana that floats does not wait"
    p = next((p for p in ctx.view.me.battlefield if any(ENDS.search(r) for r in _said(p))), None)
    if p is not None:
        return f"{p.name} does not stay until our next turn"
    yard = {str(g.get("name")) for g in ctx.view.me.graveyard or [] if isinstance(g, dict)}
    return "the extra turn ends with our loss" if "Final Fortune" in yard else ""       # (as interact/protect.py reads it)


def danger(ctx: Any, pieces: frozenset, mem: dict | None = None) -> str:
    """Why a piece may be gone when we wait: a spell or ability is, or was, aimed at it, or a permanent of an opponent takes such a card whenever its
    controller likes."""
    v, mem = ctx.view, mem if mem is not None else _mem(ctx)
    if mem.get("aimed") and mem["aimed"] in pieces:
        return f"{mem['aimed']} was aimed at"
    mine = {p.name: p for p in v.me.battlefield if p.name in pieces and not p.is_land}
    in_hand = pieces & {h.name for h in v.hand}
    yard = pieces & {str(g.get("name")) for g in v.me.graveyard or [] if isinstance(g, dict)}
    for o in v.opponents:
        for p in o.battlefield if getattr(o, "alive", True) else ():
            for r in _said(p):
                cost, colon, does = r.partition(":")
                if not colon or "{T}" in cost and p.tapped or CHANNEL.search(cost):
                    continue                                # a trigger or a rule that stands: the board after it is the one we see; a channel land in play does nothing
                if in_hand and EMPTIES.search(does):
                    return f"{p.name} takes cards from our hand"
                if yard and YARD.search(does):
                    return f"{p.name} empties our graveyard"
                hit = HITS.search(does)
                n = next((n for n, x in sorted(mine.items()) if hit and _is(x, hit[1].lower())), None)
                if n is not None and "you control" not in does[hit.end():hit.end() + 14]:        # type: ignore[union-attr]
                    return f"{p.name} can take {n}"
    return ""


def _is(p: Any, kind: str) -> bool:
    return kind == "permanent" or kind == "creature" and p.is_creature or kind.capitalize() in ((p.card or {}).get("types") or ())


def note(ctx: Any) -> None:
    """At every prompt while a win is held: an opposing spell or ability on the stack that is aimed at a piece of it."""
    got = ctx.memory.__dict__.get(MEM)
    if not got or got["hold"] is None or not ctx.view.stack:
        return
    mine = {str(p.id): p.name for p in ctx.view.me.battlefield if p.name in got["hold"]["cards"]}
    for it in ctx.view.stack:
        if (it.get("controller") or it.get("owner")) != ctx.view.me.name:
            for t in it.get("targets") or []:
                if isinstance(t, dict) and str(t.get("id")) in mine:
                    got["aimed"] = mine[str(t["id"])]


# ---- a set-up that would take the mana of an answer ----------------------------------------------------------------------------------------------------------

def holds_setup(ctx: Any, cards: Iterable[str], beside: Callable[[str], bool]) -> bool:
    """Whether a set-up (no win this turn) gives way to the answer we hold: not under ``fast``, not where both can be paid, and SETUPS turns of a game at most."""
    pace = of(ctx)
    if pace in ("", "fast") or not ctx.view.my_turn or _turbo(ctx):
        return False
    mem = _mem(ctx)
    answers = _part(ctx).worth_keeping(ctx)
    if not answers or _before(ctx, mem["setups"]) >= SETUPS or any(beside(cost) for _w, _n, cost in answers):
        return False
    _w, name, cost = answers[0]
    mem["hold"] = {"at": _now(ctx), "kind": "set_up", "cards": frozenset(cards) & {h.name for h in ctx.view.hand}, "sources": frozenset(), "need": cost, "pace": pace,
                   "why": f"the set-up waits: {name} stays payable", "risk": None, "matters": _matters(ctx)}
    _count(ctx, mem["setups"])
    return True


# ---- while it is held -----------------------------------------------------------------------------------------------------------------------------------

def spare(ctx: Any, need: str = "") -> Callable[[str], bool]:
    """Whether mana that the held win does not need, and that is there again next turn, pays a cost, beside ``need``."""
    h = held(ctx) or {"sources": frozenset()}
    free = [s for s in resources.read(ctx) if str(s.id).partition(":")[0] not in h["sources"]]
    return lambda cost: resources.pay(str(cost or "") + need, free, None) is not None


def guard(player: Any, ctx: Any) -> list:
    """While a win is held: none of its cards is cast or used for something else, no spell spends its one-shot mana, none throws our hand away, and what we
    put down leaves the mana of the answer we hold (``patient``, and a set-up that waits for one). Behind ``shielded`` protection is looked for."""
    h = still(ctx)
    if h is None:
        return []
    out = [] if h["kind"] != "win" or h["pace"] != "shielded" else _part(ctx).seek_cover(ctx, h["cards"], spare(ctx))
    if ctx.kind == "target":
        return out + _spared(player, ctx, h)
    if ctx.kind == "priority" and h["kind"] == "win" and (ctx.view.stack or not ctx.view.my_turn):
        return out + _unspent(player, ctx, h)
    if ctx.kind != "priority" or ctx.view.stack or not ctx.view.my_turn:
        return out
    need = h.get("need", "")
    if h["pace"] == "patient" and not need:
        need = next((cost for _w, _n, cost in _part(ctx).worth_keeping(ctx, 9.0)), "")
    can, sought = spare(ctx, need), {str(r.action.get("choice")) for r in out}
    for c in ctx.choices or []:
        name, key = str(c.get("name") or ""), choice_key(c)
        if c.get("action") == "land" or str(key) in sought:
            continue
        card = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
        cost = str(c.get("mana_cost") or card.get("mana_cost") or "")
        uses = [str(t) for t in c.get("playable_abilities") or [] if not str(t).startswith("Cast ")] if c.get("action") == "activate" else []
        if uses:
            looks = any(LOOKS.search(t) and "{T}" not in t.partition(":")[0] and "acrifice" not in t.partition(":")[0] for t in uses)
            pays = any(can("".join(re.findall(r"\{[^}T]+\}", t.partition(":")[0]))) for t in uses)
            why = f"{name} belongs to the win we hold" if name in h["cards"] and not looks else \
                f"{name} is there once" if any(str(p.id) in h["sources"] and p.name == name for p in ctx.view.me.battlefield) and not looks else \
                f"{name} would take mana that is kept" if not pays else ""
        elif name in h["cards"]:
            why = f"{name} belongs to the win we hold"
        elif h["cards"] and re.search(r"discards? (?:your|their|his or her) hand|discards? [\w ]+ at random|each player (?:discards|shuffles)", " ".join(str(r) for r in card.get("rules") or ()), re.I):
            why = f"{name} would throw the win we hold away"
        elif resources.parse(cost).total and "X" not in cost and not can(cost):
            why = f"{name} would take " + ("the mana of the answer we hold" if need and spare(ctx)(cost) else "mana that the win we hold needs")
        else:
            why = ""
        if why:
            out.append(player.csi.rec({"choice": key}, -1000.0, f"{why} ({h['why'].partition(':')[0]})", csi_level=2, any_payment=True))
    return out


def _unspent(player: Any, ctx: Any, h: dict) -> list:
    """Over a stack or on their turn: no card of the win answers or draws, unless an opponent is about to win and nothing else stops it."""
    own = [c for c in ctx.choices or [] if c.get("action") == "cast" and str(c.get("name") or "") in h["cards"]]
    if not own or _part(ctx).beaten(ctx, h["cards"]):
        return []
    return [player.csi.rec({"choice": choice_key(c)}, -1000.0, f"{c['name']} belongs to the win we hold", csi_level=2) for c in own]


def _spared(player: Any, ctx: Any, h: dict) -> list:
    """What we discard, sacrifice or put away is no card of the win we hold, while there is another."""
    if not GIVES.search(ctx.req.message or ""):
        return []
    own = {str(p.id) for p in ctx.view.me.battlefield} | {str(x.id) for x in ctx.view.hand}
    of_it = [c for c in ctx.choices or [] if str(c.get("name") or "") in h["cards"] and str(choice_key(c)) in own]
    if not of_it or len(of_it) == len(ctx.choices):
        return []
    return [player.csi.rec({"choice": choice_key(c)}, -1000.0, f"{c['name']} belongs to the win we hold", csi_level=2) for c in of_it]


def silent(recs: list, vetoes: list) -> list:
    """The recommendations without the steps of a line (level 1) that the held win's own guard forbids: a line's executor does not know that it waits."""
    from .arbiter import level_of
    no = {str(r.action.get("choice")) for r in vetoes if r.score < 0}
    return [r for r in recs if not (r.score > 0 and level_of(r) <= 1 and str(r.action.get("choice")) in no)] if no else recs


# ---- the ways the winning modules ask ------------------------------------------------------------------------------------------------------------------------

def names_of(route: Any) -> set[str]:
    """Every card a route of the win search casts, uses, finds or gives up, and what pays for it once."""
    out: set[str] = set()
    for s in route.steps:
        act = getattr(s, "act", None)
        out |= {str(x) for x in (s.name, s.give, *(s.picks or ()), getattr(act, "name", ""), getattr(act, "untap_name", "")) if x}
    return out


def beside_route(ctx: Any, pos: Any, prove: Callable[[Any], Any]) -> Callable[[str], bool]:
    """``beside`` for a position of the win search: the win is still found with the sources that pay this cost tapped."""
    from dataclasses import replace

    def paid(cost: str) -> bool:
        got = resources.pay(cost, resources.read(ctx), resources.floating(ctx))
        if got is None:
            return False
        ids = {str(s.id).partition(":")[0] for s, _colour in got.taps}
        p = pos.copy()
        p.bf = [replace(x, tapped=True) if str(x.id) in ids else x for x in p.bf]
        return prove(p) is not None
    return paid


def daring(ctx: Any, chance: float) -> bool:
    """Under ``fast`` a win that may fail is tried as soon as its chance passes the owner's bar."""
    return of(ctx) == "fast" and chance >= choice.LEAST_CHANCE


__all__ = ["PACES", "beside_route", "danger", "daring", "guard", "held", "holds", "holds_setup", "kept", "names_of", "note", "of", "record", "silent", "spare", "still", "waits"]
