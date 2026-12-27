"""What our win meets when it is tried now, and when it is held: who could answer it, what of ours covers it, and whether we live to try it later.

Facts for the part that decides (csi/pace.py asks through port.py), from what everyone sees: hand sizes, the mana that is up, the colours of the commanders, the
counters a player has shown, the cards known to be in a hand. Nothing here decides. The rates are counted from the six lists of the project: the
instants, flash cards and channel lands that stop a spell, a creature or an artifact of a win, by colour, among a hundred cards.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ...competitive.roles import role_of
from ...generalist.core import Recommendation, choice_key
from .. import elsewhere, own_pieces, payment, resources
from ..answer_facts import free_now
from ..cardfacts import SHIELDS, can_counter, identity, stops_spells
from ..specialist import _name, _ours_item
from .protect import PROTECT, shield_kind
from .threats import _mana_sources, _untapped_mana, combat_threats
from . import clock

# colour: (that one card answers for nothing, that it does with a mana for it)
RATES = {"U": (.06, .06), "R": (.012, .015), "B": (.01, .01), "W": (.003, .015), "G": (.003, .015)}
SHOWN = .10                     # a player who has shown a counter this game plays more of them than the rates say
KNOWN = .9                      # an answer everybody saw go to that hand, and that can be paid
AFTER = 1                       # cards a hand gains until our next turn
MEM = "csi_cover_for"           # (turn, the search we cast for protection, the card it is for)


class Standing:
    """The part's reading of a win of ours; ``self.rec`` is Interaction's."""

    def against_win(self, ctx: Any) -> dict[str, Any] | None:
        """{"risk": the chance that somebody answers our win now, "later": on our next turn, everything untapped and a card more in each hand,
        "open": how many who could answer have mana up, "cards": in their hands, "who": their names}. None in a goldfish game; a risk of 0
        where nobody can: no cards, no mana and no free answer in the colours, or a shield of ours in play."""
        if self.player.goldfish:
            return None
        v, cat = ctx.view, ctx.catalogue
        quiet = any(p.name in SHIELDS or shield_kind(p.rules) == 2 for p in v.me.battlefield) and v.my_turn
        shown: dict[str, int] = defaultdict(int)
        for _t, name, owner in ctx.memory.__dict__.get("csi_opp_spells") or ():
            shown[owner] += stops_spells(name)
        now = later = 1.0
        who, up, cards = [], 0, 0
        for o in v.opponents:
            if not getattr(o, "alive", True):
                continue
            colours = frozenset().union(*(identity(c, cat) for c in self.commanders().get(o.name, ()) or o.commanders or ())) or frozenset("WUBRG")
            known = {n for n in self.ledger.open.of(o.name) if stops_spells(n)}

            def chance(hand: int, mana: int) -> float:
                if hand <= 0:
                    return 0.0
                one = sum(RATES[c][0] + (RATES[c][1] * min(2, mana) / 2 if mana else 0.0) for c in sorted(colours) if c in RATES)
                p = 1.0 - (1.0 - min(.5, one)) ** hand
                if shown[o.name]:
                    p = min(.95, p + SHOWN * shown[o.name])
                if any(mana >= int((cat.get(n) or {}).get("mana_value") or 0) or role_of(n, cat).get("free", "none") != "none" for n in known):
                    p = max(p, KNOWN)
                return p
            mana = _untapped_mana(o)
            p = 0.0 if quiet else chance(int(o.hand_size or 0), mana)
            now *= 1.0 - p
            later *= 1.0 - chance(int(o.hand_size or 0) + AFTER, _mana_sources(o))
            if p >= .02:
                who.append(o.name)
                up += mana > 0
                cards += int(o.hand_size)
        return {"risk": round(1.0 - now, 3), "later": round(1.0 - later, 3), "open": up, "cards": cards, "who": who}

    # -- what covers it ----------------------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _covering(ctx: Any, name: str) -> int:
        """1: a shield, after which opponents cannot answer; 2: a card that answers their answer; 0: neither."""
        cat = ctx.catalogue
        card = (cat.get(name) if cat is not None else None) or {}
        if name in SHIELDS or shield_kind(card.get("rules")):
            return 1
        return 2 if can_counter(name, "Force of Will", cat) or role_of(name, cat).adviser == "redirect" else 0

    def _cover_ready(self, ctx: Any, name: str, pieces: Any, beside: Any) -> bool:
        need, blue = own_pieces.fuel(ctx, name)
        if need and ctx.view.my_turn and "not your turn" not in " ".join(str(r) for r in (ctx.catalogue.get(name) or {}).get("rules") or ()):
            if sum(n not in pieces for n in blue) >= need:
                return True
        elif not need and self._covering(ctx, name) == 2 and free_now(ctx, name):
            return True
        cost = payment.answer_cost(ctx, name) or str((ctx.catalogue.get(name) or {}).get("mana_cost") or "")
        return bool(cost) and "X" not in cost and bool(beside(cost))

    def covered_by(self, ctx: Any, pieces: Any, beside: Any) -> str:
        """The card in our hand that protects a win of these pieces now: free, or paid by what the win leaves (``beside(cost)``); "" for none."""
        held = sorted({h.name for h in ctx.view.hand if h.name not in pieces and self._covering(ctx, h.name)}, key=lambda n: (self._covering(ctx, n), n))
        return next((n for n in held if self._cover_ready(ctx, n, pieces, beside)), "")

    def cover_ahead(self, ctx: Any, pieces: Any) -> tuple[int, int, bool]:
        """(protection held but not payable now, how much of it our library still holds, whether a search we can cast brings one)."""
        held = {h.name for h in ctx.view.hand if h.name not in pieces and self._covering(ctx, h.name)}
        left = {n for n in self._unseen(ctx) if self._covering(ctx, n)}
        return len(held), len(left), any(c for c, _n in self._searches(ctx, pieces, left))

    def _unseen(self, ctx: Any) -> set[str]:
        v = ctx.view
        yard = {str(g.get("name")) for g in [*(v.me.graveyard or []), *(getattr(v, "my_exile", None) or [])] if isinstance(g, dict)}
        return set(self.player.deck_cards or ()) - {h.name for h in v.hand} - {p.name for p in v.me.battlefield} - yard - elsewhere.away(ctx)

    def _searches(self, ctx: Any, pieces: Any, left: set[str]) -> list[tuple[dict, str]]:
        cat, out = ctx.catalogue, []
        yard = {str(g.get("name")) for g in ctx.view.me.graveyard or [] if isinstance(g, dict)}
        if ctx.kind != "priority" or not ctx.view.my_turn or ctx.view.stack:
            return []
        for c in ctx.choices or []:
            n = _name(c)
            if c.get("action") != "cast" or n in pieces:
                continue
            if "at random" in " ".join(str(r) for r in (cat.get(n) or {}).get("rules") or ()) and any(h.name in pieces for h in ctx.view.hand):
                continue                            # Gamble throws a card of the win away as easily as another
            s = self._to_hand(n, cat, yard) or self._on_top(n, cat)
            found = [x for x in left if s is not None and s.finds(cat.get(x))]
            if found:
                out.append((c, min(found, key=lambda x: self._liking(ctx, x, pieces | {n}))))
        return out

    def _liking(self, ctx: Any, name: str, pieces: Any) -> tuple:
        """Which protection a search takes first: what costs nothing or one mana, a shield before an answer of the same price."""
        need, blue = own_pieces.fuel(ctx, name)
        free = sum(n not in pieces for n in blue) >= need if need else self._covering(ctx, name) == 2 and free_now(ctx, name)
        price = 0 if free else int((ctx.catalogue.get(name) or {}).get("mana_value") or 0)
        return (max(1, price), self._covering(ctx, name), price, name)

    def seek_cover(self, ctx: Any, pieces: Any, spare: Any) -> list[Recommendation]:
        """While a win is held for protection: a shield that stays in play is put down, or a search brings one. ``spare(cost)``: whether mana that the held
        win does not need pays for it."""
        v, mem = ctx.view, ctx.memory.__dict__
        if self.player.goldfish or not v.my_turn:
            return []
        price = lambda c: str(c.get("mana_cost") or (ctx.catalogue.get(_name(c)) or {}).get("mana_cost") or "")
        if ctx.kind == "priority":
            if v.stack or not v.is_main_phase:
                return []
            lasting = [c for c in ctx.choices or [] if c.get("action") == "cast" and _name(c) not in pieces and
                       (_name(c) in SHIELDS or shield_kind((ctx.catalogue.get(_name(c)) or {}).get("rules")) == 2) and spare(price(c))]
            if lasting:
                c = min(lasting, key=lambda c: (len(price(c)), _name(c)))
                return [self.rec({"choice": choice_key(c)}, 500.0, f"{_name(c)} now: the win we hold goes behind it", purpose=PROTECT, csi_level=2)]
            if any(self._covering(ctx, h.name) and h.name not in pieces for h in v.hand):
                return []                                   # one we hold will do, once its mana is there
            ways = [(c, n) for c, n in self._searches(ctx, pieces, {n for n in self._unseen(ctx) if self._covering(ctx, n)}) if spare(price(c))]
            if not ways:
                return []
            c, n = min(ways, key=lambda x: (self._liking(ctx, x[1], pieces), len(price(x[0])), _name(x[0])))
            mem[MEM] = (v.turn, _name(c), n)
            return [self.rec({"choice": choice_key(c)}, 490.0, f"{_name(c)} for {n}: protection for the win we hold", purpose=PROTECT, csi_level=2, target=n)]
        told = mem.get(MEM) or (None, "", "")
        top = next((it for it in reversed(v.stack or []) if _ours_item(ctx, it)), None)
        if ctx.kind not in ("target", "choose_choice") or top is None or told[0] != v.turn or str(top.get("name")) != told[1]:
            return []
        c = next((c for c in ctx.choices or [] if _name(c) == told[2]), None)
        if c is None:
            some = [c for c in ctx.choices or [] if self._covering(ctx, _name(c))]
            c = min(some, key=lambda c: self._liking(ctx, _name(c), pieces), default=None)
        return [self.rec({"choice": choice_key(c)}, 1000.0, f"{_name(c)}: protection for the win we hold", purpose=PROTECT, csi_level=2, target=_name(c))] if c is not None else []

    # -- whether we live to try it later -----------------------------------------------------------------------------------------------------------
    def beaten(self, ctx: Any, pieces: Any = ()) -> str:
        """Why a win that waits may never come: an opponent about to win whom nothing we hold stops, or an attack we do not live through. "" for neither.
        ``pieces``: the cards of that win; one spent on an answer ends it, so none of them counts as one."""
        if self.player.goldfish:
            return ""
        attack = next((t for t in combat_threats(ctx.view)), None)
        if attack is not None:
            return f"{attack.opponent}'s attack: {attack.why}"
        race = self._race(ctx)
        if not race or race[0][2].turns >= clock.NEAR:
            return ""
        if self._best(ctx, {h.name for h in ctx.view.hand} - set(pieces), race, self.player._plan_state(ctx))[1]:
            return ""
        return f"{race[0][0].name} is {max(0.0, race[0][2].turns):.1f} turns from winning, and nothing we hold stops it"


__all__ = ["Standing"]
