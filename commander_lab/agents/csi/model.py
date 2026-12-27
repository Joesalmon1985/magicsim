"""CSI-001 abstract game model: the seat-visible state the planner searches, and each card's effect on it.

``AState`` holds only what this seat may know: our hand, our untapped mana sources and floating mana, our
graveyard and exile, and the *set* of cards still in our library inferred from the decklist (never its order).
``actions`` lists what the model lets us do now; ``apply`` returns the state after one action. The planner
(planner.py) searches these with a bounded depth to verify a winning sequence this turn, and estimates the
chance of winning next turn when none exists.

The model is deliberately conservative: an action it does not understand is not offered, mana is paid greedily
with the scarcest colours first, Lion's Eye Diamond's mana discards the hand, an opponent picks the worst card
of a pile, and a random discard is counted at its expected loss. It never claims a win the real game could not
reach with the cards and mana it holds.
"""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from math import comb
from itertools import combinations
from dataclasses import dataclass, field, fields
from dataclasses import replace as _dc_replace
from typing import Any, Iterable

from .knowledge import DUAL_TYPES, FETCH_TYPES, TYPE_COLOUR, knowledge
from . import borrowed, capability as K, kinnan as kn, parts, searching

ANY = "WUBRG"
# Simian Spirit Guide's exile-for-{R} as a model action: off, the engine never offers it (see actions())
GUIDE_USABLE = False
# ... but a payment can name it: in hand it is a one-shot {R} source of pay(), and the player's mana plan names
# the card in hand, which XMage activates from the hand zone (the bridge's auto-pay looks only at permanents)
HAND_GUIDES = ("Simian Spirit Guide", "Elvish Spirit Guide")      # the second is a source only with the part ``sources`` (state.py)
GUIDE_PAYS = True
ORACLE, CONSULT, PACT = "Thassa's Oracle", "Demonic Consultation", "Tainted Pact"
BREACH, LED, FREEZE = "Underworld Breach", "Lion's Eye Diamond", "Brain Freeze"
RECLAIM = "Sevinne's Reclamation"      # {2}{W} sorcery, flashback {4}{W}: target permanent card of MV <= 3 back
RECLAIM_FLASHBACK = "{4}{W}"
RECLAIM_TARGETS = ("Thassa's Oracle", "Underworld Breach", "Lion's Eye Diamond", "Lotus Petal")
# By its copy, for each target of a spell cast from the graveyard. The engine lets the original resolve first, asks then, and puts the copy on the stack below what
# the original's card triggered: the Oracle comes by the copy, with Breach there for her trigger, never the other way round (tr-r24 gf-seen-17 s1 rows 106 to 110)
COPY_BRINGS = {"Underworld Breach": ("Lion's Eye Diamond", "Lotus Petal", "Thassa's Oracle")}
NECRO = "Necropotence"                # in play, every card we discard is exiled from the graveyard
PARTNERS = (CONSULT, PACT)


# ---- costs ------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Cost:
    pips: tuple[str, ...] = ()        # coloured pips, each a string of acceptable colours ("U", "UB" for hybrid)
    generic: int = 0
    life_pips: int = 0                # Phyrexian pips that may be paid with 2 life each
    life_colours: str = ""            # their colours, one letter each ("" for a cost made without them: any mana)

    @property
    def total(self) -> int:
        return len(self.pips) + self.generic + self.life_pips


def parse(cost: str | None) -> Cost:
    pips: list[str] = []
    generic = life = 0
    by_life = ""
    for sym in re.findall(r"\{([^}]+)\}", cost or ""):
        s = sym.upper()
        if s.isdigit():
            generic += int(s)
        elif s == "X":
            continue
        elif "/P" in s:
            life += 1
            by_life += s[0]
        elif "/" in s:
            a, b = s.split("/", 1)
            if a.isdigit():
                pips.append(b)         # {2/W}: treat as W
            else:
                pips.append(a + b)
        elif s == "C":
            pips.append("C")
        elif s in ANY:
            pips.append(s)
    return Cost(tuple(pips), generic, life, by_life)


# ---- sources ----------------------------------------------------------------------------------------------

def replace(obj, **changes):
    """dataclasses.replace, fast for the model's state: AState is a frozen dataclass without __post_init__ or
    slots, so a copy of its __dict__ is the same object dataclasses.replace builds, in a fraction of the time (the
    search makes hundreds of thousands of them; csi-dev40a g09 row 331 spent half its 9 s in replace)."""
    if type(obj) is AState:
        new = object.__new__(AState)
        d = new.__dict__
        d.update(obj.__dict__)
        d.update(changes)
        if len(d) != len(_ASTATE_FIELDS):
            raise TypeError(f"AState has no field {sorted(set(changes) - _ASTATE_FIELDS)}")
        return new
    return _dc_replace(obj, **changes)

@dataclass(frozen=True)
class Src:
    name: str
    colours: str                      # colours one activation can make ("C" colourless, "WUBRG" any)
    amount: int = 1
    one_shot: bool = False            # Lotus Petal, Mana Vault's single use this model counts
    pain: int = 0                     # life per activation for coloured mana
    land: bool = False
    free_c: bool = False              # it makes {C} without that life (a Talisman, a pain land)
    legend: str = ""                  # the colours it makes for a legendary spell alone (Delighted Halfling)

    # the dataclass's own hash and repr, computed once per object: the search asks for them millions of times
    def __hash__(self) -> int:
        h = self.__dict__.get("_h")
        if h is None:
            h = self.__dict__["_h"] = hash((self.name, self.colours, self.amount, self.one_shot, self.pain, self.land))
        return h

    def order(self) -> str:
        o = self.__dict__.get("_o")
        if o is None:
            o = self.__dict__["_o"] = repr(self)
        return o


@dataclass(frozen=True)
class AState:
    hand: tuple[str, ...]
    sources: tuple[Src, ...]          # untapped, usable now
    tapped: tuple[Src, ...] = ()      # used this turn; they untap next turn (one-shots do not come back)
    pool: tuple[tuple[str, int], ...] = ()
    graveyard: frozenset[str] = frozenset()
    exile: frozenset[str] = frozenset()
    library: frozenset[str] = frozenset()
    library_size: int = 0
    battlefield: frozenset[str] = frozenset()   # names of our permanents (non-mana ones included)
    creatures: int = 0
    tapped_bodies: int = 0            # our creatures that are tapped (they cannot attack: Kinnan's Finale attackers)
    walls: tuple[int, ...] = ()       # untapped creatures of each living opponent, most first (kinnan.finale_reaches)
    artifacts: int = 0
    land_drop: bool = True
    pact: bool = False                # Tainted Pact may be cast as a search for the Breach loop (turbo.digs)
    closing: bool = False             # our end step, noncreature spells at instant speed: the Breach loop runs, no Oracle comes (turbo.closing)
    life: int = 40
    sorcery: bool = True              # our main phase with an empty stack
    my_turn: bool = True
    own_turn: int = 0                 # our turn number (0: unknown); Starting Town enters tapped after our third
    main: bool = True                 # our main phase (the Breach loop executor runs only there)
    storm: int = 0
    breach: bool = False
    flash: int = 0                    # spells as though they had flash: 2 all (Borne Upon a Wind), 1 noncreature
                                      # only (Valley Floodcaller; csi-dev40g g40 cast Thassa's Oracle at end of turn)
    oracle_trigger: bool = False      # Thassa's Oracle's trigger is on the stack (a partner in response wins)
    library_gone: bool = False        # a partner resolved: the library is exiled
    devotion: int = 0                 # blue devotion from permanents already on the battlefield
    noncreature_left: int = 99        # noncreature spells we may still cast this turn (Deafening Silence: one a turn)
    cavern: str = ""                  # the creature type our Cavern of Souls names; "" when it names none yet
    dearer: tuple = ()                # what permanents in play add to our spells' costs (spelltax.Tax); () when nothing does
    noncreature_mv_cap: int = 99      # highest mana value our noncreature spells may have (an opposing Lavinia, Azorius
                                      # Renegade: our land count); read by the Kinnan win check (kinnan.check_win)
    artifact_lock: bool = False       # an opponent's Collector Ouphe, Null Rod or Stony Silence: artifacts' activated
                                      # abilities (mana rocks, Basalt Monolith's untap) cannot be activated
    no_search: bool = False           # a permanent takes, forbids or limits our searches: no tutor or fetch land finds its card (searching.py)
    slow: bool = False                # an opponent's permanent makes our artifacts enter tapped (Spider-Woman, Stunning Savior)
    asleep: frozenset = frozenset()   # our artifacts that entered so this turn: Lion's Eye Diamond, Wishclaw Talisman
    locks: tuple = ()                 # what a card of our hand can take away of an opponent's that bars us from something, and what then holds of the fields
                                      # above: (our card, the permanent, its owner may copy the spell, ((field, value), ...)); one a line (state._locks)
    top: tuple[str, ...] = ()         # known cards on top of the library (Vampiric Tutor, Imperial Seal)
    opp_colours: str = ""             # colours opponents' lands could produce (Exotic Orchard, Fellwar Stone)
    won: str = ""                     # the winning line, once the model reaches a win
    risk: float = 0.0                 # probability the sequence fails on a random outcome (Gamble)
    at_risk: str = ""                 # the card a random discard still to come was cast for (Gamble's target); it may
                                      # take any card in hand: ``discards``
    dug: int = 0                      # unknown cards Ad Nauseam / Wheel of Fortune put in hand (not modelled one by one)
    fail_next: float = 0.0            # when a risky win fails: the chance to win next turn instead (Ad Nauseam)
    fetches: tuple[str, ...] = ()     # our untapped fetch lands on the battlefield, not yet cracked
    sacrificed: frozenset = frozenset()   # lands sacrificed for Rain of Filth's {B} this turn (gone next turn)
    forced: int = 0                   # permanents of ours that draw when an opponent acts, wanted or not (own_draws.py)
    tithe_rate: float = 0.0           # Treasures Smothering Tithe makes per opponent draw, as observed (state._tithe)
    deck: str = ""                    # "" Blue Farm (the default model), "kinnan": Kinnan's engines and outlets
    command: tuple = ()               # (commander, cost with tax) still in the command zone, castable by the search
    trail: tuple[str, ...] = ()       # actions taken, for explanations
    maybe: frozenset = frozenset()    # cards that may still be in the library after our Tainted Pact dug
                                      # to a named card: with it, `library` is empty and `gone` counts what was exiled on average
    gone: int = 0
    later: bool = False               # a turn of ours after this one, looked at to value this one (next_turn)
    teferi: bool = False              # a living opponent controls Teferi, Time Raveler: we cast spells only when we could
                                      # cast a sorcery (empty stack, our main phase); no response to our own spell or trigger

    # the opponents' cards a spell of ours lets us cast this turn (borrowed.py)
    graves: frozenset = frozenset()   # what it would lend, while we have it
    lent: frozenset = frozenset()     # what we may cast from exile now
    ours: frozenset = frozenset()     # those of them that are our own cards, turned up from our library
    theirs: frozenset = frozenset()   # what we have cast of it: it never comes to our graveyard
    any_mana: bool = False            # the spell being cast is theirs: mana of any type pays for it

    def __deepcopy__(self, memo):
        """A state never changes: a copied pilot (foresee.ghost) shares it. Copied field by field, a memory that leads back to it asked for its hash too early."""
        return self

    # read only in a kit state (turbo.py); every other state leaves them as they are
    kit: str = ""                     # turbo mana and a commander's body are modelled ("" for the other decks)
    bodies: tuple[str, ...] = ()      # our creatures in play by name
    tax: tuple = ()                   # (commander, its next cost) for every commander, wherever it is
    spent: tuple[Src, ...] = ()       # used sources that do not untap by themselves (Mana Vault, Grim Monolith)
    regrown: frozenset = frozenset()  # cards in our graveyard that have flashback this turn
    opp_hand: int = 0                 # cards in the largest hand of an opponent
    guard: str = ""                   # a commander in play frees an answer for the win of this turn: "other" gives up another creature,
                                      # "back" sends a commander given up to the command zone (interact/protect.guard_commander)
    cards: Any = None                 # the catalogue (_Same): a payment that gives up a creature reads its types
    table: Any = field(default=None, compare=False)      # the opponents, in a game where they play (turbo.Table)

    def pool_counter(self) -> Counter:
        return Counter(dict(self.pool))

    def with_pool(self, c: Counter) -> "AState":
        return replace(self, pool=tuple(sorted((k, v) for k, v in c.items() if v > 0)))

    @property
    def mana_total(self) -> int:
        return sum(s.amount for s in self.sources) + sum(v for _k, v in self.pool)

    def key(self) -> tuple:
        return (tuple(sorted(self.hand)), tuple(sorted(self.sources, key=Src.order)), self.pool, self.graveyard,
                self.exile, self.battlefield, self.land_drop, self.life // 5, self.sorcery, self.breach, self.flash,
                self.oracle_trigger, self.library_gone, self.top, self.storm > 0, self.fetches) + ((True,) if self.teferi else ()) + (("later",) if self.later else ()) + ((self.maybe,) if self.gone else ()) \
            + ((self.noncreature_left,) if self.noncreature_left < 40 else ()) + (turbo.key(self) if self.kit else ()) + ((draws(self),) if NECRO in self.battlefield else ()) \
            + ((self.dearer, self.storm) if self.dearer else ()) + ((self.cavern,) if self.cavern else ()) \
            + (("no search",) if self.no_search else ()) + (("locked", len(self.locks)) if self.locks else ()) + (("lent", self.lent, self.theirs, self.ours) if self.lent or self.theirs else ())


def can_make(src: Src, colour: str, opp: str) -> bool:
    cols = src.colours
    if cols == "opponents":
        cols = opp
    if colour == "C":
        return True          # any mana pays a colourless-only pip in this model (no {C} costs in Blue Farm)
    return colour in cols


def src_colours(src: Src, opp: str) -> str:
    return opp if src.colours == "opponents" else src.colours


# what a colour is worth keeping for later in the turn: Thassa's Oracle's {U}{U}, a partner's {B}, then Breach's {R}
KEEP_WORTH = {"U": 3.0, "B": 2.5, "R": 1.0, "W": 0.6, "G": 0.1, "C": 0.0}


@lru_cache(maxsize=None)              # a handful of colour strings
def _keep_worth(cols: str) -> float:
    return sum(KEEP_WORTH.get(c, 0.0) for c in cols)


FLOAT_ON = "<float on>"      # in a preference: the sources named with it pay a generic cost before coloured mana that floats
POOL = "<pool>"      # a trace entry paid from mana already floating, not from a source


_PAID: dict = {}
PAID_MAX = 100_000


def _hurts(src: Src, coloured: bool) -> int:
    """The life one activation takes: Mana Confluence, City of Brass and Ancient Tomb whatever it pays, Starting Town and a pain
    land only for a colour."""
    if not src.pain or coloured:
        return src.pain
    k = knowledge(src.name)
    return 0 if src.free_c or k is not None and k.params.get("free_c") else src.pain


def _pay_plan(s: AState, cost: Cost, life_ok: bool, trace: list | None,
              prefer: frozenset[str]) -> tuple[tuple[Src, ...], tuple[Src, ...], int, Counter] | None:
    """The payment itself: the sources left, those used, life and pool after it. Reads of `s` only what pay's key names."""
    pool = s.pool_counter()
    floating = Counter(pool)        # mana already in the pool: paid as pool entries (POOL) in the trace
    opp = s.opp_colours
    # a source copying opponents' colours (Fellwar Stone, Exotic Orchard) makes nothing when they have none
    sources = [x for x in s.sources if src_colours(x, opp)]
    used: list[Src] = []
    life = s.life

    def take_from_pool(colours: str) -> bool:
        for c in sorted(pool, key=lambda k: (k not in colours, k)):
            if pool[c] > 0 and (c in colours or (colours == "C")):
                pool[c] -= 1
                if trace is not None and floating[c] > 0 and pool[c] < floating[c]:
                    floating[c] -= 1
                    trace.append((POOL, c))
                return True
        return False

    def activate_for(colours: str) -> bool:
        nonlocal life
        best = None
        for i, src in enumerate(sources):
            cols = src_colours(src, opp)
            ok = any(can_make(src, c, opp) for c in colours) if colours != "C" else True
            if not ok or not cols or 0 < life <= _hurts(src, colours != "C"):
                continue                # our last life pays for nothing (tr-r13b ia-seen-04 row 193: Mana Confluence at 1 life)
            # a Rain of Filth sacrifice last: it costs the land (bench rn2: Necropotence sacrificed Volcanic Island and
            # Tundra while Underground Sea and Watery Grave could tap for {B})
            sac = src.name.endswith(SACRIFICE)
            # and of a land already tapped before one that could still tap
            live = sac and any(x.land and x.name == src.name[:-len(SACRIFICE)] for x in sources)
            k = (src.name not in prefer, sac, live, len(cols), src.pain, src.one_shot, -src.amount, _keep_worth(cols),
                 src.name)
            if best is None or k < best[0]:
                best = (k, i)
        if best is None:
            return False
        src = sources.pop(best[1])
        used.append(src)
        cols = src_colours(src, opp)
        colour = next(c for c in colours if c in cols or c == "C") if colours != "C" else ("C" if "C" in cols else cols[0])
        life -= _hurts(src, colours != "C")
        pool[colour] += kn.amount(s, src) if s.deck else src.amount
        if trace is not None:
            trace.append((src.name, colour))
        return True

    pips = sorted(cost.pips, key=lambda p: (sum(1 for x in sources if any(can_make(x, c, opp) for c in p)), p))
    for p in pips:
        if not take_from_pool(p) and not (activate_for(p) and take_from_pool(p)):
            return None
    for i in range(cost.life_pips):
        # Gitaxian Probe for {U} or 2 life, not for a ritual's {B} (rogsi bench rs3: a plan paid it so, XMage tapped the last blue)
        c = cost.life_colours[i:i + 1]
        if life_ok and life > 10:
            life -= 2
        elif not take_from_pool(c or ANY + "C") and not (activate_for(c or "U") and take_from_pool(c or ANY + "C")):
            return None
    for _ in range(cost.generic):
        if sum(pool.values()) > 0 and (FLOAT_ON not in prefer or pool["C"] > 0 or not any(x.name in prefer for x in sources)):
            # a colour that is left: {C} once spent stood first at none, and two of a ritual's three {B} stayed in the pool after
            # paying for Gifts Ungiven (tr-r15 gf-fresh-01 row 33: Starting Town was tapped for them and Breach went uncast)
            c = max((k for k in pool if pool[k] > 0), key=lambda k: (k == "C", pool[k], k == "W"))      # of as many, white: no finish asks for it
            pool[c] -= 1
            if trace is not None and floating[c] > 0 and pool[c] < floating[c]:
                floating[c] -= 1
                trace.append((POOL, c))
            continue
        if not sources:
            return None
        # generic: the source whose colours matter least (colourless first, then the most flexible amount, then the
        # colours least worth keeping: csi-dev40a g36 paid Diabolic Intent's {1} with Otawara, the only mono-blue
        # source, and Thassa's Oracle then took the last {B} Demonic Consultation needed)
        left = [j for j in range(len(sources)) if not 0 < life <= _hurts(sources[j], False)]
        if not left:
            return None
        i = min(left, key=lambda j: (sources[j].name not in prefer, sources[j].name.endswith(SACRIFICE),
                                                    src_colours(sources[j], opp) != "C", sources[j].one_shot,
                                                    -sources[j].amount, _keep_worth(src_colours(sources[j], opp)),
                                                    len(src_colours(sources[j], opp))))
        src = sources.pop(i)
        used.append(src)
        life -= _hurts(src, False)
        made = "C" if "C" in src_colours(src, opp) else src_colours(src, opp)[0]
        pool[made] += kn.amount(s, src) if s.deck else src.amount
        if trace is not None:
            trace.append((src.name, made))
        pool[made] -= 1
    return tuple(sources), tuple(used), life, pool


def pay(s: AState, cost: Cost, *, life_ok: bool = True, trace: list | None = None,
        prefer: frozenset[str] = frozenset()) -> AState | None:
    """Pay `cost` from the pool and untapped sources; None when it cannot be paid. Greedy: coloured pips with the
    fewest suitable sources first, each from the source with the fewest colours (painless before painful,
    reusable before one-shot); generic last, colourless and leftover sources first. `trace` receives (source,
    colour) per activation, so the player can ask the engine to pay the same way. Sources named in `prefer` pay
    first (a source the cast itself is about to switch off: cast_preference)."""
    if s.kit:
        return turbo.pay(s, cost, life_ok, trace, prefer, pay)
    if trace is not None:
        paid = _pay_plan(s, cost, life_ok, trace, prefer)
    else:
        # everything _pay_plan reads; nine in ten payments of a search are one it has worked out before (P-04)
        k = (s.sources, s.pool, cost, life_ok, prefer, s.life, s.opp_colours, bool(s.deck),
             kn.KINNAN in s.battlefield, kn.NYX in s.battlefield)
        paid = _PAID.get(k, _PAID)
        if paid is _PAID:
            if len(_PAID) > PAID_MAX:
                _PAID.clear()
            paid = _PAID[k] = _pay_plan(s, cost, life_ok, None, prefer)
    if paid is None:
        return None
    left, used, life, pool = paid
    sources = list(left)
    spent_art = sum(1 for u in used if u.one_shot and (u.name == "Lotus Petal" or u.name in TREASURES))
    if spent_art:
        # a sacrificed Petal or Treasure is an artifact fewer: Mox Opal may lose metalcraft
        s = metalcraft(replace(s, artifacts=max(0, s.artifacts - spent_art)))
        sources = [x for x in sources if x.name != "Mox Opal" or s.artifacts >= 3]
    tapped = s.tapped + tuple(u for u in used if not u.one_shot)
    gone = [u.name[:-len(SACRIFICE)] for u in used if u.name.endswith(SACRIFICE)]
    if gone:
        # a land sacrificed for Rain of Filth's {B}: gone. Still untapped, its own tap is lost too (the payment taps a
        # land before sacrificing it only when the plan used both; the greedy payer reaches sacrifices last)
        for n in gone:
            i = next((j for j, x in enumerate(sources) if x.name == n and x.land), None)
            if i is not None:
                sources.pop(i)
        s = replace(s, sacrificed=s.sacrificed | set(gone))
    guides = [u.name for u in used if u.name in HAND_GUIDES]
    if guides:
        # a spirit guide paid from hand is exiled
        hand = list(s.hand)
        for g in guides:
            if g in hand:
                hand.remove(g)
        s = replace(s, hand=tuple(hand), exile=s.exile | set(guides))
    return replace(s, sources=tuple(sources), tapped=tapped, life=life).with_pool(pool)


# ---- state from the game ----------------------------------------------------------------------------------
def land_source(name: str, s_turn: int = 1, opp: str = "") -> Src | None:
    k = knowledge(name)
    if k is None:
        return None
    if k.fx == "land":
        cols = k.params.get("colours", "C")
        return Src(name, cols, int(k.params.get("amount", 1)), pain=int(k.params.get("pain", 0)), land=True)
    return None


def rock_source(name: str) -> Src | None:
    k = knowledge(name)
    if k is None or k.fx != "rock":
        return None
    return Src(name, k.params.get("colours", "C"), int(k.params.get("amount", 1)), one_shot=bool(k.params.get("once")))


_OURS: dict[tuple, str | None] = {}


def ours(s: AState, src: Src | None, catalogue: Any) -> Src | None:
    """Part ``sources``: a source for any colour of our commanders' identity (Command Tower, Arcane Signet) makes the colours they have, as the one in
    play is read (resources.commander_colours); the table's are Blue Farm's. The commanders are known in a kit state (``AState.tax``)."""
    if src is None or not s.tax or not parts.on("sources"):
        return src
    key = (src.name, src.colours, *(n for n, _c in s.tax))
    if key not in _OURS:
        text = " ".join(str(r) for r in ((catalogue.get(src.name) if catalogue is not None else None) or {}).get("rules") or ()).lower()
        from .cardfacts import identity
        got = set().union(*(identity(n, catalogue) for n, _c in s.tax)) if "commander's color identity" in text else ()
        _OURS[key] = "".join(c for c in src.colours if c in got) or None
    return replace(src, colours=_OURS[key]) if _OURS[key] else src


IMPRINTED = re.compile(r"\[Imprinted card - (.+?)\]")


def imprinted(card: dict | None) -> str | None:
    """The card Chrome Mox exiled, from its rules text in the observation ('[Imprinted card - X]')."""
    for line in (card or {}).get("rules") or []:
        m = IMPRINTED.search(str(line))
        if m:
            return m.group(1).strip()
    return None


def colours_of(name: str, catalogue: Any) -> str:
    """The colours of the card, for what exiles it (Chrome Mox); without the part ``card_facts``, of its mana that no life can pay."""
    if parts.on("card_facts"):
        return "".join(p for p in "WUBRG" if p in K.facts(name, catalogue).colours)
    return "".join(p for p in "WUBRG" if any(p in x for x in card_cost(name, catalogue).pips))


TREASURES = ("Treasure Token", "Treasure")


_TRIGGER = re.compile(r"^(when|whenever|at)\b.*\badd\b", re.I | re.S)
_TAPPED_FOR = re.compile(r":.*\badd\b", re.I | re.S)


def only_trigger_mana(rules: Any) -> bool:
    """A permanent that makes mana by a trigger alone (Birgi, God of Storytelling: 'Whenever you cast a spell, add {R}') is no source to
    pay from. Taken for one, she 'paid' for Underworld Breach, the only black land went, and a win in hand was left
    (tr-r20 ia-fresh-06 s2 row 67). Her mana for each spell cast is counted where the spell is (turbo.py)."""
    rs = [str(r) for r in rules or []]
    return any(_TRIGGER.search(r) for r in rs) and not any(_TAPPED_FOR.search(r) for r in rs)


_PER_SPELL = re.compile(r"^whenever you cast a spell, add ((?:\{[wubrgc]\})+)", re.I)


def mana_per_spell(rules: Any) -> tuple[tuple[str, int], ...]:
    """What a permanent adds to our pool for each spell of ours, whatever it is (Birgi, God of Storytelling: one red)."""
    got = Counter(x for r in rules or [] for m in [_PER_SPELL.search(str(r))] if m for x in m[1].upper() if x in "WUBRGC")
    return tuple(sorted(got.items()))


def source_for_permanent(name: str, card: dict | None = None, opp: str = "", catalogue: Any = None) -> Src | None:
    """The mana source an untapped permanent of ours is, in this model."""
    k = knowledge(name)
    if k is not None:
        if k.fx == "land":
            return land_source(name)
        if k.fx == "rock":
            return rock_source(name)
        if k.fx in ("mox_diamond", "mox_opal"):
            return Src(name, ANY)
        if k.fx == "mox_chrome":
            # the imprinted card's colours (csi-dev10c g02: a blue imprint taken for any colour made a false win)
            imp = imprinted(card)
            cols = colours_of(imp, catalogue) if imp and catalogue is not None else ""
            return Src(name, cols) if cols else None
        if k.fx == "petal":
            return Src(name, ANY, one_shot=True)
    if name in TREASURES:
        # sacrifice: one mana of any colour (Smothering Tithe, Professional Face-Breaker; csi-dev40i g03: unseen, a
        # planned Demonic Consultation looked unpayable and the plan was abandoned with the Oracle trigger waiting)
        return Src(name, ANY, one_shot=True)
    prod = (card or {}).get("produces") or []
    if prod and not only_trigger_mana((card or {}).get("rules")):
        cols = ANY if "any" in prod else "".join(c for c in prod if c in ANY) or "C"
        return Src(name, cols, land="Land" in ((card or {}).get("types") or []))
    return None


def as_src(name: str, rows: Any, once: bool = False, fed: Any = None) -> Src | None:
    """One permanent's mana abilities as the shared reading has them (``resources.Source`` rows, part ``sources``) in this model's one source:
    a colour of the ability that makes the most. ``once``: the permanent does not untap by itself. ``fed``: whether something else pays what a
    filter costs; it counts for what it adds. Nothing here knows a card by name."""
    legends = "".join(c for c in ANY if any(c in u for r in rows if r.spend == "legendary" and not r.cost.total for u in r.units))
    rows = [r for r in rows if r.units and not r.spend and (not r.cost.total or r.amount > r.cost.total and fed is not None and fed(r.cost))]
    rows = [r for r in rows if not r.sac] or rows               # Phyrexian Tower's {B}{B} costs a creature: turbo.py knows it
    if not rows:
        return None

    alike = len({u for r in rows for u in r.units}) == 1

    def made(r: Any) -> tuple:
        """Its mana, without what a trigger adds where that is another (Badgermole Cub's {G} beside Ancient Tomb's {C}{C})."""
        return r.units if alike else r.units[:len(r.units) - r.plus]

    def count(r: Any) -> int:
        """Different mana from one tap (Bloom Tender) counts as one of any of them: too little, never too much."""
        return len(made(r)) - r.cost.total if r.cost.total else len(made(r)) if len(set(made(r))) == 1 else 1
    n = max(map(count, rows))
    rows = [x for x in rows if count(x) == n]
    r = rows[0]
    cols = "".join(dict.fromkeys(c for x in rows for u in made(x) for c in ANY if c in u))
    paid = [x.life for x in rows if x.colours - {"C"}] if cols else [x.life for x in rows]
    return Src(name, cols or "C", n, once or r.sac, max(paid), r.land, bool(cols and max(paid)) and any(not x.life and "C" in x.colours for x in rows),
               legends if n == 1 and set(legends) - set(cols) else "")


def as_played(src: Src, known: Src | None, opp: str) -> Src:
    """``known``, the source the search plays that card as, where it means the same as ``src``: a position the search has foreseen is then the
    position that comes, and what it has worked out for it still counts (with Exotic Orchard written two ways Blue Farm searched a turn anew
    until its nodes were spent, and passed on Diabolic Intent)."""
    def means(x: Src) -> tuple:
        return frozenset(src_colours(x, opp)), x.amount, x.one_shot, x.land, x.pain, _hurts(x, False), x.legend
    return known if known is not None and means(known) == means(src) else src


# ---- actions ----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Act:
    kind: str                 # land | cast | crack | guide | escape | fetch | flashback
    card: str
    target: str = ""          # tutor target, fetch target, imprint/discard card, pile
    extra: tuple[str, ...] = ()

    def label(self) -> str:
        t = f" -> {self.target}" if self.target else ""
        x = f" [{', '.join(self.extra)}]" if self.extra else ""
        return f"{self.kind} {self.card}{t}{x}"


_CARD_INFO: dict[tuple[int, str], tuple[Cost, frozenset[str]]] = {}


def _info(name: str, catalogue: Any) -> tuple[Cost, frozenset[str]]:
    """A card's cost and types, memoised (the catalogue does not change during a game)."""
    key = (id(catalogue), name)
    hit = _CARD_INFO.get(key)
    if hit is None:
        e = catalogue.get(name) if catalogue is not None else None
        hit = (parse((e or {}).get("mana_cost") or ""), frozenset((e or {}).get("types") or []))
        _CARD_INFO[key] = hit
    return hit


def card_cost(name: str, catalogue: Any) -> Cost:
    return _info(name, catalogue)[0]


def card_types(name: str, catalogue: Any) -> frozenset[str]:
    return _info(name, catalogue)[1]


def blue_pips(name: str, catalogue: Any) -> int:
    return sum(1 for p in card_cost(name, catalogue).pips if "U" in p)


def taxed(s: AState, cost: Cost, creature: bool = False) -> Cost:
    """What a spell of ours costs to cast now: a free one, and one cast from the graveyard, pay a Damping Sphere as well."""
    if s.any_mana:
        cost = Cost((), len(cost.pips) + cost.generic, cost.life_pips, cost.life_colours)
    if not s.dearer:
        return cost
    return _dc_replace(cost, generic=cost.generic + s.dearer.on(s.storm, creature, s.my_turn))


def dear(s: AState) -> bool:
    """Our spells cost more now: no loop of ours counts what each of its casts pays. (Defense Grid leaves our own turn alone.)"""
    return bool(s.dearer) and s.dearer.on(1, my_turn=s.my_turn) > 0


def one_c(src: Src, dearer: tuple) -> Src:
    """A land that makes two or more mana, as Damping Sphere leaves it."""
    return replace(src, colours="C", amount=1) if dearer and dearer.lands_c and src.land and src.amount > 1 else src


def _timing_ok(s: AState, name: str, catalogue: Any) -> bool:
    t = card_types(name, catalogue)
    k = knowledge(name)
    if s.teferi and not s.sorcery:
        return False              # Teferi, Time Raveler: no instant-speed cast, flash or not (oracle-under-teferi)
    if s.sorcery or s.flash >= 2 or (s.flash == 1 and "Creature" not in t):
        return True
    if "Instant" in t:
        return True
    return bool(k and k.adviser == "flash_enabler" and k.fx == "flash_creature") or name in (
        "Opposition Agent", "Faerie Mastermind")


def actions(s: AState, catalogue: Any, relevant: set[str] | None = None) -> list[Act]:
    """Legal-in-the-model actions from this state. ``relevant`` limits tutor targets to cards that matter."""
    if s.won:
        return []
    if s.no_search:
        return searching.without(actions(replace(s, no_search=False), catalogue, relevant), catalogue)
    if s.lent:
        return borrowed.offers(s, lambda x: actions(x, catalogue, relevant))
    if s.kit:
        return turbo.actions(s, catalogue, relevant, actions)
    out: list[Act] = []
    hand = Counter(s.hand)
    for name in sorted(hand):
        k = knowledge(name)
        if k is None:
            continue
        t = card_types(name, catalogue)
        if "Land" in t:
            if s.land_drop and s.sorcery:
                if k.fx == "fetch":
                    for tgt in fetch_targets(name, s):
                        out.append(Act("land", name, tgt))
                else:
                    out.append(Act("land", name))
            continue
        if k.fx == "guide":
            if GUIDE_USABLE:
                out.append(Act("guide", name))
                continue
            # the engine never offers Simian Spirit Guide's exile-for-{R} as a choice and the bridge cannot pay
            # with it (csi-dev40e/f: 'cast' or nothing in 766 offers): a line counting it fails (csi-dev40f g18:
            # 'Oracle, then guide, then Tainted Pact' left the Pact a mana short with the trigger on the stack)
            continue
        if k.fx == "none":
            # no modelled effect: casting it can only shrink the hand, and every such branch costs search budget. The one that matters
            # is our finisher in play coming back to hand: it wins on entering, and here it enters again
            if ORACLE in s.battlefield and not s.oracle_trigger and not s.deck and _timing_ok(s, name, catalogue) and takes_back(name, catalogue):
                out.append(Act("cast", name, ORACLE))
            elif s.graves and s.sorcery and borrowed.lends(name, catalogue):
                out.append(Act("cast", name))
            continue
        if not _timing_ok(s, name, catalogue):
            continue
        out.extend(_cast_options(s, name, k, catalogue, relevant))
    if s.locks:
        # a copy its owner may make would take a permanent of ours: only while we have none but lands (unlock.first proves that way out)
        bare = all("Land" in card_types(n, catalogue) for n in s.battlefield)
        out.extend(Act("cast", n, lock, THEIRS) for n, lock, copied, _then in s.locks if n in hand and (bare or not copied) and _timing_ok(s, n, catalogue))
    if s.breach:
        # one escaped tutor is enough: the cheapest to-hand one in the graveyard, else the cheapest; of two alike the one that asks no card types,
        # and none whose three exiled cards leave too few of them (Demonic Counsel hid Demonic Tutor by the alphabet: test_r21_older_turbo)
        gy_tutors = sorted((knowledge(g).params.get("kind") != "direct", card_cost(g, catalogue).total, turbo.asks_types(g, catalogue), g)
                           for g in s.graveyard if (knowledge(g) is not None and knowledge(g).fx == "tutor")
                           and (not turbo.asks_types(g, catalogue) or turbo.exile_beside(sorted(s.graveyard - {g}), 3, catalogue)))
        escape_tutor = gy_tutors[0][3] if gy_tutors else None
        for name in sorted(s.graveyard):
            k = knowledge(name)
            if k is None or "Land" in card_types(name, catalogue) or not _timing_ok(s, name, catalogue):
                continue
            if len(s.graveyard) - 1 >= 3 and k.fx in ("oracle", "oracle_partner", "led", "brain_freeze", "ritual",
                                                       "petal", "tutor"):
                if k.fx == "tutor":
                    if name != escape_tutor:
                        continue
                    # an escaped tutor names its target like a cast one (bench escape-dt-l6: escaping Demonic
                    # Tutor with no target found nothing, so Breach -> Demonic Tutor -> Consultation was never seen).
                    # Only for a win piece: every target again would double the tutor's branching
                    out.extend(Act("escape", name, o.target, o.extra) for o in _cast_options(s, name, k, catalogue, relevant)
                               if "free" not in o.extra and o.target in (ORACLE, CONSULT, PACT, LED, FREEZE)
                               and o.target not in s.hand)
                else:
                    out.append(Act("escape", name))
    if RECLAIM in s.graveyard and s.sorcery:
        # flashback {4}{W}: the Gifts package's branch where the opponent hands us LED and bins Reclamation
        # cast from the graveyard it may be copied, and the copy returns another card: Underworld Breach with Lion's Eye Diamond, or Breach before
        # the Oracle's trigger (tr-r23 gf-fresh-17 s1 rows 86 to 97: the win was there for either, and no second card was counted). A Petal that pays
        # for the flashback lies there by then (tr-r24 ia-fresh-14 s2 row 119: the copy was declined, one mana short of the loop)
        petal = {"Lotus Petal"} if any(x.name == "Lotus Petal" for x in s.sources) and "Lotus Petal" in s.battlefield else set()
        for t in RECLAIM_TARGETS:
            if t in s.graveyard:
                more = [(x,) for x in COPY_BRINGS.get(t, ()) if x in s.graveyard | petal]
                out.extend(Act("flashback", RECLAIM, t, x) for x in more or [()])
    if LED in s.battlefield:
        out.append(Act("crack", LED))
        if s.sorcery and RECLAIM in s.graveyard | set(s.hand):        # its white pays the flashback of what it discards
            if (s.graveyard | set(s.hand)) & {BREACH, ORACLE}:
                out.append(Act("crack", LED, "W"))
    if s.sorcery:
        out.extend(Act("commander", n) for n, _c in s.command)
    for f in sorted(set(s.fetches)):
        for tgt in fetch_targets(f, s):
            out.append(Act("fetch", f, tgt))
    return out


THEIRS = ("theirs",)                # Act.extra of an answer of ours at an opposing permanent


_LIFE_ON_ENTRY = re.compile(r"\bpay \d+ life\b", re.I)
_ENTERS_TAPPED = re.compile(r"\benters (the battlefield )?tapped\b", re.I)


_TAKES_BACK = re.compile(r"\breturn target (?:creature|nonland permanent|permanent) to its owner's hand", re.I)


def takes_back(name: str, catalogue: Any) -> bool:
    """An instant or sorcery that returns a creature of ours to hand (Snapback, Chain of Vapor; tr-r21 ia-fresh-10 row 383: Thassa's Oracle
    in play, Snapback and Demonic Consultation in hand, nine mana, and the turn was passed)."""
    e = (catalogue.get(name) if catalogue is not None else None) or {}
    return bool({"Instant", "Sorcery"} & set(e.get("types") or [])) and any(_TAKES_BACK.search(str(r)) for r in e.get("rules") or [])


def land_cost_rank(name: str, catalogue: Any = None) -> int:
    """How much a land costs to have untapped, for tie-breaks among lands equal for colours: 0 untapped and free
    (Tropical Island), 1 untapped for life (a shockland: 'As this enters, you may pay 2 life. If you don't, it enters
    tapped'; a land whose mana costs life), 2 always tapped. tr-r07acc gf-seen-single g03 RogThras row 9: Verdant
    Catacombs fetched Breeding Pool over Tropical Island (the first by name)."""
    key = (id(catalogue), name)
    hit = _LAND_RANK.get(key)
    if hit is None:
        hit = _LAND_RANK[key] = _land_cost_rank(name, catalogue)
    return hit


_LAND_RANK: dict[tuple[int, str], int] = {}        # per catalogue, as _CARD_INFO; cleared with it between games


def _land_cost_rank(name: str, catalogue: Any) -> int:
    e = (catalogue.get(name) if catalogue is not None else None) or {}
    rules = " ".join(str(r) for r in e.get("rules") or [])
    if e.get("enters_tapped") and not _LIFE_ON_ENTRY.search(rules):
        return 2
    if _LIFE_ON_ENTRY.search(rules):
        return 1
    if _ENTERS_TAPPED.search(rules) and "unless" not in rules.lower() and "if you don't" not in rules.lower():
        return 2
    k = knowledge(name)
    if k is not None and int(k.params.get("pain", 0) or 0) > 0:
        return 1
    if name in SHOCKLANDS:
        return 1
    return 0


SHOCKLANDS = frozenset({"Hallowed Fountain", "Watery Grave", "Blood Crypt", "Stomping Ground", "Temple Garden",
                        "Godless Shrine", "Steam Vents", "Overgrown Tomb", "Sacred Foundry", "Breeding Pool"})


def fetch_targets(fetch: str, s: AState, catalogue: Any = None) -> list[str]:
    """One land per colour set the fetch can find in the library: the cheapest to have untapped (land_cost_rank:
    a true dual before a shockland), then by name."""
    finds = FETCH_TYPES.get(fetch, ())
    seen: dict[str, str] = {}
    for d in sorted(s.library, key=lambda n: (land_cost_rank(n, catalogue), n)):
        types = DUAL_TYPES.get(d)
        if types and set(types) & set(finds):
            cols = "".join(sorted(TYPE_COLOUR[x] for x in types))
            seen.setdefault(cols, d)
    return list(seen.values())


def tutor_can_find(tutor: str, card: str, catalogue: Any) -> bool:
    """Whether `tutor` can legally find `card`: its type restriction and mana-value cap (held-out g56: the
    dependency notes listed Enlightened Tutor for Demonic Consultation, a sorcery; g66 Ranger-Captain of Eos for
    Thassa's Oracle, mana value 2)."""
    return _can_find(tutor, card, _Same(catalogue))


_Same = K.Same          # the catalogue as a part of a question


@lru_cache(maxsize=1 << 14)                 # a search asks it for every card of every position
def _can_find(tutor: str, card: str, same: _Same) -> bool:
    catalogue = same.of
    k = knowledge(tutor)
    if k is None or k.fx not in ("tutor", "pile_tutor"):
        return False
    if parts.on("card_facts") and (got := K.reach(tutor, card, K.Same(catalogue))) is not None:
        return got
    restrict = k.params.get("restrict")
    if restrict and not (card_types(card, catalogue) & set(restrict)):
        return False
    if k.params.get("green") and "G" not in colours_of(card, catalogue):
        return False
    if k.params.get("mv_eq") is not None and card_cost(card, catalogue).total != k.params["mv_eq"]:
        return False
    max_mv = k.params.get("max_mv")
    return max_mv is None or card_cost(card, catalogue).total <= max_mv


@lru_cache(maxsize=1 << 14)
def _in_library(tutor: str, library: frozenset, same: _Same) -> tuple[str, ...]:
    """What the tutor can find in this library, by name."""
    return tuple(c for c in sorted(library) if _can_find(tutor, c, same))


def _cast_options(s: AState, name: str, k, catalogue: Any, relevant: set[str] | None) -> list[Act]:
    fx = k.fx
    if fx == "tutor":
        pile = k.params.get("kind") == "pile"
        cands = [c for c in _in_library(name, s.library, _Same(catalogue)) if relevant is None or c in relevant or c == RECLAIM and pile]
        if k.params.get("kind") == "pile":
            out = [Act("cast", name, "pile", tuple(p)) for p in piles(cands, int(k.params.get("pile", 3)))]
            if k.params.get("bin"):
                # Gifts Ungiven takes up to four: three (one to hand) when four pieces are not there, or two with
                # Breach in play (both binned, both escape; research note 1). Bounded: every pile is proved against
                # each split (bench b6a adn-l1: a 22-card Ad Nauseam hand took 21 s with every size offered)
                if not out:
                    out += [Act("cast", name, "pile", tuple(p)) for p in piles(cands, 3)]
                if s.breach:
                    out += [Act("cast", name, "pile", tuple(p)) for p in piles(cands, 2)]
            return out
        if k.params.get("kind") == "beseech" and can_bargain(s) and s.noncreature_mv_cap >= 99 and not dear(s):      # (Lavinia counters a free spell)
            # bargained: cast the card free now, or decline and take it to hand
            return [Act("cast", name, c, ("free",)) for c in cands
                    if card_cost(c, catalogue).total <= 4] + [Act("cast", name, c) for c in cands]
        return [Act("cast", name, c) for c in cands]
    if fx == "mox_chrome":
        imprint = [h for h in sorted(set(s.hand)) if h != name and "Land" not in card_types(h, catalogue)
                   and "Artifact" not in card_types(h, catalogue)]
        return [Act("cast", name, h) for h in imprint[:4]] or [Act("cast", name)]
    if fx == "mox_diamond":
        lands = [h for h in sorted(set(s.hand)) if "Land" in card_types(h, catalogue)]
        return [Act("cast", name, lands[0])] if lands else []
    if fx == "photo":
        return [Act("cast", name)] if ORACLE in s.battlefield else []
    if fx == "reclamation":
        # a targeted sorcery: no target, no cast
        return [Act("cast", name, t) for t in RECLAIM_TARGETS if t in s.graveyard]
    if name == PACT and ORACLE in s.library and ORACLE not in s.hand and not s.oracle_trigger:
        # it stops where we say: at Thassa's Oracle, our deck having no two cards of one name (specialist._pact_take)
        return [Act("cast", name, ORACLE), Act("cast", name)]
    return [Act("cast", name)]


PILE_ORDER = (CONSULT, PACT, ORACLE, BREACH, LED, FREEZE, RECLAIM, "Demonic Tutor", "Lotus Petal", "Dark Ritual",
              "Necropotence", "Ad Nauseam")


def piles(cands: list[str], size: int) -> list[tuple[str, ...]]:
    """Candidate piles: the planner offers piles of combination pieces and their tutors (bounded), the line's own
    pieces first (bench b1 oc-l3-intuition: taken alphabetically, the first 12 piles all held Ad Nauseam and the
    Consultation + Pact + Demonic Tutor pile, a win from every opponent choice, was never valued)."""
    pieces = sorted((c for c in cands if c in PILE_ORDER), key=PILE_ORDER.index)
    out = []
    if len(pieces) >= size:
        from itertools import combinations
        for combo in combinations(pieces, size):
            out.append(combo)
            if len(out) >= 20:
                break
    return out


def pile_in(a: Act) -> Act | None:
    """The pile tutor's cast that `a` is, or that it makes for nothing (Beseech the Mirror, bargained): the pile in ``extra``."""
    if a.target == "pile":
        return a
    if a.card == "Beseech the Mirror" and len(a.extra) > 1:
        return Act("cast", a.target, "pile", a.extra[1:])
    return None


def any_split(a: Act) -> Act:
    """`a` for a caller that looks at every split itself (`pile_splits`)."""
    return replace(a, target="pile_any") if a.target == "pile" else replace(a, extra=("free", "pile_any", *a.extra[1:]))


def pile_splits(s: AState, a: Act, nxt: AState) -> list[AState]:
    """Every split the opponent may choose for the pile tutor `a`, given `nxt` (the state apply() made, one split):
    the pile's cards in hand in each other combination, the rest binned. planner.search_win proves a pile against
    all of them (research note 1: the inert seat is treated as adversarial)."""
    a = pile_in(a) or a
    k = knowledge(a.card)
    pile = list(a.extra)
    get = int(k.params.get("get", 1))
    if k.params.get("bin"):
        get = max(0, len(pile) - int(k.params["bin"]))
    h0 = [c for c in pile if c in nxt.hand and c not in s.hand]
    base_hand = list(nxt.hand)
    for c in h0:
        base_hand.remove(c)
    base_gy = nxt.graveyard - set(pile)
    out = []
    for h in combinations(sorted(pile), get):
        x = replace(nxt, hand=tuple(base_hand) + h, graveyard=base_gy | (set(pile) - set(h)))
        if x.breach:
            # Breach already in play: the binned LED and Brain Freeze start the loop, run by the loop executor once
            # the pile resolves (Gifts for LED and Brain Freeze, research note 1)
            x = _breach_loop(x)
        out.append(x)
    return out


def gave_body(s: AState) -> AState:
    """A creature of ours is sacrificed for a cost: any other before Thassa's Oracle, and she is gone when no other was left (tr-r24 ia-fresh-18 s3
    row 188: a "verified win" gave Tymna to Culling the Weak, a second body to Diabolic Intent, and returned the Oracle to hand after that)."""
    s = replace(s, creatures=s.creatures - 1)
    if s.creatures > 0 or ORACLE not in s.battlefield:
        return s
    return replace(s, battlefield=s.battlefield - {ORACLE}, graveyard=s.graveyard | {ORACLE}, devotion=max(0, s.devotion - 2))


def spent_petal(before: AState, paid: AState) -> AState:
    """``paid``, with the Lotus Petal that paid in the graveyard: asked where what comes next counts the graveyard (Underworld Breach's loop)."""
    if "Lotus Petal" not in paid.battlefield or not any(x.name == "Lotus Petal" for x in before.sources) or any(x.name == "Lotus Petal" for x in paid.sources):
        return paid
    return replace(paid, battlefield=paid.battlefield - {"Lotus Petal"}, graveyard=paid.graveyard | {"Lotus Petal"})


def _move(s: AState, name: str, to: str) -> AState:
    hand = list(s.hand)
    hand.remove(name)
    if to == "graveyard":
        return replace(s, hand=tuple(hand), graveyard=s.graveyard | {name})
    if to == "exile":
        return replace(s, hand=tuple(hand), exile=s.exile | {name})
    if to == "battlefield":
        return replace(s, hand=tuple(hand), battlefield=s.battlefield | {name})
    return replace(s, hand=tuple(hand))


def resolve_stack(s: AState, names: list[str], catalogue: Any, targets: dict[str, str] | None = None,
                  bargained_spells: frozenset[str] = frozenset()) -> AState:
    """`s` once our spells `names` (top first) have resolved: rituals, Rain of Filth, a tutor's planned target, a
    permanent into play with its mana (Mox Diamond discarding its planned land, else a land in hand)."""
    for n in names:
        k = knowledge(n)
        # Demonic Consultation and Tainted Pact resolve too (only reached with no Oracle trigger waiting): they exile
        # the library (csi-clean4 g02, csi-clean5 g46: our Valley Floodcaller's trigger gave us priority over our own
        # Consultation; passing looked like no win, an adviser cast Gifts Ungiven, and Flash Photography never came)
        tgt = (targets or {}).get(n, "")
        if any((c, lock) == (n, tgt) for c, lock, _copied, _then in s.locks):
            s = _resolve_cast(replace(s, hand=s.hand + (n,), noncreature_left=max(1, s.noncreature_left)), Act("cast", n, tgt, THEIRS), catalogue, s.trail) or s
            continue
        if k is None or k.fx == "oracle" or k.fx == "none" and not (s.graves and borrowed.lends(n, catalogue)):
            continue
        if n in bargained_spells and k.params.get("kind") == "beseech" and tgt in s.library:
            # the bargain is paid already: the find is cast free (or it goes to hand when that cannot be done)
            s2 = replace(s, hand=s.hand + (tgt,), library=s.library - {tgt}, library_size=s.library_size - 1)
            free = beseech_free(s2, tgt, catalogue) if card_cost(tgt, catalogue).total <= 4 else None
            s = free if free is not None else s2
            continue
        if k.fx == "mox_diamond" and tgt not in s.hand:
            tgt = next((h for h in s.hand if "Land" in card_types(h, catalogue)), "")
        nxt = _resolve_cast(replace(s, hand=s.hand + (n,)), Act("cast", n, tgt), catalogue, s.trail)
        if nxt is not None:
            s = nxt
    return s


CITY = "City of Traitors"


def metalcraft(s: AState) -> AState:
    """Mox Opal makes mana only with three artifacts: below that its source goes (tapped or not)."""
    if s.artifacts >= 3 or "Mox Opal" not in s.battlefield:
        return s
    return replace(s, sources=tuple(x for x in s.sources if x.name != "Mox Opal"),
                   tapped=tuple(x for x in s.tapped if x.name != "Mox Opal"))


def _entering(name: str, src: Src | None, life: int, catalogue: Any, dearer: tuple = ()) -> tuple[Src | None, int]:
    """A land's source and our life once it is in play. One that asks for 2 life enters tapped where that would be our last."""
    src = one_c(src, dearer) if src is not None else None
    if src is None or not any("you may pay 2 life" in str(x) for x in ((catalogue.get(name) if catalogue is not None else None) or {}).get("rules") or []):
        return src, life
    return (src, life - 2) if life > 2 else (None, life)


def shuffled(s: AState) -> AState:
    """A library search shuffles: cards a tutor put on top go back into the random library (held-out 70711 g06:
    Vampiric Tutor put Thassa's Oracle on top, then Gamble searched and shuffled it away; g85 cracked a fetch land
    over a Vampiric Tutor)."""
    if not s.top:
        return s
    return replace(s, top=(), library=s.library | set(s.top))


def apply(s: AState, a: Act, catalogue: Any) -> AState | None:
    """The state after `a`, or None when the model cannot pay for it."""
    if s.asleep and (a.kind in ("crack", "activate") and a.card in s.asleep):
        return None
    if (a.kind == "cast" and a.card in s.lent or a.kind == "land" and a.card in s.ours) and a.card not in s.hand:
        return borrowed.cast(s, a, lambda x, b: apply(x, b, catalogue))
    if s.theirs and borrowed.opens_loop(s, a):
        return None
    nxt = turbo.apply(s, a, catalogue, _apply) if s.kit else _apply(s, a, catalogue)
    if nxt is not None and s.theirs:
        nxt = borrowed.back(s, nxt)
    if nxt is not None and any(g in s.hand and g not in nxt.hand for g in HAND_GUIDES):
        # a card that pays from the hand is a source only while it is there: exiled under Chrome Mox, discarded, it pays no more (bf-w23)
        nxt = replace(nxt, sources=tuple(x for x in nxt.sources if x.name not in HAND_GUIDES or x.name in nxt.hand))
    if s.slow and nxt is not None and a.kind not in ("land", "fetch"):
        nxt = _slowed(s, nxt)
    if nxt is not None and nxt.life <= 0 < s.life:
        return None                     # a fetch land, a tutor's life: it was our last, and no win comes before that
    if nxt is not None and nxt.deck == "kinnan" and not nxt.won:
        # Kinnan's engines: a win once an engine and an outlet are in place, whatever action completed them
        nxt = kn.check_win_cached(nxt, catalogue)
    return nxt


def _slowed(s: AState, nxt: AState) -> AState:
    """What entered with ``nxt`` is tapped, and what taps for its mana has it with our next turn; Lion's Eye Diamond is only sacrificed (tr-r21 ia-fresh-16 rows 164 to 185: a verified win counted
    Lotus Petal and a Treasure, both tapped under Spider-Woman, and Thassa's Oracle could not be paid for)."""
    had = Counter((*s.sources, *s.tapped, *s.spent))
    up, down = [], list(nxt.tapped)
    for x in nxt.sources:
        if x.land or had[x] > 0:
            had[x] -= 1
            up.append(x)
        else:
            down.append(x)
    new = frozenset(n for n in ("Wishclaw Talisman",) if n in nxt.battlefield and n not in s.battlefield)
    return replace(nxt, sources=tuple(up), tapped=tuple(down), asleep=nxt.asleep | new) if new or len(up) < len(nxt.sources) else nxt


def _apply(s: AState, a: Act, catalogue: Any) -> AState | None:
    k = knowledge(a.card)
    trail = s.trail + (a.label(),)
    if a.kind == "fetch":
        if a.target not in s.library or a.card not in s.fetches:
            return None
        s = shuffled(s)
        f = list(s.fetches)
        f.remove(a.card)
        src, life = _entering(a.target, ours(s, land_source(a.target), catalogue), s.life - 1, catalogue, s.dearer)
        return replace(s, fetches=tuple(f), sources=s.sources + ((src,) if src else ()), life=life,
                       library=s.library - {a.target}, library_size=s.library_size - 1,
                       battlefield=(s.battlefield - {a.card}) | {a.target}, graveyard=s.graveyard | {a.card},
                       trail=trail)
    if a.kind == "land":
        s2 = _move(s, a.card, "battlefield")
        if CITY in s.battlefield and a.card != CITY:
            # City of Traitors is sacrificed when we play another land (csi-fresh100 g86: the plan played Verdant
            # Catacombs with City's {C}{C} still meant for Borne Upon a Wind; the trigger took City and the Oracle's
            # trigger resolved unanswered). It is tapped with that trigger on the stack (turbo.leaving), and its mana lasts for the phase
            if n := sum(x.amount for x in s2.sources if x.name == CITY):
                s2 = s2.with_pool(s2.pool_counter() + Counter({"C": n}))
            s2 = replace(s2, battlefield=s2.battlefield - {CITY}, graveyard=s2.graveyard | {CITY},
                         sources=tuple(x for x in s2.sources if x.name != CITY),
                         tapped=tuple(x for x in s2.tapped if x.name != CITY))
        if k is not None and k.fx == "fetch":
            if a.target not in s.library:
                return None
            s2 = shuffled(s2)
            src, life = _entering(a.target, land_source(a.target), s.life - 1, catalogue, s.dearer)
            lib = s2.library - {a.target}
            return replace(s2, sources=s2.sources + ((src,) if src else ()), land_drop=False, life=life,
                           library=lib, library_size=s.library_size - 1, battlefield=s2.battlefield | {a.target},
                           trail=trail)
        src = ours(s, land_source(a.card), catalogue)
        if k is not None and k.params.get("tapped_unless"):
            types = {t for n in s.battlefield for t in DUAL_TYPES.get(n, ())}
            if not types & set(k.params["tapped_unless"]):
                src = None
        if k is not None and k.params.get("untapped_turns") and \
                (not s.my_turn or s.own_turn > int(k.params["untapped_turns"])):
            # Starting Town enters tapped after our third turn (csi-fresh100 g68: played on turn 10 to pay Tainted
            # Pact's {B}; it entered tapped and the Oracle's trigger resolved with Pact still in hand)
            src = None
        src, life = _entering(a.card, src, s2.life, catalogue, s.dearer)
        if a.card == CAVERN and not s2.cavern and ORACLE in s2.hand:
            s2 = replace(s2, cavern=UNNAMED)
        return replace(s2, sources=s2.sources + ((src,) if src else ()), land_drop=False, life=life, trail=trail)
    if a.kind == "guide":
        s2 = _move(s, a.card, "exile")
        s2 = replace(s2, sources=tuple(x for x in s2.sources if x.name != a.card))   # not also a payment source
        c = s2.pool_counter()
        c["R"] += 1
        return replace(s2.with_pool(c), trail=trail)
    if a.kind == "commander":
        cost = dict(s.command).get(a.card)
        if cost is None:
            return None
        s2 = cast_from_command(s, a.card, cost)
        if s2 is None:
            return None
        return replace(s2, storm=s2.storm + 1, trail=trail)
    if a.kind == "crack":
        c = s.pool_counter()
        # three mana of one colour: blue for the Breach loop and Oracle where none is named (the colour the planner needs most)
        c[a.target or "U"] += 3
        # one artifact fewer: Mox Opal may lose metalcraft (held-out 41421 g18: 'crack LED, escape Oracle, escape
        # Consultation' paid the Consultation's {B} from Mox Opal, which had only LED and itself left)
        s = metalcraft(replace(s, artifacts=max(0, s.artifacts - 1)))
        if NECRO in s.battlefield:
            # Necropotence exiles the discarded hand (csi-final100 g10, g76, g88: Thassa's Oracle and Demonic
            # Consultation were exiled by the Breach loop's first crack)
            return replace(s.with_pool(c), hand=(), graveyard=s.graveyard | {LED}, exile=s.exile | set(s.hand),
                           battlefield=s.battlefield - {LED}, trail=trail)
        gy = s.graveyard | {LED} | set(s.hand)
        return replace(s.with_pool(c), hand=(), graveyard=gy, battlefield=s.battlefield - {LED}, trail=trail)
    if a.kind == "flashback":
        if a.card not in s.graveyard or not s.sorcery:
            return None
        s2 = pay(s, taxed(s, parse(RECLAIM_FLASHBACK)))
        if s2 is None:
            return None
        s2 = spent_petal(s, s2)
        s2 = replace(s2, graveyard=s2.graveyard - {a.card}, hand=s2.hand + (a.card,), trail=trail)
        out = _resolve_cast(s2, Act("cast", a.card, a.target), catalogue, trail, to="exile")
        for x in a.extra:
            if out is not None and not out.won:             # won with the original alone: the copy may bring its card all the same
                out = brought_back(out, x) if x in out.graveyard else None
        return out
    if a.kind == "escape":
        cost = card_cost(a.card, catalogue)
        if k is not None and (k.fx == "ritual_culling" or k.params.get("sacrifice") == "creature") and s.creatures < 1:
            # its additional cost is a creature, escaped or cast (held-out 41421 g73: Culling the Weak took Tymna,
            # the only creature, and the planned escape of Diabolic Intent was never offered)
            return None
        s2 = pay(s, taxed(s, cost, "Creature" in card_types(a.card, catalogue)))
        if s2 is None:
            return None
        if k is not None and k.params.get("sacrifice") == "creature":
            s2 = gave_body(s2)
        fuel = sorted(n for n in s2.graveyard if n != a.card and n not in (ORACLE, CONSULT, PACT, LED, FREEZE))[:3]
        if len(fuel) < 3:
            # short of other cards, the pieces no longer needed are fuel too: with the library gone a partner does
            # nothing (held-out 70711 g31: the Station loop milled to 0 with only Consultation, Pact, Brain Freeze
            # and two others beside LED and the Oracle; LED's escape for blue was never seen and the pilot decked)
            spare = [n for n in (FREEZE, PACT, CONSULT, LED) if n in s2.graveyard and n != a.card
                     and (s2.library_size == 0 or n in (FREEZE,))]
            fuel = (fuel + spare)[:3]
        if len(fuel) < 3:
            return None
        s2 = replace(s2, graveyard=s2.graveyard - {a.card} - set(fuel), exile=s2.exile | set(fuel),
                     hand=s2.hand + (a.card,), trail=trail)
        return _resolve_cast(s2, Act("cast", a.card, a.target), catalogue, trail)
    # cast
    cost = card_cost(a.card, catalogue)
    if k is not None and k.fx == "ritual_culling" and s.creatures < 1:
        return None
    if k is not None and k.params.get("sacrifice") == "creature" and s.creatures < 1:
        return None
    if k is not None and k.params.get("sacrifice") == "artifact" and kn.sacrifice_artifact(s)[0] is None:
        return None
    if s.noncreature_mv_cap < 99 and not s.deck and cost.total == 0:
        return None                   # Lavinia counters a spell no mana was spent on
    s2 = pay_typed(s, taxed(s, cost, "Creature" in card_types(a.card, catalogue)), kinds_of(s, a.card, catalogue),
                   legend=is_legend(a.card, catalogue), prefer=cast_preference(s, a, catalogue))
    if s2 is None:
        return None
    if a.card in (BREACH, RECLAIM):
        s2 = spent_petal(s, s2)
    if k is not None and k.params.get("sacrifice") == "creature":
        s2 = gave_body(s2)      # Diabolic Intent's sacrifice: one body fewer
    if a.extra[:1] == ("led",):
        # a tutor to hand with Lion's Eye Diamond cracked while it is on the stack (bf_model._under_the_diamond): the rest of the hand is
        # gone before the card found comes to it, and the Diamond's mana waits for that card
        if LED not in s2.battlefield or a.card not in s2.hand:
            return None
        rest = list(s2.hand)
        rest.remove(a.card)
        s2 = replace(turbo.crack(replace(s2, hand=tuple(rest)), a.extra[1], catalogue), hand=(a.card,))
        a = replace(a, extra=())
    return _resolve_cast(s2, a, catalogue, trail)


CAVERN = "Cavern of Souls"
UNNAMED = "?"                     # a Cavern played in the search with Thassa's Oracle in hand: the first spell that needs its colour names the type


def is_legend(name: str, catalogue: Any) -> bool:
    return "Legendary" in (((catalogue.get(name) if catalogue is not None else None) or {}).get("supertypes") or ())


def kinds_of(s: AState, name: str, catalogue: Any) -> tuple:
    """The creature types of a spell, asked only while a Cavern of ours names one. For a Cavern still to be named only the Oracle's count: they
    are what bf_board.names_type names (F-111, tr-r21 ia-fresh-04 s3 row 70: Scrubland was played, and Cavern of Souls was the Oracle's {U}{U})."""
    if s.cavern == UNNAMED and name != ORACLE:
        return ()
    return tuple(((catalogue.get(name) if catalogue is not None else None) or {}).get("subtypes") or ()) if s.cavern else ()


def pay_typed(s: AState, cost: Cost, kinds: Any, *, legend: bool = False, **how: Any) -> AState | None:
    """``pay`` for a creature spell of these types: Cavern of Souls makes any colour for the type it names, {C} for all else. ``legend``: the spell
    is legendary, and a source that makes colours for those alone makes them (the plain payment goes first: it leaves them for the next one)."""
    if legend and any(x.legend for x in s.sources):
        plain = pay_typed(s, cost, kinds, **how)
        if plain is not None:
            return plain
        was = {_dc_replace(x, colours=x.legend, legend=""): x for x in s.sources if x.legend}
        lent = {x: y for y, x in was.items()}
        paid = pay_typed(replace(s, sources=tuple(lent.get(x, x) for x in s.sources)), cost, kinds, **how)
        return None if paid is None else replace(paid, sources=tuple(was.get(x, x) for x in paid.sources), tapped=tuple(was.get(x, x) for x in paid.tapped))
    if s.cavern == UNNAMED and kinds:
        plain = pay(s, cost, **how)
        if plain is not None:
            return plain
        return pay_typed(replace(s, cavern=kinds[-1]), cost, kinds, **how)
    if s.cavern not in kinds or not any(x.name == CAVERN for x in s.sources):
        return pay(s, cost, **how)
    paid = pay(replace(s, sources=tuple(_dc_replace(x, colours="WUBRG") if x.name == CAVERN else x for x in s.sources)), cost, **how)
    return None if paid is None else replace(
        paid, sources=tuple(_dc_replace(x, colours="C") if x.name == CAVERN else x for x in paid.sources),
        tapped=tuple(_dc_replace(x, colours="C") if x.name == CAVERN else x for x in paid.tapped))


def brought_back(s: AState, card: str) -> AState:
    """``card`` from our graveyard onto the battlefield (Sevinne's Reclamation, its copy)."""
    s = replace(s, graveyard=s.graveyard - {card}, battlefield=s.battlefield | {card})
    if card == ORACLE:
        # Thassa's Oracle enters: its trigger (devotion counts the Oracle itself), answered by Consultation or
        # Tainted Pact (catalogue D5, research note 3)
        s = replace(s, creatures=s.creatures + 1, devotion=s.devotion + 2)
        if s.library_gone or s.library_size <= s.devotion:
            return replace(s, won="oracle (library exiled)" if s.library_gone else "oracle (devotion)")
        return replace(s, oracle_trigger=True, sorcery=False)
    if card != BREACH:
        s = replace(s, artifacts=s.artifacts + 1)
    if card == "Lotus Petal":
        s = replace(s, sources=s.sources + (Src(card, ANY, one_shot=True),))
    # the Gifts / Intuition package's branch where Breach was binned (research note 1), and what its loop runs on
    s = replace(s, breach=s.breach or card == BREACH)
    return _station_loop(_breach_loop(s)) if s.breach else s


def _resolve_cast(s: AState, a: Act, catalogue: Any, trail: tuple[str, ...], to: str = "graveyard") -> AState | None:
    """``to``: where a spell that is no permanent goes. One cast by flashback is exiled, and is no fuel for Underworld Breach (tr-r24 ia-fresh-14 s2 row
    119: a "verified win" counted six cards, five lay there)."""
    k = knowledge(a.card)
    fx = k.fx if k else "none"
    t = card_types(a.card, catalogue)
    if s.noncreature_left == NO_SPELL and "Land" not in t:
        return None                   # Orim's Chant on us (tr-r17 ia-fresh-01)
    if "Creature" not in t and "Land" not in t:
        if s.noncreature_left <= 0:
            return None               # Deafening Silence (pod round 1 g05: Nature's Rhythm after Transmute Artifact)
        if s.noncreature_mv_cap < 99 and catalogue is not None and \
                int((catalogue.get(a.card) or {}).get("mana_value") or 0) > s.noncreature_mv_cap:
            return None               # an opposing Lavinia, Azorius Renegade (F-080; tr-r08 ae54)
        s = replace(s, noncreature_left=s.noncreature_left - 1)
    storm = s.storm + 1
    perm = bool(t & {"Artifact", "Creature", "Enchantment", "Planeswalker"})
    s = _move(s, a.card, "battlefield" if perm else to)
    s = replace(s, storm=storm, trail=trail,
                creatures=s.creatures + (1 if "Creature" in t else 0),
                artifacts=s.artifacts + (1 if "Artifact" in t else 0),
                devotion=s.devotion + (blue_pips(a.card, catalogue) if perm else 0))
    if s.kit and a.card in turbo.CARDS:
        return turbo.resolve(s, a, catalogue)
    if fx == "none" and s.graves and borrowed.lends(a.card, catalogue):
        return replace(s, lent=s.graves, graves=frozenset(), graveyard=s.graveyard - {a.card}, exile=s.exile | {a.card})
    if a.extra == THEIRS:
        then = next((x for n, lock, _copied, x in s.locks if (n, lock) == (a.card, a.target)), None)
        return None if then is None else replace(s, locks=(), **dict(then))
    if fx == "none" and a.target == ORACLE and takes_back(a.card, catalogue):
        if ORACLE not in s.battlefield:
            return None
        if s.kit:
            return turbo._gone(s, ORACLE, catalogue, "hand") if ORACLE in s.bodies else None
        return replace(s, hand=s.hand + (ORACLE,), battlefield=s.battlefield - {ORACLE}, creatures=s.creatures - 1,
                       devotion=max(0, s.devotion - blue_pips(ORACLE, catalogue)))
    c = s.pool_counter()
    if s.artifact_lock and fx in ("rock", "petal", "mox_opal", "mox_diamond", "mox_chrome") and \
            "Artifact" in card_types(a.card, catalogue):
        return s                      # it enters, and its mana ability cannot be activated
    if fx in kn.FX:
        return kn.resolve(s, a, k, catalogue)
    if fx == "rock":
        src = ours(s, rock_source(a.card), catalogue)
        return replace(s, sources=s.sources + ((src,) if src else ()))
    if fx == "petal":
        return replace(s, sources=s.sources + (Src(a.card, ANY, one_shot=True),))
    if fx == "mox_opal":
        return replace(s, sources=s.sources + ((Src(a.card, ANY),) if s.artifacts >= 3 else ()))
    if fx == "mox_diamond":
        if a.target not in s.hand:
            return None
        s = _move(s, a.target, "graveyard")
        return replace(s, sources=s.sources + (Src(a.card, ANY),))
    if fx == "mox_chrome":
        if a.target and a.target in s.hand:
            cols = colours_of(a.target, catalogue)
            s = _move(s, a.target, "exile")
            return replace(s, sources=s.sources + ((Src(a.card, cols),) if cols else ()))
        return s
    if fx == "led":
        return s
    if fx in ("ritual", "ritual_culling"):
        gives = str(k.params.get("gives", ""))
        for ch in gives:
            c[ch] += 1
        if fx == "ritual_culling":
            s = gave_body(s)
        return s.with_pool(c)
    if fx == "ritual_cabal":
        # threshold is checked as it resolves, still on the stack: it does not count itself (held-out 41421 g74: six
        # cards and Cabal Ritual made BBB, not the planned BBBBB, and Demonic Consultation went unpaid)
        gives = k.params["threshold"] if len(s.graveyard - {a.card}) >= 7 else k.params["gives"]
        for ch in gives:
            c[ch] += 1
        return s.with_pool(c)
    if fx == "rain_of_filth":
        # each land, tapped or not, can then be sacrificed for {B} (the mana plan names the sacrifice ability after
        # the land's own tap: player._trace_plan); the observed state after Rain resolves holds the same sources
        lands = [x.name for x in s.sources + s.tapped if x.land]
        return replace(s, sources=s.sources + tuple(Src(f"{n}{SACRIFICE}", "B", 1, one_shot=True) for n in lands))
    if fx == "tutor":
        return _tutor(s, a, k, catalogue)
    if fx == "oracle":
        if s.library_gone or s.library_size <= s.devotion:
            return replace(s, won="oracle (library exiled)" if s.library_gone else "oracle (devotion)")
        # its trigger is on the stack: only instant-speed responses until it resolves
        return replace(s, oracle_trigger=True, sorcery=False)
    if fx == "oracle_partner":
        if s.oracle_trigger:
            return replace(s, won=f"oracle_{'consultation' if a.card == CONSULT else 'pact'}")
        if a.card == PACT and ORACLE not in s.hand and s.top and s.top[0] == ORACLE:
            # Thassa's Oracle known on top (Imperial Seal, Vampiric Tutor): the Pact's first card, taken to hand
            # (csi-dev40f g07: valued as the library gone with the Oracle still counted on top; it exiled it all)
            return replace(s, hand=s.hand + (ORACLE,), top=s.top[1:])
        if a.card == PACT and a.target == ORACLE:
            # what lies above the Oracle is exiled with it: only our hand counts on from here
            return replace(s, hand=s.hand + (ORACLE,), library=frozenset(), library_size=max(1, s.library_size // 2), top=())
        # the unprotected order (library first, Oracle after) loses to a counter on Oracle: a small risk
        # Under Teferi, Time Raveler it is the only order there is, so the 3% is not a gamble the plan can avoid:
        # the counter risk is weighed by the win mode (strategy.win_mode), as for any Oracle cast
        return replace(s, library_gone=True, library=frozenset(), library_size=0, top=(),
                       risk=s.risk if s.teferi else 1 - (1 - s.risk) * 0.97)
    if fx == "breach":
        s = replace(s, breach=True)
        return _station_loop(_breach_loop(s))
    if fx == "station":
        return _station_loop(s)
    if fx == "borne":
        s = replace(s, flash=2)
        return _draw(s, 1)
    if fx == "flash_creature":
        return replace(s, flash=max(s.flash, 1))
    if fx == "reclamation":
        tgt = a.target
        if tgt not in s.graveyard:
            return None
        return brought_back(s, tgt)
    if fx == "photo":
        if ORACLE in s.battlefield and (s.library_gone or s.library_size <= s.devotion + 2):
            return replace(s, won="flash_photography_oracle")
        return s
    if fx == "draw":
        return _draw(s, int(k.params.get("draws", 1)))
    if fx == "ad_nauseam":
        n = ad_nauseam_cards(s, catalogue)
        s = replace(s, dug=s.dug + n, life=max(1, s.life - int(n * AVG_MV)),
                    library_size=max(0, s.library_size - n))
        if s.sorcery and s.my_turn:
            p = dig_probability(s, 0, catalogue, mana_now=True)
            if p > 0:
                # if the cards in hand do not win now, they still may next turn with all our mana
                return replace(s, won="ad_nauseam", risk=round(1 - p, 3),
                               fail_next=dig_probability(s, 0, catalogue, mana_now=False))
        return s
    if fx == "wheel":
        if s.kit:
            return _wheeled(s, a.card, str(k.params.get("deals") or ""))
        if NECRO in s.battlefield:
            # Necropotence exiles every discarded card: the hand is lost to Breach and Reclamation (research note 4)
            s = replace(s, exile=s.exile | set(s.hand), hand=(), dug=7, library_size=max(0, s.library_size - 7))
        else:
            s = replace(s, graveyard=s.graveyard | set(s.hand), hand=(), dug=7,
                        library_size=max(0, s.library_size - 7))
        return _tithe_treasures(s, 21)
    return s


def _wheeled(s: AState, card: str, deals: str) -> AState | None:
    """Every hand for new cards, as the card says it: seven for a hand discarded (Wheel of Fortune); as many as the largest hand discarded
    (Windfall: with three cards our most and an opponent's four, four); hand and graveyard into the library first (Timetwister), which
    leaves Underworld Breach nothing to escape and the used pieces to be found again. Cards known on top are drawn as what they are.
    None when the library holds fewer cards than we must draw: that loses the game."""
    held = len(s.hand) + s.dug
    n = max(held, s.opp_hand) if deals == "largest" else 7
    if deals == "shuffled":
        back = (set(s.hand) | s.graveyard | set(s.top)) - {card}
        s = replace(s, hand=(), top=(), library=s.library | back, graveyard=s.graveyard & {card},
                    library_gone=False,
                    library_size=s.library_size + held + len(s.graveyard - {card}))
    elif NECRO in s.battlefield:
        s = replace(s, exile=s.exile | set(s.hand), hand=())        # it exiles every discarded card (research note 4)
    else:
        s = replace(s, graveyard=s.graveyard | set(s.hand), hand=())
    if n > s.library_size:
        return None
    known = min(n, len(s.top))
    s = _draw(s, known)
    return _tithe_treasures(replace(s, dug=n - known, library_size=max(0, s.library_size - (n - known)), opp_hand=n), 3 * n)


TITHE = "Smothering Tithe"


def _tithe_treasures(s: AState, draws: int) -> AState:
    """Smothering Tithe: a Treasure for each opponent draw they do not pay {2} for, at the observed rate (inert
    seats never pay: research note 5; three draws a round, twenty-one per Wheel of Fortune)."""
    if TITHE not in s.battlefield or s.tithe_rate <= 0:
        return s
    n = int(round(draws * s.tithe_rate))
    return replace(s, artifacts=s.artifacts + n, sources=s.sources + tuple(Src("Treasure", ANY, one_shot=True) for _ in range(n)))


AVG_MV = 1.3                     # Blue Farm's mean mana value over the whole list (lands count 0)
# Ad Nauseam's cards, a conservative estimate: CSI reveals on above 10 life (specialist._ad_nauseam, Joe, 16 Dec);
# valuing the dig at that depth changed pile and tutor choices (tests/test_csi.py pile prompt), so the model keeps 20
AD_NAUSEAM_FLOOR = 20
AD_NAUSEAM_HAND_CAP = 14


def ad_nauseam_cards(s: AState, catalogue: Any) -> int:
    by_life = int((s.life - AD_NAUSEAM_FLOOR) / AVG_MV)
    return max(0, min(s.library_size, by_life, AD_NAUSEAM_HAND_CAP - (len(s.hand) - 1)))


FREE_MANA = {"Lotus Petal": 1, "Dark Ritual": 2, "Simian Spirit Guide": 1, "Chrome Mox": 1, "Mox Diamond": 1,
             "Cabal Ritual": 1, "Rite of Flame": 1, "Sol Ring": 1, "Mana Vault": 2, "Culling the Weak": 2}


def dig_probability(s: AState, n: int, catalogue: Any, *, mana_now: bool = False) -> float:
    """Chance that the unknown cards in hand (``s.dug`` plus n more random library cards) complete an Oracle
    route, counting the mana: the sources untapped now (``mana_now``) or next turn, plus fast mana among the
    drawn cards. Hypergeometric over the library *set*; no order is assumed."""
    L = max(1, s.library_size + s.dug)
    n = max(0, min(n + s.dug, L))
    if n == 0:
        return 0.0
    # the Oracle has to enter: one that stands on the battlefield already is no piece (tr-r23 ia-fresh-05 s3 row 455: Consultation searched for beside her)
    reach = set(s.hand) | (s.battlefield - {ORACLE})

    srcs = list(s.sources if mana_now else lasting(s))
    mana = sum(x.amount for x in srcs) + (sum(v for _k, v in s.pool) if mana_now else 0)
    blue = sum(x.amount for x in srcs if "U" in src_colours(x, s.opp_colours)) + (dict(s.pool).get("U", 0) if mana_now else 0)
    black = sum(x.amount for x in srcs if "B" in src_colours(x, s.opp_colours)) + (dict(s.pool).get("B", 0) if mana_now else 0)
    # a missing piece is found itself or by a direct tutor among the cards (bench b1 necro-l1: counting the pieces
    # alone, ten Necropotence cards were a 2% win; the deck's tutors make it several times that). Multivariate
    # hypergeometric over (Oracle, partners, tutors, the rest); each tutor used costs about two more mana.
    need_o = ORACLE not in reach
    need_p = not any(x in reach for x in PARTNERS)
    n_o = 1 if ORACLE in s.library else 0
    n_p = sum(1 for c in PARTNERS if c in s.library)
    n_t = 0 if s.no_search else sum(1 for c in DIRECT_TUTOR_COST if c in s.library and c not in ("Intuition", "Gifts Ungiven"))
    n_r = max(0, L - n_o - n_p - n_t)
    total = comb(L, n)
    p = 0.0
    tutors_used = 0.0
    for a in range(0, min(n_o, n) + 1):
        for b in range(0, min(n_p, n - a) + 1):
            for t in range(0, min(n_t, n - a - b) + 1):
                r = n - a - b - t
                if r > n_r:
                    continue
                deficit = (need_o and a == 0) + (need_p and b == 0)
                if t < deficit:
                    continue
                w = comb(n_o, a) * comb(n_p, b) * comb(n_t, t) * comb(n_r, r) / total
                p += w
                tutors_used += w * deficit
    if p <= 0:
        return 0.0
    need = 3 + 2 * (tutors_used / p) - mana
    expected_free = sum(v for c, v in FREE_MANA.items() if c in s.library) * n / L
    colour_ok = blue >= 2 and black >= 1 or mana >= 5
    if need > 0:
        p *= min(1.0, expected_free / (need + 0.5)) * 0.9
    if not colour_ok:
        p *= 0.6
    return round(max(0.0, min(1.0, p)), 3)


def _draw(s: AState, n: int) -> AState:
    """Known top cards come first; an unknown draw is not modelled as a specific card (no hidden order)."""
    top = list(s.top)
    hand = list(s.hand)
    lib = set(s.library)
    for _ in range(n):
        if top:
            c = top.pop(0)
            hand.append(c)
            lib.discard(c)
    unseen = n - (len(hand) - len(s.hand)) if s.kit else 0          # they are in hand all the same: next turn's odds count them (Valuer.p_next)
    return replace(s, hand=tuple(hand), top=tuple(top), library=frozenset(lib), library_size=max(0, s.library_size - n), dug=s.dug + unseen)


def _tutor(s: AState, a: Act, k, catalogue: Any) -> AState | None:
    kind = k.params.get("kind")
    s = shuffled(s)              # every tutor searches and shuffles (a top tutor then puts its card on top)
    life = s.life - int(k.params.get("life", 0))
    if kind == "pile":
        pile = list(a.extra)
        if not pile or any(p not in s.library for p in pile):
            return None
        get = int(k.params.get("get", 1))
        if k.params.get("bin"):
            # Gifts Ungiven: the opponent bins two of up to four; the rest come to hand
            get = max(0, len(pile) - int(k.params["bin"]))
        # an opponent hands us the cards worst for us; the planner scores piles by that worst case (csi-dev40a g04:
        # the ranking was reversed and Gifts Ungiven 'verified' a win with Oracle and Consultation in hand). The
        # worst split is the one that leaves no win possible this turn (may_win: a binned card counts only with
        # Breach to escape it, and a binned Breach never does); between those, the static piece ranking. Bench b3
        # adn-l1: [Consultation, Oracle, Breach, LED] was 'verified' by ranking alone (LED and Breach to hand); the
        # opponent binned Oracle and Breach and the line was dead
        def split(to_hand: tuple[str, ...]) -> AState:
            return replace(s, hand=s.hand + to_hand, graveyard=s.graveyard | (set(pile) - set(to_hand)),
                           library=s.library - set(pile), library_size=s.library_size - len(pile), life=life)

        if a.target == "pile_any":
            # search_win proves the pile against every split itself (pile_splits): any one split will do here
            return split(tuple(sorted(pile))[:get])

        def worst_first(to_hand: tuple[str, ...]) -> tuple:
            return (may_win(split(to_hand), catalogue), sum(_piece_rank(c, s) for c in to_hand), to_hand)
        return split(min(combinations(sorted(pile), get), key=worst_first))
    if a.target not in s.library:
        return None
    lib = s.library - {a.target}
    if kind in ("x_battlefield", "battlefield"):
        # onto the battlefield (Finale of Devastation, Green Sun's Zenith, Chord of Calling, Reshape, Transmute
        # Artifact, Tezzeret): X is the found card's mana value, paid now (Transmute pays only the difference)
        s = replace(s, life=life)
        if k.params.get("sacrifice") == "artifact":
            victim, s = kn.sacrifice_artifact(s)
            if victim is None:
                return None
            x = card_cost(a.target, catalogue).total
            if k.params.get("x_discount"):
                x = max(0, x - card_cost(victim, catalogue).total)
        else:
            x = card_cost(a.target, catalogue).total
        if kind == "x_battlefield" and x:
            s = pay(s, Cost(generic=x))
            if s is None:
                return None
        s = replace(s, library=lib, library_size=s.library_size - 1)
        return kn.put_onto_battlefield(s, a.target, catalogue, s.trail)
    if kind == "top":
        return replace(s, top=(a.target,) + s.top, library=lib, life=life)
    if kind == "beseech":
        if "free" in a.extra and not can_bargain(s):
            return None                         # what it would have sacrificed has paid for it
        s2 = replace(s, hand=s.hand + (a.target,), library=lib, library_size=s.library_size - 1, life=life)
        if "free" in a.extra and can_bargain(s) and card_cost(a.target, catalogue).total <= 4:
            pile = a.extra[1:]
            if pile[:1] == ("pile_any",):
                return beseech_free(bargained(s2), a.target, catalogue, *pile[:1], pile[1:])
            return beseech_free(bargained(s2), a.target, catalogue, "pile" if pile else None, pile)
        return s2
    s2 = replace(s, hand=s.hand + (a.target,), library=lib, library_size=s.library_size - 1, life=life)
    return found_at_random(s2, a.target) if kind == "random" else s2


def found_at_random(s: AState, card: str) -> AState:
    """`card` was just found and a random discard is to come: the whole hand is at stake, the found card with it. What losing
    each card means is the search's to say (planner._Chances); ``risk`` counts the found card alone, a lower bound for a
    state nobody searches on from."""
    n = len(s.hand)
    if n == 1:
        return discarded(s, card)
    return replace(s, risk=1 - (1 - s.risk) * (1 - 1.0 / n), at_risk=card)


def random_discard(a: Act) -> bool:
    """This act ends in a random discard of our own that the model leaves pending (``AState.at_risk``)."""
    k = knowledge(a.card)
    return a.kind in ("cast", "escape", "flashback") and k is not None and k.fx == "tutor" and k.params.get("kind") == "random"


def discarded(s: AState, card: str) -> AState:
    """`card` discarded from hand: to the graveyard, or exiled under Necropotence."""
    hand = list(s.hand)
    hand.remove(card)
    return replace(s, hand=tuple(hand), at_risk="",
                   **({"exile": s.exile | {card}} if NECRO in s.battlefield else {"graveyard": s.graveyard | {card}}))


def pending(s: AState) -> bool:
    """A random discard is still to come: the tutor has found its card and the hand has not yet paid for it."""
    return s.risk > 0 and bool(s.at_risk) and s.at_risk in s.hand


def discards(s: AState) -> list[tuple[float, AState]]:
    """Each card a pending random discard may take: its chance, and the state without it. The found card's own share of
    ``risk`` is taken out: what was at stake before the discard stays."""
    n = len(s.hand)
    if n < 2:
        return [(1.0, replace(discarded(s, s.at_risk), risk=0.0))]
    before = max(0.0, 1 - (1 - s.risk) / (1 - 1.0 / n))
    before = 0.0 if before < 1e-9 else before
    return [(c / n, replace(discarded(s, x), risk=before)) for x, c in sorted(Counter(s.hand).items())]


BARGAIN = ("Lotus Petal", "Lion's Eye Diamond", "Chrome Mox", "Mox Diamond", "Mox Opal", "Sol Ring", "Mana Vault",
           "Arcane Signet", "Fellwar Stone", "Mox Amber", "Jeweled Lotus")


BARGAIN_ENCHANTMENTS = ("Smothering Tithe",)


def bargain_victim(s: AState, allowed: frozenset[str] | None = None) -> str | None:
    """The permanent Beseech the Mirror's bargain sacrifices, what the rest of the turn misses least first: a token that makes no
    mana, a mana artifact already tapped (Beseech's mana is paid before the sacrifice), an expendable enchantment, and only then what
    can still pay for something: a Treasure (tr-r12 fresh-05: the second Treasure was Demonic Consultation's {B}, and the tapped
    Mox Diamond the bargain), an untapped mana artifact. Never a piece of a route (Underworld Breach)."""
    tapped, ready = {x.name for x in s.tapped}, {x.name for x in s.sources}
    # a Treasure or Lotus Petal whose mana paid for the cast is gone and is no bargain (F-011, tr-r22 ia-fresh-03 BlueFarm rows 65 to 101: Beseech
    # the Mirror with three lands and one Treasure, chosen four times and undone)
    spent = set() if s.artifact_lock else {n for n in (*TREASURES, "Lotus Petal") if n not in ready and n not in tapped}
    names = [n for n in sorted(s.battlefield) if (allowed is None or n in allowed) and n not in spent]
    tiers = (
        [n for n in names if n.endswith("Token") and n not in ready],
        [n for n in names if n in BARGAIN and n in tapped],
        [n for n in names if n in BARGAIN_ENCHANTMENTS],
        [n for n in names if n.endswith("Token")],
        [n for n in names if n in BARGAIN],
    )
    return next((t[0] for t in tiers if t), None)


def cast_preference(s: AState, a: Act, catalogue: Any) -> frozenset[str]:
    """Sources a cast should spend first because the cast itself switches them off: Beseech the Mirror bargained
    sacrifices an artifact, and Mox Opal below three artifacts makes nothing (tr-r05 g01-5b74 rows 101-109: the
    plan paid Beseech without Opal, bargained Chrome Mox away, and Demonic Consultation's {B} was to come from the
    Opal that had just lost metalcraft)."""
    if a.target in s.library and s.pool and not any(c == "C" for c, _n in s.pool) and "free" not in a.extra:
        # a search with coloured mana floating: a land that makes one {C} pays its {1}, and the colours stay for the card found (tr-r24 ia-seen-23 s3
        # row 48: Dark Ritual, Diabolic Intent and Ad Nauseam with Gemstone Caverns and Mana Vault, one black mana short)
        plain = frozenset(x.name for x in s.sources if x.amount == 1 and not x.one_shot and src_colours(x, s.opp_colours) == "C")
        if plain:
            return plain | {FLOAT_ON}
    if a.card != "Beseech the Mirror" or "free" not in a.extra or "Mox Opal" not in s.battlefield \
            or not any(x.name == "Mox Opal" for x in s.sources):
        return frozenset()
    v = bargain_victim(replace(s, tapped=s.tapped + s.sources))     # Beseech's mana is paid before the sacrifice
    if v is None or v not in BARGAIN or card_cost(a.target, catalogue).total > 4 or s.artifacts - 1 >= 3:
        return frozenset()
    return frozenset({"Mox Opal"})


def can_bargain(s: AState) -> bool:
    """Beseech the Mirror's bargain: an artifact, enchantment or token to sacrifice."""
    return bargain_victim(s) is not None


def bargained(s: AState) -> AState:
    """`s` with the bargain's sacrifice made (its mana source gone)."""
    v = bargain_victim(s)
    if v is None:
        return s

    def drop(srcs):
        out, gone = [], False
        for x in srcs:
            if not gone and x.name == v:
                gone = True
                continue
            out.append(x)
        return tuple(out)
    out = replace(s, battlefield=s.battlefield - {v}, tapped=drop(s.tapped) if v in {x.name for x in s.tapped}
                   else s.tapped, sources=s.sources if v in {x.name for x in s.tapped} else drop(s.sources),
                   artifacts=max(0, s.artifacts - (1 if v in BARGAIN or v in TREASURES else 0)),
                   graveyard=s.graveyard if v.endswith("Token") else s.graveyard | {v})
    # an artifact fewer: Mox Opal may lose metalcraft (tr-r05 g01-5b74)
    return metalcraft(out) if v in BARGAIN or v in TREASURES else out


def beseech_free(s: AState, card: str, catalogue: Any, target: str | None = None, extra: tuple[str, ...] = ()) -> AState | None:
    """Beseech the Mirror cast `card` (already in hand in `s`) without paying its mana cost: the stack is not
    empty while it resolves, so the free spell is cast at instant speed. A tutor cast free needs its `target`. Once
    it has resolved the stack is as before: sorcery speed comes back in our main phase (lel-dev40a g20: a free
    Demonic Consultation left Thassa's Oracle uncastable in the model for the rest of the turn, so the bargain was
    declined and the win waited a turn)."""
    gives_up = turbo._sacrifices(card)
    if gives_up and (s.creatures < 1 or s.kit and not s.bodies):
        return None                   # its mana cost is free, its creature is not (F-244, tr-r22 ia-fresh-03: Culling the Weak on an empty board)
    out = _resolve_cast(replace(s, sorcery=False), Act("cast", card, target, extra), catalogue, s.trail)
    if gives_up and out is not None:
        out = turbo.sacrificed(out, catalogue) if s.kit else gave_body(replace(out, creatures=s.creatures))
    return replace(out, sorcery=s.sorcery) if out is not None and not out.oracle_trigger else out


def _piece_rank(card: str, s: AState) -> int:
    """How much we need `card` from a pile (higher: more). An opponent hands us the lowest-ranked cards (Gifts
    Ungiven: the two they do not bin; Intuition: the one they give)."""
    order = [ORACLE, CONSULT, PACT, "Demonic Tutor", BREACH, LED, FREEZE, "Ad Nauseam", "Necropotence"]
    have = set(s.hand) | s.battlefield
    if card in PARTNERS and any(p in have for p in PARTNERS):
        return 0                                  # a duplicate function
    if card == ORACLE and ORACLE in have:
        return 0
    return 100 - order.index(card) if card in order else 1


def petal_escapes(s: AState, cost: str) -> int | None:
    """How many times Lotus Petal must come in and be cracked for ``cost``, or None when two are not enough."""
    for n in range(3):
        c = s.pool_counter()
        c["U"] += n
        if pay(s.with_pool(c), parse(cost)) is not None:
            return n
    return None


def petal_loop(s: AState) -> bool:
    """Underworld Breach + Lotus Petal + Brain Freeze on ourselves, with no Lion's Eye Diamond at hand (tr-r09 seen-12:
    four lands, Demonic Tutor and Brain Freeze, the Petal and five more cards in the graveyard): each Petal is one blue
    for three exiled cards and one more storm, so the mills outgrow the nine cards a cycle costs. Counted cycle by cycle
    from the storm there is; the hand is not discarded and pays nothing."""
    petal = "Lotus Petal"
    where = "bf" if petal in s.battlefield else "hand" if petal in s.hand else "gy" if petal in s.graveyard else ""
    if not where or s.artifact_lock or s.slow or s.noncreature_left < 40 or s.noncreature_mv_cap < 99 or dear(s) or not s.library_size \
            or not (FREEZE in s.hand or FREEZE in s.graveyard) or ORACLE in s.exile | s.battlefield or s.closing:
        return False
    fuel = len(s.graveyard - {petal, FREEZE, ORACLE, LED})
    lib, storm, first, cost = s.library_size, s.storm, FREEZE in s.hand, "{1}{U}"
    n = petal_escapes(s, cost)                      # our own mana helps the first cycle only
    if where == "bf" and n is not None:
        n += 1                                      # it is among the sources already: counted again below as free
    for cycle in range(12):
        if n is None:
            return False
        free = 1 if where != "gy" else 0
        fuel -= 3 * max(0, n - free) + (0 if first else 3)
        if fuel < 0:
            return False
        storm += n - (1 if where == "bf" else 0) + 1
        mill = min(lib, 3 * storm)
        lib -= mill
        fuel += mill
        where, first = "gy", False
        if cycle == 0:
            fuel -= (LED in s.library) + (ORACLE in s.library)      # milled, and never exiled
        if lib == 0:
            return fuel >= 9                                        # two Petals and the Oracle's own escape
        n = 2
    return False


def mills_them_out(theirs: tuple[int, ...], mine: int, fuel: int, storm: int, start: bool = True) -> bool:
    """Lion's Eye Diamond and Brain Freeze, escaped again and again with no Thassa's Oracle to win by: the copies empty every
    opponent's library and leave us a card to draw. A cycle exiles six cards and casts two spells; the copies that mill us put
    the next cycle's cards into the graveyard. ``start``: the first Diamond is there and needs no escape."""
    left, first = sorted(theirs), start
    for _ in range(40):
        left = [x for x in left if x > 0]
        if not left:
            return True
        fuel -= 3 if first else 6
        if fuel < 0:
            return False
        first, storm = False, storm + 2
        for _ in range(storm):
            if fuel < 6 and mine > 3 and any(x > 0 for x in left):
                mine, fuel = mine - 3, fuel + 3
            else:
                i = next((i for i, x in enumerate(left) if x > 0), None)
                if i is None:
                    break
                left[i] -= 3
    return False


MILLS = 30                       # cards of our own library that feed the loop while it empties the opponents' three


def _breach_loop(s: AState) -> AState:
    """Underworld Breach + Lion's Eye Diamond + Brain Freeze: escape LED, crack it for blue, escape Brain Freeze,
    repeat; the copies mill our library to 0, then Thassa's Oracle (cast or escaped) wins. Needs the three pieces
    reachable, Oracle in hand or graveyard, and enough other cards to exile as escape fuel."""
    if s.teferi:
        # the loop's executor casts each escape in response to the last spell's storm trigger: not under Teferi
        return s
    if not s.breach or not s.main:
        # the loop is run by the loop executor (breach_loop), in our main phase only (csi-fresh100 g56: Breach was
        # cast at our end step with Borne Upon a Wind's flash; the executor never ran and cleanup came)
        return s
    if s.artifact_lock or s.noncreature_left < LOCKED or s.noncreature_mv_cap < 99 or dear(s):
        # what the loop runs on is an artifact's ability (forced case bf-w16: cast for a certain win under Collector Ouphe); Deafening
        # Silence: each escape is a noncreature spell; an opposing Lavinia counters the free ones
        return s
    # the loop's first crack of Lion's Eye Diamond discards the hand; under Necropotence those cards are exiled, so
    # only Lion's Eye Diamond itself (cast first) is kept from the hand (csi-final100 g10, g76, g88)
    kept = set(s.hand) & {LED} if NECRO in s.battlefield else set(s.hand)
    reach = kept | s.graveyard | s.battlefield
    if not {LED, FREEZE} <= reach:
        return replace(s, won="breach_petal_brainfreeze") if petal_loop(s) else s
    fuel = len(s.graveyard | kept) - len({LED, FREEZE, ORACLE} & (s.graveyard | kept))
    if ORACLE in s.exile or ORACLE in s.battlefield or s.closing:
        # no Oracle to finish: the copies mill the three opponents instead, enough of them milling us to keep
        # the escapes fuelled (lines.md B1 variant; bench bf-l7: all copies at one opponent ran out of fuel after
        # two cycles). Each cycle nets {U} and two storm, so the mills grow 9, 15, 21, ...; about nine cycles
        # empty three libraries, and our own library pays the fuel
        need = 3 if LED in kept or LED in s.battlefield else 6
        if fuel >= need and s.library_size >= MILLS:
            # a long loop through three libraries, its targets chosen copy by copy: an Oracle finish is preferred
            return replace(s, won="breach_mill_opponents", risk=1 - (1 - s.risk) * 0.95)
        return s
    if ORACLE not in (kept | s.graveyard):
        return s
    # each cycle exiles 6 (LED and Brain Freeze escapes) and mills 3 x (storm + 1). Lion's Eye Diamond cast from the
    # hand makes the first Brain Freeze mill at least 6, which pays the next cycle's 6, and every later mill is
    # larger: 3 other cards pay the first escape. From the graveyard LED's own escape needs 3 more (bench b1
    # bf-l3-et: with 7 the old bar of 8 refused Enlightened Tutor for Breach, a win next turn)
    need = 3 if LED in kept or LED in s.battlefield else 6
    if fuel >= need:
        return replace(s, won="breach_led_brainfreeze")
    return s


SACRIFICE = " (sacrifice)"        # a land's Rain of Filth sacrifice ability, as a one-shot {B} source
STATION = "Grinding Station"
# artifacts that enter for {0} by escape and need nothing more (Mox Diamond needs a land each time)
FREE_LOOP = ("Lotus Petal", LED, "Mox Opal", "Chrome Mox")
# artifacts whose escape costs {1} and that make more than that when they are tapped before each sacrifice (tr-r10
# seen-04: Breach, Station and Sol Ring on turn 2 and no win seen; an Arcane Signet costs more than it makes)
PAID_LOOP = {"Sol Ring": 2, "Mana Vault": 3}
LOOP_ARTIFACTS = FREE_LOOP + tuple(PAID_LOOP)


def station_loop_ready(s: AState) -> str | None:
    """The 0-cost artifact the Breach + Grinding Station loop runs on, or None. Each cycle: the artifact enters
    (untapping Station), Station sacrifices it to mill us 3, and Breach escapes it ({0}, exiling 3 of the milled
    cards). The library empties, then Thassa's Oracle (cast, or escaped from the graveyard it was milled into) wins.
    From the graveyard alone the first escape needs 3 other cards."""
    if not s.breach or not s.main or STATION not in s.battlefield:
        return None
    # the loop mills us out: it runs only with Thassa's Oracle still to cast (in hand, graveyard or library; held-out
    # 91138 g85: with the Oracle already in play, its trigger spent, the loop milled us to 0 and we decked) and its
    # {U}{U} payable, or a Lion's Eye Diamond to crack for it
    if not (ORACLE in s.hand or ORACLE in s.graveyard or ORACLE in s.library or ORACLE in s.top or ORACLE in s.maybe):
        return None
    def reach(card):
        return card in s.battlefield or card in s.hand or card in s.graveyard
    # Lotus Petal ends the loop on the battlefield and adds one blue (bench station-l1: Breach took three of four
    # lands, the last land and the Petal pay the Oracle)
    own = reach(LED) or pay(s, parse("{U}{U}")) is not None or (
        reach("Lotus Petal") and pay(s, parse("{U}")) is not None)
    for art in LOOP_ARTIFACTS:
        if not own and not milled_blue(s, art):
            continue
        if s.noncreature_left < 40 or dear(s) or art in FREE_LOOP and s.noncreature_mv_cap < 99:
            continue                        # Deafening Silence; an opposing Lavinia counters every {0} escape
        if art in PAID_LOOP and pay(s, _finish_cost(s, art)) is None:
            continue
        # the escape exiles any 3 other cards, the other loop artifacts too (held-out 60221 g04: with Chrome Mox and
        # Lion's Eye Diamond not counted the loop stopped at 33 cards with the Oracle still in the library)
        others = len(s.graveyard - {ORACLE, art})
        if art in s.battlefield or art in s.hand or (art in s.graveyard and others >= 3):
            return art
    return None


def milled_blue(s: AState, art: str, start: str = "") -> float:
    """The chance that a card still in our library pays Thassa's Oracle once the Station loop has milled it: Lion's Eye
    Diamond ({U}{U}{U}), or Lotus Petal beside {U} of our own. It takes the loop artifact's place, Grinding Station
    sacrifices itself for the last mill and it is left in play to be cracked (specialist._station_step). Every escape
    before that exiles what a mill brought, so what is left for the Oracle's own escape is the graveyard we start with,
    the last mill, Station and the first loop artifact, less the two pieces. The exception is a card that comes with the
    last mill itself: that is the chance left out."""
    keys = [k for k in (LED, "Lotus Petal") if k in s.library
            and (k == LED or pay(s, parse(start + "{U}")) is not None)]
    if not keys or not s.library_size:
        return 0.0
    last = (s.library_size - 1) % 3 + 1
    fuel = len(s.graveyard - {ORACLE, art}) + last + 1 - (ORACLE in s.library or ORACLE in s.top) \
        - (3 if art in s.graveyard else 0)
    if fuel < 3:
        return 0.0
    return 1 - (last / s.library_size) ** len(keys)


def _finish_cost(s: AState, art: str) -> Cost:
    """What the Station loop on ``art`` needs from here: the Oracle's {U}{U}, and {1} for a paid artifact that is not in
    play untapped (its first tap pays the first escape, every later one pays for itself)."""
    up = art in s.battlefield and any(x.name == art for x in s.sources)
    start = "" if art in FREE_LOOP or up else "{1}"
    if pay(s, parse(start + "{U}{U}")) is None and milled_blue(s, art, start):
        return parse(start)
    return parse(start + "{U}{U}")


def _station_loop(s: AState) -> AState:
    """Breach + Grinding Station + an artifact (lines.md B4): won when the loop, played out card by card over the orders the
    library may have (bf_station), reaches Thassa's Oracle with its {U}{U} more often than not; the rest is the risk."""
    if s.won or not s.breach or STATION not in s.battlefield:
        return s
    from .bf_station import LEAST, LEAST_DUG, chance
    p = chance(s)
    # below an even chance it is not a win to start; behind a dig it is asked again once the dig has shown what is left
    if p < (LEAST_DUG if s.gone else LEAST):
        return s
    return replace(s, won="breach_grinding_station", library=frozenset(), library_size=0, top=(), risk=1 - (1 - s.risk) * p)


HAND_MANA = {"Lotus Petal": 1, "Chrome Mox": 1, "Mox Diamond": 1, "Mox Opal": 1, "Simian Spirit Guide": 1,
             "Dark Ritual": 2, "Cabal Ritual": 1, "Rite of Flame": 1, "Culling the Weak": 3, "Sol Ring": 1,
             "Mana Vault": 2, "Lion's Eye Diamond": 3}
DIRECT_TUTOR_COST: dict[str, int] = {"Demonic Tutor": 2, "Diabolic Intent": 2, "Gamble": 1, "Beseech the Mirror": 4,
                     "Intuition": 3, "Gifts Ungiven": 4}


def max_mana(s: AState, catalogue: Any) -> int:
    """An upper bound on the mana this turn: sources, pool, fetches, the land drop and fast mana in hand."""
    m = sum(x.amount for x in s.sources) + sum(v for _k, v in s.pool) + len(s.fetches)
    hand = list(s.hand)
    if s.land_drop and any("Land" in card_types(h, catalogue) for h in hand):
        m += 2 if any(h in ("Ancient Tomb", "City of Traitors") for h in hand) else 1
    m += sum(HAND_MANA.get(h, 0) for h in hand)
    if "Rain of Filth" in hand:
        m += sum(1 for x in s.sources + s.tapped if x.land)
    if LED in s.battlefield:
        m += 3
    return m


def may_win(s: AState, catalogue: Any) -> bool:
    """A cheap necessary condition for a win this turn; the search runs only when it holds."""
    if s.won:
        return True
    if s.deck == "kinnan":
        return kn.may_win(s, catalogue)
    hand = set(s.hand)
    reclaim = RECLAIM in hand or RECLAIM in s.graveyard
    # Sevinne's Reclamation returns a binned Breach (the Gifts package's branches, research note 1)
    gy_ok = s.breach or BREACH in hand or (BREACH in s.graveyard and reclaim)
    tutors = [h for h in hand if h in DIRECT_TUTOR_COST]
    if gy_ok and len(s.graveyard) >= 4:
        # a tutor Breach can escape (bench escape-dt-l6: Breach in hand, Demonic Tutor in the graveyard)
        tutors += [g for g in sorted(s.graveyard) if g in DIRECT_TUTOR_COST and g not in ("Intuition", "Gifts Ungiven")]
    draws_top = bool(s.top) and ("Borne Upon a Wind" in hand)

    def reach(card: str) -> int:
        """0: reachable without a tutor; 1: needs a tutor; 9: unreachable this turn."""
        if card in hand or card in s.battlefield or (card in s.top and draws_top):
            return 0
        if card in s.graveyard and gy_ok:
            return 0
        if card == ORACLE and card in s.graveyard and (RECLAIM in hand or RECLAIM in s.graveyard):
            return 0
        if card in s.library and tutors:
            return 1
        return 9

    mm = max_mana(s, catalogue)
    tutor_cost = min((DIRECT_TUTOR_COST[t] for t in tutors), default=9)
    if s.dug and mm >= 3:
        return True
    if "Ad Nauseam" in hand and mm >= 5:
        return True
    o = reach(ORACLE) if not s.oracle_trigger else 0
    if s.oracle_trigger or ORACLE in s.battlefield:
        o = 0
    if s.library_gone or s.library_size <= s.devotion + (0 if ORACLE in s.battlefield else 2):
        return o == 0 and mm >= 2 or o == 1 and mm >= 2 + tutor_cost
    best = None
    for partner in PARTNERS:
        need = o + reach(partner)
        if need >= 9:
            continue
        if need >= 2 and len(tutors) < 2:
            continue
        cost = (0 if s.oracle_trigger else 2) + (1 if partner == CONSULT else 2) + need * tutor_cost
        best = cost if best is None else min(best, cost)
    if best is not None and mm >= best:
        return True
    # a pile tutor finds the whole Breach package at once: Gifts Ungiven or Intuition with Breach, LED, Brain Freeze
    # and Sevinne's Reclamation (research note 1; search_win proves the pile against every split)
    # (with Breach in play, Gifts for LED and Brain Freeze; otherwise the package needs Sevinne's Reclamation)
    pile_tutor = ("Gifts Ungiven" in hand or "Intuition" in hand) and (
        (s.breach and mm >= 4) or (mm >= 6 and (RECLAIM in hand or RECLAIM in s.graveyard or RECLAIM in s.library)))
    if reach(BREACH) + reach(LED) + reach(FREEZE) <= (3 if pile_tutor else 1 if tutors else 0) \
            and reach(ORACLE) < 9 and mm >= 2:
        return True
    if (STATION in s.battlefield or STATION in hand) and reach(BREACH) == 0 and mm >= 2 and ORACLE not in s.exile \
            and any(reach(x) == 0 for x in LOOP_ARTIFACTS):
        return True
    in_reach = set(hand) | s.battlefield | s.graveyard          # with Breach in play the graveyard counts, a tutored one too
    if "Lotus Petal" in in_reach and FREEZE in in_reach and reach(BREACH) <= (1 if tutors else 0) and ORACLE not in s.exile \
            and mm >= 2:
        return True
    # Tainted Pact stops at Thassa's Oracle, Demonic Consultation answers its trigger
    return PACT in hand and reach(CONSULT) == 0 and ORACLE in s.library and mm >= 5


TYMNA = "Tymna the Weaver"
COMMANDER_CREATURES = (TYMNA, "Kraum, Ludevic's Opus", kn.KINNAN)


def tymna_draws(s: AState) -> int:
    """Cards Tymna draws after our next combat: one per opponent hit, a creature at each (inert goldfish seats never
    block), at most three opponents; none without Tymna in play."""
    return min(3, s.creatures) if TYMNA in s.battlefield else 0


VAULT = "Mana Vault"


def cast_from_command(s: AState, name: str, cost: str) -> AState | None:
    """A commander cast from the command zone (Tymna, Kraum): paid now, on the battlefield as a creature. Cavern of
    Souls makes any colour for Tymna, a Human Cleric, unless it names another type (the staple names Human; lel-dev40a g02: Command Tower and Cavern were
    Tymna's W and B, and the model counted Cavern as {C} only)."""
    vault = [x for x in s.sources if x.name == VAULT]
    if vault and not s.deck:
        # Mana Vault does not untap: kept for next turn when the rest pays (tr-r14 gf-fresh-06 row 24: Vault before Tymna read as
        # three mana spent on her {1}, so she was cast first and the Vault out of the next turn's mana)
        out = cast_from_command(replace(s, sources=tuple(x for x in s.sources if x.name != VAULT)), name, cost)
        if out is not None:
            return replace(out, sources=out.sources + tuple(vault))
    paid = pay_typed(s, taxed(s, parse(cost), True), ("", "Cleric", "Human") if name == TYMNA else (), legend=True)
    if paid is None:
        return None
    out = replace(paid, battlefield=paid.battlefield | {name}, creatures=paid.creatures + 1, storm=paid.storm + bool(paid.dearer),
                  command=tuple(x for x in paid.command if x[0] != name))
    return kn.check_win_cached(out, None) if out.deck == "kinnan" else out


LOCKED = 40                       # fewer noncreature spells left than this: a lock counts them (no lock: 99 at the start of a turn)
NO_NONCREATURE, NO_SPELL = -1, -2      # the same count for a turn in which none may be cast at all (silenced.py): over with that turn


def lasting(s: AState) -> tuple[Src, ...]:
    """What makes mana next turn, tapped now or not. Rain of Filth's sacrifice sources end with the turn, and the lands sacrificed to
    them are gone (tr-r15 ia-fresh-02 row 113: every land went into Necropotence for a 37% chance to win next turn, counted with
    the mana of those very lands; it was 12%)."""
    return tuple(x for x in s.sources + s.tapped if not x.name.endswith(SACRIFICE) and not (x.land and x.name in s.sacrificed))


NECRO_FLOOR = 10                      # Necropotence pays no life below this (Joe, 16 Dec)


def draws(s: AState) -> bool:
    """Whether the card on top of our library is in hand next turn. Under Necropotence we skip our draw step: the card comes only when
    our main phase is still to pay a life for it before the end step. (tr-r16 gf-seen-02 row 208: Vampiric Tutor at our end step put
    Ad Nauseam on top "for next turn"; it was never drawn.)"""
    return NECRO not in s.battlefield or s.main and s.life > NECRO_FLOOR


def never_drawn(s: AState) -> bool:
    """Nothing we hold or have in play brings the card on top of our library to our hand: no draw step, no Tymna the Weaver to come,
    no cantrip."""
    return not draws(s) and not (s.my_turn and s.main and tymna_draws(s)) and not set(turbo.CANTRIPS) & set(s.hand)


def next_turn(s: AState, draw: str | None = None, *, extra_turn: bool = False) -> AState:
    """Our next turn: everything untaps (one-shots stay spent), a new land drop, and one draw (the known top card,
    or `draw` when the planner enumerates library cards). ``extra_turn`` (Final Fortune): the turn follows this one
    at once, so no opponent draws first and Smothering Tithe makes nothing (tr-r09 seen-11 g01-3416 BlueFarm row 123
    counted two Tithe Treasures, in place of the two Final Fortune spent, and proved an unpayable Pact + Oracle)."""
    sources = lasting(s)
    hand = list(s.hand)
    lib = set(s.library)
    top = list(s.top)
    step = NECRO not in s.battlefield       # our draw step comes
    if top and draws(s):
        c = top.pop(0)
        hand.append(c)
        lib.discard(c)
    elif draw is not None and draw in lib and step:
        hand.append(draw)
        lib.discard(draw)
    vault = "Mana Vault" in s.battlefield and all(x.name != "Mana Vault" for x in s.sources)      # tapped: 1 damage at our draw step
    nxt = replace(s, asleep=frozenset(), graves=frozenset(), lent=frozenset(), ours=frozenset(), hand=tuple(hand), sources=sources, tapped=(), pool=(), land_drop=True, sorcery=True, life=s.life - (vault and s.life > 0),
                   sacrificed=frozenset(), battlefield=s.battlefield - s.sacrificed,
                   my_turn=True, own_turn=s.own_turn + 1 if s.own_turn else 0, main=True, closing=False, storm=0, breach=False, flash=0, oracle_trigger=False, top=tuple(top),
                   library=frozenset(lib), library_size=max(0, s.library_size - (step or len(top) < len(s.top))), trail=(), later=True,
                   # Deafening Silence allows one noncreature spell in every turn (tr-r14 ia-seen-01 row 235: the spell of this
                   # turn was cast, the next turn was read as allowing none, and every pile was worth nothing)
                   noncreature_left=1 if 0 <= s.noncreature_left < LOCKED else 99)
    if s.kit:
        nxt = turbo.turned(nxt)
    # the opponents' three draw steps before our turn
    return nxt if extra_turn else _tithe_treasures(nxt, 3)


def relevant_cards(s: AState, catalogue: Any) -> set[str]:
    """Library cards worth enumerating as tutor targets or draws: combination pieces, mana and tutors."""
    out = set()
    for c in s.library:
        k = knowledge(c)
        if k is None:
            continue
        if k.layer == "deck" or k.fx in ("rock", "petal", "led", "mox_chrome", "mox_diamond", "mox_opal", "guide",
                                         "ritual", "ritual_cabal", "ritual_culling", "rain_of_filth", "tutor",
                                         "ad_nauseam", "necro", "wheel", "borne", "land", "fetch", "reclamation",
                                         "dork"):
            out.add(c)
    return out


def iter_unique(xs: Iterable[str]) -> list[str]:
    seen: list[str] = []
    for x in xs:
        if x not in seen:
            seen.append(x)
    return seen


def as_dict(s: AState) -> dict[str, Any]:
    return {"hand": sorted(s.hand), "sources": [f"{x.name}:{x.colours}x{x.amount}" for x in s.sources],
            "pool": dict(s.pool), "graveyard": sorted(s.graveyard), "library": s.library_size, "life": s.life}


__all__ = ["AState", "Act", "Cost", "Src", "actions", "apply", "next_turn", "parse", "pay", "relevant_cards",
           "source_for_permanent", "field"]


_ASTATE_FIELDS = frozenset(f.name for f in fields(AState))

from . import turbo  # noqa: E402  (it reads this module)
