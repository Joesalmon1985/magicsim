"""Ad Nauseam for its cards, when no win follows this turn: one rule for whether to cast it and one for when to stop, for every deck.

The pilot refused it unless the next turn's win was likely, because cleanup discards all but seven of what it draws. The seven that stay
are the best of them (tr-r17 ia-fresh-03 seat 2 rows 53 and 84: refused at 38 and 34 life with an empty hand, the mana spent on a
commander, and no answer held when the win came). What did go wrong, in round 5, was the life: paid down to 10 with creatures in play.
So it is cast when it refills the hand and leaves the life of `life.floor`, and it stops there."""
from __future__ import annotations

from typing import Any

from . import life
from .bf_dig import LAST

KEEP = 7            # what cleanup leaves of a hand
GAIN = 4            # the cards it must add to the hand we keep
RISK = 0.1          # the share of the library that may cost more life than there is above the floor
EASY = 20           # with more cards than cleanup leaves, reveal on only above this life
MEM = "csi_adn_cards"
RESCUE = "csi_rescue"               # (turn, our card, ...): cast to find an answer, while an opponent wins this turn (interact/)


def _values(s: Any, cat: Any) -> list[int]:
    from .model import card_cost
    return [card_cost(n, cat).total for n in s.library]


def _kept_back(s: Any, cat: Any) -> int:
    """The cards the reveals leave in the library, as a draw from an empty one loses: none when Thassa's Oracle wins with it this turn, her trigger
    waiting or she herself payable, in hand or among the cards still to come."""
    from .model import ORACLE, card_cost, pay
    sure = ORACLE in s.hand or ORACLE in s.library and len(s.library) == s.library_size
    return 0 if s.oracle_trigger or sure and pay(s, card_cost(ORACLE, cat)) is not None else LAST


def _free(s: Any, cat: Any) -> set[str]:
    """Our cards that cost nothing and make mana."""
    from .model import card_cost, rock_source
    return {n for n in set(s.library) if card_cost(n, cat).total == 0 and rock_source(n) is not None}


def before_us(ctx: Any) -> bool:
    """After the combat of the player whose turn comes before ours: what we draw we keep, and all our permanents untap first. The
    bridge seldom offers the end step itself, so the main phase after combat counts too."""
    from .skips import MEM as SKIPS, _last_turn_before_ours
    if ctx.view.my_turn or not any(x in str(ctx.view.step or "").upper() for x in ("POSTCOMBAT", "END")):
        return False
    return bool((ctx.memory.__dict__.get(SKIPS) or {}).get("before_us")) and _last_turn_before_ours(ctx.memory, ctx.req)


def lost_else(ctx: Any) -> str:
    """The opponent who by the clock wins with what stands there, on a turn that comes before our next one; "" for none. The life kept for the attacks of
    that round and the cards that cleanup would take then save nothing (F-039, tr-r23 ia-fresh-17 row 129: Ad Nauseam refused at 28 life in the end step
    before Sisay's winning turn, "19 damage can come"; ia-fresh-15 row 513: seven times under BBBB, with Kinnan's engine complete)."""
    spec = ctx.memory.__dict__.get("csi_spec")
    if ctx.p("csi_goldfish", 0) or spec is None:
        return ""
    from .skips import MEM as SKIPS
    past = set() if ctx.view.my_turn else set((ctx.memory.__dict__.get(SKIPS) or {}).get("acted") or [str(ctx.req.active_player or "")])
    if "END" not in str(ctx.view.step or "").upper():
        past.discard(str(ctx.req.active_player or ""))
    return next((str(c["seat"]) for c in spec.interact.read_clock(ctx) if c["turns"] <= 0 and str(c["seat"]) not in past), "")


def _floor(ctx: Any) -> int:
    """The life the reveals leave: the owner's limit alone where there is no later turn to keep more for."""
    return int(ctx.p("csi_adn_life_floor", life.NAUSEAM)) if lost_else(ctx) else life.floor(ctx)


def brings(ctx: Any, s: Any) -> int:
    """The cards its reveals bring down to the floor, by the mean mana value of those that can still come."""
    values = _values(s, ctx.catalogue)
    return min(max(0, len(values) - _kept_back(s, ctx.catalogue)), int((s.life - _floor(ctx)) / max(0.5, sum(values) / len(values)))) if values else 0


def shield_first(ctx: Any, s: Any) -> bool:
    """A permanent that protects us until our next turn (The One Ring) can be cast before it and both can be paid: the life is then
    paid behind it (tr-r17 ia-seen-01 row 267)."""
    from collections import Counter

    from .model import card_cost, mana_per_spell, pay, replace
    each: Counter = Counter()                       # Birgi adds one for the first of the two spells
    for p in ctx.view.me.battlefield:
        each.update(dict(mana_per_spell((ctx.catalogue.get(p.name) or {}).get("rules"))))
    for c in ctx.choices:
        name = str(c.get("name"))
        text = " ".join(str(r) for r in (ctx.catalogue.get(name) or {}).get("rules") or ()).lower()
        if c.get("action") == "cast" and "you gain protection from everything until your next turn" in text:
            left = pay(s, card_cost(name, ctx.catalogue))
            if left is not None and each:
                left = replace(left, pool=tuple(sorted((Counter(dict(left.pool)) + each).items())))
            if left is not None and pay(left, card_cost("Ad Nauseam", ctx.catalogue)) is not None:
                return True
    return False


def worth(ctx: Any, s: Any) -> str:
    """Why Ad Nauseam is worth its mana with no win this turn; "" when it is not. Counted from the life above the floor and the mean
    mana value of the cards that can still come: no order of the library is read."""
    ctx.memory.__dict__.pop(MEM, None)
    late = before_us(ctx)
    # the end of the turn before the one that wins: the mana has no better use, and what it finds is in hand when that player begins
    last = lost_else(ctx) if ctx.view.my_turn or "END" in str(ctx.view.step or "").upper() else ""
    ours = not ctx.view.my_turn and bool(last) or ctx.view.my_turn and all(it.get("ability_text") and (it.get("controller") or it.get("owner")) == ctx.view.me.name for it in ctx.view.stack or [])
    if ctx.p("csi_goldfish", 0) or ctx.view.stack and not ours or not (ctx.view.my_turn or late or last) or shield_first(ctx, s):
        return ""
    from .turn_order import combat_draws
    if last and not s.pool and combat_draws(ctx):
        return ""                                   # our attack draws first, and the second main phase has the same mana (tr-r21 ia-seen-01 s2 row 122)
    values = _values(s, ctx.catalogue)
    if not values:
        return ""
    floor = _floor(ctx)
    if ctx.view.my_turn and s.life - 1 >= floor and any(c.get("name") == "Necropotence" and c.get("action") == "cast" for c in ctx.choices):
        return ""                                   # one life a card and two mana less: that one first
    drawn = brings(ctx, s)
    held = max(0, len(s.hand) - 1)
    # before our main phase the land drop, the free mana and the cheap spells leave the hand before cleanup counts it (F-039: Dark Ritual
    # and Ad Nauseam in our upkeep at 38 life, every opponent tapped out, refused: tr-r20 ia-fresh-01 s2 row 88)
    early = ctx.view.my_turn and any(x in str(ctx.view.step or "").upper() for x in ("UPKEEP", "DRAW"))
    if early and not s.pool:
        return ""                                   # the same mana pays for it in the main phase, one card and a land later
    # in our main phase the free mana among them and a land leave the hand before cleanup as well (F-039, tr-r21 ia-seen-06 s2: refused
    # with four cards in hand at 34 life, for three kept)
    out = 0
    if getattr(ctx.view, "precombat", False):
        out = int(drawn * sum(n in _free(s, ctx.catalogue) for n in s.library) / len(values)) + (1 if s.land_drop else 0)
    gain = drawn if late or early or last else min(KEEP, max(0, held + drawn - out)) - min(KEEP, held) + min(out, drawn)
    if gain < GAIN:
        return ""
    ctx.memory.__dict__[MEM] = ctx.view.turn
    return f"about {drawn} cards at {s.life} life with a floor of {floor}, {gain} of them " + (f"before {last} wins" if last else "for our own turn, which is next" if late else "for the turn before us" if early else "kept")


def waits(spec: Any, ctx: Any, s: Any) -> list:
    """On an opponent's turn no win comes from it, and the life it costs meets the attacks still to come: it waits unless it is worth
    its cards (tr-r17 ia-seen-01 row 386: cast in Kinnan's upkeep at 25 life, 2 left, dead in that turn's combat). The search
    for an answer to a win of this turn is the interaction part's, which outranks this."""
    from .specialist import _name, choice_key
    spell = next((c for c in ctx.choices if _name(c) == "Ad Nauseam" and c.get("action") == "cast"), None)
    if spell is None or ctx.view.my_turn or ctx.p("csi_goldfish", 0) or worth(ctx, s):
        return []
    return [spec.rec({"choice": choice_key(spell)}, -150.0, f"Ad Nauseam waits: {life.coming(ctx.view)} damage can come before our next turn "
                     f"and we have {s.life} life", csi_level=4)]


def reveal(spec: Any, ctx: Any, s: Any) -> list:
    """The next card, when it was cast for its cards ([] when it was cast to win now: on our own turn, or in a goldfish game)."""
    if ctx.p("csi_goldfish", 0):
        return []
    values = _values(s, ctx.catalogue)
    turn, card = (ctx.memory.__dict__.get(RESCUE) or (None, ""))[:2]
    if not ctx.view.my_turn and (turn, card) == (ctx.view.turn, "Ad Nauseam"):
        theirs = [it for it in ctx.view.stack or [] if (it.get("controller") or it.get("owner")) != ctx.view.me.name]
        have = next((n for it in theirs for n in spec.interact.castable_answers(ctx, it, True)), "")
        go = bool(values) and not have and s.life - max(values) >= 1
        return [spec.rec({"choice": "yes" if go else "no"}, 60.0, "Ad Nauseam: " + (f"reveal on at {s.life} life for an answer in time" if go else
                         f"stop, {have} answers it" if have else f"stop at {s.life} life, the next card could kill us"), csi_level=3)]
    if s.library_size <= _kept_back(s, ctx.catalogue):
        # F-140, the replay of tr-r22 ia-fresh-11 s3 row 71: Tainted Pact found it with twelve cards left, and the reveals took them all
        return [spec.rec({"choice": "no"}, 60.0, f"Ad Nauseam: stop, the last {s.library_size} cards are our next draws", csi_level=3)]
    if ctx.view.my_turn and ctx.memory.__dict__.get(MEM) != ctx.view.turn:
        return []
    won = ctx.csi_valuer.win(s) if ctx.view.my_turn and len(s.hand) >= 2 else None
    if won is not None and won.won and won.won != "ad_nauseam" and won.risk <= 0.05:
        return [spec.rec({"choice": "no"}, 60.0, f"Ad Nauseam: stop, a win is in hand ({won.won}) " + " ; ".join(won.sequence[:4]), csi_level=3)]
    floor = _floor(ctx)
    full = ctx.view.my_turn and len(s.hand) >= KEEP and not lost_else(ctx)
    least = max(floor, EASY) if full else floor
    # not the average card but the dear ones: at 15 life over a floor of 13 the next card cost three (tr-r17 ia-seen-01 row 395)
    go = bool(values) and s.life > least and sum(v > s.life - least for v in values) / len(values) <= RISK and s.life - max(values) >= 1
    return [spec.rec({"choice": "yes" if go else "no"}, 60.0, f"Ad Nauseam: {'reveal on' if go else 'stop'} at {s.life} life with {len(s.hand)} "
                     f"cards in hand (for the cards: floor {least})", csi_level=3)]
