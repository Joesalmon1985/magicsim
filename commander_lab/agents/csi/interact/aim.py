"""Where our removal, bounce, theft and damage go: at the permanent whose loss sets back the nearest win the most (clock.py).

What an answer does to its target is read from its rules text, the ability's own words where an ability asks. The same reading says
whether an answer in our hand has a target worth it now: an instant spent on a small creature is not there for the next threat.
"""

from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass, replace
from functools import lru_cache
from types import SimpleNamespace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ...staple.combos import COMBOS
from .. import bound, posture
from ..cardfacts import comes_back, helps_target, is_blue, stops_spells
from ..model import card_cost, pay
from ..specialist import _name, _ours_item
from ..stackread import handled
from . import clock
from .clock import GONE, HAND, TAKEN
from .lines import clean
from .wards import unpaid_ward

AIM = "aim an answer"
WORTH = 0.25                # the danger from which an instant answer is spent; below it the card waits
ELSEWHERE = 0.5             # the same where the adviser that asks for it named another target than the one it will get
SEEN = 0.15                 # the danger from which the clock names a target; below it the other advisers do
HOLDS_US = 0.5              # a permanent whose rules stop us from playing
KILLS_US = 2.0              # an attacker without which we live through this turn's attack: as a win of theirs this turn (resolve.FINISH)
KILLS_NEXT = 1.0            # the same for an attack of an opponent whose turn is still to come before ours
PING_MORE = 0.5             # the chance a repeated trigger comes once more this turn; PING_RUN once it has already come again
PING_RUN = 0.8
PING_OURS = 0.2             # the same on our own turn, where they seldom draw, against a creature that dies now

KINDS = r"nonland permanents?|permanents?|artifacts?|creatures?|nonblack creatures?|enchantments?|planeswalkers?|lands?|nonbasic lands?|blue permanents?"
TARGET = re.compile(r"\b(destroy|exile|return|gain control of|exchange control of [^.]*? and) (?:up to (?:one|two) )?(?:another )?target (?:spell or )?"
                    rf"((?:{KINDS}|,|\bor\b|\s)+)")
DAMAGE = re.compile(r"deals (\d+) damage to (?:any target|up to one target creature|target creature)")
SHRINK = re.compile(r"target creature gets -\d+/-(\d+)")
STOPS = re.compile(r"\b(?:your opponents|opponents|each player|players) (?:can't|can cast)|can't cast (?:spells|more than one)|"
                   r"activated abilities of (?:artifacts|creatures|\w+) can't be activated")


RETURNS = "csi_returns"     # (turn, card, permanent): what the mode of a free return was chosen for (answers.cast_trigger)

HELPS = re.compile(r"target (?:creature|permanent)[^|]*\bgains? [^|.]*\b(?:hexproof|indestructible|shroud|protection from)")
ONLY_IF = re.compile(r"if it's (white|blue|black|red|green)\b")              # Pyroblast may be aimed at anything
GIFTED = re.compile(r"([^.|]*)\. if the gift was promised, instead ([^|]*)")          # what the spell does, and what it does with the gift


@dataclass(frozen=True)
class Effect:
    to: str                          # where the target goes (clock.without)
    kinds: str = ""                  # the words that say what it may be aimed at
    damage: int = 0
    again: bool = False              # a trigger that comes back
    max_mv: int | None = None
    only: str = ""                   # the colour without which nothing happens to it
    dies: bool = False               # it goes to the graveyard: destroyed or dealt damage, not exiled


@lru_cache(maxsize=1024)
def effect_of(text: str) -> Effect | None:
    """What a rules line does to an opposing permanent, or None."""
    t = clean((text,))[0]
    again = t.startswith("whenever") or " and whenever " in t
    m = DAMAGE.search(t)
    if m:
        return Effect(GONE, "creature", int(m.group(1)), again, dies=True)
    m = SHRINK.search(t)
    if m:
        return Effect(GONE, "creature", int(m.group(1)), dies=True)
    m = TARGET.search(t)
    if m is None:
        return None
    verb, kinds, rest = m.group(1), m.group(2).strip(), t[m.end():]
    if "you control" in rest[:14] or verb == "return" and not re.search(r"to (?:its|their) owner'?s'? hands?", rest) \
            or "until end of turn" in rest[:22] or "return it to the battlefield" in rest or "from " in rest[:6] or "card" in rest[:6]:
        return None
    mv = re.search(r"mana value (\d+) or less", rest[:40])
    kinds = " or ".join([kinds, *(x.group(2).strip() for x in TARGET.finditer(t, m.end()))])      # another mode or cost of the same card
    to = {"destroy": GONE, "exile": GONE, "return": HAND}.get(verb, TAKEN)
    only = ONLY_IF.search(rest[:60])
    return Effect(to, kinds, 0, again, int(mv.group(1)) if mv else None, {"blue": "U"}.get(only.group(1), only.group(1)[0].upper()) if only else "", verb == "destroy")


def card_effect(name: str, catalogue: Any, hand: bool = False) -> Effect | None:
    """The first line of the card that hits a permanent. ``hand``: as an instant answer from the hand (an instant or a channel)."""
    c = (catalogue.get(name) if catalogue is not None else None) or {}
    instant = "Instant" in (c.get("types") or [])
    for r in c.get("rules") or []:
        if hand and not instant and "Discard this card" not in str(r):
            continue
        e = effect_of(str(r))
        if e is not None:
            return e
    return None


def may_hit(e: Effect, p: Any) -> bool:
    """Whether the words allow this permanent (the engine's own list decides at the target prompt; this is for the cast)."""
    card = p.card or {}
    types = {t.lower() for t in card.get("types") or []} | ({"creature"} if p.is_creature else set())
    if e.max_mv is not None and int(card.get("mana_value") or 0) > e.max_mv:
        return False
    if e.damage:
        return p.is_creature and int(p.toughness or 0) <= e.damage
    if e.only and bound.on() and e.only not in str(card.get("mana_cost") or ""):
        return False
    if "blue" in e.kinds and "U" not in str(card.get("mana_cost") or ""):
        return False
    if "nonblack" in e.kinds and "B" in str(card.get("mana_cost") or ""):
        return False
    if "nonland" in e.kinds:
        return not p.is_land
    if "permanent" in e.kinds:
        return True
    if "land" in e.kinds and p.is_land:
        return "nonbasic" not in e.kinds or "Basic" not in (card.get("supertypes") or [])
    return any(t in e.kinds for t in types - {"land"})


def killers(ctx: Any) -> dict[str, float]:
    """Creature id -> what its loss is worth, where an opponent's next attack before our turn takes the rest of our life with it and does
    not without it (tr-r17 ia-seen-01 RogSi row 415: 2 life, a 9/9 flyer opposite, and Deadly Rollick went to a 2/2). A pushed attack may
    go to another player: whoever can end us is counted."""
    from ..combat import through
    from ..skips import _last_turn_before_ours
    view = ctx.view
    life, out = int(getattr(view.me, "life", 0) or 0), {}
    if life <= 0 or view.my_turn and view.precombat:                   # our own attack is still to come: who blocks is not settled
        return out
    ours = [p for p in view.me.battlefield if p.is_creature and not p.tapped and not p.has("can't block")]
    fighting = [(g, str(a.get("id"))) for g in view.combat or [] for a in g.get("attackers") or []]
    ours_next = not view.my_turn and (not getattr(ctx.req, "observation", None) or _last_turn_before_ours(ctx.memory, ctx.req))
    for o in view.opponents:
        if o.name != view.active_player and ours_next:
            continue
        crs = [p for p in o.battlefield if p.is_creature and not p.has("defender") and int(p.power or 0) > 0]
        if o.name == view.active_player:
            if fighting:
                at_us = {i for g, i in fighting if str(g.get("defending")) == view.me.name and not g.get("blocked")}
                crs = [p for p in crs if str(p.id) in at_us]
            elif view.precombat or view.step == "BEGIN_COMBAT":
                crs = [p for p in crs if not p.tapped and (not p.summoning_sick or p.has("haste"))]
            else:
                continue
        if crs and through(crs, ours) >= life:
            worth = KILLS_US if o.name == view.active_player else KILLS_NEXT
            out |= {str(p.id): worth for p in crs if through([q for q in crs if q is not p], ours) < life}
    return out


def leaving(ctx: Any) -> dict[str, str]:
    """Opposing permanent id -> where an answer of ours on the stack sends it, while nobody's answer stands against that one."""
    stack, theirs, out = list(ctx.view.stack or []), {str(p.id): p for o in ctx.view.opponents for p in o.battlefield}, {}
    for i, it in enumerate(stack):
        hit = [theirs[str(t.get("id"))] for t in it.get("targets") or [] if str(t.get("id")) in theirs] if _ours_item(ctx, it) else []
        if not hit or handled(i, stack):
            continue
        text = str(it.get("ability_text") or "")
        e = effect_of(text) if text else card_effect(str(it.get("name")), ctx.catalogue)
        out |= {str(p.id): e.to for p in hit if e is not None and may_hit(e, p)}
    return out


def settled(view: Any, gone: dict[str, str]) -> Any:
    """The table once those have left."""
    return replace(view, opponents=[replace(o, battlefield=[p for p in o.battlefield if str(p.id) not in gone],
                                            hand_size=o.hand_size + sum(gone.get(str(p.id)) == HAND for p in o.battlefield)) for o in view.opponents])


def _shuts(p: Any) -> bool:
    return bool(STOPS.search(" | ".join(clean(tuple(p.rules or ())))))


def values(ctx: Any, to: str, commanders: dict[str, tuple[str, ...]], shown: dict[str, Any] | None = None) -> dict[str, float]:
    """Permanent id -> what its loss is worth to us: the winning lines it slows, or the plays it stops us from making."""
    out = clock.dangers(ctx.view, ctx.catalogue, to, commanders, shown)
    for o in ctx.view.opponents:
        for p in o.battlefield:
            if _shuts(p):
                out[p.id] = out.get(p.id, 0.0) + HOLDS_US
    return out


class Aiming:
    def _values(self, ctx: Any, to: str) -> dict[str, float]:
        """What the loss of each opposing permanent is worth, once what our answers on the stack take has left: a second one at the same creature
        does nothing (F-263, tr-r22 ia-seen-07 Hashaton row 102: Snuff Out at Sisay over Into the Flood Maw at Sisay)."""
        gone, early = leaving(ctx), self.opens_them(ctx)
        key = (to, self.table_key(ctx), tuple(sorted(gone.items())), early)
        table = ctx if not gone else SimpleNamespace(view=settled(ctx.view, gone), catalogue=ctx.catalogue, memory=getattr(ctx, "memory", None), req=getattr(ctx, "req", None))
        if key != self._worth[0]:
            worth = values(table, to, self.commanders(), self.shown(ctx))
            for o in table.view.opponents:               # a lock that holds the others more than us is better left alone
                for p in o.battlefield:
                    if (frees := self.frees(ctx, str(p.id))) is not None:
                        worth[str(p.id)] = worth.get(str(p.id), 0.0) + frees - HOLDS_US * (str(p.id) in early and _shuts(p))
            self._worth = (key, worth)
        return self._worth[1] | {i: max(self._worth[1].get(i, 0.0), v) for i, v in killers(table).items()}     # the step decides these

    def _worth_for(self, ctx: Any, e: Effect) -> dict[str, float]:
        """The same for this effect: one that comes back by itself loses nothing by dying, except its place in an attack (tr-v9 ia-seen-05 s3 rows
        118 and 119: Boseiju at Enduring Vitality, beside Gaea's Cradle), and one with a ward we cannot pay loses nothing at all."""
        worth = self._values(ctx, e.to)
        worth = {**worth, **{str(p.id): 0.0 for o in ctx.view.opponents for p in o.battlefield if worth.get(str(p.id)) and unpaid_ward(ctx, p)}}
        back = [str(p.id) for o in ctx.view.opponents for p in o.battlefield if comes_back(p)] if e.dies else []
        if not back:
            return worth
        fights = killers(ctx)
        return worth | {i: fights.get(i, 0.0) for i in back}

    def aim(self, ctx: Context) -> list[Recommendation]:
        """The target of our removal, bounce, theft or damage: the opposing permanent the clock says it slows the most."""
        if self.player.goldfish or ctx.kind != "target":
            return []
        top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
        if top is None:
            return []
        text = str(top.get("ability_text") or "")
        e = effect_of(text) if text else card_effect(str(top.get("name")), ctx.catalogue)
        if e is None or helps_target(text or self._rules(ctx, str(top.get("name"))), str(getattr(ctx.req, "message", "") or "")):
            return []
        theirs = {str(p.id): (o, p) for o in ctx.view.opponents for p in o.battlefield}
        cands = [c for c in ctx.choices if str(choice_key(c)) in theirs]
        if e.only and bound.on():                   # the engine offers what the spell does nothing to (tr-r22 ia-seen-09 RogSi row 89: Pyroblast at Sisay)
            cands = [c for c in cands if may_hit(e, theirs[str(choice_key(c))][1])]
        if not cands:
            return []
        turn, card, at = ctx.memory.__dict__.pop(RETURNS, None) or (None, "", "")
        if turn == ctx.view.turn and card == top.get("name") and (c := next((c for c in cands if str(choice_key(c)) == at), None)) is not None:
            return [self.rec({"choice": choice_key(c)}, 500.0, f"{card} at {_name(c)}: what the return was chosen for", purpose=AIM, csi_level=2)]
        turn, card, at = ctx.memory.__dict__.get("csi_moment") or (None, "", "")
        if turn == ctx.view.turn and card == top.get("name") and (c := next((c for c in cands if str(choice_key(c)) == at), None)) is not None:
            return [self.rec({"choice": choice_key(c)}, 500.0, f"{card} at {_name(c)}: without it they do not win this turn", purpose=AIM, csi_level=2)]
        worth = self._worth_for(ctx, e)
        if e.damage:
            return self._ping(ctx, top, e, cands, theirs, worth)
        floor = HOLDS_US if e.again and any(str(p.id) in {str(choice_key(c)) for c in ctx.choices} for p in ctx.view.me.battlefield) else SEEN
        c = max(cands, key=lambda c: (worth.get(str(choice_key(c)), 0.0), _name(c)))
        v = worth.get(str(choice_key(c)), 0.0)
        if v < floor:                               # nothing here is close to winning: what the cast was for, else the general value decides
            turn, card, said, which = ctx.memory.__dict__.get("csi_removal_for") or (None, "", "", "")
            named = [c for c in cands if _name(c) == said] if turn == ctx.view.turn and card == top.get("name") and not text else []
            if not named:                           # what an answer of ours on the stack already takes is no target for another
                gone = leaving(ctx)
                back = [c for c in cands if e.dies and comes_back(theirs[str(choice_key(c))][1])]
                return [self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} leaves already: our own answer is aimed at it", purpose=AIM, csi_level=4)
                        for c in cands if str(choice_key(c)) in gone] + \
                       [self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} comes back as it dies", purpose=AIM, csi_level=4)
                        for c in back if len(back) < len(cands)]
            c = min(named, key=lambda c: (str(choice_key(c)) != which, theirs[str(choice_key(c))][1].tapped, str(choice_key(c))))
            return [self.rec({"choice": choice_key(c)}, 500.0, f"{card} was cast for {said}", purpose=AIM, csi_level=2)]
        o, _p = theirs[str(choice_key(c))]
        why = "without it we live through their attack" if killers(ctx).get(str(choice_key(c))) == v else \
            "what it shuts is worth more to us" if 2 * (self.frees(ctx, str(choice_key(c))) or 0.0) > v else "it slows their win the most"
        return [self.rec({"choice": choice_key(c)}, 500.0, f"{top.get('name')} at {_name(c)} ({o.name}): {why} "
                         f"(danger {v:.2f})", purpose=AIM, csi_level=2, danger=round(v, 3))]

    def taken(self, ctx: Any) -> dict[str, str]:
        """The opposing permanents that another answer of ours on the stack takes."""
        return leaving(ctx)

    def meant(self, ctx: Any, ch: dict[str, Any]) -> bound.Aim | None:
        """What the answer that goes out now will be aimed at, for its intention (bound.py): the spell it was chosen for (note_answer), else this
        part's own reply to the target prompt that is about to come, asked with the answer on the stack and nothing noted. An ability stays with
        the permanent it was used for (intent.answers)."""
        card, mem = _name(ch), ctx.memory.__dict__
        if self.player.goldfish or ch.get("action") != "cast":
            return None
        said = mem.get("csi_answer_intent") or {}
        if said.get("turn") == ctx.view.turn and said.get("card") == card:
            return bound.Aim((str(said["target"]),), bound.SPELL, "interact", at=int(said.get("at", -1)))
        e = card_effect(card, ctx.catalogue)
        if e is None or e.damage:                   # damage counts what it has dealt as it is aimed (_ping)
            return None
        there = [{"id": p.id, "name": p.name, "target_type": "permanent"} for o in ctx.view.opponents for p in o.battlefield if may_hit(e, p)]
        if not there:
            return None
        item = {"name": card, "owner": ctx.view.me.name}
        req = replace(ctx.req, message="Select a permanent", legal=replace(ctx.req.legal, choices=there))
        then = copy.copy(ctx)
        then.view, then.memory = copy.copy(ctx.view), copy.copy(ctx.memory)
        then.req, then.kind, then.view.stack = req, "target", [*(ctx.view.stack or []), item]
        then.memory.__dict__.update({k: dict(v) if isinstance(v, dict) else v for k, v in mem.items()})
        got = next(iter(self.stop_target(then) or self.lock_target(then) or self.aim(then)), None)
        hit = next((c for c in there if got is not None and str(c["id"]) == str(got.action.get("choice"))), None)
        return bound.Aim((hit["name"],), bound.PERMANENT, "interact", (str(hit["id"]),)) if hit else None

    def note_removal(self, ctx: Any, ch: dict[str, Any], verdict: Any) -> None:
        """Remember the opposing permanent our removal is cast for, as the reasons that decided it name it (tr-r16 ia-fresh-01 rows 325
        and 326: Cyclonic Rift was cast to answer Birds of Paradise and took an Orc Army). Where the reason is a known engine, that is the
        piece whose loss breaks it (Valley Floodcaller, not one Bird of two)."""
        card = str(ch.get("name") or "")
        e = card_effect(card, ctx.catalogue)
        if self.player.goldfish or e is None:
            return
        there = [(o.name, p) for o in ctx.view.opponents for p in o.battlefield if may_hit(e, p)]
        theirs = {p.name for _o, p in there}
        for c in verdict.contributions:
            if c.get("score", 0) > 0:
                said = str((c.get("features") or {}).get("target") or "")
                hit = said if said in theirs else max((n for n in theirs if n in str(c.get("reason"))), key=len, default="")
                broken = next((n for k in COMBOS if k.id in str(c.get("reason")) and hit in k.pieces for n in k.pieces
                               if n in theirs and f"remove {n}" in k.interrupt), "") if hit else ""
                if hit := broken or hit:
                    called = [(o, str(p.id)) for o, p in there if p.name == hit]          # two players may have one: whose it is, the reason says
                    named = called if len(called) == 1 else [x for x in called if re.search(rf"\b{re.escape(x[0])}\b", str(c.get("reason")))]
                    ctx.memory.__dict__["csi_removal_for"] = (ctx.view.turn, card, hit, named[0][1] if len(named) == 1 else "")
                    return
        ctx.memory.__dict__.pop("csi_removal_for", None)

    def note_search(self, ctx: Any, ch: dict[str, Any], verdict: Any) -> None:
        """Remember the card that our search was cast to find, where no plan of ours but a general adviser's reason decided it."""
        from ..arbiter import decided_level
        ctx.memory.__dict__.pop("csi_search_for", None)
        if self.player.goldfish or decided_level(verdict) not in (None, 6) or "search your library" not in self._rules(ctx, str(ch.get("name"))).lower():
            return
        lead = max((c for c in verdict.contributions if c.get("score", 0) > 0), key=lambda c: c["score"], default=None)
        said = str((lead or {}).get("reason") or "")
        name = max((n for n in self.player.deck_cards if f"fetch {n}" in said), key=len, default="")
        if name:
            ctx.memory.__dict__["csi_search_for"] = (ctx.view.turn, str(ch.get("name")), name)

    def searched_for(self, ctx: Context) -> list[Recommendation]:
        """The search finds what it was cast for (F-001, tr-r22 ia-fresh-06 Kinnan row 90: Crop Rotation for Gaea's Cradle brought Breeding Pool).
        A step of a win is above this."""
        turn, card, name = ctx.memory.__dict__.get("csi_search_for") or (None, "", "")
        top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
        if self.player.goldfish or ctx.kind == "priority" or turn != ctx.view.turn or top is None or top.get("name") != card or "sacrifice" in str(getattr(ctx.req, "message", "") or ""):
            return []
        return [self.rec({"choice": choice_key(c)}, 70.0, f"{card} was cast for {name}", purpose=AIM, csi_level=5) for c in ctx.choices if _name(c) == name][:1]

    def _ping(self, ctx: Any, top: dict, e: Effect, cands: list, theirs: dict, worth: dict[str, float]) -> list[Recommendation]:
        """Damage counts by whether its target can die: what it has taken from us this turn, what is on the stack to come,
        and the chance the trigger comes again (tr-r20 ia-fresh-07 row 58: the 2/2 Kinnan healed, and Birds of Paradise would have died)."""
        mem = ctx.memory.__dict__
        turn, dealt, times, seq = mem.get("csi_damage") or (None, {}, 0, None)
        now_turn = (ctx.view.turn, ctx.view.active_player)          # the view's turn is the round; damage wears off with each player's
        if turn != now_turn:
            dealt, times, seq = {}, 0, None
        waiting = [it for it in ctx.view.stack or [] if _ours_item(ctx, it) and it.get("ability_text") == top.get("ability_text")
                   and not it.get("targets")] if e.again else [top]
        more = 0.0 if not e.again else PING_RUN if times >= 2 else PING_MORE

        def value(c: dict) -> tuple[float, int]:
            _o, p = theirs[str(choice_key(c))]
            left = int(p.toughness or 0) - dealt.get(str(p.id), 0)
            if not p.is_creature or left <= 0 or unpaid_ward(ctx, p):
                return 0.0, 0
            hits = math.ceil(left / e.damage)
            return worth.get(str(p.id), 0.0) * more ** max(0, hits - max(1, len(waiting))), hits

        if more == PING_MORE and ctx.view.my_turn and any(v > 0 and hits <= max(1, len(waiting)) for v, hits in map(value, cands)):
            more = PING_OURS                        # one that matters would die now
        c = max(cands, key=lambda c: (value(c)[0], _name(c)))
        v, hits = value(c)
        if v < SEEN / 3:
            small = self.small_hit(ctx, str(top.get("name")), e.damage * max(1, len(waiting)), cands, theirs, dealt, PING_RUN if more == PING_RUN else 0.0)
            if not small or small[0].score < 0:
                return small
            c = next(c for c in cands if choice_key(c) == small[0].action["choice"])
        key, now = str(choice_key(c)), getattr(ctx.req, "seq", None)
        if now is None or now != seq:                # the same prompt asked twice is one hit
            dealt = {**dealt, key: dealt.get(key, 0) + e.damage}
            mem["csi_damage"] = (now_turn, dealt, times + 1, now)
        if v < SEEN / 3:
            return small
        o, _p = theirs[key]
        return [self.rec({"choice": choice_key(c)}, 500.0, f"{top.get('name')} at {_name(c)} ({o.name}): {hits} hit(s) to go, "
                         f"danger {worth.get(key, 0.0):.2f}", purpose=AIM, csi_level=2, danger=round(v, 3))]

    def ours_only(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """What helps the permanent it is aimed at goes to one of ours, for lands and rocks the one that makes the most mana, or to
        nothing. A step of a win of ours names its own target."""
        if self.player.goldfish or ctx.kind != "target":
            return []
        from ..arbiter import level_of
        top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
        asked = str(getattr(ctx.req, "message", "") or "")
        if top is None or not helps_target(str(top.get("ability_text") or "") or self._rules(ctx, str(top.get("name"))), asked):
            return []
        mine = {str(p.id): p for p in ctx.view.me.battlefield}
        theirs = {str(p.id) for o in ctx.view.opponents for p in o.battlefield}
        off = [c for c in ctx.choices if str(choice_key(c)) in theirs]
        why = f"{top.get('name')} helps the permanent it is aimed at"
        out = [self.rec({"choice": choice_key(c)}, -300.0, f"{why}: not {_name(c)}, an opponent's", purpose=AIM, csi_level=4) for c in off]
        ours = [c for c in ctx.choices if str(choice_key(c)) in mine]
        if not off or any(r.score > 0 and level_of(r) <= 5 and str(r.action.get("choice")) in mine for r in recs):
            return out
        makes = {p.id: n for n, p in clock.produced(self._our_seat(ctx))}

        def use(c: dict) -> tuple[float, str]:
            p = mine[str(choice_key(c))]
            return (makes.get(str(p.id), 0.0) if p.tapped else 0.0), _name(c)
        best = max(ours, key=use, default=None)
        if best is not None and (use(best)[0] > 0 or not ctx.req.legal.can_pass):
            out.append(self.rec({"choice": choice_key(best)}, 30.0, f"{why}: {_name(best)}", purpose=AIM, csi_level=5))
        return out

    def gift(self, ctx: Context) -> list[Recommendation]:
        """Into the Flood Maw asks whether an opponent gets a Fish: with it the spell reaches any nonland permanent, not creatures alone. Worth it
        where the clock prices what only the gift reaches above the best creature."""
        if self.player.goldfish or ctx.kind != "ask" or not str(getattr(ctx.req, "message", "") or "").startswith("Promise an opponent"):
            return []
        top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
        m = GIFTED.search(self._rules(ctx, str(top.get("name")))) if top is not None else None
        plain, wide = (effect_of(m.group(1)), effect_of(m.group(2))) if m else (None, None)
        if plain is None or wide is None:
            return []
        # a creature whose attack it was to stop needs no gift, and is what it will be aimed at (combat_target; tr-r20 ia-seen-08 Kinnan row 225)
        mem = ctx.memory.__dict__.get("csi_combat_target")
        body = next((p for o in ctx.view.opponents if mem and mem[0] == ctx.view.turn and mem[1] == o.name
                     for p in o.battlefield if p.is_creature and may_hit(plain, p)), None)
        if body is not None:
            return [self.rec({"choice": "no"}, 40.0, f"{top.get('name')} is for {mem[1]}'s attack: a creature needs no gift", purpose=AIM, csi_level=5)]
        worth = self._values(ctx, wide.to)

        def best(e: Effect) -> tuple[float, str]:
            return max(((worth.get(str(p.id), 0.0), p.name) for o in ctx.view.opponents for p in o.battlefield if may_hit(e, p)), default=(0.0, "nothing"))
        (few, creature), (more, name) = best(plain), best(wide)
        if more < few + SEEN:
            return []
        return [self.rec({"choice": "yes"}, 40.0, f"{top.get('name')} with the gift reaches {name} (danger {more:.2f}), without it only {creature} "
                         f"({few:.2f})", purpose=AIM, csi_level=5)]

    def small_target_vetoes(self, ctx: Context, recs: list[Recommendation], kind: str) -> list[Recommendation]:
        """An instant answer waits when nothing it can hit is worth it. A play a line of ours or the defence asks for is not held."""
        if self.player.goldfish or kind != "priority":
            return []
        from ..arbiter import level_of
        out, cache = [], {}
        for c in ctx.choices:
            name = _name(c)
            if c.get("action") not in ("cast", "activate") or not name:
                continue
            key = choice_key(c)
            asks = [r for r in recs if str(r.action.get("choice")) == str(key) and r.score > 0]
            if not asks or any(level_of(r) <= 5 for r in asks):
                continue
            if c["action"] == "activate" and not any("hannel" in str(a) for a in c.get("playable_abilities") or []):
                continue
            if HELPS.search(self._rules(ctx, name)) and card_effect(name, ctx.catalogue) is None:
                if max(asks, key=lambda r: r.score).specialist == "removal":
                    out.append(self.rec({"choice": key}, -1000.0, f"{name} protects the creature it targets: it removes nothing",
                                        purpose="keep an answer", csi_level=4))
                continue
            e = card_effect(name, ctx.catalogue, hand=True)
            if e is None or "overload" in self._rules(ctx, name) and ctx.view.available_mana() >= 7:
                continue
            if (stops_spells(name) or "counter target" in self._rules(ctx, name)) and any(not _ours_item(ctx, it) for it in ctx.view.stack or []):
                continue                            # it may be meant for the stack
            if (e.to, e.dies) not in cache:
                cache[e.to, e.dies] = self._worth_for(ctx, e)
            best = max(((cache[e.to, e.dies].get(str(p.id), 0.0), p.name, o.name) for o in ctx.view.opponents for p in o.battlefield if may_hit(e, p)),
                       default=(0.0, "nothing", ""))
            # announced for one permanent and going to another by our aim: then it has to be worth the card there
            said = {p.name for o in ctx.view.opponents for p in o.battlefield if any(p.name in r.reason for r in asks)}
            # all we hold against the win that comes next is not spent on a later one (F-001, tr-r22 ia-seen-15 Hashaton row 72: Swords to Plowshares
            # at Bloom Tender, Sisay 2.6 turns from its win, with Basalt Monolith in Kinnan's hand and its turn next)
            less = posture.f(ctx, "disruption", -1)
            race = self._race(ctx, stack=True) if best[0] >= WORTH * less else []
            soon = self.only_stop(ctx, name, race) if race and race[0][0].name != best[2] else 0.0
            # (more than the card: 0.50 for Grand Abolisher alone took the free Deadly Rollick meant for Kraum, F-001, tr-r21 ia-fresh-11 RogSi row 144)
            if best[0] * (1.0 - soon) < (WORTH * less if best[1] in (said or best) and not soon else ELSEWHERE * less + 0.001) + self._exiles(ctx, name):
                why = f"the most it can hit is {best[1]} (danger {best[0]:.2f})" + (
                    f", and it is all we hold against {race[0][0].name}, who wins next ({race[0][2].turns:.1f} turns)" if soon else "")
                out.append(self.rec({"choice": key}, -1000.0, f"{name} waits: {why}", purpose="keep an answer", csi_level=4))
            elif said and best[1] not in said:                # the record names the permanent it will go to, not the adviser's
                out.append(self.rec({"choice": key}, 0.01, f"{name} goes to {best[1]} (danger {best[0]:.2f}): its loss slows a win the most",
                                    purpose=AIM, csi_level=6, target=best[1]))
        return out

    def _exiles(self, ctx: Any, name: str) -> float:
        """What the removal costs besides itself: with no mana for it a blue card is exiled, and where every other one is an answer too, that is
        the price of the cheapest (tr-r17 ia-seen-05 rows 71 to 73: Snapback, for Force of Negation)."""
        from .answers import PITCHED, price
        if "exile a blue card from your hand rather than pay" not in self._rules(ctx, name):
            return 0.0
        state = self.player._plan_state(ctx)
        if state is None or pay(state, card_cost(name, ctx.catalogue)) is not None:
            return 0.0
        blue = [h.name for h in ctx.view.hand if h.name != name and not h.is_land and is_blue(h.card)]
        return PITCHED + min((price(n, "") if stops_spells(n) else 0.0 for n in blue), default=0.0)

    @staticmethod
    def _rules(ctx: Any, name: str) -> str:
        return " | ".join(clean(tuple(((ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}).get("rules") or ())))
