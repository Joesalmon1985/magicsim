"""When an activated or triggered ability on the stack is worth an answer that stops abilities, and which one it is aimed at.

The same question as for a spell (counters.py), asked of the ability's own words: a win where its condition holds now, a search that
brings a card, a creature that arrives as a copy or from the graveyard, or the step of a line that is in play. An ability that wins
or completes a line on another player's turn wins on that turn. Public information only.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..cardfacts import ABILITY_COUNTERS, COUNTER_BODIES
from ..specialist import _name, _ours_item
from . import clock, tonight
from .lines import clean, mana_cost
from .redirects import turns_abilities
from .resolve import FINISH, SET_BACK, ability_found, arrive

AIM = "aim an answer"
UNTAPS = re.compile(r"\buntap (?:x|\w+)? ?(?:other )?target\b|\btarget [^|]*?\. untap (?:that|those) (?:creature|permanent|artifact|land)s?\b")
AGAIN = 0.5                      # of a line in play that is still there on the next turn when one step of it is stopped


def _devotion(opp: Any, colour: str = "U") -> int:
    return sum(str((p.card or {}).get("mana_cost") or "").count(colour) for p in opp.battlefield)


def wins_as_it_resolves(text: str, opp: Any) -> bool:
    """The ability says it wins the game and its condition holds now (Thassa's Oracle: the devotion to blue reaches the library)."""
    if "you win the game" not in text:
        return False
    return "devotion to blue" not in text or int(opp.library_size or 0) <= _devotion(opp)


def _arrives(text: str, opp: Any, catalogue: Any) -> str:
    """The creature a triggered ability brings from the graveyard: the last one that came there."""
    if not re.search(r"token that's a copy of that card|return (?:that|the) (?:creature )?card[^.]*to the battlefield", text):
        return ""
    for g in reversed(opp.graveyard or []):
        n = str(g.get("name")) if isinstance(g, dict) else ""
        if "Creature" in ((catalogue.get(n) if catalogue is not None else None) or {}).get("types", ()):
            return n
    return ""


class Abilities:
    @staticmethod
    def stops_abilities(ctx: Any) -> bool:
        return any(c.get("action") == "cast" and _name(c) in ABILITY_COUNTERS for c in ctx.choices)

    @staticmethod
    def _shuts(ctx: Any) -> bool:
        """The answer also stops the permanent's further activations this turn (Trickbind): its next search is on the next turn."""
        return any(c.get("action") == "cast" and _name(c) in ABILITY_COUNTERS and "can't be activated this turn"
                   in " ".join(clean(((ctx.catalogue.get(_name(c)) or {}).get("rules") or ()))) for c in ctx.choices)

    def ability_worth(self, ctx: Any, it: dict, locked: Any) -> tuple[float, float, float, str, tuple[str, ...]] | None:
        """(pressure it brings, the clock once it resolves, the clock if it does not, the line, what that still needs) of an opposing
        ability on the stack."""
        v, cat = ctx.view, ctx.catalogue
        opp = next((o for o in v.opponents if o.name == (it.get("controller") or it.get("owner"))), None)
        text = clean((str(it.get("ability_text")),))[0]
        source = str(it.get("source_card") or it.get("name"))
        if opp is None or not text:
            return None
        seat = clock.seat_of(opp, cat, self.commanders().get(opp.name, ()), self.shown(ctx).get(opp.name), clock.away(v, opp))
        board = (getattr(ctx.req, "observation", None) or {}).get("board") or []
        now = tonight.tonight_of(opp, seat, next((b for b in board if b.get("name") == opp.name), {}))

        def read(s: clock.Seat) -> clock.Clock:
            if v.active_player != opp.name:
                return clock.read_seat(s, cat, locked)
            return tonight.read_tonight(s, cat, now, locked, not tonight.endless(s, cat, locked) or tonight.outlet(s, cat, now, locked))
        if wins_as_it_resolves(text, opp):
            after = clock.read_seat(replace(seat, graveyard=seat.graveyard | {source}), cat, locked)
            return FINISH, -1.0, max(0.0, after.turns), f"{source} wins the game", ()
        asks = re.search(r"you may pay ((?:\{[^}]+\})+)\. if you do", text)
        if asks and mana_cost(asks.group(1))[0] > tonight.mana_left(seat, now):
            return None                                     # they cannot pay for it
        came, found = _arrives(text, opp, cat), ability_found(text, source, cat)
        src = next((p for p in seat.pieces if p.name == source), None)
        if came:
            yes, no = read(arrive(seat, came, cat)), read(seat)
            kept = no.pressure
        elif found:
            grown = [w if "less than" not in w.what or src is None else replace(w, most=src.power - 1 + ("or equal" in w.what)) for w, _free in found]
            yes = read(replace(seat, found=seat.found + tuple((w, free) for w, (_w, free) in zip(grown, found))))
            no = clock.read_seat(seat, cat, locked) if self._shuts(ctx) and v.active_player == opp.name and re.match(r"[^\".]*:", text) else read(seat)
            kept = no.pressure
        elif (back := frozenset(str(t.get("id")) for t in it.get("targets") or []) & {p.id for p in seat.pieces}) and UNTAPS.search(text) \
                and v.active_player == opp.name and tonight.stands_still(seat, cat, now, back):
            # the engine waits for this untap alone: without it the turn has what is up and floating (F-160, tr-r22 ia-fresh-07 row 107: Ioreth at
            # the tapped Marvin and Selvala, one mana floating, and Deflecting Swat free in our hand)
            yes = tonight.read_tonight(seat, cat, replace(now, up=now.up | back), locked, tonight.outlet(seat, cat, replace(now, up=now.up | back), locked))
            no = tonight.read_tonight(seat, cat, now, locked, False)
            kept = min(no.pressure, AGAIN * yes.pressure) if no.turns >= 0 else no.pressure
        elif UNTAPS.search(text) and v.active_player == opp.name and tonight.mana_left(seat, now) <= 0:
            # their sources are used up: what it untaps is the mana the turn goes on with (tr-r20 ia-seen-01 row 87: Magus of the Candelabra
            # at the tapped Gaea's Cradle, nothing else of theirs untapped, and Deflecting Swat in our hand)
            then = replace(now, up=now.up | back)
            if not back or tonight.mana_left(seat, then) <= 0:
                return None
            yes = tonight.read_tonight(seat, cat, then, locked, not tonight.endless(seat, cat, locked) or tonight.outlet(seat, cat, then, locked))
            no = clock.read_seat(seat, cat, locked)
            no = replace(no, turns=max(0.0, no.turns), pressure=min(no.pressure, AGAIN * yes.pressure))
            kept = no.pressure
        elif UNTAPS.search(text) and v.active_player == opp.name and back and \
                (got := self._untap_wins(seat, cat, now, back, locked)) is not None:
            yes, no = got
            kept = min(no.pressure, AGAIN * yes.pressure)
        elif src is not None:                               # a step of a line that is in play: stopped, the line waits for the next turn
            yes, no = read(seat), read(clock.without(seat, src.id))
            if yes.turns >= 0 or no.turns < 0 or yes.missing:
                return None
            kept = max(no.pressure, AGAIN * yes.pressure)
        else:
            return None
        gain = yes.pressure - kept
        if not yes.turns < 0 <= no.turns:
            gain *= min(1.0, max(0.0, no.turns - yes.turns) / SET_BACK)
        return (round(gain, 3), yes.turns, no.turns, yes.line, yes.missing) if gain > 0 else None

    @staticmethod
    def _untap_wins(seat: clock.Seat, cat: Any, now: Any, back: frozenset, locked: Any) -> tuple[clock.Clock, clock.Clock] | None:
        """(the turn with what the ability untaps, the turn without it) where some mana is left, and with the untapped source it pays for a win
        that waits a turn without: Sisay's next search asks for five, and Bloom Tender untapped makes three of them (F-160 again, tr-v9
        ia-fresh-03 s3 rows 130 to 134: Loki's Scepter, Tyvar and Derevi at the one Bloom Tender, and Redirect Lightning in our hand)."""
        def read(at: Any) -> clock.Clock:
            return tonight.read_tonight(seat, cat, at, locked, not tonight.endless(seat, cat, locked) or tonight.outlet(seat, cat, at, locked))
        then = replace(now, up=now.up | back)
        if tonight.mana_left(seat, then) <= tonight.mana_left(seat, now):
            return None
        yes, no = read(then), read(now)
        return (yes, no) if yes.turns < 0 <= no.turns else None

    def ability_target(self, ctx: Context) -> list[Recommendation]:
        """Our answer to an ability asks for its target: the opposing ability that brings the most. The engine names the objects by their
        source or their words where it can; without either every one is called "Ability"."""
        if self.player.goldfish or ctx.kind != "target":
            return []
        stack = list(ctx.view.stack or [])
        top = next((it for it in reversed(stack) if _ours_item(ctx, it)), None)
        name = str((top or {}).get("name"))
        meant = (ctx.memory.__dict__.get("csi_answer_intent") or {}).get("target")
        turn, body = turns_abilities(name, ctx.catalogue), name in COUNTER_BODIES       # a creature's own ability answers as it enters
        if (turn or body) and (any(str(it.get("name")) == meant and not it.get("ability_text") for it in stack) or top.get("targets")):
            return []
        if top is None or bool(top.get("ability_text")) != body or not turn and name not in ABILITY_COUNTERS or top.get("targets"):
            return []
        locked = clock._locked(ctx.view)
        theirs = [(w[0] if (w := self.ability_worth(ctx, it, locked)) is not None else 0.0, i, it) for i, it in enumerate(stack)
                  if it.get("ability_text") and not _ours_item(ctx, it) and (not turn or self.turns_away(ctx, it))]
        for gain, _i, it in sorted(theirs, key=lambda x: (-x[0], x[2].get("name") != meant, -x[1])):
            source, text = str(it.get("source_card") or it.get("name")), clean((str(it.get("ability_text")),))[0]
            named = [c for c in ctx.choices if (c.get("source_card") == source or _name(c) == source) and c.get("target_type") != "permanent"
                     or c.get("ability_text") and clean((str(c["ability_text"]),))[0] == text]
            if not named and len(theirs) == 1:
                named = [c for c in ctx.choices if _name(c) == "Ability"]
            if named and gain > 0:
                return [self.rec({"choice": choice_key(named[0])}, 800.0, f"{top.get('name')} at {source}'s ability: it brings {gain:.2f}",
                                 purpose=AIM, csi_level=2)]
        return []
