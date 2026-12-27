"""Sisay loop-to-win executor: turns a running Derevi + Emiel blink loop into a Mount Doom kill, with the arithmetic
done before each step (training round 1 review, games 29ce, c617, 7e00, 3ac3).

The reference pilot's engine (competitive/sisay.py, frozen) decides one action at a time from local rules. In
training round 1 it lost won-looking positions in two ways this module addresses:

* it built mana it could not spend (29ce: 114 green from Gaea's Cradle, no Mount Doom, every Derevi untap on the
  Cradle) and ran into the bridge's per-turn interaction cap (500, config.py ``bridge_max_interactions_per_turn``),
  which auto-passes the rest of the turn: every blink costs about 11 decisions, a ping about 5;
* a Sisay search made mid-stack without a mana plan failed its payment, and the bridge then hides that ability for
  the rest of the turn (BridgeInteractionState.failedManaCasts), so the outlet was gone.

Each decision this module re-reads the board and simulates the whole conversion (``simulate``): fetch Mount Doom
with Sisay if it is not out (her search needs mana value below her power; Doom's is 0), then repeat: ping when
{1}{B}{R} is payable and the loop can continue, otherwise tap the repeatable source and blink Derevi with Emiel,
aiming Derevi's untap at Mount Doom (when the next ping is then payable), at a source of a colour the outlet lacks,
or at the repeatable source (Gaea's Cradle, Bloom Tender). A blink paid by tapping the repeatable source is paid
by the engine itself in XMage's order (colourless, black, blue, green, red, white), so Bloom Tender's black never
survives its own blink; with three spare mana floating the blink is paid from the pool by name instead, keeping
black and red, and the ping's own payment may tap the untapped repeatable source. The simulation counts mana exactly, damage against every living opponent
(Mount Doom hits each, so the highest life total decides), and the interaction budget left this turn; it is bounded
by that budget, a step cap and a no-progress check. The executor then takes the simulation's first step. It never
accepts an open-ended repeat: every step is one engine action.

When the arithmetic does not close (no outlet, no source of a needed colour, no net-positive source) it abandons
with the reason in the record (``sisay_convert`` in the decision's plan), and with no reachable outlet it vetoes
the reference engine's blinks so the turn's interactions are not spent on mana that cannot be used.

Selvala, Heart of the Wilds ("{G}, {T}: Add X mana in any combination of colors, where X is the greatest power among
creatures you control") is a third repeatable source, kind "selvala": X from the engine's own hint line on the card
("Greatest power among creatures you control: N"), every colour, and {G} to activate. A blink is paid by tapping her
inside Emiel's payment: the mana plan is her tap entry, then the {G} (pool GREEN or a green one-mana source). The
engine then asks the colour split, a GAME_GET_MULTI_AMOUNT prompt "Distribute mana among colors" with items W, U, B,
R, G and total X (the owner's games of 17 Dec 2026, play-20261217-225020 seq 897; training round 5 gf g02-0d8e row
130), which this module answers (``selvala_amounts``): the colours the next steps need first (a {G} for her next
activation, then the outlet's colours: {W}{U}{B}{R}{G} for Sisay's search or {B}{R} for a ping), the rest spread over
B, R and G, plus three more black for the blink's {3}, which the engine pays from the new mana in its own order
(colourless, black, blue, ...). Derevi untapping Selvala nets X - 4 a blink. The same text granted to another
creature (Agatha's Soul Cauldron with Selvala or Bloom Tender exiled under it, on a creature with a +1/+1 counter)
is read as the same kind when it is that creature's only mana ability (so its tap entry needs no ability index).
Cryptolith Rite needs nothing extra: the creatures' "{T}: Add one mana of any color." lines are one-mana sources.

Not executed: Selvala tapped inside a ping's or a search's payment (only blinks use her); Agatha's Soul Cauldron's
"spend mana as though it were mana of any color" for Selvala's {G} (a {G} is still required); Sisay fetching
power-raising legends before Mount Doom (her search needs mana value below her power); and the bridge's interaction
cap itself, which is a setting (configs), not pilot behaviour.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from . import coordinator, searching

DEREVI, EMIEL, DOOM, SISAY = ("Derevi, Empyrial Tactician", "Emiel the Blessed", "Mount Doom",
                              "Sisay, Weatherlight Captain")
CRADLE, BLOOM, SELVALA = "Gaea's Cradle", "Bloom Tender", "Selvala, Heart of the Wilds"
BLINK = 3
COLOURS = "WUBRG"
POOL_WORDS = {"W": "WHITE", "U": "BLUE", "B": "BLACK", "R": "RED", "G": "GREEN", "C": "COLORLESS"}
SPLIT_PROMPT = "distribute mana among colors"     # GAME_GET_MULTI_AMOUNT for "Add X mana in any combination of colors"
SELVALA_TEXT = re.compile(r"add x mana in any combination of colors, where x is the greatest power among creatures you "
                          r"control", re.I)
BLOOM_TEXT = re.compile(r"for each color among permanents you control, add one mana of that color", re.I)
TRIGGER_ANSWERS = {"untap that permanent": "yes", "tap that permanent": "no", "pay {g/w}": "no"}
# decisions each step costs the bridge's per-turn interaction count (measured in training round 1: 29ce rows
# 221-231 a blink is 11; c617 rows 472-476 a ping is 5; a fetch with its colour prompts about 8)
COST = {"blink": 11, "ping": 5, "fetch": 8}
MEM = "sisay_convert"
SCORE = 400.0
LIFE_FLOOR = 12
RING = "The One Ring"


@dataclass
class Source:
    pid: str
    name: str
    kind: str                       # "cradle", "bloom", "selvala" (repeatable) or "one" (one mana a tap)
    amount: int                     # mana per tap
    colours: frozenset[str]
    entries: dict[str, str]         # colour -> mana_plan entry (one-shot sources)
    entry: str                      # mana_plan entry for the whole tap (repeatable sources)
    tapped: bool
    usable: bool                    # can be tapped now (not summoning sick, not under a "can't activate")
    pain: bool = False
    prompts: frozenset[str] = frozenset()   # entries whose tap asks "Select a color of mana" (any-colour lines)
    sac: bool = False                       # sacrificed to tap (Treasure): never comes back
    cost: str = ""                          # coloured pips its tap costs (Selvala: "G")


class Tap(str):
    """A mana_plan tap entry that remembers the colour it is meant to make (for the engine's colour prompt)."""
    colour: str = ""

    @staticmethod
    def of(entry: str, colour: str) -> "Tap":
        t = Tap(entry)
        t.colour = colour
        return t


@dataclass
class Model:
    pool: Counter
    sources: list[Source]
    doom: str                       # "absent", "tapped" or "ready"
    can_fetch: bool                 # Sisay's search is offered and Doom's mana value is below her power
    lives: list[int]
    budget: int
    life: int
    need: int = 0
    floor: int = LIFE_FLOOR         # painful sources are tapped only while life stays above this
    protected: dict = field(default_factory=dict)   # opponent -> why our damage cannot reach them this turn
    doom_gone: str = ""             # Mount Doom is in no zone Sisay can fetch from (its zone, e.g. 'graveyard')
    hidden: bool = False            # Sisay's search payable but not offered (the bridge hid it this turn)
    doom_hidden: bool = False       # Mount Doom untapped, its ping payable, but not offered (hidden after a failure)
    doom_pid: str = ""
    cradle_in_library: bool = False # Gaea's Cradle still in the library (Sisay can find it: legendary, mana value 0)
    creatures: int = 0
    cushion: dict = field(default_factory=dict)     # colour -> mana the pool should hold before the first ping
    still: bool = False             # an opponent's permanent stops the abilities of creatures (Cursed Totem): Emiel blinks nothing

    def __post_init__(self) -> None:
        # M2: Mount Doom is a consumer of the untap_loop contract; its requirement is n pings = the highest life among
        # the opponents our damage can reach (csi/modules.ping_outlet)
        from .modules import ping_outlet
        self.need = ping_outlet(self.lives).n


@dataclass
class Sim:
    pool: Counter
    tapped: set[str]
    doom: str
    dealt: int = 0
    budget: int = 0
    life: int = 99                  # our life after the plan's painful taps so far
    steps: list[tuple] = field(default_factory=list)
    cushion_stop: str = ""          # why the mana cushion stopped ('' while it is being built)
    cushion_at: dict = field(default_factory=dict)  # the pool when it stopped
    cushion_best: int = -1          # the cushion's best progress so far, and blinks since it last grew
    cushion_since: int = 0
    cushion_dead: list = field(default_factory=list)  # colours the cushion found the loop does not make
    kill: int | None = None         # interactions the kill needs without the cushion (its own simulation)


@dataclass
class Plan:
    win: bool
    pings: int                      # pings the simulation fits this turn
    need: int                       # pings that kill every living opponent
    blinks: int
    steps: list[tuple]
    reason: str
    no_outlet: bool = False
    cushion: dict = field(default_factory=dict)     # target, reached, stop (csi/cushion.py)

    @property
    def first(self) -> tuple | None:
        return self.steps[0] if self.steps else None

    def summary(self) -> str:
        return (f"{'kills every opponent' if self.win else 'does not kill'}: {self.pings}/{self.need} pings, "
                f"{self.blinks} blinks; {self.reason}")


# ---- reading the board ----------------------------------------------------------------------------------------------

def _mana_lines(rules: list[str]) -> list[str]:
    """The permanent's own tap-for-mana abilities, as sisay.colour_taps indexes them (the bridge's ability index)."""
    out = []
    for r in rules or []:
        if ":" not in r:
            continue
        cost, eff = r.split(":", 1)
        low = cost.lower()
        if "{t}" not in low or "add" not in eff.lower():
            continue
        if not re.fullmatch(r"\s*(\{[^}]+\}\s*,?\s*|pay \d+ life\s*,?\s*|sacrifice (this artifact|\{this\})\s*,?\s*)+",
                            low):
            continue
        out.append(r)
    return out


def imprint_colours(ctx: Context, p: Any) -> frozenset[str]:
    """Chrome Mox's colours: those of the card the engine shows as '[Imprinted card - X]' (empty without one).
    tr-r08 gf e91e Sisay1 row 124: the Mox (imprinted Spider-Woman, {1}{W/U}) was left out of the search's payment,
    WUBRG had no exact plan, the generic payer rolled the activation back and the search was hidden for the turn."""
    out: set[str] = set()
    for r in p.rules or []:
        r = str(r)
        if r.startswith("[Imprinted card"):
            name = r.split("-", 1)[1].strip(" ]") if "-" in r else ""
            e = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
            out |= set(re.findall(r"[WUBRG]", str(e.get("mana_cost") or "")))
    return frozenset(out)


def _one_shot(p: Any, usable: bool, legend_colours: frozenset[str] | None = None,
              imprint: frozenset[str] | None = None) -> Source | None:
    lines = _mana_lines(p.rules)
    if not lines or any(re.match(r"^\s*\{\d+\}", ln) for ln in lines):
        return None
    entries: dict[str, str] = {}
    prompts: set[str] = set()
    pain = False
    # City of Brass: "Whenever {this} becomes tapped, it deals 1 damage to you." (a trigger, not the mana line;
    # training round 4 gf g01-409e rows 276-1316: about 65 taps took the seat from 23 life to 1)
    tap_pain = any(re.search(r"becomes tapped, (it|\{this\}) deals \d+ damage to you", str(r), re.I)
                   for r in p.rules or [])
    sac = False
    for i, ln in enumerate(lines):
        cost, eff = (s.lower() for s in ln.split(":", 1))
        if re.search(r"\{[wubrg]\}", cost):
            continue                    # Selvala's '{G}, {T}: Add X': not a one-mana tap
        if "exiled card" in eff and imprint:
            pass                        # Chrome Mox with an imprint: the imprinted card's colours (below)
        elif "could produce" in eff or "target" in eff or "exiled card" in eff:
            continue
        if "spend this mana only" in eff and "abilit" not in eff:
            continue                    # Sisay's 'only to cast a legendary spell': pays no ability (training round 7)
        if "luck counter" in eff and not (p.counters or {}).get("luck"):
            continue
        cols = set(COLOURS) if "any color" in eff else {c for c in COLOURS if "{" + c.lower() + "}" in eff}
        if "any color among legendary" in eff and legend_colours is not None:
            # Mox Amber: only the colours of our legendary creatures and planeswalkers (tr-r07 bf9e Sisay1 row 366:
            # read as any colour, the ping counted a red that the engine's prompt never offered, the payment failed
            # and the bridge hid Mount Doom for the turn)
            cols = set(legend_colours)
        if "exiled card" in eff and imprint:
            cols = set(imprint)
            if len(cols) > 1:
                prompts.add(f"{p.id}:{i}" if len(lines) > 1 else str(p.id))
        this_pain = "life" in cost or "damage" in eff or tap_pain
        sac = sac or "sacrifice" in cost
        key = f"{p.id}:{i}" if len(lines) > 1 else str(p.id)
        if "any color" in eff:
            prompts.add(key)
        for c in cols:
            if c not in entries or (pain and not this_pain):
                entries[c] = key
        pain = pain or this_pain
    if not entries:
        return None
    return Source(str(p.id), p.name, "one", 1, frozenset(entries), entries, str(p.id), bool(p.tapped), usable, pain,
                  frozenset(prompts), sac)


def legend_colours(ctx: Context) -> frozenset[str]:
    """Colours among our legendary creatures and planeswalkers (Mox Amber's mana): their mana costs' colours."""
    out: set[str] = set()
    for q in ctx.view.me.battlefield:
        e = (ctx.catalogue.get(getattr(q, "body", q.name)) if ctx.catalogue is not None else None) or q.card or {}
        if "Legendary" not in (e.get("supertypes") or []):
            continue
        if not (q.is_creature or "Planeswalker" in (e.get("types") or [])):
            continue
        cost = str(e.get("mana_cost") or "")
        out |= {c for c in COLOURS if re.search(r"\{[^}]*" + c + r"[^}]*\}", cost)}
    return frozenset(out)


def _restricted(p: Any) -> bool:
    return any("can't use activated abilities" in str(r).lower() for r in (p.rules or []))


COLOUR_WORDS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}


def _bloom_colours(ctx: Context, bloom: Any) -> set[str]:
    """Bloom Tender's colours: the engine's own hint on the card ("Colors among permanents you control: 4 (blue,
    white, black, green)"), else the colours of our nonland, nontoken permanents' mana costs. Not colour identity:
    in training round 2 (g01-0706 row 314) identity counted red for Sisay ({2}{W}, identity WUBRG), Bloom Tender
    made no red, and the Mount Doom ping's payment failed."""
    for line in bloom.rules or []:
        m = re.search(r"colors among permanents you control:\s*\d+\s*\(([^)]*)\)", str(line), re.I)
        if m:
            return {COLOUR_WORDS[w.strip().lower()] for w in m.group(1).split(",") if w.strip().lower() in COLOUR_WORDS}
        if re.search(r"colors among permanents you control:\s*0\b", str(line), re.I):
            return set()
    out: set[str] = set()
    for p in ctx.view.me.battlefield:
        if p.is_land or p.is_token:
            continue
        cost = str((ctx.catalogue.get(p.name) or {}).get("mana_cost") or "")
        out |= {c for c in COLOURS if re.search(r"\{[^}]*" + c + r"[^}]*\}", cost)}
    return out


def greatest_power(ctx: Context, p: Any = None) -> int:
    """X for Selvala's ability: the engine's hint on the card ("Greatest power among creatures you control: 7"),
    else the greatest power among our creatures as the engine reports them."""
    for line in (p.rules or []) if p is not None else []:
        m = re.search(r"greatest power among creatures you control:\s*(-?\d+)", str(line), re.I)
        if m:
            return int(m.group(1))
    return max((int(q.power or 0) for q in ctx.view.me.battlefield if q.is_creature), default=0)


def _repeatable(ctx: Context, p: Any, usable: bool) -> Source | None:
    """Bloom Tender or Selvala, by name or by their ability text granted to another creature (Agatha's Soul
    Cauldron). A granted copy counts only when it is the creature's one mana ability: its tap entry then needs no
    ability index (the order of granted abilities in the engine's list is not seen)."""
    rules = [str(r) for r in p.rules or []]
    lines = _mana_lines(rules)
    sel = next((i for i, ln in enumerate(lines) if SELVALA_TEXT.search(ln)), None)
    if sel is not None and (p.name == SELVALA or len(lines) == 1):
        cost = re.findall(r"\{([wubrg])\}", lines[sel].split(":", 1)[0].lower())
        entry = f"{p.id}:{sel}" if len(lines) > 1 else str(p.id)
        return Source(str(p.id), p.name, "selvala", greatest_power(ctx, p), frozenset(COLOURS), {}, entry,
                      bool(p.tapped), usable, cost="".join(c.upper() for c in cost))
    bloom = p.name == BLOOM or (any(BLOOM_TEXT.search(r) for r in rules) and not lines)
    if bloom:
        cols = _bloom_colours(ctx, p)
        return Source(str(p.id), p.name, "bloom", len(cols), frozenset(cols), {}, str(p.id), bool(p.tapped), usable)
    return None


def read_model(ctx: Context, budget: int) -> Model:
    from ..competitive.combo import HASTE_FOR_ABILITIES, can_tap, opposing_life, pool
    from ..competitive.sisay import sisay_power
    from .win_search import read_hate
    me = ctx.view.me
    sources: list[Source] = []
    haste = any(q.name in HASTE_FOR_ABILITIES for q in me.battlefield)
    legends = legend_colours(ctx)
    for p in me.battlefield:
        # a summoning-sick creature taps only with haste or a "as though it had haste" source (Shang-Chi, Samut,
        # Tyvar): g01-0706 tapped a fresh Bloom Tender under Shang-Chi; g03-613d (no such source) could not
        sick = bool(p.is_creature and p.summoning_sick and not (haste or p.has("haste")))
        usable = can_tap(ctx, p) if not p.tapped else not sick
        usable = usable and not _restricted(p)
        if p.name == DOOM:
            continue
        if p.name == CRADLE:
            n = sum(1 for q in me.battlefield if q.is_creature)
            sources.append(Source(str(p.id), p.name, "cradle", n, frozenset("G"), {}, str(p.id), bool(p.tapped),
                                  not _restricted(p)))
            continue
        rep = _repeatable(ctx, p, usable)
        if rep is not None:
            sources.append(rep)
            continue
        s = _one_shot(p, usable, legends, imprint_colours(ctx, p))
        if s is not None:
            sources.append(s)
    doom = next((p for p in me.battlefield if p.name == DOOM), None)
    state = "absent" if doom is None else ("tapped" if doom.tapped else "ready")
    mv = int((ctx.catalogue.get(DOOM) or {}).get("mana_value") or 0)
    gone = doom_zone(ctx) if doom is None else ""
    can_fetch = any(p.name == SISAY for p in me.battlefield) and mv < sisay_power(ctx) and not gone
    shield = protected_opponents(ctx)
    lives = [int(o.life) for o in ctx.view.opponents if o.alive and int(o.life) > 0 and o.name not in shield]
    m = Model(pool=Counter(pool(ctx)), sources=sources, doom=state, can_fetch=can_fetch, lives=lives,
              budget=budget, life=int(me.life), doom_pid=str(doom.id) if doom is not None else "",
              cradle_in_library=_in_library(ctx, CRADLE) and mv_of(ctx, CRADLE) < sisay_power(ctx),
              creatures=sum(1 for q in me.battlefield if q.is_creature),
              floor=int(ctx.p("sisay_convert_life_floor", LIFE_FLOOR)), protected=shield, doom_gone=gone,
              still=read_hate(ctx.view).creatures_off or any(p.name == EMIEL and _restricted(p) for p in me.battlefield))
    if ctx.p("csi_cushion", 1):
        m.cushion = cushion_target(m)
        dead = ctx.memory.__dict__.get("sisay_cushion_dead") or {}
        if dead.get("turn") == ctx.view.turn:
            # colours an earlier plan this turn found the loop does not make: not chased again (bench cush-s1 rows
            # 35-1068: each new plan spent six more blinks on Selvala's green before its first ping, so every live
            # step was a blink and the pings never came)
            m.cushion = {c: n for c, n in m.cushion.items() if c not in dead.get("colours", [])}
    if state == "ready" and not any(str(c.get("name") or "") == DOOM and c.get("action") == "activate"
                                    for c in ctx.choices):
        if _ping_pay(m, Sim(Counter(m.pool), {s.pid for s in sources if s.tapped}, state))[0] is not None:
            # untapped and payable but not offered: the bridge hid it after a failed payment this turn
            m.doom_hidden = True
            if ctx.kind == "priority":
                from .metrics import hidden as _m0_hidden
                _m0_hidden("Mount Doom")                       # M0 counter (metrics.py)
    offered = any(str(c.get("name") or "") == SISAY and c.get("action") == "activate" for c in ctx.choices)
    if can_fetch and not offered and _can_pay(m, Sim(Counter(m.pool), {s.pid for s in sources if s.tapped}, state),
                                              "WUBRG", 0):
        # payable but not offered: the bridge hides an ability whose payment failed earlier this turn
        # (BridgeInteractionState.failedManaCasts, cleared at the next turn; 29ce rows 260-265)
        m.can_fetch, m.hidden = False, True
        if ctx.kind == "priority":
            from .metrics import hidden as _m0_hidden
            _m0_hidden("Sisay's search")                      # M0 counter (metrics.py)
    return m


def doom_zone(ctx: Context) -> str:
    """Where Mount Doom is when Sisay cannot fetch it: '' while it may be in the library (or no deck state is
    known), else the seat-visible zone ('graveyard', 'exile', 'hand') or 'not in the library'. Training round 4 ia
    g05-ad8b (rows 232-1042): Mount Doom was discarded to a loot, and the executor planned 'Sisay finds Mount Doom'
    for 680 rows while the engine's search could not list it."""
    if any((c.get("name") if isinstance(c, dict) else getattr(c, "name", None)) == DOOM
           for c in ctx.view.me.graveyard or []):
        return "graveyard"
    if any(h.name == DOOM for h in ctx.view.hand):
        return "hand"
    try:
        from ..competitive.specialists import cedh
        st = cedh(ctx)
    except Exception:  # noqa: BLE001 - no deck state (replays without a decklist): assume it is there
        return ""
    if not st:
        return ""
    if DOOM not in st.zones.library_assumed:
        return "not in the library"
    by, _who = searching.stopped(ctx.view)
    return f"library, and {by} keeps our searches from it" if by else ""


def protected_opponents(ctx: Context) -> dict[str, str]:
    """Opponents our damage cannot reach this turn, from seat-visible cards. Of the four pod lists only Kinnan's
    The One Ring has such an effect: "When {this} enters, if you cast it, you gain protection from everything until
    your next turn" (training round 4 ia g01-a17c rows 215-1391: the engine prevented every Mount Doom ping to
    Kinnan2 and the executor looped about 1000 rows). A Ring first seen on a player's battlefield counts as cast
    and protects that player until a later turn of theirs begins (remembered per permanent id)."""
    mem = ctx.memory.__dict__.setdefault("sisay_protect", {})
    turn, active = ctx.view.turn, str(ctx.req.active_player or "")
    own = ctx.memory.__dict__.setdefault("sisay_own_turns", [])
    if ctx.view.my_turn and turn not in own:
        own.append(turn)                # our own turns, so the protection's end is seen without a decision on theirs
    out: dict[str, str] = {}
    for o in ctx.view.opponents:
        for q in o.battlefield:
            if q.name != RING:
                continue
            seen = mem.setdefault(str(q.id), {"owner": o.name, "turn": turn, "active": active})
            if seen.get("expired"):
                continue
            if active == o.name and not (seen["active"] == o.name and seen["turn"] == turn):
                seen["expired"] = True      # its controller's next turn has begun: the protection has ended
                continue
            # round 9 tr-r09 g01-d3c9 (Sisay rows 1788-1852): evaluate returns early on other players' turns, so the
            # line above never saw Kinnan's turn and the shield stayed up for good. Counted from our own turns: seen
            # on our turn (it was cast earlier), every other player has had a turn by our next one; seen on its
            # controller's turn (or another player's), by our second
            later = sum(1 for t in own if t > int(seen["turn"] or 0))
            if later >= (1 if seen["active"] == ctx.view.me.name else 2):
                seen["expired"] = True
                continue
            out[o.name] = f"{RING}: protection from everything until {o.name}'s next turn"
    return out


def mv_of(ctx: Context, name: str) -> int:
    return int((ctx.catalogue.get(name) or {}).get("mana_value") or 0)


def _in_library(ctx: Context, name: str) -> bool:
    """``name`` is in our library as far as we can tell (deck cards seen in no other zone), and a search of ours finds it."""
    try:
        from ..competitive.specialists import cedh
        st = cedh(ctx)
    except Exception:  # noqa: BLE001 - no deck state (replays without a decklist): assume not
        return False
    return bool(st) and name in st.zones.library_assumed and not searching.stopped(ctx.view)[0]


# ---- the simulation -------------------------------------------------------------------------------------------------

def _pay(m: Model, st: Sim, colours: str, generic: int, keep: set[str]) -> tuple[list[str], list[str]] | None:
    """Pay ``colours`` (one each) and ``generic`` from the pool, else from untapped one-mana sources (painless
    first; painful ones only above the life floor), by the shared payer (csi/resources.py, M1: exact pip matching,
    so a two-colour land is never spent on a pip another source could pay). Generic mana spends colourless, then
    colours not in ``keep``, largest first; with Selvala out green goes last (her next activation costs {G}).
    Mutates ``st`` only when the payment closes. Returns (pool words, tap entries)."""
    from . import resources
    last = "G" if any(s.kind == "selvala" for s in m.sources) else ""
    srcs = []
    for s in m.sources:
        if s.kind != "one" or s.pid in st.tapped or not s.usable:
            continue
        by: dict[str, set] = {}
        for c, e in s.entries.items():
            by.setdefault(e, set()).add(c)
        for k, (e, cols) in enumerate(sorted(by.items(), key=lambda x: x[0])):
            srcs.append(resources.Source(id=s.pid, name=s.name, entry=e, units=(frozenset(cols),), group=s.pid,
                                         life=1 if s.pain else 0, sac=s.sac, prompt=e in s.prompts, index=k))

    def order(pool: Counter, _kc: set) -> list[str]:
        return ["C"] + sorted((c for c in COLOURS if c not in keep and c not in last), key=lambda c: -pool[c]) + \
            sorted((c for c in COLOURS if c in keep and c not in last), key=lambda c: -pool[c]) + list(last)

    life = st.life if st.life != 99 else m.life
    cost = resources.Cost(tuple(frozenset(c) for c in colours), generic)
    p = resources.pay(cost, srcs, st.pool, life=life, floor=m.floor, generic_order=order)
    if p is None:
        return None
    taps = [Tap.of(src.entry, (col or sorted(src.units[0])[0]) if src.prompt else "") for src, col in p.taps]
    st.pool, st.tapped, st.life = +Counter(p.left), set(st.tapped) | set(p.used), life - p.life
    return p.words, taps


def _auto_pay(st: Sim, generic: int) -> bool:
    """The engine's own payment of a generic cost from the pool after a tap: colourless, then black, blue, green,
    red, white (XMage ManaType order; training round 1 c617 rows 932-943 and 7e00 rows 554-599: Bloom Tender's
    black and blue went to Emiel's {3}, red and white stayed)."""
    for _ in range(generic):
        c = next((c for c in "CBUGRW" if st.pool[c] > 0), None)
        if c is None:
            return False
        st.pool[c] -= 1
    st.pool = +st.pool
    return True


def _can_pay(m: Model, st: Sim, colours: str, generic: int) -> bool:
    probe = Sim(Counter(st.pool), set(st.tapped), st.doom, life=st.life)
    return _pay(m, probe, colours, generic, set()) is not None


def _keep(st: Sim, m: Model | None = None) -> set[str]:
    keep = set(COLOURS) if st.doom == "absent" else {"B", "R"}
    if m is not None and any(s.kind == "selvala" for s in m.sources):
        keep.add("G")               # Selvala's next activation costs {G}
    return keep


def _yield(s: Source) -> int:
    """Mana a repeatable source nets a tap: its amount less its own activation cost (Selvala: X - 1)."""
    return s.amount - len(s.cost)


def _rep_ready(m: Model, st: Sim, s: Source) -> bool:
    """An untapped, usable repeatable source whose activation cost (Selvala's {G}) is payable now."""
    return (s.kind != "one" and s.usable and s.pid not in st.tapped
            and (not s.cost or _can_pay(m, st, s.cost, 0)))


def _blink_mana(m: Model, st: Sim) -> int:
    """Mana available for the next blink: the pool plus untapped repeatable sources (net of their own cost)."""
    return sum(st.pool.values()) + sum(_yield(s) for s in m.sources if _rep_ready(m, st, s))


def _spare_mana(m: Model, st: Sim) -> int:
    """``_blink_mana`` plus the untapped usable one-mana sources (what ``_pay`` can tap for a blink's {3})."""
    ones = sum(1 for s in m.sources if s.kind == "one" and s.usable and s.pid not in st.tapped
               and not (s.pain and (st.life if st.life != 99 else m.life) - 1 <= m.floor))
    return _blink_mana(m, st) + ones


def _missing(m: Model, st: Sim, colours: str) -> list[str]:
    """The colours of ``colours`` that neither the pool nor an untapped one-mana source can pay (one source one
    colour, narrow sources first)."""
    pool = Counter(st.pool)
    used: set[str] = set()
    out = []
    life = st.life if st.life != 99 else m.life
    ones = sorted((s for s in m.sources if s.kind == "one" and s.usable and s.pid not in st.tapped
                   and not (s.pain and life - 1 <= m.floor)), key=lambda s: (len(s.colours), s.pain))
    for col in colours:
        if pool[col] > 0:
            pool[col] -= 1
            continue
        s = next((s for s in ones if s.pid not in used and col in s.colours), None)
        if s is None:
            out.append(col)
        else:
            used.add(s.pid)
    return out


def _survives(src: Source) -> set[str]:
    """Colours of a repeatable source's tap left in the pool once the blink it pays for takes {3} (engine order).
    Selvala: every colour (the split is ours, ``selvala_amounts``)."""
    if src.kind == "selvala":
        return set(COLOURS) if src.amount > BLINK else set()
    probe = Sim(Counter({c: (src.amount if src.kind == "cradle" else 1) for c in src.colours}), set(), "")
    return set(probe.pool) if _auto_pay(probe, BLINK) else set()


def _refills(m: Model, st: Sim, rep: Source | None) -> bool:
    """After the ping the pool can pay the next blink, and then still the repeatable source's own activation cost
    (Selvala's {G}), so the blink that untaps it is not the last."""
    if _blink_mana(m, st) < BLINK:
        return False
    if rep is None or not rep.cost:
        return True
    probe = Sim(Counter(st.pool), set(st.tapped), st.doom, life=st.life)
    return _pay(m, probe, "", BLINK, _keep(st, m)) is not None and _can_pay(m, probe, rep.cost, 0)


def _untap_target(m: Model, st: Sim) -> Source | str | None:
    """What Derevi untaps after this blink: Mount Doom when the ping is then payable and the loop can go on; a
    source of a colour the outlet lacks when the pool can still pay for the rest of the cycle; otherwise the
    repeatable source with the largest yield (it is tapped again by the next blink's payment)."""
    rep_ready = [s for s in m.sources if s.kind != "one" and s.pid in st.tapped and s.usable and _yield(s) > BLINK]
    best_rep = max(rep_ready, key=lambda s: (_yield(s), s.kind == "bloom")) if rep_ready else None
    if st.doom == "tapped" and _can_pay(m, st, "BR", 1):
        probe = Sim(Counter(st.pool), set(st.tapped), "ready", life=st.life)
        _pay(m, probe, "BR", 1, set())
        if _refills(m, probe, best_rep) or best_rep is None or st.dealt + 1 >= m.need:
            return DOOM
    if _blink_mana(m, st) < BLINK and best_rep is not None:
        # a colour untap now would leave no mana for the next blink: refill first
        return best_rep
    need = "WUBRG" if st.doom == "absent" else "BR"
    missing = _missing(m, st, need)

    def colour_source(col: str) -> Source | None:
        rep = [s for s in m.sources if s.kind != "one" and s.pid in st.tapped and col in _survives(s) and s.usable]
        if rep:
            return max(rep, key=lambda s: _yield(s))
        return next((s for s in m.sources if s.kind == "one" and s.pid in st.tapped and col in s.colours
                     and s.usable and not s.pain and not s.sac), None)

    # mana the pool and the untapped repeatable sources must still hold to finish the cycle: a blink per missing colour, then (Doom tapped) the blink
    # that untaps Doom, and the ping's generic {1}
    reserve = BLINK * len(missing) + (BLINK + 1 if st.doom == "tapped" else 1 if st.doom == "ready" else 0)
    if missing and (_blink_mana(m, st) >= reserve or best_rep is None):
        src = colour_source(missing[0])
        if src is not None:
            return src
    if best_rep is not None:
        return best_rep
    for col in missing:
        src = colour_source(col)
        if src is not None:
            return src
    return None


def _ping_pay(m: Model, st: Sim) -> tuple[tuple[list[str], list[str]] | None, Sim]:
    """Mount Doom's {1}{B}{R} from the pool and one-mana sources, else with an untapped repeatable source tapped by
    the ping's automatic payment (c617 rows 499-502 and 607: Bloom Tender paid {B}{R}, the rest floated)."""
    probe = Sim(Counter(st.pool), set(st.tapped), st.doom, life=st.life)
    p = _pay(m, probe, "BR", 1, set())
    if p is None:
        for src in sorted((s for s in m.sources if s.kind in ("cradle", "bloom") and s.usable
                           and s.pid not in st.tapped and {"B", "R"} & s.colours), key=lambda s: -s.amount):
            probe = Sim(Counter(st.pool), set(st.tapped) | {src.pid}, st.doom, life=st.life)
            probe.pool.update({c: (src.amount if src.kind == "cradle" else 1) for c in src.colours})
            p = _pay(m, probe, "BR", 1, set())
            if p is not None:
                break
    return p, probe


def selvala_need(m: Model, st: Sim) -> list[str]:
    """The colours Selvala's split makes first, in order (state after her {G} is paid): a {G} for her next
    activation when nothing else can pay it, then the outlet's colours the pool and the one-mana sources lack."""
    need = [] if _can_pay(m, st, "G", 0) else ["G"]
    return need + _missing(m, st, "WUBRG" if st.doom == "absent" else "BR")


def selvala_amounts(total: int, need: list[str], eat: int = BLINK, eaten: bool = False) -> Counter:
    """Selvala's colour split for ``total`` mana: ``need`` first, the rest spread over B, R and G (a ping's {B}{R},
    her own {G}), plus ``eat`` more black for the blink's {3}, which the engine pays from the new mana in its order
    (colourless, black, blue, green, red, white). ``eaten``: return what is left once the {3} is paid."""
    left = max(total - eat, 0)
    out: Counter = Counter()
    for c in need:
        if left <= 0:
            break
        out[c] += 1
        left -= 1
    i = 0
    while left > 0:
        out["BRG"[i % 3]] += 1
        left -= 1
        i += 1
    if not eaten:
        out["B"] += min(eat, total)
    return +out


STALL = 6                           # cushion blinks without growth before the cushion stops


def cushion_target(m: Model) -> dict[str, int]:
    """Joe's mana cushion (csi/cushion.py) for this loop: 50 of each colour the repeatable sources leave in the pool
    once a blink has taken its {3} (Gaea's Cradle: green; Bloom Tender: the colours past the engine's order C, B, U,
    G, R, W; Selvala: black, red and green, the colours her split spreads). Empty without a net-positive source."""
    from . import cushion
    cols: set[str] = set()
    for s in m.sources:
        if s.kind == "one" or not s.usable or _yield(s) <= BLINK:
            continue
        cols |= set("BRG") if s.kind == "selvala" else _survives(s)
    return cushion.target(cols) if cols else {}


def _cushion_step(m: Model, st: Sim) -> bool:
    """Whether the next blink builds the cushion (before the first ping): the pool lacks it and another blink fits
    the interactions left with the kill's own decisions kept. Records why it stops."""
    from . import cushion
    if not m.cushion or st.cushion_stop:
        return False
    kill = st.kill if st.kill is not None else \
        (m.need - st.dealt) * (COST["ping"] + COST["blink"]) + (COST["fetch"] if st.doom == "absent" else 0)
    go, why = cushion.keep_building(st.pool, m.cushion, st.budget, COST["blink"], kill)
    if go and not any(_rep_ready(m, st, s) for s in m.sources):
        go, why = False, "no repeatable source ready to tap for the cushion"
    got = sum(min(st.pool[c], n) for c, n in m.cushion.items())
    if got > st.cushion_best:
        st.cushion_best, st.cushion_since = got, 0
    else:
        st.cushion_since += 1
    if go and st.cushion_since > STALL:
        # a colour the loop as it runs does not make (Selvala's {G} eats her green; Bloom Tender's white with
        # Selvala the larger source): the cushion is what the loop makes
        lacking = cushion.short(st.pool, m.cushion)
        lack = ", ".join(f"{c} {n}" for c, n in lacking.items())
        go, why = False, f"the loop makes no more of the rest (short: {lack})"
        st.cushion_dead = sorted(lacking)
    if not go:
        st.cushion_stop, st.cushion_at = why, dict(st.pool)
    return go


def simulate(m: Model, max_steps: int = 600) -> Plan:
    if m.still:
        return Plan(False, 0, m.need, 0, [], "the abilities of creatures are switched off")
    kill = None
    if m.cushion:
        # the kill's own cost first: the same board without the cushion, so the cushion keeps every interaction the
        # kill needs (c617 row 456 at 300 left: a per-ping estimate let the cushion eat three of twelve pings)
        from dataclasses import replace as dc_replace
        base = simulate(dc_replace(m, cushion={}, sources=list(m.sources)), max_steps)
        if base.win:
            kill = sum(COST[s[0]] for s in base.steps)
    st = Sim(Counter(m.pool), {s.pid for s in m.sources if s.tapped}, m.doom, budget=m.budget, life=m.life,
             kill=kill)
    blinks = 0

    def done(win: bool, reason: str, no_outlet: bool = False) -> Plan:
        if m.protected and "not counted" not in reason:
            reason += "; " + "; ".join(f"{n} not counted ({why})" for n, why in m.protected.items())
        cush = {}
        if m.cushion:
            from . import cushion
            at = st.cushion_at if st.cushion_stop else dict(st.pool)
            cush = {"target": dict(m.cushion), "reached": cushion.reached(at, m.cushion),
                    "stop": st.cushion_stop or "not stopped", "dead": list(st.cushion_dead)}
        return Plan(win, st.dealt, m.need, blinks, st.steps, reason, no_outlet, cush)

    shield = "; ".join(f"{n} not counted ({why})" for n, why in m.protected.items())
    if m.need <= 0:
        if m.protected:
            return done(False, f"no opponent our damage can reach this turn: {shield}", no_outlet=True)
        return done(True, "no living opponent")
    if m.doom_hidden:
        return done(False, "no outlet: the bridge hides Mount Doom's ping for the rest of the turn (an earlier "
                           "payment failed)", no_outlet=True)
    if m.doom == "absent" and not m.can_fetch:
        why = ("the bridge hides Sisay's search for the rest of the turn (an earlier payment failed)" if m.hidden
               else f"Mount Doom is not in the library (it is in our {m.doom_gone})" if m.doom_gone
               else "Sisay is not on the battlefield or her power does not reach Mount Doom")
        return done(False, f"no outlet: Mount Doom is not on the battlefield and {why}", no_outlet=True)
    if (not any(s.kind != "one" and s.usable and _yield(s) > BLINK and (not s.cost or _can_pay(m, st, s.cost, 0))
                for s in m.sources) and m.can_fetch
            and m.cradle_in_library and m.creatures > BLINK and not any(s.kind == "cradle" for s in m.sources)
            and st.budget >= COST["fetch"]):
        # no net-positive source: Sisay finds Gaea's Cradle first (legendary land, mana value 0; it enters
        # untapped and taps for one green per creature). Training round 2: g03-613d, g06-a8d6, g04-b747
        p = _pay(m, st, "WUBRG", 0, set())
        if p is not None:
            m.sources.append(Source("cradle?", CRADLE, "cradle", m.creatures, frozenset("G"), {}, "", False, True))
            st.budget -= COST["fetch"]
            st.steps.append(("fetch", p[0], p[1], CRADLE))
    if not any(s.kind != "one" and s.usable and _yield(s) > BLINK for s in m.sources):
        reps = ", ".join(f"{s.name} {_yield(s)}" for s in m.sources if s.kind != "one") or "none"
        return done(False, f"no net-positive source for the blink loop (needs more than {BLINK} a tap; {reps})")
    best, since = (-1, -1, -1), 0
    for _ in range(max_steps):
        if st.dealt >= m.need:
            if m.protected:
                return done(True, f"every opponent our damage can reach is dead; {shield}")
            return done(True, "every living opponent is dead")
        progress = (st.dealt, st.doom != "absent", min(sum(st.pool.values()), 60),
                    sum(min(st.pool[c], n) for c, n in m.cushion.items()))
        if progress > best:
            best, since = progress, 0
        else:
            since += 1
            if since > 40:
                return done(False, "no progress in 40 simulated steps")
        if st.budget < min(COST.values()):
            return done(False, f"interaction budget: {st.dealt} of {m.need} pings fit this turn")
        if st.doom == "absent":
            probe = Sim(Counter(st.pool), set(st.tapped), st.doom, life=st.life)
            p = _pay(m, probe, "WUBRG", 0, set())
            # not when the fetch leaves no mana for the next blink while blinking first would (I-037, line bench run
            # sisloop3 row 33: WUBRG floating, Selvala tapped; the fetch emptied the pool and the loop never started)
            # the untapped one-mana sources count too (scenario hg2-g3-emiel-selvala, run hg2s3-g3b row 6: Selvala
            # tapped, the pool empty, five lands and creatures untapped; the fetch took all five and the first blink,
            # which would have untapped Selvala through Derevi, was never paid)
            if p is not None and st.budget >= COST["fetch"] and (_spare_mana(m, probe) >= BLINK
                                                                 or _spare_mana(m, st) < BLINK):
                _pay(m, st, "WUBRG", 0, set())
                st.doom, st.budget = "ready", st.budget - COST["fetch"]
                st.steps.append(("fetch", p[0], p[1], DOOM))
                continue
        building = st.doom != "absent" and st.dealt == 0 and _cushion_step(m, st)
        if st.doom == "ready" and st.budget >= COST["ping"] and not building:
            p, probe = _ping_pay(m, st)
            if p is not None and (st.dealt + 1 >= m.need or _blink_mana(m, probe) >= BLINK
                                  or _blink_mana(m, st) < BLINK):
                st.pool, st.tapped, st.life = probe.pool, probe.tapped, probe.life
                st.doom, st.dealt, st.budget = "tapped", st.dealt + 1, st.budget - COST["ping"]
                st.steps.append(("ping", p[0], p[1]))
                continue
        if st.budget < COST["blink"]:
            return done(False, f"interaction budget: {st.dealt} of {m.need} pings fit this turn")
        reps = [s for s in m.sources if _rep_ready(m, st, s)]
        pay = target = None
        split: list[str] | None = None
        if reps and not building and sum(n for c, n in st.pool.items() if c not in _keep(st, m)) >= BLINK:
            # enough spare mana floating: pay from the pool (keeping the outlet's colours) when this blink's untap
            # goes to Mount Doom or a colour source, so the untapped repeatable source can pay the ping instead
            probe = Sim(Counter(st.pool), set(st.tapped), st.doom, st.dealt, life=st.life)
            words = _pay(m, probe, "", BLINK, _keep(st, m))
            t = _untap_target(m, probe) if words is not None else None
            if t == DOOM or isinstance(t, Source) and t.kind == "one":
                st.pool, st.tapped, st.life, pay, target = probe.pool, probe.tapped, probe.life, words, t
        if pay is not None:
            pass
        elif reps:
            # the blink is paid by tapping the repeatable source (a mana_plan entry: the bridge lists neither Gaea's
            # Cradle nor Bloom Tender at priority); the engine then pays {3} from the pool in its own order
            src = max(reps, key=lambda s: _yield(s))
            if src.kind == "selvala":
                # her tap inside Emiel's payment: the plan is her entry, then her {G}; the engine asks the colour
                # split (answered by selvala_amounts) and pays the {3} from the new mana
                if src.amount < BLINK:
                    return done(False, f"{src.name} makes {src.amount}, less than the blink's {BLINK}")
                cost = _pay(m, st, src.cost, 0, set())
                if cost is None:
                    return done(False, f"no {{{src.cost}}} for {src.name}'s activation")
                st.tapped.add(src.pid)
                split = selvala_need(m, st)
                st.pool.update(selvala_amounts(src.amount, split, BLINK, eaten=True))
                pay = ([], [src.entry] + list(cost[0]) + list(cost[1]))
            else:
                st.tapped.add(src.pid)
                st.pool.update({c: (src.amount if src.kind == "cradle" else 1) for c in src.colours})
                if not _auto_pay(st, BLINK):
                    return done(False, f"{src.name} makes {src.amount}, less than the blink's {BLINK}")
                pay = ([], [src.entry])
            if building:
                target = src          # the cushion: Derevi untaps the source this blink tapped
        else:
            pay = _pay(m, st, "", BLINK, _keep(st, m))
            if pay is None:
                return done(False, f"no mana for the next blink (pool {sum(st.pool.values())})")
        target = target or _untap_target(m, st)
        if target is None:
            return done(False, "no tapped permanent worth untapping: the loop does not net mana here")
        if target == DOOM:
            st.doom = "ready"
            name, pid = DOOM, m.doom_pid
        else:
            st.tapped.discard(target.pid)
            name, pid = target.name, target.pid
        blinks += 1
        st.budget -= COST["blink"]
        st.steps.append(("blink", pay[0], pay[1], name, pid, split))
    return done(False, f"step cap {max_steps}")


# ---- the executor ---------------------------------------------------------------------------------------------------

def _budget_left(ctx: Context) -> tuple[int, dict[str, Any]]:
    """Interactions left this turn under the bridge's cap (the stack coordinator's one counter) and this executor's
    turn memory."""
    from . import coordinator
    mem = ctx.memory.__dict__.setdefault(MEM, {})
    key = [ctx.view.turn, str(ctx.req.active_player or "")]
    if mem.get("key") != key:
        mem.clear()
        mem.update(key=key, active=False, reason="", steps=0)
    return coordinator.budget_left(ctx), mem


def _choice(ctx: Context, name: str) -> dict[str, Any] | None:
    return next((c for c in ctx.choices if str(c.get("name") or "") == name and c.get("action") == "activate"), None)


def _ours(ctx: Context, mem: dict[str, Any]) -> bool:
    """The last action taken was this module's latest step (its intent is the stored one): payment and target
    answers are kept for our own activations, never another spell that won the priority decision instead."""
    from ..competitive.combo import current_intent
    it = current_intent(ctx) or {}
    return it.get("by") == MEM and it.get("step") == mem.get("steps")


def _intent(mem: dict[str, Any], *a: Any, **k: Any) -> dict[str, Any]:
    from ..competitive.combo import intent
    return dict(intent(*a, **k), by=MEM, step=mem.get("steps"))


def _answer_split(spec: Any, ctx: Context, mem: dict[str, Any]) -> list[Recommendation]:
    """Selvala's colour split for our own blink (GAME_GET_MULTI_AMOUNT "Distribute mana among colors", items W, U,
    B, R, G, total X): the plan's colours first, from the engine's own total."""
    need = list(mem.pop("split") or [])
    mem["split"] = None
    legal = ctx.req.legal
    items = list(legal.items or [])
    total = int(legal.total_min or legal.total_max or 0)
    want = selvala_amounts(total, need, BLINK)
    amounts = [int(want.get(str(it.get("description") or "").strip().upper(), 0)) for it in items]
    if not items or sum(amounts) != total:
        return []
    split = " ".join(f"{n}{str(it.get('description'))}" for n, it in zip(amounts, items) if n)
    return [spec.rec({"amounts": amounts}, 450.0, f"sisay convert: Selvala's {total} as {split} (first "
                     f"{''.join(need) or 'nothing'}; {BLINK} black for the blink)", csi_level=3)]


def evaluate(spec: Any, ctx: Context) -> list[Recommendation]:
    """Entry point from CsiSpecialist (decks without the card model): priority steps, the loop's prompts and its
    stack passes while a conversion is running."""
    view = ctx.view
    if not view.my_turn:
        if any(q.name == RING for o in view.opponents for q in o.battlefield):
            protected_opponents(ctx)   # The One Ring's protection ends on its controller's turn: seen when we are asked
        return []
    left, mem = _budget_left(ctx)  # counted from our first decision of the turn, before the engine is assembled
    from . import sisay_loops      # I-037: untap loops (Ioreth, Marvin, Tyvar, Emiel) that build the loop board now
    own = sisay_loops.evaluate(spec, ctx, left)
    if own is not None:
        return own
    names = {p.name for p in view.me.battlefield}
    if not {DEREVI, EMIEL} <= names:
        return []
    msg = (ctx.req.message or "").lower()
    if ctx.kind == "multi_amount" and SPLIT_PROMPT in msg and mem.get("split") is not None and _ours(ctx, mem):
        return _answer_split(spec, ctx, mem)
    if ctx.kind == "choose_choice" and mem.get("colours") and ("color of mana" in msg or "mana color" in msg or msg == "choose color") \
            and _ours(ctx, mem):
        # an any-colour source tapped by our mana plan: answer the colour the plan tapped it for. Training round 2
        # (g01-a8f1 rows 327-330, g03-7d53 rows 323-325): the generic payer answered by what the cost "still
        # needs", chose colours already paid from the pool, and Sisay's search failed and was hidden
        want = mem["colours"].pop(0)
        word = {v: k for k, v in COLOUR_WORDS.items()}[want]
        c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == word), None)
        if c is not None:
            return [spec.rec({"choice": choice_key(c)}, 450.0, f"sisay convert: the plan taps this for {want}",
                             csi_level=3)]
        return []
    if ctx.kind == "choose_choice" and mem.get("ping_colours") and ("color of mana" in msg or "mana color" in msg) \
            and _ours(ctx, mem):
        # an any-colour source the ping's automatic payment tapped: the pip it is for, black or red
        from ..competitive.combo import pool
        fl = pool(ctx)
        words = {v: k for k, v in COLOUR_WORDS.items()}
        offered = {str(c.get("description") or c.get("name") or "").lower(): c for c in ctx.choices}
        want = [k for k in mem["ping_colours"] if words[k] in offered]
        want.sort(key=lambda k: fl.get(k, 0) > 0)
        if want:
            mem["ping_colours"].remove(want[0])
            return [spec.rec({"choice": choice_key(offered[words[want[0]]])}, 450.0,
                             f"sisay convert: the ping's payment taps this for {want[0]}", csi_level=3)]
        return []
    if ctx.kind == "target" and mem.get("untap_pid") and msg.startswith("select a permanent") and _ours(ctx, mem):
        # Derevi's trigger: the planned permanent by id. The step intent matches by name, and in g03-7d53 (rows
        # 361-388) it picked the opponent's Enduring Vitality instead of ours, so the loop gained nothing
        pid = mem["untap_pid"]
        c = next((c for c in ctx.choices if str(c.get("id") or "") == pid), None)
        if c is not None:
            mem["untap_pid"] = ""
            return [spec.rec({"choice": choice_key(c)}, 450.0, f"sisay convert: untap our {c.get('name')}",
                             csi_level=3)]
        return []
    if ctx.kind == "ask" and "pay {g/w}" in msg and "+1/+1 counter" in msg:
        # Emiel's "you may pay {G/W}" for a counter, on the loop board, outside a running conversion too: the mana is
        # the loop's (scenario hg2-g3-emiel-selvala, run hg2s3-g3a rows 5-7: answered yes with Derevi and Loki's
        # Scepter, the loop's first blink was then unaffordable and the turn passed)
        return [spec.rec({"choice": "no"}, 450.0, "sisay convert: Emiel's counter declined on the loop board: the "
                         "mana is the loop's", csi_level=3)]
    if ctx.kind == "ask" and (mem.get("active") or mem.get("steps")):
        for frag, ans in TRIGGER_ANSWERS.items():
            if frag in msg:
                # the loop's own prompts: answered here so the repeated-question cap (cedh_ask, ask_repeat_cap)
                # never declines Derevi's untap while the conversion makes measured progress
                return [spec.rec({"choice": ans}, 450.0, f"sisay convert: '{frag}' -> {ans}", csi_level=3)]
        return []
    if ctx.kind != "priority":
        return []
    mem["colours"] = []                             # a new priority step: earlier payment answers are spent
    mem["ping_colours"] = []
    mem["split"] = None
    if not view.is_main_phase:
        return []
    if view.stack:
        top = view.stack[-1] if isinstance(view.stack, list) else None
        src = str((top or {}).get("source_card") or (top or {}).get("name") or "") if isinstance(top, dict) else ""
        mine = isinstance(top, dict) and str(top.get("owner") or "") == view.me.name
        if mem.get("active") and mine and src in (EMIEL, DEREVI, SELVALA) and msg.startswith("play"):
            # 29ce row 260: a Sisay search made under the loop's own triggers, without a mana plan, failed its
            # payment and the bridge hid the ability for the rest of the turn
            return [spec.rec({"choice": "no"}, 450.0, f"sisay convert: let {src}'s trigger resolve", csi_level=3)]
        if mem.get("active") and msg.startswith("play") and str(mem.get("plan") or "").startswith("kills") and all(
                isinstance(it, dict) and str(it.get("owner") or "") == view.me.name for it in view.stack):
            # a verified kill under way with only our own objects on the stack (Sisay's search for Mount Doom and
            # Forbidden Orchard's trigger): they resolve first. tr-r08 2c4f row 303 (and the replay's): the general
            # advisers cast Chord of Calling with the pool the kill had reserved, the search resolved, and the
            # executor abandoned with 1 floating
            return [spec.rec({"choice": "no"}, 450.0, f"sisay convert: the kill is under way, let our {src or 'stack'} "
                                                       f"resolve", csi_level=3)]
        return []
    mem["untap_pid"] = ""                           # empty stack: Derevi's trigger has resolved
    m = read_model(ctx, left)
    if not m.lives and not m.protected:
        return []
    plan = simulate(m)
    if not plan.win and "interaction budget" in plan.reason:
        # a kill the ordinary budget cannot hold: planned again with the verified-kill budget, taken only if it
        # then kills (csi/killbudget.py; tr-r08 2c4f row 136: 19 of 32 pings fit)
        from .killbudget import kill_extra
        extra = kill_extra(ctx)
        if extra:
            m2 = read_model(ctx, left + extra)
            plan2 = simulate(m2)
            if plan2.win:
                m, plan = m2, plan2
    first = plan.first
    useful = first is not None and (plan.win or plan.pings > 0 or first[0] == "fetch")
    if getattr(ctx, "csi_executor", False):
        # the shared executor (win_loops through coordinator.win_step) proves and plays the kill before this adviser is
        # asked. Only a kill it did not find is still played from here, and counted: a gap of the shared search
        if useful and plan.win:
            ctx.memory.unsupported["win_loops_missed:" + plan.summary()[:60]] += 1
        useful = useful and plan.win
    if useful:
        # progress across real steps: opponents' highest life, Mount Doom out, and the plan's remaining blinks.
        # g03-7d53 turns 8 and 10: 'kills every opponent' on every row while the remaining blinks stayed near 107
        # for 75 cycles (the untaps were landing on an opponent's permanent); a stalled plan is abandoned
        score = (-m.need, m.doom != "absent", -plan.blinks)
        prev = mem.get("prev")
        mem["prev"] = list(score)
        if mem.get("best") is None or tuple(score) > tuple(mem["best"]):
            mem["best"], mem["since"] = list(score), 0
        elif prev is not None and tuple(score) > tuple(prev) and mem.get("reanchors", 0) < 3 \
                and tuple(score[:2]) == tuple(mem["best"][:2]):
            # a re-plan raised the remaining blinks (scenario hg2-g3-emiel-selvala run hg2s3-g3c rows 990-1181: 37
            # estimated, then 61 once the pool was spent, then falling by one a blink to 47 when patience ran out
            # with 13 pings to go): measure progress from the new estimate, a few times a turn at most
            mem["best"], mem["since"], mem["reanchors"] = list(score), 0, mem.get("reanchors", 0) + 1
        else:
            mem["since"] = mem.get("since", 0) + 1
        if mem.get("since", 0) > int(ctx.p("sisay_convert_patience", 15)):
            mem["stalled"] = True
    if mem.get("stalled"):
        useful = False
        plan = Plan(False, plan.pings, plan.need, plan.blinks, plan.steps,
                    f"no progress: the plan's remaining blinks have not fallen in "
                    f"{int(ctx.p('sisay_convert_patience', 15))} steps", no_outlet=True)
    mem["plan"] = plan.summary()
    from . import modules
    _req = modules.ping_outlet(m.lives, m.protected, m.doom, m.can_fetch)
    modules.note(ctx, modules.sisay_offer(m, plan), _req, "kill" if plan.win else plan.reason)
    if plan.win:
        from .metrics import win_found
        win_found("sisay_convert")                         # M0 counter (metrics.py)
    feats = {"csi_level": 3, "sisay_convert": plan.summary()}
    if plan.cushion:
        from . import cushion
        c = plan.cushion
        cushion.note(ctx, "sisay", c["target"], c["reached"], c["stop"], budget=m.budget)
        if c.get("dead"):
            ctx.memory.__dict__["sisay_cushion_dead"] = {"turn": ctx.view.turn, "colours": list(c["dead"])}
    if useful:
        from . import cushion as _cushion
        _cushion.loop_running(ctx, "sisay", {"B": 1, "R": 1, "C": 1})   # opposing taxes from the pool (c145)
    if not useful:
        coordinator.end_loop(ctx, "sisay_convert", mem, plan.reason)
        mem["reason"] = plan.reason
        out = [spec.rec({"choice": "no"}, 0.01, f"sisay convert abandoned: {plan.summary()}",
                        sisay_convert=plan.summary())]
        if not any(str(c.get("name") or "") == SISAY and any(
                str(a).lower().startswith("cast ") for a in c.get("playable_abilities") or []) for c in ctx.choices):
            # the conversion does not close: the reference engine's blinks only float mana that empties at the end
            # of the phase and spend the turn's interactions (29ce: 44 blinks, 114 green, no Mount Doom). Every
            # abandonment vetoes them, not only 'no outlet' (training round 4 gf g01-b5cf: 'no progress' and 'pool 0'
            # abandons left the reference to blink Derevi 454 times; g01-b074 rows 209-803 likewise)
            em = _choice(ctx, EMIEL)
            if em is not None:
                k = choice_key(em)
                acts = [{"choice": k}] + [{"choice": k, "mana_plan": s.entry} for s in m.sources if s.kind != "one"]
                out += [spec.rec(a, -100.0, f"sisay convert: {plan.reason}", csi_level=4) for a in acts]
        return out
    kind = first[0]
    mem["active"] = True
    mem["steps"] = mem.get("steps", 0) + 1
    mem["step_kind"] = kind
    # the colours the plan taps any-colour sources for, the ping's included: its auto payment asks 'Pick a mana
    # color' for an any-colour source (tr-r07 bf9e Sisay1 row 368: the general [mana] handler answered white for
    # Mox Amber, the ping's {R} failed and the bridge hid Mount Doom for the turn)
    mem["colours"] = [t.colour for t in first[2] if getattr(t, "colour", "")]
    if kind == "ping":
        mem["ping_colours"] = ["B", "R"]
    mem["untap_pid"] = ""
    if kind == "fetch":
        c = _choice(ctx, SISAY)
        if c is None:
            coordinator.end_loop(ctx, "sisay_convert", mem, "Sisay's search is not offered")
            return []
        plan_str = ",".join(list(first[1]) + list(first[2]))
        return [spec.rec({"choice": choice_key(c), "mana_plan": plan_str}, SCORE,
                         f"sisay convert: Sisay finds {first[3]} ({plan.summary()})",
                         combo_intent=_intent(mem, SISAY, "search your library", targets=[first[3]]), **feats)]
    if kind == "ping":
        c = _choice(ctx, DOOM)
        if c is None:
            coordinator.end_loop(ctx, "sisay_convert", mem, "Mount Doom's ping is not offered")
            return []
        # no mana_plan: with one the bridge answers Mount Doom's 'choose ability' prompt with its first ability
        # (sisay.py, gate run g4); the intent picks the damage ability
        return [spec.rec({"choice": choice_key(c)}, SCORE,
                         f"sisay convert: Mount Doom ping {plan.pings and 1}/{plan.need} ({plan.summary()})",
                         combo_intent=_intent(mem, DOOM, "damage to each opponent"), **feats)]
    c = _choice(ctx, EMIEL)
    if c is None:
        coordinator.end_loop(ctx, "sisay_convert", mem, "Emiel's blink is not offered")
        return []
    words, taps, target = first[1], first[2], first[3]
    mem["untap_pid"] = first[4]
    mem["split"] = first[5] if len(first) > 5 else None
    action = {"choice": choice_key(c), "mana_plan": ",".join(list(words) + list(taps))}
    return [spec.rec(action, SCORE, f"sisay convert: blink Derevi, untap {target} ({plan.summary()})",
                     combo_intent=_intent(mem, EMIEL, "exile another target creature", targets=[DEREVI, target],
                                         answers=TRIGGER_ANSWERS), **feats)]
