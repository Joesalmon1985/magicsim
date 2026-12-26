"""An offer to give up the hand, or a card of it, for new cards ("Discard your hand and draw five?"), for every deck.

The general rule reads "discard" as a cost and declines, whatever the hand is worth (tr-r17 ia-fresh-04 seat 1 row 98: City of Brass and
Sowing Mycospawn kept, five cards refused). Here the two hands are played side by side: ours, and new ones dealt from the cards of our own list
that we have not seen. The order of the library is not known and never read, the deals are a seeded shuffle of its names. Each hand is
given this turn's mana and the next turns' (a land a turn, rocks and rituals), and counts what it does with it: a line of the deck finished,
a card found, an answer held, a play made, each worth less the later it comes. A piece we hold for a win in reach therefore keeps the hand,
a hand that does nothing for turns does not. The same draws follow both. Before that the deck's own search for a win is asked: a hand that wins
this turn or the next one with no card drawn, where the board alone does not, is kept.

Then what the draw costs: a library that would be (nearly) empty, permanents that forbid, take, punish or are paid by a draw of ours. What
the cards given up still do is counted for the new hand: those the graveyard can cast, a line's piece that has to lie there, a trigger on the
discard. What an opponent draws by the same offer is that player's own choice and comes either way, so that it speaks neither for nor
against ours.

Asked last, after every line of ours. While a plan is under way, or the two hands are near each other, ours is kept."""
from __future__ import annotations

import re
import tomllib
import zlib
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

from . import capability as K, elsewhere, parts

SAMPLES = 60                    # deals compared
TURNS = 3                       # our next turns looked at, after this one
LATER = 0.65                    # what a turn's delay leaves of a play's worth
WIN = 10.0                      # a line of the deck finished
FINDS = 2.0                     # a tutor, a source of cards
ANSWER, FREE = 1.2, 0.4         # an answer held (nothing in a goldfish game), and one that needs no mana besides
PLAY, MANA, LAND = 0.8, 0.6, 0.4        # any other spell cast; a card that makes mana and a land played, besides the mana
IDLE = 0.2                      # a card still in hand at the end
MARGIN = 0.1                    # what the new hand must be better by, for each card of it
SPARE_LIBRARY = 5               # cards that must be left: a draw step each, and the turns to win in
PUNISH, TAKES = 0.5, 1.6        # an opponent's gain for each card of ours: damage or a token; two cards
LOW_LIFE = 10

NUM = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
HAND = re.compile(r"^(?:you may )?(?:discard|shuffle|exile) your hand\b[^?]*?\bdraws? (?:up to )?(\w+)", re.I)
LOOT = re.compile(r"^(?:you may )?discard (a|one|two|three) cards?(?:,| and|, then|\?|\. if you do,?)[^?{}]*?\bdraws? (\w+)", re.I)
FREE_CARD = re.compile(r"^(?:you may )?draw (a|one|two|three) (?:additional )?cards?(?: \([^)]*\))?[?.]?$", re.I)
OTHER = re.compile(r"\bsacrifice\b|\bpay\b|\bsearch\b|\blose\b", re.I)
SIX = Path(__file__).resolve().parents[3] / "data" / "csi" / "six-lines.toml"


def offer(message: str, hand: int) -> tuple[int, int] | None:
    """(cards given up, cards drawn) of a question that asks nothing else; None for every other question."""
    text = re.sub(r"\s+", " ", str(message or "")).strip()
    if OTHER.search(text):
        return None
    m = HAND.match(text)
    if m:
        n = hand if m[1].lower() == "that" else NUM.get(m[1].lower(), int(m[1]) if m[1].isdigit() else 0)
        return (hand, n) if n else None
    m = LOOT.match(text)
    if m and hand:
        n = NUM.get(m[2].lower(), 0)
        return (min(hand, NUM[m[1].lower()]), n) if n else None
    return None


# ---- what a card is -------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Line:
    pieces: tuple[str, ...]
    yard: frozenset = frozenset()       # pieces that have to lie in the graveyard
    free: frozenset = frozenset()       # pieces that cost nothing
    mana: int = 0
    life: int = 0
    worth: float = WIN


@lru_cache(maxsize=1)
def _known() -> tuple[Line, ...]:
    from .cardfacts import combo_lines
    out = [Line(p, worth=WIN if kind == "win" else 0.6 * WIN) for _id, p, kind in combo_lines()]
    with SIX.open("rb") as f:
        for ln in tomllib.load(f).get("lines", []):
            if ln.get("hand"):
                continue                    # a full hand discards at the end of the turn: no card of it is an outlet
            out.append(Line(tuple(ln["pieces"]), frozenset(ln.get("yard", ())), frozenset(ln.get("free", ())), int(ln.get("mana", 0)),
                            int(ln.get("life", 0))))
    return tuple(out)


@dataclass
class Card:
    name: str
    cost: int = 0
    land: bool = False
    makes: int = 0                      # mana it makes every turn
    burst: int = 0                      # mana it makes once
    colours: frozenset = frozenset()
    pips: frozenset = frozenset()
    finds: str = ""                     # what a tutor finds: "card" or a card type
    types: frozenset = frozenset()
    worth: float = PLAY
    answer: bool = False
    free: bool = False
    pitch: int = 0                      # other blue cards of the hand its free cast exiles
    blue: bool = False


def _adds(text: str) -> int:
    """The mana a rule adds."""
    m = re.search(r"\badd ((?:\{[wubrgc]\})+)", text)
    if m:
        return m[1].count("{")
    m = re.search(r"\badd (\w+) mana", text)
    return NUM.get(m[1], 1) if m else 1 if re.search(r"\badd \{|\badds? .*mana", text) else 0


def _card(name: str, cat: Any, goldfish: bool, commander: bool) -> Card:
    from ..competitive.roles import role_of
    from .cardfacts import ABILITY_COUNTERS, COMBAT_ANSWERS, ENGINE_ANSWERS, stops_spells
    from .goldfish import interaction_cards, shield_cards
    e = (cat.get(name) if cat is not None else None) or {}
    rules = [re.sub(r"<[^>]+>", " ", str(r)).lower() for r in e.get("rules") or []]
    text = " / ".join(rules)
    types = frozenset(str(t).lower() for t in e.get("types") or [])
    c = Card(name, int(e.get("mana_value") or 0), "land" in types, types=types,
             pips=frozenset(re.findall(r"\{([WUBRG])\}", str(e.get("mana_cost") or ""))), blue="U" in K.of(e).colours if parts.on("card_facts") else "{U}" in str(e.get("mana_cost") or ""))
    c.colours = frozenset(x.upper() for r in rules if "add" in r for x in re.findall(r"\{([wubrg])\}", r.split("add", 1)[1]))
    if re.search(r"mana of any|any color|that color|among", text) or c.land and "search your library" in text:
        c.colours = frozenset("WUBRG")
    if c.land:
        c.makes, c.worth = 1, 0.0
        return c
    taps = [r for r in rules if ":" in r and "{t}" in r.split(":", 1)[0] and "add" in r.split(":", 1)[1]]
    if taps and "{t}, sacrifice" not in taps[0] and "doesn't untap" not in text:
        c.makes, c.worth = max(1, max(map(_adds, taps))), MANA
    elif "discard your hand" not in text and "from your hand: add" not in text and re.search(r"\badd \{|\badd \w+ mana", text) and not types & {"creature"}:
        c.burst, c.worth = max(1, _adds(text)), MANA
    elif "from your hand: add" in text:
        c.burst, c.cost, c.pips, c.worth = 1, 0, frozenset(), MANA
    else:
        m = re.search(r"search your library for (?:a|an|up to \w+) ([\w ,]*?)cards?\b", text)
        if m and "land" not in m[1]:
            c.finds, c.worth = m[1].strip() or "card", FINDS
        elif "look at the top" in text and "as many times as you choose" in text:       # Lim-Dul's Vault: the library, five cards at a time
            c.finds, c.worth = "card", FINDS
        elif re.search(r"\bdraws? (?:a|two|three|four|five|seven|that many|x|cards)\b|put that card into your hand", text):
            c.worth = PLAY if re.search(r"sacrifice \{this\}: draw a card", text) else FINDS
        role = role_of(name, cat)
        if stops_spells(name) or name in ABILITY_COUNTERS or name in COMBAT_ANSWERS or name in ENGINE_ANSWERS \
                or name in interaction_cards() or name in shield_cards():
            how = str(role.get("free", "none"))
            c.answer, c.pitch = True, {"pitch": 1, "pitch_off_turn": 1, "pitch2": 2}.get(how, 0)
            c.free = how == "pact" or c.pitch > 0 or how == "commander" and commander
            c.worth = 0.0 if goldfish else ANSWER
    return c


# ---- what a hand does -----------------------------------------------------------------------------------------------------

@dataclass
class Board:
    """What stays the same whichever hand we have."""
    cards: dict[str, Card]
    lines: tuple[Line, ...]
    out: frozenset                      # our permanents
    command: frozenset                  # our commanders not in play
    yard: frozenset
    now: int                            # mana for the rest of this turn, 0 when it is not our main phase
    then: int                           # mana of our next turn, without a card more
    colours: frozenset
    drop: bool                          # a land drop left this turn
    life: int
    ours: bool                          # our own turn: a cleanup before the next one


def _finished(b: Board, hand: list[str], done: set, mana: int, colours: frozenset, yard: frozenset) -> float:
    """The best line of the deck this mana finishes from the hand, with one tutor for a missing piece."""
    best = 0.0
    tutors = sorted((c for c in (b.cards[n] for n in set(hand)) if c.finds and c.pips <= colours), key=lambda c: c.cost)
    for ln in b.lines:
        if ln.worth <= best or b.life < ln.life or not ln.yard <= yard:
            continue
        cost, missing, ok = ln.mana, [], True
        for p in ln.pieces:
            c = b.cards.get(p)
            if p in ln.yard or p in done or p in b.out:
                continue
            if c is None:
                ok = False
                break
            if p in hand or p in b.command:
                ok = ok and (p in ln.free or c.pips <= colours)
                cost += 0 if p in ln.free else c.cost
            else:
                missing.append(c)
        if not ok or len(missing) > 1:
            continue
        if missing:
            t = next((t for t in tutors if t.name not in ln.pieces and (t.finds == "card" or any(w in t.finds for w in missing[0].types))), None)
            if t is None or missing[0].land or not missing[0].pips <= colours:
                continue
            cost += t.cost + (0 if missing[0].name in ln.free else missing[0].cost)
        if cost <= mana:
            best = ln.worth
    return best


def _found(b: Board, t: Card, held: list[str], done: set, colours: frozenset, yard: frozenset) -> str:
    """The card a search cast before the line can be paid for finds: the one piece that a line still misses beside what we hold and have out."""
    best: tuple = (0.0, 0, "")
    for ln in b.lines:
        gap = [p for p in ln.pieces if p not in ln.yard and p not in held and p not in done and p not in b.out and p not in b.command]
        if len(gap) != 1 or len(ln.pieces) < 2 or gap[0] not in b.cards or b.life < ln.life or not ln.yard <= yard or t.name in ln.pieces:
            continue
        c = b.cards[gap[0]]
        if not c.land and c.pips <= colours and (t.finds == "card" or any(w in t.finds for w in c.types)):
            best = max(best, (ln.worth, -sum(b.cards[p].cost for p in ln.pieces if p in b.cards and p not in ln.free and p not in b.out), c.name))
    return best[2]


def played(b: Board, hand: Iterable[str], draws: Iterable[str], yard: Iterable[str] = ()) -> float:
    """What this hand does this turn and in the next ones, with these draws."""
    held, coming, grave = list(hand), list(draws), b.yard | frozenset(yard)
    total, rate, base, colours, done = 0.0, 1.0, b.then, b.colours, set()
    for t in range(TURNS + 1):
        if t and t <= len(coming):
            held.append(coming[t - 1])
        for n in [n for n in held if b.cards[n].free and b.cards[n].worth]:      # it needs no mana: there from this moment on
            if sum(1 for x in held if x != n and b.cards[x].blue) >= b.cards[n].pitch:
                held.remove(n)
                total += (b.cards[n].worth + FREE) * rate
        mana, drop = (base, True) if t else (b.now, b.drop)
        if t or b.now or drop:
            land = next((n for n in held if b.cards[n].land), None) if drop else None
            if land is not None:
                held.remove(land)
                colours |= b.cards[land].colours
                mana, base, total = mana + 1, base + 1, total + LAND * rate
            for n in sorted((n for n in held if b.cards[n].makes or b.cards[n].burst), key=lambda n: (b.cards[n].cost, n)):
                c = b.cards[n]
                if c.land or c.cost > mana or not c.pips <= colours:
                    continue
                if c.burst:                          # used in the turn that needs it: here only to see whether it finishes a line
                    continue
                held.remove(n)
                done.add(n)
                mana += c.makes - c.cost if "creature" not in c.types else -c.cost
                base += c.makes
                colours |= c.colours
                total += c.worth * rate
            burst = sum(max(0, b.cards[n].burst - b.cards[n].cost) for n in held if b.cards[n].burst and b.cards[n].cost <= max(1, mana))
            won = _finished(b, held, done, mana + burst, colours | frozenset().union(*(b.cards[n].colours for n in held if b.cards[n].burst)), grave)
            if won:
                return total + won * rate
            for n in sorted((n for n in held if not b.cards[n].land), key=lambda n: (-b.cards[n].worth, b.cards[n].cost, n)):
                c = b.cards[n]
                if c.answer or c.burst or not c.worth or c.cost > mana or not c.pips <= colours:
                    continue
                if any(n in ln.pieces for ln in b.lines) and not c.types & {"creature", "artifact", "enchantment"}:
                    continue                         # a spell a line waits for is not spent
                held.remove(n)
                done.add(n)
                mana -= c.cost
                total += c.worth * rate
                if c.finds and (got := _found(b, c, held, done, colours, grave)):
                    held.append(got)                 # its line is finished in a later turn (tr-v9 ia-fresh-13 s3 row 46: Lim-Dul's Vault
                    #                                  beside Thassa's Oracle was worth a search and no more)
            for n in sorted(n for n in held if b.cards[n].answer):
                c = b.cards[n]
                if c.cost <= mana and c.pips <= colours:
                    held.remove(n)                   # held up once: its worth is counted at the first turn it can be cast
                    mana -= c.cost
                    total += c.worth * rate
        rate *= LATER
    return total + IDLE * sum(1 for n in held if b.cards[n].worth or b.cards[n].land)


# ---- what a draw costs ----------------------------------------------------------------------------------------------------

def _texts(pl: Any) -> list[str]:
    return [" ".join(str(r) for r in list(p.rules or []) or (p.card or {}).get("rules") or []).lower().replace("\u2019", "'") for p in pl.battlefield]


def draw_cost(ctx: Any, n: int) -> tuple[int, float, str]:
    """(cards we really get of n, what the rest costs us, why)."""
    from .drawpain import CARD, DAMAGE, LIMIT, TAKEN, draw_damage, draw_kills, gifts
    view = ctx.view
    cost, why = 0.0, []
    found = gifts(view)
    if any(g.what == TAKEN for g in found):
        return 0, 0.0, "our draws are taken"
    if any(g.what == LIMIT for g in found) or any(re.search(r"players can't draw more than one card each turn", t) for t in _texts(view.me)):
        n = min(n, 0 if view.my_turn else 1)
        why.append("one card a turn")
    for g in found:
        if g.what not in (DAMAGE, LIMIT):
            gain = 1.0 if g.second else n * (TAKES if g.what == CARD and g.amount > 1 else PUNISH) if g.each else PUNISH
            cost += gain
            why.append(f"an opponent gains by our draws ({gain:.1f})")
    if n and (dead := draw_kills(view, n)):
        return 0, 0.0, dead
    hurt = draw_damage(view) * n
    if hurt:
        left = view.me.life - hurt
        cost += PUNISH * n + max(0, LOW_LIFE - left)
        why.append(f"{hurt} damage by our draws, {left} life left")
    return n, cost, "; ".join(why)


# ---- the answer -----------------------------------------------------------------------------------------------------------

def _board(ctx: Any, library: list[str]) -> Board:
    from . import resources
    view, cat = ctx.view, ctx.catalogue
    me = view.me
    cards, commanders = ctx.csi_deck
    goldfish = bool(ctx.p("csi_goldfish", 0))
    out = frozenset(p.name for p in me.battlefield)
    command = frozenset(c for c in commanders if c not in out and c not in {h.name for h in view.hand} and c not in {_n(g) for g in me.graveyard or []})
    own = set(cards) | set(commanders) | out
    known = tuple(ln for ln in _known() if set(ln.pieces) | ln.yard <= own)
    names = set(library) | {h.name for h in view.hand} | set(commanders) | {p for ln in known for p in ln.pieces}
    main = view.my_turn and view.is_main_phase
    srcs = resources.read(ctx)
    best: dict[str, int] = {}
    colours: set = set()
    for s in resources.read(ctx, tapped=True, fetch=True):
        colours |= s.colours & set("WUBRG")
        asleep = any("doesn't untap" in str(r) for p in me.battlefield if str(p.id) == s.id and p.tapped for r in p.rules or [])
        best[s.key] = max(best.get(s.key, 0), 0 if asleep else s.amount - s.cost.total)
    now: dict[str, int] = {}
    for s in srcs:
        now[s.key] = max(now.get(s.key, 0), s.amount - s.cost.total)
    return Board({n: _card(n, cat, goldfish, bool(out & set(commanders))) for n in names}, known, out, command,
                 frozenset(_n(g) for g in me.graveyard or []), sum(now.values()) + sum(resources.floating(ctx).values()) if main else 0,
                 sum(best.values()), frozenset(colours), bool(main and not view.land_drops_used), int(me.life or 0), bool(view.my_turn))


def _n(c: Any) -> str:
    return str(c.get("name") if isinstance(c, dict) else getattr(c, "name", c))


def unseen(ctx: Any) -> list[str]:
    """The cards of our list that we have not seen: the library as a set, without its order."""
    me = ctx.view.me
    left = list(ctx.csi_deck[0])
    seen = [h.name for h in ctx.view.hand] + [p.name for p in me.battlefield] + [_n(c) for c in me.graveyard or []] \
        + [_n(c) for c in getattr(ctx.view, "my_exile", None) or []] + [str(i.get("name")) for i in ctx.view.stack or []] + list(ctx.csi_deck[1]) + sorted(elsewhere.away(ctx))
    for n in seen:
        if n in left:
            left.remove(n)
    return sorted(left)


def _still(ctx: Any, b: Board, gone: list[str]) -> float:
    """What the cards given up still do: cast from the graveyard, or by a trigger of ours on the discard."""
    from .castable import ways
    worth = sum(0.5 * b.cards[n].worth for n in gone if any(w.exile <= len(b.yard) + len(gone) - 1 for w in ways(n, ctx.catalogue, b.out)))
    bodies = [n for n in gone if "creature" in b.cards[n].types]
    for t in _texts(ctx.view.me):
        m = re.search(r"whenever you discard a creature card, you may pay ((?:\{[^}]+\})+)", t)
        if m and bodies:
            from .resources import floating, parse, pay, read
            if pay(m[1].upper(), read(ctx), floating(ctx), ability=True) is not None and parse(m[1].upper()).total:
                worth += WIN if any(n in ln.free for n in bodies for ln in b.lines) else 2 * PLAY
    return worth


def compare(ctx: Any, give: int, n: int, discarded: bool = True) -> tuple[float, float, list[str], str]:
    """(our hand's worth, the new hand's worth, the cards given up, what the draw costs). ``discarded``: they go to our graveyard."""
    from .planner import _Shuffler
    hand, library = [h.name for h in ctx.view.hand], unseen(ctx)
    n, cost, why = draw_cost(ctx, n)
    b = _board(ctx, library)
    rng = _Shuffler(zlib.crc32(" ".join(sorted(hand)).encode()) + 31 * len(library))
    deals = []
    for _ in range(SAMPLES if library else 1):
        order = list(library)
        rng.shuffle(order)
        deals.append((order[:n], order[n:n + TURNS]))

    def mean(rest: list[str], new: bool, gone: list[str]) -> float:
        return sum(played(b, rest + (five if new else []), later, gone) for five, later in deals) / len(deals)

    discarded = discarded and not any(re.search(r"whenever you discard a card, exile that card", t) for t in _texts(ctx.view.me))
    still = (lambda gone: _still(ctx, b, gone)) if discarded else (lambda gone: 0.0)
    keep = hand
    if b.ours and len(hand) > 7:                     # what the cleanup takes anyway
        keep = sorted(hand, key=lambda x: -b.cards[x].worth)[:7]
    old = mean(keep, False, [])
    if give >= len(hand):
        gone = list(hand)
        return old, mean([], True, gone if discarded else []) + still(gone) - cost, gone, why
    gone, rest = [], list(hand)
    for _ in range(give):                            # the card whose loss costs least
        x = max(sorted(set(rest)), key=lambda x: mean([*rest[:rest.index(x)], *rest[rest.index(x) + 1:]], False, [*gone, x]))
        rest.remove(x)
        gone.append(x)
    return old, mean(rest, True, gone if discarded else []) + still(gone) - cost, gone, why


def _wins(ctx: Any, hand: tuple[str, ...], now: bool) -> bool:
    """The deck's own search finds a win with these cards and the board, none drawn: this turn (``now``) or our next one."""
    from . import kinnan_dev, win_search
    from .specialist import _commander_cost
    deck, commanders = ctx.csi_deck
    if getattr(ctx, "csi_model_enabled", False):
        from ..competitive.combo import pool
        from .model import next_turn
        from .planner import Params, Valuer
        from .state import build_state
        V = getattr(ctx, "csi_valuer", None) or Valuer(ctx.catalogue, Params())
        V.start_decision()
        s = build_state(ctx, deck, commanders, (), pool(ctx))
        s = replace(s, hand=hand, sorcery=True, main=True)          # as it will be once the offer has been answered
        if V.win(s if now else next_turn(V._end_of_turn(s), None)).won:
            return True
    pos = win_search.position(ctx, deck, commanders, commander_cost=_commander_cost, goldfish=bool(ctx.p("csi_goldfish", 0)))
    pos.hand = hand
    if not now:
        pos = kinnan_dev.next_turn(pos)
    pos.main, pos.kill = True, False
    return win_search.prove(pos) is not None


def needed(ctx: Any) -> str:
    """'' or the turn that wins with the cards we hold and not without them."""
    hand = tuple(h.name for h in ctx.view.hand)
    for now, when in ((True, "this turn"), (False, "the next turn")):
        if (not now or ctx.view.my_turn and ctx.view.is_main_phase) and _wins(ctx, hand, now):
            return "" if _wins(ctx, (), now) else when
    return ""


def free_card(spec: Any, ctx: Any) -> list:
    """"Draw a card" for nothing, with a full hand, against opponents: seven of eleven cards at our cleanup are better than seven of ten, and
    until then each may answer. The general rule declines from ten cards on, for the library's sake; that is asked of the library. (F-107, tr-v9
    ia-seen-11 s2 rows 198 and 201, ia-fresh-16 s2 rows 166 and 175: four cards declined with 72 to 74 in the library.)"""
    m = FREE_CARD.match(re.sub(r"<[^>]+>", "", str(ctx.req.message or "")).strip())
    size, held = int(ctx.view.me.library_size or 0), len(ctx.view.hand)
    if m is None or ctx.p("csi_goldfish", 0) or held < int(ctx.p("draw_hand_cap", 10)):
        return []
    n = NUM.get(m[1].lower(), 0)
    got, cost, _why = draw_cost(ctx, n)
    if not got or cost or size - n < int(ctx.p("draw_library_floor", 15)):
        return []
    return [spec.rec({"choice": "yes"}, 300.0, f"a card for nothing: {held} in hand, {size} in the library", csi_level=5)]


def answer(spec: Any, ctx: Any) -> list:
    from .coordinator import MEM
    if ctx.kind != "ask" or not getattr(ctx, "csi_deck", None):
        return []
    if free := free_card(spec, ctx):
        return free
    asked = offer(ctx.req.message or "", len(ctx.view.hand))
    if asked is None:
        return []
    give, n = asked
    size = int(ctx.view.me.library_size or 0)
    if size - n < SPARE_LIBRARY:
        return [spec.rec({"choice": "no"}, 300.0, f"new cards: {n} of the {size} left in the library would draw us out", csi_level=5)]
    reserved = getattr(ctx, "csi_reserved", None) or set()
    if (ctx.memory.__dict__.get(MEM) or {}).get("live") or reserved & {h.name for h in ctx.view.hand}:
        return [spec.rec({"choice": "no"}, 300.0, "new cards: the plan under way counts on the hand", csi_level=5)]
    if give and (when := needed(ctx)):
        return [spec.rec({"choice": "no"}, 300.0, f"new cards: {when} wins with the hand we hold", csi_level=5)]
    old, new, gone, why = compare(ctx, give, n, "discard" in str(ctx.req.message).lower())
    yes = new > old + MARGIN * n
    text = f"new cards: {n} for {', '.join(gone) or 'no card'}, {new:.1f} against {old:.1f}" + (f" ({why})" if why else "")
    return [spec.rec({"choice": "yes" if yes else "no"}, 300.0, text, csi_level=5)]


__all__ = ["answer", "compare", "draw_cost", "offer", "played", "unseen"]
