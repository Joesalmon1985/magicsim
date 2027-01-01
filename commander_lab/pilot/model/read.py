"""``read(request) -> State``. Every fact about the game enters the pilot here, from what the seat may see."""

from __future__ import annotations

import re
from collections import Counter as Bag
from dataclasses import dataclass, field
from dataclasses import replace as fresh_copy          # a Card keeps what it worked out once: that must not be handed on
from functools import lru_cache
from typing import Any

from ..cards import called, find
from ..cards.card import Card
from ..cards.text import effects_said
from ..cards.vocabulary import Ability, BecomeCopy, Effect, EntersAsCopy, Grant, Unsaid
from .enter import differing, of_kind
from .guard import shown
from .rules import still_in
from .state import Assault, Item, Ref, Side, State, Thing, replace

_IMPRINT = re.compile(r"\[Imprinted card - (.+?)\]")
_COMES_AS = re.compile(r"Use effect of (.+?)\?")          # asked while a card of ours enters that may be a copy
_TYPE = "Chosen type: "
_COLOUR = "Chosen color: "
_CHIEF = re.compile(r"Commander (?:did (\d+) combat damage to player (.+?)\.|\d+ times? played)")
_LETTERS = {"White": "W", "Blue": "U", "Black": "B", "Red": "R", "Green": "G"}
HIDDEN = "Face Down"                                       # how the engine lists a card that lies turned over: that is not its name
EARLY = ("UNTAP", "UPKEEP", "DRAW", "PRECOMBAT_MAIN")        # in this order; after any later step they belong to another turn
_PLAYED = re.compile(r"Commander (\d+) times? played")


@dataclass(frozen=True)
class Knowledge:
    """What must be remembered between prompts. Turn facts end when the turn does; the deck and casts last the game."""
    deck: Bag = field(default_factory=Bag)
    commanders: tuple[str, ...] = ()
    turn: tuple[int, str] = (0, "")                    # round and player: the end of the facts below
    step: str = ""                                     # the last one seen
    nth: int = 0                                       # of the turns this player has in this round: an extra one bears the same number
    turns: tuple[bool, ...] = ()                       # extra turns that come to us, as in State
    last_turn: bool = False
    owed: tuple[str, ...] = ()
    promised: int = 0                                  # cards to draw in the upkeep of the turn to come
    bound: str = ""                                    # floating mana that may be spent on some things only: the engine does not show which
    casts: int = 0
    creature_casts: int = 0
    table_casts: int = 0
    other_casts: tuple[Card, ...] = ()
    our_casts: tuple[Card, ...] = ()
    grants: tuple[Grant, ...] = ()
    commander_casts: tuple[tuple[str, int], ...] = ()
    top: tuple[str, ...] = ()                          # we put these on top; ends with the next shuffle or draw
    hit: frozenset[str] = frozenset()                  # opponents our creatures dealt combat damage to
    coming: int = 0                                    # cards set aside this turn that come to our hand at its end
    convokes: bool = True
    cards: tuple[tuple[str, str], ...] = ()            # id and printed name of every card of ours seen so far, whatever it looks like now
    comes: str = ""                                    # the card of ours that was asked whether it comes as a copy
    lent: frozenset[str] = frozenset()                 # cards in exile that the engine let us play this turn
    used: frozenset[str] = frozenset()                 # permanents whose ability for once a turn was used
    levels: tuple[str, ...] = ()                      # a Class of ours, once for each level we bought: the board does not show that either
    hosts: tuple[tuple[str, str], ...] = ()            # an Aura or Equipment of ours, and what it was put on: the board does not show it
    guests: tuple[tuple[str, str], ...] = ()           # id of what is ours for this turn only, and where it goes then

    def at(self, round: int, active: str, step: str = "", me: str = "") -> "Knowledge":
        same = self.turn == (round, active)
        if same and not (self.step and step in EARLY and self.step not in EARLY[:EARLY.index(step) + 1]):
            return self if step in ("", self.step) else replace(self, step=step, bound="")
        ours = active == me                            # what was owed is paid by now, or the game is lost
        return replace(self, step=step, nth=self.nth + 1 if same else 0, turns=self.turns[1:] if ours else self.turns, last_turn=ours and self.turns[:1] == (True,),
                       owed=() if ours else self.owed, promised=0, bound="", turn=(round, active), casts=0, creature_casts=0, table_casts=0, other_casts=(), our_casts=(), grants=(), coming=0, hit=frozenset(), used=frozenset(), guests=(), lent=frozenset())


def remember(req: Any, known: Knowledge) -> Knowledge:
    """The name printed on each card of ours, from the first time we see it: later it may be a copy, turned over or face down. An id
    stays the same in every zone. What we first see as a copy is the card the engine names with it, else the one that was asked before whether
    it comes as one; if none was, it keeps no name: which card it is we do not know."""
    names = dict(known.cards)
    asked = _COMES_AS.search(str(getattr(req, "message", "") or ""))
    if asked and called(asked.group(1)) in known.deck:
        known = replace(known, comes=called(asked.group(1)))
    for p in req.observation.get("board") or []:
        for zone in ("hand", "graveyard", "battlefield", "exile") if isinstance(p, dict) and p.get("is_you") else ():
            for c in p.get(zone) or []:
                if isinstance(c, dict) and c.get("id") and c.get("name") and not c.get("copy") and not c.get("token") and not str(c["name"]).startswith(HIDDEN):
                    names.setdefault(str(c["id"]), called(str(c["name"])))
                elif isinstance(c, dict) and c.get("copy") and not c.get("token") and str(c.get("id")) not in names:
                    if called(str(c.get("original_card"))) in known.deck:              # the engine says so
                        names[str(c["id"])] = called(str(c["original_card"]))
                    elif known.comes:
                        names[str(c["id"])] = known.comes
                        known = replace(known, comes="")
    if known.comes and req.action_type == "GAME_SELECT":                     # it came as itself, or not at all
        known = replace(known, comes="")
    return replace(known, cards=tuple(names.items())) if len(names) > len(known.cards) else known


def read(req: Any, known: Knowledge) -> State:
    """The position a DecisionRequest shows."""
    obs = req.observation
    known = known.at(req.turn or 0, req.active_player or "", req.step or "", req.player_name)
    board = [p for p in obs.get("board") or [] if isinstance(p, dict)]
    mine = next((p for p in board if p.get("is_you")), {"name": req.player_name, "life": 40})
    me = _side(mine, known.commanders)
    hand = tuple(_thing(c, known.commanders) for c in mine.get("hand") or obs.get("your_hand") or [])
    legal = getattr(req, "legal", None)
    offered = {str(c.get("id")) for c in legal.choices if str(c.get("name")).startswith(f"{HIDDEN}: ")} if legal else set()
    if offered:                                                              # what we may cast we have been shown
        me = replace(me, exile=tuple(replace(t, card=find(t.card.name.removeprefix(f"{HIDDEN}: "))) if t.id in offered else t for t in me.exile))
    below = list(obs.get("stack") or [])
    stack = tuple(_item(s, len(below) - k, me.name) for k, s in enumerate(below))
    here = {t.card.name: t for t in me.battlefield}
    stack = tuple(replace(i, thing=here.get(i.card.name)) if i.mine and not i.is_spell else i for i in stack)
    printed = dict(known.cards)
    me = replace(me, battlefield=_for_now(me.battlefield, {str(c.get("id")) for c in mine.get("battlefield") or [] if c.get("copy")}, printed, dict(known.guests)))
    if known.levels:
        me = replace(me, battlefield=tuple(levelled(t, known.levels) for t in me.battlefield))
    if known.hosts:
        there, hosts = {t.id for t in me.battlefield}, dict(known.hosts)
        me = replace(me, battlefield=tuple(replace(t, attached=hosts[t.id]) if hosts.get(t.id) in there else t for t in me.battlefield))
    copies = {str(c.get("id")) for c in mine.get("battlefield") or [] if c.get("copy")} - set(printed)     # which card of ours it is, is not shown
    seen = Bag(printed.get(t.id, t.card.name) for zone in (hand, me.battlefield, me.graveyard, me.command, me.exile) for t in zone
               if not t.token and t.id not in copies)
    # ours by its id wherever it lies open: given away, taken, a copy by now. Face down it may be any
    seen.update(printed[str(c.get("id"))] for p in board if not p.get("is_you") for zone in ("battlefield", "graveyard", "exile", "hand") for c in p.get(zone) or []
                if isinstance(c, dict) and str(c.get("id")) in printed and not str(c.get("name")).startswith("Face Down"))
    seen.update(i.card.name for i in stack if i.mine and i.is_spell)
    left_over = known.deck - seen
    unseen = frozenset(left_over)
    pool = "".join(c * int(n) for c, n in (mine.get("mana_pool") or {}).items() if c in "WUBRGC")
    bound = "".join(sorted((Bag(known.bound) & Bag(pool)).elements()))
    pool = "".join((Bag(pool) - Bag(bound)).elements())
    shown = obs.get("shown_hands") or {}
    others = tuple(replace(s, known_hand=tuple(find(str(n)) for n in shown.get(s.name, ())))
                   for s in (_side(p, ()) for p in board if not p.get("is_you")))
    casts = dict(known.commander_casts)
    for p in mine.get("battlefield") or []:                                  # the engine counts for us while it is in play
        for m in (_PLAYED.search(str(r)) for r in p.get("rules") or []):
            if m:
                casts[called(p["name"])] = max(casts.get(called(p["name"]), 0), int(m.group(1)))
    state = State(me=me, hand=hand, others=others, stack=stack, pool="".join(sorted(pool)), bound=bound, round=req.turn or 0,
                 active=req.active_player or "", step=req.step or "", lands_played=int(obs.get("land_drops_used") or 0),
                 casts=known.casts, creature_casts=known.creature_casts, table_casts=known.table_casts, other_casts=known.other_casts,
                 commander_casts=tuple(sorted(casts.items())), unseen=unseen, more=tuple(sorted((n, k - 1) for n, k in left_over.items() if k > 1)), top=tuple(n for n in known.top if n in unseen),
                 grants=known.grants, colours="".join(c for c in "WUBRG" if any(c in find(n).identity for n in known.commanders)),
                 convokes=known.convokes, lent=known.lent, used=tuple(sorted(known.used)), lost=me.life <= 0,
                 turns=known.turns, last_turn=known.last_turn, owed=known.owed, promised=known.promised, nth=known.nth, combat=_combat(obs.get("combat") or []))
    left = still_in(state)                                                   # the engine goes on showing who has lost; the model does not
    return state if left == others else replace(state, others=left)


def _for_now(field: tuple[Thing, ...], copies: set[str], printed: dict[str, str], guests: dict[str, str]) -> tuple[Thing, ...]:
    """What is there, or is a copy, for this turn only. A copy by its own ability becomes itself again; one that entered as a copy stays it."""
    return tuple(replace(t, until=guests.get(t.id, ""), again=find(printed[t.id]) if t.id in copies and t.id in printed and _turns_into(find(printed[t.id])) else None)
                 if t.id in guests or t.id in copies else t for t in field)


@lru_cache(maxsize=None)
def _turns_into(card: Card) -> bool:
    return any(isinstance(e, BecomeCopy) for a in card.abilities for e in a.effects)


def _combat(groups: list[dict]) -> tuple[Assault, ...]:
    def refs(things: list[dict] | None) -> tuple[Ref, ...]:
        return tuple(Ref(str(t.get("id")), called(str(t.get("name")))) for t in things or ())
    return tuple(Assault(a, str(g.get("defending")), refs(g.get("blockers"))) for g in groups for a in refs(g.get("attackers")))


def _side(p: dict, commanders: tuple[str, ...]) -> Side:
    def zone(name: str) -> tuple[Thing, ...]:
        return tuple(_thing(c, commanders, name == "battlefield") for c in p.get(name) or [] if isinstance(c, dict) and c.get("name"))
    command = tuple(Thing(f"command:{n}", find(n), commander=True) for n in p.get("commanders") or [])
    return Side(name=str(p.get("name")), life=int(p.get("life") or 0), hand_size=int(p.get("hand_size") or 0),
                library_size=int(p.get("library_size") or 0), battlefield=zone("battlefield"), graveyard=zone("graveyard"),
                exile=zone("exile"), command=command, id=str(p.get("name")))              # the engine shows no id of a player


def _thing(c: dict, commanders: tuple[str, ...], in_play: bool = False) -> Thing:
    rules = tuple(str(r) for r in c.get("rules") or ())
    card = _card(c, rules)
    if c.get("copy") and c.get("original_card"):
        card = _copied(card, called(str(c["original_card"])))
    if in_play and c.get("modified") and not rules:                                        # Darksteel Mutation, and the like
        card = _bare(card)
    if not card.is_creature and _int(c.get("power")) is not None:
        card = _alive(card)
    if in_play and card.is_creature and c.get("power") is None and "tapped" in c:         # it came back without that type
        card = _no_creature(card)
    imprint = next((m.group(1) for r in rules for m in [_IMPRINT.search(r)] if m), "")
    named = next((r.removeprefix(_TYPE) for r in rules if r.startswith(_TYPE)), "")
    card = of_kind(card, named) if named else card
    chosen = next((_LETTERS.get(r.removeprefix(_COLOUR), "") for r in rules if r.startswith(_COLOUR)), "")
    card, lent = _lent(card) if in_play and c.get("modified") and not c.get("copy") and not c.get("token") else (card, ())
    return Thing(str(c.get("id")), card, of_type=named, tapped=bool(c.get("tapped")), sick=bool(c.get("summoning_sick")),
                 counters=tuple(sorted((str(k), int(n)) for k, n in (c.get("counters") or {}).items())),
                 imprint="".join(sorted(find(imprint).colours)) if imprint else chosen, token=bool(c.get("token")),
                 commander=card.name in commanders and not c.get("copy"), power=_int(c.get("power")), toughness=_int(c.get("toughness")),
                 given=lent, shield=shown(rules) if in_play else frozenset(), dealt=_dealt(rules) if in_play else None)


@lru_cache(maxsize=None)
def _lent(card: Card) -> tuple[Card, tuple[Ability, ...]]:
    """The card without the abilities that its own text does not give, and those: what it wears may be taken off and given to another."""
    own = find(card.name)
    if card is own or not own.types:                                                       # described by hand, or no text of it to compare
        return card, ()
    printed = {(a.cost, a.extra, a.effects) for a in own.abilities}
    lent = tuple(a for a in card.abilities if (a.cost, a.extra, a.effects) not in printed)
    return (fresh_copy(card, abilities=tuple(a for a in card.abilities if a not in lent)), lent) if lent else (card, ())


def _dealt(rules: tuple[str, ...]) -> tuple[tuple[str, int], ...] | None:
    """The engine writes it on the commander itself, whoever has it now."""
    said = [m for r in rules if (m := _CHIEF.match(r))]
    return tuple(sorted((m[2], int(m[1])) for m in said if m[2])) if said else None


def _card(c: dict, rules: tuple[str, ...]) -> Card:
    plain = tuple(r for r in rules if not r.startswith(("Commander ", "[", _TYPE, _COLOUR)))
    return find(str(c["name"]), plain, str(c.get("mana_cost") or ""), c.get("power"), c.get("toughness"), land=bool(c.get("is_land")))


@lru_cache(maxsize=None)
def _copied(card: Card, by: str) -> Card:
    """What entered as a copy is that card but for what its own words say: a Vehicle and no creature, or an artifact besides."""
    but = next((e.but for e in find(by).enters if isinstance(e, EntersAsCopy)), None)
    return differing(card, but) if but is not None and by != card.name else card


@lru_cache(maxsize=None)
def _no_creature(card: Card) -> Card:
    """What the engine shows without power is no creature, whatever is printed: an Enduring one that died, a god without devotion."""
    return fresh_copy(card, types=card.types - {"Creature"}, power=None, toughness=None)


@lru_cache(maxsize=None)
def _bare(card: Card) -> Card:
    """It has lost all its abilities: the engine shows none of its rules."""
    return fresh_copy(card, abilities=(), static=(), triggers=(), keywords=frozenset())


@lru_cache(maxsize=None)
def _alive(card: Card) -> Card:
    """A land, or another permanent, that is a creature too."""
    return fresh_copy(card, types=card.types | {"Creature"})


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _item(s: dict, height: int, me: str) -> Item:
    """The engine gives no id for a stack object: its height from the bottom and its name serve."""
    text = str(s.get("ability_text") or "")
    card = find(str(s.get("source_card") or s.get("name")))
    targets = tuple(Ref(str(t.get("id")), called(str(t.get("name")).removesuffix(" (you)"))) for t in s.get("targets") or [] if isinstance(t, dict))
    return Item(id=f"stack:{height}:{s.get('name')}", card=card, mine=s.get("owner") == me, owner=str(s.get("owner")),
                effects=_effects_of(card, text) if text else (), is_spell=not text, targets=targets,
                loose=bool(text) and "target" not in text.lower())


def _effects_of(card: Card, text: str) -> tuple[Effect, ...]:
    """Which ability this is, by the engine's words for it; else it is said to be unread."""
    said = effects_said(card, text)
    return said if said is not None else (Unsaid(text[:120]),)


def levelled(t: Thing, bought: tuple[str, ...]) -> Thing:
    n = bought.count(t.id)
    return replace(t, counters=(*(c for c in t.counters if c[0] != "level"), ("level", n))) if n else t


def lent_by(req: Any) -> frozenset[str]:
    """Cards in our exile that the list of plays offers to cast or play: something gave us leave. It lists only what can be paid now."""
    mine = next((p for p in req.observation.get("board") or [] if isinstance(p, dict) and p.get("is_you")), {})
    away = {str(c.get("id")) for c in mine.get("exile") or [] if isinstance(c, dict)}
    return frozenset(str(c["id"]) for c in (req.legal.choices or [] if away else []) if str(c.get("id")) in away and any(
        str(a).startswith(("Cast ", "Play ")) for a in c.get("playable_abilities") or ()))


def bind_commanders(state: State, choices: list[dict]) -> State:
    """Commanders in the command zone have no id on the board; the list of plays shows it."""
    ids = {called(str(c.get("name"))): str(c.get("id")) for c in choices if c.get("id")}
    held = {t.id for z in (state.hand, state.me.battlefield, state.me.graveyard) for t in z}
    return state.with_me(command=tuple(replace(t, id=ids[t.card.name]) if t.card.name in ids and ids[t.card.name] not in held else t
                                       for t in state.me.command))
