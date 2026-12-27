"""Answers: what of ours stops an opposing spell, engine or attack, and what our answer is aimed at."""

from __future__ import annotations

import re
from collections import Counter
from types import SimpleNamespace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from .. import modes, own_pieces, parts
from ..answer_facts import clean, free_now, spare_land
from ..attack_set import WIDER
from ..cardfacts import (ABILITY_COUNTERS, COMBAT_ANSWERS, COMMANDER_FREE, COUNTER_BODIES, COPIES, COUNTERS, ENGINE_ANSWERS, FREE_ANSWERS, is_blue,
                         LIBRARY_EXILERS, ORACLE, SHIELDS, can_counter, combo_lines, stops_spells)
from ..model import card_types
from ..port import win_played
from ..specialist import _name, _ours_item
from ..stackread import handled, names_target, open_threats, place_of, spell_ids
from . import clock
from .aim import RETURNS, WORTH, card_effect, effect_of, may_hit
from .redirects import turns_abilities
from .seen import item_key
from .threats import _power, _untapped_mana, opposing_combo_on_stack, responders

PAY = re.compile(r"Pay \{(\d+)\}\?")
TAXES = re.compile(r"counter target [^.|]*unless its controller pays \{(\d+)\}")
COPY = re.compile(r"Change this 1 of 1 target: (.+?)\?$")
TURN = re.compile(r"Change this \d+ of (?:[2-9]|\d\d+) target: (.+?)\?$")
PRICE = 0.5                      # the pressure an answer of ours that hits nearly everything is worth
NARROW = {"mv1": 0.15, "mv2": 0.2, "Instant": 0.3, "blue": 0.3}      # one that hits little finds few better targets later
# what stopping a spell must bring before the answer goes to one that does not win this turn: with three opponents a better one comes. Read
# from every opposing spell of 74 recorded games: a seat that waits for this much stops spells worth 1.4 on average, at PRICE 0.85
STILL, STILL_NARROW = 1.0, {"mv1": 0.5, "Instant": 0.5, "mv2": 0.8, "blue": 0.8}
MANY, STILL_MANY = 4, 0.8        # with that many such answers in the hand
PITCHED = 0.25                   # each further card it takes from our hand
LAND = 0.25                      # a land it returns to our hand: its mana now and a land drop later
GIFT = 0.25                      # two Treasures for the caster (An Offer You Can't Refuse)
UPKEEP = 0.5                     # Pact of Negation: most of the next turn's mana
# how an answer is paid, best first: free alternatives keep the mana a verified win still needs (Pact of Negation's
# place is decided by the caller: free only when the win completes this turn or the upkeep can be paid)
_HOW_ORDER = {"pact": 0, "commander": 1, "life": 2, "sacrifice": 3, "land": 4, "pitch": 4, "evoke": 4, "free": 4, "mana": 5, "piece": 6}

HASTENS = re.compile(r"\bcreatures you control (?:have|gain)\b[^.]*\bhaste\b", re.I)
THEFT = re.compile(r"gain control of target [\w ]*spell")
AT_A_SPELL = re.compile(r"\btarget (?:[\w-]+ )?spell\b", re.I)      # a mode that is aimed at the stack
DANGEROUS = 5                   # ``danger`` from which a spell is countered without a plan that named it


def _text(cat: Any, item: dict) -> str:
    return " ".join(str(r) for r in ((cat or {}).get(str(item.get("name"))) or {}).get("rules") or []).lower().replace("\u2019", "'")


def _plain(target: dict) -> str:
    """A target's name without the state the engine writes behind it: 'Sisay, Weatherlight Captain (4/4) [tapped] (yours)'."""
    return re.split(r" [(\[]", str(target.get("name")))[0]


def is_counter(name: str, catalogue: Any) -> bool:
    """A cast that answers a spell or an ability on the stack: by our table, or by the frozen roles for a card it does not hold."""
    from ...competitive.roles import role_of
    return name in COUNTERS or name in COUNTER_BODIES or name in ABILITY_COUNTERS or role_of(name, catalogue).adviser == "counterspell"


def beyond(ctx: Any, name: str, item: dict) -> bool:
    """The spell cannot be countered, for the mana that paid for it or for what its caster has in play (seen.Ledger), and this answer
    counters: one that exiles, bounces or turns it still works."""
    memory = getattr(getattr(ctx, "memory", None), "__dict__", {})
    return bool(item.get("name")) and not item.get("ability_text") and item_key(item, ctx.view.turn) in memory.get("csi_firm", ()) \
        and "counter target" in (_text(getattr(ctx, "catalogue", None), {"name": name}) or "counter target")


def applies(ctx: Any, name: str, item: dict) -> bool:
    """The counter can be aimed at the stack item: the table's scopes, since the frozen roles take a card they do not list for one that
    hits every spell (Spell Snare, Pyroblast)."""
    from ...competitive.specialists import counter_applies
    if beyond(ctx, name, item):
        return False
    if item.get("ability_text"):
        return name in ABILITY_COUNTERS
    if name in COUNTERS or name in COUNTER_BODIES:
        return can_counter(name, str(item.get("name")), getattr(ctx, "catalogue", None))
    return name not in ABILITY_COUNTERS and counter_applies(ctx, name, item)


CHANNEL = re.compile(r"\bchannel \u2014 ((?:\{[^}]+\})+), discard this card")
OR_PAY = re.compile(r"as an additional cost to cast this spell, sacrifice an? ([a-z ]+?) or pay ((?:\{[^}]+\})+)")


def fodder(view: Any, name: str, cat: Any) -> list[Any] | None:
    """Our permanents that can be given up for the spell in place of the mana it also asks for (Louisoix's Sacrifice: a legendary creature
    or {2}); None for a spell without such a choice."""
    m = OR_PAY.search(_text(cat, {"name": name}))
    if m is None:
        return None
    words = set(m.group(1).split())
    return [p for p in view.me.battlefield if words <= {str(x).lower() for k in ("types", "supertypes", "subtypes") for x in ((cat.get(p.name) or p.card or {}).get(k) or [])}]


RATHER = re.compile(r"you may sacrifice an? (nontoken )?(white|blue|black|red|green) creature rather than pay this spell's mana cost")


def stand_in(view: Any, name: str, cat: Any) -> list[Any]:
    """Our creatures that can be given up for this answer instead of its whole mana cost (Flare of Denial: a nontoken blue one). A commander is one
    too, and goes back to the command zone (F-267, tr-r22 ia-seen-14 RogThras row 79: Thrasios, with Transmute Artifact on the stack)."""
    m = RATHER.search(_text(cat, {"name": name}))
    if m is None:
        return []
    colour = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}[m.group(2)]
    return [p for p in view.me.battlefield if p.is_creature and not (m.group(1) and p.is_token) and colour in str((p.card or cat.get(p.name) or {}).get("mana_cost") or "")]


def used_from_hand(c: dict[str, Any]) -> dict[str, Any]:
    """The action for a card that answers from the hand. While our land drop is open a land with a channel is offered as a land, and the bridge plays it
    unless the ability is named."""
    channel = c.get("action") == "land" and any("hannel" in str(a) for a in c.get("playable_abilities") or [])
    return {"choice": choice_key(c), **({"text": "channel"} if channel else {})}


def channel_cost(name: str, cat: Any) -> str:
    """The mana for the channel with which this card answers from the hand (Otawara; of Colossal Skyturtle's two the one that returns a
    creature), or ''."""
    for r in ((cat.get(name) if cat is not None else None) or {}).get("rules") or []:
        m = CHANNEL.search(clean((str(r),))[0])
        if m and effect_of(str(r)) is not None:
            return m.group(1).upper()
    return ""


CHEAPER = re.compile(r"costs \{1\} less to activate for each legendary creature you control")


def channel_price(view: Any, name: str, cat: Any) -> str:
    """``channel_cost`` as it is now: Boseiju's and Otawara's ask {1} less for each legendary creature we control."""
    price = channel_cost(name, cat)
    if not price or not CHEAPER.search(_text(cat, {"name": name})):
        return price
    less = sum(1 for p in view.me.battlefield if p.is_creature and "Legendary" in ((p.card or {}).get("supertypes") or ()))
    return re.sub(r"\{(\d+)\}", lambda m: f"{{{n}}}" if (n := max(0, int(m.group(1)) - less)) else "", price)


def full_cost(view: Any, name: str, cat: Any) -> str:
    """The mana the answer needs: its printed cost, or that of its channel, and what it asks for in place of a sacrifice we have nothing for."""
    printed = channel_price(view, name, cat) or str(((cat.get(name) if cat is not None else None) or {}).get("mana_cost") or "")
    return printed + OR_PAY.search(_text(cat, {"name": name})).group(2).upper() if fodder(view, name, cat) == [] else printed


def runs_already(view: Any, who: str, spell: str) -> bool:
    """Its caster has an engine of a known line complete in play, and the spell only adds another: stopping it stops nothing, and the
    answer is for the spell they win with. Whether the clock wants it stopped is another question (counters.py)."""
    opp = next((o for o in view.opponents if o.name == who), None)
    have = {p.name for p in opp.battlefield} if opp is not None else set()
    return any(len(pieces) >= 2 and set(pieces) <= have for _lid, pieces, _out in combo_lines()) \
        and not any(out == "win" and spell in pieces and set(pieces) <= have | {spell} for _lid, pieces, out in combo_lines())


GROUP = re.compile(r"^tap (two|three|four|five|six) (?:other )?untapped (\w+?)s? you control: add (?:one mana of any (color)|((?:\{[wubrgc]\})+))\.?$")
COUNT = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


def crowd_mana(view: Any) -> list[Any]:
    """The mana of abilities that tap several other permanents of ours and nothing of their own (The Cabbage Merchant: two Foods). The frozen
    mana plan reads only a cost of {T} or of one permanent. Each permanent pays once, and summoning sickness does not matter."""
    from ...competitive.mana import Unit
    out, used = [], set()
    for p in view.me.battlefield:
        for rule in p.rules or (p.card or {}).get("rules") or ():
            m = GROUP.match(re.sub(r"<[^>]+>", "", str(rule)).strip().lower())
            if not m:
                continue
            kind = m.group(2)
            free = [q.id for q in view.me.battlefield if not q.tapped and q.id not in used and (kind == "creature" and q.is_creature
                    or kind in {t.lower() for t in q.subtypes} or q.name.lower() in (kind, f"{kind} token"))]
            made = [frozenset("WUBRG")] if m.group(3) else [frozenset(c.upper()) for c in re.findall(r"\{(\w)\}", m.group(4))]
            for i in range(len(free) // COUNT[m.group(1)]):
                used.update(free[i * COUNT[m.group(1)]:(i + 1) * COUNT[m.group(1)]])
                out += [Unit(p.id, c) for c in made]
    return out


def pool_pays(ctx: Any, st: Any, cost: str) -> bool:
    """What the frozen mana plan leaves out pays it, with the sources still untapped: the mana floating in our pool and ``crowd_mana``."""
    from ...competitive.mana import _pay_from, _symbols_to_units, parse_cost
    pool = Counter(next((b.get("mana_pool") for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("name") == ctx.view.me.name), None) or {})
    units = [u for k, n in pool.items() for u in _symbols_to_units("pool", f"{{{k}}}" * int(n or 0))] + crowd_mana(ctx.view)
    return bool(units) and _pay_from(st.mana.units() + units, parse_cost(cost)) is not None


def copy_stops(ctx: Any, item: dict) -> bool:
    """A copy of the opposing spell, aimed at that spell, counters it: an instant or sorcery that counters outright and can hit itself."""
    name = str(item.get("name"))
    card = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
    return name in COUNTERS and not item.get("ability_text") and bool({"Instant", "Sorcery"} & set(card.get("types") or ())) and "unless its controller pays" not in _text(ctx.catalogue, item) \
        and "spell can't be countered" not in _text(ctx.catalogue, item) and can_counter(name, name, ctx.catalogue)


def _pitches_a_piece(ctx: Any, name: str, free: str) -> bool:
    """A blue card is there to exile for it, though only pieces of a line of ours (the frozen check keeps those)."""
    blue = sum(1 for h in ctx.view.hand if h.name != name and not h.is_land and is_blue(h.card))
    return free == "pitch" and blue >= 1 and ctx.view.me.life > 1 or free == "pitch_off_turn" and blue >= 1 and not ctx.view.my_turn or free == "pitch2" and blue >= 2


def sprung(ctx: Any) -> bool:
    """An offered trap is offered for its condition, three spells of one opponent, and not for mana that cannot pay for it: the engine counts what
    Lion's Eye Diamond would make, and its cost is the hand (F-011, tr-v9 ia-seen-04 RogSi row 105: two spells, undone, and Daze went after it)."""
    seen = getattr(getattr(getattr(ctx.memory.__dict__.get("csi_spec"), "interact", None), "ledger", None), "cast_now", None)
    return seen is not None and seen(ctx.view) >= 3 or not any(
        not p.tapped and any(re.search(r"discard your hand[^:]*:\s*add\b", str(r), re.I) for r in p.rules or ()) for p in ctx.view.me.battlefield)


def answer_options(ctx: Any, item: dict, win_this_turn: bool, pieces: bool = False) -> list[tuple[dict, str, str]]:
    """(choice, card, how) for every offered cast that answers the opposing stack `item`, best first: counters whose
    scope covers it, bounce-as-counter (Sink into Stupor), theft (Commandeer) and redirects of a spell with a target
    (Misdirection: a single one, Deflecting Swat). Card knowledge is the competitive role table (roles.COUNTERS and
    REDIRECTS: scope, free alternative, cost) and its payability check (counter_castable: the seat's untapped mana,
    a pitch card, the commander out, life); the engine's offer is the legality check. Pact of Negation only when the
    win completes this turn or its upkeep is payable now (the competitive rule). ``pieces``: with no other way, a card of a line of ours may
    be exiled for it ("piece")."""
    from ...competitive.mana import parse_cost
    from ...competitive.roles import role_of
    from ...competitive.specialists import counter_castable
    st = getattr(ctx, "cedh", None)
    if st is None:
        return []
    cat = getattr(ctx, "catalogue", None)
    out = []
    for c in ctx.choices:
        if c.get("action") != "cast":
            continue
        cn = str(c.get("name") or "")
        role = role_of(cn, cat)
        if is_counter(cn, cat):
            if not applies(ctx, cn, item) or not item.get("ability_text") and "spell can't be countered" in _text(cat, item) \
                    and not can_counter(cn, str(item.get("name")), cat):
                continue
        elif cn in COPIES:
            if not copy_stops(ctx, item):
                continue
        elif role.adviser == "redirect":
            n = len(item.get("targets") or [])
            if role.get("body") or not n or n > 1 and "single target" in _text(cat, {"name": cn}):
                continue                    # Spellskite's cast is a body; Misdirection needs a single target, Deflecting Swat takes any number
            if item.get("ability_text") and not turns_abilities(cn, cat):
                continue                    # Misdirection turns spells only
        else:
            continue
        ok, how = counter_castable(ctx, st, cn)
        if ok and how == "pitch" and (own_pieces.pitch_takes_a_piece(ctx, cn) or sum(1 for h in ctx.view.hand if h.name != cn and not h.is_land and is_blue(h.card))
                                      < (2 if role.get("free") == "pitch2" else 1)):
            ok, how = False, ""             # as counter_castable does by the lines of the four older decks
        if spare_land(ctx.view, cn):
            ok, how = True, "land"          # payable with mana too: the prompt that follows takes the land
        if not ok and pool_pays(ctx, st, role.get("cost") or (cat.get(cn) or {}).get("mana_cost") or "{9}"):
            ok, how = True, "mana"
        if not ok and fodder(ctx.view, cn, cat) and st.mana.can_pay(parse_cost((cat.get(cn) or {}).get("mana_cost") or "{9}")):
            ok, how = True, "sacrifice"     # its printed cost is there, and a legendary creature stands in for the rest
        if not ok and stand_in(ctx.view, cn, cat):
            ok, how = True, "sacrifice"     # a commander too, which counter_castable leaves out
        if not ok and cn in COPIES:
            ok, how = True, "sacrifice"     # offered without the mana for it: a red creature of ours pays
        if not ok and role.get("free") == "trap" and sprung(ctx):
            ok, how = True, "free"          # offered without the mana for it: its own condition holds (the caster's third spell)
        if not ok and "evoke" in _text(cat, {"name": cn}) and any(h.name != cn and is_blue(h.card) and not h.is_land for h in ctx.view.hand):
            ok, how = True, "evoke"
        if not ok and pieces and role.get("free") == "phyrexian" and int(ctx.view.me.life or 0) > 2:
            ok, how = True, "life"          # what we save by keeping two life is nothing beside a game that ends now
        if not ok and pieces and _pitches_a_piece(ctx, cn, str(role.get("free"))):
            ok, how = True, "piece"
        if not ok:
            continue
        if how == "pact" and not win_this_turn and not st.mana.can_pay(parse_cost(role.get("upkeep", "{3}{U}{U}"))):
            continue
        cost = float(parse_cost(role.get("cost", "")).total) if how == "mana" else 0.0
        if how == "mana" and free_now(ctx, cn):
            how, cost = "free", 0.0         # payable either way: the prompt that follows takes the free one
        out.append((_HOW_ORDER.get(how, 9), cost, cn, c, how))
    out.sort(key=lambda t: (t[0], t[1], t[2]))
    out = [o for o in out if o[4] != "piece"] or out
    return [(c, cn, how) for _o, _cost, cn, c, how in out]


def takes_attacker(name: str, cat: Any) -> bool:
    """An instant answer to a creature that attacks: of the list, or by what the card says (tr-r20 ia-fresh-04 row 223: This Town Ain't Big
    Enough and the mana for it, and a 16/16 Orc Army was let through)."""
    if name in COMBAT_ANSWERS:
        return True
    from .aim import card_effect
    e = card_effect(name, cat, hand=True)
    return e is not None and not e.damage and e.max_mv is None and "if it's blue" not in _text(cat, {"name": name}) and "blue" not in e.kinds and \
        ("creature" in e.kinds and "noncreature" not in e.kinds or "permanent" in e.kinds)


def price(name: str, how: str, rules: str = "") -> float:
    """What spending this answer costs us, in the clock's pressure: what it could still stop, and what else is paid for it."""
    kinds = COUNTERS.get(name) or COUNTER_BODIES.get(name) or ()
    narrow = [NARROW[k] for k in kinds if k in NARROW]
    if not kinds and (name in ABILITY_COUNTERS or name in COPIES):
        narrow = [NARROW["Instant"]]
    cards = 2 if "exile two blue cards" in rules else 1 if "exile a blue card" in rules else 0
    return (max(narrow) if narrow else PRICE) + PITCHED * cards * (how in ("pitch", "free", "evoke", "piece")) + UPKEEP * (how == "pact") + LAND * (how == "land") + PITCHED * (how == "sacrifice" and (name in COPIES or OR_PAY.search(rules.lower()) is not None)) \
        + GIFT * ("its controller creates two treasure" in rules)


def still_to_come(name: str, how: str, rules: str, wide: int) -> float:
    """What a spell that does not win this turn has to be worth for this answer; ``wide``: the other answers in the hand that hit nearly
    everything."""
    kinds = COUNTERS.get(name) or COUNTER_BODIES.get(name) or ("Instant",)
    narrow = [STILL_NARROW[k] for k in kinds if k in STILL_NARROW and not ("Sorcery" in kinds and k == "Instant")]
    return (max(narrow) if narrow else STILL_MANY if wide + 1 >= MANY else STILL) + price(name, how, rules) - price(name, "")


def payable_tax(ctx: Any, name: str, item: dict) -> bool:
    """The answer only taxes, and the spell's caster has the mana for it now."""
    return tax_share(ctx, name, item) < 1.0


EASY = 4                         # mana left with which a turn goes on as if the tax had not been
VAIN = 0.01                      # the share of a tax that its payer hardly feels


def open_mana(ctx: Any, p: Any) -> int:
    """What their untapped sources give, and what floats: a land counts for all it makes (Gaea's Cradle), an artifact for nothing while a lock stops its
    abilities (Collector Ouphe)."""
    shut = "artifact" in clock._locked(ctx.view)
    here = {str(x.id) for x in p.battlefield if not x.tapped and (x.is_land or not (shut and "Artifact" in ((x.card or {}).get("types") or ())))}
    makes = {q.id: n for n, q in clock.produced(clock.seat_of(p, ctx.catalogue)) if q.land}
    raw = next((b for b in (getattr(getattr(ctx, "req", None), "observation", None) or {}).get("board") or [] if b.get("name") == getattr(p, "name", None)), {})
    return sum(int(n or 0) for n in (raw.get("mana_pool") or {}).values()) + sum(max(int(makes.get(str(x.id), 0)), _untapped_mana(SimpleNamespace(battlefield=[x]))) for x in p.battlefield if str(x.id) in here)


def taxed(ctx: Any, name: str, opp: Any) -> tuple[int, int] | None:
    """(the tax an answer asks of this opponent, a storm's copies counted, the mana they have open for it), or None: it asks for none."""
    text = _text(ctx.catalogue, {"name": name})
    m = re.search(r"unless its controller pays \{(\d+)\}", text)
    if m is None or opp is None:
        return None
    turn, active, cast = ctx.memory.__dict__.get("csi_storm") or (None, "", 0)
    copies = 1 + (max(cast if (turn, active) == (ctx.view.turn, ctx.view.active_player) else 0,
                      sum(1 for it in ctx.view.stack or [] if not it.get("ability_text"))) if "storm" in text.lower() else 0)
    return int(m.group(1)) * copies, open_mana(ctx, opp)


def simply_paid(ctx: Any, name: str, opp: Any) -> bool:
    """The answer only taxes, and this opponent pays it and goes on with the turn as if nothing had been asked. Such a card stops no win: it is not
    searched for, and holding it is no reason not to search (F-068, tr-r24 ia-seen-02 RogSi row 219: Demonic Consultation for Daze at nine mana)."""
    t = taxed(ctx, name, opp)
    return t is not None and t[1] - t[0] >= EASY


def tax_share(ctx: Any, name: str, item: dict) -> float:
    """How much of stopping the spell this answer does: all of it, or the part of its caster's open mana that a tax takes (Flusterstorm:
    once more for every spell before it). A tax that is paid leaves less for the turn, and for the next player's answer."""
    who = item.get("controller") or item.get("owner")
    t = taxed(ctx, name, next((o for o in ctx.view.opponents if o.name == who), None))
    if t is None:
        return 1.0
    tax, mana = t
    # with as much left as it takes it is simply paid (F-078, tr-r22 ia-seen-04 RogSi row 240: Flusterstorm for two at Gamble, nine sources open)
    return VAIN if "storm" in _text(ctx.catalogue, {"name": name}).lower() and mana >= 2 * tax and mana - tax >= EASY else min(1.0, tax / (mana + 1))


def storm_share(ctx: Any, item: dict) -> float:
    """How much of a storm spell goes with the original while its copies are still to come (or lie beside it): one part of them all. Of a
    tax everything, where whoever it is aimed at can pay what the copies ask, and else nothing: one of them is enough."""
    text = _text(ctx.catalogue, {"name": item.get("name")}).lower()
    if item.get("ability_text") or not re.search(r"(?:^|[|\n ])storm\b", text):
        return 1.0
    name, stack = item.get("name"), list(ctx.view.stack or [])
    copies = sum(1 for it in stack if it is not item and it.get("name") == name and not it.get("ability_text"))
    if any(str(it.get("ability_text") or "").lower().startswith("storm") and name in (it.get("source_card"), it.get("name")) for it in stack):
        turn, active, cast = ctx.memory.__dict__.get("csi_storm") or (None, "", 0)
        below = next((i for i, it in enumerate(stack) if it is item), 0)
        copies += max(cast - 1 if (turn, active) == (ctx.view.turn, ctx.view.active_player) else 0,
                      sum(1 for it in stack[:below] if not it.get("ability_text")))
    m = re.search(r"unless its controller pays \{(\d+)\}", text)
    if m is not None:
        aimed = next((it for it in stack if not it.get("ability_text") and names_target(item, str(it.get("name")))), None)
        payer = ctx.view.me if aimed is None or _ours_item(ctx, aimed) else next(
            (o for o in ctx.view.opponents if o.name == (aimed.get("controller") or aimed.get("owner"))), ctx.view.me)
        return 1.0 if open_mana(ctx, payer) >= copies * int(m.group(1)) else 0.0
    return 1.0 / (1 + copies)


def held_answers(view: Any) -> list[str]:
    return sorted({h.name for h in view.hand if stops_spells(h.name) or h.name in ABILITY_COUNTERS or h.name in ENGINE_ANSWERS
                   or h.name in COMMANDER_FREE or h.name in COMBAT_ANSWERS})


TRAP = "Mindbreak Trap"            # free only against the third spell of a turn: until then it stands for its mana


def mana_answers(view: Any) -> list[str]:
    """Held answers that need mana now: those conserve keeps mana up for. Free ones (Pact, a commander-free card with
    our commander out, Force of Will with another blue card to pitch) need none."""
    names = [h.name for h in view.hand]
    commander_out = any(p.is_commander for p in view.me.battlefield) or any(
        p.name in (view.me.commanders or []) for p in view.me.battlefield)
    out = []
    for n in held_answers(view):
        if spare_land(view, n):
            continue                  # it needs none itself, and only taxes: the others may still want theirs
        if n in FREE_ANSWERS and n != TRAP or (n in COMMANDER_FREE and commander_out):
            return []                 # a free answer is held: no mana needs keeping
        if sum(1 for x in names if x != n and _blue(x, view)) >= {"Force of Will": 1, "Commandeer": 2}.get(n, 99):
            return []
        if n == "Flare of Denial" and any(p.is_creature and not p.is_token and is_blue(p.card) for p in view.me.battlefield):
            return []
        if n in COUNTERS:
            out.append(n)
    return out


def _blue(name: str, view: Any) -> bool:
    for h in view.hand:
        if h.name == name:
            return is_blue(h.card) if parts.on("card_facts") else "U" in str(h.mana_cost or "")
    return False


# what a recommendation is for (the controller's record)
STOP, DISRUPT, AIM = "stop a win", "disrupt", "aim an answer"


def needed_land(ctx: Any, name: str) -> bool:
    """A land in hand (Otawara) we still need as a land: worth more than a shield of theirs that nothing wins with yet."""
    def land(n: str) -> bool:
        return "Land" in ((ctx.catalogue.get(n) or {}).get("types") or [])
    v = ctx.view
    return land(name) and (sum(1 for p in v.me.battlefield if p.is_land) < 3
                           or bool(v.my_turn) and not int(v.land_drops_used or 0) and sum(1 for h in v.hand if land(h.name)) <= 1)


class Answers:
    """The part's answers; ``self.rec`` is Interaction's."""

    @staticmethod
    def place(ctx: Any, item: dict) -> int:
        """Where the item lies on the stack, for the note of what an answer is cast at (``at``): two spells may have one name."""
        return place_of(item, list(ctx.view.stack or []))

    @staticmethod
    def spell_called(ctx: Any, name: str) -> dict:
        """The opposing spell of this name that nobody's answer stands against, the topmost first; else the topmost."""
        stack = list(ctx.view.stack or [])
        at = [i for i in reversed(range(len(stack))) if str(stack[i].get("name")) == name and not _ours_item(ctx, stack[i])]
        return stack[next((i for i in at if not handled(i, stack)), at[0])] if at else {}

    @staticmethod
    def meant_at(mem: dict, stack: list[dict], ids: dict[str, int]) -> int:
        """Where the spell lies that this answer was cast at (note_answer), -1 when it has left: by its id once that is known, else by its place
        under the answer, which nothing changes until the answer is aimed."""
        if mem.get("id") in ids:
            return ids[mem["id"]]
        at = int(mem.get("at", -1))
        if 0 <= at < len(stack) and str(stack[at].get("name")) == mem["target"]:
            return at
        return next((i for i in reversed(range(len(stack))) if str(stack[i].get("name")) == mem["target"]), -1)

    def beaten_to_it(self, ctx: Any, name: str) -> bool:
        """Another opponent is about to win and comes before this one: our answer is for them, not for this one's shield."""
        race = self._race(ctx)
        own = next((c.turns for o, _s, c in race if o.name == name), 99.0)
        return bool(race) and race[0][2].turns < min(own, clock.NEAR)

    def stop_win(self, ctx: Context) -> list[Recommendation]:
        """Stop a win: counter the opposing spell on the stack that wins or completes a known line (level 2: above
        the staple layer's reservation of the counter for our own line). Pact of Negation last: its upkeep cost
        loses us the game unless paid. With an opposing engine assembled on the battlefield (Kinnan and Basalt
        Monolith), bounce or remove a piece."""
        st = getattr(ctx, "csi_strategy", None)
        if st is None or st.name not in ("disrupt", "conserve"):
            return self.stop_combo(ctx)
        cat = getattr(ctx, "catalogue", None)
        out: list[Recommendation] = []
        if st.name == "disrupt" and not st.threats[0].on_stack:
            return self.stop_combat(ctx, st) or self.stop_combo(ctx)         # an attack: no counter at a spell changes it
        if st.name == "disrupt":
            t = st.threats[0]
            if self.enough(ctx, t.target, t.score >= 1.0):
                return []
            item = self.spell_called(ctx, t.target)
            if t.score < 1.0 and runs_already(ctx.view, t.opponent, t.target):
                return []
            hows = {cn: how for _c, cn, how in answer_options(ctx, item, False)} if item else {}
            ranked = sorted((c for c in ctx.choices if c.get("action") == "cast" and can_counter(_name(c), t.target, cat) and not beyond(ctx, _name(c), item)),
                            key=lambda c: (_name(c) == "Pact of Negation", payable_tax(ctx, _name(c), item),
                                           price(_name(c), hows.get(_name(c), "mana"), _text(cat, c)), _name(c)))
            for i, c in enumerate(ranked):
                out.append(self.rec({"choice": choice_key(c)}, 500.0 - i, f"stop a win: {t.opponent}'s {t.why}: counter "
                                    f"{t.target} with {_name(c)}", purpose=STOP, csi_level=2, target=t.target, at=self.place(ctx, item)))
            if out:
                ctx.memory.__dict__["csi_counter_target"] = (ctx.view.turn, t.target)
                return out
            return self.stop_combo(ctx)
        shield = next((t for t in st.threats if t.why.startswith("shield:") and t.score >= 0.8), None)
        if shield is not None and str(ctx.view.active_player or "") != shield.opponent and not self.beaten_to_it(ctx, shield.opponent):
            # bounce or remove the shield now: on its owner's turn nothing of ours can be cast
            for c in ctx.choices:
                if c.get("action") in ("cast", "activate") and self._opens(ctx, _name(c)) and not needed_land(ctx, _name(c)) \
                        and self._takes(ctx, _name(c), shield.opponent, shield.target):
                    ctx.memory.__dict__["csi_shield_target"] = (ctx.view.turn, shield.opponent, shield.target)
                    out.append(self.rec({"choice": choice_key(c)}, 380.0, f"disrupt: {shield.opponent}'s {shield.why}: "
                                        f"{_name(c)} at {shield.target} before their turn", purpose=STOP, csi_level=2))
                    break
            if out:
                return out
        engine = next((t for t in st.threats if t.score >= 1.0 and not t.on_stack), None)
        if engine is not None:
            for c in ctx.choices:
                if c.get("action") in ("cast", "activate") and _name(c) in ENGINE_ANSWERS and self._reaches(ctx, _name(c), engine) \
                        and not self.comes_again(ctx, _name(c), engine.opponent):
                    ctx.memory.__dict__["csi_engine_target"] = (ctx.view.turn, engine.opponent, engine.why)
                    out.append(self.rec({"choice": choice_key(c)}, 400.0, f"stop a win: {engine.opponent}'s {engine.why}: "
                                        f"{_name(c)} at a piece", purpose=STOP, csi_level=2))
                    break
        return out

    def _reaches(self, ctx: Context, name: str, engine: Any) -> bool:
        """The answer can hit a piece of the engine on its owner's side (Snapback: a creature, and a Breach loop has none)."""
        e = card_effect(name, getattr(ctx, "catalogue", None), hand=True)
        pieces = next((pc for i, pc, _o in combo_lines() if i == engine.why.split()[0]), None)
        opp = next((o for o in ctx.view.opponents if o.name == engine.opponent), None)
        return e is None or pieces is None or opp is None or any(p.name in pieces and may_hit(e, p) for p in opp.battlefield)

    @staticmethod
    def _takes(ctx: Context, name: str, who: str, what: str) -> bool:
        """The answer's words allow this permanent (F-068, tr-r21 ia-seen-15 Sisay row 44: Boseiju, Who Endures at Voice of Victory, a creature)."""
        e = card_effect(name, ctx.catalogue, hand=True) or card_effect(name, ctx.catalogue)
        return e is None or any(p.name == what and may_hit(e, p) for o in ctx.view.opponents if o.name == who for p in o.battlefield)

    @staticmethod
    def _removes(ctx: Context, name: str) -> bool:
        """An answer from the hand to a permanent: the tables, or its own words at instant speed (F-270, tr-v9 ia-seen-03 Kinnan row 211: Into
        the Flood Maw was in neither table, and Grand Abolisher stayed in play while a set-up took the mana)."""
        e = card_effect(name, ctx.catalogue, hand=True)
        return name in ENGINE_ANSWERS or name in COMBAT_ANSWERS or e is not None and not e.damage

    def _opens(self, ctx: Context, name: str) -> bool:
        """The answer is worth it at a shield. One that the tables do not list and that only returns it is where another card of our hand can stop a
        spell on their turn: the shield is cast again, and until it resolves that card works; without one nothing is gained (tr-r16 ia-fresh-03
        row 39: This Town Ain't Big Enough at Voice of Victory on turn 2, beside Boseiju and a sorcery)."""
        e = card_effect(name, ctx.catalogue, hand=True)
        return self._removes(ctx, name) and (name in ENGINE_ANSWERS or name in COMBAT_ANSWERS or e.to != clock.HAND or any(h.name != name and stops_spells(h.name) for h in ctx.view.hand))

    def enough(self, ctx: Context, spell: str, wins: bool) -> bool:
        """An answer already stands against every such spell. One that wins as it resolves gets a second while an opponent
        can still answer our first."""
        stack = list(ctx.view.stack or [])
        mine = {i for i, it in enumerate(stack) if _ours_item(ctx, it)}
        at = [i for i, it in enumerate(stack) if i not in mine and not it.get("ability_text") and str(it.get("name")) == spell]
        if not at or not all(handled(i, stack) for i in at):
            return False
        return not (wins and responders(ctx.view, ctx.memory.__dict__.get("csi_opp_spells")))

    def stop_combat(self, ctx: Context, st) -> list[Recommendation]:
        """Combat lethal at us: cast or activate an answer to a creature (Chain of Vapor, Snapback, Otawara, Pongify,
        Dismember, Cyclonic Rift ...), level 2, aimed (by stop_target) at the biggest attacker. Cast once the
        attack is declared where we can (the attacker leaves combat); before combat only when the threat is the
        board (0.9)."""
        t = st.threats[0]
        if t.score < 1.0 and not ctx.view.precombat:
            return []
        out = []
        can = [c for c in ctx.choices if c.get("action") in ("cast", "activate") and takes_attacker(_name(c), ctx.catalogue)]
        spared = self._survives(ctx, t.opponent, len({_name(c) for c in can}))
        for c in can:
            if spared or WIDER.search(" ".join(str(r) for r in (ctx.catalogue.get(_name(c)) or {}).get("rules") or [])):
                ctx.memory.__dict__["csi_combat_target"] = (ctx.view.turn, t.opponent)
                out.append(self.rec({"choice": choice_key(c)}, 400.0 - len(out), f"stop a win: {t.opponent}'s {t.why}: "
                                    f"{_name(c)} at {t.target}", purpose=STOP, csi_level=2))
        return out

    @staticmethod
    def _survives(ctx: Context, who: str, k: int) -> bool:
        """We live through the attack with ``k`` of its creatures gone (tr-v9 ia-fresh-05 s2 rows 381, 383: Into the Flood Maw at one of 43 attackers, with
        2246 damage against 23 life). One that gives the others haste takes them along."""
        from .brink import deadly
        v = ctx.view
        opp = next((o for o in v.opponents if o.name == who), None)
        if opp is None or not k:
            return True
        # once its damage is dealt the attack to live through is their next one (tr-r20 ia-seen-08 Kinnan: six life left, and a 13/13 comes again)
        dealt = v.step in ("COMBAT_DAMAGE", "END_COMBAT")
        at_us = set() if dealt else {str(a.get("id")) for g in v.combat or [] if str(g.get("defending")) == v.me.name and not g.get("blocked") for a in g.get("attackers") or []}
        crs = [p for p in opp.battlefield if p.is_creature and (str(p.id) in at_us if at_us else not p.has("defender") and (dealt or not p.tapped and (
            not p.summoning_sick or p.has("haste"))))]
        ours = [] if at_us else [p for p in v.me.battlefield if p.is_creature and (dealt or not p.tapped)]
        if not at_us and not dealt and any(HASTENS.search(str(r)) for p in crs for r in p.rules or []):
            crs = [p for p in crs if not p.summoning_sick]
        crs.sort(key=lambda p: -int(p.power or 0))
        life = int(v.me.life or 0)
        return not deadly(v.me.name, life, crs[k:], ours) or any(not deadly(v.me.name, life, [q for q in crs if q is not p], ours) for p in crs)

    def stop_combo(self, ctx: Context) -> list[Recommendation]:
        """Counter an opposing spell that completes a visible combination (interaction.py). Level 2: it overrides
        the staple layer's reservation of the counter for our own line and the guard on pitching a combo piece."""
        found = opposing_combo_on_stack(ctx.view)
        if not found:
            return []
        spell, owner, lid = found
        if self.enough(ctx, spell, False) or runs_already(ctx.view, owner, spell):
            return []
        item = self.spell_called(ctx, spell)
        cat = getattr(ctx, "catalogue", None)
        out = []
        for c in ctx.choices:
            n = _name(c)
            if can_counter(n, spell, cat) and not beyond(ctx, n, item):
                out.append(self.rec({"choice": choice_key(c)}, 500.0 - len(out),
                                    f"stop {owner}'s {lid}: counter {spell} with {n}", purpose=STOP, csi_level=2, target=spell, at=self.place(ctx, item)))
        if out:
            ctx.memory.__dict__["csi_counter_target"] = (ctx.view.turn, spell)
        return out

    # how much a card helps an opponent's win when it reaches their hand (an opponent's Intuition makes us choose)
    TUTORS = frozenset({"Demonic Tutor", "Vampiric Tutor", "Imperial Seal", "Diabolic Intent", "Mystical Tutor",
                        "Gamble", "Intuition", "Gifts Ungiven", "Beseech the Mirror", "Tainted Pact", "Wishclaw Talisman",
                        "Green Sun's Zenith", "Chord of Calling", "Eladamri's Call", "Worldly Tutor", "Enlightened Tutor"})

    def danger(self, name: str) -> int:
        if name == ORACLE:
            return 10
        if name in LIBRARY_EXILERS or name in ("Underworld Breach", "Brain Freeze"):
            return 9
        if name in SHIELDS or any(name in pc for _i, pc, _o in combo_lines()):
            return 8
        if name in self.TUTORS or name == "Lion's Eye Diamond":
            return 6
        if stops_spells(name):
            return 5
        return 1

    # -- targets ----------------------------------------------------------------------------------------
    def answer_target(self, ctx: Context) -> list[Recommendation]:
        """The target of an answer cast for a stack object (note_answer): that object (tr-r02 g01-3c87
        row 323: Sink into Stupor cast at Commandeer took Kinnan, Bonder Prodigy, a battlefield permanent, from the
        reference's danger ranking). Every pilot (csi-001 and csi-001-basic), counters, bounce-as-counter and theft
        alike. A redirect (Misdirection, Deflecting Swat) takes the spell first, then, at its resolution prompt, a new
        target that is neither ours nor that spell's old one, else one whose loss costs nothing: the redirect itself, which
        leaves the stack as it resolves, or another answer of ours. A choice another answer of ours already covers is left
        to counter_target."""
        if hit := self.ability_target(ctx) or self.grave_target(ctx) or self.taken_counter(ctx):
            return hit
        mem, stack = ctx.memory.__dict__.get("csi_answer_intent"), list(ctx.view.stack or [])         # top last
        if not mem or mem.get("turn") != ctx.view.turn or stack and mem["card"] != str(stack[-1].get("name")):
            card = str(stack[-1].get("name")) if stack and _ours_item(ctx, stack[-1]) and not stack[-1].get("ability_text") else ""
            if card and "any number of target spells" in self._rules(ctx, card).lower():
                return self.more_spells(ctx, card, stack)               # whoever chose to cast it: an ally's answer is left alone
        if not mem or mem.get("turn") != ctx.view.turn:
            return []
        top = next((it for it in reversed(stack) if _ours_item(ctx, it) and str(it.get("name")) == mem["card"]), None)
        if top is None or top is not stack[-1] or str(getattr(ctx.req, "message", "") or "").startswith("Pick triggered ability"):
            return []                       # the prompt is another spell's (tr-r21 ia-fresh-02 BlueFarm, played on: branch-v13-f200 row 596, our Gamble
            #                                 above Redirect Lightning took Ad Nauseam as its "new target"), or asks for the order of our triggers
        mine = {str(p.id) for p in ctx.view.me.battlefield}
        tname = mem["target"]
        many = "any number of target spells" in self._rules(ctx, mem["card"]).lower()
        ids = spell_ids(ctx)
        at = self.meant_at(mem, stack, ids)
        if not top.get("targets") and not mem.get("picked"):
            covered = {str(tg.get("id")) for it in stack if it is not top and _ours_item(ctx, it)
                       for tg in it.get("targets") or []}
            cands = [c for c in ctx.choices if _name(c) == tname and str(choice_key(c)) not in covered
                     and str(choice_key(c)) not in mine]
            if not cands:
                return self.more_spells(ctx, mem["card"], stack) if many else []
            # the very spell, where the engine's ids tell it from another of its name (tr-v9 ia-seen-09 RogSi row 163: Deflecting Swat was for the Force
            # of Will that guarded Sevinne's Reclamation and took the one that was to stop it); else the stack object over a permanent of the same
            # name (a spell is offered as 'card' or 'spell')
            c = min(cands, key=lambda c: (ids.get(str(choice_key(c)), at) != at, c.get("target_type") == "permanent", ctx.choices.index(c)))
            mem["picked"], mem["id"] = True, str(choice_key(c))
            return [self.rec({"choice": choice_key(c)}, 800.0, f"{mem['card']} at {tname}: the stack object it was "
                             "cast for", purpose=AIM, csi_level=2)]
        if many:
            return self.more_spells(ctx, mem["card"], stack)
        if mem.get("copy") and (mem.get("picked") or top.get("targets")):
            # the copy is ours: it takes the spell it was copied from
            return [self.rec({"choice": choice_key(c)}, 800.0, f"the copy {mem['card']} makes counters {tname} itself", purpose=AIM, csi_level=2)
                    for c in sorted(ctx.choices, key=lambda c: ids.get(str(choice_key(c)), at) != at) if _name(c) == tname and str(choice_key(c)) not in mine][:1]
        if mem.get("redirect") and (mem.get("picked") or top.get("targets")) \
                and not {str(choice_key(c)) for c in ctx.choices} & {str(h.id) for h in ctx.view.hand}:
            if there := self.new_target(ctx, mem["card"], tname):
                return there
            # the redirect's new target: never ours, never the old target (our spell), an opponent's object first
            ours = {str(it.get("name")) for it in stack if _ours_item(ctx, it)}
            was = stack[at].get("targets") or [] if at >= 0 else []
            old, gone = {_plain(tg) for tg in was}, {str(tg.get("id")) for tg in was}

            def free(c: dict) -> bool:
                """Neither ours nor the spell itself nor what it is aimed at: by the ids where they are known, else by name."""
                key = str(choice_key(c))
                if key in ids:
                    return ids[key] != at and key not in gone and not _ours_item(ctx, stack[ids[key]])
                return key not in mine | gone and _name(c) not in ours | old | {tname}
            cands = [c for c in ctx.choices if free(c) and not str(_name(c)).endswith("(you)") and _name(c) != ctx.view.me.name]
            if not cands:
                spare = [mem["card"]] + sorted(n for n in ours if stops_spells(n) and n != mem["card"])
                own = sorted((c for c in ctx.choices if _name(c) in spare and _name(c) not in old and str(choice_key(c)) not in mine),
                             key=lambda c: spare.index(_name(c)))
                return [self.rec({"choice": choice_key(c)}, 800.0, f"{mem['card']}: new target {_name(c)} (ours, nothing is lost)",
                                 purpose=AIM, csi_level=2) for c in own[:1]]
            e = card_effect(tname, ctx.catalogue)
            worth = self._values(ctx, e.to) if e is not None else {}
            # the first of the best, and what an answer may guard before the answer itself
            c = max(cands, key=lambda c: (worth.get(str(choice_key(c)), 0.0), str(choice_key(c)) not in ids or not stops_spells(_name(c))))
            return [self.rec({"choice": choice_key(c)}, 800.0, f"{mem['card']}: new target {_name(c)} (not ours)",
                             purpose=AIM, csi_level=2)]
        return []

    def taken_counter(self, ctx: Context) -> list[Recommendation]:
        """A counterspell our theft (Commandeer) took gets a new target as the theft resolves: a spell of theirs, else the theft itself, which leaves
        the stack. With none chosen it kept its old one, and our own Force of Will countered our own Mox Amber (tr-j3 ia-fresh-14 Kinnan row 424). A
        theft that was taken may stay on our spell: we gain control of what is ours."""
        stack = list(ctx.view.stack or [])          # top last
        if ctx.kind != "target" or not stack or not _ours_item(ctx, stack[-1]) or not THEFT.search(self._rules(ctx, str(stack[-1].get("name"))).lower()):
            return []
        top = str(stack[-1].get("name"))
        got = next((str(it.get("name")) for it in reversed(stack[:-1]) if _ours_item(ctx, it) and not it.get("ability_text") and it.get("targets")
                    and names_target(stack[-1], str(it.get("name")))), "")
        if not is_counter(got, ctx.catalogue) or THEFT.search(self._rules(ctx, got).lower()):
            return []
        from ...competitive.specialists import danger_of
        ours = {str(it.get("name")) for it in stack if _ours_item(ctx, it)}
        theirs = sorted((str(it.get("name")) for it in reversed(stack) if not _ours_item(ctx, it) and not it.get("ability_text")), key=lambda n: danger_of(n, ctx), reverse=True)
        for n in [x for x in theirs if x not in ours] + [top]:
            if (c := next((c for c in ctx.choices if _name(c) == n), None)) is not None:
                return [self.rec({"choice": choice_key(c)}, 800.0, f"{got}, taken by {top}: new target {n}" + (" (ours, nothing is lost)" if n == top else ""),
                                 purpose=AIM, csi_level=2)]
        return []

    def more_spells(self, ctx: Context, card: str, stack: list[dict]) -> list[Recommendation]:
        """The next target of an answer that takes any number of spells (Mindbreak Trap): every opposing spell, but not another player's
        answer to a spell that is not ours, which is on our side of this fight (tr-r18 ia-seen-01 Hashaton row 523)."""
        def who(it: dict) -> str:
            return str(it.get("controller") or it.get("owner"))

        def helps(it: dict) -> bool:
            return any(who(o) != who(it) and not _ours_item(ctx, o) and names_target(it, str(o.get("name"))) for o in stack if not o.get("ability_text"))
        theirs = [it for it in stack if not it.get("ability_text") and not _ours_item(ctx, it)]
        ids = spell_ids(ctx)
        for c in ctx.choices:
            known = ids.get(str(choice_key(c)))
            named = [it for it in theirs if str(it.get("name")) == _name(c) and (known is None or it is stack[known])]
            if named and not all(helps(it) for it in named):
                return [self.rec({"choice": choice_key(c)}, 800.0, f"{card} takes {_name(c)} too", purpose=AIM, csi_level=2)]
        return [self.rec({"choice": "no"}, 800.0, f"{card}: what is left is ours or answers the same spells", purpose=AIM, csi_level=2)]

    def tax_in_vain(self, ctx: Context) -> list[Recommendation]:
        """A counterspell asks a tax for a spell of ours, and what else is aimed at that spell asks more than we have, or asks nothing and counters it:
        the tax saves nothing, and the mana stays for another answer (F-078, tr-r21 ia-seen-11 Sisay row 64: {1} for the first of four copies
        of Flusterstorm, then none for Silence on the winner's turn)."""
        stack = list(ctx.view.stack or [])
        m = PAY.match(str(ctx.req.message or "")) if ctx.kind == "ask" and stack else None
        if self.player.goldfish or not m or _ours_item(ctx, stack[-1]) or not TAXES.search(self._rules(ctx, str(stack[-1].get("name"))).lower()):
            return []
        spell = next((str(it.get("name")) for it in reversed(stack) if _ours_item(ctx, it) and not it.get("ability_text") and names_target(stack[-1], str(it.get("name")))), "")
        state = self.player._plan_state(ctx)
        if not spell or state is None:
            return []
        need, lost = int(m.group(1)), ""
        for i, it in enumerate(stack[:-1]):
            if _ours_item(ctx, it) or it.get("ability_text") or not names_target(it, spell) or not stops_spells(str(it.get("name"))) or handled(i, stack):
                continue
            tax = TAXES.search(self._rules(ctx, str(it.get("name"))).lower())
            need, lost = need + int(tax.group(1)) if tax else need, lost if tax else str(it.get("name"))
        have = int(state.mana_total)
        if not lost and need <= have:
            return []
        why = f"{lost} counters it all the same" if lost else f"all that is aimed at it asks {need} and we have {have}"
        return [self.rec({"choice": "no"}, 1200.0, f"the tax does not save {spell}: {why}", purpose=AIM, csi_level=2)]

    def unanswered(self, ctx: Context) -> set[str]:
        """The instants and sorceries of theirs that are aimed at a spell of ours and that no answer of ours is aimed at yet."""
        stack = [it for it in ctx.view.stack or [] if not it.get("ability_text")]
        ours = {str(it.get("name")) for it in stack if _ours_item(ctx, it)}
        return {str(it.get("name")) for it in stack if not _ours_item(ctx, it) and any(names_target(it, n) for n in ours)
                and not any(_ours_item(ctx, o) and names_target(o, str(it.get("name"))) for o in stack)}

    def copies_stay(self, ctx: Context) -> list[Recommendation]:
        """The copies of a storm counterspell of ours stay on the spell it was cast against, so that its caster has to pay for all of them; one goes to
        another spell that is aimed at ours. The general rule turned them to the "most dangerous" name, the Force of Will the first one was to save
        (F-223, tr-r21 ia-seen-11 Blue Farm rows 56 to 63)."""
        mem, stack = ctx.memory.__dict__.get("csi_answer_intent"), list(ctx.view.stack or [])
        if self.player.goldfish or not mem or mem.get("redirect") or mem.get("copy") or mem["turn"] != ctx.view.turn or not stack:
            return []
        if not _ours_item(ctx, stack[-1]) or str(stack[-1].get("name")) != mem["card"] or stack[-1].get("ability_text") or not stack[-1].get("targets") \
                or not re.search(r"(?:^|\| )storm\b", self._rules(ctx, mem["card"]).lower()):
            return []
        more = self.unanswered(ctx)
        if ctx.kind == "ask":
            if not COPY.match(str(ctx.req.message or "")) or more:
                return []                           # the general rule accepts
            return [self.rec({"choice": "no"}, 500.0, f"the copy of {mem['card']} stays on {mem['target']}", purpose=AIM, csi_level=2)]
        if ctx.kind != "target":
            return []
        ids = spell_ids(ctx)
        at = self.meant_at(mem, stack, ids)
        go = [c for c in ctx.choices if _name(c) in more] or sorted((c for c in ctx.choices if _name(c) == mem["target"]), key=lambda c: ids.get(str(choice_key(c)), at) != at)
        return [self.rec({"choice": choice_key(c)}, 800.0, f"the copy of {mem['card']} goes to {_name(c)}", purpose=AIM, csi_level=2) for c in go[:1]]

    def turn_which(self, ctx: Context) -> list[Recommendation]:
        """A spell with several targets, turned by our redirect: only what is ours gets a new target, the rest stays where it is."""
        if stay := self.copies_stay(ctx):
            return stay
        mem = ctx.memory.__dict__.get("csi_answer_intent")
        m = TURN.match(str(ctx.req.message or "")) if ctx.kind == "ask" else None
        if not m or not mem or not mem.get("redirect") or mem["turn"] != ctx.view.turn:
            return []
        if any(str(it.get("name")) == mem["target"] and it.get("ability_text") and self.turns_away(ctx, it) for it in ctx.view.stack or []):
            return []                               # an ability of theirs loses each of its targets
        ours = {p.name for p in ctx.view.me.battlefield} | {str(it.get("name")) for it in ctx.view.stack or [] if _ours_item(ctx, it)}
        if m.group(1) in ours or m.group(1).split(" (")[0] == ctx.view.me.name:
            return []                               # the general rule accepts
        return [self.rec({"choice": "no"}, 500.0, f"{mem['card']}: {m.group(1)} is not ours and stays the target", purpose=AIM, csi_level=2)]

    def answer_mode(self, ctx: Context) -> list[Recommendation]:
        """The mode of an answer cast for a stack object is one that reaches a spell, read from the options' own words (tr-r16
        ia-fresh-03 rows 71 and 72: Red Elemental Blast was cast to counter Kinnan, Bonder Prodigy, and the mode destroyed Thrasios:
        our own spell is on top of the stack by then, so the card's general rule saw nothing to counter)."""
        mem = ctx.memory.__dict__.get("csi_answer_intent")
        if self.player.goldfish or ctx.kind != "choose_ability" or not mem or mem["turn"] != ctx.view.turn or len(ctx.choices) < 2:
            return []
        stack = list(ctx.view.stack or [])         # top last
        if not stack or not _ours_item(ctx, stack[-1]) or str(stack[-1].get("name")) != mem["card"] or not any(
                not _ours_item(ctx, it) and str(it.get("name")) == mem["target"] for it in stack):
            return []
        texts = [str(c.get("description") or c.get("text") or c.get("name") or "") for c in ctx.choices]
        hits = [c for c, t in zip(ctx.choices, texts) if AT_A_SPELL.search(t)]
        if not hits or len(hits) == len(ctx.choices):
            return []
        return [self.rec({"choice": choice_key(hits[0])}, 800.0, f"{mem['card']} was cast for {mem['target']}: the mode that reaches a spell",
                         purpose=AIM, csi_level=2)]

    def enter_mode(self, ctx: Context) -> list[Recommendation]:
        """A creature of ours enters and may counter or remove (Ertai Resurrected). Cast for a stack object it counters that (``answer_mode``). Else
        the opposing permanent whose loss costs the most, where it is worth the card its owner draws, or a spell on the stack that is dangerous by
        itself; else no mode: with nothing of theirs on the stack the counter took its own trigger, and the removal may be left with a creature of
        ours (F-258, tr-r22 ia-seen-04, ia-seen-09, ia-seen-13 Sisay)."""
        stack = list(ctx.view.stack or [])
        if not modes.asked(ctx) or not stack or not _ours_item(ctx, stack[-1]) or not re.match(r"when(?:ever)? (?!you )", str(stack[-1].get("ability_text") or "").lower()):
            return []
        texts = [(c, modes.text_of(c)) for c in ctx.choices]
        done = next((c for c, t in texts if t.lower() == "done"), None)
        counter = next((c for c, t in texts if AT_A_SPELL.search(t)), None)
        removal = next(((c, e) for c, t in texts if c is not counter and (e := effect_of(re.sub(r"^\d+\. ", "", t))) is not None), None)
        if done is None or counter is None and removal is None:
            return []
        name, goldfish = str(stack[-1].get("name")), self.player.goldfish
        worth = self._values(ctx, removal[1].to) if removal is not None and not goldfish else {}
        best = max(((worth.get(str(p.id), 0.0), p.name, o.name) for o in ctx.view.opponents for p in o.battlefield if removal and may_hit(removal[1], p)),
                   default=(0.0, "", ""))
        spell = max((self.danger(str(it.get("name"))) for i, it in enumerate(stack) if not _ours_item(ctx, it) and not it.get("ability_text")
                     and not handled(i, stack)), default=0) if counter is not None and not goldfish else 0
        if spell >= DANGEROUS:
            pick, why = counter, "a dangerous spell is on the stack"
        elif best[0] >= WORTH:
            pick, why = removal[0], f"{best[1]} ({best[2]}, danger {best[0]:.2f})"
        else:
            pick, why = done, "nothing of theirs is worth it"
        return [self.rec({"choice": choice_key(pick)}, 500.0, f"{name} enters: {why}", purpose=AIM, csi_level=2)]

    def cast_trigger(self, ctx: Context) -> list[Recommendation]:
        """The free return that our own spell sets off (Hullbreaker Horror): the opposing spell that is aimed at one of ours and that nothing of ours
        answers yet, else the opposing permanent whose loss costs its owner the most. The general rule answered "no further mode", and the
        trigger did nothing (tr-r16 ia-seen-04 Kinnan rows 151 to 823, branch-v9-kinnan row 105 with Mental Misstep at our Sol Ring)."""
        stack = list(ctx.view.stack or [])
        if self.player.goldfish or ctx.kind not in ("choose_ability", "target") or not stack or not _ours_item(ctx, stack[-1]):
            return []
        text = clean((str(stack[-1].get("ability_text") or ""),))[0]
        if not text.startswith("whenever you cast a") or "return target spell you don't control" not in text:
            return []
        threats = open_threats(stack, ctx.view.me.name)
        if ctx.kind == "target":
            if not any(c.get("target_type") in ("spell", "stack") or _name(c) in {str(t.get("name")) for t in threats} for c in ctx.choices):
                return []                                    # a permanent: aim.py
            ids = spell_ids(ctx)
            c = next((c for t in reversed(threats) for c in ctx.choices if _name(c) == str(t.get("name")) and stack[ids.get(str(choice_key(c)), stack.index(t))] is t
                      and not any(str(p.id) == str(choice_key(c)) for o in ctx.view.opponents for p in o.battlefield)), None)
            return [self.rec({"choice": choice_key(c)}, 500.0, f"{_name(c)} goes back: it is aimed at our spell", purpose=AIM, csi_level=2)] if c is not None else []
        texts = {str(c.get("description") or c.get("text") or "").lower(): c for c in ctx.choices}
        spell = next((c for t, c in texts.items() if AT_A_SPELL.search(t)), None)
        thing = next((c for t, c in texts.items() if "return target nonland permanent" in t), None)
        if threats and spell is not None:
            return [self.rec({"choice": choice_key(spell)}, 500.0, f"{threats[-1].get('name')} goes back: it is aimed at our spell", purpose=AIM, csi_level=2)]
        worth = self._values(ctx, clock.HAND) if thing is not None else {}
        best = max(((worth.get(str(p.id), 0.0), p.name, o.name, str(p.id)) for o in ctx.view.opponents for p in o.battlefield if not p.is_land), default=None)
        if best is None or best[0] <= 0:
            return []
        ctx.memory.__dict__[RETURNS] = (ctx.view.turn, str(stack[-1].get("name")), best[3])      # the next question asks for it
        return [self.rec({"choice": choice_key(thing)}, 40.0, f"the free return takes {best[1]} ({best[2]}, danger {best[0]:.2f})", purpose=AIM, csi_level=4)]

    def stop_target(self, ctx: Context) -> list[Recommendation]:
        """Our answer's target: the piece of the opposing engine the strategy named (Basalt Monolith over Kinnan:
        either stops the loop, and the artifact costs them a recast)."""
        aim = self.hush_target(ctx) or self.counter_target(ctx) or self.combat_target(ctx) or self.shield_target(ctx)
        if aim:
            return aim
        mem = ctx.memory.__dict__.get("csi_engine_target")
        if not mem or mem[0] != ctx.view.turn:
            return []
        if not any(_ours_item(ctx, it) and str(it.get("name")) in ENGINE_ANSWERS for it in ctx.view.stack or []):
            return []
        opp = next((o for o in ctx.view.opponents if o.name == mem[1]), None)
        if opp is None:
            return []
        theirs = {str(p.id): p for p in opp.battlefield}
        lid = mem[2].split()[0]
        pieces = next((pc for i, pc, _o in combo_lines() if i == lid), ())
        cands = [c for c in ctx.choices if str(choice_key(c)) in theirs and _name(c) in pieces]
        if not cands:
            return []
        c = min(cands, key=lambda c: (not theirs[str(choice_key(c))].is_land,
                                      "Creature" in card_types(_name(c), getattr(ctx, "catalogue", None)), _name(c)))
        return [self.rec({"choice": choice_key(c)}, 600.0, f"stop a win: hit {_name(c)} ({mem[1]}'s {lid})",
                         purpose=AIM, csi_level=2)]

    def counter_target(self, ctx: Context) -> list[Recommendation]:
        """A second counter of ours never aims at what our first already answers (pod round 4 g11-63d4, Kinnan:
        Sisay's and RogThras's Pacts of Negation both over our Basalt Monolith; Dispel took one, then our Pact of
        Negation took the same one, by name, and the other countered the Monolith). With a counter of ours awaiting
        its target and another of ours already on a stack object, aim at an opposing object of the same name over
        one of ours that nothing of ours covers yet."""
        stack = list(ctx.view.stack or [])         # top last
        if len(stack) < 2:
            return []
        top = stack[-1]
        if not _ours_item(ctx, top) or not stops_spells(str(top.get("name"))) or top.get("targets"):
            return []
        covered = {str(tg.get("id")) for it in stack[:-1] if _ours_item(ctx, it) for tg in it.get("targets") or []}
        free = [c for c in ctx.choices if str(choice_key(c)) not in covered]
        if len(free) == len(ctx.choices):
            return []                               # nothing of ours is answered yet: the other rules aim
        ours = {str(it.get("name")) for it in stack if _ours_item(ctx, it)}
        threats = [it for it in stack[:-1] if not _ours_item(ctx, it) and not it.get("ability_text")
                   and any(str(tg.get("name")) in ours for tg in it.get("targets") or [])]
        names, ids = {str(it.get("name")) for it in threats}, spell_ids(ctx)
        pick = [c for c in free if _name(c) in names and (str(choice_key(c)) not in ids or any(stack[ids[str(choice_key(c))]] is it for it in threats))]
        if not pick:
            return []
        c = pick[0]
        return [self.rec({"choice": choice_key(c)}, 700.0, f"aim at the {_name(c)} our other counter does not "
                         f"cover yet", purpose=AIM, csi_level=2)]

    def combat_target(self, ctx: Context) -> list[Recommendation]:
        """Our creature answer's target: the opponent's biggest creature, those that attack us first, then any that attacks (F-001, tr-r23
        ia-seen-05 Hashaton row 399: Into the Flood Maw for the one attacker of ours went at one of Kinnan's)."""
        mem = ctx.memory.__dict__.get("csi_combat_target")
        if not mem or mem[0] != ctx.view.turn:
            return []
        if not any(_ours_item(ctx, it) and takes_attacker(str(it.get("name")), ctx.catalogue) for it in ctx.view.stack or []):
            return []
        opp = next((o for o in ctx.view.opponents if o.name == mem[1]), None)
        if opp is None:
            return []
        theirs = {str(p.id): p for p in opp.battlefield if p.is_creature}
        attackers = {str(a.get("id")): 1 + (str(g.get("defending")) == ctx.view.me.name) for g in (ctx.view.combat or []) for a in g.get("attackers") or []}
        cands = [c for c in ctx.choices if str(choice_key(c)) in theirs]
        if not cands:
            return []
        c = max(cands, key=lambda c: (attackers.get(str(choice_key(c)), 0), _power(theirs[str(choice_key(c))]),
                                      _name(c)))
        return [self.rec({"choice": choice_key(c)}, 600.0, f"stop a win: hit {_name(c)} ({mem[1]}'s attack)",
                         purpose=AIM, csi_level=2)]

    def shield_target(self, ctx: Context) -> list[Recommendation]:
        """Our answer's target: the opponent's shield (Voice of Victory, Grand Abolisher) the strategy named."""
        mem = ctx.memory.__dict__.get("csi_shield_target")
        if not mem or mem[0] != ctx.view.turn:
            return []
        if not any(_ours_item(ctx, it) and self._removes(ctx, str(it.get("name"))) for it in ctx.view.stack or []):
            return []
        opp = next((o for o in ctx.view.opponents if o.name == mem[1]), None)
        if opp is None:
            return []
        theirs = {str(p.id) for p in opp.battlefield if p.name == mem[2]}
        cands = [c for c in ctx.choices if str(choice_key(c)) in theirs]
        if not cands:
            return []
        return [self.rec({"choice": choice_key(cands[0])}, 600.0, f"disrupt: hit {mem[2]} ({mem[1]}'s shield)",
                         purpose=AIM, csi_level=2)]

    def lock_target(self, ctx: Context) -> list[Recommendation]:
        """Our removal or bounce aimed at an opposing artifact lock (Collector Ouphe, Null Rod, Stony Silence): with it
        in play our rocks, Lotus Petal, Lion's Eye Diamond and Kinnan's monoliths make nothing (pod round 1 g06: Pongify
        took RogThras's Thrasios while Collector Ouphe held Kinnan's Basalt Monolith win off for three turns)."""
        from ..state import ARTIFACT_LOCKS
        stack = ctx.view.stack or []
        top = next((it for it in stack if _ours_item(ctx, it) and not it.get("ability_text")), None)
        if top is None:
            return []
        rules = " ".join(str(r) for r in (((getattr(ctx, "catalogue", None) or {}).get(str(top.get("name"))) or {})
                                          .get("rules") or [])).lower()
        if not any(w in rules for w in ("destroy target", "exile target", "return target", "destroy up to")):
            return []
        mine = {str(p.id) for p in ctx.view.me.battlefield}
        turn, meant, how = (*((getattr(ctx.memory, "csi_pending", None) or {}).get(str(top.get("name"))) or (None, "", ())), ())[:3]
        c = next((c for c in ctx.choices if _name(c) == meant and str(choice_key(c)) not in mine), None) if turn == ctx.view.turn and "theirs" in how else None
        if c is not None:                   # a win of this turn begins with it (model.AState.locks)
            return [self.rec({"choice": choice_key(c)}, 620.0, f"{top.get('name')} at {meant}: it was cast for that", purpose=AIM, csi_level=2)]
        locks = [c for c in ctx.choices if _name(c) in ARTIFACT_LOCKS and str(choice_key(c)) not in mine
                 and ((frees := self.frees(ctx, str(choice_key(c)))) is None or frees > 0)]
        if not locks:
            return []
        c = locks[0]
        return [self.rec({"choice": choice_key(c)}, 600.0, f"{top.get('name')} at {_name(c)}: it stops our artifacts' "
                         "mana", purpose=AIM, csi_level=2)]

    def note_answer(self, ctx: Context, verdict) -> None:
        """A counter, bounce-as-counter, theft or redirect cast while an opposing spell is on the stack: remember the
        stack object it was cast for, so its target prompt(s) choose that object (tr-r02 g01-3c87 row 323: Sink into
        Stupor was cast to 'counter Commandeer (danger 9.0)', and the target prompt that followed took Kinnan, Bonder
        Prodigy, the reference's most dangerous permanent). The object is the one the deciding recommendation names
        (a 'target' feature: the stack specialist, the protect / stop-win experts), else the defended threat, else
        the topmost opposing spell the card can answer. Seat-visible stack only; kept for this turn."""
        from ...competitive.roles import role_of
        win_played(ctx, verdict.action.get("choice"))
        self.note_step(ctx, verdict)
        mem = ctx.memory.__dict__
        ch = next((c for c in ctx.choices if choice_key(c) == str(verdict.action.get("choice"))), None)
        if ch is None or ch.get("action") != "cast":
            return
        self.note_removal(ctx, ch, verdict)
        self.note_search(ctx, ch, verdict)
        card = str(ch.get("name") or "")
        role = role_of(card, ctx.catalogue)
        if card not in COPIES and role.adviser != "redirect" and not is_counter(card, ctx.catalogue):
            return
        stack = list(ctx.view.stack or [])          # top last
        theirs = [it for it in stack if not _ours_item(ctx, it)]
        if not theirs:
            return
        named = [(str(c["features"]["target"]), c["features"].get("at", -1)) for c in verdict.contributions
                 if isinstance(c.get("features"), dict) and c["features"].get("target")]
        d = mem.get("csi_defend")
        if d and d[0] == ctx.view.turn:
            named.append((str(d[2].get("name")), self.place(ctx, d[2])))
        for key in ("csi_counter_target",):
            m = mem.get(key)
            if m and m[0] == ctx.view.turn:
                named.append((str(m[1]), -1))
        m = (mem.get("cedh_counter_target") or {}).get(ctx.view.turn)
        if m:
            named.append((str(m), -1))
        target = None
        for n, at in named:
            it = stack[at] if isinstance(at, int) and 0 <= at < len(stack) else {}
            target = it if any(it is x for x in theirs) and str(it.get("name")) == n else self.spell_called(ctx, n) or None
            if target is not None:
                break
        if target is None and card in COPIES:
            mem.pop("csi_answer_intent", None)
            return                          # cast for something else: a spell of ours is copied
        if target is None and not named:
            redirect = role.adviser == "redirect"
            target = next((it for it in reversed(theirs) if (len(it.get("targets") or []) == 1 if redirect
                                                             else applies(ctx, card, it))), None)
        if target is None:
            mem.pop("csi_answer_intent", None)
            return
        mem["csi_answer_intent"] = {"turn": ctx.view.turn, "card": card, "target": str(target.get("name")), "at": self.place(ctx, target),
                                    "redirect": role.adviser == "redirect", "copy": card in COPIES, "picked": False}
