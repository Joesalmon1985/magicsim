"""Our own permanents that draw a card, wanted or not, when an opponent acts (Kraum, Ludevic's Opus: their second spell; Esper Sentinel:
their first noncreature spell; Faerie Mastermind: their second card).

Thassa's Oracle wins with a library no larger than our devotion to blue. While her trigger waits, an opponent who answers sets such a
permanent off, its draw resolves first, and with an empty library we lose the won game. Two rules follow:

- Tainted Pact is stopped while a card is left for that draw ("Put <card> into your hand?" ends it): as many as the blue permanents
  beside the Oracle allow, so that the win stands even when she has left the battlefield, and one in any case;
- with such a draw of ours above her trigger, the library is not exiled yet (`specialist._exile_guard`).
"""
from __future__ import annotations

import re
from typing import Any

from ..generalist.core import choice_key
from .model import ORACLE, PACT, blue_pips

FORCED = re.compile(r"^whenever (?:an|another) (?:opponent|player) [^.]*?, (?:you )?draw (?:a|one|two|three|\w+) cards?", re.I)


SURE = 0.05                     # the win our draw brings may fail this often and still be worth waiting for
HUSH = ("your opponents can't cast", "each opponent can't cast", "players can't cast")
NECRO = "Necropotence"          # it skips our draw step


def ours(ctx: Any, it: dict) -> bool:
    return (it.get("controller") or it.get("owner")) in (None, ctx.view.me.name)


def forced(ctx: Any) -> list[str]:
    """Our permanents whose draw an opponent sets off and we cannot decline ('you may draw' can be)."""
    rules = lambda p: p.rules or (ctx.catalogue.get(p.name) or {}).get("rules") or []
    return [p.name for p in ctx.view.me.battlefield if any(FORCED.match(str(r)) for r in rules(p))]


def draws(it: dict) -> bool:
    """A triggered ability on the stack that draws its controller a card without asking."""
    text = str(it.get("ability_text") or "")
    return bool(FORCED.match(text)) or bool(re.match(r"(?:you )?draw (?:a|one|two|three) cards?\b", text, re.I))


def waits(ctx: Any) -> bool:
    """Thassa's Oracle's trigger of ours is on the stack."""
    return any(ours(ctx, it) and str(it.get("name")) == ORACLE and (it.get("ability_text") or it.get("source_card"))
               for it in ctx.view.stack or [])


def above_oracle(stack: list, me: str) -> str:
    """The permanent of ours whose draw resolves before our Oracle's trigger (`stack`: top last); '' when none does."""
    mine = [(it.get("controller") or it.get("owner")) in (None, me) for it in stack]
    at = max((i for i, it in enumerate(stack) if mine[i] and it.get("name") == ORACLE and (it.get("ability_text") or it.get("source_card"))), default=None)
    return "" if at is None else next((str(it.get("name")) for i, it in enumerate(stack) if i > at and mine[i] and draws(it)), "")


def spared(ctx: Any) -> int:
    """How many cards stay in the library under the Oracle's trigger; 0 when nothing of ours draws by itself."""
    n = len(forced(ctx))
    beside = sum(blue_pips(p.name, ctx.catalogue) for p in ctx.view.me.battlefield if p.name != ORACLE)
    return max(1, min(n, beside)) if n else 0


def stop(spec: Any, ctx: Any) -> list:
    """The answer to Tainted Pact's question once only the spared cards are left. In goldfish nobody answers."""
    if ctx.kind != "ask" or not re.match(r"Put .+ into your hand\?$", ctx.req.message or "", re.I) or spec.p("csi_goldfish", 0) \
            or not any(ours(ctx, it) and str(it.get("name")) == PACT for it in ctx.view.stack or []) or not waits(ctx) \
            or not any(p.name == ORACLE for p in ctx.view.me.battlefield):
        return []
    keep, left = spared(ctx), int(ctx.view.me.library_size or 0)
    if not keep or left > keep:
        return []
    return [spec.rec({"choice": "yes"}, 950.0, f"Tainted Pact: {left} card(s) stay for the draw {' or '.join(forced(ctx))} may force; "
                     "the Oracle wins with them", csi_level=2)]


COUNT = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "seven": 7}
OPTIONAL = re.compile(r"(?:^|\byou may\b.*?\b)draws? (a|one|two|three|four|five|seven|x|that many) (?:additional )?cards?\b", re.I | re.S)


def last_cards(spec: Any, ctx: Any) -> list:
    """A draw we may decline is declined when it takes the last cards of the library: at once, or at our next draw step, we would lose
    (tr-r21 ia-fresh-18 row 484: Tymna the Weaver for two cards with one left). Not while Thassa's Oracle is there to win with it."""
    if ctx.kind != "ask" or ctx.view.stack and not ours(ctx, ctx.view.stack[-1]):
        return []
    m = OPTIONAL.search(ctx.req.message or "")
    if m is None:
        return []
    n = COUNT.get(m.group(1).lower()) or max(1, sum(1 for o in ctx.view.opponents if o.life > 0))      # X: at most one for each opponent (Tymna)
    left = int(ctx.view.me.library_size or 0)
    if left > n or any(c.name == ORACLE for c in (*ctx.view.hand, *ctx.view.me.battlefield)):
        return []
    return [spec.rec({"choice": "no"}, 900.0, f"{left} card(s) left in our library: no draw of {m.group(1).lower()}", csi_level=1)]


THREAT = re.compile(r"counter target (?:[^.]*\b)?(?:activated|triggered|ability)|target player draws|each player draws|end the turn|wins? the game|loses the game|"
                    r"graveyard[^.]*(?:into|top of|bottom of)[^.]*librar", re.I)       # Endurance: our library is large again


def won_already(spec: Any, ctx: Any) -> list:
    """Thassa's Oracle's trigger waits and our library is small enough, or she is a spell yet that nothing stops and her own {U}{U} are
    enough: passing wins. Nothing more is cast, unless something above her can stop it (tr-r21 ia-seen-07 row 335: Mental Misstep at a
    Demonic Consultation, their reply was their second spell, and Kraum drew from our empty library; F-046, tr-r22 ia-seen-12 s3 rows 226
    and 231: Mystical Tutor escaped twice under her, six cards and {U}{U})."""
    from .stackread import still_comes
    v = ctx.view
    if ctx.kind != "priority" or not v.stack:
        return []
    trigger = waits(ctx)
    if not trigger and (spec.p("csi_goldfish", 0) or v.me.library_size is None or not still_comes(ORACLE, list(v.stack), v.me.name)):
        return []
    blue = sum(blue_pips(p.name, ctx.catalogue) for p in v.me.battlefield) if trigger else blue_pips(ORACLE, ctx.catalogue)
    if int(v.me.library_size or 0) > blue:
        return []
    at = max(i for i, it in enumerate(v.stack) if ours(ctx, it) and str(it.get("name")) == ORACLE and (not trigger or it.get("ability_text") or it.get("source_card")))
    for it in v.stack[at + 1:]:
        rules = [str(it.get("ability_text") or "")] if it.get("ability_text") else (ctx.catalogue.get(str(it.get("name"))) or {}).get("rules") or []
        if not ours(ctx, it) and any(THREAT.search(str(r)) for r in rules):
            return []
    return [spec.rec({"choice": choice_key(c)}, -1000.0, f"{c.get('name')} is not needed: our Oracle wins when we pass", csi_level=1)
            for c in ctx.choices if c.get("action") in ("cast", "activate", "escape", "flashback")]


BLIND = re.compile(r"choose a card name\. exile the top (\w+) cards of your library, then reveal", re.I)
NUMBERS = {"five": 5, "six": 6, "seven": 7, "ten": 10}


def before_draw(player: Any, ctx: Any, csi: Any) -> list:
    """In our upkeep, when the card on top (the one a tutor of ours on the stack puts there) wins this turn: nothing more is cast before the
    draw but answers and what the win can spare (F-200, tr-r21 ia-fresh-02 s2 rows 558 to 591: Imperial Seal for Thassa's Oracle with Tainted
    Pact in hand and ten mana; Gamble in reply, and three counters for it, took all ten, and Kinnan won the next turn)."""
    from .bf_model import resolve_stack
    from .model import card_cost, pay, replace
    from .validate import AT_THE_STACK
    v, s = ctx.view, getattr(csi, "state", None)
    if ctx.kind != "priority" or s is None or s.deck or ctx.p("csi_goldfish", 0) or player.csi_valuer is None or not v.my_turn \
            or not any(x in str(v.step or "").upper() for x in ("UPKEEP", "DRAW")) or NECRO in s.battlefield:
        return []
    casts = [c for c in ctx.choices if c.get("action") in ("cast", "escape", "flashback")]
    names = [str(it.get("name")) for it in reversed(v.stack or []) if ours(ctx, it) and not it.get("ability_text")]
    if not casts or not (names or s.top):
        return []
    targets = {k: x[1] for k, x in (ctx.memory.__dict__.get("csi_pending") or {}).items() if x[0] == v.turn}
    after = resolve_stack(s, names, ctx.catalogue, targets, frozenset())
    if not after.top or after.top[0] in after.hand:
        return []
    card = after.top[0]
    main = replace(after, hand=after.hand + (card,), top=after.top[1:], library=after.library - {card}, library_size=after.library_size - 1,
                   main=True, sorcery=True)

    def wins(x: Any) -> bool:
        r = player.csi_valuer.win(x, sure=True)
        return bool(r.won) and r.risk <= SURE
    player.csi_valuer.start_decision(whole=False)
    if wins(replace(main, hand=after.hand)) or not wins(main):
        return []                       # not this draw's win
    out = []
    for c in casts:
        name = str(c.get("name"))
        text = " ".join(str(r) for r in (ctx.catalogue.get(name) or {}).get("rules") or ())
        if AT_THE_STACK.search(text):
            continue
        left = pay(main, card_cost(name, ctx.catalogue))
        if any(w in text.lower() for w in HUSH) and left is not None and wins(replace(left, hand=tuple(h for h in left.hand if h != name))):
            continue
        out.append(player.csi.rec({"choice": choice_key(c)}, -1000.0, f"{name} waits: {card} comes with this turn's draw and wins", csi_level=2, any_payment=True))
    return out


def blind_search(spec: Any, ctx: Any) -> list:
    """Demonic Consultation finds nothing once its first exiles take the whole library: no answer comes and we lose at our next draw. It is
    cast there for Thassa's Oracle alone (tr-r21 ia-seen-16 row 204: for Silence with six cards left, a chance of 0%). A committed win
    (level 1) still casts it."""
    v = ctx.view
    if ctx.kind != "priority" or waits(ctx) or any(ours(ctx, it) and str(it.get("name")) == ORACLE for it in v.stack or []):
        return []
    left, out = int(v.me.library_size or 0), []
    for c in ctx.choices:
        if c.get("action") not in ("cast", "escape", "flashback", "activate"):
            continue
        m = next((m for r in (ctx.catalogue.get(str(c.get("name"))) or {}).get("rules") or [] if (m := BLIND.search(re.sub(r"<[^>]+>", "", str(r))))), None)
        if m is not None and left <= NUMBERS.get(m[1].lower(), 0):
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"{c.get('name')} exiles our last {left} card(s) unseen: it finds nothing", csi_level=2, any_payment=True))
    return out
