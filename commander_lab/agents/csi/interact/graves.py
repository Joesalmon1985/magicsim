"""Exiling a card from a graveyard (Extirpate) as the answer to an opposing spell that wins with it: a creature about to return, an exiler
about to be cast again. It is read from the rules text; with nothing on the stack that needs the card, the answer waits.
And putting a whole graveyard back (Endurance) as the answer to a win with an empty library.
"""

from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..arbiter import level_of
from ..cardfacts import LIBRARY_EXILERS, ORACLE
from ..specialist import _name, _ours_item
from ..stackread import handled
from .abilities import _devotion, wins_as_it_resolves
from . import clock
from .lines import clean, lines

AIM = "aim an answer"
SOON = 2.0                       # turns: a win from a graveyard for which the creature that takes that graveyard is kept
PRICE = 0.3                      # it hits few things, and those late
REFILLS = re.compile(r"target player (?:puts all the cards from|shuffles) their graveyard (?:on the bottom of|into) their library")


def emptied(ctx: Any) -> str:
    """The opponent who is about to win with an empty library and whose graveyard, put back, is more than that win allows: Thassa's
    Oracle's trigger is on the stack, its condition holds, and nothing of theirs on the stack exiles a library once more. Before the
    library is gone the same cards would only go with it."""
    stack = list(ctx.view.stack or [])
    for i, it in enumerate(stack):
        opp = next((o for o in ctx.view.opponents if o.name == (it.get("controller") or it.get("owner"))), None)
        text = clean((str(it.get("ability_text") or ""),))[0]
        if opp is None or "devotion to blue" not in text or not wins_as_it_resolves(text, opp) or handled(i, stack):
            continue
        if int(opp.library_size or 0) + len(opp.graveyard or []) > _devotion(opp) and not any(
                str(x.get("name")) in LIBRARY_EXILERS and not x.get("ability_text") for x in stack):
            return opp.name
    return ""


def fed(view: Any) -> str:
    """The opponent whose graveyard feeds a win, the active one first."""
    for o in sorted(view.opponents, key=lambda o: o.name != view.active_player):
        yard = {str(g.get("name")) for g in o.graveyard or [] if isinstance(g, dict)}
        if getattr(o, "alive", True) and (ORACLE in yard or yard and any(p.name == "Underworld Breach" for p in o.battlefield)):
            return o.name
    return ""


class Graves:
    def refills(self, ctx: Any, name: str) -> bool:
        return bool(REFILLS.search(" | ".join(clean(self._rules(ctx, name).split(" | ")))))

    def refill(self, ctx: Context) -> list[Recommendation]:
        """A graveyard put back into the library of the player who is about to win without one (tr-r16 ia-seen-06 row 91), and that
        player as the target. The same for a graveyard that feeds a win: Endurance, evoked in reply to a Breach loop, went to another player's two
        cards (F-001, tr-r21 ia-fresh-03 Kinnan row 60)."""
        if self.player.goldfish or ctx.kind not in ("priority", "target"):
            return []
        ours = [it for it in ctx.view.stack or [] if _ours_item(ctx, it) and self.refills(ctx, str(it.get("name")))]
        who = emptied(ctx) or ctx.kind == "target" and (self.last_yard(ctx) or fed(ctx.view))
        if not who:
            return self.pieces_in_yard(ctx, ours[0]) if ctx.kind == "target" and ours else []
        if ctx.kind == "target":
            return [self.rec({"choice": choice_key(c)}, 800.0, f"{ours[0].get('name')} at {who}: " + (
            "their library is empty, the graveyard goes back into it" if emptied(ctx) else "their graveyard feeds a win"),
                             purpose=AIM, csi_level=2) for c in ctx.choices if ours and _name(c) == who][:1]
        return [] if ours else [self.rec({"choice": choice_key(c)}, 390.0, f"stop a win: {_name(c)} puts {who}'s graveyard back into the empty library",
                                         purpose=AIM, csi_level=2, target=who)
                                for c in ctx.choices if c.get("action") == "cast" and self.refills(ctx, _name(c))][:1]

    def pieces_in_yard(self, ctx: Context, item: dict) -> list[Recommendation]:
        """Nobody wins from a graveyard yet: the one that goes back is the one whose loss sets its owner back the most, then the one with the most
        pieces of its owner's lines (F-001, tr-r22 ia-seen-02 Kinnan row 124: Endurance took four cards of RogThras, and Blue Farm won with the
        Underworld Breach and the Brain Freeze that lay in its own)."""
        cat, v, best = ctx.catalogue, ctx.view, None
        locked = clock._locked(v)
        for o in v.opponents:
            c = next((c for c in ctx.choices if _name(c) == o.name), None)
            yard = {str(g.get("name")) for g in o.graveyard or [] if isinstance(g, dict)}
            if c is None or not yard or not getattr(o, "alive", True):
                continue
            seat = clock.seat_of(o, cat, self.commanders().get(o.name, ()), self.shown(ctx).get(o.name), clock.away(v, o))
            bare = clock.seat_of(SimpleNamespace(**{k: getattr(o, k, None) for k in ("name", "battlefield", "commanders", "hand_size", "library_size", "life")}, graveyard=[]), cat,
                                 self.commanders().get(o.name, ()), self.shown(ctx).get(o.name), clock.away(v, o))
            lost = round(clock.read_seat(seat, cat, locked).pressure - clock.read_seat(bare, cat, locked).pressure, 1)
            held = sorted(yard & {s.name for ln in lines(cat) if ln.of(seat.deck) for s in ln.slots})
            if (lost > 0 or held) and (best is None or (lost, len(held), o.name) > best[:3]):
                best = (lost, len(held), o.name, c, held)
        if best is None:
            return []
        return [self.rec({"choice": choice_key(best[3])}, 60.0, f"{item.get('name')} at {best[2]}: {', '.join(best[4]) or 'what it casts again'} in that graveyard", purpose=AIM, csi_level=5)]

    def yard_waits(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """A creature with flash that puts a graveyard back as it enters is an answer in hand to an opponent whose deck wins out of its graveyard: with that
        win near and nothing there to take yet it is a body and no more, and comes at the end step before our turn with the same mana (F-258, tr-r24
        ia-fresh-08 Kinnan row 75: Endurance in our main phase of turn 2, RogSi 1.2 turns from a win, and Underworld Breach on that turn). Not
        what a plan or another rule asks for."""
        v, cat = ctx.view, ctx.catalogue
        csi = getattr(ctx, "csi", None)
        if self.player.goldfish or ctx.kind != "priority" or csi is not None and csi.base.win_now.won or \
                v.step == "END_TURN" and not v.my_turn and self.ledger.after.get(v.active_player, v.me.name) == v.me.name:
            return []
        asked = {str(r.action.get("choice")) for r in recs if r.score > 0 and level_of(r) <= 5}
        bodies = [c for c in ctx.choices if c.get("action") == "cast" and str(choice_key(c)) not in asked and self.refills(ctx, _name(c))
                  and "Creature" in ((cat.get(_name(c)) or {}).get("types") or ()) and any(str(r).strip().lower() == "flash" for r in (cat.get(_name(c)) or {}).get("rules") or ())]
        near = next((o.name for o, seat, c in self._race(ctx) if c.turns < SOON and any(ln.from_graveyard and ln.of(seat.deck) for ln in lines(cat))), "") if bodies else ""
        return [self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} waits: it takes the graveyard that {near} may win from, and comes at the end step before our turn",
                         purpose="keep an answer", csi_level=4, any_payment=True) for c in bodies] if near else []

    def takes_from_graveyard(self, ctx: Any, name: str) -> bool:
        text = self._rules(ctx, name).lower()
        return "target card in a graveyard" in text and "exile" in text

    def grave_answer(self, ctx: Any, case: Any) -> str:
        """The card in its caster's graveyard without which the spell does not win, "" when there is none."""
        opp = next((o for o in ctx.view.opponents if o.name == (case.item.get("controller") or case.item.get("owner"))), None)
        if opp is None or case.ours or case.turns >= 0 or case.item.get("ability_text"):
            return ""
        whole = self._opposing(ctx, case.item, False, opp)
        if whole is None or whole.turns >= 0:
            return ""                       # it only guards the winning spell: no card of the graveyard is what it wins with
        names = sorted({str(g.get("name")) for g in opp.graveyard or [] if isinstance(g, dict)})
        for n in names:
            if "Basic" in ((ctx.catalogue.get(n) if ctx.catalogue is not None else None) or {}).get("supertypes", ()):
                continue
            left = SimpleNamespace(**{k: getattr(opp, k) for k in ("name", "battlefield", "commanders", "hand_size", "library_size", "life")},
                                   graveyard=[g for g in opp.graveyard if not isinstance(g, dict) or str(g.get("name")) != n])
            then = self._opposing(ctx, case.item, False, left)
            if then is not None and then.turns >= 0:
                return n
        return ""

    def grave_target(self, ctx: Context) -> list[Recommendation]:
        turn, name, who = ctx.memory.__dict__.get("csi_grave_target") or (None, "", "")
        top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
        if ctx.kind != "target" or turn != ctx.view.turn or top is None or not self.takes_from_graveyard(ctx, str(top.get("name"))):
            return []
        theirs = {str(g.get("id")) for o in ctx.view.opponents if o.name == who for g in o.graveyard or [] if isinstance(g, dict)}
        return [self.rec({"choice": choice_key(c)}, 800.0, f"{top.get('name')} at {name}: they win with it", purpose=AIM, csi_level=2)
                for c in sorted((c for c in ctx.choices if _name(c) == name), key=lambda c: str(choice_key(c)) not in theirs)][:1]      # not another player's copy
