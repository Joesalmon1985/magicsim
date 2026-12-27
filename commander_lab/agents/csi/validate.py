"""The last look at an action before it is sent: does it contradict the reason it was chosen for, or can it do nothing?

The advisers score actions one by one, and an action with no purpose at all can still have the best score: "cast from an alternative zone"
countered our own spells (tr-r16 ia-fresh-01 seat 3 rows 163 and 169), "equip a creature" moved a Paradise Mantle to the creature that wore it
(rows 341 to 348), "develop" cast a bounce spell its own judge wanted to hold. ``settle`` reads the action the arbiter would take. A
refusal is a veto like any other, with its reason, and the arbiter picks again: the next best action, at worst a pass.

A stated reason goes before every check but one. Countering our own spell can be right (a storm count, a worse thing about to happen to it),
so an action that the win, the interaction or the development part asked for (levels 1 to 5 of arbiter.py) is not questioned: only an action
nobody gave a purpose is. The exceptions are a payment that has failed (no reason makes the same mana pay) and a rock that can make no mana.
"""

from __future__ import annotations

import re
from typing import Any

from ..generalist.core import Recommendation, choice_key
from . import fetch_colours, given_up, land_choice, last_look, turn_order
from .arbiter import arbitrate_levels, decided_level
from .cardfacts import COUNTERS, can_counter, stops_spells

TRIES = 6                       # refusals in one decision
LAND_FOUND = re.compile(r"^select an? [^.]*\b(?:plains|island|swamp|mountain|forest)\b[^.]*\bcard$", re.I)      # what a fetch land asks
GENERAL = 6                     # the level of an action that no part gave a purpose
FOR_MANA = "mana for an answer"  # the purpose of a source that goes into play to pay for a counterspell (interact/table.py)
PROTECTS = 4                    # and of one that neither wins nor stops a loss
SENT, FAILED, WORN = "csi_sent", "csi_failed_pay", "csi_worn"
AT_THE_STACK = re.compile(r"counter target|change the target of target|new targets for target|gain control of target [\w ]*spell|exile any number of target spells", re.I)
MOVES = re.compile(r"(?:return|destroy|exile) (?:up to \w+ )?target [^.]*\b(?:permanents?|creatures?|artifacts?|enchantments?)\b", re.I)
COPIES = re.compile(r"copy target [\w ,]*spell", re.I)
CLONES = re.compile(r"enter as a copy of (?:any|an?|another|target) ([\w ]+?) (on the battlefield|an opponent controls|you control)", re.I)
UPKEEP = re.compile(r"cumulative upkeep(?:&mdash;|\W)*((?:\{[^}]+\})+)", re.I)
EXILES_TOP = re.compile(r"exile the top [\w ]*cards? of your library", re.I)
GRANTS = re.compile(r'equipped creature has "([^"]+)"', re.I)
ADAPTS = re.compile(r"target creature adapts", re.I)
ANY_CARD = frozenset({"creature", "ramp", "sequencing"})       # advisers that say "develop" of whatever costs mana
MAKES_MANA = re.compile(r"^\s*add (?:\{|one|two|three|four|five|x\b|that much)", re.I)
ENABLES = re.compile(r"\benables (.+?)(?:;|\)|$)")
IMPRINTS = re.compile(r"you may exile a nonartifact, nonland card from your hand", re.I)
WANTS_LAND = re.compile(r"you may discard a land card instead\b.*if you don't, put it into its owner's graveyard", re.I | re.S)
TAGS = re.compile(r"<[^>]+>")


def _choice(ctx: Any, action: dict[str, Any]) -> dict[str, Any] | None:
    pick = str(action.get("choice"))
    return next((c for c in ctx.choices or [] if str(choice_key(c)) == pick), None)


def _rules(ctx: Any, name: str) -> list[str]:
    cat = ctx.catalogue
    return [TAGS.sub(" ", str(r)) for r in ((cat.get(name) if cat is not None else None) or {}).get("rules") or ()]


def _casts(c: dict[str, Any]) -> bool:
    return c.get("action") == "cast" or any(str(t).lower().startswith("cast ") for t in c.get("playable_abilities") or ())


def _mana(ctx: Any) -> tuple[frozenset[str], int]:
    """(our untapped permanents, the mana floating)."""
    observation = ctx.req.observation if isinstance(ctx.req.observation, dict) else {}
    me = next((p for p in observation.get("board") or [] if p.get("is_you")), None) or {}
    return (frozenset(str(p.id) for p in ctx.view.me.battlefield if not p.tapped),
            sum(v for v in (me.get("mana_pool") or {}).values() if isinstance(v, int)))


# -- the checks: each returns why the action is refused, or "" ------------------------------------------------------------------
def our_own_spell(ctx: Any, c: dict[str, Any]) -> str:
    """A counterspell, a redirection or a theft with nothing of an opponent's on the stack that it can be aimed at."""
    name = str(c.get("name"))
    if not _casts(c):
        return ""
    text = " ".join(_rules(ctx, name))
    if not AT_THE_STACK.search(text) or MOVES.search(text):     # or another mode of it reaches the table (Red Elemental Blast)
        return ""
    from .specialist import _ours_item
    stack = ctx.view.stack or []
    theirs = [it for it in stack if not _ours_item(ctx, it)]
    if name in COUNTERS and "abilit" not in text.lower():
        theirs = [it for it in theirs if not it.get("ability_text") and can_counter(name, str(it.get("name")), ctx.catalogue)]
    if theirs:
        return ""
    ours = next((str(it.get("name")) for it in reversed(stack) if not it.get("ability_text")), "")
    return f"{name}: nothing of an opponent's on the stack it could hit" + (f", only our own {ours}" if ours else "")


def wearer(ctx: Any, c: dict[str, Any]) -> str:
    """The creature of ours that wears the equipment: the one that has what it grants beyond its own rules, else the one it was put on."""
    creatures = {str(p.id): p for p in ctx.view.me.battlefield if p.is_creature}
    said = ctx.memory.__dict__.get(WORN, {}).get(str(choice_key(c)))
    grant = next((m[1].strip() for r in _rules(ctx, str(c.get("name"))) if (m := GRANTS.search(r))), "")
    if not grant:
        return creatures[said].name if said in creatures else ""

    def has(p: Any) -> bool:
        return any(grant.lower() in str(r).lower() for r in p.rules or ()) and not any(grant.lower() in r.lower() for r in _rules(ctx, p.name))
    if said in creatures and has(creatures[said]):
        return creatures[said].name
    return next((p.name for p in creatures.values() if has(p)), "")


def worn_already(ctx: Any, c: dict[str, Any]) -> str:
    if c.get("action") != "activate" or _casts(c) or not any(re.match(r"\s*equip\b", str(r), re.I) for r in _rules(ctx, str(c.get("name")))):
        return ""
    who = wearer(ctx, c)
    return f"{c.get('name')}: {who} wears it, and nobody asked for it elsewhere" if who else ""


ABILITY_ONLY = re.compile(r"counter target (?:activated or triggered|triggered or activated|activated|triggered) ability", re.I)
UNTAPS = re.compile(r"^when(?:ever)? [^,.]*, (?:you may )?untap [^,.]*\.?$", re.I)


UNTAPS_ALL = re.compile(r"^untap all (?:nonland )?permanents you control", re.I)


def due_next_turn(player: Any, ctx: Any, c: dict[str, Any]) -> str:
    """A card of another zone, or an instant or sorcery of ours, that nobody planned, paid with one-use mana which makes a dearer card of our hand castable next turn (F-046, tr-r22
    ia-fresh-09 s1 row 133: Gleaming Splendor, exiled by Ragavan, took the Treasure that cast Ad Nauseam with the lands on the next turn)."""
    name = str(c.get("name"))
    if player.goldfish or not _casts(c):
        return ""
    from . import pact, payment, resources
    card = ctx.catalogue.get(name) if ctx.catalogue is not None else None
    if c.get("action") == "cast" and not {"Instant", "Sorcery"} & set((card or {}).get("types") or ()):
        return ""
    cost, pool = str((card or {}).get("mana_cost") or ""), payment.spell_pool(ctx, card)
    have = payment.legal_sources(ctx, card or {}, resources.read(ctx)) if resources.parse(cost).total else []
    if not have or resources.pay(cost, [s for s in have if not s.sac], pool) is not None or (got := resources.pay(cost, have, pool)) is None:
        return ""
    once, later = {s.key for s, _colour in got.taps if s.sac}, pact.next_upkeep(ctx)
    # the land of the next turn makes up for that mana, one that enters tapped only if it goes down in this one
    lands = []
    for n in sorted({h.name for h in ctx.view.hand if "Land" in ((ctx.catalogue.get(h.name) or {}).get("types") or ())}):
        if not turn_order.enters_tapped(ctx, n) or not ctx.view.land_drops_used and ctx.view.is_main_phase:
            with turn_order._played(ctx, n):
                found = resources.fetch_source(ctx, ctx.view.me.battlefield[-1])
                lands.append(pact.next_upkeep(ctx) + ([found] if found is not None else []))
    for h in ctx.view.hand:
        big = ctx.catalogue.get(h.name) or {}
        if "Land" in (big.get("types") or ()) or int(big.get("mana_value") or 0) <= max(3, int((card or {}).get("mana_value") or 0)) or \
                (text := " ".join(_rules(ctx, h.name))) and (AT_THE_STACK.search(text) or MOVES.search(text)):
            continue
        then, price = payment.legal_sources(ctx, big, later), str(big.get("mana_cost") or "")
        if resources.pay(price, then) is not None and not any(resources.pay(price, [s for s in payment.legal_sources(ctx, big, more) if s.key not in once]) is not None
                                                              for more in [later, *lands]):
            return f"{name}: its one-use mana casts {h.name} next turn"
    return ""


def no_job(ctx: Any, c: dict[str, Any], contributions: list[dict[str, Any]]) -> str:
    """The action cannot do what it is there for, or the only voices for it speak for any card while the card's own judge says to hold it."""
    name = str(c.get("name"))
    # a card of another zone, cast because it can be (F-046, tr-r21 ia-fresh-18 s0 row 216: Trickbind, exiled by Ragavan, at Grinding Station's
    # untap, and Thrasios had no mana left)
    if c.get("action") != "cast" and _casts(c) and ABILITY_ONLY.search(" ".join(_rules(ctx, name))) and \
            not any(r.get("specialist") not in ANY_CARD | {"activated"} for r in contributions) and \
            all(UNTAPS.match(str(it.get("ability_text") or "")) or str(it.get("owner") or "") == ctx.view.me.name for it in ctx.view.stack or []):
        return f"{name}: no ability on the stack that is worth countering"
    if not _casts(c):
        texts = [str(t) for t in c.get("playable_abilities") or ()]
        if len(texts) == 1 and ADAPTS.search(texts[0]) and not any(re.search(r"\badapt \d|\{this\} adapts", " ".join(str(r) for r in p.rules or ()), re.I)
                                                               for p in ctx.view.me.battlefield):
            return f"{name}: no creature of ours adapts"
        return ""
    types = ((ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}).get("types") or ()
    if not {"Instant", "Sorcery"} & set(types):
        return ""
    own = [r for r in contributions if r.get("specialist") not in ANY_CARD]
    net = sum(float(r.get("weighted") or 0.0) for r in own)
    against = min(own, key=lambda r: float(r.get("weighted") or 0.0), default=None)
    if net < 0 and against is not None:
        return f"{name} is no development: {against.get('reason')}"
    if not own and MOVES.search(" ".join(_rules(ctx, name))):
        return f"{name} is no development, and nobody named a target for it"
    return ""


def _pays_after(player: Any, ctx: Any, ritual: str, use: str) -> bool:
    """The spell can be paid once the ritual's mana is there, its colours included. Yes where the model cannot tell."""
    from .model import Act, apply, card_cost, parse, pay
    from .specialist import _commander_cost
    after = apply(player._plan_state(ctx), Act("cast", ritual), ctx.catalogue)
    if after is None:
        return True
    cost = parse(_commander_cost(ctx, use)) if use in player.commander_names else card_cost(use, ctx.catalogue)
    return pay(after, cost) is not None


def idle_mana(player: Any, ctx: Any, c: dict[str, Any], contributions: list[dict[str, Any]]) -> str:
    """A ritual nobody has a use for (F-091): only voices for any card ask for it ("ramp: Infernal Plunge early", tr-r16 gf-seen-03 seat 0
    row 36), what it "enables" cannot be paid with its colour (Cabal Ritual's {B}{B}{B} for Mindbreak Trap, ia-seen-04 seat 0 row 153, and for
    Hashaton, ia-seen-02 seat 2 row 48), or it is a counterspell with nothing to counter (Misdirection, tr-r18 ia-fresh-05 seat 3 row 193)."""
    name = str(c.get("name"))
    types = ((ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}).get("types") or ()
    if not getattr(player, "goldfish", False) and _casts(c) and {"Instant", "Sorcery"} & set(types) and any(UNTAPS_ALL.search(r) for r in _rules(ctx, name)) and \
            not any(ENABLES.search(str(r.get("reason"))) for r in contributions):
        return f"{name}: nobody named what the untapped mana is for"     # F-207, tr-r21 ia-fresh-05 s0 row 141: Dramatic Reversal, then nothing
    if not _casts(c) or not {"Instant", "Sorcery"} & set(types) or not any(MAKES_MANA.search(r) for r in _rules(ctx, name)):
        return ""
    own = [r for r in contributions if r.get("specialist") not in ANY_CARD and float(r.get("weighted") or 0.0) > 0]
    if not own:
        return f"{name}: nobody named what its mana is for"
    if not getattr(ctx.view, "is_main_phase", True):              # tr-r20 ia-fresh-03 seat 2 row 40: {B}{B}{B} in combat, gone with the step
        return f"{name}: its mana is gone before the main phase"
    uses = [m[1].strip() for r in own if (m := ENABLES.search(str(r.get("reason"))))]
    if len(uses) < len(own):
        return ""
    if all(COPIES.search(" ".join(_rules(ctx, u))) for u in uses):
        return f"{name}: its mana is for {uses[0]}, and there is no spell to copy"
    if all(our_own_spell(ctx, {"name": u, "action": "cast"}) for u in uses):
        return f"{name}: its mana is for {uses[0]}, and there is nothing to counter"
    if not any(_pays_after(player, ctx, name, u) for u in uses):
        return f"{name}: its mana is for {uses[0]}, which it cannot pay"
    return ""


def before_our_turn(player: Any, ctx: Any, c: dict[str, Any], level: int = GENERAL) -> str:
    """An instant that puts a card on top of the library, before the end of the turn before ours: cast there it does the same, shows nobody the card for
    a round and leaves the mana for an answer (F-226, tr-r21 ia-seen-12 s1 row 15: Mystical Tutor in our own combat; F-115, tr-r22 ia-seen-02 s2 row
    71: Enlightened Tutor in our main phase, for the next turn's win). In our main phase it goes at once where something of ours draws the card
    today, or where that turn is closed to it (upkeep_tutor.now)."""
    from . import upkeep_tutor
    from .skips import _last_turn_before_ours
    v, name = ctx.view, str(c.get("name"))
    step = str(v.step or "").upper()
    if player.goldfish or not _casts(c) or v.my_turn and (step in ("UPKEEP", "DRAW") or len(v.hand) > 7) or level < turn_order.PROGRESS and v.stack \
            or not v.my_turn and step in ("END_TURN", "END") and _last_turn_before_ours(ctx.memory, ctx.req):
        return ""
    if "Instant" not in (((ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}).get("types") or ()) or not upkeep_tutor.sets_top(_rules(ctx, name)):
        return ""
    if v.my_turn and v.is_main_phase and upkeep_tutor.now(ctx, c):
        return ""
    upkeep_tutor.promise(ctx, name, level)
    return f"{name} waits for the end of the turn before ours"


def search_waits(ctx: Any, v: Any, c: dict[str, Any], level: int) -> str:
    """An instant that finds a card for a later turn, before the end of the turn before ours, with the mana of an answer that we hold
    (upkeep_tutor.for_later)."""
    from . import intent, upkeep_tutor
    from .skips import _last_turn_before_ours
    view, name, step = ctx.view, str(c.get("name")), str(ctx.view.step or "").upper()
    if ctx.p("csi_goldfish", 0) or level < turn_order.PROGRESS or not _casts(c) or view.stack or view.my_turn and step in ("UPKEEP", "DRAW") \
            or not view.my_turn and step in ("END_TURN", "END") and _last_turn_before_ours(ctx.memory, ctx.req):
        return ""
    answer = upkeep_tutor.for_later(ctx, c, intent._named(ctx, v))
    if not answer:
        return ""
    upkeep_tutor.promise(ctx, name, level)
    return f"{name} waits for the end of the turn before ours: what it finds is for our next turn, and {answer} needs this mana"


def takes_the_search(ctx: Any, c: dict[str, Any], level: int, search: str) -> str:
    """The search that waits for the end of the turn before ours keeps its mana: a lesser play that leaves none for it waits instead, an ability as
    well as a spell, in our turn and in theirs. An answer to a spell of theirs comes first; so does a play asked for more urgently."""
    from . import upkeep_tutor
    name, at = str(c.get("name")), turn_order.EXECUTION
    if not search:
        search, at = upkeep_tutor.owed(ctx)
        if not search or not ctx.view.my_turn and (ctx.view.stack or stops_spells(name)):
            return ""
    if level < at or name == search:
        return ""
    if _casts(c):
        taken = turn_order.takes_held(ctx, name, search) and not turn_order.pays_back(ctx, name, search)
    else:
        costs = ["".join(re.findall(r"\{(?!T\}|Q\})[^}]+\}", str(a).split(":", 1)[0], re.I)) for a in c.get("playable_abilities") or [] if ":" in str(a)]
        taken = bool(costs) and all(k and turn_order.takes_held(ctx, name, search, k) for k in costs)
    return f"{name}: its mana is for {search}, at the end of the turn before ours" if taken else ""


def blank(ctx: Any, c: dict[str, Any]) -> str:
    """A rock that makes no mana: Chrome Mox with no card to imprint (F-094: tr-r17 ia-fresh-06 seat 0 row 138), Mox Diamond without a land.
    A copy with nothing in play to be a copy of (F-192: Copy Enchantment, tr-r20 ia-fresh-08 seat 1 row 60), or with nothing that does
    anything for our deck (tr-r23 ia-seen-13 s3 row 67: Copy Enchantment became Earthcraft in a deck without a basic land)."""
    name = str(c.get("name"))
    if not _casts(c):
        return ""
    text, hand = " ".join(_rules(ctx, name)), [h for h in ctx.view.hand if str(h.id) != str(choice_key(c))]

    def types(h: Any) -> set[str]:
        return set((ctx.catalogue.get(h.name) or {}).get("types") or ())
    from . import between, resources
    kind = set((ctx.catalogue.get(name) or {}).get("types") or ())
    if "Artifact" in kind and not kind & {"Creature", "Land"} and resources.ouphe_out(ctx.view) and len(ctx.view.hand) <= 7 and \
            (lines := _rules(ctx, name)) and all(r in resources.mana_lines(lines) or re.search(r"\benters tapped|doesn't untap|deals \d+ damage to you", r) for r in lines):
        return f"{name} makes no mana while the abilities of artifacts cannot be activated"        # F-242, tr-v9 ia-seen-18 s3 row 411
    if IMPRINTS.search(text) and not any(types(h) and not types(h) & {"Artifact", "Land"} for h in hand):
        if between.helps(ctx, name):
            return ""                           # as an artifact among three it lets Mox Opal pay (tr-r24 gf-fresh-06 s3 row 16)
        return f"{name}: no card in hand to imprint, it would make no mana"
    if WANTS_LAND.search(text) and not any("Land" in types(h) for h in hand):
        return f"{name}: no land in hand to discard, it would go to the graveyard"
    m = CLONES.search(text)
    if m is not None:
        v = ctx.view
        there = [p for o in ([v.me] if m[2].lower().startswith("you") else v.opponents if "opponent" in m[2].lower() else [v.me, *v.opponents]) for p in o.battlefield]
        kinds = {k for k in ("Artifact", "Creature", "Enchantment", "Land", "Planeswalker") if re.search(rf"\b{k}", m[1], re.I)}

        def of(p: Any) -> set[str]:
            return set((p.card or {}).get("types") or ()) | ({"Creature"} if p.is_creature else set())
        fit = [p for p in there if (of(p) & kinds if kinds else not p.is_land or "nonland" not in m[1].lower())]
        if not fit:
            return f"{name}: nothing in play for it to copy"
        from . import for_us
        if all(for_us.wants_basics(ctx, p) for p in fit):
            return f"{name}: {fit[0].name} is all there is to copy, and it asks for basic lands, of which we play none"
    return ""


def answer_given(player: Any, ctx: Any, c: dict[str, Any]) -> str:
    """It asks for a land, and those we hold are answers, with three lands in play already (F-080, tr-r22 ia-fresh-03 s1 row 95: Mox Diamond took
    Otawara, whose channel cost {U} beside three legends, for a creature one turn sooner)."""
    name = str(c.get("name"))
    if player.goldfish or not _casts(c) or not WANTS_LAND.search(" ".join(_rules(ctx, name))) or sum(bool(p.is_land) for p in ctx.view.me.battlefield) < 3:
        return ""
    lands = [h.name for h in ctx.view.hand if "Land" in ((ctx.catalogue.get(h.name) or {}).get("types") or ())]
    if not lands or not all(any(turn_order.ANSWER_LAND.search(r) for r in _rules(ctx, n)) for n in lands):
        return ""
    return f"{name}: {lands[0]} is an answer, and our lands in play make mana enough"


def arranged(ctx: Any, c: dict[str, Any]) -> str:
    """It exiles the cards we put on top of the library to draw them (F-179: Jeska's Will after Lim-Dul's Vault, tr-r20 ia-fresh-01 seat 1
    row 154)."""
    name, state = str(c.get("name")), getattr(getattr(ctx, "csi", None), "state", None)
    top = tuple(getattr(state, "top", ()) or ())
    if not _casts(c) or not top or not any(EXILES_TOP.search(r) for r in _rules(ctx, name)):
        return ""
    return f"{name}: it would exile {top[0]}, which we put on top to draw"


def upkeep_due(ctx: Any, c: dict[str, Any]) -> str:
    """It takes the mana of an upkeep of ours that waits on the stack: the spell can follow in the main phase, the permanent cannot (F-185:
    Brainstorm with the one untapped land under Mystic Remora's upkeep, tr-r20 ia-fresh-02 seat 0 row 32)."""
    due = next(((it, m) for it in reversed(ctx.view.stack or []) if (m := UPKEEP.match(str(it.get("ability_text") or "")))), None)
    if due is None:
        return ""
    from . import payment, resources
    from .specialist import _ours_item
    sent = payment.spell_sent(ctx, {"choice": choice_key(c)})
    if sent is None or not sent[1] or not _ours_item(ctx, due[0]):
        return ""
    what = next((p for p in ctx.view.me.battlefield if p.name == str(due[0].get("name"))), None)
    if what is None:
        return ""
    cost = due[1][1] * (int((what.counters or {}).get("age", 0)) + 1)
    have, pool = resources.read(ctx, hand=True), payment.spell_pool(ctx)
    if resources.pay(cost, have, pool) is None or resources.pay(cost + sent[1], have, pool) is not None:
        return ""
    return f"{sent[0]} waits: its mana is for the upkeep of {what.name}"


def cracked_early(ctx: Any, c: dict[str, Any]) -> str:
    """A fetch land cracked with nothing to pay, in our own turn, while a permanent of ours is on its way: what that one makes, or takes from our hand, says which
    land we want (tr-r23 gf-fresh-20 s3 row 10: Bayou was fetched before Chrome Mox had come for {W} or {B}, and Lotho waited a turn)."""
    from . import resources
    from .specialist import _ours_item
    v, name = ctx.view, str(c.get("name"))
    if not v.my_turn or c.get("action") != "activate" or not v.stack or not resources.FETCH_RE.search(" ".join(_rules(ctx, name)).lower()):
        return ""
    coming = [str(it.get("name")) for it in v.stack if _ours_item(ctx, it) and not it.get("ability_text")]
    kinds = {n: set(((ctx.catalogue.get(n) if ctx.catalogue is not None else None) or {}).get("types") or ()) for n in coming}
    what = next((n for n, k in kinds.items() if k and not k & {"Instant", "Sorcery"}), "")
    return f"{name} is cracked once {what} is there" if what else ""


def loses_the_top(ctx: Any, c: dict[str, Any]) -> str:
    """A search shuffles away the card that our last one put on top (F-055, tr-r23 ia-fresh-03 s0 rows 64 to 73: Worldly Tutor for Selvala, then Vampiric Tutor
    for Ignoble Hierarch at the same end step). It waits for the draw; what a planner or a line of ours asks for has been weighed there."""
    from . import capability, top_card
    if c.get("action") != "cast" or not top_card.lies(ctx):
        return ""
    name = str(c.get("name"))
    if not {"Instant", "Sorcery"} & set((ctx.catalogue.get(name) or {}).get("types") or ()) and not any(
            re.match(r"when[^,]* enters\b.*\bsearch your library", str(r), re.I) for r in _rules(ctx, name)):
        return ""                       # Wishclaw Talisman searches when it is used, not when it is cast (tr-r23 ia-fresh-16 RogSi row 257)
    search = [x for x in capability.facts(name, ctx.catalogue).capabilities if x.kind == "search"]
    return f"{name} would shuffle away the card on top of our library" if search else ""


def paid_in_vain(ctx: Any, c: dict[str, Any]) -> str:
    """The bridge undid it this turn for want of mana, and there is no more mana than then. The first repeat of a cast with another payment
    is the rollback guard's to allow (specialist.rolled_back_vetoes)."""
    mem, key, name = ctx.memory.__dict__, str(choice_key(c)), str(c.get("name"))
    turn, failed = mem.get(FAILED) or (None, {})
    if turn != ctx.view.turn or key not in failed or name in (mem.get("csi_retry_pay") or {}):
        return ""
    untapped, pool = _mana(ctx)
    if any(untapped <= had and pool <= floating for had, floating in failed[key]):
        return f"{name}: the payment failed this turn, and there is no more mana now"
    return ""


def _note_failure(ctx: Any) -> None:
    mem = ctx.memory.__dict__
    sent = mem.pop(SENT, None)
    observation = ctx.req.observation if isinstance(ctx.req.observation, dict) else {}
    undone = observation.get("cancelled")
    if not sent or not isinstance(undone, dict) or str(undone.get("id")) != sent[0] or "mana" not in str(undone.get("reason")):
        return
    if (mem.get(FAILED) or (None,))[0] != ctx.view.turn:
        mem[FAILED] = (ctx.view.turn, {})
    mem[FAILED][1].setdefault(sent[0], []).append(sent[1])


def last_mana(ctx: Any) -> dict[str, Any]:
    """Our main phase ends with mana floating that pays all of "{3}: Untap {this}" of a tapped rock: the step, or {} (tr-r23 gf-fresh-05 s1 row 82: Basalt Monolith,
    which no untap step untaps, stayed tapped with {C}{C}{C} floating)."""
    from . import modules, resources
    from .specialist import pool_mana_plan_safe
    v = ctx.view
    if not v.my_turn or not v.is_main_phase or v.stack or not (have := sum(resources.floating(ctx).values())):
        return {}
    for c in ctx.choices or []:
        p = v.perms_by_id.get(str(choice_key(c))) if c.get("action") == "activate" else None
        rock = modules.untap_rock(_rules(ctx, p.name)) if p is not None and p.tapped and p in v.me.battlefield else None
        if rock is not None and 0 < rock.untap <= have and (plan := pool_mana_plan_safe(ctx, rock.untap)):
            return {"choice": choice_key(c), "mana_plan": plan, "name": p.name}
    return {}


def _land_found(player: Any, ctx: Any, recs: list[Recommendation], v: Any) -> tuple[list[Recommendation], list[dict[str, str]]]:
    """A search of ours that brings a land: the one the next two turns want, where no part asked for a certain one (land_choice.py)."""
    c, level = _choice(ctx, v.action), decided_level(v)
    names = {str(x.get("name") or "") for x in ctx.choices or []}
    if c is None or not LAND_FOUND.search(ctx.req.message or "") or not fetch_colours.lands_only(ctx, names) or not (left := level >= GENERAL and 'colours' or turn_order.land_is_open(recs, c, level)):
        return recs, []
    best, why = land_choice.search(player, ctx, str(c.get("name")), names, colours=left == 'colours')
    if not best:
        return recs, []
    x = next(x for x in ctx.choices if x.get("name") == best)
    refused = [{"action": str(choice_key(c)), "card": str(c.get("name")), "why": why[:160], "was": str(v.reason)[:120]}]
    return recs + [player.csi.rec({"choice": choice_key(x)}, 60.0, why, csi_level=min(4, level - 1))], refused


# -- the two places the pilot calls ---------------------------------------------------------------------------------------------
GRAVES = re.compile(r"^exile all (?:opponents' )?(?:graveyards|cards from all)", re.I)


def _wipes(ctx: Any, recs: list[Recommendation]) -> list[Recommendation]:
    """Without the board wipe's advice for a card whose "exile all" is of the graveyards: no permanent leaves by it (F-047, tr-r23 ia-fresh-02 s3 row 69:
    Mnemonic Betrayal, "theirs 28.8 vs ours 5.7"). What else speaks for the card stays."""
    if not any(r.specialist == "board_wipe" for r in recs):
        return recs
    none = {str(choice_key(c)) for c in ctx.choices or [] if any(GRAVES.search(str(r)) for r in _rules(ctx, str(c.get("name"))))}
    return [r for r in recs if r.specialist != "board_wipe" or str(r.action.get("choice")) not in none]


def _plain_rules(player: Any, ctx: Any, c: dict[str, Any], v: Any, recs: list[Recommendation]) -> tuple[list[Recommendation], dict[str, str]] | None:
    """(the recommendations with the refusal of the play that would be sent, its record) where a plain rule speaks against it (last_look.py)."""
    if (no := last_look.ask(player, ctx, c, decided_level(v), recs)) is None:
        return None
    why, first = no[0].why, no[0].first
    out = recs + [player.csi.rec({"choice": choice_key(c)}, -150.0, why, csi_level=no[1], any_payment=True)]
    if first is not None:
        out.append(player.csi.rec({"choice": choice_key(first)}, 60.0, why, csi_level=min(4, decided_level(v))))
    if not any(str(r.action.get("choice")) == "no" for r in out):
        out.append(player.csi.rec({"choice": "no"}, 0.1, why, csi_level=GENERAL))
    return out, {"action": str(choice_key(c)), "card": str(c.get("name")), "why": why[:160], "was": str(v.reason)[:120]}


def again(player: Any, ctx: Any, recs: list[Recommendation], weights: dict[str, float], legal: Any) -> tuple[list[Recommendation], list[dict[str, str]]]:
    """The plain rules once more, where the seat's strategy has put another play in the place of the one that was asked about."""
    refused: list[dict[str, str]] = []
    for _ in range(3):
        v = arbitrate_levels(recs, weights, legal)
        c = _choice(ctx, v.action)
        if ctx.kind != "priority" or c is None or any(x["action"] == str(choice_key(c)) for x in refused) or (no := _plain_rules(player, ctx, c, v, recs)) is None:
            break
        recs = no[0]
        refused.append(no[1])
    return recs, refused


HELD_FOR = re.compile(r"waits: its mana is for (.+)$")


def _held_for_nothing(ctx: Any, recs: list[Recommendation]) -> list[Recommendation]:
    """The refusals of plays whose mana was held for a card that is on offer and is not played either: with a pass as the answer nothing takes that mana (tr-r24
    ia-seen-15 s3 rows 263, 307: the commander waited for Necropotence, which another part refused for our life, and six mana stayed unused)."""
    offered = {str(c.get("name")) for c in ctx.choices or [] if c.get("action") == "cast"}
    return [r for r in recs if r.score < 0 and (m := HELD_FOR.search(str(r.reason))) and m[1] in offered]


def settle(player: Any, ctx: Any, recs: list[Recommendation], weights: dict[str, float], legal: Any) -> tuple[list[Recommendation], list[dict[str, str]]]:
    """(the recommendations with a veto for every action refused, the refusals). The arbiter's own pick is asked each time, so nothing but
    the action it would send is read, and it can never be left without an answer: an action refused before ends the search."""
    if ctx.kind == "target" and recs:
        return _land_found(player, ctx, recs, arbitrate_levels(recs, weights, legal))
    if ctx.kind != "priority" or not recs:
        return recs, []
    _note_failure(ctx)
    recs = _wipes(ctx, recs)
    refused: list[dict[str, str]] = []
    seen: set[str] = set()
    held = search = ""
    for _ in range(TRIES):
        v = arbitrate_levels(recs, weights, legal)
        c = _choice(ctx, v.action)
        if c is None and decided_level(v) >= GENERAL and (act := last_mana(ctx)):
            why = f"the floating mana untaps {act.pop('name')}: it is gone otherwise"
            return recs + [player.csi.rec(act, 60.0, why, csi_level=4)], refused + [{"action": str(act["choice"]), "card": "", "why": why, "was": str(v.reason)[:120]}]
        if c is None and decided_level(v) >= GENERAL and ctx.view.my_turn and (void := _held_for_nothing(ctx, recs)):
            recs = [r for r in recs if r not in void]
            continue
        if c is None or str(choice_key(c)) in seen:
            break
        waits, first, why = turn_order.better(player, ctx, c, decided_level(v), recs, held)
        if waits and not held and c.get("action") == "cast":
            held = str(c.get("name"))
        if waits or first:                          # right, but not now (turn_order.py)
            seen |= {str(choice_key(x)) for x in waits or [c]}
            refused.append({"action": str(choice_key(c)), "card": str(c.get("name")), "why": why[:160], "was": str(v.reason)[:120]})
            at = min(4, decided_level(v))
            recs = recs + [player.csi.rec({"choice": choice_key(x)}, -150.0, why, csi_level=at, any_payment=True) for x in waits] + \
                [player.csi.rec({"choice": choice_key(x)}, 60.0, why, csi_level=at) for x in first]
            if waits and not any(str(r.action.get("choice")) == "no" for r in recs):
                recs = recs + [player.csi.rec({"choice": "no"}, 0.1, why, csi_level=GENERAL)]
            continue
        if (no := _plain_rules(player, ctx, c, v, recs)) is not None:       # whoever asked for it (last_look.py)
            seen.add(str(choice_key(c)))
            recs = no[0]
            refused.append(no[1])
            continue
        if c.get("action") == "land":
            break
        key, why, level = str(choice_key(c)), paid_in_vain(ctx, c), decided_level(v)
        veto = 2 if why else 4
        if not why and level >= GENERAL:
            why = due_next_turn(player, ctx, c) or loses_the_top(ctx, c) or cracked_early(ctx, c) or arranged(ctx, c) or upkeep_due(ctx, c) or our_own_spell(ctx, c) or worn_already(ctx, c) or no_job(ctx, c, v.contributions) or idle_mana(player, ctx, c, v.contributions)
        if not why and level >= PROTECTS:
            why = blank(ctx, c) or answer_given(player, ctx, c) or (given_up.declined(player.csi, ctx, str(c.get("name"))) if _casts(c) else "")
        elif not why and any((r.features or {}).get("purpose") == FOR_MANA for r in recs if str(r.action.get("choice")) == key) and (why := blank(ctx, c)):
            veto = min(PROTECTS, level)             # it was to pay for an answer (tr-r23 ia-fresh-10 s1 row 56: Mox Diamond without a land)
        if not why and level >= turn_order.EXECUTION:
            veto = min(PROTECTS, level)
            why = before_our_turn(player, ctx, c, level) or search_waits(ctx, v, c, level)
            if why:
                search = search or str(c.get("name"))
            else:
                why = takes_the_search(ctx, c, level, search)
        if not why:
            break
        seen.add(key)
        refused.append({"action": key, "card": str(c.get("name")), "why": why[:160], "was": str(v.reason)[:120]})
        recs = recs + [player.csi.rec({"choice": key}, -150.0, why, csi_level=veto, any_payment=True)]
        if not any(str(r.action.get("choice")) == "no" for r in recs):
            recs = recs + [player.csi.rec({"choice": "no"}, 0.1, "nothing left that does its job", csi_level=GENERAL)]
    return recs, refused


def note_sent(ctx: Any, action: dict[str, Any]) -> None:
    """The action that goes out, with the mana it can be paid from (read when the bridge says it undid it); and who gets the equipment."""
    mem = ctx.memory.__dict__
    c = _choice(ctx, action)
    if ctx.kind == "priority":
        if c is None or c.get("action") == "land":
            mem.pop(SENT, None)
        else:
            mem[SENT] = (str(choice_key(c)), _mana(ctx))
    elif ctx.kind == "target" and c is not None:
        from .specialist import _ours_item
        top = (ctx.view.stack or [None])[-1]
        if top is not None and _ours_item(ctx, top) and str(top.get("ability_text") or "").lower().startswith("equip"):
            piece = next((str(p.id) for p in ctx.view.me.battlefield if p.name == str(top.get("name"))), "")
            if piece:
                mem.setdefault(WORN, {})[piece] = str(choice_key(c))


__all__ = ["arranged", "blank", "idle_mana", "note_sent", "our_own_spell", "paid_in_vain", "settle", "upkeep_due", "wearer", "worn_already"]
