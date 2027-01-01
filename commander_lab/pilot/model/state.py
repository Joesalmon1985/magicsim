"""The position, and what we may decide in it. Frozen; every change makes a new State."""

from __future__ import annotations

from collections import Counter as Bag
from dataclasses import dataclass, field
from enum import Enum
from functools import cached_property
from typing import Any, TypeVar

from ..cards.card import Card
from ..cards.vocabulary import Ability, Effect, Grant, Static
from ..cards.words_more import FromCommandToo

T = TypeVar("T")

DERIVED = ("statics", "key", "memo", "places", "price", "stands")                 # what a State works out once and must not hand on to its successor


def replace(old: T, **changes: Any) -> T:
    """``dataclasses.replace`` for our plain frozen types, several times faster: the search makes thousands of positions."""
    new = object.__new__(type(old))
    fields = new.__dict__
    fields.update(old.__dict__)
    for name in DERIVED:
        fields.pop(name, None)
    fields.update(changes)
    return new


LIB = "lib:"                                          # id of a card we have not seen yet: "lib:" and its name
FORESEEN = (LIB, "token:", "command:")                # ids of our own making; a commander the engine does not list yet has none either


@dataclass(frozen=True, order=True)
class Ref:
    """An object, always by its id; the name is for people. ``lib:Name``: a card still in the library."""
    id: str
    name: str = ""


LETHAL = 21                                           # of one commander, whatever life is left

UNKNOWN = Ref("unknown", "a milled card")             # one of our graveyard that the plan cannot name yet


@dataclass(frozen=True)
class Thing:
    """A card or permanent in some zone."""
    id: str
    card: Card
    tapped: bool = False
    sick: bool = False                                # came this turn, without haste
    counters: tuple[tuple[str, int], ...] = ()
    imprint: str = ""                                 # colours of the imprinted card
    token: bool = False
    commander: bool = False
    dealt: tuple[tuple[str, int], ...] | None = None  # a commander, whoever has it now: its combat damage so far to each player, who dies of LETHAL
    power: int | None = None                          # as the prompt shows it, else the card's
    toughness: int | None = None
    given: tuple[Ability, ...] = ()                   # activated abilities it has besides those of its card
    attached: str = ""                                # the id of what it is attached to
    holds: tuple[str, ...] = ()                       # names of the cards exiled with it
    of_type: str = ""                                 # the creature type named for it
    until: str = ""                                   # here for this turn only: where it goes at the end of it
    again: Card | None = None                         # a copy for this turn only: the card it is again after it
    shield: frozenset[str] = frozenset()              # what it may not be aimed at by: see guard.py
    fell: bool = False                                # a card in the graveyard that came from the battlefield this turn

    @property
    def ref(self) -> Ref:
        return Ref(self.id, self.card.name)

    def counter(self, kind: str) -> int:
        return dict(self.counters).get(kind, 0)

    def still_needs(self, whom: str) -> int | None:
        """The combat damage with which this commander kills that player; None: it is none."""
        return None if self.dealt is None else LETHAL - dict(self.dealt).get(whom, 0)


@dataclass(frozen=True)
class Side:
    """What is public about one player, us included; our hand is ``State.hand``."""
    name: str
    life: int = 40
    hand_size: int = 0
    library_size: int = 0
    battlefield: tuple[Thing, ...] = ()
    graveyard: tuple[Thing, ...] = ()
    exile: tuple[Thing, ...] = ()
    command: tuple[Thing, ...] = ()
    known_hand: tuple[Card, ...] = ()                 # cards everybody saw go to the hand
    id: str = ""
    lost: bool = False                                # though there is life left: no card to draw, poison

    @cached_property
    def memo(self) -> dict[Any, Any]:
        """As ``State.memo``: who does not change is not asked twice."""
        return {}

    @cached_property
    def stands(self) -> tuple[object, ...]:
        """An opponent in ``State.key``. Which permanents are there, not how many: else the first target looked at stands for all."""
        return (self.life, self.lost, self.library_size, self.hand_size,
                frozenset((t.id, t.card.name, t.tapped, t.counters, t.power, t.toughness) for t in self.battlefield))


@dataclass(frozen=True)
class Item:
    """A spell or ability on the stack."""
    id: str
    card: Card
    mine: bool
    owner: str = ""
    effects: tuple[Effect, ...] = ()                  # an ability's; a spell's come from its card
    is_spell: bool = True
    action: "Action | None" = None                    # ours: holds X, targets and picks
    targets: tuple[Ref, ...] = ()
    is_copy: bool = False                             # made by storm: it goes nowhere when it has resolved
    source: str = ""                                  # an ability's permanent
    zone: str = ""                                    # where a spell was cast from
    thing: Thing | None = None
    free: bool = False                                # no mana was spent
    cause: Thing | None = None                        # what a trigger speaks of: the card discarded, the creature that entered
    trigger: bool = False                             # read from a prompt and not a play of ours: it asks with a voice of its own
    loose: bool = False                               # an ability that names no target: the engine still lists whom it speaks of
    named: tuple[str, ...] = field(default=(), compare=False)          # the ids the engine gives its targets: a spell has another one there than here

    @property
    def way(self) -> str:
        """The key of the way it was cast. One found by another spell and cast for nothing carries that one's play: it has no way of its own."""
        a = self.action
        return a.ability if a is not None and (a.source is None or a.source.name == self.card.name) else ""


@dataclass(frozen=True)
class Assault:
    """One attacker, whom it attacks, and who blocks it."""
    attacker: Ref
    whom: str
    blockers: tuple[Ref, ...] = ()


class Kind(Enum):
    LAND = "land"
    CAST = "cast"
    ACTIVATE = "activate"
    MANA = "mana"                                     # float mana outside a payment
    PASS = "pass"                                     # let the top of the stack resolve; with an empty stack, go on
    ATTACK = "attack"
    BLOCK = "block"
    KEEP = "keep"
    ANSWER = "answer"


@dataclass(frozen=True)
class Spend:
    """Floating mana used."""
    colour: str


@dataclass(frozen=True)
class Tap:
    """A mana ability used while paying. ``feeds`` pays its own mana cost."""
    source: Ref
    ability: int                                      # its place among the permanent's mana abilities
    makes: str
    many: bool = False                                # the permanent has several: the place must be named
    feeds: tuple["Spend | Tap", ...] = ()
    gone: bool = False                                # it gives itself up for this mana
    partner: Ref | None = None                        # a creature tapped for this mana


@dataclass(frozen=True)
class Convoke:
    source: Ref
    pays: str                                         # a colour, or "1"


def meant(r: Ref, t: "Ref | Thing") -> bool:
    """The plan speaks of this very thing: by its id, or by its name if it was found or made after we decided and had none yet."""
    return r.id == t.id or r.id.startswith(FORESEEN) and not t.id.startswith(FORESEEN) and r.name == (t.name if isinstance(t, Ref) else t.card.name)


@dataclass(frozen=True)
class Payment:
    """Exactly how a cost is paid. ``steps`` in the order they are carried out. What is given up or tapped stands here in full,
    whether it made mana or is a price of the play; ``price`` tells them apart."""
    steps: tuple["Spend | Tap | Convoke", ...] = ()
    life: int = 0
    sacrificed: tuple[Ref, ...] = ()
    discarded: tuple[Ref, ...] = ()
    exiled: tuple[Ref, ...] = ()
    returned: tuple[Ref, ...] = ()
    tapped: tuple[Ref, ...] = ()                      # creatures tapped as a cost
    phyrexian: int = 0                                # symbols paid with life

    @cached_property
    def price(self) -> "Payment":
        """Without its mana: what is given up for the play itself, whatever the order it was named in."""
        gone, beside = Bag[Ref](), Bag[Ref]()
        todo = list(self.steps)
        while todo:
            if isinstance(s := todo.pop(), Tap):
                gone.update((s.source,) * s.gone)
                beside.update((s.partner,) if s.partner is not None else ())
                todo += s.feeds
        return replace(self, steps=(), phyrexian=0, sacrificed=tuple((Bag(self.sacrificed) - gone).elements()),
                       tapped=tuple((Bag(self.tapped) - beside).elements()))


NOTHING = Payment()


@dataclass(frozen=True)
class Pick:
    """The answer to a prompt that follows an action. ``what``: "search", "imprint", "enter paying", "name", "colour", "copy",
    "sacrifice", "may", "mode", "order", "target" ... ``of``: the name of the card whose trigger asks; "": the play itself."""
    what: str
    refs: tuple[Ref, ...] = ()
    word: str = ""
    of: str = ""


@dataclass(frozen=True)
class Action:
    """One thing we do, with everything it needs from the start."""
    kind: Kind
    source: Ref | None = None
    ability: str = ""                                 # key in the card's description: "", "pitch", "fetch", "escape"
    mode: tuple[int, ...] = ()
    x: int = 0
    targets: tuple[Ref, ...] = ()
    payment: Payment = NOTHING
    picks: tuple[Pick, ...] = ()

    def pick(self, what: str, of: str | None = None) -> Pick | None:
        """The first answer of this kind; ``of``: only that of this trigger, "" the play's own."""
        return next((p for p in self.picks if p.what == what and (of is None or p.of == of)), None)

    def x_of(self, thing_id: str) -> int:
        """X as this object announced it. Another one that comes along with the play has none, whatever it says of X."""
        return self.x if self.source is not None and self.source.id == thing_id else 0

    def __str__(self) -> str:
        words = [self.kind.value, self.source.name if self.source else "", self.ability]
        if self.x:
            words.append(f"X={self.x}")
        words += ["->"] + [t.name for t in self.targets] if self.targets else []
        words += [f"({p.what}: {', '.join(r.name for r in p.refs) or p.word})" for p in self.picks]
        return " ".join(w for w in words if w)


PASS = Action(Kind.PASS)
UNNAMED = "cards drawn that have no name yet"          # State.stopped, when all else of the effect was carried out


@dataclass(frozen=True)
class Lot:
    """``n`` of ``size`` cards of our hand were given up at random. ``ids``: those of them that have a name and were not used since."""
    ids: frozenset[str]
    size: int
    n: int

    def stays(self, id: str) -> float:
        """The chance that this card was not given up; one that is known to be here still leaves the others fewer places."""
        return max(0, self.size - self.n) / max(1, self.size) if id in self.ids else 1.0


@dataclass(frozen=True)
class State:
    me: Side
    hand: tuple[Thing, ...] = ()
    others: tuple[Side, ...] = ()
    stack: tuple[Item, ...] = ()                      # the top first
    pool: str = ""                                    # floating mana, one letter each, sorted
    bound: str = ""                                   # floats too, but may be spent on some things only: we do not count on it
    round: int = 1
    active: str = ""                                  # whose turn
    step: str = "PRECOMBAT_MAIN"
    lands_played: int = 0
    casts: int = 0                                    # our spells this turn
    creature_casts: int = 0
    table_casts: int = 0                              # everybody's spells this turn: storm
    other_casts: tuple[Card, ...] = ()                # the spells opponents cast this turn
    our_casts: tuple[Card, ...] = ()                  # ours this turn, as far as we saw them: may be fewer than ``casts``
    commander_casts: tuple[tuple[str, int], ...] = ()
    unseen: frozenset[str] = frozenset()              # our cards that are in the library, or face down somewhere
    more: tuple[tuple[str, int], ...] = ()            # of those, how many there are besides the first: basic lands
    top: tuple[str, ...] = ()                         # known cards on top of the library
    used: tuple[str, ...] = ()                        # permanents whose ability "once each turn" was used
    milled: int = 0                                   # cards in our graveyard whose names we cannot know yet
    drawn: int = 0                                    # cards in our hand whose names we cannot know yet
    unsure: bool = False                              # the library holds library_size cards at most, any number as likely: we dug in it for one card
    guessed: bool = False                             # which cards lie in our graveyard is known but for a few of little worth
    grants: tuple[Grant, ...] = ()                    # given until end of turn
    colours: str = ""                                 # of our commanders
    lent: frozenset[str] = frozenset()                # cards of ours in exile that we may play this turn
    convokes: bool = True                             # the engine can be told which creatures to tap
    won: bool = False
    lost: bool = False
    stopped: str = ""                                 # why the model cannot see further: a draw, an unknown effect
    fresh: float = 0.0                                # cards we expect to have drawn at that point
    combat: tuple[Assault, ...] = ()                  # who attacks whom now
    swollen: tuple[tuple[str, int], ...] = ()         # creatures of ours that grew until the end of this turn, by id, and by how much
    hit: frozenset[str] = frozenset()                 # opponents our creatures dealt combat damage to this turn
    chance: float = 1.0                               # that all went as we want it where chance decided: model/chance.py
    luck: tuple[str, ...] = ()                        # what it decided; with any of it nothing is certain
    lots: tuple[Lot, ...] = ()                        # cards given up at random: the hand still shows them all
    turns: tuple[bool, ...] = ()                      # extra turns that come to us, the next first; True: at its end we lose the game
    last_turn: bool = False                           # at the end of this turn we lose the game
    owed: tuple[str, ...] = ()                        # each to be paid in our next upkeep, or we lose; "": it cannot be paid
    promised: int = 0                                 # cards we must draw in the upkeep of the next turn, whoever's it is
    nth: int = 0                                      # of the turns this player has in this round, from 0
    ours_next: bool = False                           # the turn after this one is ours
    prices: tuple[Payment, ...] = field(default=(), compare=False)       # what we paid while something resolved, on the way here

    @property
    def mine(self) -> bool:
        return self.active == self.me.name

    @property
    def turn(self) -> tuple[int, str, int]:
        """Which turn of the game it is. An extra turn has the round and the player of the one before."""
        return self.round, self.active, self.nth

    @property
    def main_phase(self) -> bool:
        return self.mine and self.step in ("PRECOMBAT_MAIN", "POSTCOMBAT_MAIN")

    @property
    def over(self) -> bool:
        """Nothing more can be foreseen. After a draw without names what lies on the stack still resolves; no plan is certain then."""
        return self.won or self.lost or bool(self.stopped) and not (self.stopped is UNNAMED and self.stack)

    @property
    def given_up(self) -> int:
        """How many of the cards the hand shows lie in the graveyard."""
        return sum(lot.n for lot in self.lots)

    @property
    def lent_cards(self) -> tuple[Thing, ...]:
        """Cards in exile that we may play as if they were in our hand."""
        return tuple(t for t in self.me.exile if t.id in self.lent) if self.lent else ()

    @property
    def held(self) -> int:
        """Cards in our hand, with a name or without."""
        return len(self.hand) + self.drawn - self.given_up

    @cached_property
    def statics(self) -> tuple[tuple[Static, str], ...]:
        """Every static in force with its controller's name, collected once."""
        found = [(s, side.name) for side in (self.me, *self.others) for t in side.battlefield for s in t.card.static]
        from .standing import conditional                 # it asks rules, which reads the state
        found += [(s, side.name) for side in (self.me, *self.others) for t in side.command for s in t.card.static if isinstance(s, FromCommandToo)]
        found += conditional(self)
        return tuple(found) + tuple((g.gives, self.me.name) for g in self.grants)

    @cached_property
    def memo(self) -> dict[Any, Any]:
        """Answers to pure questions about this position, kept by those who ask them often."""
        return {}

    @cached_property
    def shared(self) -> dict[Any, Any]:
        """What holds for this position and all that come from it (``replace`` hands it on): answers whose key says all they depend on."""
        return {}

    def like(self, t: Thing) -> Thing:
        """This token without its id: one object for all that are equal, so that hundreds of them can be told apart by it at no cost."""
        known = self.shared.setdefault("like", {})
        if (kept := known.get(id(t))) is None:
            bare = replace(t, id="")
            kept = known[id(t)] = t, known.setdefault(bare, bare)
        return kept[1]

    def thing(self, id: str) -> Thing | None:
        return self.places.get(id, ("", None))[1]

    def zone_of(self, id: str) -> str:
        return self.places.get(id, ("", None))[0]

    @cached_property
    def places(self) -> dict[str, tuple[str, Thing]]:
        """Where each of our cards is; one id is never in two places."""
        me = self.me
        return {t.id: (zone, t) for zone, things in (("exile", me.exile), ("command", me.command), ("graveyard", me.graveyard),
                                                     ("battlefield", me.battlefield), ("hand", self.hand)) for t in things}

    def with_me(self, **changes: object) -> "State":
        return replace(self, me=replace(self.me, **changes))

    @cached_property
    def key(self) -> tuple:
        """Equal for positions that play alike: the order of equal plays does not matter, nor how likely it was to come to them."""
        me = self.me
        return (tuple(sorted(t.id for t in self.hand)),
                tuple(sorted((t.id, t.card.name, t.tapped, t.counters, t.imprint, t.attached, len(t.given), t.until) for t in me.battlefield)), self.used,
                tuple(sorted(t.id for t in me.graveyard)), tuple(sorted(t.id for t in me.command)), len(me.exile),
                me.life, me.library_size, self.top, self.milled, self.drawn, self.unsure, self.pool, self.bound, self.lands_played, self.casts, self.grants,
                tuple(sorted(c.name for c in self.our_casts)),
                tuple((i.id, i.action) for i in self.stack), self.won, self.lost, self.stopped, self.lots, self.turns, self.last_turn, self.owed, self.promised,
                tuple(o.stands for o in self.others))


def spent(pool: str, colour: str) -> str:
    """The pool without one mana of this colour."""
    return pool.replace(colour, "", 1)


def added(pool: str, mana: str) -> str:
    return "".join(sorted(pool + mana))


__all__ = ["Action", "Assault", "Convoke", "FORESEEN", "Item", "Kind", "LIB", "Lot", "NOTHING", "PASS", "Payment", "Pick", "Ref", "Side",
           "Spend", "State", "Tap", "Thing", "UNKNOWN", "UNNAMED", "added", "meant", "replace", "spent"]
