"""Turbo mana and draw for the card model (model.py): a commander that costs nothing, what its body pays for, rituals and
the cards that turn a turn's mana into a hand.

The card model was written for Blue Farm and Kinnan. What it lacks for a deck built on speed is here, as shared pieces:

* **bodies**: the creatures in play by name. One pays a sacrifice (Culling the Weak, Infernal Plunge, Diabolic Intent,
  Phyrexian Tower) once; a creature tapped for Springleaf Drum can still be sacrificed, one sacrificed taps for nothing.
  A commander goes back to the command zone and costs {2} more; Mox Amber makes the colours of the legends still there.
* **mana**: Mox Amber, Springleaf Drum, Phyrexian Tower's {B}{B}, Jeska's Will, Strike It Rich, Birgi, Dramatic Reversal
  (rocks that do not untap by themselves included), Snap on a creature of ours.
* **a second use of the graveyard**: Flashback, Will of the Jeskai.
* **Lion's Eye Diamond in response** to our own tutor: the hand is discarded, the tutor resolves, three mana stay.

All of it applies to a state with ``AState.kit`` set (state.build_state sets it for the decks in KITS). The gate is there so
that the answers of the decks measured before it do not move; nothing below reads a deck's name, and a comparison may open it
for another list. ``CARDS`` holds what each card does; colours, costs and types come from the catalogue."""
from __future__ import annotations

import re
from dataclasses import replace as _dc
from types import SimpleNamespace
from functools import cached_property, lru_cache
from itertools import combinations
from typing import Any

from . import borrowed, capability as K, life, parts
from .decks import COLOURS_ALONE, ROGSI, new_deck_of
from .knowledge import Knowledge

KITS = (ROGSI,)
DRUM, TOWER, AMBER, MANTLE = "Springleaf Drum", "Phyrexian Tower", "Mox Amber", "Paradise Mantle"
TOWER_BODY = TOWER + " (creature)"          # its {B}{B} ability, as a source of its own in one payment
WISHCLAW, BIRGI = "Wishclaw Talisman", "Birgi, God of Storytelling"
KEPT_TAPPED = ("Mana Vault", "Grim Monolith")    # do not untap in our untap step; Dramatic Reversal untaps them
FROM_HAND = 10 ** 6


def _c(name: str, fx: str, summary: str, **params: Any) -> Knowledge:
    return Knowledge(name, "turbo", "card", fx, params, True, summary)


# what the model reads instead of knowledge() for a kit state
CARDS: dict[str, Knowledge] = {k.name: k for k in (
    _c(AMBER, "t_amber", "{0}: a colour among our legendary creatures"),
    _c(DRUM, "t_drum", "{1}: tap an untapped creature: any colour"),
    _c(MANTLE, "t_blank", "{0} equipment: an artifact and a spell; the creature taps for any colour from next turn"),
    _c("Jeska's Will", "t_jeska", "{R} for each card in an opponent's hand"),
    _c("Strike It Rich", "t_treasure", "a Treasure; flashback {2}{R}", flashback="{2}{R}"),
    _c("Dramatic Reversal", "t_reversal", "untap our nonland permanents"),
    _c("Snap", "t_snap", "a creature of ours back to hand, two lands untapped"),
    _c(BIRGI, "t_body", "{R} for each spell we cast"),
    _c("Ragavan, Nimble Pilferer", "t_body", "a legendary red body for {R}"),
    _c("Orcish Bowmasters", "t_body", "two bodies", bodies=2),
    _c("Hexing Squelcher", "t_body", "our spells can't be countered"),
    _c("Rograkh, Son of Rohgahh", "t_body", "a legendary body for {0}, red by its colour indicator", colours="R"),
    _c("Silas Renn, Seeker Adept", "t_body", "a legendary blue and black artifact body"),
    _c("Flashback", "t_regrow", "an instant or sorcery in our graveyard once more, for its cost"),
    _c("Will of the Jeskai", "t_jeskai", "the instants and sorceries in our graveyard once more; hand for five cards"),
    _c(WISHCLAW, "t_wish", "{1}: any card to hand"),
    # XMage asks for the life before it shows the five cards, so nothing is found on purpose; `prompt` puts the best on top
    _c("Lim-Dûl's Vault", "none", "the best of the top five on top"),
    _c("Gitaxian Probe", "draw", "a card for {U} or 2 life", draws=1),
)}


def _w(name: str, adviser: str, fx: str, summary: str, **params: Any) -> Knowledge:
    return Knowledge(name, adviser, "card", fx, params, True, summary)


# cards whose effect the model has already: knowledge.table() adds them
KNOWN = (
    _w("Infernal Plunge", "ritual", "ritual_culling", "{R}, sacrifice a creature: {R}{R}{R}", gives="RRR"),
    _w("Mystical Tutor", "tutor", "tutor", "an instant or sorcery on top", kind="top", speed="instant", restrict=("Instant", "Sorcery")),
    _w("Demonic Counsel", "tutor", "tutor", "any card to hand with delirium", kind="direct", speed="sorcery"),
    _w("Timetwister", "wheel", "wheel", "hands and graveyards shuffled away, draw seven", deals="shuffled"),
    _w("Windfall", "wheel", "wheel", "discard hands, draw the largest", deals="largest"),
    _w("Blood Crypt", "dual_land", "land", "{B} or {R}", colours="BR", types=("Swamp", "Mountain")),
    _w("Steam Vents", "dual_land", "land", "{U} or {R}", colours="UR", types=("Island", "Mountain")),
    # two lands of this list alone; without an entry no plan ever played them from the hand
    _w("Wooded Foothills", "fetch_land", "fetch", "fetch land (Mountain/Forest)", finds=("Mountain", "Forest")),
    _w("Phyrexian Tower", "utility_land", "land", "{C}, or {B}{B} for a creature", colours="C"),
)
# the fx here by the kind of the model's that the search orders alike
LIKE = {"t_amber": "rock", "t_drum": "rock", "t_blank": "rock", "t_jeska": "ritual", "t_treasure": "ritual", "t_reversal": "ritual",
        "t_snap": "ritual", "t_regrow": "tutor", "t_jeskai": "tutor", "t_wish": "tutor"}
FREE = (AMBER, "Lotus Petal", "Mox Opal", "Lion's Eye Diamond", MANTLE, "Rograkh, Son of Rohgahh")
# what a sacrifice gives up last: the body with the more to do this turn
GIVE_UP = {"Orcish Bowmasters": 0, "Orc Army Token": 0, "Simian Spirit Guide": 0, "Thassa's Oracle": 1, "Ragavan, Nimble Pilferer": 2,
           "Rograkh, Son of Rohgahh": 3, "Hexing Squelcher": 4, "Silas Renn, Seeker Adept": 5, "Valley Floodcaller": 6, BIRGI: 7}
SEARCH_DEPTH, SEARCH_NODES = 14, 3500       # free plays and rituals make a turn of many casts, each with few choices


PIP_LIFE = 2                 # a {U/P} or an untapped shockland is paid with life above this, in a plan
SPARE_LIFE = 6               # and a {U/P} outside a plan above this: Mana Vault takes 1 each turn


def kit_of(commanders) -> str:
    d = new_deck_of(commanders)
    return d if d in KITS else ""


# ---- the state ------------------------------------------------------------------------------------------------------
def _legend(name: str, cat: Any) -> bool:
    return "Legendary" in (((cat.get(name) if cat is not None else None) or {}).get("supertypes") or [])


def dearer(cost: str) -> str:
    """The commander's cost with one more tax of {2}."""
    m = re.match(r"\{(\d+)\}", cost)
    return "{%d}%s" % (int(m[1]) + 2, cost[m.end():]) if m else "{2}" + cost


def guarded(ctx: Any) -> str:
    """How this turn's win keeps a commander in play for the answer it frees ("" for no such win)."""
    turn, how = getattr(getattr(ctx, "memory", None), "__dict__", {}).get("csi_guard") or (None, "")
    return how if turn is not None and turn == ctx.view.turn and "Underworld Breach" not in {p.name for p in ctx.view.me.battlefield} else ""


_FLASH = re.compile(r"cast noncreature spells as though they had flash", re.I)


def closing(view: Any) -> bool:
    """Our own end step with noncreature spells at instant speed (Valley Floodcaller): the Underworld Breach loop runs here as well, but
    Thassa's Oracle cannot be cast, so that it ends with the opponents' libraries (tr-r18 gf-fresh-01 row 166)."""
    return bool(getattr(view, "my_turn", False)) and "END" in str(getattr(view, "step", "") or "").upper() and \
        any(_FLASH.search(str(r)) for p in view.me.battlefield for r in p.rules or (p.card or {}).get("rules") or ())


_EXILED = re.compile(r"\bwhenever you discard a card, exile that card from your graveyard\b", re.I)


def fill(s: Any, ctx: Any, commanders: list[str]) -> Any:
    """`s`, just built from the game, with what a kit state holds besides."""
    from .model import ANY, Src, _Same, replace
    me, cat = ctx.view.me, ctx.catalogue
    mem = getattr(ctx, "memory", None)
    times = mem.__dict__.get("csi_cmd_tax", {}) if mem is not None else {}
    away = set(s.hand) | s.graveyard | s.exile | s.battlefield | {str(i.get("name")) for i in ctx.view.stack or []}
    costs = {}
    for c in commanders:
        base = str(((cat.get(c) if cat is not None else None) or {}).get("mana_cost") or "{0}")
        for _ in range(times.get(c, 0)):
            base = dearer(base)
        costs[c] = base
    mine = (AMBER, DRUM, TOWER, *KEPT_TAPPED)
    # Paradise Mantle's "{T}: Add one mana of any color" is the equipped creature's, not its own
    sources = [x for x in s.sources if x.name not in (*mine[:3], MANTLE)]
    tapped = [x for x in s.tapped if x.name not in (*mine, MANTLE)]
    spent = []
    for p in me.battlefield:
        if p.name in mine[:3] and not (s.artifact_lock and p.name != TOWER):
            (tapped if p.tapped else sources).append(Src(p.name, "C" if p.name == TOWER else ANY, land=p.name == TOWER))
        elif p.name in KEPT_TAPPED and p.tapped:
            spent.append(Src(p.name, "C", 3, one_shot=True))
    if any(p.name == WISHCLAW for p in me.battlefield) and ctx.view.my_turn and all(p.tapped for p in me.battlefield if p.name == WISHCLAW):
        # used: it goes to an opponent once its search has resolved (tr-r16 ia-seen-05 rows 250 and 352: the card it was to find was
        # taken for a win that used it once more)
        s = replace(s, battlefield=s.battlefield - {WISHCLAW}, artifacts=max(0, s.artifacts - 1))
    # Necropotence's trigger waits on the stack: the card it names is as good as exiled, and no Underworld Breach casts it (Gamble's discard)
    gone = {str(t.get("name")) for i in ctx.view.stack or [] if _EXILED.search(str(i.get("ability_text") or "")) for t in i.get("targets") or [] if isinstance(t, dict)}
    if gone & s.graveyard:
        s = replace(s, graveyard=s.graveyard - gone, exile=s.exile | gone & s.graveyard)
    if s.flash == 1 and closing(ctx.view):
        s = replace(s, main=True, closing=True)
    bodies = [p for p in me.battlefield if p.is_creature]
    hands = [int(o.hand_size) for o in ctx.view.opponents if getattr(o, "alive", True)]
    s = replace(s, kit=kit_of(commanders), cards=_Same(cat), sources=tuple(sources), tapped=tuple(tapped), spent=tuple(spent),
                bodies=tuple(p.name for p in bodies), opp_hand=max(hands, default=0),
                command=tuple(sorted((c, k) for c, k in costs.items() if c not in away and c not in COLOURS_ALONE)),
                tax=tuple(sorted(costs.items())), regrown=_regrown(ctx, s), table=table_of(ctx), guard=guarded(ctx))
    return amber(s, cat)


# ---- now or later, against opponents who play -----------------------------------------------------------------------
ROUND = 0.9                  # what a win is worth for the turn it comes later, before what the opponents may do in it
SHARE = 0.4                  # the chance of a win later than next turn: more than one seat's share of four, for a hand that is close
SURER = 0.02                 # going now must be worth this much more. With idle opponents all this asks for about the same chance
#                              next turn as the race's own rule does (planner: a win that fails 78%, 0.30 against 0.33)
DEALT = 0.07                 # and Tainted Pact for Ad Nauseam this much: twice the error of its sixty dealt orders (bf_dig.MORE), for it gives up half the
#                              library and the card that wins beside Thassa's Oracle
OPEN = 0.15                  # the chance of an answer in an opponent's hand that each of their first two open mana adds


class Table:
    """What the opponents mean for a win that may fail, from what everyone sees; read when it is first asked for. Their clocks come
    from the interaction part (port.read_clock); without one they count as far from winning."""

    def __init__(self, ctx: Any):
        self.ctx, self._read = ctx, None

    @cached_property
    def necro_floor(self) -> int:
        return life.floor(self.ctx)

    def read(self) -> tuple[float, float, float]:
        """(the chance that one of them wins before our next turn; the power that comes at us in a round, each attacker as likely
        to go to any of its opponents; how much of its chance to resolve a spell of ours keeps when it waits a turn, all their
        mana up again)."""
        if self._read is None:
            alive = [o for o in self.ctx.view.opponents if getattr(o, "alive", True)]
            spec = self.ctx.memory.__dict__.get("csi_spec")
            stay = later = 1.0
            for c in spec.interact.read_clock(self.ctx) if spec is not None else ():
                stay *= 1.0 - 0.5 * 2.0 ** -max(0.0, c["turns"])               # as interact/clock.py measured it
            for o in alive:
                if o.hand_size > 0:
                    up, all_up = (sum(1 for p in o.battlefield if _makes_mana(p) and not (now and p.tapped)) for now in (True, False))
                    later *= (1.0 - OPEN * min(2, all_up)) / (1.0 - OPEN * min(2, up))
            power = sum(max(0, int(p.power or 0)) for o in alive for p in o.battlefield if p.is_creature)
            self._read = (1.0 - stay, power / max(1, len(alive)), later)
        return self._read

    def waits(self, life: int, risk: float, fail_next: float, hold: float, digs: bool, surer: float = SURER, left: float = 1.0, again: float = 1.0) -> bool:
        """Whether a win this turn that fails with ``risk`` is better held for the next turn's chance ``hold``. ``digs``: it pays our
        life (Ad Nauseam), and when it fails the opponents' attackers meet what is left. ``surer``: what going now must be worth more.
        ``left``: what the failure leaves of a later win (attempt.py); after our library and hand are spent there is none. ``again``: the
        same for next turn's win, which may be this very gamble, or be left alone too."""
        end, power, later = self.read()

        def lives(left: int) -> float:
            return ROUND * (1.0 - end) * (1.0 - min(1.0, power / max(1, left)) ** 2)

        def worth(p: float, life: int, share: float = SHARE) -> float:
            return lives(life) * (p + (1.0 - p) * share)

        def ahead(p: float, life: int, left: float = 1.0) -> float:
            """Next turn with its chance `p`, taken or left alone; it meets the same open mana whether this turn's was tried or not."""
            return max(worth(p * later, life, SHARE * left * again), worth(0.0, life, SHARE * left))
        return 1.0 - risk + risk * ahead(fail_next, min(life, LIFE_LEFT) if digs else life, left) < ahead(hold, life) + surer


def _makes_mana(p: Any) -> bool:
    return p.is_land or any("add {" in str(r).lower() or "add one mana" in str(r).lower() for r in p.rules or [])


def table_of(ctx: Any) -> Table | None:
    """None in a race, whose opponents do nothing."""
    p = getattr(ctx, "p", None)
    return None if p is None or p("csi_goldfish", 0) else Table(ctx)


def _regrown(ctx: Any, s: Any) -> frozenset:
    """Cards in our graveyard the engine offers with flashback now, by a spell that gave it to them: not at the cost printed on the card
    (tr-r18 gf-fresh-01 row 218: Strike It Rich's {2}{R} was counted as {R})."""
    out = set()
    for c in ctx.choices or [] if hasattr(ctx, "choices") else []:
        own = f"flashback {flashback_cost(str(c.get('name') or '')) or '-'}".lower()
        if c.get("name") in s.graveyard and any(str(t).lower().startswith("flashback") and str(t).lower() != own for t in c.get("playable_abilities") or []):
            out.add(str(c["name"]))
    return frozenset(out)


def key(s: Any) -> tuple:
    """What tells two kit states apart beside AState.key()."""
    return (s.command, s.bodies, s.tapped_bodies, s.regrown, s.spent, min(s.storm, 12), s.artifacts >= 3, s.guard, s.pact, s.closing)


def _colours(name: str, cat: Any) -> Any:
    k = CARDS.get(name)
    return (k.params.get("colours") if k is not None else None) or (cat.get(name) or {}).get("color_identity") or ()


def amber(s: Any, cat: Any) -> Any:
    """Mox Amber's colours as our legends in play make them now."""
    from .model import Src, replace
    if AMBER not in s.battlefield or s.artifact_lock:
        return s
    cols = "".join(sorted({c for b in s.bodies if _legend(b, cat) for c in _colours(b, cat)}))
    if not any(x.name == AMBER for x in (*s.sources, *s.tapped)):
        s = replace(s, sources=s.sources + (Src(AMBER, cols),))      # (a payment drops a source that makes nothing yet)

    def on(xs: tuple) -> tuple:
        return tuple(_dc(x, colours=cols) if x.name == AMBER and x.colours != cols else x for x in xs)
    return replace(s, sources=on(s.sources), tapped=on(s.tapped))


# ---- bodies ---------------------------------------------------------------------------------------------------------
def victim(s: Any) -> str | None:
    """The creature a sacrifice takes: the one with the least left to do."""
    ours = {n for n, _c in s.tax} if s.guard == "other" and not s.breach else ()
    return min(s.bodies, key=lambda b: (b in ours, GIVE_UP.get(b, 1), b), default=None)


def sacrificed(s: Any, cat: Any, name: str | None = None) -> Any | None:
    """`s` with one creature given up, a commander to the command zone at its next cost; None without a creature."""
    from .model import metalcraft, replace
    name = name or victim(s)
    if name is None or name not in s.bodies:
        return None
    return amber(metalcraft(_gone(s, name, cat, "graveyard")), cat)


def _breach_near(s: Any) -> bool:
    """A commander given up stays in the graveyard: Underworld Breach's escapes exile it (tr-r18 gf-fresh-06 row 42, one card short)."""
    from .model import BREACH, FREEZE, LED
    return (s.breach or BREACH in s.hand) and any(LED in z for z in (s.battlefield, s.graveyard, s.hand)) and FREEZE not in s.exile


def _gone(s: Any, name: str, cat: Any, to: str) -> Any:
    from .model import blue_pips, card_types, replace
    left = list(s.bodies)
    left.remove(name)
    more: dict[str, Any] = {}
    cost = dict(s.tax).get(name)
    if to == "hand":
        more["hand"] = s.hand + (name,)
    elif cost is not None and not (to == "graveyard" and (s.breach or s.guard != "back") and _breach_near(s)):
        more["command"] = tuple(sorted((*s.command, (name, cost))))
    elif not name.endswith("Token"):
        more["graveyard"] = s.graveyard | {name}
    if name not in left:            # the mana it made goes with it (Rograkh under Paradise Mantle)
        more["sources"], more["tapped"] = (tuple(x for x in xs if x.name != name) for xs in (s.sources, s.tapped))
    return replace(s, bodies=tuple(left), creatures=len(left), tapped_bodies=max(0, s.tapped_bodies - 1),
                   battlefield=s.battlefield if name in left else s.battlefield - {name},
                   artifacts=s.artifacts - ("Artifact" in card_types(name, cat)), devotion=s.devotion - blue_pips(name, cat), **more)


def _hits(ctx: Any) -> set[str]:
    """Our creatures that something comes of when they connect, and that can attack an opponent without a blocker in the combat still to come."""
    from .combat import _can_block, blockers_of, shielded
    v = ctx.view
    if not v.my_turn or not v.precombat:
        return set()
    away = shielded(ctx)
    return {p.name for p in v.me.battlefield if p.is_creature and not p.tapped and (not p.summoning_sick or p.has("haste"))
            and any("deals combat damage to a player" in str(r) for r in p.rules or (p.card or {}).get("rules") or ())
            and any(o.name not in away and not any(_can_block(b, p) for b in blockers_of(o)) for o in v.opponents if getattr(o, "alive", True))}


_RETURNS = re.compile(r"deals combat damage to a player, choose target artifact card in your graveyard\. you may cast that card", re.I)


def after_combat(spec: Any, ctx: Any, s: Any, scored: list) -> list:
    """What an attacker that connects brings back (Silas Renn: an artifact of our graveyard) makes this turn's win: the mana waits for it (tr-r17
    ia-fresh-04 row 85: four lands and rocks, Ad Nauseam in hand, Lotus Petal in the graveyard, and Will of the Jeskai was cast first)."""
    from ..generalist.core import choice_key
    from .model import card_cost, card_types, replace
    if not s.kit or ctx.csi.base.win_now.won or not s.graveyard or ctx.view.stack:
        return []
    hits = _hits(ctx)
    if not any(p.name in hits and any(_RETURNS.search(str(r)) for r in p.rules or (p.card or {}).get("rules") or ()) for p in ctx.view.me.battlefield):
        return []
    top = max([ctx.csi.base.value, *(v for v, *_ in scored)])
    for n in sorted(s.graveyard):
        if "Artifact" not in card_types(n, ctx.catalogue) or (k := entry(n)) is None or k.fx == "none":
            continue
        then = ctx.csi_valuer.value(replace(s, hand=(*s.hand, n), graveyard=s.graveyard - {n}))
        if then.win_now.won and then.value > top + spec.p("csi_progress_margin", 1.0):
            return [spec.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {c.get('name')} waits, an attack brings {n} back and {then.win_now.won} "
                             "follows after combat", csi_level=4) for c in ctx.choices if c.get("action") == "cast"
                    and card_cost(str(c.get("name")), ctx.catalogue).total]
    return []


def give_up(spec: Any, ctx: Any, names: list[str]) -> list:
    """The answer to 'sacrifice a creature' as the model took it: the one with the least left to do. An attacker that will connect has its
    attack left, unless the turn is a win already (tr-r20 ia-seen-07 row 49: Ragavan for Diabolic Intent before combat, Rograkh beside it)."""
    from ..generalist.core import choice_key
    csi = getattr(ctx, "csi", None)
    later = set() if csi is not None and csi.base.win_now.won else _hits(ctx)
    ours = {p.name for p in ctx.view.me.battlefield if p.is_commander} if guarded(ctx) == "other" else ()
    n = min(names, key=lambda b: (b in ours, b in later, GIVE_UP.get(b, 1), b))
    c = next(c for c in ctx.choices if str(c.get("name")) == n)
    return [spec.rec({"choice": choice_key(c)}, 200.0, f"sacrifice {n}: the least left to do this turn", csi_level=2)]


_GOES = re.compile(r"^when [^,]*, sacrifice (.+?)\.$", re.I)


def leaving(ctx: Any) -> Any | None:
    """Our untapped mana source whose own trigger, on top of the stack in our main phase, sacrifices it (City of Traitors)."""
    v = ctx.view
    top = v.stack[-1] if v.stack else None
    if not isinstance(top, dict) or not v.my_turn or not v.is_main_phase or (top.get("controller") or top.get("owner")) not in (None, v.me.name):
        return None
    m = _GOES.match(" ".join(str(top.get("ability_text") or "").split()))
    if m is None or m[1].lower() not in ("{this}", "this land", "it", str(top.get("name")).lower()):
        return None
    return next((p for p in v.me.battlefield if p.name == top.get("name") and not p.tapped and p.is_land), None)


def first(spec: Any, ctx: Any, s: Any, acts_for_choice: Any) -> list:
    """The free play at priority, before anything is weighed: `actions` offers nothing else until it is made. A land that its own trigger
    is about to sacrifice is tapped first: its mana lasts for the phase (tr-r19 ia-fresh-01 row 105)."""
    from ..generalist.core import choice_key
    from .win_loops import MANA_TAP
    land = leaving(ctx)
    if land is not None:
        return [spec.rec({"choice": MANA_TAP + str(land.id), "auto_tap": True}, 900.0, f"tap {land.name}: it is sacrificed next, and its mana stays for this phase",
                         csi_level=2)]
    a = free_play(s, ctx.catalogue) if s.kit and not ctx.view.stack else None
    c = next((c for c in ctx.choices if acts_for_choice(c, [a], s)), None) if a is not None else None
    if c is not None:
        return [spec.rec({"choice": choice_key(c)}, 900.0, f"{a.label()}: it costs nothing", csi_level=2)]
    return cash(spec, ctx, s) if s.kit else []


_CASH = re.compile(r"^((?:\{\d+\})?)(?:, )?\{T\}, Sacrifice \{this\}: Draw a card\.$", re.I)


def cash(spec: Any, ctx: Any, s: Any) -> list:
    """Goldfish, our main phase: mana floats that nothing offered can spend, except a permanent that is worth the card it draws
    (tr-r17 gf-fresh-05 row 15: {C} was lost beside Vexing Bauble, which only stops our own free spells there)."""
    from ..generalist.core import choice_key
    from .model import parse
    v = ctx.view
    if not spec.p("csi_goldfish", 0) or v.stack or not v.my_turn or not v.is_main_phase or not s.pool or not ctx.choices \
            or any(c.get("action") != "activate" for c in ctx.choices):
        return []
    for c in ctx.choices:
        rules = [str(r) for r in (ctx.catalogue.get(str(c.get("name"))) or {}).get("rules") or ()]
        m = next((m for m in map(_CASH.match, rules) if m), None)
        if m and len(ctx.choices) == 1 and parse(m[1] or "").total <= sum(n for _k, n in s.pool):
            return [spec.rec({"choice": choice_key(c)}, 30.0, f"{c.get('name')} draws its card for the mana that would be lost", csi_level=5)]
    return []


LIFE_LEFT = 6               # where that leaves RogSi's list, for the odds worked out before the cast (bf_dig)
DEATH = 0.02                # Ad Nauseam: the chance of dying to the next card that it is still worth while the hand does not win
GOOD = 0.25                 # a hand that wins this often stops as soon as any card left could kill


def revealing(ctx: Any) -> bool:
    msg = (ctx.req.message or "").lower()
    return ctx.kind == "ask" and msg.startswith("reveal the top card") and "lose life" in msg


def reveal(spec: Any, ctx: Any, s: Any) -> list:
    """Ad Nauseam's next card, from the life left and the mana values of the cards that could still come. While no card left in the
    library can kill us another one costs nothing that matters this turn, so nothing is searched. From there on: stop with a win in
    hand, or a good chance of one; else one more card as long as at most DEATH of the library would kill us (ROGSI.md has the
    numbers: 480 dealt libraries, 21.6% won and 0.8% dead, against 20.3% and none for a stop at the first card that could)."""
    from .model import card_cost
    values = [card_cost(n, ctx.catalogue).total for n in s.library]
    left = max(1, s.library_size)
    # with a full hand the next turn wins most often, if we see it: a card that leaves us what one opponent's creatures deal is as bad as one
    # that kills (F-235, tr-r21 ia-seen-16 s2 rows 169 to 173: on from 8 life to 3 with 23 cards in hand)
    hit = 0 if ctx.p("csi_goldfish", 0) or len(s.hand) < 7 else max((life.coming(SimpleNamespace(me=ctx.view.me, opponents=[o])) for o in ctx.view.opponents), default=0)
    deadly = sum(v >= s.life - hit for v in values)
    if deadly == 0 and s.life - hit > max(values, default=0) + 2:
        return [spec.rec({"choice": "yes"}, 60.0, f"Ad Nauseam: reveal on at {s.life} life, no card left costs that much", csi_level=3)]
    won = ctx.csi_valuer.win(s)
    if won.won and won.won != "ad_nauseam" and 1.0 - won.risk >= (GOOD if deadly else 0.95):
        return [spec.rec({"choice": "no"}, 60.0, f"Ad Nauseam: stop, a win is in hand ({won.won}) " + " ; ".join(won.sequence[:4]), csi_level=3)]
    go = deadly / left <= DEATH
    return [spec.rec({"choice": "yes" if go else "no"}, 50.0, f"Ad Nauseam: {'reveal on' if go else 'stop'} at {s.life} life, {deadly} of {left} "
                     "cards would kill us" + (f" or leave us to an attack for {hit}" if hit else "") + ", no win in hand", csi_level=3)]


PIECES = frozenset({"Ad Nauseam", "Necropotence", "Thassa's Oracle", "Demonic Consultation", "Tainted Pact", "Underworld Breach", "Brain Freeze"})
MOX = "Chrome Mox"
ALIKE = 0.15                    # of the planner's value, in which a win next turn is 100: one step of its rounding either way is the same position


def _fuel(names: Any, cat: Any) -> list[str]:
    from .model import card_types, colours_of
    return sorted({n for n in names if n != MOX and colours_of(n, cat) and not card_types(n, cat) & {"Land", "Artifact"}})


def nothing_to_imprint(names: list[str], cat: Any) -> bool:
    """Every card Chrome Mox could exile is one we win with: no mana is worth it, and the Mox waits for a card to spare."""
    fuel = _fuel(names, cat)
    return bool(fuel) and all(n in PIECES for n in fuel)


def upkeep_win(V: Any, s: Any, cat: Any) -> float:
    """The chance to win next turn with an instant that puts a card on top (Vampiric Tutor), cast in our upkeep and drawn that turn: the
    look at next turn draws its card a turn later."""
    from .bf_model import actions, apply
    from .model import replace
    from .planner import next_turn
    best, n = 0.0, None
    for t in ("Vampiric Tutor", "Mystical Tutor"):
        if t not in s.hand:
            continue
        n = n or next_turn(V._end_of_turn(s))
        for a in actions(n, cat, set(PIECES)):
            z = apply(n, a, cat) if a.kind == "cast" and a.card == t and a.target in PIECES else None
            if z is not None:
                r = V.win(replace(z, hand=(*z.hand, a.target), top=(), library=z.library - {a.target}), V.p.draw_budget)
                best = max(best, 1.0 - r.risk if r.won else 0.0)
    return best


_DEARER = re.compile(r"\beach spell costs \{\d+\} more to cast except during its controller's turn", re.I)


def tax_first(player: Any, ctx: Any, csi: Any, res: Any) -> tuple | None:
    """A permanent that makes the opponents' answers dearer in our turn (Defense Grid) goes before a win that still pays for it: the search
    finds the win again after it, no less certain (tr-r21 ia-fresh-12 row 105: Swan Song from one open land took Underworld Breach, the Grid
    in hand). (acts, result), or None."""
    from .model import Act, apply as m_apply
    taxes = lambda rules: any(_DEARER.search(str(r)) for r in rules or ())
    v, cat = ctx.view, ctx.catalogue
    if player.goldfish or not v.my_turn or v.stack or any(taxes(p.rules or (p.card or {}).get("rules")) for o in (v.me, *v.opponents) for p in o.battlefield) \
            or not any(getattr(o, "alive", True) and o.hand_size > 0 for o in v.opponents):
        return None
    for c in ctx.choices:
        name = str(c.get("name"))
        if c.get("action") != "cast" or not taxes((cat.get(name) or {}).get("rules")):
            continue
        first = Act("cast", name)
        after = m_apply(csi.state, first, cat)
        behind = player.csi_valuer.win(after) if after is not None else None
        if behind is not None and behind.won and behind.risk <= res.risk:
            return (first, *behind.acts), behind
    return None


def imprint(spec: Any, ctx: Any, s: Any, names: list[str]) -> list:
    """The card Chrome Mox exiles against opponents who play: no piece of a win, and of the rest the one whose loss leaves the best
    position with its colours, an answer that costs no mana last among equals. The next best follow, for where the best is an answer
    that the interaction part keeps (F-103: tr-r16 ia-seen-04 row 192 exiled Vampiric Tutor, which wins next turn from the upkeep)."""
    from ..generalist.core import choice_key
    from . import card_worth
    from .model import Src, colours_of, replace
    from .turbo_far import outlook
    fuel = [n for n in _fuel(names, ctx.catalogue) if n not in PIECES]
    if not fuel:
        return []

    planner = card_worth.planner_of(ctx) if parts.on("card_worth") else None        # equal positions: what the card is, not its name

    def left(n: str) -> tuple:
        hand = list(s.hand)
        hand.remove(n)
        y = replace(s, hand=tuple(hand), exile=s.exile | {n}, sources=(*s.sources, Src(MOX, colours_of(n, ctx.catalogue))))
        V = ctx.csi_valuer
        v = V.value(y)
        more = max(0.0, upkeep_win(V, y, ctx.catalogue) - v.p_next)
        # with the draw it pays for: Wheel of Fortune was exiled on turn 1 beside the three mana that cast it (tr-v9 ia-fresh-15 row 22)
        return -round(max(v.value + V.p.win_next * more, outlook(V, y)), 1), *(card_worth.what(planner, n) if planner else (_free(n, ctx.catalogue), n))
    at = {n: left(n) for n in fuel}
    line = sorted(fuel, key=lambda n: (at[n], n))
    if planner:
        # The value of a position counts no answer that stays in the hand: of positions it hardly tells apart, what the card is decides (F-103, tr-v9 ia-fresh-17 s3
        # row 84: 5.69 without Mental Misstep, 5.63 without Dramatic Reversal; the free counterspell went, and Dispel stopped Ad Nauseam a turn later)
        near = [n for n in line if at[n][0] < at[line[0]][0] + ALIKE]
        line = sorted(near, key=lambda n: (at[n][1:], at[n][0], n)) + [n for n in line if n not in near]
    out = []
    for k, n in enumerate(line):
        c = next(c for c in ctx.choices if str(c.get("name")) == n)
        out.append(spec.rec({"choice": choice_key(c)}, 200.0 - 10 * k, f"Chrome Mox: {n}, the card of our hand we miss least", csi_level=4))
    return out


def mox_waits(spec: Any, ctx: Any, s: Any) -> list:
    """Against opponents who play: a turn that goes on after this one needs the piece more than its mana."""
    from ..generalist.core import choice_key
    if s.table is None or MOX not in s.hand or not nothing_to_imprint(list(s.hand), ctx.catalogue):
        return []
    return [spec.rec({"choice": choice_key(c)}, -150.0, "protects the plan: Chrome Mox waits for a card to spare, the hand holds only pieces of a win",
                     csi_level=4) for c in ctx.choices if c.get("name") == MOX and c.get("action") == "cast"]


def cleanup(V: Any, s: Any, idle: frozenset[str], n: int = 7) -> tuple[str, ...]:
    """The cards kept at our cleanup, chosen together (bf_keep), against opponents who play: an answer that costs no mana has a
    place among them, unless the win next turn needs every card."""
    from .bf_keep import keep, winning
    whole = keep(V, s, s.hand, n, idle)
    for free in _answers(s, V.catalogue):
        if free in whole:
            if _affords(s, free, whole, V.catalogue):
                return whole
            continue
        rest = list(s.hand)
        rest.remove(free)
        got = (*keep(V, s, tuple(rest), n - 1, idle), free)
        if _affords(s, free, got, V.catalogue):
            return whole if winning(V, s, whole) > winning(V, s, got[:-1]) + 0.05 else got
    return whole


COSTS_NOTHING = ("pact", "commander", "pitch", "trap", "phyrexian", "pitch2")       # how an answer is free, the surest on the turn we win first


def _free(name: str, cat: Any) -> bool:
    """An answer that costs no mana."""
    from ..competitive.roles import role_of
    if parts.on("card_facts"):
        return bool((f := K.facts(name, cat)).ways and f.answers())
    r = role_of(name, cat)
    return r.adviser in ("counterspell", "redirect") and r.get("free", "none") in COSTS_NOTHING


PITCHED = {"pitch": 1, "pitch2": 2}      # the other blue cards it takes from the hand


def _answers(s: Any, cat: Any) -> list[str]:
    """The answers in hand worth a place among the seven, the best first: those that cost no mana, then a counterspell of one mana."""
    from ..competitive.roles import role_of
    from .model import card_cost, pay as m_pay, replace
    got = []
    for h in dict.fromkeys(s.hand):
        r = role_of(h, cat)
        if r.adviser not in ("counterspell", "redirect"):
            continue
        cost = card_cost(h, cat)
        if r.get("free", "none") in COSTS_NOTHING:
            got.append((COSTS_NOTHING.index(r.get("free")), r.adviser != "counterspell", h))
        elif cost is not None and cost.total <= 1 and m_pay(replace(s, sources=s.sources + s.tapped, tapped=()), cost) is not None:
            got.append((len(COSTS_NOTHING), r.adviser != "counterspell", h))
    return [h for _how, _what, h in sorted(got)]


def _affords(s: Any, answer: str, kept: tuple[str, ...], cat: Any) -> bool:
    """Whether the cards kept beside it pay for it (tr-r17 ia-fresh-02 row 217: Commandeer was kept with no other blue card, and An
    Offer You Can't Refuse discarded)."""
    from ..competitive.roles import role_of
    need = PITCHED.get(role_of(answer, cat).get("free", "none"), 0)
    return sum("U" in K.facts(h, cat).colours if parts.on("card_facts") else int(((cat.get(h) or {}).get("pips") or {}).get("U", 0) or 0) > 0 for h in kept if h != answer) >= need


MODES = {"jeska's will": ("add {r}", "exile the top"), "will of the jeskai": ("graveyard",)}      # as the model plays them, in order


NAMES = {"U": "blue", "B": "black", "R": "red", "W": "white", "G": "green"}


_PER_CARD = re.compile(r"\badd \{r\} for each card in target opponent's hand", re.I)
_GIVES_BACK = re.compile(r"\btarget instant or sorcery card in your graveyard gains flashback\b", re.I)


def aim(spec: Any, ctx: Any) -> list:
    """What a spell of ours on the stack is aimed at, where its text or the play it was cast for says it and no harm is meant: the fullest hand for the mana it counts
    (tr-r23 ia-fresh-14 row 205: Jeska's Will of a verified win at the greatest threat, whose hand was empty), and the card that flashback was wanted for."""
    from ..generalist.core import choice_key
    top = ctx.view.stack[-1] if ctx.view.stack else None
    if top is None or (top.get("controller") or top.get("owner")) not in (None, ctx.view.me.name) or not ctx.choices:
        return []
    name = str(top.get("name") or "")
    text = " ".join(str(r) for r in (ctx.catalogue.get(name) or {}).get("rules") or ()) if ctx.catalogue is not None else ""
    if _PER_CARD.search(text):
        hands = {str(o.name): int(o.hand_size or 0) for o in ctx.view.opponents if getattr(o, "alive", True)}
        c = max((c for c in ctx.choices if str(c.get("name")) in hands), key=lambda c: hands[str(c["name"])], default=None)
        return [spec.rec({"choice": choice_key(c)}, 450.0, f"{name}: {c['name']} has the most cards in hand ({hands[str(c['name'])]})", csi_level=2)] if c is not None else []
    if _GIVES_BACK.search(text):
        turn, want = (ctx.memory.__dict__.get("csi_pending", {}).get(name) or (None, ""))[:2]
        c = next((c for c in ctx.choices if str(c.get("name")) == want), None)
        return [spec.rec({"choice": choice_key(c)}, 450.0, f"{name} was cast for {want}", csi_level=2)] if c is not None and turn == ctx.view.turn else []
    return []


def prompt(spec: Any, ctx: Any) -> list:
    """A shockland comes untapped while the life allows it, one fetched for this turn at 3 life too; the modes of the Wills (with a commander in play
    both: the mana first); the order of cards put on top."""
    from ..generalist.core import choice_key
    from .coordinator import MEM
    msg = (ctx.req.message or "").lower()
    if ctx.kind == "target" and (aimed := aim(spec, ctx)):
        return aimed
    if not kit_of((getattr(ctx, "csi_deck", None) or ((), ()))[1]):
        return []
    if ctx.kind == "ask":
        if took := take(spec, ctx):
            return took
        m = re.match(r"pay 2 life\? \(otherwise (.*) becomes? tapped", msg)
        found = {str(v[1]).lower() for v in ctx.memory.__dict__.get("csi_pending", {}).values() if v[0] == ctx.view.turn}
        life = ctx.view.me.life
        live = (ctx.memory.__dict__.get(MEM) or {}).get("live") is not None      # a plan is under way: it counted this life
        if msg.startswith("imprint") and MOX.lower() in msg and not live and table_of(ctx) is not None \
                and nothing_to_imprint([h.name for h in ctx.view.hand], ctx.catalogue):       # (this question comes without a card model)
            return [spec.rec({"choice": "no"}, 400.0, "Chrome Mox: the hand holds only pieces of a win, none is exiled", csi_level=2)]
        if re.match(r"pay 2 life instead of \{u\}", msg):
            return [spec.rec({"choice": "yes" if life > (PIP_LIFE if live else SPARE_LIFE) else "no"}, 400.0, f"{life} life{', the plan counted it' if live else ''}", csi_level=2)]
        if m and ctx.view.my_turn and life > (PIP_LIFE if live or m[1] in found else 4):
            return [spec.rec({"choice": "yes"}, 400.0, f"{m[1]} is for this turn's mana ({life} life)", csi_level=2)]
        return []
    if ctx.kind == "choose_ability" and "choose mode" in msg:
        want = next((m for n, m in MODES.items() if n in msg), ())
        if want and want[0] == "graveyard" and spec.p("csi_goldfish", 0) and _none_back(ctx):
            # the new hand, and then the other mode as well: it resolves second, and what was discarded can be cast from there (F-382, tr-r23 gf-fresh-14 s3 rows 37, 38)
            want = ("discard their hand", *want)
        if want:
            text = [(str(c.get("description") or "").lower(), c) for c in ctx.choices]
            c = next((c for w in (*want, "done") for d, c in text if w in d), None)
            return [spec.rec({"choice": choice_key(c)}, 400.0, f"mode: {str(c.get('description'))[:50]}", csi_level=2)] if c is not None else []
    if ctx.kind == "choose_choice" and msg.startswith("select a color of mana to add 3"):
        turn, colour = ctx.memory.__dict__.get("csi_crack_for") or (None, "")
        c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == NAMES.get(colour)), None)
        if turn == ctx.view.turn and c is not None:        # (tr-r21 ia-fresh-03 row 84: cracked for black, and the older loop rule said blue)
            return [spec.rec({"choice": choice_key(c)}, 400.0, f"Lion's Eye Diamond was cracked for {NAMES[colour]}", csi_level=2)]
        return []
    csi = getattr(ctx, "csi", None)
    if ctx.kind == "target" and "last one chosen will be topmost" in msg and csi is not None and len(ctx.choices) > 1:
        from .vault import put
        worth = {str(c.get("name")): put(ctx, csi.state, ctx.csi_valuer, str(c.get("name"))) for c in ctx.choices}
        c = min(ctx.choices, key=lambda c: (worth[str(c.get("name"))], str(c.get("name"))))
        return [spec.rec({"choice": choice_key(c)}, 400.0, f"{c.get('name')} under the better cards, the last one named is on top", csi_level=2)]
    return []


def tower_tap(perms: Any) -> str | None:
    """Phyrexian Tower's {B}{B} as the bridge's mana plan names it: the land and the ability's place among its mana abilities."""
    p = next((p for p in perms if p.name == TOWER), None)
    adds = [str(r) for r in (p.rules or []) if ":" in str(r) and "add" in str(r).split(":", 1)[1].lower()] if p is not None else []
    i = next((i for i, r in enumerate(adds) if "sacrifice" in r.lower()), None)
    return None if i is None else f"{p.id}:{i}"


def cast_trace(player: Any, ctx: Any, action: dict) -> list:
    """The model's payment of a spell no plan has paid for yet: Dramatic Reversal with Volcanic Island and one swamp, so that
    Ad Nauseam's {B}{B} is left (rs2 reversal-adn: both swamps, and the hand's one card waited a turn)."""
    from ..generalist.core import choice_key
    from .cardfacts import COUNTERS
    from .model import card_cost, parse, pay as model_pay
    c = next((c for c in ctx.choices if choice_key(c) == str(action.get("choice", ""))), None)
    name = str(c.get("name") or "") if c is not None else ""
    if c is None or c.get("action") not in ("cast", "commander") or name in COUNTERS:
        return []
    s = player._plan_state(ctx)
    tax = dict(s.command).get(name)
    if tax is None and name not in s.hand:
        return []                           # an escape or a flashback: its own cost, which the general rules read
    trace: list = []
    cost = parse(tax) if tax is not None else card_cost(name, player.catalogue)
    return trace if model_pay(s, cost, trace=trace) is not None else []


# ---- paying ---------------------------------------------------------------------------------------------------------
def pay(s: Any, cost: Any, life_ok: bool, trace: list | None, prefer: frozenset, plain) -> Any | None:
    """`plain` (model.pay) with Springleaf Drum only while a creature is untapped for it, and Phyrexian Tower giving up a
    creature for {B}{B} when its {C} does not do."""
    from .model import Src, replace
    if cost.life_pips:                      # Gitaxian Probe: life while there is any, for a mana is worth more here; else {U}
        n = cost.life_pips
        by_life = life_ok and s.life > PIP_LIFE + 2 * (n - 1)
        s = replace(s, life=s.life - 2 * n) if by_life else s
        cost = replace(cost, life_pips=0, pips=cost.pips + (() if by_life else ("U",) * n))
    if not prefer and cost.pips and len(s.sources) > 1:
        prefer = _spare(s.sources, s.hand, cost, s.cards)
    drum = any(x.name == DRUM for x in s.sources)
    idle = drum and len(s.bodies) <= s.tapped_bodies
    here = tuple(x for x in s.sources if x.name != DRUM) if idle else s.sources
    tower = next((x for x in here if x.name == TOWER), None)
    # two black for a body with nothing else to pay for, where the spell takes both; else only when nothing else pays
    idle_body = "B" in "".join(cost.pips) and cost.total >= 2 and not _wants_body(replace(s, battlefield=s.battlefield - {TOWER}))
    for big in ((True, False) if idle_body else (False, True)) if tower is not None and s.bodies else (False,):
        src = tuple(Src(TOWER_BODY, "B", 2) if x is tower else x for x in here) if big else here
        steps: list | None = [] if trace is not None else None
        out = plain(replace(s, kit="", sources=src), cost, life_ok=life_ok, trace=steps, prefer=prefer)
        if out is None:
            continue
        left = {x.name for x in out.sources}
        used_body = big and TOWER_BODY not in left
        if big:
            out = replace(out, sources=tuple(tower if x.name == TOWER_BODY else x for x in out.sources),
                          tapped=tuple(tower if x.name == TOWER_BODY else x for x in out.tapped))
        lost = [x for x in s.sources if x.name in KEPT_TAPPED and x.name not in left]
        out = replace(out, kit=s.kit, spent=out.spent + tuple(lost),
                      sources=out.sources + tuple(x for x in s.sources if idle and x.name == DRUM),
                      tapped_bodies=out.tapped_bodies + (drum and not idle and DRUM not in left))
        if used_body:
            out = sacrificed(out, s.cards.of)
        if trace is not None:
            trace.extend(steps)
        return out
    return None


@lru_cache(maxsize=1 << 15)
def _spare(sources: tuple, hand: tuple[str, ...], cost: Any, cards: Any) -> frozenset:
    """The lands and rocks whose other colours nothing left in hand asks for: they pay first (Underground Sea for {B} while a red
    ritual waits, not Badlands)."""
    from .model import card_cost
    mine = {c for p in cost.pips for c in p}
    want = {c for h in hand for p in card_cost(h, cards.of).pips for c in p} - mine
    return frozenset(x.name for x in sources if not x.one_shot and not x.pain and not want & set(x.colours)) if want else frozenset()


# ---- what can be done ------------------------------------------------------------------------------------------------
def free_play(s: Any, cat: Any) -> Any | None:
    """A play that costs nothing and takes nothing away: made first, so that the search has no order to choose for it."""
    from .model import Act
    if not s.sorcery or s.noncreature_left < 40 or s.noncreature_mv_cap < 99:
        return None
    for n, cost in s.command:
        if cost == "{0}":
            return Act("commander", n)
    return None if s.artifact_lock else next((Act("cast", n) for n in FREE if n in s.hand), None)


FOUR_TYPES = re.compile(r"four or more card types among cards in your graveyard", re.I)


@lru_cache(maxsize=1 << 12)
def _asks_types(name: str, same: Any) -> bool:
    return any(FOUR_TYPES.search(str(r)) for r in ((same.of.get(name) if same.of is not None else None) or {}).get("rules") or ())


def asks_types(name: str, cat: Any) -> bool:
    """The card does what we cast it for only with four card types in our graveyard (Demonic Counsel)."""
    return _asks_types(name, K.Same(cat))


def four_types(names: Any, cat: Any) -> bool:
    from .model import card_types
    return len({t for g in names for t in card_types(g, cat)}) >= 4


def exile_beside(names: Any, n: int, cat: Any, stay: tuple[str, ...] = ()) -> tuple[str, ...] | None:
    """``n`` of these graveyard cards whose exile leaves four card types, ``stay`` among what is left, the first in the order given; None when none does."""
    names = list(names)
    if not four_types([*names, *stay], cat):
        return None
    return next((e for e in combinations(names, n) if four_types([*stay, *(g for g in names if g not in e)], cat)), None)


def escape_beside(ctx: Any, names: list[str], stay: tuple[str, ...] = ()) -> tuple[str, ...]:
    """The graveyard cards an escape should still exile, of ``names`` on offer, when the spell counts four card types as it resolves; () where
    that asks nothing of the choice. ``stay``: what is on offer as well and kept."""
    ours = [str(i.get("name")) for i in ctx.view.stack or [] if not i.get("ability_text") and (i.get("controller") or i.get("owner")) in (None, ctx.view.me.name)]
    m = re.search(r"selected (\d+) of (\d+)", str(ctx.req.message or ""))
    if m is None or not any(asks_types(n, ctx.catalogue) for n in ours):
        return ()
    return exile_beside(names, int(m[2]) - int(m[1]), ctx.catalogue, stay) or ()


def no_find(spec: Any, ctx: Any) -> list:
    """Not cast: a search that takes any card with four card types in the graveyard, and will count fewer once its escape has exiled its price, or as they
    lie, with nothing in our library that it takes without them (F-075, tr-r23 gf-fresh-08 s1 row 62: Demonic Counsel, two cards left beside it)."""
    from ..generalist.core import choice_key
    from .specialist import _escape
    from .turn_order import _finds_some
    out = []
    for c in ctx.choices or []:
        n = str(c.get("name"))
        if c.get("action") not in ("cast", "activate", "escape") or not asks_types(n, ctx.catalogue):
            continue
        beside = [g for x in ctx.view.me.graveyard or [] if (g := str(x.get("name") if isinstance(x, dict) else x)) != n]
        if exile_beside(beside, 3 if _escape(c) else 0, ctx.catalogue) is None and not _finds_some(spec, ctx, n, types=False):
            out.append(spec.rec({"choice": choice_key(c)}, -300.0, f"{n} finds nothing: fewer than four card types are left in the graveyard as it resolves", csi_level=2))
    return out


_ALL_BACK = re.compile(r"\beach instant and sorcery card in your graveyard gains flashback\b", re.I)


def _none_back(ctx: Any) -> bool:
    """No instant or sorcery lies in our graveyard."""
    from .model import card_types
    return not any({"Instant", "Sorcery"} & set(card_types(str(x.get("name") if isinstance(x, dict) else x), ctx.catalogue)) for x in ctx.view.me.graveyard or [])


def nothing_back(spec: Any, ctx: Any) -> list:
    """Not cast for its cards by the general rule: a spell that lets us cast the instants and sorceries of our graveyard again while there is none,
    unless the new hand of its other mode was dealt out and chosen (exchange.py). (tr-r23 gf-fresh-14 s3 rows 36 to 38: Will of the Jeskai as "card
    advantage" on turn 2, its new hand judged no better, and the flashback of an empty graveyard was all it did.)"""
    from ..generalist.core import choice_key
    from .exchange import MEM as NEW_HAND
    if (ctx.memory.__dict__.get(NEW_HAND) or (None,))[0] == ctx.view.turn or not _none_back(ctx):
        return []
    text = lambda n: " ".join(re.sub(r"<[^>]+>", "", str(r)) for r in (ctx.catalogue.get(n) or {}).get("rules") or [])
    return [spec.rec({"choice": choice_key(c)}, -300.0, f"{c.get('name')}: no instant or sorcery lies in our graveyard", csi_level=2)
            for c in ctx.choices or [] if c.get("action") == "cast" and _ALL_BACK.search(text(str(c.get("name"))))]


_EQUIP = re.compile(r"^equip (\{\d+\})$", re.I)


def guide_for_equip(spec: Any, ctx: Any) -> list:
    """Not paid with a card of the hand: an equip that nothing in play can pay for, where the engine exiles Simian Spirit Guide for it (tr-r23
    ia-seen-06 s0 row 91: Paradise Mantle on Rograkh with every land tapped, and Ad Nauseam a mana short a turn later)."""
    from ..generalist.core import choice_key
    from .model import HAND_GUIDES, parse, pay, replace
    s = getattr(getattr(ctx, "csi", None), "state", None)
    if s is None or not set(HAND_GUIDES) & set(s.hand):
        return []
    bare = replace(s, sources=tuple(x for x in s.sources if x.name not in HAND_GUIDES))
    out = []
    for c in ctx.choices or []:
        costs = [_EQUIP.match(str(a).strip()) for a in c.get("playable_abilities") or []] if c.get("action") == "activate" else []
        if costs and all(costs) and all(pay(bare, parse(m[1])) is None for m in costs):
            out.append(spec.rec({"choice": choice_key(c)}, -300.0, f"{c.get('name')}: only a card exiled from our hand would pay for the equip", csi_level=2))
    return out


def _resolves(s: Any, a: Any, nxt: Any, cat: Any) -> Any | None:
    """`nxt`, or None when the spell that found its card finds none: the four card types are counted as it resolves, itself on the stack and the
    cards its escape exiled gone. (tr-v9 ia-fresh-06 s0 row 163: a "verified win" ended with Demonic Counsel escaped for Brain Freeze; five cards lay
    beside it, three paid for it, and it could take a Demon.) The escape exiles what leaves four types, where it can."""
    from .model import replace
    if nxt is None or not a.target or a.kind not in ("cast", "escape", "flashback") or not asks_types(a.card, cat):
        return nxt
    if four_types(nxt.graveyard - {a.card}, cat):
        return nxt
    paid = sorted(nxt.exile - s.exile - {a.card}) if a.kind == "escape" else []
    if not paid:
        return None
    beside = sorted((nxt.graveyard | set(paid)) - {a.card}, key=lambda g: (g not in paid, (k := entry(g)) is not None and k.fx in KEPT, g))
    out = exile_beside(beside, len(paid), cat)
    return None if out is None else replace(nxt, graveyard=(nxt.graveyard | set(paid)) - set(out), exile=(nxt.exile - set(paid)) | set(out))


KEPT = ("oracle", "oracle_partner", "led", "brain_freeze", "breach")          # what a win still casts: an escape exiles it last


def _wants_body(s: Any) -> bool:
    return any(h in ("Culling the Weak", "Infernal Plunge", "Diabolic Intent") for h in s.hand) or \
        bool({AMBER, DRUM, TOWER} & (s.battlefield | set(s.hand)))


def _spells(s: Any, cat: Any) -> list[str]:
    from .model import card_types
    return sorted(g for g in s.graveyard if card_types(g, cat) & {"Instant", "Sorcery"})


ROCKS = ("Mana Vault", "Grim Monolith", "Sol Ring")
MANA_FX = ("ritual", "ritual_cabal", "ritual_culling", "t_jeska", "t_treasure", "t_reversal")


def entry(name: str) -> Knowledge | None:
    from .knowledge import knowledge
    return CARDS.get(name) or knowledge(name)


_BESEECH = "Beseech the Mirror"


def actions(s: Any, cat: Any, relevant: set[str] | None, plain) -> list:
    """The model's actions, and those of the cards here."""
    from .model import CONSULT, FREEZE, LED, ORACLE, PACT, Act, _cast_options, _in_library, _Same, _timing_ok, card_types, replace
    if s.won:
        return []
    now = free_play(s, cat)
    if now is not None:
        return [now]
    out = [a for a in plain(replace(s, kit=""), cat, relevant)
           if a.card not in CARDS and a.kind != "crack" and not (a.target and asks_types(a.card, cat) and not four_types(s.graveyard - {a.card}, cat))]
    if s.sorcery:
        out = [a for a in out if a.kind != "commander"] + [Act("commander", n) for n, _c2 in s.command if not s.bodies or _wants_body(s)]
    for n in sorted(set(s.hand) & set(CARDS)):
        if _timing_ok(s, n, cat):
            out += _options(s, n, cat)
    for n in sorted(s.regrown | ({"Strike It Rich"} & s.graveyard)):
        if n in s.graveyard and _timing_ok(s, n, cat):
            k = entry(n)
            out += [Act("flashback", n, a.target) for a in ([Act("cast", n)] if k is None or n in CARDS
                                                            else _cast_options(s, n, k, cat, relevant)) if "free" not in a.extra]
    if s.breach and len(s.graveyard) > 3:
        out += [Act("escape", n) for n in sorted(s.graveyard) if (k := entry(n)) is not None and k.fx in MANA_FX[1:] and _timing_ok(s, n, cat)]
        if s.sorcery and not s.artifact_lock:      # a rock that brings more than it costs, cast again (tr-r24 gf-fresh-06 s2 row 78)
            out += [Act("escape", n) for n in ROCKS if n in s.graveyard and n not in s.battlefield and _timing_ok(s, n, cat)]
            if DRUM in s.graveyard and DRUM not in s.battlefield and len(s.bodies) > s.tapped_bodies:
                out.append(Act("escape", DRUM))
    out += [a for a in digs(s, cat) if _timing_ok(s, a.card, cat) and a not in out]
    if s.breach and s.main and FREEZE in s.hand:
        out.append(Act("cast", FREEZE))
    if s.breach and s.main and _BESEECH in s.graveyard and FREEZE in s.library and _timing_ok(s, _BESEECH, cat):
        out += [replace(a, kind="escape") for a in _cast_options(s, _BESEECH, entry(_BESEECH), cat, {FREEZE}) if "free" in a.extra]
    if WISHCLAW in s.battlefield and s.my_turn and not s.artifact_lock:
        out += [Act("activate", WISHCLAW, c) for c in sorted(s.library) if relevant is None or c in relevant]
    if LED in s.battlefield and not s.artifact_lock:
        out += [Act("crack", LED, c) for c in "UBR"]
        out += [replace(a, extra=("led", _wants(a.target, cat))) for a in out
                if a.kind in ("cast", "flashback") and not a.extra and a.target in s.library and (k := entry(a.card)) is not None and k.fx == "tutor"
                and k.params.get("kind") in ("direct", "random") or a.kind == "activate" and a.card == WISHCLAW]
    return list(dict.fromkeys(out))


NAUSEAM = "Ad Nauseam"
BY_NAUSEAM = (NAUSEAM, NAUSEAM + " led")      # AState.pact: found with the mana there is, or with Lion's Eye Diamond cracked under the Pact, worse for the cards after it
NAUSEAM_LIFE = 25            # fewer cards than that pays for, out of half a library, are not worth the Pact


# ---- Tainted Pact as a search for the Breach loop --------------------------------------------------------------------------
def _loop_missing(s: Any) -> list[str]:
    """What the Underworld Breach loop still misses, when all of it is in the library: every name is there once, so Tainted Pact reaches it."""
    from .model import BREACH, FREEZE, LED
    here = {*s.hand, *s.battlefield, *s.graveyard} | ({BREACH} if s.breach else set())       # (from the graveyard once Breach is there)
    out = [c for c in (BREACH, LED, FREEZE) if c not in here]
    return out if set(out) <= s.library and not s.oracle_trigger else []


def digs(s: Any, cat: Any) -> list:
    """Tainted Pact for the one piece the loop misses, or for Lion's Eye Diamond and Brain Freeze, whichever comes first: Breach casts it
    again for the other, which is still below (tr-r18 ia-fresh-04 row 131: both in the library, and the Pact stayed in hand)."""
    from .model import BREACH, FREEZE, LED, PACT, Act
    if s.pact in BY_NAUSEAM:
        if PACT not in s.hand or NAUSEAM not in s.library or not s.sorcery:
            return []
        return [Act("cast", PACT, NAUSEAM)] if s.pact == NAUSEAM else \
            [Act("cast", PACT, NAUSEAM, ("led", "B"))] if LED in s.battlefield and not s.artifact_lock else []
    want = _loop_missing(s) if s.pact else []
    if not s.main or not want or len(want) > 1 and set(want) != {LED, FREEZE} or BREACH in s.graveyard and not s.breach:
        return []
    out = [Act("cast", PACT, want[0])] if PACT in s.hand else []
    if s.breach and PACT in s.graveyard and len(s.graveyard) > 3:
        out.append(Act("escape", PACT, want[0]))
    return out


def by_pact(s: Any, acts: Any, cat: Any) -> Any:
    """The win found goes through Tainted Pact as a search. The search for wins may cast it so (planner.py), and the list of our plays did not
    hold it: the pilot saw the win at every step and never cast the Pact (branch-v12-endstep2 seat 1 row 200)."""
    from .model import PACT, replace
    if (a := next((a for a in acts or () if a.card == PACT and a.target == NAUSEAM), None)) is not None:
        return BY_NAUSEAM[bool(a.extra)]
    finds = {(a.kind, a.card, a.target) for a in digs(replace(s, main=True, breach=True, pact=True), cat)} if acts else set()
    return any((a.kind, a.card, a.target) in finds for a in acts or ())


def pact_near(s: Any, cat: Any) -> bool:
    """Whether `digs` may start a win this turn: the Pact, a castable Breach and mana for what is missing (generously, as `may_win`)."""
    from .model import BREACH, replace
    breach = s.breach or BREACH in s.hand
    return bool(digs(replace(s, main=s.main or s.sorcery, breach=breach, pact=True), cat)) and \
        most_mana(s, cat) >= 2 * (not s.breach) + 2 * len(_loop_missing(replace(s, breach=breach)))


def nauseam_near(s: Any, cat: Any) -> bool:
    """Whether Tainted Pact may find Ad Nauseam and both be paid this turn. It costs half the library, so the cards of the draw are dealt out
    from what is left (bf_dig): asked for a win now alone, never for the next turn's (F-140, tr-r22 ia-fresh-11 rows 71 and 105: 40 life, seven
    mana and Lion's Eye Diamond, the Pact kept two turns for an Oracle that never came)."""
    from .model import CONSULT, ORACLE, PACT
    return s.sorcery and PACT in s.hand and ORACLE not in s.hand and not s.gone and s.life >= NAUSEAM_LIFE and most_mana(s, cat) >= 7 \
        and CONSULT not in s.hand and NAUSEAM in s.library


def dug_for(s: Any, nxt: Any, card: str) -> Any:
    """`nxt`, our Pact resolved with `card` found: what lay above it is exiled. Of two cards sought the first one comes after a third of the
    library, the other still below; Thassa's Oracle is the third card of the draw. Where she lies above them the loop still mills the opponents, if
    the last piece lies high enough (MILLS)."""
    from .model import FREEZE, LED, MILLS, ORACLE, replace
    if card == NAUSEAM:
        rest = max(1, s.library_size - 1)
        return replace(nxt, hand=nxt.hand + (card,), library_gone=False, library=s.library - {card}, library_size=max(1, rest // 2), gone=rest - rest // 2, top=())
    other = ({LED, FREEZE} - {card}) & s.library if card in (LED, FREEZE) else set()
    rest = max(1, s.library_size - 1)
    left = max(1, rest * 2 // 3 if other else rest // 2)
    held = ORACLE in s.library and not s.closing
    # without her the loop mills the opponents, and our own library feeds it: the piece lies deep enough to leave too little of it in so many
    # games (branch-v12-endstep3 seat 1 row 232: Lion's Eye Diamond was card 63 of 69, and four cards were left)
    short = min(1.0, MILLS / rest)
    fed = 1 - short * short if other else 1 - short
    # she lies above the last piece, and enough of the library below it: one piece among `rest` cards, or the second of two (a third of them is gone)
    second = s.gone and not other
    high = max(0.0, 1 - MILLS / (rest * (1.5 if second else 1)))
    without = 0.95 * high ** 3 if second else 0.95 * high ** 2 / 2
    return replace(nxt, hand=nxt.hand + (card,), library_gone=False, library=frozenset(other | ({ORACLE} if held else set())), library_size=left,
                   maybe=s.library - {card}, gone=rest - left, top=(), risk=1 - (1 - nxt.risk) * ((2 / 3 if other else 1 / 2 + without) if held else fed))


PACT_FOR = "csi_pact_for"                # (turn, the cards our Pact stops at)
FINDERS = ("tutor", "ad_nauseam", "necro", "wheel")


def search(spec: Any, ctx: Any, s: Any) -> list:
    """Thassa's Oracle is exiled, so that Tainted Pact wins nothing any more: it is a search for what finds or draws the most (tr-r18 ia-fresh-06
    rows 86-199: kept for the Oracle for ten turns after Mindbreak Trap had taken her). It stops at the first card that brings at least
    half of what the best one would; those further down may lie below it."""
    from ..generalist.core import choice_key
    from .model import ORACLE, PACT, card_cost, pay as m_pay, replace
    if not s.kit or ORACLE not in s.exile or PACT not in s.hand or not s.main or ctx.view.stack or ctx.csi.base.win_now.won:
        return []
    c = next((c for c in ctx.choices if str(c.get("name")) == PACT and c.get("action") == "cast"), None)
    paid = m_pay(s, card_cost(PACT, ctx.catalogue)) if c is not None else None
    if paid is None:
        return []
    hand = list(paid.hand)
    hand.remove(PACT)
    V, base = ctx.csi_valuer, ctx.csi_valuer.value(s).value
    gain = {n: V.value(replace(paid, hand=(*hand, n), graveyard=paid.graveyard | {PACT}, library=s.library - {n},
                               library_size=max(1, s.library_size // 2))).value - base
            for n in sorted(s.library) if (k := entry(n)) is not None and k.fx in FINDERS and k.params.get("kind") != "top"}
    best = max(gain, key=lambda n: gain[n], default="")
    if not best or gain[best] < 2 * spec.p("csi_progress_margin", 1.0):
        return []
    want = tuple(n for n in gain if 2 * gain[n] >= gain[best])
    ctx.memory.__dict__[PACT_FOR] = (ctx.view.turn, want)
    return [spec.rec({"choice": choice_key(c)}, 30.0, f"{PACT}: the Oracle is exiled, it is a search for {' or '.join(want)} (+{gain[best]:.1f})", csi_level=3)]


_PUT = re.compile(r"Put (.+) into your hand\?$", re.I)


def take(spec: Any, ctx: Any) -> list:
    """The answer to such a Pact: either of the two pieces, or a card `search` cast it for."""
    from .model import FREEZE, LED, PACT
    m = _PUT.match(ctx.req.message or "")
    turn, want = ctx.memory.__dict__.get(PACT_FOR) or (None, ())
    if m is not None and turn == ctx.view.turn and any(str(i.get("name")) == PACT and (i.get("controller") or i.get("owner")) in (None, ctx.view.me.name)
                                                       for i in ctx.view.stack or []):
        end = int(ctx.view.me.library_size or 0) <= 5
        yes = m[1].strip() in want or end
        return [spec.rec({"choice": "yes" if yes else "no"}, 950.0, f"Tainted Pact: {m[1].strip()}" + (", what it was cast for" if yes and not end else
                         ", before the library is gone" if yes else f", on to {' or '.join(want)}"), csi_level=2)]
    pend = ctx.memory.__dict__.get("csi_pending", {}).get(PACT)
    if m is None or not pend or pend[0] != ctx.view.turn or pend[1] not in (LED, FREEZE) or m[1].strip() not in (LED, FREEZE):
        return []
    v = ctx.view
    if m[1].strip() in {*(h.name for h in v.hand), *(p.name for p in v.me.battlefield), *(str(getattr(g, "name", g)) for g in v.me.graveyard)}:
        return []
    return [spec.rec({"choice": "yes"}, 950.0, f"Tainted Pact: {m[1].strip()}, a piece of the loop", csi_level=2)]


def _wants(card: str, cat: Any) -> str:
    """The colour of Lion's Eye Diamond that pays for the card found."""
    from .model import card_cost
    pips = [p for p in card_cost(card, cat).pips if p in ("U", "B", "R")]
    return max(sorted(set(pips)), key=pips.count) if pips else "B"


def _again(s: Any, n: str, g: str, cat: Any) -> bool:
    """Whether `g` can be cast this turn once `n` has given it flashback, which is over at the end of it: its type now, and its cost from what `n` leaves. Mana
    still to be made is made first, but for Lion's Eye Diamond's, which takes a hand not yet cast (tr-r23 ia-fresh-16 row 91: a sorcery in an opponent's turn)."""
    from .model import LED, _timing_ok, card_cost, pay as m_pay
    if not _timing_ok(s, g, cat):
        return False
    costs = card_cost(n, cat), card_cost(g, cat)
    return LED in s.battlefield or LED in s.hand or any((left := m_pay(s, x)) is not None and m_pay(left, y) is not None for x, y in (costs, costs[::-1]))


def _options(s: Any, n: str, cat: Any) -> list:
    from .model import Act
    fx = CARDS[n].fx
    if fx == "none":
        return []
    if fx == "t_body":
        return [Act("cast", n)] if n == BIRGI or not s.bodies or _wants_body(s) else []
    if fx == "t_snap":
        return [Act("cast", n, b) for b in sorted(set(s.bodies))] if any(x.land for x in s.tapped) else []
    if fx == "t_regrow":
        return [Act("cast", n, g) for g in _spells(s, cat) if (k := entry(g)) is not None and k.fx != "none" and g not in s.regrown and _again(s, n, g, cat)]
    if fx == "t_reversal" and not (s.spent or any(not x.land for x in s.tapped)):
        return []
    return [Act("cast", n)]


# ---- what it does ----------------------------------------------------------------------------------------------------
def crack(s: Any, colour: str, cat: Any) -> Any:
    from .model import HAND_GUIDES, LED, NECRO, metalcraft, replace
    c = s.pool_counter()
    c[colour] += 3
    s = replace(s, sources=tuple(x for x in s.sources if x.name not in HAND_GUIDES or x.name not in s.hand))      # discarded with the hand
    s = metalcraft(replace(s, artifacts=max(0, s.artifacts - 1), battlefield=s.battlefield - {LED}))
    if NECRO in s.battlefield:
        return replace(s.with_pool(c), hand=(), graveyard=s.graveyard | {LED}, exile=s.exile | set(s.hand))
    return replace(s.with_pool(c), hand=(), graveyard=s.graveyard | {LED} | set(s.hand))


def apply(s: Any, a: Any, cat: Any, plain) -> Any | None:
    """The state after `a`: `plain` (model._apply) for what the model knows, then the bodies and Birgi's mana made up."""
    from .model import CITY, HAND_GUIDES, LED, Act, _resolve_cast, _tutor, bargained, beseech_free, can_bargain, card_cost, parse, pay as m_pay, replace, shuffled
    trail = s.trail + (a.label(),)
    if a.kind == "land" and s.sorcery and a.card != CITY and (gone := tuple(x for x in s.sources if x.name == CITY)):
        # its trigger waits on the stack until we have tapped it (`first`): the mana floats for the rest of the phase
        pool = s.pool_counter()
        for x in gone:
            pool[x.colours] += x.amount
        s = replace(s.with_pool(pool), sources=tuple(x for x in s.sources if x.name != CITY))
    if a.kind == "crack":
        return replace(crack(s, a.target or "U", cat), trail=trail) if LED in s.battlefield else None
    if a.kind == "activate":
        if a.card != WISHCLAW or a.target not in s.library:
            return None
        out = m_pay(s, parse("{1}"))
        if out is None or WISHCLAW not in out.battlefield:
            return None
        out = replace(out, battlefield=out.battlefield - {WISHCLAW}, artifacts=out.artifacts - 1)
        if "led" in a.extra:
            out = crack(out, a.extra[1], cat)
        out = shuffled(out)
        return replace(out, hand=out.hand + (a.target,), library=out.library - {a.target}, library_size=out.library_size - 1, trail=trail)
    if a.kind == "flashback" and (a.card in s.regrown or CARDS.get(a.card) is not None):
        if a.card not in s.graveyard:
            return None
        out = m_pay(s, parse(flashback_cost(a.card)) if flashback_cost(a.card) and a.card not in s.regrown else card_cost(a.card, cat))
        if out is None:
            return None
        out = replace(out, graveyard=out.graveyard - {a.card})
        if "led" in a.extra:
            if LED not in out.battlefield or _sacrifices(a.card) and not out.bodies:
                return None
            out = crack(out, a.extra[1], cat)
        nxt = _resolve_cast(replace(out, hand=out.hand + (a.card,)), Act("cast", a.card, a.target), cat, trail, to="exile")
        if nxt is not None:
            nxt = replace(nxt, regrown=nxt.regrown - {a.card})
    elif "led" in a.extra:
        if LED not in s.battlefield or a.card not in s.hand:
            return None
        out = m_pay(s, card_cost(a.card, cat), prefer=frozenset(HAND_GUIDES))
        if out is None or _sacrifices(a.card) and not out.bodies:
            return None
        hand = list(out.hand)
        hand.remove(a.card)
        out = crack(replace(out, hand=tuple(hand)), a.extra[1], cat)
        nxt = _resolve_cast(replace(out, hand=(a.card,)), replace(a, extra=()), cat, trail)
        if nxt is not None and _sacrifices(a.card):
            nxt = replace(nxt, creatures=nxt.creatures - 1)
    elif a.kind == "escape" and a.card not in s.graveyard:
        return None
    elif a.kind == "escape" and "free" in a.extra:
        out = plain(s, replace(a, extra=()), cat)                    # paid and exiled for, the card found in hand; the bargain follows
        nxt = beseech_free(bargained(out), a.target, cat) if out is not None and can_bargain(out) else None
    else:
        nxt = plain(s, a, cat)
    if a.kind == "escape" and nxt is not None:
        nxt = _kept(s, nxt)
    if a.kind in ("land", "fetch") and a.target and nxt is not None and a.card in nxt.battlefield:
        nxt = replace(nxt, battlefield=nxt.battlefield - {a.card}, graveyard=nxt.graveyard | {a.card})      # cracked: it lies there
    return _resolves(s, a, _settle(s, a, nxt, cat), cat)


def _kept(s: Any, nxt: Any) -> Any:
    """An escape exiles what is cast no more before a tutor (the model goes by name, and took Beseech the Mirror before Timetwister)."""
    from .model import replace
    gone = sorted(n for n in nxt.exile - s.exile if n in TUTOR_COST)
    rest = sorted(n for n in nxt.graveyard & s.graveyard if (k := entry(n)) is None or k.fx not in ("tutor", "oracle", "oracle_partner", "led", "brain_freeze", "breach"))
    swap = dict(zip(gone, rest))
    return replace(nxt, graveyard=nxt.graveyard - set(swap.values()) | set(swap), exile=nxt.exile - set(swap) | set(swap.values())) if swap else nxt


def flashback_cost(name: str) -> str:
    k = CARDS.get(name)
    return str(k.params.get("flashback", "")) if k is not None else ""


def _sacrifices(name: str) -> bool:
    k = entry(name)
    return k is not None and (k.fx == "ritual_culling" or k.params.get("sacrifice") == "creature")


def _settle(s: Any, a: Any, nxt: Any, cat: Any) -> Any | None:
    from .model import card_types, replace
    if nxt is None:
        return None
    came = a.kind == "commander" or a.kind in ("cast", "escape", "flashback") and "Creature" in card_types(a.card, cat)
    if came and a.card in nxt.battlefield:
        more = (a.card,) + (("Orc Army Token",) if a.card == "Orcish Bowmasters" else ())
        nxt = replace(nxt, bodies=nxt.bodies + more, creatures=len(nxt.bodies) + len(more))
        if a.kind == "commander":
            nxt = replace(nxt, tax=tuple((n, dearer(dict(s.command)[n]) if n == a.card else c) for n, c in nxt.tax),
                          artifacts=nxt.artifacts + ("Artifact" in card_types(a.card, cat)))
    elif a.kind in ("cast", "escape", "flashback") and _sacrifices(a.card):
        nxt = sacrificed(nxt, cat)
        if nxt is None:
            return None
    elif nxt.creatures != len(nxt.bodies):
        nxt = replace(nxt, creatures=len(nxt.bodies))
    if BIRGI in s.bodies and BIRGI in nxt.bodies and nxt.storm > s.storm:
        # given up as the spell's cost she is gone when it is cast, and sees nothing (tr-r23 gf-seen-03 row 119: a sure win one {R} short)
        c = nxt.pool_counter()
        c["R"] += nxt.storm - s.storm
        nxt = nxt.with_pool(c)
    return amber(nxt, cat)


def resolve(s: Any, a: Any, cat: Any) -> Any | None:
    """A card of this module resolving; the cast itself (zones, storm, artifacts) is the model's."""
    from .model import ANY, Src, _draw, colours_of, replace
    k = CARDS[a.card]
    fx = k.fx
    if s.artifact_lock and fx in ("t_amber", "t_drum", "t_treasure"):
        return s
    if fx == "t_amber":
        return amber(s, cat)
    if fx == "t_drum":
        return replace(s, sources=s.sources + (Src(DRUM, ANY),))
    if fx == "t_jeska":
        c = s.pool_counter()
        c["R"] += s.opp_hand
        return s.with_pool(c)
    if fx == "t_treasure":
        return replace(s, artifacts=s.artifacts + 1, sources=s.sources + (Src("Treasure Token", ANY, one_shot=True),))
    if fx == "t_reversal":
        up = tuple(x for x in s.tapped if not x.land)
        return replace(s, sources=s.sources + up + s.spent, spent=(), tapped=tuple(x for x in s.tapped if x.land), tapped_bodies=0)
    if fx == "t_snap":
        if a.target not in s.bodies:
            return None
        s = _gone(s, a.target, cat, "hand")
        lands = sorted((x for x in s.tapped if x.land and x.name not in s.sacrificed), key=lambda x: (-x.amount, -len(x.colours), x.name))[:2]
        tapped = list(s.tapped)
        for x in lands:
            tapped.remove(x)
        return replace(s, sources=s.sources + tuple(lands), tapped=tuple(tapped))
    if fx == "t_regrow":
        return replace(s, regrown=s.regrown | {a.target}) if a.target in s.graveyard else None
    if fx == "t_jeskai":
        return replace(s, regrown=s.regrown | (set(_spells(s, cat)) - {a.card}))
    if fx == "draw":
        return _draw(s, int(k.params.get("draws", 1)))
    return s


# ---- the search ------------------------------------------------------------------------------------------------------
TUTORED = frozenset({"Dark Ritual", "Cabal Ritual", "Culling the Weak", "Jeska's Will", "Mana Vault", "Lion's Eye Diamond", "Lotus Petal",
                     "Ad Nauseam", "Necropotence", "Borne Upon a Wind", "Underworld Breach", "Brain Freeze", "Thassa's Oracle",
                     "Demonic Consultation", "Tainted Pact"})


def relevant(s: Any) -> set[str]:
    """What a tutor may be cast for inside a win this turn. One for instants and sorceries alone reaches Underworld Breach through the sorcery that casts it for nothing:
    with a cantrip to draw it (tr-r23 ia-fresh-14 s0 rows 112 to 120: Mystical Tutor, Borne Upon a Wind and mana for all of it, and no win seen). The searches for any card that are sorceries reach it as well, a step longer (F-345)."""
    chain = "Mystical Tutor" in s.hand and any(c in s.hand for c in CANTRIPS)
    return {c for c in s.library if c in TUTORED or chain and c in (_BESEECH, "Demonic Tutor", "Diabolic Intent")}


def widened(p: Any, budget: int | None) -> tuple[Any, int | None]:
    """The search's limits: a turn of many free or mana-making casts is long, and each of them leaves few choices."""
    if p.depth >= 6 and p.depth < SEARCH_DEPTH:
        p = _dc(p, depth=SEARCH_DEPTH)
    return p, max(p.budget, SEARCH_NODES) if budget is None else budget


GAIN = {"Infernal Plunge": 2, "Strike It Rich": 1, "Snap": 1, AMBER: 1, DRUM: 1, "Grim Monolith": 1, TOWER: 2, "Rain of Filth": 1}


def most_mana(s: Any, cat: Any) -> int:
    """No more mana than this can come this turn (a bound the cheap gate below compares costs with)."""
    from .model import LED, max_mana
    m = max_mana(s, cat) + sum(GAIN.get(h, 0) for h in s.hand)
    if "Jeska's Will" in s.hand:
        m += max(0, s.opp_hand - 1)
    if "Dramatic Reversal" in s.hand:
        m += sum(x.amount for x in (*s.sources, *s.tapped, *s.spent) if not x.land)
    if TOWER in s.battlefield:
        m += 1
    if BIRGI in s.bodies or BIRGI in s.hand:
        m += len(s.hand) + len(s.graveyard) // 4 * s.breach
    if s.regrown or {"Flashback", "Will of the Jeskai"} & set(s.hand):
        m += 4
    if s.breach and len(s.graveyard) >= 4:
        m += 6 if LED in s.graveyard | s.battlefield | set(s.hand) else 3
    return m


# ---- one goal at a time ------------------------------------------------------------------------------------------------
GOAL_NODES, GOAL_DEPTH = 300, 18          # what one goal may cost, and how many steps its line may have
MORE_MANA = ("Dark Ritual", "Lion's Eye Diamond", "Lotus Petal", "Mana Vault", "Jeska's Will")      # what a tutor to spare brings to pay for the rest


def _finders(s: Any) -> list[str]:
    """The cards of ours that put a card of our choice into the hand this turn."""
    top = any(c in s.hand for c in CANTRIPS)
    out = [h for h in s.hand if (k := entry(h)) is not None and k.fx == "tutor" and (top or k.params.get("kind") != "top") or h == WISHCLAW]
    return out + [WISHCLAW] * (WISHCLAW in s.battlefield and not s.artifact_lock)


def directed(s: Any, cat: Any, limit: int, search: Any) -> list[tuple[tuple, float, int]]:
    """Wins of this turn, each looked for by itself: the pieces of one finish, tutors for those of them that are missing and for nothing else,
    every other card of ours left out. A hand of fifteen or twenty cards, as Necropotence, Ad Nauseam and a wheel leave it, holds more orders of
    its mana and more targets of its tutors than the search of all plays can try: of 36 dealt hands of twenty cards beside three lands that search
    alone wins with 16 on 400 nodes and with 22 on 1500, and with this after it with 19 and 22. ``search`` (state, nodes, tutor targets, depth) is the
    planner's. (line, its risk, nodes) each, replayed from `s` itself."""
    from .model import BREACH, CONSULT, FREEZE, LED, ORACLE, PACT, replace
    if s.won or s.library_gone or s.oracle_trigger or s.top and not any(c in s.hand for c in CANTRIPS) and s.top[0] in PIECES:
        return []
    hand, found, spent = {*s.hand, *s.lent, *(s.graves if any(borrowed.lends(h, cat) for h in s.hand) else ())}, [], 0
    tools = [] if s.no_search else _finders(s)
    goals = []
    for goal in ((ORACLE, CONSULT), (ORACLE, PACT), (BREACH, LED, FREEZE)):
        here = hand | s.battlefield | (s.graveyard if s.breach or BREACH in goal else set())
        lacks = [c for c in goal if c not in here or c == BREACH and not s.breach and c not in hand]
        if len(lacks) <= len(tools) and all(c in s.library for c in lacks) and not (ORACLE in goal and ORACLE not in hand | set(lacks)):
            goals.append((len(lacks), goal, lacks))
    for _n, goal, lacks in sorted(goals):
        out = {n for n in hand if (k := entry(n)) is not None and (k.fx in ("ad_nauseam", "necro", "wheel") or n in PIECES and n not in (*goal, ORACLE)
                                                                  or k.fx == "tutor" and n not in tools)}
        rest = [n for n in s.hand if n not in out]
        if BREACH in goal:                     # they feed its escapes all the same: a card that does nothing stands for each
            idle = [n for n in IDLE if n not in hand | s.graveyard | s.exile | s.library]
            rest += idle[:len(out)]
        x = replace(s, hand=tuple(rest))
        for more in ((), MORE_MANA) if len(tools) > len(lacks) else ((),):
            left = min(GOAL_NODES, limit - spent)
            if left <= 0:
                return found or [((), 1.0, spent)]
            r = search(x, left, {*lacks, *(c for c in more if c in s.library)}, GOAL_DEPTH)
            spent += r.nodes
            if r.won and (line := replayed(s, r.acts, cat)) is not None:
                found.append((*line, spent))
                if line[1] <= s.risk:
                    return found
                break
    return found or ([((), 1.0, spent)] if spent else [])


IDLE = tuple(f"(card {i})" for i in range(12))


def replayed(s: Any, acts: tuple, cat: Any) -> tuple[tuple, float] | None:
    """This line from `s`, without the steps it wins as surely without; None when it does not win there."""
    from .bf_model import apply as step

    def end(line: tuple) -> float | None:
        x = s
        for i, a in enumerate(line):
            if a.kind in ("cast", "land", "guide") and a.card not in x.hand and not (a.kind == "cast" and a.card in x.lent):
                return None                       # the step that brought it was left out
            x = step(x, a, cat)
            if x is None:
                return None
            if x.won:
                return x.risk if i == len(line) - 1 else None
        return None
    risk = end(acts)
    if risk is None:
        return None
    i = len(acts) - 1
    while i >= 0:
        less = acts[:i] + acts[i + 1:]
        r = end(less) if less else None
        if r is not None and r <= risk:
            acts, risk = less, r
        i -= 1
    return acts, risk


# ---- cards we have not seen yet ----------------------------------------------------------------------------------------
# What unknown new cards beside this much lasting mana are worth: the share of dealt hands that win on the turn after they come, and what the
# turns after that add (planner units, with the best seven kept). Measured by scripts/rogsi_fresh.py on
# this deck's list, 24 deals a cell, and smoothed so that more mana and more cards are never worth less; no game is in it.
FRESH: dict[tuple[bool, int], dict[int, tuple[float, float]]] = {
    (False, 1): {7: (0.01, 3.4), 14: (0.06, 3.2), 21: (0.10, 3.1)},
    (False, 2): {7: (0.03, 4.3), 14: (0.12, 3.9), 21: (0.32, 3.0)},
    (False, 3): {7: (0.06, 5.1), 14: (0.17, 4.5), 21: (0.42, 3.1)},
    (False, 4): {7: (0.09, 6.1), 14: (0.21, 5.3), 21: (0.52, 3.2)},
    (False, 5): {7: (0.11, 7.1), 14: (0.24, 6.1), 21: (0.58, 3.4)},
    (True, 1): {12: (0.01, 3.4), 19: (0.09, 3.1)},
    (True, 2): {12: (0.03, 4.3), 19: (0.14, 3.8)},
    (True, 3): {12: (0.10, 4.9), 19: (0.24, 4.1)},
    (True, 4): {12: (0.13, 5.8), 19: (0.28, 4.8)},
    (True, 5): {12: (0.15, 6.8), 19: (0.30, 5.6)},
}


def fresh(n: int, mana: int, necro: bool) -> tuple[float, float]:
    """``FRESH`` for ``n`` cards, between the counts it was dealt for. Under Necropotence the hand that cleanup takes is exiled."""
    row = FRESH.get((necro, min(max(mana, 1), 5))) or {}
    if n <= 0 or not row:
        return 0.0, 0.0
    ks = sorted(row)
    if n <= ks[0]:
        return row[ks[0]][0] * n / ks[0], row[ks[0]][1] * n / ks[0]
    for a, b in zip(ks, ks[1:]):
        if n <= b:
            t = (n - a) / (b - a)
            return tuple(x + t * (y - x) for x, y in zip(row[a], row[b]))
    return row[ks[-1]]


TUTOR_COST = {"Demonic Tutor": 2, "Diabolic Intent": 2, "Gamble": 1, "Beseech the Mirror": 0, "Demonic Counsel": 2, WISHCLAW: 3}
TOP_TUTORS = ("Vampiric Tutor", "Imperial Seal", "Mystical Tutor")
CANTRIPS = ("Gitaxian Probe", "Borne Upon a Wind")


def may_win(s: Any, cat: Any) -> bool:
    """A necessary condition for a win this turn, counted generously: the pieces of a finish in hand, castable from the
    graveyard, or a tutor each away, and mana for them."""
    from .bf_model import freeze_near
    from .model import BREACH, CONSULT, FREEZE, LED, ORACLE, PACT
    if s.won:
        return True
    hand, lib = set(s.hand), s.library
    mm = most_mana(s, cat)
    if s.dug:
        return mm >= 2
    again = s.breach or s.regrown or {"Flashback", "Will of the Jeskai"} & hand
    tutors = [TUTOR_COST[h] for h in (*s.hand, *(s.graveyard if again or BREACH in hand else ())) if h in TUTOR_COST]
    if WISHCLAW in s.battlefield:
        tutors.append(1)
    if any(c in hand for c in CANTRIPS):
        tutors += [1] * sum(1 for t in TOP_TUTORS if t in hand)
        tutors += [TUTOR_COST[t] for t in s.top[:1] if t in TUTOR_COST]          # the cantrip draws it (tr-r23 ia-fresh-14 s0 row 114)
    tutors.sort()

    def gap(pieces: tuple[str, ...], cost: int, recast: bool) -> bool:
        here = hand | s.battlefield | (s.graveyard if recast else set()) | (set(s.top) if any(c in hand for c in CANTRIPS) else set())
        missing = [c for c in pieces if c not in here]
        if len(missing) > len(tutors) or any(c not in lib for c in missing):
            return False
        # a ritual or Lion's Eye Diamond found by a tutor beside pays more than it costs
        spare = 3 * (len(tutors) - len(missing))
        return mm + spare >= cost + sum(tutors[:len(missing)])
    oracle = () if s.oracle_trigger or ORACLE in s.battlefield else (ORACLE,)
    owed = 2 * len(oracle)
    if s.library_gone or s.library_size <= s.devotion + 2:
        return gap(oracle, owed, bool(again)) and bool(oracle)
    breach = () if s.breach else (BREACH,)
    return gap(("Ad Nauseam",), 5, bool(again)) or gap((*oracle, CONSULT), owed + 1, bool(again)) \
        or gap((*oracle, PACT), owed + 2, bool(again)) or gap((*breach, *oracle, CONSULT), owed + 1 + 2 * len(breach), True) \
        or gap((*breach, LED, FREEZE), 2 * len(breach), True) or gap((*breach, "Lotus Petal", FREEZE), 2 * len(breach), True) \
        or freeze_near(s, mm) or s.pact and (nauseam_near if s.pact in BY_NAUSEAM else pact_near)(s, cat)


def turned(s: Any) -> Any:
    """`s` at the start of our next turn: creatures untap, flashback given for a turn is over."""
    from .model import replace
    return replace(s, tapped_bodies=0, regrown=frozenset())


__all__ = ["CARDS", "KITS", "KNOWN", "LIKE", "actions", "amber", "apply", "crack", "entry", "fill", "flashback_cost", "free_play", "key",
           "kit_of", "may_win", "most_mana", "pay", "relevant", "resolve", "sacrificed", "turned", "victim", "widened"]
