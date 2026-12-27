"""The plain tactical rules, asked of the one play that is about to be sent, whoever proposed it: a step of the plan, a line, a development part or a general
adviser; a spell, a commander, an ability or a land; with objects on the stack as well as without.

validate.settle asks ``ask`` once for each play the arbiter would send, so a rule costs nothing for plays that are not. A rule is a function in ``RULES``: it
reads a ``Play`` and answers with a ``No`` (why, and where it knows one, the play that goes first in its place) or None. Three things are said once, here:

* ``exempt``: a step of a win that is proven for this turn, and an answer to an opponent's win, go before every rule that only weighs what else the play costs
  us. A rule that says the play cannot work at all (``ALWAYS``) is asked of them too: a countered spell wins nothing;
* the level of the refusal: just enough to hold against the voices that asked for the play;
* goldfish: a rule that speaks of opponents' answers stands in ``AGAINST_OPPONENTS`` and is not asked there.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..generalist.core import choice_key
from . import foresee, land_before, turn_order
from .arbiter import level_of
from .cardfacts import ABILITY_COUNTERS, COUNTERS, REDIRECTS, can_counter
from .port import part, win_under_way

EXECUTION, PROGRESS = 3, 5


@dataclass(frozen=True)
class Play:
    """The play that would be sent: its choice as the engine offers it, the level that decided it, and every recommendation of this decision."""
    player: Any
    ctx: Any
    c: dict[str, Any]
    level: int
    recs: list

    @property
    def name(self) -> str:
        return str(self.c.get("name"))

    @property
    def key(self) -> str:
        return str(choice_key(self.c))

    @property
    def land(self) -> bool:
        return self.c.get("action") == "land"

    @property
    def casts(self) -> bool:
        """A spell, also a commander, which the engine offers as 'activate'."""
        return self.c.get("action") in ("cast", "commander") or any(str(t).lower().startswith("cast ") for t in self.c.get("playable_abilities") or ())

    def voices(self) -> list:
        """What speaks for it."""
        return [r for r in self.recs if r.score > 0 and str(r.action.get("choice")) == self.key]


    def refused(self, name: str) -> bool:
        """A card on offer that some part of us will not play now: nothing waits for it."""
        keys = {str(choice_key(c)) for c in self.ctx.choices or [] if c.get("name") == name}
        return any(r.score < 0 and level_of(r) <= 4 and str(r.action.get("choice")) in keys for r in self.recs)


@dataclass(frozen=True)
class No:
    why: str
    first: dict[str, Any] | None = None         # the choice that goes in its place


MUST_PAY = re.compile(r"\bpay\b[^.]*\. if you don't, you lose the game|\byou lose the game unless you pay\b", re.I)


def exempt(p: Play) -> bool:
    """A step of a proven win of this turn, the interaction part's answer to an opponent's win (or to what stops ours), or a ritual under a trigger of ours
    that loses us the game unless we pay (a Pact's debt: tests/test_pact_debt.py)."""
    from .specialist import _ours_item
    due = [it for it in p.ctx.view.stack or [] if MUST_PAY.search(str(it.get("ability_text") or "").replace("\u2019", "'")) and _ours_item(p.ctx, it)]
    if due and p.casts and any(MAKES_MANA.search(r) for r in turn_order._rules(p.ctx, p.name)):
        return True
    if p.level > EXECUTION:
        return False
    if any((r.features or {}).get("part") == "interact" and level_of(r) <= EXECUTION for r in p.voices()):
        return True
    base = getattr(getattr(p.ctx, "csi", None), "base", None)
    return bool(getattr(getattr(base, "win_now", None), "won", None)) or bool(win_under_way(p.ctx))


# -- the rules -----------------------------------------------------------------------------------------------------------------------
def answer_as_a_land(p: Play) -> No | None:
    """A land whose ability answers from the hand (Otawara, Boseiju) stays there: another land in hand does the same this turn (F-080), or the ability answers
    what stands on the table and the mana it is for is better kept (interact/spare.py), or the seat has drawn the answer against the play this turn. A turn
    planned as a whole, whose plays all need the land (``whole_turn``: Boseiju, Cryptolith Rite and a search for the last piece, tests/test_rog_round18.py), is
    not one card's mana: interact/spare.py weighs the cards one by one and does not see what they bring together."""
    if not p.land or not any(turn_order.ANSWER_LAND.search(r) for r in turn_order._rules(p.ctx, p.name)):
        return None
    if (other := turn_order.answer_kept(p.player, p.ctx, p.name)) is not None:
        return No(f"{p.name} stays in hand as an answer: {other.get('name')} pays for the same", other)
    if any((r.features or {}).get("whole_turn") for r in p.voices()):
        return None
    if whose := part(p.ctx).waiting_land(p.ctx).get(p.name):
        return No(f"{p.name} stays in hand: it is an answer to {whose}'s win, worth more than what its mana casts this turn")
    return None


MAKES_MANA = re.compile(r"^\s*add (?:\{|one|two|three|four|five|x\b|that much)", re.I)


def before_the_main_phase(p: Play) -> No | None:
    """A ritual, a permanent, or a search to the hand, cast in our own upkeep or draw step: the main phase casts it as well, knows the card drawn, has the
    land of the turn beside it and keeps the mana, which is gone when the step ends (F-091, tr-r21 ia-fresh-11 s2 rows 190-191: Dark Ritual and Valley
    Floodcaller under The One Ring's trigger; tr-r24 gf-fresh-22 s1 rows 69 to 72: Culling the Weak for Intuition in the draw step that drew Ad Nauseam).
    A card for the top of the library is for the draw of this turn; mana that floats already is gone if it waits."""
    from . import resources, upkeep_tutor
    v = p.ctx.view
    if not v.my_turn or str(v.step or "").upper() not in ("UPKEEP", "DRAW") or not p.casts or resources.floating(p.ctx):
        return None
    rules = turn_order._rules(p.ctx, p.name)
    if {"Instant", "Sorcery"} & turn_order._types(p.ctx, p.name) and not any(MAKES_MANA.search(r) for r in rules) and (
            upkeep_tutor.sets_top(rules) or not any(turn_order.FINDS.search(r) for r in rules)):
        return None
    return No(f"{p.name} waits for our main phase")


def unused_mana(p: Play) -> No | None:
    """A ritual whose mana the next prompt has no use for (F-091): asked of the pilot itself, with what is on the stack."""
    why = foresee.unused(p.player, p.ctx, p.c)
    return No(why) if why else None


def the_one_spell(p: Play) -> No | None:
    """Where one noncreature spell a turn is allowed (Deafening Silence), a cheap one does not take it from an engine in hand that this turn's mana casts, the
    land drop counted in (F-332, tr-r24 ia-seen-09 s0 row 70: Springleaf Drum with Necropotence in hand and two lands to play)."""
    left = getattr(getattr(getattr(p.ctx, "csi", None), "state", None), "noncreature_left", 99)
    if left != 1 or p.level < PROGRESS or not p.casts or not p.ctx.view.my_turn or not p.ctx.view.is_main_phase or p.ctx.view.stack or "Creature" in turn_order._types(p.ctx, p.name):
        return None
    engine, land = turn_order.engine_waits(p.ctx, p.name, one=True)
    if not engine or p.refused(engine):
        return None
    if any(turn_order.DRAWS.search(r) for r in turn_order._rules(p.ctx, p.name)):
        return None                             # an engine itself
    first = next((c for c in p.ctx.choices or [] if c.get("name") == (land or engine) and c.get("action") in ("land", "cast")), None)
    return No(f"{engine} is the one spell of this turn: {p.name} would take its place", first) if first is not None else None


def promised(p: Play) -> No | None:
    """The mana that an upkeep was refused for is not spent on another play that leaves the promised one unpaid (tr-r24 ia-seen-15 s1 rows 161, 163: Mystic Remora
    was let go for the mana of Consecrated Sphinx, and the main phase cast the commander with it)."""
    turn, engine = p.ctx.memory.__dict__.get("csi_mana_for") or (None, "")
    if turn != p.ctx.view.turn or p.level < PROGRESS or p.land or not p.ctx.view.is_main_phase or p.ctx.view.stack or not turn_order._costs(p.ctx, p.c) \
            or turn_order.makes(p.ctx, p.name) or p.refused(engine):
        return None
    first = next((c for c in p.ctx.choices or [] if c.get("name") == engine and c.get("action") == "cast"), None)
    if first is None or not (p.casts and turn_order.takes_held(p.ctx, p.name, engine)):
        return None
    return No(f"{engine} was promised this mana when the upkeep was not paid: before {p.name}", first)


def nowhere_else(p: Play) -> No | None:
    """A redirection at a counterspell that no other spell on the stack is a legal target of, the redirection itself counted, changes nothing (tr-r24 ia-seen-21 s1
    row 52: Misdirection at Mental Misstep, whose one spell of mana value 1 was our own Mystical Tutor)."""
    if p.name not in REDIRECTS or not p.casts:
        return None
    from .specialist import _ours_item
    spells = [it for it in p.ctx.view.stack or [] if not it.get("ability_text")]
    counters = [it for it in spells if not _ours_item(p.ctx, it) and it.get("name") in COUNTERS]
    if not counters or len([it for it in p.ctx.view.stack if not _ours_item(p.ctx, it)]) > len(counters):
        return None                             # something else of theirs may be what it is for
    for it in counters:
        aimed = [t for t in it.get("targets") or [] if isinstance(t, dict)]
        if not aimed:
            return None
        # (an object of the stack may come without its id: then its name says which it is)
        now = [o for o in spells if any(str(t.get("id")) == str(o["id"]) if o.get("id") else t.get("name") == o.get("name") for t in aimed)][:1]
        if any(can_counter(str(it["name"]), n, p.ctx.catalogue) for n in [p.name, *(str(o.get("name")) for o in spells if o is not it and o not in now)]):
            return None
    return No(f"{counters[-1].get('name')} has no other legal target: {p.name} would change nothing")


def triggered_already(p: Play) -> No | None:
    """Removal at a permanent for what it does as it enters comes too late once that ability is on the stack: it resolves without its source (F-068, tr-r24
    ia-seen-24 s0 row 32: Deadly Rollick at the Dack Fayden token "wins this turn", its reveal waiting on the stack).
    What aims at the ability itself, a redirection of it (Loki's Scepter: tests/test_v9_batch_d.py), is not too late."""
    if not p.casts or p.name in COUNTERS or p.name in REDIRECTS or p.name in ABILITY_COUNTERS:
        return None
    for r in p.voices():
        at = str((r.features or {}).get("target") or "")
        if at and any(str(it.get("name")) == at and re.match(rf"when(?:ever)? (?:{re.escape(at)}|\{{this\}}|this \w+)[^,]* enters\b", str(it.get("ability_text") or ""), re.I)
                                                   for it in p.ctx.view.stack or []):
            return No(f"what {at} does as it enters is on the stack already: {p.name} does not stop it")
    return None


def makes_a_trap_free(p: Play) -> No | None:
    """A free play that makes nothing this turn does not come before a search in hand that this turn's mana casts, where the search would then be our third spell:
    Mindbreak Trap costs nothing from there on (F-262, tr-r24 ia-fresh-09 s3 rows 9, 11: Rograkh and a Mox Opal without metalcraft, then Imperial Seal)."""
    v = p.ctx.view
    if p.level > PROGRESS or not p.casts or turn_order._costs(p.ctx, p.c) or not v.my_turn or not v.is_main_phase or v.stack or turn_order.makes(p.ctx, p.name):
        return None
    from ..competitive.roles import role_of
    if any(role_of(h.name, p.ctx.catalogue).get("free") == "commander" for h in v.hand):
        return None                             # he makes our own answer free first
    free = {str(c.get("name")) for c in p.ctx.choices or [] if c.get("action") != "land" and not turn_order._costs(p.ctx, c) and (c.get("action") == "cast" or c.get("name") in (v.me.commanders or []))}
    casts = p.ctx.memory.__dict__.get("csi_casts") or (None, 0)
    if (casts[1] if casts[0] == v.turn else 0) + len(free) < 2 or p.name in (v.me.commanders or []) and turn_order._price(p.ctx, p.name) not in ("", "{0}"):
        return None
    found = turn_order.search_paid(p.ctx)
    first = next((c for c in p.ctx.choices or [] if c.get("name") == (found[1] or found[0])), None) if found else None
    if first is None or p.refused(found[0]) or not foresee.wanted(p.player, p.ctx, *found):
        return None                             # nothing waits for a search that we would not cast now
    return No(f"{found[0]} before {p.name}: as the third spell it would make their Mindbreak Trap free", first)


def the_search_for_the_win(p: Play) -> No | None:
    """A play that takes the mana of a search which finds next turn's win with near certainty waits for it (F-150, tr-r24 gf-seen-10 s2 row 30: Hexing
    Squelcher took the last black source of Lim-Dul's Vault, with Tainted Pact in hand, 38 life and Thassa's Oracle in the library)."""
    from . import vault
    v = p.ctx.view
    if p.level < PROGRESS or p.land or not v.my_turn or not v.is_main_phase or v.stack or not turn_order._costs(p.ctx, p.c):
        return None
    for c in p.ctx.choices or []:
        name = str(c.get("name"))
        if c.get("action") != "cast" or name == p.name or p.refused(name) or not (turn_order.takes_held(p.ctx, p.name, name) and not turn_order.pays_back(p.ctx, p.name, name)):
            continue
        if found := vault.wins_with(p.ctx, name):
            return No(f"{name} finds {found[0]}, a win next turn: {p.name} would take its mana", c)
    return None


ALWAYS: tuple[Callable[[Play], No | None], ...] = (nowhere_else, triggered_already)
RULES: tuple[Callable[[Play], No | None], ...] = (before_the_main_phase, promised, the_one_spell, makes_a_trap_free, answer_as_a_land, unused_mana, land_before.rule, the_search_for_the_win)
AGAINST_OPPONENTS = frozenset({answer_as_a_land, nowhere_else, triggered_already, makes_a_trap_free})


def ask(player: Any, ctx: Any, c: dict[str, Any], level: int, recs: list) -> tuple[No, int] | None:
    """(why this play is not sent, the level of the veto that holds against its voices), or None: it goes out."""
    p = Play(player, ctx, c, level, recs)
    free = exempt(p)
    for rule in (*ALWAYS, *(() if free else RULES)):
        if player.goldfish and rule in AGAINST_OPPONENTS:
            continue
        try:
            no = rule(p)
        except Exception as e:  # noqa: BLE001 - one rule that fails does not take the others, nor the checks of validate.settle, with it
            ctx.memory.unsupported[f"last_look_error:{rule.__name__}:{type(e).__name__}"] += 1
            continue
        if no is not None:
            return no, max(2, min(4, level))
    return None


__all__ = ["No", "Play", "RULES", "ask", "exempt"]
