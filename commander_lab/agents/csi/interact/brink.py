"""The attack we would not live through: the mana for what gets us through it stays, and the card after which we cannot lose this turn is cast
as we would.

That moment is read where nothing of ours can come between it and us any more: blocks are made and what comes through takes our life, the
ability that wins an opponent the game is on top of the stack with its condition met, or a spell or ability there deals us as much as we have.
Where such a card covers a win of our own, the line names its moment (win_enters).

A body that takes the block between that attack and us gets us through it too: one with flash as they attack (``ambush``), any other in our own turn,
before development (``wall``).
"""

from __future__ import annotations

import re
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

from ...generalist.combat import fighter_from
from ...generalist.core import Context, Recommendation, choice_key
from ..bf_model import actions, apply
from ..blocks import COMMANDER, fatal
from ..combat import through
from ..model import Cost, card_cost, parse, pay
from ..specialist import _acts_for_choice, _casts_commander, _commander_cost, _name, _ours_item
from ..stackread import handled
from .abilities import wins_as_it_resolves
from .aim import card_effect, may_hit
from .answers import takes_attacker
from .keep import FLASH, WITH_COMMANDER, both, mana_of, without_floating
from .lines import clean
from .moment import CALMS

KEEPS = "you can't lose the game this turn"
DENIES = "your opponents can't win the game this turn"
HITS = re.compile(r"\bdeals (\d+) damage to (any target|target (?:player|opponent|creature or player)|each (?:opponent|player))")
PURPOSE = "we cannot lose this turn"
BRACE = "live through their attack"
AFTER_BLOCKS = ("DECLARE_BLOCKERS", "FIRST_COMBAT_DAMAGE")
KICKED = re.compile(r"\bkicker ((?:\{[^}]+\})+)")
NO_WALL = re.compile(r"\{this\}[^.]*\b(?:can't block|enters tapped|can block only)|\bcan't block\b[^.]*\{this\}|^(?:sacrifice \{this\}|evoke)|sacrifice \{this\} unless")


def body_of(card: dict[str, Any] | None) -> Any:
    """The blocker this creature card puts on the table, or None: it is no creature, or it does not block."""
    card = card or {}
    if "Creature" not in (card.get("types") or []):
        return None
    rules = [str(r).strip().lower() for r in card.get("rules") or []]
    if any(NO_WALL.search(r) for r in rules):
        return None
    words = {w.strip() for r in rules for w in r.split(",")}
    tough = int(card["toughness"]) if str(card.get("toughness")).isdigit() else 1
    return SimpleNamespace(power=0, toughness=tough, has=lambda k: k in words) if tough > 0 else None


def deadly(who: str, life: int, attackers: list, blockers: list) -> int:
    """The damage of these attackers that ends the game for us: as much as our life, or the last of 21 from one commander. 0: we live."""
    dealt = through(attackers, blockers)
    if dealt >= life:
        return dealt
    return next((n for p in attackers if p.is_commander and (n := through([p], blockers)) and int(p.commander_damage.get(who, 0) or 0) + n >= COMMANDER), 0)


class Brink:
    def hold_on(self, ctx: Context) -> list[Recommendation]:
        """Angel's Grace in the attack that kills us, once blocks are made (F-260, tr-r22 ia-seen-05 Hashaton row 177: 27 damage against 27 life and
        {W} up), or in answer to what else ends the game this moment. An answer to it that we hold goes first: its score is higher."""
        if self.player.goldfish or ctx.kind != "priority":
            return []
        cards = [(c, text) for c in ctx.choices if c.get("action") == "cast" for text in [self._rules(ctx, _name(c))] if KEEPS in text]
        why = (self._struck(ctx) or self._beaten(ctx, any(DENIES in t for _c, t in cards))) if cards else ""
        return [self.rec({"choice": choice_key(c)}, 300.0, f"{_name(c)}: {why}, and after it we cannot lose this turn", purpose=PURPOSE, csi_level=2)
                for c, _t in cards[:1] if why]

    @staticmethod
    def _struck(ctx: Any) -> str:
        """The attack as it stands after blocks takes our life."""
        v = ctx.view
        if v.my_turn or v.stack or v.step not in AFTER_BLOCKS:
            return ""
        foes, blocks = [], {}
        for g in v.combat or []:
            for a in (g.get("attackers") or []) if g.get("defending") == v.me.name else []:
                f = fighter_from(v.perms_by_id.get(str(a.get("id"))), a, ctx.valuer, v)
                if v.step == "FIRST_COMBAT_DAMAGE":         # its first strike is done
                    if "first strike" in f.keywords and "double strike" not in f.keywords:
                        continue
                    f = replace(f, keywords=f.keywords - {"double strike"})
                by = [fighter_from(v.perms_by_id.get(str(b.get("id"))), b, ctx.valuer, v) for b in g.get("blockers") or []]
                if g.get("blocked") and not by and "trample" not in f.keywords:
                    continue                                # what blocked it is gone, and it stays blocked
                foes.append(f)
                blocks[f.id] = by
        life = int(v.me.life or 0)
        dies, dealt = fatal(v.me.name, life, foes, blocks) if foes and life > 0 else (False, 0)
        return f"{dealt} damage comes through against {life} life" if dies else ""

    def _beaten(self, ctx: Any, denies: bool) -> str:
        """What is on top of the stack ends the game for us as it resolves."""
        v = ctx.view
        stack = list(v.stack or [])
        if not stack or _ours_item(ctx, stack[-1]) or handled(len(stack) - 1, stack):
            return ""
        top, life = stack[-1], int(v.me.life or 0)
        opp = next((o for o in v.opponents if o.name == (top.get("controller") or top.get("owner"))), None)
        said = clean((str(top.get("ability_text") or ""),))[0]
        if denies and opp is not None and wins_as_it_resolves(said, opp):
            return f"{top.get('name')} wins the game for {opp.name} as it resolves"
        m = HITS.search(said or self._rules(ctx, str(top.get("name"))))
        at_us = m is not None and (m.group(2).startswith("each") or any(str(t.get("name")) == v.me.name for t in top.get("targets") or [] if isinstance(t, dict)))
        return f"{top.get('name')} deals {m.group(1)} damage against {life} life" if at_us and 0 < life <= int(m.group(1)) else ""

    # -- the attack that is still to come ----------------------------------------------------------------
    def _coming(self, ctx: Any) -> tuple[Any, list, list, int] | None:
        """(the opponent whose attack takes our life before our next turn, its attackers, our blockers, the damage): every creature at us, each
        of ours that is up at home."""
        v = ctx.view
        life = int(v.me.life or 0)
        ours = [p for p in v.me.battlefield if p.is_creature and not p.tapped and not p.has("can't block")]
        turns, who = set(), v.active_player                 # those whose turn comes before ours, as the game has gone so far
        while (who := self.ledger.after.get(who, "")) and who not in turns and who != v.me.name:
            turns.add(who)
        worst = None
        for o in v.opponents if life > 0 else ():
            crs = [p for p in o.battlefield if p.is_creature and not p.has("defender") and int(p.power or 0) > 0] if getattr(o, "alive", True) else []
            if o.name == v.active_player:
                crs = [p for p in crs if not p.tapped and (not p.summoning_sick or p.has("haste"))] if v.precombat or v.step == "BEGIN_COMBAT" else []
            elif not v.my_turn and o.name not in turns:
                continue
            if crs and (dealt := deadly(v.me.name, life, crs, ours)) and (worst is None or dealt > worst[3]):
                worst = (o, crs, ours, dealt)
        return worst

    def _outlasts(self, ctx: Any, name: str, attack: tuple) -> Cost | None:
        """The mana with which this card of ours, cast on their turn, gets us through that attack; None where it does not."""
        _o, crs, ours, _dealt = attack
        cat, text, life, who = ctx.catalogue, self._rules(ctx, name), int(ctx.view.me.life or 0), ctx.view.me.name
        if (body := body_of(cat.get(name))) is not None and any(FLASH.match(str(r).strip().lower()) for r in cat.get(name).get("rules") or ()) \
                and not deadly(who, life, crs, [*ours, body]):
            return mana_of(ctx.view, name, cat)
        if "Instant" in ((cat.get(name) or {}).get("types") or []):
            if KEEPS in text:
                return mana_of(ctx.view, name, cat)
            if CALMS in text:
                kick = KICKED.search(text) if "kicked" in text else None
                return both(mana_of(ctx.view, name, cat), parse(kick.group(1).upper())) if kick else mana_of(ctx.view, name, cat)
        e = card_effect(name, cat, hand=True)
        if e is None or not takes_attacker(name, cat) or not any(may_hit(e, p) and not deadly(who, life, [q for q in crs if q is not p], ours) for p in crs):
            return None
        return mana_of(ctx.view, name, cat)

    def _after(self, ctx: Any, c: dict[str, Any], state: Any, opts: list) -> list:
        """What is left once this choice is paid: as the plans play it, else by its price."""
        cat, name = ctx.catalogue, _name(c)
        nexts = [x for x in (apply(state, a, cat) for a in _acts_for_choice(c, opts, state)) if x is not None]
        if nexts:
            return nexts
        prices = [parse(_commander_cost(ctx, name))] if _casts_commander(c) else [card_cost(name, cat)] if c.get("action") == "cast" else [
            parse(str(a).split(":")[0]) for a in c.get("playable_abilities") or [] if ":" in str(a)]
        return [x for x in (pay(state, k) for k in prices) if x is not None]

    def braced(self, ctx: Any) -> tuple[tuple | None, list[str], list[tuple[str, Cost]]]:
        """(the attack we would not live through, what we hold that gets us through it for no mana, and what we can pay for now, the cheapest
        first)."""
        attack = self._coming(ctx) if not self.player.goldfish else None
        state = self._mana_state(ctx) if attack is not None else None
        if state is None:
            return None, [], []
        held = [(n, cost) for n in sorted({h.name for h in ctx.view.hand}) if (cost := self._outlasts(ctx, n, attack)) is not None]
        free = [n for n, _cost in held if self._payable(ctx, None, n)]
        left = without_floating(state)
        return attack, free, sorted(((n, k) for n, k in held if n not in free and pay(left, k) is not None), key=lambda x: (x[1].total, x[0]))

    def braces(self, ctx: Any, name: str) -> bool:
        """Of the cards in hand it is the one that gets us through an attack we would not live through, and it can be paid for then."""
        _attack, free, paid = self.braced(ctx)
        return name == next(iter([*free, *(n for n, _k in paid)]), "")

    def keeps(self, ctx: Any) -> tuple[str, ...]:
        """And the mana for what gets us through an attack, where no win of theirs is as near."""
        kept = super().keeps(ctx)
        if kept or self.player.goldfish:
            return kept
        _attack, free, paid = self.braced(ctx)
        return () if free else tuple(n for n, _k in paid)

    def no_more_turn(self, ctx: Any) -> str:
        """Why the game ends for us before our next turn as things stand: an attack that takes our life, or a win that stands complete, and nothing we
        hold stops it. "" where we may see another turn: an attack may go elsewhere, so it does not count while a player is one draw from a win of the
        next turn, which new cards for everybody would bring (tr-r22, test_no_wheel_for_the_player_who_wins_next)."""
        attack, free, paid = self.braced(ctx)
        draws = any(0 <= c.turns < 1 and c.missing for _o, _s, c in self._race(ctx))
        if attack is not None and not free and not paid and not draws:
            return f"{attack[0].name}'s creatures deal {attack[3]} against {ctx.view.me.life} life before our next turn"
        race = self._race(ctx)
        if race and race[0][2].turns < 0 and not race[0][2].missing and not self._best(ctx, {h.name for h in ctx.view.hand}, race, self._mana_state(ctx))[1]:
            return f"{race[0][0].name} has a win complete in play"
        return ""

    def _new_hand_goes(self, ctx: Any, recs: list[Recommendation], c: dict[str, Any], ours: float, other: float) -> bool:
        """A new hand waits for a better moment only where there is another turn of ours (F-207, tr-r24 ia-seen-09 RogSi row 275: Timetwister waited at
        5 life under 8 damage, for what it would give the opponents)."""
        return bool(ctx.view.my_turn and self.no_more_turn(ctx)) or super()._new_hand_goes(ctx, recs, c, ours, other)

    def brace_discard(self, ctx: Context) -> list[Recommendation]:
        """The discard to hand size leaves that card: their turn is next."""
        if self.player.goldfish or ctx.kind != "target" or ctx.view.step != "CLEANUP" or "discard" not in str(getattr(ctx.req, "message", "") or "").lower():
            return []
        mine = {str(h.id): h.name for h in ctx.view.hand}
        cards = [c for c in ctx.choices if str(choice_key(c)) in mine]
        kept = next((c for c in cards if self.braces(ctx, _name(c))), None) if len({_name(c) for c in cards}) > 1 else None
        if kept is None and len({_name(c) for c in cards}) > 1 and (attack := self._coming(ctx)) is not None and not self.braced(ctx)[1]:
            # not payable as things stand: Treasures may still come, and the same attack comes again the round after
            held = [(cost.total, _name(c), c) for c in cards if (cost := self._outlasts(ctx, _name(c), attack)) is not None]
            kept = min(held, key=lambda x: x[:2])[2] if held else None
        return [self.rec({"choice": choice_key(kept)}, -151.0, f"keep {_name(kept)}: it gets us through the attack that comes before our next turn", purpose=BRACE,
                         csi_level=4)] if kept is not None else []

    def brace(self, ctx: Context) -> list[Recommendation]:
        """An opponent's creatures take our life before our next turn and what we hold gets us through that attack: a play that leaves it unpaid
        waits, also one for a win on that next turn (F-176, tr-r22 ia-fresh-02 Hashaton row 278: Grim Tutor for the mana of Deadly Rollick, 26
        damage on the table against 24 life). Not a body that blocks enough of it; a commander that makes the answer free goes first. In rounds 20
        to 22 such a board stood at the end of 18 turns of a seat: 9 of the attacks came, and only two of the seats had another turn."""
        csi = getattr(ctx, "csi", None)
        if self.player.goldfish or ctx.kind != "priority" or ctx.view.stack or csi is not None and csi.base.win_now.won:
            return []
        spend = [c for c in ctx.choices if self._spends(ctx, c)]
        attack, no_mana, held = self.braced(ctx) if spend else (None, [], [])
        if no_mana or not held:
            return []
        from ..planner import _tutor_relevance
        cat, out = ctx.catalogue, []
        o, crs, ours, dealt = attack
        state, life = self._mana_state(ctx), int(ctx.view.me.life or 0)
        opts = actions(state, cat, _tutor_relevance(state, cat))
        for c in spend:
            if _casts_commander(c) and (free := next((n for n, _k in held if WITH_COMMANDER in self._rules(ctx, n)), "")):
                out.append(self.rec({"choice": choice_key(c)}, 60.0, f"{_name(c)} first: with it {free} costs nothing against {o.name}'s attack", purpose=BRACE, csi_level=3))
                continue
            if (c["action"] == "cast" or _casts_commander(c)) and (body := body_of(cat.get(_name(c)))) is not None and \
                    not deadly(ctx.view.me.name, life, crs, [*ours, body]):
                continue
            nexts = self._after(ctx, c, state, opts)
            if any(pay(without_floating(x), k) is not None for x in nexts for _n, k in held) or not nexts and c["action"] != "cast":
                continue
            out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} waits: {o.name}'s creatures deal {dealt} against {life} life before our next turn, "
                                f"and {held[0][0]} needs this mana", purpose=BRACE, csi_level=4, any_payment=True))
        return out

    def ambush(self, ctx: Context) -> list[Recommendation]:
        """The attack is declared, our creatures do not stop it from ending the game for us, and one with flash in hand that takes a block does (tr-v9
        ia-fresh-18 s2 rows 168 to 181: a 6/5 flyer against 6 life, and Faerie Mastermind was discarded the turn before)."""
        v = ctx.view
        if self.player.goldfish or ctx.kind != "priority" or v.my_turn or v.stack or v.step != "DECLARE_ATTACKERS":
            return []
        crs = [p for g in v.combat or [] if g.get("defending") == v.me.name for a in g.get("attackers") or []
               if (p := v.perms_by_id.get(str(a.get("id")))) is not None]
        ours = [p for p in v.me.battlefield if p.is_creature and not p.tapped and not p.has("can't block")]
        life = int(v.me.life or 0)
        if not crs or life <= 0 or not (dealt := deadly(v.me.name, life, crs, ours)):
            return []
        cat = ctx.catalogue
        wall = [c for c in ctx.choices if c.get("action") == "cast" and (body := body_of(cat.get(_name(c)))) is not None
                and not deadly(v.me.name, life, crs, [*ours, body])]
        return [self.rec({"choice": choice_key(c)}, 390.0, f"{_name(c)} blocks: {dealt} damage comes through against {life} life without it", purpose=BRACE, csi_level=2)
                for c in sorted(wall, key=lambda c: (mana_of(v, _name(c), cat).total, _name(c)))[:1]]

    def wall(self, ctx: Context) -> list[Recommendation]:
        """In our own turn, an attack that we would not live through before the next one, and nothing held that gets us through it: a creature whose body
        does is cast before any development."""
        v, csi = ctx.view, getattr(ctx, "csi", None)
        if self.player.goldfish or ctx.kind != "priority" or not v.my_turn or not v.is_main_phase or v.stack or csi is not None and csi.base.win_now.won:
            return []
        bodies = [(c, body) for c in ctx.choices if (c.get("action") == "cast" or _casts_commander(c)) and (body := body_of(ctx.catalogue.get(_name(c)))) is not None]
        attack, free, paid = self.braced(ctx) if bodies else (None, [], [])
        if attack is None or free or paid:
            return []
        o, crs, ours, dealt = attack
        life = int(v.me.life or 0)
        good = [c for c, body in bodies if not deadly(v.me.name, life, crs, [*ours, body])]
        price = {id(c): (parse(_commander_cost(ctx, _name(c))) if _casts_commander(c) else mana_of(v, _name(c), ctx.catalogue)).total for c in good}
        return [self.rec({"choice": choice_key(c)}, 75.0, f"{_name(c)} first: it blocks, and without it {o.name}'s creatures deal {dealt} against {life} life before "
                         "our next turn", purpose=BRACE, csi_level=4) for c in sorted(good, key=lambda c: (price[id(c)], _name(c)))[:1]]
