"""The committed win executor's search (docs/briefs/combo-execution-v1.md sections 3-8): is there a win this turn from what
this seat sees, and by which steps?

``prove(pos)`` looks from a ``Pos`` (our battlefield, hand, pool, graveyard, the library as the set of our decklist's cards
seen nowhere else; the opponents' life totals, blockers and restrictions) for a sequence of steps that ends in a finisher
that kills every opponent past its blockers. It knows cards by role only (``modules``: untap rocks, tap bonuses,
converters, draw outlets, diggers, tutors, clones, finishers), so any engine works with any colour maker, any outlet and
any finisher of the same shape, whichever deck holds them.

Two phases, one search:

* finite: real mana, paid exactly (``resources.pay``) until an engine is live, that is a rock whose tap-and-untap nets
  mana (Kinnan with Basalt Monolith, Nyxbloom Ancient with Grim Monolith), or two rocks a spell-bounce creature returns to
  each other (Hullbreaker Horror);
* unbounded: the engine's generic mana is free, coloured mana is not until a colour maker is in play. A draw outlet then
  draws the library, a digger with coloured mana puts any creature it may take onto the battlefield.

``verified`` means: every step is legal and payable from here, no card is assumed that the zones do not show, and the
finishing attack is allocated against the opponents' untapped blockers (``combat``). A restriction the reader does not
understand makes it say no (``Hate.unknown``). Chance (a scry, a random dig that may miss) never counts.

Nothing here ranks plans or develops the board, and nothing here acts: ``win_exec`` turns a step into an action and the
coordinator holds the commitment.
"""

from __future__ import annotations

import heapq
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import combinations
from types import SimpleNamespace
from typing import Any, Iterable

from ..generalist.view import Perm, _keywords, build_perm
from . import modules as M
from . import resources as R
from . import convoke, drawpain, elsewhere, searching, silenced, spelltax, unpayable, win_deckout, win_loops, work
from .stackread import names_target

MAX_NODES = 900                 # positions expanded a proof (a count, so replays repeat exactly)
FULL_HAND = 12                  # cards in hand up to which a proof gets all of them (34 cards took 10 s and found nothing)
TREASURES = 40                  # Treasures made at once by a one-shot converter: two for a dig, 18 digs a library pass
TREASURES_ANY = 8               # this many any-colour one-shots in play count as coloured mana for every need left
X_MARGIN = 5                    # over the lethal X
X_WORTH = 6                     # mana of X that costs as much time as casting one more attacker
LIFE_FLOOR = 1


# ---- what the opponents' permanents forbid ------------------------------------------------------------------------

@dataclass
class Hate:
    artifacts_off: bool = False         # activated abilities of artifacts (Collector Ouphe, Null Rod)
    creatures_off: bool = False         # activated abilities of creatures (Cursed Totem, Linvala)
    noncreature_left: int = 99          # Deafening Silence
    spells_left: int = 99               # Rule of Law
    mv_cap: int = 10 ** 9                  # Lavinia: noncreature mana value at most our lands
    hand_only: bool = False             # Drannith Magistrate: nothing cast from the command zone
    no_search: bool = False             # Opposition Agent, Aven Mindcensor, Ashiok
    no_draw: bool = False               # Narset, Hullbreacher, Notion Thief
    draw_pain: int = 0                  # life lost a card drawn (Orcish Bowmasters, Sheoldred)
    draw_tax: int = 0                   # optional {2} taxes a card drawn (Smothering Tithe)
    draw_gift: str = ""                 # what each draw of ours gives an opponent whatever mana we have (drawpain.given)
    cage: bool = False                  # creatures cannot enter from libraries or graveyards
    enter_tapped: bool = False          # our creatures enter tapped
    no_attack: bool = False             # an attack tax or ban on us
    spell_tax: int = 0
    noncreature_tax: int = 0
    per_spell: int = 0                  # more for each spell cast before it this turn (Damping Sphere)
    cast_asks: tuple = ()               # (mana, noncreature spells alone) asked for each spell we cast, or its owner draws (Rhystic Study)
    hushed: str = ""                    # silenced.ALL or NONCREATURE: none of them for this turn alone (Orim's Chant)
    free_off: bool = False              # a spell no mana was spent on is countered (Lavinia, Vexing Bauble)
    unknown: str = ""                   # a restriction this reader does not model

    @property
    def counted(self) -> bool:
        """Our spells of a turn are few, by a limit or by a price that grows with each: no loop of casts goes round."""
        return self.noncreature_left < 90 or self.spells_left < 90 or self.per_spell > 0


_HARMLESS = re.compile(r"can't be countered|can't be blocked|can't block|can't be regenerated|can't be the target|"
                       r"can't be sacrificed|can't untap|as though")


def read_hate(view: Any, cast_noncreature: int = 0, cast_all: int = 0) -> Hate:
    """The restrictions in force, from the rules text of every permanent this seat sees."""
    h = Hate()
    lands = sum(1 for p in view.me.battlefield if p.is_land or "Land" in ((getattr(p, "card", None) or {}).get("types") or []))   # earthbent too
    dear = []
    for mine, pl in [(True, view.me)] + [(False, o) for o in view.opponents]:
        for p in pl.battlefield:
            for r in p.rules or (p.card or {}).get("rules") or ():
                low = re.sub(r"<[^>]+>", " ", str(r)).lower()
                if "more to cast" in low:
                    dear.append(((low.strip(),), mine))
                    continue
                sym = "each player" in low or "players can't" in low
                if re.search(r"activated abilities of artifacts.* can't be activated", low):
                    if not mine or "opponents" not in low:
                        h.artifacts_off = True
                elif re.search(r"activated abilities of creatures.* can't be activated", low):
                    if not mine or "opponents" not in low:
                        h.creatures_off = True
                elif re.search(r"can't cast more than one noncreature spell each turn", low):
                    h.noncreature_left = max(0, 1 - cast_noncreature)
                elif re.search(r"can't cast more than one spell each turn", low):
                    if not mine or sym:
                        h.spells_left = max(0, 1 - cast_all)
                elif searching.stops(low, mine):
                    h.no_search = True
                elif "if no mana was spent to cast it, counter that spell" in low:
                    h.free_off = h.free_off or not mine or "whenever a player" in low
                elif mine:
                    continue
                elif re.search(r"can't cast noncreature spells with mana value greater than the number of lands", low):
                    h.mv_cap = min(h.mv_cap, lands)
                elif "noncreature spells with mana value 4 or greater can't be cast" in low or \
                        re.search(r"noncreature spells with \{x\} in their mana costs can't be cast", low):
                    h.mv_cap = min(h.mv_cap, 3)
                elif re.search(r"can't cast spells from anywhere other than their hands", low):
                    h.hand_only = True
                elif (g := drawpain.gift(low, getattr(view, "my_turn", True))) is not None:
                    h.no_draw = h.no_draw or g.what in (drawpain.TAKEN, drawpain.LIMIT)
                    h.draw_pain += g.amount if g.what == drawpain.DAMAGE and g.each else 0
                    h.draw_tax += bool(g.tax)
                    h.draw_gift = h.draw_gift or drawpain.given([replace(g, name=p.name)])
                elif (m := drawpain.CAST_ASK.search(low)):
                    h.cast_asks += ((int(m.group(2)), bool(m.group(1))),)
                elif re.search(r"creature cards in graveyards and libraries can't enter|"
                               r"nontoken creature would enter .*wasn't cast", low):
                    h.cage = True
                elif re.search(r"(creatures|permanents) your opponents control enter tapped", low):
                    h.enter_tapped = True
                elif re.search(r"can't attack you|creatures can't attack|prevent all (combat )?damage", low) and \
                        "target" not in low and ":" not in low:
                    h.no_attack = True
                elif re.search(r"(players?|opponents?) can't (cast|activate|draw|search|attack|play)|"
                               r"(would (draw|search|enter)|can't enter the battlefield)", low) and not _HARMLESS.search(low) \
                        and ":" not in low and "target" not in low and "{this} would enter" not in low \
                        and "if you would" not in low and "during your turn" not in low and "you control would" not in low:
                    h.unknown = h.unknown or f"{p.name}: {low[:80]}"
    ban = silenced.ban(view)
    if ban.what:
        h.hushed, h.noncreature_left = ban.what, 0
        if ban.what == silenced.ALL:
            h.spells_left = 0
    if ban.abilities:
        h.artifacts_off = h.creatures_off = True
    tax = spelltax.read(dear)
    h.spell_tax, h.noncreature_tax, h.per_spell = tax.on(0, True, getattr(view, "my_turn", True)), tax.noncreature, tax.each
    return h


def next_hate(pos: Pos) -> Hate:
    """The limits on our spells as our next turn begins: a lock allows its one spell again, what was for this turn alone is over."""
    h = pos.hate
    if h.hushed:
        lock = read_hate(SimpleNamespace(me=SimpleNamespace(battlefield=pos.bf), opponents=pos.opps))
        return replace(h, spells_left=lock.spells_left, noncreature_left=lock.noncreature_left, hushed="")
    return replace(h, spells_left=99 if h.spells_left > 90 else 1, noncreature_left=99 if h.noncreature_left > 90 else 1)


# ---- the position --------------------------------------------------------------------------------------------------

_SPELL_UNTAP = re.compile(r"whenever you cast a noncreature spell, ([\w, ]+?) you control get \+\d/\+\d until end of turn\. untap them", re.I)


@dataclass
class Step:
    kind: str                           # land crack engine bounce cast activate transmute loyalty copy treasure draw drawx dig finish
    name: str = ""                      # the card
    pid: str = ""                       # the permanent ('~n': one an earlier step puts into play)
    cost: str = ""
    x: int = 0
    picks: tuple = ()                   # what its search, copy or dig takes, best first
    give: str = ""                      # what it sacrifices
    pay: Any = None                     # the payment the search found (resources.Payment)
    text: str = ""                      # the ability's text, for the ability prompt
    clear: str = ""                     # the permanent a spell-bounce creature returns to hand when this is cast
    crew: tuple = ()                    # creatures tapped for a convoke spell, as the bridge names them; ``cost`` is then what mana pays
    act: Any = None                     # kind 'loop': one action of a blink engine's plan (win_loops.LoopAct)

    @property
    def key(self) -> tuple:
        if self.act is not None:
            return self.act.key
        return (self.kind, self.name, self.picks[:1])

    def label(self) -> str:
        if self.act is not None:
            return self.act.label()
        pick = f" -> {self.picks[0]}" if self.picks and self.picks[0] else ""
        pick += " (returns a permanent)" if self.clear and not pick and self.clear != win_deckout.NOTHING else ""
        return f"{self.kind} {self.name}" + (f" X={self.x}" if self.x else "") + pick


@dataclass
class Route:
    steps: list
    x: int = 0
    why: str = ""
    nodes: int = 0
    sigs: list = field(default_factory=list)    # a blink engine's plan: what the seat should see before each action
    rank: str = ""                              # plan.WIN or plan.SETUP, where the search that made it says so

    def labels(self) -> list[str]:
        return [s.label() for s in self.steps]


class Pos:
    """What this seat sees, as the search changes it."""
    casts_now: int | None = None        # our spells cast this turn, when the seat knows
    answer: tuple = ()                  # (a card in hand, its mana): the answer to an opponent's win a set-up should leave payable
    going = False                       # a set-up has begun this turn, and its later steps are still to come

    def __init__(self) -> None:
        self.bf: list[Perm] = []
        self.hand: tuple = ()
        self.lib: frozenset = frozenset()
        self.lib_size = 0
        self.gy: frozenset = frozenset()
        self.command: dict = {}
        self.pool: Counter = Counter()
        self.life = 40
        self.land_drop = False
        self.inf = False
        self.rock = ""                  # the live engine's permanent id, or 'bounce'
        self.net = 0
        self.hate = Hate()
        self.opps: tuple = ()
        self.cat: Any = None
        self.name = ""
        self.ids: dict = {}             # hand card name -> id
        self.goldfish = False
        self.serial = 0
        self.copies: dict = {}          # our permanents that are copies, and the card each was ('' not known): in hand again it is that card
        self.main = True                # we may cast at sorcery speed
        self.instant = False            # another player's turn: only what can be done at instant speed (win_deckout)
        self.items: list = []           # the pool in the order it was made, oldest first (win_loops)
        self.graves: tuple = ()         # the cards in every graveyard
        self.loops = False              # the deck holds a blink engine (win_loops)
        self.shield: tuple = ()         # opponents our damage cannot reach this turn
        self.nearest: tuple = ()        # the opponents by how near they are to winning, where a draw for two players may empty their libraries
        self.kill = False               # our untapped attackers kill every opponent now: combat, and nothing before it
        self.own: frozenset | None = None       # our commanders by name (None: not known, every commander in play is taken for ours)
        self.again = False              # a used finisher is back (_again): what is in the library is drawn once more
        self.draws_first = False        # against opponents: a certain win waits until the deck is drawn (draw_first)
        self.shields: tuple = ()        # the costs of the counterspells we hold that need mana (interactive games)
        self.fresh: frozenset = frozenset()     # ours by id, in play since this turn: an artifact that becomes a creature cannot tap yet
        self.convoke = False            # the bridge can tap creatures for a convoke spell
        self.shared_draws = 0           # turns of an 'each player draws' ability of ours this turn
        self._src: list | None = None
        self._loop: tuple | None = None         # rock_loop's answer for this hand and board
        self._cards: dict = {}                  # the catalogue's entries asked for so far, shared by every copy
        self._seen: dict = {}                   # what the boards met so far make and pay (sources, pays), shared alike
        self._copied: dict = {}                 # what a clone is worth most as (best_copy), shared alike

    def copy(self) -> "Pos":
        work.spend(work.BOARD)
        p = Pos.__new__(Pos)
        p.__dict__.update(self.__dict__)
        p.bf = list(self.bf)
        p.pool = Counter(self.pool)
        p.command = dict(self.command)
        p._src = None
        return p

    # -- queries
    def held(self) -> Counter:
        """The part of the pool that pays for creatures' abilities alone (win_loops.Pool): no spell, no other ability."""
        got = getattr(self.items, "held", None)
        return self.pool & Counter(got) if got else Counter()

    def card(self, name: str) -> dict:
        got = self._cards.get(name)
        if got is None:
            got = self._cards[name] = (self.cat.get(name) if self.cat is not None else None) or {}
        return got

    def rules(self, p: Perm) -> list:
        return p.rules or (p.card or {}).get("rules") or []

    def types(self, p: Perm) -> set:
        return set((p.card or {}).get("types") or []) | ({"Creature"} if p.is_creature else set()) | \
            ({"Artifact"} if p.name.startswith("Treasure") and not p.is_land else set())

    def off(self, p: Perm) -> bool:
        """Its activated abilities cannot be activated."""
        t = self.types(p)
        return (self.hate.artifacts_off and "Artifact" in t) or (self.hate.creatures_off and "Creature" in t) or R.restricted(p)

    @property
    def bonus(self) -> int:
        return sum(M.tap_bonus(self.rules(p)) for p in self.bf)

    @property
    def multiplier(self) -> int:
        n = 1
        for p in self.bf:
            n *= M.tap_multiplier(self.rules(p))
        return n

    @property
    def any(self) -> bool:
        """Coloured mana is as free as the engine's generic."""
        if not self.inf:
            return False
        if self.converter() is not None or colour_pair(self) is not None:
            return True
        return sum(p.name.startswith("Treasure") and not p.is_land and not p.tapped and not self.off(p)
                   for p in self.bf) >= TREASURES_ANY

    def converter(self) -> Perm | None:
        for p in self.bf:
            c = M.converter(self.rules(p))
            if c and c.repeat and len(c.colours) == 5 and not self.off(p):
                return p
        return None

    def _board(self) -> tuple:
        """What the sources are read from, permanents by identity: a search changes one by putting another in its place."""
        return (tuple(map(id, self.bf)), self.rock, id(self.opps), self.hate.artifacts_off, self.hate.creatures_off, id(self.cat),
                tuple(self.ids.get(n) for n in R.HAND_GUIDES if n in self.hand))

    def sources(self) -> list:
        if self._src is None:
            key = self._board()
            got = self._seen.get(key)
            if got is not None:
                self._src = got[0]
                return self._src
            got = self._read(self.off)
            for n, c in R.HAND_GUIDES.items():
                if n in self.hand and n in self.ids:
                    got.append(R.Source(id=self.ids[n], name=n, entry=self.ids[n], units=(frozenset(c),),
                                        group=self.ids[n], sac=True, rank=(9,)))
            self._src = got
            self._seen[key] = (got, self.bf[:], self.opps)       # held, so that no other object takes over an id of the key
        return self._src

    def _read(self, skip: Any) -> list:
        """The sources of our permanents but those of ``skip``."""
        v = SimpleNamespace(me=SimpleNamespace(battlefield=self.bf, name=self.name), opponents=self.opps)
        got = R.read(SimpleNamespace(view=v, catalogue=self.cat, cedh=None), exclude=[self.rock] if self.rock else (), skip=skip, memo=self._seen,
                     multiplied=False)
        m = self.multiplier
        if m > 1:
            got = [R.times(s, m, R.lands_colourless(v)) for s in got]
        return got

    def key(self) -> tuple:
        return (tuple(sorted((p.name, p.tapped) for p in self.bf)), tuple(sorted(self.hand)),
                tuple(sorted((k, v) for k, v in self.pool.items() if v)), self.inf, self.lib_size, len(self.lib),
                self.land_drop, self.life, self.hate.noncreature_left, self.hate.spells_left, len(self.gy), tuple(sorted(self.held().items())),
                self.hate.per_spell and self.casts_now)

    # -- changes
    def add(self, name: str, *, tapped: bool = False, card: dict | None = None, rules: list | None = None) -> Perm:
        c = card or self.card(name)
        self.serial += 1
        raw = {"id": f"~{self.serial}", "name": name, "tapped": tapped,
               "rules": [str(r) for r in (rules if rules is not None else c.get("rules") or [])], "summoning_sick": True}
        if "Creature" in (c.get("types") or []):
            raw.update(power=c.get("power") or 0, toughness=c.get("toughness") or 0)
        p = build_perm(raw, self.name, self.cat, [])
        if card is not None:
            p.card = card
            self.copies = {**self.copies, str(p.id): ""}
        self.bf.append(p)
        if not self.hate.artifacts_off and any("abilities of artifacts can't be activated" in str(r).lower() for r in p.rules or []):
            self.hate = replace(self.hate, artifacts_off=True)          # our own Collector Ouphe switches ours off too (tr-v9 ia-seen-18 s0 row 334)
        self._src = None
        return p

    def tap(self, pid: str) -> None:
        self.bf = [replace(p, tapped=True) if str(p.id) == str(pid) else p for p in self.bf]
        self._src = None

    def leave(self, pid: str) -> None:
        self.bf = [p for p in self.bf if str(p.id) != str(pid)]
        self._src = None

    def crew(self, spared: Iterable[str]) -> list:
        """Our untapped creatures not in ``spared``, the one a Springleaf Drum taps first: no mana of its own, then one that
        cannot attack, then the weakest."""
        makes = {s.key for s in self.sources()}
        return sorted((p for p in self.bf if p.is_creature and not p.tapped and str(p.id) not in spared),
                      key=lambda p: (str(p.id) in makes, not p.summoning_sick, _num(p.power), p.name, str(p.id)))

    def paid(self, pay: Any) -> None:
        drums = sum(s.crew is not None for s in {s.key: s for s, _c in pay.taps}.values())
        if drums and type(self).paid is Pos.paid:           # a deck's own position taps its own (rog_setup)
            for p in self.crew(pay.used)[:drums]:
                self.tap(str(p.id))
        for k, s in {s.key: s for s, _c in pay.taps}.items():
            if s.name in R.HAND_GUIDES and s.name in self.hand:
                self.drop(s.name)
            elif s.sac:
                self.leave(k)
            else:
                self.tap(k)
        was, held = self.pool, self.held()
        self.pool = Counter({k: v for k, v in pay.left.items() if v > 0})
        if held:                                # an ability of a creature takes it first; any other payment left it all
            self.items = win_loops.Pool([Counter(self.pool)])
            self.items.held = held - (was - self.pool)
        self.life -= pay.life
        self._src = None

    def drop(self, name: str) -> None:
        h = list(self.hand)
        if name in h:
            h.remove(name)
            self.hand = tuple(h)
        else:
            self.command.pop(name, None)

    def spent(self, name: str) -> None:
        """A spell of ours was cast: the opponents' limits count it."""
        nc = "Creature" not in (self.card(name).get("types") or [])
        if self.casts_now is not None:
            self.casts_now += 1
        self.hate = replace(self.hate, spells_left=self.hate.spells_left - 1,
                            noncreature_left=self.hate.noncreature_left - (1 if nc else 0))
        up = self.untapped_by_spells() if nc else set()
        if up:
            self.bf = [replace(p, tapped=False) if str(p.id) in up else p for p in self.bf]
            self._src = None

    def untapped_by_spells(self) -> set:
        """Our creatures that untap whenever we cast a noncreature spell (Valley Floodcaller: Birds, Frogs, Otters and Rats)."""
        kinds: set = set()
        for p in self.bf:
            for r in self.rules(p):
                m = _SPELL_UNTAP.match(str(r))
                if m:
                    kinds |= {w.rstrip("s") for w in re.findall(r"[a-z]+", m[1].lower()) if w != "and"}
        return {str(p.id) for p in self.bf if p.is_creature and kinds & {str(t).lower() for t in p.subtypes}} if kinds else set()


UNSEEN = "(left the game)"


def unseen_item() -> dict[str, Any]:
    """What stands on ``view.stack`` for the ability we are not shown: a trigger of nobody at the table, without a name or a target, so
    it is no spell to counter, no threat and nothing of ours."""
    return {"owner": UNSEEN, "name": "", "ability_text": "When its owner left the game, this ability stayed on the stack."}


def unseen_stack(ctx: Any) -> bool:
    """Something is on the stack that our view leaves out. The engine offers our own main phase "spells and abilities" when the
    stack is empty and "instants and activated abilities" when it is not (GameImpl.firePriorityEvent); it shows us no ability
    whose source has left the game with its owner (mage.view.GameView). Then no spell is offered until that has resolved."""
    v = ctx.view
    if v.stack:
        return len(v.stack) == 1 and v.stack[0].get("owner") == UNSEEN
    return bool(v.my_turn and v.is_main_phase
                and (getattr(getattr(ctx, "req", None), "message", None) or "").strip().lower() == "play instants and activated abilities")


def _in_command_zone(name: str, board: dict, opponents: Iterable[Any]) -> bool:
    """Our commander that we see nowhere else of ours. The engine lists a seat's command zone by name ("commanders") while there is
    something in it; without the list, an opponent who controls the card itself has it (tr-r14 ia-fresh-04: Gilded Drake had taken
    Kinnan, and the committed win began with casting Kinnan)."""
    if "commanders" in board:
        return name in (board["commanders"] or [])
    return not any(q.name == name and q.is_commander and not q.is_token for o in opponents for q in o.battlefield)


def command_zone(ctx: Any, commanders: Iterable[str]) -> set:
    """Our commanders that are in the command zone: not in play or in another zone of ours that we see, and not held by an opponent."""
    v, board = ctx.view, our_board(ctx)
    gone = {n for q in v.me.battlefield for n in (q.name, getattr(q, "body", ""))} | {h.name for h in v.hand} | {str(i.get("name")) for i in v.stack or [] if not i.get("ability_text")} \
        | {str(c.get("name")) for c in [*v.me.graveyard, *(getattr(v, "my_exile", None) or [])] if isinstance(c, dict)}
    return {c for c in commanders if c not in gone and _in_command_zone(c, board, v.opponents)}


CLONE_COST = 4                  # what a clone costs when we do not know which it was


def our_board(ctx: Any) -> dict:
    """Our side of the board as the engine sent it."""
    return next((pl for pl in (getattr(getattr(ctx, "req", None), "observation", None) or {}).get("board") or []
                 if isinstance(pl, dict) and (pl.get("is_you") or pl.get("name") == ctx.view.me.name)), {})


def copies_of(board: dict) -> dict:
    """Its permanents that are copies: {id: the card it was, as far as the engine says}."""
    return {str(c.get("id")): str(c.get("original_card") or "") for c in board.get("battlefield") or [] if isinstance(c, dict) and c.get("copy")}


def position(ctx: Any, deck: Iterable[str], commanders: Iterable[str], *, commander_cost=None, goldfish: bool = False) -> Pos:
    """The position in front of the seat, from its own view only."""
    v = ctx.view
    work.begin(v)
    mem = getattr(getattr(ctx, "memory", None), "__dict__", {})
    nc = mem.get("csi_noncreature") or (None, 0)
    p = Pos()
    p.cat, p.name, p.goldfish = ctx.catalogue, v.me.name, goldfish
    p.bf = list(v.me.battlefield)
    now, ids = (v.turn, v.active_player), frozenset(str(x.id) for x in p.bf)
    if (mem.get("csi_turn_began") or (None,))[0] != now:
        mem["csi_turn_began"] = (now, ids)
    p.fresh = ids - mem["csi_turn_began"][1]
    p.hand = tuple(h.name for h in v.hand)
    p.ids = {h.name: str(h.id) for h in v.hand if h.id}
    p.life = int(v.me.life)
    p.lib_size = int(v.me.library_size)
    p.gy = frozenset(str(c.get("name")) for c in v.me.graveyard if isinstance(c, dict))
    exile = {str(c.get("name")) for c in (getattr(v, "my_exile", None) or []) if isinstance(c, dict)}
    out = {q.name for q in v.me.battlefield}
    # and by its own name while it has another card's text (textswap.as_read): Kinnan in play with Deadpool's text was taken for waiting in the command
    # zone, and "cast" sacrificed him (tr-r23 ia-seen-24 s1 row 296)
    out |= {q.body for q in v.me.battlefield if getattr(q, "body", "")}
    # a clone is known by the name it copies: its own card is not in the library either
    board = our_board(ctx)
    p.copies = copies_of(board)
    out |= {str(c["original_card"]) for c in board.get("battlefield") or [] if isinstance(c, dict) and c.get("original_card")}
    stack = {str(i.get("name")) for i in v.stack or [] if not i.get("ability_text")}
    commanders = set(commanders)
    p.own = frozenset(commanders)
    for c in sorted(commanders):
        if c not in out and c not in p.hand and c not in p.gy and c not in exile and c not in stack and _in_command_zone(c, board, v.opponents):
            p.command[c] = commander_cost(ctx, c) if commander_cost else str(p.card(c).get("mana_cost") or "")
    seen = set(p.hand) | out | p.gy | exile | commanders | stack | elsewhere.away(ctx)
    p.lib = frozenset(n for n in deck if n not in seen) if p.lib_size else frozenset()
    p.pool = R.floating(ctx)
    p.convoke = convoke.on(ctx)
    p.land_drop = v.land_drops_used == 0 and v.my_turn
    p.opps = tuple(v.opponents)
    p.graves = tuple(str(c.get("name")) for pl in [v.me] + list(v.opponents) for c in pl.graveyard if isinstance(c, dict))
    p.main = bool(v.my_turn and v.is_main_phase and not v.stack and not unseen_stack(ctx))
    p.loops = win_loops.deck_can(deck, ctx.catalogue)
    if p.loops:
        from .sisay_convert import protected_opponents
        p.shield = tuple(sorted(protected_opponents(ctx)))
        p.used = walkers_used(ctx, p)
        p.nearest = nearest(ctx, p)
    elif used := walkers_used(ctx, p):          # else a win by its second activation is planned and refused (tr-r18 gf-fresh-06 row 58)
        p.bf = [replace(x, keywords=set(x.keywords) | {"used loyalty"}) if str(x.id) in used else x for x in p.bf]
    sd = mem.get("csi_shared_draws") or (None, 0)
    p.shared_draws = sd[1] if sd[0] == v.turn else 0
    p.casts_now = unpayable.casts_now(ctx) if mem else 0
    p.hate = read_hate(v, nc[1] if nc[0] == v.turn else 0, p.casts_now)
    if p.main and not goldfish and mem:
        from . import coordinator, port
        p.draws_first = coordinator.budget_left(ctx) >= coordinator.REACH_BUDGET
        p.shields = tuple(str(p.card(n).get("mana_cost") or "") for n in port.part(ctx).for_the_win(ctx))
    if p.main and not p.loops and {"maker", "digger"} <= _commander_roles(p):
        from .kinnan_dev import kill_on_the_board
        p.kill = kill_on_the_board(ctx) is not None
    return p


def nearest(ctx: Any, p: Any) -> tuple:
    """The opponents, the one nearest to winning first (Pos.nearest), read once a round: the cards that our draws give them change the reading, and
    another order each time would draw all of them evenly."""
    if p.goldfish or not any((d := M.outlet(p.rules(x))) and d.draws for x in p.bf):
        return ()
    mem = ctx.memory.__dict__
    if (mem.get("csi_nearest") or (None,))[0] != ctx.view.turn:
        from . import port
        mem["csi_nearest"] = ctx.view.turn, tuple(str(c["seat"]) for c in port.part(ctx).read_clock(ctx))
    return mem["csi_nearest"][1]


def walkers_used(ctx: Any, p: Any) -> frozenset:
    """Our planeswalkers whose loyalty was activated this turn: the engine offers them no more, and shows it nowhere else. A line that
    began with "untap Ignoble Hierarch" was followed from its start again and nothing after it was played (tr-r16 gf-seen-04 row 28)."""
    from ..generalist.core import choice_key
    turn, used = ctx.memory.__dict__.get("csi_walkers_used") or (None, frozenset())
    if ctx.kind == "priority" and p.main and not ctx.view.stack:
        offered = {choice_key(c).split(":")[0] for c in ctx.choices}
        used = frozenset(str(x.id) for x in p.bf if "Planeswalker" in p.types(x) and str(x.id) not in offered)
        turn = ctx.view.turn
        ctx.memory.__dict__["csi_walkers_used"] = turn, used
    return used if turn == ctx.view.turn else frozenset()


# ---- engines -------------------------------------------------------------------------------------------------------

def engines(pos: Pos) -> list[tuple[int, Perm, M.Rock]]:
    """Rocks in play whose tap and untap nets mana now, best first."""
    out = []
    b, m = pos.bonus, pos.multiplier
    for p in pos.bf:
        r = M.untap_rock(pos.rules(p))
        if r is None or pos.off(p):
            continue
        n = M.engine_net(r, 0 if p.is_land else b, m)
        if n > 0:
            out.append((n, p, r))
    return sorted(out, key=lambda t: (-t[0], t[1].tapped, str(t[1].id)))


def cast_asks(pos: Pos, name: str) -> int:
    """What the opponents' permanents ask us to pay when we cast this, their owner drawing a card if we do not."""
    creature = "Creature" in (pos.card(name).get("types") or [])
    return sum(n for n, noncreature in pos.hate.cast_asks if not (noncreature and creature))


def tap_yield(pos: Pos, name: str) -> int:
    """Colourless mana one free tap of a noncreature rock makes for us (0: none, or it costs mana or is sacrificed)."""
    e = pos.card(name)
    types = e.get("types") or []
    if "Artifact" not in types or "Creature" in types or "Land" in types or pos.hate.artifacts_off:
        return 0
    best = 0
    for a in M.abilities(e.get("rules") or []):
        if a.tap and not a.mana and not a.sac and not a.extra and a.effect.lower().startswith("add {c}"):
            best = max(best, len(re.findall(r"\{[WUBRGC]\}", a.effect.split(".")[0])))
    return best * pos.multiplier + pos.bonus if best else 0


def returning(pos: Pos) -> dict:
    """What we hold and what a bounced permanent of ours is cast again for, {name: mana value}: a clone returns as the clone and asks for its own
    price, a token does not return (tr-r16 ia-seen-05 row 154: Clever Impersonator as an opponent's Sol Ring, "an engine nearly up"
    beside Simic Signet). Under Nyxbloom Ancient such a clone still makes more than it costs."""
    out: dict = {}
    for p in pos.bf:
        if not p.is_token:
            was = pos.copies.get(str(p.id))
            mv = pos.card(p.name).get("mana_value") if was is None else pos.card(was).get("mana_value", CLONE_COST)
            out[p.name] = min(out.get(p.name, 99), int(mv or 0))
    out.update((n, int(pos.card(n).get("mana_value") or 0)) for n in pos.hand)
    return dict(sorted(out.items()))


def _gains(pos: Pos) -> dict:
    """What each rock of ours makes over its own cast, colourless ones only."""
    out = {}
    for n, mv in returning(pos).items():
        y = tap_yield(pos, n)
        if y:
            out[n] = y - mv - pos.hate.spell_tax - pos.hate.noncreature_tax
    return out


def _pair_in_play(pos: Pos) -> tuple[str, str] | None:
    """Two rocks in play that a spell-bounce creature could turn over: one that makes the colours our costs ask for, else the
    two colourless ones that gain most (perf-base fresh-03: Sol Ring and Mana Vault, everything else in hand)."""
    got = rock_loop(pos)
    inplay = {p.name for p in pos.bf}
    if got is not None and {*got[:2]} <= inplay and _pips(pos) <= got[2]:
        return got[:2]
    if pos.inf or pos.hate.counted or pos.hate.artifacts_off or \
            not any(M.spell_bounce(pos.rules(p)) for p in pos.bf):          # an engine that runs already makes colourless
        return None
    top = sorted((-g, n) for n, g in _gains(pos).items() if g > 0 and n in inplay)
    if len(top) > 1:
        return top[0][1], top[1][1]
    lean = _lean_pair(pos)
    return lean if lean is not None and {*lean} <= inplay else None


def _lean_pair(pos: Pos) -> tuple[str, str] | None:
    """The rock loop as a source of colourless mana when one of the two makes none itself: a cheap spell that only returns the other
    (Springleaf Drum with Sol Ring under Kinnan)."""
    got = rock_loop(pos)
    if got is None or len(got) > 3 or _pips(pos) <= got[2] or any(R.parse(cost_of(pos, n)).pips for n in got[:2]):
        return None
    price = returning(pos)
    (ya, pa), (yb, pb) = ((tap_yield(pos, n), price[n] + pos.hate.spell_tax + pos.hate.noncreature_tax) for n in got[:2])
    return got[:2] if (ya >= pb or yb >= pa) and ya + yb > pa + pb else None


def bounce_pair(pos: Pos) -> tuple[str, str] | None:
    """Two rocks a spell-bounce creature returns to each other at a profit: (the one to cast now, the one in play)."""
    if pos.hate.counted or pos.hate.artifacts_off or \
            not any(M.spell_bounce(pos.rules(p)) for p in pos.bf):
        return None
    gain = _gains(pos)
    best = None
    for a in pos.hand:
        for b in (p.name for p in pos.bf):
            if a in gain and b in gain and a != b and gain[a] > 0 and gain[b] > 0:
                t = (gain[a] + gain[b], a, b)
                best = max(best, t) if best else t
    if best is None and (lean := _lean_pair(pos)) is not None:
        inplay = {p.name for p in pos.bf}
        return next(((a, b) for a, b in (lean, lean[::-1]) if a in pos.hand and b in inplay), None)
    return (best[1], best[2]) if best else None


def _rock_mana(pos: Pos, name: str, without: tuple = ()) -> tuple[int, frozenset]:
    """What one free tap of a noncreature rock makes for us on this board, any colour counted (Mox Amber by our legends,
    Arcane Signet by our commanders, a mana maker's extra), and the colours it can be. ``without``: rocks that are not in
    play when it is tapped."""
    c = pos.card(name)
    types = c.get("types") or []
    text = " ".join(str(r) for r in c.get("rules") or []).lower()
    if "Artifact" not in types or "Creature" in types or "Land" in types or pos.hate.artifacts_off or \
            "you may exile a nonartifact" in text or "you may discard a land" in text or "enters tapped" in text or "tap an untapped" in text:
        return 0, frozenset()
    q = pos.copy()
    q.rock = ""
    if without:
        q.bf = [p for p in q.bf if p.name not in without]
    new = q.add(name)
    got = [s for s in q._read(lambda p: p is not new or q.off(p)) if not s.cost.total and not s.sac and not s.life and not s.spend]
    if not got:
        return 0, frozenset()
    n = max(s.amount for s in got)
    return n, frozenset().union(*(s.colours for s in got if s.amount == n))


def paid_tap(s: Any) -> bool:
    """A source whose tap costs generic mana and nothing else (Simic Signet)."""
    return bool(s.cost.total) and not s.cost.pips and not (s.sac or s.life or s.spend) and s.crew is None


def _filter_mana(pos: Pos, name: str) -> tuple[int, int, frozenset]:
    """What one tap of a rock makes that costs mana itself (Simic Signet), what it costs, and the colours. (0, 0, none): no such rock."""
    c = pos.card(name)
    types = c.get("types") or []
    if "Artifact" not in types or "Creature" in types or "Land" in types or pos.hate.artifacts_off \
            or "enters tapped" in " ".join(str(r) for r in c.get("rules") or []).lower():
        return 0, 0, frozenset()
    q = pos.copy()
    q.rock = ""
    new = q.add(name)
    got = [s for s in q._read(lambda p: p is not new or q.off(p)) if paid_tap(s) and s.amount > s.cost.total]
    s = max(got, key=lambda s: (s.amount - s.cost.total, -s.index), default=None)
    return (s.amount, s.cost.total, s.colours) if s is not None else (0, 0, frozenset())


_COUNTS = re.compile(r"only if you control|metalcraft", re.I)


def rock_loop(pos: Pos) -> tuple[str, str, frozenset] | None:
    """Two rocks a spell-bounce creature returns to each other, any colour of mana counted: (one, the other, the colours the
    loop makes). One tap pays the other's cast, and the two taps make more than the two casts cost. One of the two may be a rock whose
    own tap costs mana (Simic Signet): the other's tap pays its cast and leaves that mana, every round anew."""
    if not any(M.spell_bounce(pos.rules(p)) for p in pos.bf) or pos.hate.counted or pos.hate.artifacts_off:
        return None
    key = (pos.hand, tuple((p.name, p.is_creature, p.is_creature and p.summoning_sick, pos.copies.get(str(p.id))) for p in pos.bf))
    if ("loop", key) in pos._seen:
        return pos._seen["loop", key]
    if pos._loop is not None and pos._loop[0] == key:
        return pos._loop[1]
    made, asks = {}, set()
    ours = returning(pos)
    for n in ours:
        y, cols = _rock_mana(pos, n)
        if y:
            made[n] = (y, ours[n] + pos.hate.spell_tax + pos.hate.noncreature_tax, cols)
            if _COUNTS.search(" ".join(str(r) for r in pos.card(n).get("rules") or [])):
                asks.add(n)
        elif re.search(_COUNTS.pattern + "|tap an untapped", " ".join(str(r) for r in pos.card(n).get("rules") or []), re.I) and "mana" in roles(pos.card(n)) \
                and "Artifact" in (pos.card(n).get("types") or []):
            made[n] = (0, ours[n] + pos.hate.spell_tax + pos.hate.noncreature_tax, cols)
    best = None
    for f in ours:
        yf, kf, cf = _filter_mana(pos, f) if f not in made else (0, 0, frozenset())
        price = R.parse(cost_of(pos, f))
        if ours[f] > int(pos.card(f).get("mana_value") or 0):       # a clone of one
            continue
        yf, pf = 0 if price.pips else yf, price.total       # only generic mana: any mana of the other rock pays it
        for n, (y, p, cols) in made.items() if yf else ():
            if n not in asks and y >= pf + kf and yf >= p and y + yf > p + pf + kf:
                a, b = sorted((f, n))
                t = (len((cols | cf) & set("GU")), y + yf - p - pf - kf, a, b, cols | cf)
                best = max(best, t, key=lambda t: t[:4]) if best else t
    for a in made:
        for b in made:
            if a >= b:
                continue
            (ya, pa, ca), (yb, pb, cb) = made[a], made[b]
            # one of the two is always in hand: Mox Opal counts its three artifacts without the other (tr-r10c fresh-07: Arcane
            # Signet, Mox Amber and Mox Opal; the Opal made nothing and the committed win stopped). It still returns the Amber
            if a in asks:
                ya, ca = _rock_mana(pos, a, (a, b))
            if b in asks:
                yb, cb = _rock_mana(pos, b, (a, b))
            # one that makes nothing by itself (Springleaf Drum) is still a cheap spell that returns the other
            if (ya >= pb or yb >= pa) and ya + yb > pa + pb:
                t = (len((ca | cb) & set("GU")), ya + yb - pa - pb, a, b, ca | cb)
                best = max(best, t, key=lambda t: t[:4]) if best else t
    if best is None or not _pips(pos) <= best[4]:
        best = _cast_loop(pos, made, asks) or best
    pos._loop = (key, best[2:] if best else None)
    pos._seen["loop", key] = pos._loop[1]
    return pos._loop[1]


def cast_mana(pos: Pos) -> tuple[int, frozenset]:
    """What the creatures that untap whenever we cast a noncreature spell make each time, tapped now or not (Valley Floodcaller under
    Enduring Vitality), and the colours of it."""
    up = {i for i in pos.untapped_by_spells()} if pos.bf else set()
    if not up:
        return 0, frozenset()
    q = pos.copy()
    q.bf = [replace(p, tapped=False) if str(p.id) in up else p for p in q.bf]
    q._src, q.rock = None, ""
    best: dict = {}
    for s in q.sources():
        if s.key in up and free_tap(s) and s.amount > (best[s.key].amount if s.key in best else 0):
            best[s.key] = s
    return sum(s.amount for s in best.values()), frozenset().union(*(s.colours for s in best.values()))


def free_tap(s: Any) -> bool:
    """A source whose tap costs nothing but itself."""
    return not (s.cost.total or s.sac or s.life or s.spend) and s.crew is None


_ACTS = re.compile(r"whenever|you control|enters|as long as|\bcopy\b|dies|other ", re.I)


def _goes_round(pos: Pos, name: str) -> bool:
    """A cheap permanent whose text is its own mana or nothing: cast again and again it asks for no choice, and nothing is lost
    while it is in hand."""
    c = pos.card(name)
    types = set(c.get("types") or [])
    return bool({"Creature", "Artifact", "Enchantment"} & types) and "Land" not in types and "Legendary" not in (c.get("supertypes") or []) \
        and int(c.get("mana_value") or 0) <= 2 and "{X}" not in str(c.get("mana_cost")) and not roles(c) - {"mana"} \
        and not _ACTS.search(" ".join(str(r) for r in c.get("rules") or []))


def _cast_loop(pos: Pos, made: dict, asks: set) -> tuple | None:
    """The loop when casting itself makes mana: each noncreature spell untaps creatures that tap for mana, so one of the two may be a
    rock that makes less than it costs, or any cheap permanent that only returns the other (tr-r15 gf-fresh-06: Mana Vault and
    Elvish Mystic, with two Floodcallers under Enduring Vitality). (..., one, the other, the colours, the mana of a cast)."""
    more, colours = cast_mana(pos)
    if not more:
        return None
    up = pos.untapped_by_spells()
    tokens = {p.name for p in pos.bf if p.card is None or not (p.card or {}).get("mana_cost") or str(p.id) in up or p.is_commander}
    best = None
    can = {}
    for n, mv in returning(pos).items():
        if n in asks or n in tokens and n not in made or n not in made and not _goes_round(pos, n):
            continue
        quick = "Creature" not in (pos.card(n).get("types") or [])
        y, _p, cols = made.get(n, (0, 0, frozenset()))
        k = R.parse(cost_of(pos, n))
        can[n] = (y + more * quick, k.total, cols | (colours if quick else frozenset()), k.pips, quick)
        if mv > int(pos.card(n).get("mana_value") or 0):
            can[n] = (can[n][0], max(k.total, mv), *can[n][2:])
    for a in can:
        for b in can:
            if a >= b:
                continue
            (ya, pa, ca, ka, qa), (yb, pb, cb, kb, qb) = can[a], can[b]
            cols = ca | cb
            if (qa or qb) and (ya >= pb or yb >= pa) and ya + yb > pa + pb and all(k & cols for k in ka + kb):
                t = (len(cols & set("GU")), ya + yb - pa - pb, a, b, cols, more)
                best = max(best, t, key=lambda t: t[:4]) if best else t
    return best


def loop_yield(pos: Pos, name: str, loop: tuple) -> int:
    """What casting ``name`` in ``loop`` and tapping for it makes."""
    return _rock_mana(pos, name, loop[:2])[0] + (loop[3] if len(loop) > 3 and "Creature" not in (pos.card(name).get("types") or []) else 0)


def colour_pair(pos: Pos) -> tuple[str, str, frozenset] | None:
    """The rock loop when it is running (one rock in hand, the other in play) and makes every colour our costs ask for."""
    got = rock_loop(pos)
    if got is None or not _pips(pos) <= got[2]:
        return None
    inplay = {p.name for p in pos.bf}
    a, b = got[:2]
    return got if (a in pos.hand and b in inplay) or (b in pos.hand and a in inplay) else None


def _pips(pos: Pos) -> frozenset:
    """The colours of our commanders (in play or not) and of what we hold: what a cost of ours can ask for."""
    out: set = set()
    for c in [p.card for p in pos.bf if not p.is_land] + [pos.card(n) for n in set(pos.hand) | set(pos.command)]:
        for pip in re.findall(r"\{([WUBRG])\}", str((c or {}).get("mana_cost") or "")):
            out.add(pip)
    return frozenset(out)


# ---- payments ------------------------------------------------------------------------------------------------------

def castable_now(pos: Pos, name: str, x: int = 0) -> bool:
    """The opponents' restrictions and the land drop allow it (its cost is ``pays``)."""
    e = pos.card(name)
    types = e.get("types") or []
    if "Land" in types:
        return pos.land_drop and name in pos.hand
    if pos.instant and not win_deckout.castable(pos, name):
        return False
    if pos.hate.spells_left < 1 or (name in pos.command and pos.hate.hand_only):
        return False
    if pos.hate.free_off and not R.parse(cost_of(pos, name)).total + x:
        return False
    if "Creature" not in types:
        if pos.hate.noncreature_left < 1 or int(e.get("mana_value") or 0) + x > pos.hate.mv_cap:
            return False
    return True


def cost_of(pos: Pos, name: str, later: int = 0) -> str:
    """What the spell costs us now, or after ``later`` more casts of ours this turn."""
    base = _base_cost(pos, name)
    t = tax_of(pos, name, later)
    return (f"{{{t}}}" if t else "") + base


def _base_cost(pos: Pos, name: str) -> str:
    return pos.command.get(name) or str(pos.card(name).get("mana_cost") or "")


def tax_of(pos: Pos, name: str, later: int = 0) -> int:
    """What the permanents in play add to its cost. (win_enters.Table counts the casts of Damping Sphere itself.)"""
    each = 0 if getattr(pos, "per_spell", False) else pos.hate.per_spell * ((pos.casts_now or 0) + later)
    return pos.hate.spell_tax + (0 if "Creature" in (pos.card(name).get("types") or []) else pos.hate.noncreature_tax) + each


def as_of_now(pos: Pos, step: Step) -> Step:
    """``step`` at the price of this moment: a spell cast in between (a counter for the plan) has made it dearer (Damping Sphere)."""
    if not pos.hate.per_spell or step.act is not None or step.kind not in ("cast", "finish", "drawx", "bounce"):
        return step
    base = _base_cost(pos, step.name)
    at = step.cost.find(base) if base else -1
    return replace(step, cost=(f"{{{t}}}" if (t := tax_of(pos, step.name)) else "") + step.cost[at:]) if at >= 0 else step


_KEEPS = ("", "{G}{G}", "{U}{U}", "{G}{U}", "{U}", "{G}", "{G}{G}{G}")


def still_pays(pos: Pos, card: str, cost: str) -> bool:
    """``card`` is still in hand as our turn ends here, and what is untapped then pays ``cost`` on an opponent's turn: what floats is gone."""
    if card not in pos.hand:
        return False
    q = pos.copy()
    q.pool, q.items, q.inf, q.rock = Counter(), [], False, ""
    return bool(pays(q, cost, ability=any("channel" in str(r).lower() for r in pos.card(card).get("rules") or []), keeps=("",)))


def pays(pos: Pos, cost: str, *, x: int = 0, exclude: Iterable[str] = (), keeps: Iterable[str] | None = None,
         ability: bool = False, legendary: bool = False, prefer: Iterable[str] = (), maker: bool = False,
         creature: bool = False) -> list:
    """``_pays``, each question once: a tutor asks the same payment for every card it could find, and boards alike are met on
    several ways. The answer is a new list of the same payments, which nobody changes."""
    exclude, keeps, prefer = tuple(exclude), None if keeps is None else tuple(keeps), tuple(prefer)
    src = pos.sources()
    key = (id(src), cost, x, exclude, keeps, ability, legendary, prefer, maker, creature, pos.inf, pos.any, pos.life, frozenset(pos.pool.items()),
           frozenset(pos.held().items()) if not creature else (), not pos.inf and any("untap_all" in roles(pos.card(n)) for n in set(pos.hand)))
    got = pos._seen.get(key)
    if got is None or got[1] is not src:
        got = pos._seen[key] = (_pays(pos, cost, x=x, exclude=exclude, keeps=keeps, ability=ability, legendary=legendary, prefer=prefer,
                                      maker=maker, creature=creature), src)
    return list(got[0])


def _pays(pos: Pos, cost: str, *, x: int = 0, exclude: Iterable[str] = (), keeps: Iterable[str] | None = None,
          ability: bool = False, legendary: bool = False, prefer: Iterable[str] = (), maker: bool = False,
          creature: bool = False) -> list:
    """Distinct payments of ``cost`` now: with an engine live generic mana is free and only the pips are paid from
    sources (none at all under a colour maker). Phyrexian pips may be paid with life. Mana held for creatures' abilities
    pays only for one (``creature``: the ability is a creature's)."""
    out, seen = [], set()
    held = Counter() if creature else pos.held()
    pool = pos.pool - held if held else pos.pool
    alts = [(cost, 0)]
    ph = re.findall(r"\{[WUBRG]/P\}", cost)
    if ph and pos.life > 2 * len(ph) + 3:
        alts.append((re.sub(r"\{[WUBRG]/P\}", "", cost), 2 * len(ph)))
    any_ = pos.any
    # creatures attack at the end: other sources pay first. A permanent that turns the engine's mana into colours
    # (Treasure Vault) pays only what nothing else can
    late = {str(p.id) for p in pos.bf if p.is_creature}
    vaults = [str(p.id) for p in pos.bf if not p.tapped and "treasures" in roles(p.card)]
    lands = {str(p.id) for p in pos.bf if p.is_land}
    asked = list(prefer)
    prefer = asked or [s.key for s in pos.sources() if s.key not in late]
    # a mana maker (Kinnan) doubles what is still untapped, so one payment spends what it does not double: lands, and mana
    # that only casts legends
    first = [s.key for s in pos.sources() if s.key not in late and s.id in lands or legendary and s.spend == "legendary"] \
        if maker and not asked and not pos.inf else []
    # an untap-all in hand gives back what is no land: those pay first
    if not first and not asked and not pos.inf and any("untap_all" in roles(pos.card(n)) for n in set(pos.hand)):
        first = [s.key for s in pos.sources() if s.id not in lands and s.rank != (9,)]
    for c, life in alts:
        k = R.parse(c, x)
        if pos.inf:
            k = R.Cost(() if any_ else tuple(p for p in k.pips if p != R.COLOURLESS), 0)
        for keep in (("",) if any_ or not k.total else (keeps if keeps is not None else _KEEPS)) + (
                (None,) if first and k.total else ()):
            p = None
            # the preferred sources may be the very ones ``keep`` needs (tr-r11: Basalt Monolith from an elf and a land, two blue
            # lands kept for the next spell): a preference is no reason to refuse a payment
            for spare, like in [(v, w) for w in ((first if keep is None else prefer), *([()] if keep else [])) for v in ([vaults] if vaults else []) + [[]]]:
                p = p or R.pay(k, pos.sources(), pool, keep=[keep] if keep else (), exclude=[*exclude, *spare], ability=ability,
                               legendary=legendary, life=pos.life, floor=LIFE_FLOOR, prefer=like, unbounded=("C",) if pos.inf else ())
            if p is None or not p.explicit:
                continue
            if held:
                p.left = p.left + held          # it floats on
            sig = (frozenset(p.used), tuple(sorted(p.left.items())), life)
            if sig not in seen:
                seen.add(sig)
                p.life += life
                out.append(p)
    return out


# ---- the finish ----------------------------------------------------------------------------------------------------

def _no_body(card: dict) -> bool:
    """A creature that does not stay as an attacker: it changes sides or cannot attack."""
    text = " ".join(str(r) for r in card.get("rules") or []).lower()
    return "exchange control" in text or bool(re.search(r"(^|\W)defender\b", text)) or "can't attack" in text


def _num(v: Any) -> int:
    try:
        return int(str(v))
    except (TypeError, ValueError):
        return 0


def _has(pos: Pos, name: str, kw: str) -> bool:
    c = pos.card(name)
    return kw in _keywords([str(r) for r in c.get("rules") or []], c)


def _enters_as_copy(card: dict) -> bool:
    return "enter as a copy" in " ".join(str(r) for r in card.get("rules") or []).lower()


def finish(pos: Pos) -> tuple[list[Step], int, str] | None:
    """The steps from here (casts of attackers, then the finisher at X) that kill every opponent this turn: with an X that
    tramples over every blocker, or, when that is cheaper, one that only covers a life total (enough attackers get past)."""
    opps = [o for o in pos.opps if getattr(o, "alive", True) and o.life > 0]
    if not opps:
        return None
    from . import combat
    full = max(int(o.life) + sum(max(0, int(b.toughness or 0)) for b in combat.blockers_of(o)) for o in opps) + X_MARGIN
    low = max(int(o.life) for o in opps) + X_MARGIN
    if pos.hate.per_spell:                  # each attacker added makes the finisher dearer
        def at(least: int) -> tuple[list[Step], int, str] | None:
            for k in range(len(pos.hand) + 1):
                got = _finish_at(pos, least, k)
                if got is not None and sum(s.kind == "cast" for s in got[0]) == k:
                    return got
            return None
    else:
        def at(least: int) -> tuple[list[Step], int, str] | None:
            return _finish_at(pos, least)
    got = at(full)
    if full - low > X_WORTH and (got is None or got[1] > low):
        cheap = at(low)
        if cheap is not None and (got is None or cheap[1] + X_WORTH * len(cheap[0]) < got[1] + X_WORTH * len(got[0])):
            return cheap
    return got


def _bares(pos: Pos, pay: Any) -> bool:
    """This payment leaves none of the counterspells we hold payable, while one is payable now: their colours, the engine makes the rest."""
    def can(gone: Iterable[str]) -> bool:
        left = [s for s in pos.sources() if s.key not in gone]
        return any(R.pay(re.sub(r"\{\d+\}", "", k), left, None) is not None for k in pos.shields)
    return bool(pos.shields) and can(()) and not can(pay.used)


def _finish_at(pos: Pos, least: int, later: int = 0) -> tuple[list[Step], int, str] | None:
    """``later``: the spells cast before the finisher, which its price counts."""
    if not pos.inf or pos.hate.no_attack or pos.hate.unknown:
        return None
    from . import combat
    fin = next(((n, f) for n in pos.hand for f in (M.finisher(pos.card(n)),) if f), None)
    opps = tuple(o for o in pos.opps if getattr(o, "alive", True) and o.life > 0)
    if fin is None or not opps or len(opps) > combat.MAX_OPPONENTS:
        return None
    name, f = fin
    walls = {o.name: combat.blockers_of(o) for o in opps}
    x = max(f.min_x + X_MARGIN, least)
    if not castable_now(pos, name, x):
        return None
    # the coloured part of its cost: sources that are no attackers first
    bodies = {str(p.id) for p in pos.bf if p.is_creature}
    options = pays(pos, cost_of(pos, name, later), prefer=[s.key for s in pos.sources() if s.key not in bodies and s.rank != (1,)])
    if not options:
        return None
    pay = min(options, key=lambda p: (len(p.used & bodies), any(s.rank == (1,) for s, _c in p.taps), _bares(pos, p), len(p.used)))
    base = [p for p in pos.bf if p.is_creature and not p.tapped and str(p.id) not in pay.used and not p.has("defender")
            and not p.has("can't attack")]
    if any(s.rank == (1,) for s, _c in pay.taps) and base:       # Springleaf Drum taps one of them
        base.remove(min(base, key=lambda p: (p.has("trample"), p.has("flying"), int(p.power or 0))))
    fetched = None
    if f.fetches and not pos.hate.cage and not pos.hate.enter_tapped:
        found = [n for n in sorted(pos.gy | (pos.lib if not pos.hate.no_search else frozenset()))
                 if "Creature" in (pos.card(n).get("types") or []) and not _no_body(pos.card(n)) and not _enters_as_copy(pos.card(n))]
        found.sort(key=lambda n: (not _has(pos, n, "trample"), not _has(pos, n, "flying"), -_num(pos.card(n).get("power")), n))
        fetched = found[0] if found else None

    def kills(extra: list[Perm], opps: tuple = opps, walls: dict = walls) -> bool:
        got = [replace(p, power=int(p.power or 0) + x, keywords=set(p.keywords) | {"haste"}) for p in base + extra]
        if len(got) < len(opps):
            return False
        # a cheap necessary condition before the exact allocation: an opponent without a trampler or an evader on it
        # needs an attacker more than it has blockers
        special = sum(1 for p in got if p.has("trample") or p.has("flying") or p.has("can't be blocked") or p.has("menace"))
        need = sorted((len(walls[o.name]) + 1 for o in opps), reverse=True)
        if len(got) - special < sum(need[special:]):
            return False
        return combat._allocate(sorted(got, key=combat._dmg, reverse=True), opps) is not None

    end = Step("finish", name, cost=cost_of(pos, name, later), x=x, picks=(fetched or "",), pay=pay)
    fetch = [pos.copy().add(fetched)] if fetched else []
    if kills(fetch):
        return [end], x, "attackers in play"
    if pos.hate.enter_tapped:
        return None
    # attackers to add: a trampler and its copies first when blockers stand in the way, else the cheapest bodies
    for order in (("trample", "cheap") if any(walls.values()) else ("cheap", "trample")):
        q = pos.copy()
        q.hate = replace(q.hate, noncreature_left=q.hate.noncreature_left - 1, spells_left=q.hate.spells_left - 1)
        q.drop(name)
        if not pos.any:
            for k in pay.used:
                q.tap(k)
        start = q.copy()
        steps: list[Step] = []
        extra: list[Perm] = []
        while len(steps) < 40:
            got = _next_body(q, order, base + extra)
            if got is None:
                break
            steps.append(got[0])
            extra.append(got[1])
            if kills(extra + fetch):
                keep = _needed(start, steps, extra, lambda ex: kills(ex + fetch))
                return keep + [end], x, f"{len(keep)} attacker(s) to add"
    return _board_clear(pos, name, pay, base, fetch, opps, walls, end, kills)


def _board_clear(pos: Pos, name: str, pay: Any, base: list, fetch: list, opps: tuple, walls: dict, end: Step, kills
                 ) -> tuple[list[Step], int, str] | None:
    """The backup when no trampler gets past the blockers: a spell-bounce creature (Hullbreaker Horror) returns one
    blocker a spell cast, so the clear is as long as the creature spells in hand and no longer."""
    q = pos.copy()
    q.hate = replace(q.hate, noncreature_left=q.hate.noncreature_left - 1, spells_left=q.hate.spells_left - 1)
    q.drop(name)
    if not pos.any:
        for k in pay.used:
            q.tap(k)
    steps: list[Step] = []
    extra: list[Perm] = []
    if not any(M.spell_bounce(q.rules(p)) and not q.off(p) for p in q.bf):
        n = next((n for n in sorted(set(q.hand)) if M.spell_bounce(q.card(n).get("rules")) and castable_now(q, n)), None)
        opts = pays(q, cost_of(q, n)) if n else []
        if not opts:
            return None
        cost = cost_of(q, n)
        q.paid(opts[0])
        q.drop(n)
        q.spent(n)
        steps.append(Step("cast", n, cost=cost, pay=opts[0]))
        extra.append(q.add(n))
    left = {o.name: list(walls[o.name]) for o in opps}
    while len(steps) < 60 and any(left.values()):
        got = _next_body(q, "cheap", base + extra)
        if got is None:
            return None
        st, body = got
        steps.append(st)
        extra.append(body)
        if st.kind == "cast":
            most = max(left, key=lambda o: len(left[o]))
            st.clear = str(left[most].pop().id)
        gone = {str(b.id) for o in opps for b in walls[o.name]} - {str(b.id) for bs in left.values() for b in bs}
        now = tuple(replace(o, battlefield=[p for p in o.battlefield if str(p.id) not in gone]) for o in opps)
        if kills(extra + fetch, now, left):
            return steps + [end], end.x, f"{len(gone)} blocker(s) returned, {len(extra)} attacker(s) to add"
    return None


def _affordable(q: Pos, pairs: list) -> list | None:
    """The steps with the payments they have when only these are taken, or None: a body left out may be the colour maker or
    the mana multiplier the next one is paid with."""
    q, out = q.copy(), []
    for st, perm in pairs:
        if q.hate.per_spell and st.kind == "cast":        # one cast fewer before it
            st = replace(st, cost=cost_of(q, st.name))
        cost = st.cost
        opts = pays(q, cost, exclude=[st.pid], ability=True, creature=any(str(b.id) == st.pid and b.is_creature for b in q.bf)) if st.kind == "activate" else \
            [p for p in pays(q, cost, x=st.x) if not any(str(b.id) in p.used for b in q.bf if b.is_creature)]
        if not opts:
            return None
        opts.sort(key=lambda p: _bares(q, p))
        q.paid(opts[0])
        if st.kind == "activate":
            q.leave(st.pid)
        else:
            q.drop(st.name)
            q.spent(st.name)
        q.add(perm.name, card=perm.card, rules=list(perm.rules))
        out.append(replace(st, pay=opts[0]))
    return out


def _needed(start: Pos, steps: list, extra: list, ok) -> list:
    """The added attackers less those the kill does not need (what a later copy copies stays, and what pays for one)."""
    keep = list(range(len(steps)))
    for i in reversed(range(len(steps))):
        if extra[i].has("trample") and any(steps[j].picks for j in keep if j > i):
            continue
        rest = [j for j in keep if j != i]
        if ok([extra[j] for j in rest]) and _affordable(start, [(steps[j], extra[j]) for j in rest]) is not None:
            keep = rest
    return _affordable(start, [(steps[j], extra[j]) for j in keep]) or [steps[j] for j in keep]


def _next_body(q: Pos, order: str, mine: list[Perm]) -> tuple[Step, Perm] | None:
    """The next attacker to cast from hand and its permanent; ``q`` is changed to have it in play."""
    tramplers = [p for p in mine if p.is_creature and p.has("trample")]
    cands = []
    for n in sorted(set(q.hand)):
        c = q.card(n)
        types = set(c.get("types") or [])
        if not types or "Land" in types or not castable_now(q, n):
            continue
        cl = M.clone(c.get("rules"))
        copy_of, x = None, 0
        if cl is not None:
            if cl.theirs or not cl.creature:
                continue
            may = [t for t in tramplers if may_copy(q, cl, t)]
            copy_of = min(may, key=lambda t: copy_x(q, n, t), default=None)
            if copy_of is None:
                continue                    # it would enter as nothing (a 0/0), or as no creature
            x = copy_x(q, n, copy_of)
        elif "Creature" not in types or _no_body(c):
            continue
        opts = [p for p in pays(q, cost_of(q, n), x=x) if not any(str(b.id) in p.used for b in q.bf if b.is_creature)]
        if not opts:
            continue
        opts.sort(key=lambda p: _bares(q, p))
        cost = R.parse(cost_of(q, n)).total + x + (R.parse(cl.cost).total if cl and cl.cost else 0)
        noisy = M.spell_bounce(c.get("rules")) or "{X}" in str(c.get("mana_cost") or "")
        tr = copy_of is not None or _has(q, n, "trample")
        cands.append((((not tr) if order == "trample" else False, _bares(q, opts[0])), noisy, copy_of is not None, "Creature" not in types, cost, n,
                      opts[0], copy_of, cl, x))
    # a permanent in play that becomes a copy for mana (Mirage Mirror)
    for p in q.bf:
        cl = M.clone(q.rules(p))
        if cl is None or not cl.cost or q.off(p) or p.tapped or any(p is e or str(p.id) == str(e.id) for e in mine):
            continue
        t = next((t for t in tramplers if may_copy(q, cl, t)), None)
        opts = pays(q, cl.cost, exclude=[str(p.id)], ability=True, creature=p.is_creature) if t is not None else []
        if opts and (order == "trample" or not cands):
            q.paid(opts[0])
            q.leave(str(p.id))
            perm = q.add(t.name, card=t.card, rules=list(t.rules))
            return Step("activate", p.name, pid=str(p.id), cost=cl.cost, picks=(t.name,), pay=opts[0], text="becomes a copy"), perm
    if not cands:
        return None
    *_k, n, pay, copy_of, cl, x = min(cands, key=lambda t: t[:6])
    cost = cost_of(q, n)
    q.paid(pay)
    q.drop(n)
    q.spent(n)
    if copy_of is not None:
        perm = q.add(copy_of.name, card=copy_of.card, rules=list(copy_of.rules))
        return Step("copy" if cl.cost else "cast", n, cost=cost, x=x, picks=(copy_of.name,), pay=pay), perm
    return Step("cast", n, cost=cost, pay=pay), q.add(n)


def may_copy(pos: Pos, cl: M.Clone, p: Perm) -> bool:
    if p.is_land and "Land" not in cl.of:
        return False
    return not cl.of or bool(set(cl.of) & pos.types(p))


def copy_targets(pos: Pos, cl: M.Clone) -> list[Perm]:
    """What a clone may enter as: a permanent of its types, ours or an opponent's as its text says, one of each name; never a
    legend we have (the legend rule would take one)."""
    mine = {p.name for p in pos.bf}
    out: dict = {}
    for ours, perms in [(True, pos.bf)] + [(False, o.battlefield) for o in pos.opps]:
        for t in perms if not (ours and cl.theirs) else ():
            if t.name not in out and may_copy(pos, cl, t) and \
                    not (t.name in mine and "Legendary" in ((t.card or {}).get("supertypes") or [])):
                out[t.name] = t
    return list(out.values())


def add_copy(q: Pos, rules: Iterable[Any], t: Perm, tapped: bool = False) -> Perm:
    """The copy of ``t`` that a clone with ``rules`` enters as: the printed card (a view's line about its owner's board is not
    ours), changed as the clone says. A Vehicle is no creature, so it is not summoning sick."""
    rules = [str(r) for r in rules or ()]
    low = " ".join(rules).lower()
    card = dict(t.card or {"name": t.name, "types": [], "rules": list(t.rules or ())})
    text = [str(r) for r in card.get("rules") or t.rules or ()]
    if "loses all other card types" in low:
        card["types"] = ["Artifact"]
        card["subtypes"] = list(card.get("subtypes") or []) + ["Vehicle"]
        text += [r for r in rules if r.lower().startswith("crew ")]
    elif "it's an artifact in addition" in low and "Artifact" not in (card.get("types") or []):
        card["types"] = ["Artifact"] + list(card.get("types") or [])
    card["rules"] = text
    return q.add(t.name, card=card, rules=text, tapped=tapped)


def best_copy(pos: Pos, cl: M.Clone, rules: Iterable[Any], only: Iterable[str] | None = None) -> Perm | None:
    """The permanent a clone is worth most as: an engine it starts, a way to draw the library while one runs, then the mana of our
    next turn, then its body."""
    from . import kinnan_dev
    rules = tuple(str(r) for r in rules or ())
    targets = [t for t in copy_targets(pos, cl) if only is None or t.name in only]
    memo = pos._copied                      # one decision's positions share it
    key = (rules, pos.inf, tuple(sorted((p.name, _num(p.power)) for p in pos.bf)), tuple(sorted(t.name for t in targets)))
    if key not in memo:
        ranked = []
        for t in targets:
            q = pos.copy()
            p = add_copy(q, rules, t)
            kinds = roles(p.card)
            nxt = kinnan_dev.next_turn(q)
            v = kinnan_dev._output(nxt) + 0.1 * (_num(p.power) if p.is_creature else 0) + 3 * bool(kinds & {"outlet", "digger", "maker"})
            v += 0.2 * bool(kinds)
            if pos.inf:
                v += 60 * ("outlet" in kinds) + 40 * bool(kinds & {"converter", "treasures"})
            elif not engines(pos) and engines(nxt):
                v += 30
            ranked.append((-v, t.name))
        memo[key] = min(ranked)[1] if ranked else ""
    return next((t for t in targets if t.name == memo[key]), None)


def looks_copy(pos: Pos, only: Iterable[str]) -> Perm | None:
    """The rock that a clone a look put into play enters as, while an engine makes endless mana and only colours are short: the one whose colours pay for more
    looks than there are without it (F-028, tr-v9 ia-seen-03 s3 row 180: Phyrexian Metamorph became a second Faerie Mastermind beside Talisman of
    Curiosity, whose two blue were two more looks). None where a copy draws the library, or where it enters tapped."""
    q = pos if pos.inf else next((x for _st, x in _live(pos)[:1]), None)
    d = next((d for p in q.bf if (d := M.digger(q.rules(p))) is not None and not q.off(p) and dig_takes(q, d)), None) if q is not None else None
    targets = [t for t in copy_targets(q, M.Clone()) if t.name in set(only)] if d is not None else []
    if not targets or q.hate.enter_tapped:
        return None
    best = digs_paid(q, d), None
    for t in sorted(targets, key=lambda t: t.name):
        x = q.copy()
        add_copy(x, (), t)
        if can_draw_out(q) and outlets(x):
            return None
        lines = [str(r).lower() for r in (t.card or {}).get("rules") or t.rules or []]
        if t.is_creature or not R.mana_lines(lines) or any(w in r for r in lines for w in ("would enter", "imprint", "discard")):
            continue                            # summoning sick, or it gives nothing without a card of ours (Mox Diamond, Chrome Mox, Lion's Eye Diamond)
        if (n := digs_paid(x, d)) > best[0]:
            best = n, t
    return best[1]


def copy_x(pos: Pos, name: str, t: Perm) -> int:
    """The X that lets the clone ``name`` enter as ``t``: 0 but for one that copies what the mana spent on it reaches (Mockingbird).
    All its cost is mana spent: the coloured part, a tax."""
    if not win_loops.by_spent(pos.card(name)):
        return 0
    return max(0, win_loops.value_of(pos, t) - R.parse(cost_of(pos, name)).total)


def within(pos: Pos, card: dict, cl: M.Clone, spent: int) -> set | None:
    """The names a clone may enter as for ``spent`` mana; None: any it may copy."""
    return {t.name for t in copy_targets(pos, cl) if win_loops.value_of(pos, t) <= spent} if win_loops.by_spent(card) else None


def _reaching(pos: Pos, name: str) -> list[tuple[Step, Pos]]:
    """A clone that copies what the mana spent on it reaches, as the creature worth most that a payment reaches; else as itself."""
    card = pos.card(name)
    cl, base = M.clone(card.get("rules")), R.parse(cost_of(pos, name)).total
    need = {copy_x(pos, name, t) for t in copy_targets(pos, cl)}
    top = next((x for x in sorted(need, reverse=True) if pays(pos, cost_of(pos, name), x=x)), None)
    t = best_copy(pos, cl, card.get("rules"), within(pos, card, cl, base + top)) if top is not None else None
    out = _cast(pos, name, copy_x(pos, name, t) if t is not None else 0)
    for st, q in out:
        if t is not None:
            st.picks = (add_copy(q, card.get("rules"), t, tapped=q.hate.enter_tapped).name,)
        else:
            q.add(name, tapped=q.hate.enter_tapped)
    return out


def coloured(pos: Pos) -> int:
    """Coloured mana at hand: floating, and what the untapped sources make, less what an activation costs."""
    best: dict = {}
    for s in pos.sources():
        n = sum(1 for u in s.units if u - {"C"}) + (1 if s.extra and s.units and s.units[0] - {"C"} else 0) - len(s.cost.pips)
        if s.spend != "legendary" and s.rank != (9,):
            best[s.key] = max(best.get(s.key, 0), n)
    return sum(best.values()) + sum(v for c, v in pos.pool.items() if c != "C")


def colour_copies(pos: Pos) -> list[tuple[Step, Pos]]:
    """A copy of a mana creature or rock that taps for more coloured mana at once than the clone cost: with an engine running
    colours are all that is short (tr-r11e fresh-03: Imposter Mech as an opponent's Selvala)."""
    out = []
    for st, q in _copies(pos, set(), colours=True):
        out.append((coloured(q) - coloured(pos), st, q))
    best: dict = {}
    for gain, st, q in out:
        if gain > 0 and (st.name not in best or gain > best[st.name][0]):
            best[st.name] = (gain, st, q)
    return [(st, q) for _g, st, q in best.values()]


# ---- roles ---------------------------------------------------------------------------------------------------------

_ROLES: dict = {}


def roles(card: dict | None) -> frozenset:
    """What a card is to the search."""
    if not card:
        return frozenset()
    key = card.get("name")
    if key in _ROLES:
        return _ROLES[key]
    r = card.get("rules") or []
    out = set()
    if M.untap_rock(r):
        out.add("rock")
    if M.tap_bonus(r) or M.tap_multiplier(r) > 1:
        out.add("maker")
    if M.spell_bounce(r):
        out.add("bounce")
    c = M.converter(r)
    if c and len(c.colours) == 5:
        out.add("converter" if c.repeat else "treasures")
    d = M.draw_outlet(r)
    if d:
        out.add("xoutlet" if d.x_per_card else "outlet")
    if M.digger(r):
        out.add("digger")
    if M.finisher(card):
        out.add("finisher")
    if M.tutors(card):
        out.add("tutor")
    if M.clone(r):
        out.add("clone")
    if M.untap_all(card):
        out.add("untap_all")
    types = card.get("types") or []
    if not {"Creature", "Land", "Instant", "Sorcery"} & set(types) and \
            any(a.effect.lower().startswith("add ") for a in M.abilities(r)):
        out.add("mana")
    if key:
        _ROLES[key] = frozenset(out)
    return frozenset(out)


def deck_can(cards: Iterable[str], cat: Any) -> bool:
    """Whether this decklist holds a shape the search knows: an engine's two halves and a finisher, or a blink engine and its
    outlet (``win_loops``)."""
    cards = list(cards)
    if cat is not None and win_loops.deck_can(cards, cat):
        return True
    got: set = set()
    for n in cards:
        got |= roles(cat.get(n)) if cat is not None else set()
    return "rock" in got and "maker" in got and "finisher" in got


def board_can(board: Iterable[str], deck: Iterable[str], cat: Any) -> bool:
    """Whether the permanents we control, whoever owns them, hold both halves of an engine, and we or our library the finisher every
    win of this search ends with. By name alone."""
    got: set = set()
    for n in board:
        got |= roles(cat.get(n))
    return {"rock", "maker"} <= got and ("finisher" in got or any("finisher" in roles(cat.get(n)) for n in deck))


def _rocks(pos: Pos) -> int:
    """Mana rocks in play or in hand: two of them and a spell-bounce creature may be a loop."""
    return sum(1 for n in {p.name for p in pos.bf} | set(pos.hand) if "mana" in roles(pos.card(n)))


def worth_searching(pos: Pos) -> bool:
    """A cheap necessary condition: both halves of an engine, in play or reachable with what we hold."""
    if pos.hate.unknown or pos.hate.no_attack:
        return False
    have: set = set()
    for p in pos.bf:
        have |= roles(p.card)
    for n in set(pos.hand) | set(pos.command):
        have |= roles(pos.card(n))
    if "finisher" not in have and not any("finisher" in roles(pos.card(n)) for n in pos.lib) \
            and not (_used_finishers(pos) and (any(gives_back(pos.card(n)) for n in set(pos.hand) | pos.lib) or _givers_in_play(pos))):
        return False
    if "bounce" in have and (bounce_pair(pos) or _rocks(pos) >= 2 or rock_loop(pos)):
        return True
    find = ("tutor" in have and not pos.hate.no_search) or "clone" in have
    return ("maker" in have or find) and ("rock" in have or find)


# ---- moves ---------------------------------------------------------------------------------------------------------

def _enter_land(q: Pos, name: str) -> Perm:
    """A land enters: untapped when its text lets us (a shock's 2 life, enough opponents), else tapped."""
    text = " ".join(str(r) for r in q.card(name).get("rules") or []).lower()
    tapped = False
    if "you may pay 2 life" in text and "enters tapped" in text:
        if q.life > 6:
            q.life -= 2
        else:
            tapped = True
    elif re.search(r"tapped unless you have two or more opponents", text):
        tapped = len(q.opps) < 2
    elif (m := re.search(r"enters(?: the battlefield)? tapped unless you control (?:an? )([a-z ]+?)\.", text)) is not None:
        ways = [set(w.split()) - {"a", "an"} for w in m[1].split(" or ")]              # Shifting Woodland: a Forest
        have = [{str(t).lower() for k in ("types", "subtypes", "supertypes") for t in q.card(p.name).get(k) or []} for p in q.bf]
        tapped = not any(w <= h for w in ways for h in have)
    elif re.search(r"enters( the battlefield)? tapped", text):
        tapped = True
    return q.add(name, tapped=tapped)


def _entered(q: Pos, name: str) -> Perm | None:
    """A nonland card enters under our control: its own choices made (Chrome Mox's imprint, Mox Diamond's land). No mana is taken as
    spent on it: a clone that goes by that and is cast is ``_reaching``."""
    c = q.card(name)
    rules = [str(r) for r in c.get("rules") or []]
    text = " ".join(rules).lower()
    if "enter as a copy" in text:
        cl = M.clone(rules)
        t = best_copy(q, cl, rules, within(q, c, cl, 0)) if cl is not None else None
        if t is not None:
            return add_copy(q, rules, t, tapped=q.hate.enter_tapped)
        if "Creature" in (c.get("types") or []) and _num(c.get("toughness")) <= 0:
            return None                     # a 0/0 dies
    tapped = "{this} enters tapped" in text or \
        (q.hate.enter_tapped and bool({"Creature", "Artifact"} & set(c.get("types") or [])))
    if "you may exile a nonartifact, nonland card from your hand" in text:
        best = imprint(q)
        if best:
            q.drop(best)
            rules = rules + [f"[Imprinted card - {best}]"]
    if "you may discard a land card instead" in text:
        land = next((n for n in sorted(q.hand) if "Land" in (q.card(n).get("types") or [])), None)
        if land is None:
            return None
        q.drop(land)
        q.gy = q.gy | {land}
    p = q.add(name, tapped=tapped, rules=rules)
    if "enters, earthbend" in text:
        t = earthbent(q)
        q.bf = [replace(b, is_creature=True, power=1, toughness=1, summoning_sick=False, keywords=set(b.keywords) | {"haste"})
                if b is t else b for b in q.bf]
        q._src = None
    return p


def earthbent(q: Pos) -> Perm | None:
    """The land that becomes a creature: one whose mana counts creatures first, an untapped one before a tapped one."""
    lands = [b for b in q.bf if b.is_land and not b.is_creature]
    return min(lands, key=lambda b: (not any("for each creature you control" in str(r).lower() for r in q.rules(b)), b.tapped,
                                     not R.mana_lines(q.rules(b)), b.name, str(b.id)), default=None)


def imprint(q: Pos) -> str:
    """The card Chrome Mox exiles: a coloured card with no part in the win that makes no mana itself, green first (tr-r11d
    seen-03: Delighted Halfling was counted as exiled, and the turn with both elves was never looked at)."""
    cands = []
    for n in sorted(set(q.hand)):
        c = q.card(n)
        cols = set(M.card_colours(c))
        if {"Artifact", "Land"} & set(c.get("types") or []) or not cols:
            continue
        cands.append((bool(roles(c) - {"clone"}), bool(roles(c)), bool(R.mana_lines(c.get("rules") or [])), "G" not in cols, -len(cols), n))
    best = min(cands) if cands else None
    return best[-1] if best and not best[0] else ""


def _leaves_most(pos: Pos, cost: str, x: int, times: int, kind: dict) -> list:
    """The payment for a permanent that multiplies what a tap makes, with the sources untapped that gain the most by it for what they pay now: Gaea's Cradle
    before the elves (F-254, tr-r22 ia-seen-03 s3 row 156: it paid {G}{G}{G} of Nyxbloom Ancient's cost, and would have made twelve after it). A Treasure pays
    first: what it would gain is gone with it, a land is there again next turn."""
    worth: dict[str, tuple] = {}
    for s in pos.sources():
        now = s.amount - s.cost.total
        after = now + (times - 1) * (len(s.units) - s.plus)         # what a trigger adds (Kinnan) is not multiplied
        worth[s.key] = max(worth.get(s.key, (0, 0)), (after / max(1, now) if not s.sac else 0, after))
    out, spared = [], []
    for k in sorted(worth, key=lambda k: (-worth[k][0], -worth[k][1], k)):
        got = pays(pos, cost, x=x, exclude=[*spared, k], **kind)[:1]
        if got:
            out, spared = got, [*spared, k]
    return out


def _cast(pos: Pos, name: str, x: int = 0) -> list[tuple[Step, Pos]]:
    if not castable_now(pos, name, x):
        return []
    cost = cost_of(pos, name)
    out = []
    kind = {"legendary": "Legendary" in (pos.card(name).get("supertypes") or []), "maker": "maker" in roles(pos.card(name))}
    ways = pays(pos, cost, x=x, **kind)
    spare = getattr(pos, "spare", ())       # rocks that would stay tapped (a set-up turn): one payment without them
    if spare and ways and all(set(p.used) & spare for p in ways):
        ways += pays(pos, cost, x=x, exclude=spare, **kind)[:1]
    counted = _counted(pos) if not pos.inf and ways and "Creature" in (pos.card(name).get("types") or []) else set()
    if counted and all(set(p.used) & counted for p in ways):           # the land that counts creatures is worth more after this one
        ways += pays(pos, cost, x=x, exclude=counted, **kind)[:1]
    if ways and not pos.inf and (times := M.tap_multiplier(pos.card(name).get("rules"))) > 1:
        best = _leaves_most(pos, cost, x, times, kind)
        ways = best + [p for p in ways if not best or set(p.used) != set(best[0].used)]
    for p in ways:
        q = pos.copy()
        q.paid(p)
        q.drop(name)
        q.spent(name)
        out.append((Step("cast", name, cost=cost, x=x, pay=p), q))
    return out


def _permanent(pos: Pos, name: str) -> list[tuple[Step, Pos]]:
    if win_loops.by_spent(pos.card(name)):
        return _reaching(pos, name)
    out = []
    for st, q in _cast(pos, name):
        p = _entered(q, name)
        if p is not None:
            if p.name != name and _enters_as_copy(pos.card(name)):
                st.picks = (p.name,)
            out.append((st, q))
    return out


def _live(pos: Pos) -> list[tuple[Step, Pos]]:
    """Start an engine that is in play: free when its rock is untapped, else its first untap is paid."""
    out = []
    for net, p, rock in engines(pos)[:2]:
        cost = "{%d}" % rock.untap
        for pay in ([None] if not p.tapped else pays(pos, cost, exclude=[str(p.id)], ability=True, creature=p.is_creature)):
            q = pos.copy()
            if pay is not None:
                q.paid(pay)
            q.inf, q.rock, q.net, q._src = True, str(p.id), net, None
            out.append((Step("engine", p.name, pid=str(p.id), cost=cost, pay=pay), q))
            if pay is None:
                return out[-1:]
    pair = bounce_pair(pos)
    if pair and not out:
        cost = cost_of(pos, pair[0])
        for pay in pays(pos, cost, keeps=("",)):
            q = pos.copy()
            q.inf, q.rock, q.net, q._src = True, "bounce", 1, None
            out.append((Step("bounce", pair[0], cost=cost, picks=(pair[1],), pay=pay), q))
    loop = colour_pair(pos)
    if loop and not out:
        a, b = loop[:2] if loop[0] in pos.hand else (loop[1], loop[0])
        up = next((p for p in pos.bf if p.name == b), None)
        q0 = pos.copy()
        most = max((s.amount for s in pos.sources() if s.key == str(up.id) and not (s.cost.total or s.sac or s.life or s.spend or s.crew is not None)), default=0)
        if not up.tapped and most:              # the rock in play makes its mana before it is returned
            q0.tap(str(up.id))
            q0.pool = q0.pool + Counter({"G" if "G" in loop[2] else min(loop[2]): most})
        both = cost_of(pos, a)
        if loop_yield(pos, a, loop) < R.parse(cost_of(pos, b)).total:     # its own tap does not pay for the other one
            both += cost_of(pos, b)
        for pay in pays(q0, both, keeps=("",))[:1]:
            q = pos.copy()
            q.inf, q.rock, q.net, q._src = True, "bounce", 1, None
            out.append((Step("bounce", a, cost=cost_of(pos, a), picks=(b,), pay=pay), q))
    return out


def _plain_spell(pos: Pos, name: str) -> bool:
    """An instant or sorcery that may be cast for its cast alone: no part of the win itself, nothing extra to pay, and what it
    targets is there (an opponent's creature or permanent; never a spell, a player or a card of ours)."""
    c = pos.card(name)
    text = " ".join(str(r) for r in c.get("rules") or []).lower()
    if roles(c) or "{X}" in str(c.get("mana_cost")) or "additional cost" in text or "you lose" in text or "your library" in text:
        return False
    # 'target spell or nonland permanent' takes the permanent (Sink into Stupor)
    aims = [re.sub(r"^spell or (?=(?:nonland )?permanent)", "", a) for a in re.findall(r"target ([^.,]*)", text)]
    theirs = [p for o in pos.opps if getattr(o, "alive", True) for p in o.battlefield if not {"hexproof", "shroud"} & set(p.keywords or [])]

    def there(a: str) -> bool:
        if re.match(r"(attacking|blocking|tapped)", a) or "you control" in a and "you don't control" not in a or "spell" in a:
            return False
        return a.startswith("creature") and any(p.is_creature for p in theirs) or \
            a.startswith(("nonland permanent", "permanent")) and any(not p.is_land for p in theirs)
    return bool(aims) and there(aims[0])


def _own_rocks(pos: Pos, cl: Any) -> list[Perm]:
    """Our rocks in play that a clone may enter as, the one that makes most first, never a legend."""
    ours = [] if cl.theirs else [p for p in pos.bf if may_copy(pos, cl, p) and "mana" in roles(p.card)
                                 and "Legendary" not in ((p.card or {}).get("supertypes") or [])]
    return sorted(ours, key=lambda p: (-_rock_mana(pos, p.name)[0], p.name))


def _enter_as_rock(q: Pos, st: Step, cl: Any) -> None:
    """A clone cast for its cast (tr-r11b fresh-02: Mirrormade) enters once the cast has returned a rock, as the best of those still there (tr-r16
    ia-seen-04 played on: Phyrexian Metamorph was planned as the Sol Ring its own cast returned, and the promised win stopped)."""
    st.picks = ()
    for t in _own_rocks(q, cl)[:1]:
        q.add(t.name, card=t.card, rules=list(q.rules(t)), tapped=q.hate.enter_tapped)
        st.picks = (t.name,)


def starts_loop(pos: Pos, name: str) -> bool:
    """A card that returns a rock of the loop when it is cast, whatever the pool holds now: a spell that needs nothing of the game but
    its mana, and no more of it than a few lands make."""
    c = pos.card(name)
    types = set(c.get("types") or [])
    cl = M.clone(c.get("rules"))
    if "Land" in types or not types or cl is not None and cl.cost or int(c.get("mana_value") or 0) > 5:
        return False
    return "untap_all" in roles(c) or _plain_spell(pos, name) if {"Instant", "Sorcery"} & types else True


def waits_for_a_spell(pos: Pos) -> bool:
    """Both rocks of a loop are in play and we hold nothing that starts it: the next spell drawn does."""
    return not pos.inf and _pair_in_play(pos) is not None and not any(starts_loop(pos, n) for n in pos.hand)


_EVOKE = re.compile(r"^evoke\W+(?:mdash;)?exile an? (white|blue|black|red|green) card from your hand", re.I)


def _evoked(pos: Pos, name: str) -> list[tuple[Step, Pos]]:
    """An incarnation cast for a card of its colour instead of mana: the cast is all we want, it is sacrificed as it enters."""
    m = next((m for r in pos.card(name).get("rules") or [] if (m := _EVOKE.match(str(r)))), None)
    if m is None or not castable_now(pos, name) or pos.hate.free_off or tax_of(pos, name):
        return []
    rest = list(pos.hand)
    rest.remove(name)
    give = [n for n in sorted(set(rest)) if R.COLOUR_WORDS[m[1].lower()] in M.card_colours(pos.card(n)) and "finisher" not in roles(pos.card(n))]
    if not give:
        return []
    lost = min(give, key=lambda n: (len(roles(pos.card(n))), n))
    q = pos.copy()
    q.drop(name)
    q.drop(lost)
    q.spent(name)
    q.gy = q.gy | {name}
    return [(Step("cast", name, cost="{0}", picks=(lost,), text=EVOKE), q)]


EVOKE = "evoke"


def _start_loop(pos: Pos) -> list[tuple[Step, Pos]]:
    """Both rocks of a loop in play: any spell of ours returns one of them to hand, and the loop runs from there. A spell that
    untaps our permanents does it too, and the rock that stays is untapped (tr-r10c fresh-07: Dramatic Reversal)."""
    got = _pair_in_play(pos)
    if got is None:
        return []
    inplay = {p.name: p for p in pos.bf}
    out = []
    for n in sorted(set(pos.hand), key=lambda n: (int(pos.card(n).get("mana_value") or 0), n)):
        types = pos.card(n).get("types") or []
        spell = {"Instant", "Sorcery"} & set(types)
        cl = M.clone(pos.card(n).get("rules"))
        untap = spell and "untap_all" in roles(pos.card(n))
        if "Land" in types or cl and cl.cost or not (
                untap or _plain_spell(pos, n) if spell else {"Creature", "Artifact", "Enchantment", "Planeswalker"} & set(types)):
            continue
        paid = ((_cast(pos, n) if _own_rocks(pos, cl) else []) if cl else _untaps(pos, n) if untap else _cast(pos, n) if spell else _permanent(pos, n) or _for_its_cast(pos, n))[:2]
        for st, q in paid or _evoked(pos, n):               # a second card only when mana does not do it
            back = min((inplay[got[0]], inplay[got[1]]), key=lambda p: (
                p.is_creature,                      # the one whose cast untaps the others first
                _rock_mana(pos, p.name, got)[0] if untap else not next(b.tapped for b in q.bf if b.id == p.id), p.mana_value, p.name))
            st.clear = str(back.id)
            q.leave(str(back.id))
            q.hand = q.hand + (back.name,)
            if cl:
                _enter_as_rock(q, st, cl)
            for p, free in _forbidders(pos)[:1] if spell and _digger_off(pos) else ():
                if _removes(pos.card(n), p):                # its own target is what forbids the look (Sink into Stupor at Cursed Totem)
                    st.picks, q.opps = (p.name,), free.opps
                    _unbanned(q, free)
            out.append((st, q))
        if len(out) >= 3:
            break
    return out


def _for_its_cast(pos: Pos, name: str) -> list[tuple[Step, Pos]]:
    """Mox Diamond without a land to discard: it does not stay, and it was cast."""
    if "you may discard a land card instead" not in " ".join(str(r) for r in pos.card(name).get("rules") or []).lower():
        return []
    out = _cast(pos, name)
    for _st, q in out:
        q.gy = q.gy | {name}
    return out


def _targets(pos: Pos, t: M.Tutor, own: str, wanted: set) -> list[str]:
    """Library cards this search may take that play one of the ``wanted`` roles (or are wanted by name)."""
    mv = int(pos.card(own).get("mana_value") or 0)
    return [n for n in sorted(pos.lib) if n != own and (n in wanted or roles(pos.card(n)) & wanted)
            and t.finds(pos.card(n), own_mv=mv)]


def _aims(pos: Pos, t: M.Tutor, own: str, wanted: set) -> list[tuple[str, ...]]:
    """What a search is made for: a wanted card, or a creature it puts into play whose own trigger searches for one (tr-r11e
    fresh-01: Chord of Calling for Trophy Mage for Basalt Monolith)."""
    out: list[tuple[str, ...]] = [(n,) for n in _targets(pos, t, own, wanted)]
    if t.dest != "battlefield" or pos.hate.cage:
        return out
    mv = int(pos.card(own).get("mana_value") or 0)
    for n in sorted(pos.lib):
        card = pos.card(n)
        if n == own or "Creature" not in (card.get("types") or []) or not t.finds(card, own_mv=mv):
            continue
        for u in M.tutors(card):
            if u.mode == "enters" and u.mv != "X" and not u.give:
                out += [(n, k) for k in _targets(pos, u, n, wanted) if k != n]
    return out


def _tutor_moves(pos: Pos, wanted: set) -> list[tuple[Step, Pos]]:
    if pos.hate.no_search or not pos.lib or not wanted:
        return []
    out: list[tuple[Step, Pos]] = []

    def found(q: Pos, t: M.Tutor, aim: tuple[str, ...]) -> bool:
        target = aim[0]
        if len(aim) > 1:                    # the creature, then what its trigger finds
            u = next(u for u in M.tutors(pos.card(target)) if u.mode == "enters")
            return found(q, t, aim[:1]) and found(q, u, aim[1:])
        q.lib = q.lib - {target}
        q.lib_size = max(0, q.lib_size - 1)
        if t.dest == "hand":
            q.hand = q.hand + (target,)
            return True
        types = pos.card(target).get("types") or []
        if "Creature" in types and pos.hate.cage:
            return False
        return (_enter_land(q, target) if "Land" in types else _entered(q, target)) is not None

    floated: set = set()
    for n in sorted(set(pos.hand)):
        for t in M.tutors(pos.card(n)):
            if t.mode in ("ability", "loyalty"):
                continue
            for aim in _aims(pos, t, n, wanted):
                target = aim[0]
                tmv = int(pos.card(target).get("mana_value") or 0)
                x = tmv if t.mv == "X" else 0
                if t.mode != "transmute" and not castable_now(pos, n, x):
                    continue
                for g in (_sacrifices(pos, t.give)[:4 if t.difference else 2] if t.give else [""]):
                    given = next((p for p in pos.bf if str(p.id) == g), None) if g else None
                    need = t.cost if t.mode == "transmute" else cost_of(pos, n)
                    base, more = need, max(0, tmv - given.mana_value) if t.difference else 0
                    if t.difference:
                        need += "{%d}" % more
                    # the difference is paid after the sacrifice, so what is given up makes its mana for the spell first
                    # or not at all (tr-r10: an untapped Arcane Signet and Lotus Petal were sacrificed, and Basalt
                    # Monolith went to the graveyard with nothing left for X)
                    # and what makes its mana by being sacrificed is one of the two, mana or cost (tr-r23 ia-seen-24 s1 rows 64 to 68: two
                    # Treasures were the mana of Reshape and its artifact, and it was announced and undone twice)
                    once = given is not None and any(s.sac and s.key == g for s in pos.sources())
                    if more and g not in floated:
                        floated.add(g)
                        out += _mana_first(pos, g)
                    ways = [(p, need, ()) for p in pays(pos, base, x=x, exclude=[g] if once else ()) + (pays(pos, base, x=x, prefer=[g]) if more and not once else [])]
                    for p, need, crew in ways or (_with_creatures(pos, n, x) if t.mode != "transmute" and not (g or more) else []):
                        q = pos.copy()
                        q.paid(p)
                        for e in crew:
                            q.tap(e.split(":")[1])
                        if more:
                            q.leave(g)
                            rest = pays(q, "{%d}" % more, keeps=("", "{G}", "{U}"))
                            if not rest:
                                continue
                            q.paid(rest[0])
                        if g:
                            q.leave(g)
                        q.drop(n)
                        if t.mode != "transmute":
                            q.spent(n)
                        if t.mode == "enters":
                            _entered(q, n)
                        else:
                            q.gy = q.gy | {n}
                        if found(q, t, aim):
                            out.append((Step("transmute" if t.mode == "transmute" else "cast", n, cost=need, x=x,
                                             picks=aim, give=given.name if given else "", pay=p, crew=crew,
                                             text="Transmute" if t.mode == "transmute" else ""), q))
    for p in pos.bf:
        for t in M.tutors(p.card):
            if t.mode == "ability" and not pos.off(p) and not (t.tap and (p.tapped or (p.is_creature and p.summoning_sick))):
                # what makes mana only while this is in play pays for it (tr-r10c seen-05: Moonsilver Key is Mox Opal's third
                # artifact, and Basalt Monolith needs the Opal's other mana)
                gone = pos.copy()
                gone.leave(str(p.id))
                left = {s.key for s in gone.sources()}
                last = [s.key for s in pos.sources() if s.key not in left and s.key != str(p.id)]
                for aim in _aims(pos, t, p.name, wanted):
                    for pay in (pays(pos, t.cost, exclude=[str(p.id)], ability=True, creature=p.is_creature, prefer=last) if last else []) + \
                            pays(pos, t.cost, exclude=[str(p.id)], ability=True, creature=p.is_creature):
                        q = pos.copy()
                        q.paid(pay)
                        q.leave(str(p.id))
                        if found(q, t, aim):
                            out.append((Step("activate", p.name, pid=str(p.id), cost=t.cost, picks=aim, pay=pay,
                                             text="Search your library"), q))
            elif t.mode == "loyalty" and not p.has("used loyalty"):
                left = int(p.counters.get("loyalty", 0) or _num((p.card or {}).get("loyalty")) or 4)
                for aim in _aims(pos, t, p.name, wanted):
                    x = int(pos.card(aim[0]).get("mana_value") or 0)
                    if x > left:
                        continue
                    q = pos.copy()
                    q.bf = [replace(b, keywords=set(b.keywords) | {"used loyalty"}, counters=dict(b.counters, loyalty=left - x))
                            if b is p else b for b in q.bf if b is not p or left > x]
                    if found(q, t, aim):
                        out.append((Step("loyalty", p.name, pid=str(p.id), x=x, picks=aim, text="Search your library"), q))
    return out


def _mana_first(pos: Pos, g: str) -> list[tuple[Step, Pos]]:
    """The mana of an artifact that a search gives up, floated before the search is cast: it pays the difference, which the spell's own colours cannot take
    from it (F-103, tr-r24 gf-seen-06 s2 row 24: Mana Vault untapped beside Kinnan, and Transmute Artifact took Mox Amber, the next turn's two green)."""
    s = next((s for s in pos.sources() if s.key == g and free_tap(s) and s.colours == {"C"}), None)
    if s is None:
        return []
    q = pos.copy()
    q.tap(g)
    q.pool = q.pool + Counter({"C": s.amount})
    return [(win_deckout._tap(pos, s, "C"), q)]


def _with_creatures(pos: Pos, name: str, x: int) -> list[tuple[Any, str, tuple]]:
    """A convoke spell whose colours our mana lacks while an engine pays the rest: (the payment, the cost that mana pays, the creatures tapped),
    with the fewest creatures (tr-r23 gf-fresh-06 s2 row 109: Kinnan and Elvish Spirit Guide are two green for Chord of Calling, and Prophet of
    Distortion draws the library in the turn Basalt Monolith starts)."""
    if not pos.inf or not pos.convoke or not convoke.has(pos.card(name)):
        return []
    cost, ctx = R.parse(cost_of(pos, name)), SimpleNamespace(catalogue=pos.cat)
    makes = {s.key for s in pos.sources()}
    crew = sorted(((p, convoke.colours(ctx, p)) for p in pos.bf if p.is_creature and not p.tapped and not {str(p.id)} & makes
                   and not str(p.id).startswith("~")), key=lambda c: convoke._worth(c[0]))
    pips = [p for p in cost.pips if p != R.COLOURLESS]
    if "/P}" in cost_of(pos, name) or len(pips) < len(cost.pips):
        return []
    for m in range(1, len(pips) + 1):
        for some in dict.fromkeys(tuple(sorted(c, key=sorted)) for c in combinations(pips, m)):
            pairs = convoke._match(some, crew)
            if pairs is None:
                continue
            left = list(pips)
            for pip in some:
                left.remove(pip)
            rest = "{X}" * ("{X}" in cost_of(pos, name)) + ("{%d}" % cost.generic if cost.generic else "") + "".join("{" + "/".join(sorted(p)) + "}" for p in left)
            got = pays(pos, rest, x=x)
            if got:
                return [(got[0], rest, tuple(f"{convoke.ENTRY}{p.id}:{c}" for p, c in pairs))]
    return []


def tutor_ways(pos: Pos, name: str, target: str = "") -> list[Step]:
    """The ways the tutor ``name`` in hand reaches ``target`` (without one: any card with a part in a win) with the mana
    there is now, all of its cost counted: X, a sacrifice, the mana value difference."""
    q = pos.copy()
    q.hand = (name,)
    want = {target} if target else {"rock", "maker", "outlet", "xoutlet", "converter", "bounce", "finisher", "treasures"}
    return [st for st, _q in _tutor_moves(q, want) if st.name == name]


def _sacrifices(pos: Pos, what: str) -> list[str]:
    """What a tutor's cost may take: nothing with a part in the win, tapped first; an artifact by mana value (Transmute
    Artifact pays the difference). Treasure Vault only makes colours, which other sources may make: it goes when nothing else can
    (tr-r15 ia-fresh-03: the Vault was the one artifact, and Reshape for Basalt Monolith stayed in hand). So does a rock whose tap pays no more than its
    untap with the mana maker we have (tr-r24 gf-fresh-20 s3 row 59: Grim Monolith beside Kinnan, and Transmute Artifact stayed in hand)."""
    out, last = [], []
    bonus = pos.bonus or int(any("maker" in roles(pos.card(n)) for n in set(pos.hand) | set(pos.command)))

    def endless(p: Perm) -> bool:
        k = M.untap_rock(pos.rules(p))
        return k is None or M.engine_net(k, bonus, pos.multiplier) > 0
    for p in pos.bf:
        if what.capitalize() not in pos.types(p) and not (what == "land" and p.is_land):
            continue
        part = roles(p.card) & {"rock", "converter", "outlet", "maker", "treasures", "bounce"}
        if str(p.id) == pos.rock or part - ({"treasures"} if "rock" not in part or endless(p) else {"treasures", "rock"}):
            continue
        (last if part else out).append((not p.tapped, -p.mana_value, p.name, str(p.id)))
    # a tapped second copy of a rock that stays tapped goes before all else: it gives nothing, and Simic Signet made our only colours
    # (F-103, tr-r21 ia-seen-03 s1 row 113: the Signet went for Reshape, with two tapped Grim Monoliths there)
    names = [p.name for p in pos.bf]
    twin = [str(p.id) for p in pos.bf if what == "artifact" and p.tapped and str(p.id) != pos.rock and names.count(p.name) > 1
            and "rock" in roles(p.card) and what.capitalize() in pos.types(p)][-1:]
    return twin + [x[3] for x in sorted(out) or sorted(last)]


def _copies(pos: Pos, wanted: set, colours: bool = False, grants: bool = False) -> list[tuple[Step, Pos]]:
    """A clone entering as a copy of a permanent on any battlefield that plays a wanted role (``colours``: that makes coloured
    mana; ``grants``: that lets our creatures tap for it)."""
    out = []

    def fits(t: Perm) -> bool:
        return bool(roles(t.card) & wanted) or colours and bool(R.mana_lines((t.card or {}).get("rules") or t.rules or [])) \
            or grants and grants_mana((t.card or {}).get("rules") or t.rules)
    for n in sorted(set(pos.hand)):
        rules = pos.card(n).get("rules")
        cl = M.clone(rules)
        if cl is None or not castable_now(pos, n):
            continue
        by_x: dict = {}
        for t in copy_targets(pos, cl):
            if fits(t):
                by_x.setdefault(copy_x(pos, n, t), []).append(t)
        for st0, q0 in [c for x in sorted(by_x) for c in _cast(pos, n, x)]:
            if cl.cost:
                more = pays(q0, cl.cost, ability=True)
                if not more:
                    continue
                q0.paid(more[0])
            for t in by_x[st0.x]:
                q, st = q0.copy(), replace(st0, picks=(t.name,), kind="copy" if cl.cost else "cast")
                add_copy(q, rules, t, tapped=pos.hate.enter_tapped)
                out.append((st, q))
    for p in pos.bf:
        cl = M.clone(pos.rules(p))
        if cl is None or not cl.cost or pos.off(p) or p.tapped:
            continue
        for t in copy_targets(pos, cl):
            if t.name == p.name or not fits(t):
                continue
            for pay in pays(pos, cl.cost, exclude=[str(p.id)], ability=True, creature=p.is_creature):
                q = pos.copy()
                q.paid(pay)
                q.leave(str(p.id))
                new = add_copy(q, pos.rules(p), t)
                if not p.summoning_sick and str(p.id) not in pos.fresh:         # it was here all along (the view marks only creatures)
                    q.bf = [replace(b, summoning_sick=False) if b is new else b for b in q.bf]
                    q._src = None
                out.append((Step("activate", p.name, pid=str(p.id), cost=cl.cost, picks=(t.name,), pay=pay,
                                 text="becomes a copy"), q))
    return out


def _land_moves(pos: Pos) -> list[tuple[Step, Pos]]:
    out = []
    if pos.land_drop:
        for n in sorted(set(pos.hand)):
            if "Land" not in (pos.card(n).get("types") or []):
                continue
            q = pos.copy()
            q.drop(n)
            q.land_drop = False
            _enter_land(q, n)
            out.append((Step("land", n), q))
    for p in pos.bf:
        text = " ".join(str(r) for r in pos.rules(p)).lower()
        m = R.FETCH_RE.search(text)
        if not p.is_land or p.tapped or not m or "sacrifice" not in text or pos.hate.no_search:
            continue
        kinds = {m.group(1).capitalize(), m.group(2).capitalize()}
        lands = [n for n in pos.lib if "Land" in (pos.card(n).get("types") or [])
                 and kinds & set(pos.card(n).get("subtypes") or [])]
        lands.sort(key=lambda n: (-len(R._produced(pos.card(n).get("rules") or []) & set("GU")), n))
        for n in lands[:2]:
            q = pos.copy()
            q.leave(str(p.id))
            q.life -= 1
            q.lib, q.lib_size = q.lib - {n}, q.lib_size - 1
            _enter_land(q, n)
            out.append((Step("crack", p.name, pid=str(p.id), picks=tuple([n] + [k for k in lands if k != n]),
                             text="Search your library"), q))
    return out


def missing_half(pos: Pos) -> set:
    """The halves of an engine we still have to find: a rock counts as had only with the makers we have (Kinnan makes
    nothing of Grim Monolith, so Basalt Monolith is still wanted), and a maker in hand only when our mana casts it."""
    most = {}
    for s in pos.sources():
        most[s.key] = max(most.get(s.key, 0), s.amount - s.cost.total)
    mana = sum(most.values()) + sum((pos.pool - pos.held()).values()) + 1
    cards = [p.card for p in pos.bf] + [pos.card(n) for n in pos.command] + \
        [c for n in set(pos.hand) if "maker" not in roles(c := pos.card(n)) or int(c.get("mana_value") or 0) <= mana]
    bonus = sum(M.tap_bonus((c or {}).get("rules") or []) for c in cards)
    mult = 1
    for c in cards:
        mult *= M.tap_multiplier((c or {}).get("rules") or [])
    rocks = [M.untap_rock((c or {}).get("rules") or []) for c in cards if "rock" in roles(c)]
    out = set()
    if not bonus and mult == 1:
        out.add("maker")
    if not any(M.engine_net(r, bonus, mult) > 0 for r in rocks):
        out.add("rock")
        if rocks:
            out.add("maker")
    if not rocks:
        out.add("rock")
    if out and mult == 1 and bonus and not rocks:
        out.discard("maker")
    return out


def _untaps(pos: Pos, name: str) -> list[tuple[Step, Pos]]:
    """A spell that untaps every nonland permanent of ours, while one is tapped: before, or for the spell's own cost (Kinnan and Sol Ring: three
    mana for it, two spent, and three more)."""
    out = []
    down = any(p.tapped and not p.is_land for p in pos.bf)
    land = {str(p.id) for p in pos.bf if p.is_land}
    rocks = [] if down else sorted({s.key for s in pos.sources() if s.key not in land and s.amount > 1 and not (s.sac or s.cost.total or s.life)})
    if down or rocks and castable_now(pos, name):
        ways = _cast(pos, name) if down else [w for r in rocks[:3] for w in _paid_with(pos, name, r)]
        for st, q in ways:
            q.bf = [p if p.is_land else replace(p, tapped=False) for p in q.bf]
            q.gy, q._src = q.gy | {name}, None
            out.append((st, q))
    return out


def _paid_with(pos: Pos, name: str, rock: str) -> list[tuple[Step, Pos]]:
    """The spell cast with this source's mana, what is over left floating."""
    cost = cost_of(pos, name)
    out = []
    for p in [p for p in pays(pos, cost, prefer=[rock]) if rock in p.used][:1]:
        q = pos.copy()
        q.paid(p)
        q.drop(name)
        q.spent(name)
        out.append((Step("cast", name, cost=cost, pay=p), q))
    return out


def _spell_mana(pos: Pos) -> list[tuple[Step, Pos]]:
    """A creature our next noncreature spell untaps makes its mana first; and the plain spells that untap it."""
    up = pos.untapped_by_spells()
    if not up:
        return []
    cheap = [n for n in sorted(set(pos.hand)) if not {"Creature", "Land"} & set(pos.card(n).get("types") or ["Land"]) and castable_now(pos, n)]
    out = []
    have = sum(s.amount for s in pos.sources()) + sum((pos.pool - pos.held()).values())
    if any(R.parse(cost_of(pos, n)).total <= have for n in cheap):
        for s in pos.sources():
            if s.key in up and not (s.cost.total or s.sac or s.life or s.spend) and len({frozenset(u) for u in s.units}) == 1:
                for c in sorted(s.colours & set("GU") or s.colours):
                    q = pos.copy()
                    q.tap(s.key)
                    q.pool = q.pool + Counter({c: s.amount})
                    out.append((win_deckout._tap(pos, s, c), q))
    if any(p.tapped and str(p.id) in up for p in pos.bf):
        for n in cheap:
            if {"Artifact", "Enchantment"} & set(pos.card(n).get("types") or []) and M.clone(pos.card(n).get("rules")) is None \
                    and not roles(pos.card(n)):
                out += _permanent(pos, n)
    return out


_BODIES = re.compile(r"add [^.]* for each creature you control", re.I)


def _counted(pos: Pos) -> set:
    """Our untapped permanents that make a mana for each creature we control (Gaea's Cradle)."""
    return {str(p.id) for p in pos.bf if not p.tapped and not pos.off(p) and _BODIES.search(" ".join(str(r) for r in pos.rules(p)))}


def _moves_finite(pos: Pos) -> list[tuple[Step, Pos]]:
    live = _live(pos)
    if live:
        # a rock that is tapped is untapped for its cost; a spell that untaps everything may do it for less (Dramatic Reversal: {1}{U} for {3})
        return live + [m for n in sorted(set(pos.hand)) if live[0][0].pay is not None and "untap_all" in roles(pos.card(n)) for m in _untaps(pos, n)]
    out: list[tuple[Step, Pos]] = []
    inplay = {p.name for p in pos.bf}
    held = set(pos.hand) | set(pos.command)
    wanted = missing_half(pos)
    counted = _counted(pos)
    for n in sorted(held):
        r = roles(pos.card(n))
        early = False
        if not r & {"rock", "maker", "mana", "bounce", "untap_all"}:
            # a cheap creature first: an outlet whose colour the engine's own costs would take, a body for a land that counts them
            # (tr-r14 ia-seen-03: Prophet of Distortion, then Kinnan; Gaea's Cradle makes two and Basalt Monolith untaps)
            early = "Creature" in (pos.card(n).get("types") or []) and int(pos.card(n).get("mana_value") or 0) <= 1 \
                and (counted or "outlet" in r) and not _no_body(pos.card(n)) and "{X}" not in str(pos.card(n).get("mana_cost"))
            if not early:
                continue
        if n in inplay and "Legendary" in (pos.card(n).get("supertypes") or []):
            continue
        if "untap_all" in r:
            out += _untaps(pos, n)
            continue
        if "mana" in r and "rock" not in r and int(pos.card(n).get("mana_value") or 0) > 2:
            continue
        out += _permanent(pos, n)
    out += _start_loop(pos)
    out += _spell_mana(pos)
    # two rocks in play and a spell to follow: the creature that turns them over is half an engine as well (tr-r11d fresh-06:
    # Invasion of Ikoria for Hullbreaker Horror, Sink into Stupor held)
    held = [n for n in set(pos.hand) if "Land" not in (pos.card(n).get("types") or [])]
    turn = {"bounce"} if len(held) > 1 and sum("mana" in roles(p.card) for p in pos.bf) > 1 \
        and not any("bounce" in roles(c) for c in [p.card for p in pos.bf] + [pos.card(n) for n in held]) else set()
    out += _tutor_moves(pos, wanted | turn)
    # a searcher that must be cast before it is activated (Moonsilver Key), or a clone of an engine half
    if wanted and not pos.hate.no_search:
        for n in sorted(pos.hand):
            if any(t.mode in ("ability", "loyalty") and _targets(pos, t, n, wanted) for t in M.tutors(pos.card(n))):
                out += _permanent(pos, n)
    if wanted:
        out += _copies(pos, wanted)
    return out + _land_moves(pos)


def outlets(pos: Pos) -> list[tuple[tuple, Perm, M.DrawOutlet]]:
    """Draw outlets in play that work now, cheapest first."""
    out = []
    for p in pos.bf:
        d = M.draw_outlet(pos.rules(p))
        if d is None or d.x_per_card or pos.off(p) or (d.everyone and not pos.goldfish) or d.everyone and _draws_us_out(pos, p):
            continue
        k = R.parse(d.cost)
        if any(c != R.COLOURLESS for c in k.pips) and not pos.any:
            continue
        out.append(((d.everyone, k.total, d.asks, p.name), p, d))
    return sorted(out, key=lambda t: t[0])


def _draws_us_out(pos: Pos, p: Perm) -> bool:
    """'Each player draws' beside 'whenever an opponent draws their second card each turn, you draw a card' (Faerie
    Mastermind): the second turn of it draws us one more for each opponent, so a library smaller than that is no draw.
    bench kp16: the last four cards were drawn that way, the finisher among them."""
    if pos.shared_draws >= 2 or not any("draws their second card each turn, you draw" in str(r).lower() for q in pos.bf for r in pos.rules(q)):
        return False
    return pos.lib_size < win_deckout.reserve(pos) - pos.shared_draws


FORCED = re.compile(r"whenever an opponent [^.]*?(?:, | and |, you | and you )draws? (?:a|one|two|that many) cards?")
SPARE = 6                                                       # cards left in the library where opponents' plays make us draw


def spare(pos: Pos, name: str) -> int:
    """Cards one big draw leaves in the library: a permanent of ours that must draw when an opponent does something (Wan Shi Tong at
    a search) loses the game at an empty one. tr-r21 gf-fresh-02: 48 of 48 drawn, a Vampiric Tutor before the attack, and we were out."""
    texts = [str(r).lower() for r in pos.card(name).get("rules") or ()] + [str(r).lower() for p in pos.bf for r in pos.rules(p)]
    return min(SPARE, max(0, pos.lib_size - 1)) if any(FORCED.search(t) and "may draw" not in t for t in texts) else 0


def can_draw_out(pos: Pos) -> bool:
    return not pos.hate.no_draw and pos.lib_size > 0 and pos.hate.draw_pain * pos.lib_size < pos.life


def _bars_finish(pos: Pos, hate: Hate | None = None) -> bool:
    """A finisher in hand that a restriction keeps from being cast at its size: Lavinia's land count, a spell limit used up."""
    q = replace(pos, hate=hate) if hate is not None else pos
    fins = [(n, f) for n in pos.hand for f in (M.finisher(pos.card(n)),) if f]
    return bool(fins) and not any(castable_now(q, n, f.min_x + X_MARGIN) for n, f in fins)


def _forbidders(pos: Pos) -> list[tuple[Perm, Pos]]:
    """An opponent's permanent that forbids what the win needs next, drawing the library (Orcish Bowmasters, a draw limit), casting
    the finisher (Lavinia, Azorius Renegade) or the ability of our digger (Cursed Totem), and the board without it; the one whose
    leaving helps most first."""
    draws, bars, digs = pos.lib_size > 0 and not can_draw_out(pos), _bars_finish(pos), _digger_off(pos)
    if not draws and not bars and not digs:
        return []
    out = []
    for i, o in enumerate(pos.opps):
        for p in o.battlefield:
            if p.is_land or {"hexproof", "shroud"} & set(p.keywords or []) or not re.search(
                    r"draws? a card|draw more than|can't cast|can't be cast|activated abilities of (creatures|artifacts)", " ".join(
                        str(r) for r in p.rules or (p.card or {}).get("rules") or ()).lower()):
                continue
            q = pos.copy()
            q.opps = tuple(replace(x, battlefield=[b for b in x.battlefield if b is not p]) if j == i else x for j, x in enumerate(pos.opps))
            _reread(q)
            if digs:                        # the engine writes the ban on the permanent it falls on, with the name of what bans
                q.bf = [replace(b, rules=[r for r in b.rules or [] if not ("ICON_RESTRICT" in str(r) and f"({p.name})" in str(r))]) for b in q.bf]
                q._src = None
            if draws and (q.hate.no_draw, q.hate.draw_pain) < (pos.hate.no_draw, pos.hate.draw_pain) or bars and not _bars_finish(q) or \
                    digs and not _digger_off(q):
                out.append((p, q))
    return sorted(out, key=lambda t: (draws and t[1].hate.no_draw, draws and t[1].hate.draw_pain, t[0].name, str(t[0].id)))


def _digger_off(pos: Pos) -> bool:
    """A digger of ours in play whose ability is forbidden."""
    return any(M.digger(pos.rules(p)) is not None and pos.off(p) for p in pos.bf)


def _unbanned(q: Pos, free: Pos) -> None:
    """Our permanents without the ban the engine wrote on them, once ``free`` is the board without what bans."""
    now = {str(b.id): b.rules for b in free.bf}
    q.bf = [replace(b, rules=now[str(b.id)]) if str(b.id) in now else b for b in q.bf]
    q._src = None
    _reread(q)


def _reread(q: Pos) -> None:
    """The restrictions of the board as it is now; a spell limit that is still there keeps its count."""
    h = read_hate(SimpleNamespace(me=SimpleNamespace(battlefield=q.bf), opponents=q.opps))
    held = q.hate.hushed
    q.hate = replace(h, noncreature_left=q.hate.noncreature_left if held or h.noncreature_left < 90 else 99,
                     spells_left=q.hate.spells_left if held == silenced.ALL or h.spells_left < 90 else 99, hushed=held)


def _return_spells(pos: Pos) -> list[str]:
    """Spells in hand cast for their cast alone, the cheapest first."""
    def ok(n: str) -> bool:
        c = pos.card(n)
        types = set(c.get("types") or [])
        if "Land" in types or M.finisher(c) or _enters_as_copy(c) or not castable_now(pos, n):
            return False
        return bool(types & {"Creature", "Artifact", "Enchantment", "Planeswalker"}) or _plain_spell(pos, n)
    return sorted({n for n in pos.hand if ok(n)}, key=lambda n: (int(pos.card(n).get("mana_value") or 0), n))


def _exchanger(card: dict[str, Any] | None) -> bool:
    """A creature that enters and is exchanged for a target creature of an opponent (Gilded Drake)."""
    return bool(card) and "Creature" in (card.get("types") or []) and any(re.search(
        r"when \{this\} enters, exchange control of \{this\} and (up to one )?target creature an opponent controls", M._clean(x).lower())
        for x in card.get("rules") or [])


def _removes(card: dict[str, Any] | None, p: Perm) -> bool:
    """An instant or sorcery that returns or destroys one target nonland permanent of an opponent like ``p``, with
    nothing else to pay and nothing given for it."""
    if not card or not {"Instant", "Sorcery"} & set(card.get("types") or []) or "{X}" in str(card.get("mana_cost") or ""):
        return False
    text = " ".join(M._clean(x) for x in card.get("rules") or []).lower()
    if re.search(r"additional cost|create|gift|choose|search|you lose|copy", text):
        return False
    m = re.match(r"(return|destroy|exile) target ([^.]*)", text)
    if not m or "you control" in m[2].replace("you don't control", ""):
        return False
    if m[1] == "destroy" and "indestructible" in (p.keywords or []):
        return False
    what = re.sub(r"^spell or (?=(nonland )?permanent)", "", m[2])
    return what.startswith(("nonland permanent", "permanent")) or p.is_creature and re.match(r"creature( an opponent controls| you don't control)?($| to its owner)", what) is not None


WAY_SPELLS = 3                  # spells tried as the first one, each with a search of its own


def _returning(pos: Pos, n: str, p: Perm, free: Pos) -> list[tuple[Step, Pos]]:
    """The spell ``n`` cast for our trigger, which returns the opposing ``p``; ``free``: the board without it."""
    spell = {"Instant", "Sorcery"} & set(pos.card(n).get("types") or [])
    out = []
    for st, q in (_cast(pos, n) if spell else _permanent(pos, n))[:1]:
        st.clear, q.opps = str(p.id), free.opps
        _unbanned(q, free)
        out.append((st, q))
    return out


def _clear_the_way(pos: Pos) -> list[tuple[Step, Pos]]:
    """One spell that takes away what forbids the win's next part, once the engine pays for it: the bounce trigger of a permanent of
    ours returns it (Hullbreaker Horror: tr-r13 fresh-06, 78 cards under Orcish Bowmasters at 40 life), a creature is exchanged for
    it (Gilded Drake: tr-r13 ia-fresh-03, Finale of Devastation over Lavinia's land count), or a spell returns or destroys it."""
    trigger = any(M.spell_bounce(pos.rules(p)) for p in pos.bf)
    # not with a card of the running loop: both would be in play, and the loop stands still (bench kw22)
    loop = (bounce_pair(pos) or colour_pair(pos) or ())[:2] if pos.rock == "bounce" else ()
    for p, free in _forbidders(pos)[:2]:
        for n in [n for n in _return_spells(pos) if n not in loop] if trigger else ():
            for st, q in _returning(pos, n, p, free):
                return [(st, q)]
        for n in sorted(pos.hand, key=lambda n: (int(pos.card(n).get("mana_value") or 0), n)):
            swap = p.is_creature and _exchanger(pos.card(n))
            if swap and any(b.name == p.name for b in pos.bf) and "Legendary" in ((p.card or {}).get("supertypes") or []) or \
                    not swap and not _removes(pos.card(n), p):
                continue
            for st, q in _cast(pos, n)[:1]:
                st.clear, st.picks, q.opps = str(p.id), (p.name,), free.opps
                _unbanned(q, free)
                if swap:                        # theirs from now on: a blocker
                    body = q.add(n)
                    q.bf = [b for b in q.bf if b is not body] + [replace(p, summoning_sick=True)]
                    q.opps = tuple(replace(x, battlefield=list(x.battlefield) + [replace(body, summoning_sick=False)])
                                   if any(b is p for b in o.battlefield) else x for o, x in zip(pos.opps, free.opps))
                    q._src = None
                _reread(q)
                return [(st, q)]
        if not trigger and pos.inf:             # the creature whose trigger does it is still in hand, with another spell to set it off
            for n in sorted(n for n in set(pos.hand) if M.spell_bounce(pos.card(n).get("rules"))):
                if any(s != n for s in _return_spells(pos)):
                    got = _permanent(pos, n)[:1]
                    if got:
                        return got
    return []


def dig_takes(pos: Pos, d: M.Digger) -> list[str]:
    return [n for n in sorted(pos.lib) if "Creature" in (pos.card(n).get("types") or [])
            and d.not_subtype not in (pos.card(n).get("subtypes") or [])]


def _shared(pos: Pos, n: str) -> bool:
    """An outlet all players draw from is the last choice (Faerie Mastermind before Thrasios)."""
    return any("each player draws" in str(r).lower() for r in pos.card(n).get("rules") or [])


def _dug(pos: Pos, d: M.Digger) -> dict:
    """What a dig can put into play: {card: the card it is there, itself or what it copies}."""
    as_what = {}
    for n in dig_takes(pos, d):
        c = pos.card(n)
        if _enters_as_copy(c):
            cl = M.clone(c.get("rules"))
            t = best_copy(pos, cl, c.get("rules"), within(pos, c, cl, 0))      # put into play, no mana is spent on it
            c = t.card if t is not None else c if win_loops.by_spent(c) else None
        if c and not _no_body(c):
            as_what[n] = c
    return as_what


def dig_picks(pos: Pos, d: M.Digger) -> tuple:
    """What a dig that is only a look takes, best first."""
    best = {"outlet": 0, "converter": 1, "bounce": 2, "treasures": 3, "maker": 4}
    as_what = _dug(pos, d)
    return tuple(sorted(as_what, key=lambda n: (min((best[r] for r in roles(as_what[n]) if r in best), default=9), _shared(pos, n),
                                                _enters_as_copy(pos.card(n)), -int(pos.card(n).get("mana_value") or 0), n)))


def _moves_live(pos: Pos) -> list[tuple[Step, Pos]]:
    any_ = pos.any
    names = set(pos.hand)
    draws = can_draw_out(pos)

    def mv(n: str) -> int:
        return int(pos.card(n).get("mana_value") or 0)
    # a colour maker first: it costs the engine's own mana and every later step may need colours
    if pos.converter() is None:
        for n in sorted(names, key=lambda n: (mv(n), n)):
            if "converter" in roles(pos.card(n)):
                got = [m for m in _permanent(pos, n) if not m[0].pay.used]
                if got:
                    return got[:1]
    if not any_:
        for p in pos.bf:
            c = M.converter(pos.rules(p))
            if c and c.treasures and not p.tapped and not pos.off(p) and not (p.is_creature and p.summoning_sick):
                q = pos.copy()
                q.leave(str(p.id))
                for _ in range(TREASURES_ANY):
                    q.add("Treasure Token", card={"name": "Treasure Token", "types": ["Artifact"]},
                          rules=["{T}, Sacrifice {this}: Add one mana of any color."])
                return [(Step("treasure", p.name, pid=str(p.id), cost="{X}" * c.cost, x=TREASURES, text="Treasure tokens"), q)]

    def drawn(q: Pos) -> Pos:
        q.life -= q.hate.draw_pain * q.lib_size
        q.hand = q.hand + tuple(sorted(q.lib))
        q.lib, q.lib_size = frozenset(), 0
        return q
    out: list[tuple[Step, Pos]] = []
    if not any_:
        # a spell-bounce creature and two rocks make the colours the engine does not
        start = _start_loop(pos)
        if start:
            return start[:1]
        if _rocks(pos) >= 2 and not any(M.spell_bounce(pos.rules(p)) for p in pos.bf):
            for n in sorted(names):
                if "bounce" in roles(pos.card(n)):
                    out += _permanent(pos, n)[:2]
    if not draws or _digger_off(pos) and not outlets(pos):
        clear = _clear_the_way(pos)
        if clear:
            return clear
    if draws:
        for n in sorted(names):
            d = M.draw_outlet(pos.card(n).get("rules"))
            if d is None or not castable_now(pos, n) or (d.everyone and not pos.goldfish):
                continue
            if d.x_per_card:
                for st, q in _cast(pos, n):
                    st.kind, st.x = "drawx", d.x_per_card * (pos.lib_size - spare(pos, n))
                    q.add(n)
                    out.append((st, drawn(q)))
            elif not outlets(pos):
                out += _permanent(pos, n)
        if any_ and any(m[0].kind == "drawx" for m in out):     # one spell draws it all
            return [next(m for m in out if m[0].kind == "drawx")]
        got = outlets(pos)[:2]                      # the second for when the engine refuses the first
        if got:
            return [(Step("draw", p.name, pid=str(p.id), cost=d.cost, text=d.text), drawn(pos.copy())) for _k, p, d in got]
        if out and any_:
            return [min(out, key=lambda m: (R.parse(m[0].cost).total, m[0].name))]
    if draws and _bars_finish(pos):
        clear = _clear_the_way(pos)
        if clear:
            return clear
    # coloured mana and a digger: any creature it may take is as good as in play
    if any_ and pos.lib and not pos.hate.cage:
        for p in pos.bf:
            d = M.digger(pos.rules(p))
            if d is None or pos.off(p):
                continue
            take = dig_takes(pos, d)
            want = [n for n in take if "converter" in roles(pos.card(n)) and pos.converter() is None]
            want += [n for n in take if draws and (o := M.draw_outlet(pos.card(n).get("rules"))) and not o.x_per_card
                     and not o.everyone]
            if not want and not draws:
                bad = [p for p, _q in _forbidders(pos)[:1]]
                want = [n for n in take if bad and M.spell_bounce(pos.card(n).get("rules")) and _return_spells(pos)]
            step = Step("dig", p.name, pid=str(p.id), cost=d.cost, picks=tuple(want), text=d.text)
            q = pos.copy()
            if want:
                q.lib, q.lib_size = q.lib - {want[-1]}, q.lib_size - 1
                _entered(q, want[-1])
                return [(step, q)]
            bodies = [n for n in take if not _no_body(pos.card(n)) and not _enters_as_copy(pos.card(n))]
            bodies.sort(key=lambda n: (not _has(pos, n, "trample"), n))
            if bodies:
                step.picks = tuple(bodies)
                for n in bodies:
                    q.lib, q.lib_size = q.lib - {n}, q.lib_size - 1
                    _entered(q, n)
                out.append((step, q))
    wanted = set()
    if draws and not outlets(pos):
        wanted.add("outlet")
    if not any_:
        wanted |= {"converter", "treasures"}
    if not any(M.finisher(pos.card(n)) for n in names):
        wanted.add("finisher")
    if any_ and not any(M.digger(pos.rules(p)) for p in pos.bf):
        wanted.add("digger")
        inplay = {p.name for p in pos.bf}
        for n in sorted(names | set(pos.command)):
            if "digger" in roles(pos.card(n)) and n not in inplay:
                out += _permanent(pos, n)[:1]
    # a clone is worth finding when what it can copy is on some battlefield (an opponent's Thrasios)
    if any(roles(p.card) & (wanted - {"finisher"}) for perms in [pos.bf] + [o.battlefield for o in pos.opps] for p in perms):
        wanted.add("clone")
    out += _tutor_moves(pos, wanted)
    out += _copies(pos, wanted - {"finisher", "clone"})
    if not any_:
        out += colour_copies(pos)
    for n in sorted(names):
        r = roles(pos.card(n))
        cl = M.clone(pos.card(n).get("rules"))
        if "tutor" in r and pos.lib and any(t.mode in ("ability", "loyalty") for t in M.tutors(pos.card(n))):
            out += _permanent(pos, n)
        elif cl is not None and cl.cost and "clone" in wanted:
            out += _permanent(pos, n)[:1]           # Mirage Mirror enters as itself and copies for mana
        elif not any_ and "mana" in r:
            out += _permanent(pos, n)[:1]
    if not any_:
        out += _land_moves(pos)
    return _again(pos) + out


_REFILLS = re.compile(r"when \{this\} enters, (?:(?:up to one )?target player puts all the cards from their graveyard on the bottom of their library"
                      r"|(?:you may )?shuffle your graveyard into your library)", re.I)
_RETURNS = re.compile(r"when \{this\} enters, (?:you may )?return target card from your graveyard to your hand", re.I)


_FROM_HAND = re.compile(r"((?:\{[^}]+\})+), discard [^:]*: (return target card from your graveyard to your hand)", re.I)


def from_hand(card: dict | None) -> re.Match | None:
    """The ability of a card in hand that returns a card from our graveyard: [1] its cost, [2] its words."""
    return next((m for r in (card or {}).get("rules") or [] if (m := _FROM_HAND.search(str(r)))), None)


def gives_back(card: dict | None) -> str:
    """How a permanent's own trigger gives us back a card we have used: "library" (our whole graveyard: Endurance), "hand" (one card:
    Eternal Witness), "channel" (one card, by an ability of the card in hand: Colossal Skyturtle), or "" for not at all."""
    text = " ".join(str(r) for r in (card or {}).get("rules") or [])
    return "library" if _REFILLS.search(text) else "hand" if _RETURNS.search(text) else "channel" if _FROM_HAND.search(text) else ""


def _used_finishers(pos: Pos) -> list[str]:
    return sorted(n for n in pos.gy if "finisher" in roles(pos.card(n)))


def _givers_in_play(pos: Pos) -> list[Perm]:
    """Our permanents that give a used card back once they are in hand again, where a spell-bounce creature of ours returns them."""
    if not any(M.spell_bounce(pos.rules(p)) for p in pos.bf):
        return []
    return [p for p in pos.bf if not p.is_token and str(p.id) != pos.rock and str(p.id) not in pos.copies and gives_back(pos.card(p.name))]


def _taken_up(pos: Pos) -> list[tuple[Step, Pos]]:
    """A spell cast for the trigger that returns such a permanent to our hand: it is cast, or its ability used, once more. tr-j1 ia-seen-02 s0
    row 1558: endless mana, Thrasios, Finale of Devastation used; Endurance and Colossal Skyturtle lay beside Hullbreaker Horror and the
    turn ended with 8 cards in the library and no win."""
    if any(gives_back(pos.card(n)) for n in pos.hand):
        return []
    loop = (bounce_pair(pos) or colour_pair(pos) or ())[:2] if pos.rock == "bounce" else ()
    spells = [n for n in _return_spells(pos) if n not in loop]
    out = []
    for p in sorted(_givers_in_play(pos), key=lambda p: (gives_back(pos.card(p.name)) == "library", p.name)):
        for n in spells:
            spell = {"Instant", "Sorcery"} & set(pos.card(n).get("types") or [])
            got = (_cast(pos, n) if spell else _permanent(pos, n))[:1]
            if got and any(str(b.id) == str(p.id) for b in got[0][1].bf):
                st, q = got[0]
                st.clear = str(p.id)
                q.leave(str(p.id))
                q.hand += (p.name,)
                q.again = True
                out.append((st, q))
                break
    return out


def _again(pos: Pos) -> list[tuple[Step, Pos]]:
    """The finisher has done its work as a tutor, or was discarded, and no other is left: what gives it back (tr-r14 gf-fresh-01:
    Finale of Devastation found Thrasios, the library was drawn, and Endurance puts Finale back to be drawn once more)."""
    gone = _used_finishers(pos)
    if not gone or any("finisher" in roles(pos.card(n)) for n in set(pos.hand) | pos.lib):
        return []
    out = []
    for n in sorted(set(pos.hand)):
        how = gives_back(pos.card(n))
        for st, q in _permanent(pos, n)[:2] if how in ("hand", "library") else ():
            if how == "hand":
                st.picks, q.hand, q.gy = (gone[0],), q.hand + (gone[0],), q.gy - {gone[0]}
            else:
                st.picks, q.lib, q.lib_size, q.gy = (pos.name,), q.lib | q.gy, q.lib_size + len(q.gy), frozenset()
                if not can_draw_out(q) or not outlets(q):
                    continue
            q.again = True
            out.append((st, q))
        # an ability of the card in hand (F-205, tr-r21 ia-fresh-03 s3 row 89: Finale of Devastation found Thrasios for X=2, the library was his to
        # draw, and Colossal Skyturtle's channel was never looked at)
        m = from_hand(pos.card(n))
        for p in pays(pos, m[1], ability=True, keeps=("", "{G}{G}"))[:2] if m is not None else ():
            q = pos.copy()
            q.paid(p)
            q.drop(n)
            q.hand, q.gy, q.again = q.hand + (gone[0],), (q.gy | {n}) - {gone[0]}, True
            out.append((Step("transmute", n, cost=m[1], picks=(gone[0],), pay=p, text=m[2]), q))
    return out or _taken_up(pos)


def moves(pos: Pos) -> list[tuple[Step, Pos]]:
    if pos.instant:
        return win_deckout.moves(pos)
    return _moves_live(pos) if pos.inf else _moves_finite(pos)


# ---- the proof -----------------------------------------------------------------------------------------------------

LAST_CARD = 1                   # left in the library when a draw is only for our protection: the attack may yet be stopped


def draw_first(pos: Pos) -> tuple[Step, Pos] | None:
    """The draw of our whole library that goes before a win the board already holds, so that the win meets the table with every counterspell we
    have; None when no ability in play draws, or when the draws would give an opponent something (Joe, 26 Dec 2026). A loop that casts its two
    rocks again and again gives a card with each cast where the table asks a tax for it (Rhystic Study). More cards stay where a permanent of ours
    may be made to draw (Wan Shi Tong, at an opponent's search)."""
    left = SPARE if spare(pos, "") else LAST_CARD
    if pos.lib_size <= left or not can_draw_out(pos) or pos.hate.draw_gift or pos.rock == "bounce" and pos.hate.cast_asks:
        return None
    got = next(((p, d) for _k, p, d in outlets(pos) if not d.everyone), None)
    if got is None:
        return None
    q = pos.copy()
    q.hand, q.lib, q.lib_size = q.hand + tuple(sorted(q.lib)), frozenset(), left
    return Step("draw", got[0].name, pid=str(got[0].id), cost=got[1].cost, text=got[1].text), q


def prove(pos: Pos, hint: Iterable[tuple] = (), banned: Iterable[tuple] = (), max_nodes: int = MAX_NODES,
          note: dict | None = None) -> Route | None:
    """``_prove``; where that finds nothing, an answer in hand may take away what forbids the win (unlock.py), or a card in hand bring the one part
    a loop lacks (fetched.py), and it is proved from there."""
    got = _prove(pos, hint, banned, max_nodes, note)
    if got is not None or pos.instant or pos.kill or pos.inf:
        return got
    from . import fetched, unlock
    hint = list(hint)

    def then(q: Pos) -> Route | None:
        return _prove(q, hint[1:], banned, max_nodes)
    way = unlock.first(pos, then, banned=banned) or fetched.first(pos, then, banned)
    return replace(way[1], steps=[*way[0], *way[1].steps], sigs=[]) if way is not None else None


def _prove(pos: Pos, hint: Iterable[tuple] = (), banned: Iterable[tuple] = (), max_nodes: int = MAX_NODES,
           note: dict | None = None) -> Route | None:
    """A win this turn from ``pos``, or None. ``hint``: the keys of the steps a committed plan still holds, followed
    first so a plan is not exchanged for another of the same worth. ``banned``: steps the engine refused. ``note``: takes
    the number of positions expanded (``nodes``) and the first ones with an engine running (``engine``), win or not."""
    if pos.kill:
        return None                     # no step is needed
    if pos.loops:
        plan = win_loops.solve(pos, banned)
        if plan is not None:
            return Route([Step("loop", a.name, act=a) for a in plan.acts], plan.uses, plan.why, plan.nodes, list(plan.sigs))
    if not (win_deckout.possible(pos) if pos.instant else pos.main and worth_searching(pos)):
        return None
    hint, banned = list(hint), set(banned)
    full = max(FULL_HAND, len(pos.hand))        # both the moves of a position and the cost of each grow with the hand
    max_nodes = max(1, max_nodes * FULL_HAND ** 2 // full ** 2)
    heap: list = [(0.0, 0, pos, [], 0)]
    seen: set = set()
    n = pushed = 0
    while heap and n < max_nodes and not work.out():
        _f, _i, p, steps, h = heapq.heappop(heap)
        k = p.key()
        if k in seen:
            continue
        seen.add(k)
        n += 1
        if note is not None:
            note["nodes"] = n
            if p.inf and len(note.setdefault("engine", [])) < 4:
                note["engine"].append(p)
                note.setdefault("engine_steps", []).append(steps)
        if p.inf:
            f = win_deckout.finish(p) if p.instant else finish(p)
            if f is not None and not any(s.key in banned for s in f[0]):
                got = draw_first(p) if p.draws_first and not p.instant else None
                if got is not None and got[0].key not in banned and (after := finish(got[1])) is not None:
                    return Route(steps + [got[0]] + after[0], after[1], after[2] + ", the deck is drawn first", n)
                return Route(steps + f[0], f[1], f[2], n)
        for st, q in moves(p):
            if st.key in banned or q.life < LIFE_FLOOR:
                continue
            pushed += 1
            on = h < len(hint) and st.key == hint[h]
            cost = len(steps) + 1 - (4 if on else 0) - (3 if q.inf else 0) - (2 if q.any else 0) - (6 if not q.lib_size or q.again else 0)
            heapq.heappush(heap, (float(cost), pushed, q, steps + [st], h + 1 if on else h))
    return None


def way_first(pos: Pos, route: Route | None, again: Any) -> Route | None:
    """``route``, or one as good (``again`` finds it from there) whose first spell returns what forbids our digger: while the loop's own rock
    goes back first, one counter on it leaves the ban in play (tr-r16 ia-seen-04 row 85 played on: Mental Misstep at Sol Ring, Cursed
    Totem stayed, and the turn was over)."""
    if route is None or not route.steps or pos.rock == "bounce" or not _digger_off(pos) or route.steps[0].clear or \
            not any(st.clear for st in route.steps) or not any(M.spell_bounce(pos.rules(p)) for p in pos.bf):
        return route
    for p, free in _forbidders(pos)[:1]:
        for n in _return_spells(pos)[:WAY_SPELLS]:
            for st, q in _returning(pos, n, p, free):
                if (got := again(q)) is not None and got.steps:
                    return replace(got, steps=[st, *got.steps])
    return route


def look(pos: Pos) -> Route | None:
    """No win is proved, but an engine in play pays the generic part of a digger's cost: one more look at the library for the
    coloured pips alone. Not a win and never counted as one; what it finds is proved afresh. The pips a finisher in hand
    needs stay. Without an engine: the set-up turn that is worth most next turn (``kinnan_dev.setup_route``), for a deck whose
    commander both makes mana and digs."""
    if pos.instant or not pos.main or pos.hate.unknown or pos.kill:
        return None
    return way_first(pos, _engine_look(pos), _engine_look) or (_setup(pos) if {"maker", "digger"} <= _commander_roles(pos) else None)


def _commander_roles(pos: Pos) -> set:
    out: set = set()
    for c in [pos.card(n) for n in pos.command] + [p.card for p in pos.bf if p.is_commander and (pos.own is None or p.name in pos.own)]:
        out |= roles(c)
    return out


def _setup(pos: Pos) -> Route | None:
    from . import kinnan_dev
    return kinnan_dev.setup_route(pos)


def digs_paid(q: Pos, d: M.Digger, most: int = 5) -> int:
    """How many digs the coloured mana pays with an engine running (at most ``most``)."""
    pips = "".join(re.findall(r"\{[WUBRG]\}", d.cost))
    return most if q.any or not pips else next((k for k in range(most, 0, -1) if pays(q, pips * k, ability=True, keeps=("",))), 0)


def more_digs(q: Pos, d: M.Digger) -> Step | None:
    """The step ``digs_with`` finds."""
    return digs_with(q, d)[1]


def digs_with(q: Pos, d: M.Digger) -> tuple[int, Step | None]:
    """The coloured source from hand (a rock, a copy of a mana creature, what lets our creatures tap for mana) that leaves mana for more digs than there are without,
    and how many it pays for then."""
    ways = colour_copies(q)
    for n in sorted(set(q.hand)):
        if not castable_now(q, n):
            continue
        if grants_mana(q.card(n).get("rules")):
            ways += [(st, granted(x)) for st, x in _permanent(q, n)]
        elif "mana" in roles(q.card(n)):
            ways += _permanent(q, n)[:1]
    ways += [(st, granted(x)) for st, x in _copies(q, set(), grants=True)]
    ways = [(st, x) for st, x in ways if coloured(x) > coloured(q)]
    now = digs_paid(q, d)
    k, _i, st = max(((digs_paid(x, d), -i, st) for i, (st, x) in enumerate(ways)), default=(now, 0, None))
    return (k, st) if k > now else (now, None)


def grants_mana(rules: Any) -> bool:
    """'Creatures you control have "{T}: Add one mana of any color."' (Enduring Vitality, Cryptolith Rite)."""
    return any(re.match(r"creatures you control have [\"']\{t\}: add ", str(r), re.I) for r in rules or [])


def granted(q: Pos) -> Pos:
    """The position with what our permanents give our creatures to tap for written on each of them."""
    q = q.copy()
    lines = [m[1] for p in q.bf for r in q.rules(p) if (m := re.match(r"creatures you control have [\"'](\{t\}: add .*)[\"']", str(r), re.I))]
    q.bf = [replace(p, rules=[*q.rules(p), *(g for g in lines if not any(g.lower() in str(r).lower() for r in q.rules(p)))]) if p.is_creature else p
            for p in q.bf]
    q._src = None
    return q


def _free_body(q: Pos) -> Step | None:
    """A creature or a mana rock in hand that asks for no colour: an engine that runs pays all of it, and gives up nothing (tr-r24 ia-seen-05 s0 row 146:
    Basalt Monolith with Kinnan, Spellskite in hand, and the turn was passed). The dearest first."""
    here, found = {p.name for p in q.bf}, []
    for n in sorted(set(q.hand)):
        c, cost = q.card(n), R.parse(cost_of(q, n))
        if "Legendary" in (c.get("supertypes") or []) and n in here or not ("Creature" in (c.get("types") or []) or roles(c) & {"mana", "rock"}):
            continue
        if not cost.total or any(p != R.COLOURLESS for p in cost.pips) or "{X}" in cost_of(q, n) or not castable_now(q, n):
            continue
        found += [(-cost.total, n, st) for st, _x in _permanent(q, n)[:1]]
    return min(found, key=lambda f: f[:2])[2] if found else None


def _spare_cards(q: Pos) -> Step | None:
    """With an engine running and no look payable any more: what draws for its mana. A permanent in play that draws for a tap, one in hand
    that needs no colour (The One Ring, F-028: tr-r17 gf-seen-01 rows 98-134, it stayed in hand), then what the colours left cast
    (tr-r18 ia-fresh-01 row 191, Rhystic Study)."""
    from .kinnan_dev import _drawer
    if q.hate.no_draw or q.hate.draw_pain or not q.lib:
        return None
    for p in q.bf:
        t = _drawer(q, p.card)
        if t is not None and not p.tapped and not q.off(p) and not (p.is_creature and p.summoning_sick):
            return Step("draw", p.name, pid=str(p.id), text=t.effect)
    now = _drawing_cast(q)
    if now is not None:
        return now
    # a coloured source first, when it casts one of them (tr-r23 ia-seen-11 s1 row 96: Mirage Mirror as an opponent's Arcane Signet makes {U}{U} with
    # Kinnan, and Consecrated Sphinx lay in hand)
    ways = _copies(q, set(), colours=True)
    for n in sorted(set(q.hand)):
        if "mana" in roles(q.card(n)) and castable_now(q, n):
            ways += _permanent(q, n)[:1]
    ways = [(st, x) for st, x in ways if coloured(x) > coloured(q) and _drawing_cast(x) is not None]
    return min(ways, key=lambda w: (-coloured(w[1]), w[0].name, w[0].picks))[0] if ways else None


def _drawing_cast(q: Pos) -> Step | None:
    """The permanent in hand that draws cards and is castable now; one that needs only our mana first."""
    from .kinnan_dev import _drawer
    here, found = {p.name for p in q.bf}, []
    for n in sorted(set(q.hand) - here):
        c = q.card(n)
        text = " ".join(str(r) for r in c.get("rules") or [])
        if {"Land", "Instant", "Sorcery"} & set(c.get("types") or ["Land"]) or not castable_now(q, n):
            continue
        if _drawer(q, c) is not None or re.search(r"\b(you|you may|may) draw (a|two) cards?", text, re.I) and (not q.answer or still_pays(q, *q.answer)):
            found += [(_drawer(q, c) is None, n, st) for st, _x in _permanent(q, n)[:1]]
    return min(found, key=lambda f: f[:2])[2] if found else None


def _look_pays(q: Pos, d: M.Digger, keep: str, creature: bool) -> list:
    """The payments of a look with an engine running, the one first that leaves the colours of most further looks: Kinnan's two mana of an
    elf pay {G} now and {G} again, two lands of both colours are gone after one (tr-r16 gf-fresh-01 row 109)."""
    got = pays(q, d.cost, ability=True, keeps=(keep,), creature=creature)
    most = digs_paid(q, d, 3)
    if not got or most < 2 or q.any:
        return got

    def after(g: Any) -> int:
        z = q.copy()
        z.paid(g)
        return digs_paid(z, d, 3)
    left = after(got[0])
    for k in dict.fromkeys(s.key for s in q.sources() if s.amount > 1 and s.colours and not s.sac) if left < most - 1 else ():
        for g in pays(q, d.cost, ability=True, keeps=(keep,), creature=creature, prefer=(k,))[:1]:
            if (n := after(g)) > left:
                got, left = [g, *got], n
    return got


def _drawer_first(q: Pos, fin: str, dig: Any, order: tuple) -> Step | None:
    """The finisher in hand, cast now for a permanent that draws the library, when the dig would take its colours or cannot be paid: the one is certain,
    the other looks at a few cards and leaves the finisher in hand (Kinnan's two digs left Finale of Devastation there, and the next turn was
    the opponent's; no win was proved, for our creatures entered tapped)."""
    if not fin or q.any or outlets(q) or not castable_now(q, fin):
        return None
    if dig is not None:
        z = q.copy()
        z.paid(dig)
        if castable_now(z, fin):
            return None
    ways = [st for st, x in moves(q) if st.name == fin and st.picks and outlets(x)]
    return min(ways, key=lambda st: order.index(st.picks[0]) if st.picks[0] in order else len(order), default=None)


def _winning_draws(pos: Pos, first: Step, q: Pos) -> Route | None:
    """No look is payable and what each draw costs us forbids drawing the library, but the engine pays for single draws: one is made while a
    card that wins from here comes, on average, well before our life runs short (tr-r23 ia-fresh-15 s1 row 685: endless mana, Prophet of
    Distortion, 32 life under Orcish Bowmasters; each of 14 cards among 51 won, and the turn was passed)."""
    if first.kind != "engine" or q.hate.no_draw or can_draw_out(q) or q.lib_size <= REACH_LIBRARY:
        return None
    out = next(((p, d) for _k, p, d in outlets(q) if not d.everyone), None)
    most = (q.life - REACH_LIFE) // max(1, q.hate.draw_pain)
    if out is None or most < 1:
        return None

    def wins(n: str) -> bool:
        z = pos.copy()
        z.hand, z.lib, z.lib_size, z.life = z.hand + (n,), z.lib - {n}, z.lib_size - 1, z.life - z.hate.draw_pain
        return prove(z) is not None
    found = tuple(n for n in sorted(q.lib) if wins(n))
    if not found or (q.lib_size + 1) // (len(found) + 1) + 1 > most:
        return None
    p, d = out
    return Route([first, Step("draw", p.name, pid=str(p.id), cost=d.cost, text=d.text, picks=found)],
                 why=f"a look, not a win (each of {len(found)} cards in {q.lib_size} wins)")


def _engine_look(pos: Pos) -> Route | None:
    if pos.hate.cage or not pos.lib:
        return None
    fin = next((n for n in sorted(pos.hand) if "finisher" in roles(pos.card(n))), "")
    keep = "".join(re.findall(r"\{[WUBRG]\}", cost_of(pos, fin))) if fin else ""
    runs = [([st], q) for st, q in _live(pos)[:1]] or [([st, on], q) for st, r in _start_loop(pos) for on, q in _live(r)[:1]]
    best = None
    for steps, q in runs:
        if _digger_off(q) and (free := _clear_the_way(q)):          # one more spell of the loop returns Cursed Totem
            steps, q = [*steps, free[0][0]], free[0][1]
        for p in q.bf:
            d = M.digger(q.rules(p))
            if d is None or q.off(p):
                continue
            got = _look_pays(q, d, keep, p.is_creature)
            if steps[-1].kind == "engine" and (sure := _drawer_first(q, fin, got[0] if got else None, dig_picks(q, d))) is not None:
                return Route([*steps, sure], why="a look, not a win (it finds what draws the library)")
            take = dig_takes(q, d)
            if not take:
                continue
            more = more_digs(q, d) if steps[-1].kind == "engine" else None      # a coloured source first, when it pays for one more dig than it costs
            if more is not None:
                return Route([*steps, more], why="a look, not a win (its colours first)")
            if not got:
                last = (_spare_cards(q) or _free_body(q)) if steps[-1].kind == "engine" and not fin else None
                if last is not None:
                    return Route([*steps, last], why="a look, not a win (the engine's mana casts what is in hand)")
                continue
            n = digs_paid(q, d)
            if best is None or n > best[0]:
                best = n, Route([*steps, Step("dig", p.name, pid=str(p.id), cost=d.cost, picks=dig_picks(q, d), pay=got[0], text=d.text)], why="a look, not a win")
            break
    if best is not None or not runs:
        return best[1] if best is not None else None
    return _winning_draws(pos, runs[0][0][0], runs[0][1])


# ---- above an opposing object -----------------------------------------------------------------------------------------

REACH_LIFE = 5                  # life that draws under Orcish Bowmasters must leave
REACH_LIBRARY = 3               # cards that stay in the library


def without(pos: Pos, item: dict, what: str, ours: Iterable[dict] = ()) -> Pos:
    """The main phase after an opposing object has resolved: ``what`` it forbids us (silenced.reaches), else what it names of ours is gone.
    ``ours``: our own objects below it, which resolve after it unless it names them; a spell among them is in no zone of the position."""
    q = pos.copy()
    q.main = True
    if what:
        q.hate = replace(q.hate, noncreature_left=0, spells_left=0 if what == silenced.ALL else q.hate.spells_left, hushed=what)
    named = {str(t.get("id")) for t in item.get("targets") or [] if isinstance(t, dict)}
    q.bf, q._src = [p for p in q.bf if str(p.id) not in named], None
    for it in ours:
        n = str(it.get("name"))
        if str(it.get("id") or "") in named or names_target(item, n):
            continue
        if not it.get("ability_text"):
            if not {"Instant", "Sorcery"} & set(q.card(n).get("types") or []):
                _entered(q, n)
        elif "untap" in str(it["ability_text"]).lower():
            rock = next((p for p in q.bf if p.name == n), None)
            q.bf = [replace(p, tapped=False) if p is rock else p for p in q.bf]
    return q


def reach(pos: Pos, want: Iterable[str], at: str = "") -> Route | None:
    """The next step towards one of the cards ``want`` while an opposing object waits on the stack below: an engine in play makes the
    mana and nothing but its abilities, a draw and a dig are used, all of them at instant speed. A card of ``want`` in our hand is cast (``at`` the object). None
    when no card that can still be found could be paid for, or the looks would cost our life or our library (tr-r17 ia-fresh-01 row 193:
    Orim's Chant over Kinnan and Basalt Monolith, Force of Negation some cards down)."""
    if pos.hate.unknown or pos.hate.spells_left < 1:
        return None
    first, q = next(((st, q) for st, q in _live(pos)[:1] if st.kind == "engine"), (None, None))
    if q is None:
        return None
    cards = sorted(n for n in set(want) if "Creature" in (q.card(n).get("types") or []) or q.hate.noncreature_left > 0)
    paid = {n: got[0] for n in cards for got in [pays(q, cost_of(q, n), keeps=("",))] if got}
    held = min((n for n in paid if n in q.hand), key=lambda n: (R.parse(cost_of(q, n)).total, n), default=None)
    if held is not None:
        return Route([first, Step("cast", held, cost=cost_of(q, held), picks=(at,), pay=paid[held])], why=f"{held} is in hand")
    left = tuple(n for n in paid if n in q.lib)
    size = q.lib_size
    if not left or size <= REACH_LIBRARY:
        return None
    each = (size + 1) // (len(left) + 1) + 1                # the draws until one of them comes, on average
    draws = not q.hate.no_draw and q.hate.draw_pain * each <= q.life - REACH_LIFE
    if not draws:
        return None
    why = f"one of {len(left)} answers in {size} cards"
    for _k, p, d in outlets(q):
        if not d.everyone:
            return Route([first, Step("draw", p.name, pid=str(p.id), cost=d.cost, text=d.text, picks=left)], why=why)
    for p in q.bf if not q.hate.cage else ():
        d = M.digger(q.rules(p))
        if d is None or q.off(p):
            continue
        there = _dug(q, d)
        picks = tuple(n for n in dig_picks(q, d) if (o := M.draw_outlet(there[n].get("rules"))) is not None and not o.everyone and not o.x_per_card)
        got = pays(q, d.cost, ability=True, keeps=("",), creature=p.is_creature) if picks else ()
        if got:
            return Route([first, Step("dig", p.name, pid=str(p.id), cost=d.cost, picks=picks, pay=got[0], text=d.text)], why=f"a card that draws, then {why}")
    return None
