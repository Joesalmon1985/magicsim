"""The prompt of a play is answered from what the play was chosen for (switch ``bound_intent``, configs/agents/parts.toml).

A spell was chosen for a named target or card, and at its prompt another module chose afresh: 44 of 381 in round 22 (F-001). Read one by
one, half of those answers were better than the name in the reason: the reason was the general adviser's, and the module that aims had
its own target all along. So two things are done here, in this order:

1. The play that goes out carries its aim as data (``Aim``), from the module that will be asked for it: a proposal's own ``aim`` feature
   (a search), an executor's follow-ups, the card a search was cast for, or the interaction part's answer to the target prompt that is
   about to come (``Interaction.meant``). A proposal that carries none binds nothing.
2. ``hold`` keeps the answer to it while it can be chosen. Another answer needs one of the reasons of ``replan``, which goes into the
   record of the decision ("replanned"). That another card is valued higher now is no reason.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..generalist.core import Recommendation, choice_key
from . import parts
from .arbiter import arbitrate_levels, decided_level
from .knowledge import knowledge
from .stackread import handled, names_target, spell_ids

PART = "bound_intent"
PERMANENT, SPELL, CARD = "permanent", "spell", "card"
NEARER = 0.5                # turns by which another opponent's win has to come nearer to be a reason
WINS = 3                    # the level of a card that wins (arbiter.py)
ASKS = ("target", "choose_choice")
PUT = re.compile(r"put .+ into your hand\?")
COPY = re.compile(r"change this \d+ of \d+ target")


@dataclass(frozen=True)
class Aim:
    names: tuple[str, ...]              # the first is the one meant; more than one: a pile, or the targets an executor names itself
    what: str
    by: str                             # the module that said so
    ids: tuple[str, ...] = ()           # where the name alone does not tell which
    at: int = -1                        # and for a spell its place on the stack: its id is not known until the prompt names it


def on() -> bool:
    return parts.on(PART)


def of_act(a: Any, view: Any = None) -> dict[str, Aim]:
    """What the planner's proposal of a search says it is for (a feature of its recommendation), and a spell whose worth is what comes back to our own
    hand (tr-v9 ia-seen-18 s3 rows 390, 391: Chain of Vapor for our Thassa's Oracle went at a creature of an opponent, and its copies took two commanders)."""
    k = knowledge(a.card)
    if a.kind == "cast" and a.target and view is not None and (ids := tuple(str(p.id) for p in view.me.battlefield if p.name == a.target)) \
            and not any(p.name == a.target for o in view.opponents for p in o.battlefield):
        return {"aim": Aim((a.target,), PERMANENT, "planner", ids=ids)}
    if a.kind != "cast" or not a.target or k is None or k.fx not in ("tutor", "pile_tutor"):
        return {}
    return {"aim": Aim(tuple(a.extra) if a.target == "pile" else (a.target,), CARD, "planner")}


def of_play(player: Any, ctx: Any, verdict: Any) -> Aim | None:
    """The aim of the action that goes out at a priority prompt, as its proposal gives it."""
    if not on():
        return None
    level = decided_level(verdict)
    for c in verdict.contributions:
        f = c.get("features") if c.get("score", 0) > 0 and c.get("level") == level else None
        if isinstance(f, dict) and isinstance(f.get("aim"), Aim):
            return f["aim"]
        if isinstance(f, dict) and isinstance(f.get("combo_intent"), dict):       # the executor answers its own prompts
            return None
    c = next((c for c in ctx.choices or [] if str(choice_key(c)) == str(verdict.action.get("choice"))), None)
    if c is None:
        return None
    turn, name, found = ctx.memory.__dict__.get("csi_search_for") or (None, "", "")
    if turn == ctx.view.turn and name == c.get("name"):
        return Aim((found,), CARD, "adviser")
    return player.csi.interact.meant(ctx, c)


def clock_now(player: Any, ctx: Any) -> dict[str, float]:
    """Turns to each opponent's nearest win, those that have one."""
    return {str(r["seat"]): float(r["turns"]) for r in player.csi.interact.read_clock(ctx) if float(r["turns"]) >= 0}


def fits(ctx: Any, aim: Aim) -> list[dict[str, Any]]:
    """The choices of this prompt that are what the play was for."""
    theirs = {str(p.id) for o in ctx.view.opponents for p in o.battlefield}
    mine = {str(p.id) for p in ctx.view.me.battlefield}
    out, spells = [], spell_ids(ctx) if aim.what == SPELL and aim.at >= 0 else {}
    for c in ctx.choices or []:
        key = str(choice_key(c))
        if aim.ids:
            hit = key in aim.ids
        elif str(c.get("name")) not in aim.names:
            hit = False
        else:
            hit = key in theirs if aim.what == PERMANENT else key not in theirs | mine and spells.get(key, aim.at) == aim.at
        if hit:
            out.append(c)
    return out


def _asks_for(ctx: Any, aim: Aim) -> bool:
    """Whether this prompt offers things of the aim's kind at all: a search's sacrifice is not its search."""
    theirs = {str(p.id) for o in ctx.view.opponents for p in o.battlefield}
    keys = {str(choice_key(c)) for c in ctx.choices or []}
    if aim.what == PERMANENT:
        return bool(keys & theirs)
    if aim.what == SPELL:
        stack = {str(it.get("name")) for it in ctx.view.stack or [] if not it.get("ability_text")}
        return any(str(c.get("name")) in stack for c in ctx.choices or [])
    here = {str(p.id) for p in ctx.view.me.battlefield} | theirs | {str(h.id) for h in ctx.view.hand}
    if any(c.get("target_type") == "player" or c.get("name") in {o.name for o in ctx.view.opponents} for c in ctx.choices or []):
        return False                                # whose choice the pile will be
    return bool(keys) and not keys & here and str(getattr(ctx.req, "message", "") or "").lower().startswith(("select a", "choose a", "search"))


def _covered(ctx: Any, name: str, took: str) -> bool:
    """Another answer of ours is aimed at that spell, and stands, or is what the spell ``took`` would stop: then this one keeps it alive."""
    from .specialist import _ours_item
    stack = list(ctx.view.stack or [])
    return any(_ours_item(ctx, it) and names_target(it, name) and (not handled(i, stack) or any(
        str(o.get("name")) == took and names_target(o, str(it.get("name"))) for o in stack)) for i, it in enumerate(stack[:-1]))


def lost(ctx: Any, aim: Aim) -> str:
    """Why what the play was for is not among the choices."""
    if aim.what == PERMANENT:
        there = {str(p.id) for o in ctx.view.opponents for p in o.battlefield}
        return "the target is protected" if set(aim.ids) & there else "the target is gone"
    if aim.what == SPELL:
        return "the target is protected" if any(str(it.get("name")) in aim.names for it in ctx.view.stack or []) else "the target is gone"
    return "the card is not there to be found"


def _weighed(verdict: Any) -> bool:
    """The answer is our own search's, which values every card it may find, keeps to the one the cast was for while nothing has changed
    (``csi_tutor_for``) and has seen what a draw since then brought: no name given at the cast is better than that. (Imperial Seal cast for
    Demonic Tutor: Grinding Station itself wins next turn as surely and leaves the tutor's mana over.)"""
    return verdict.lead == "csi" and any(c.get("specialist") == "csi" and c.get("score", 0) > 0 and isinstance(c.get("features"), dict)
                                         and "csi_value" in c["features"] for c in verdict.contributions)


def replan(player: Any, ctx: Any, i: Any, verdict: Any) -> str:
    """The reason that lets the prompt go to another answer than the play was for, or none."""
    level = decided_level(verdict)
    if i.aim.what == CARD:
        if level <= WINS < i.level:
            return "the card found wins now"
        return "our search weighed the card it was cast for" if _weighed(verdict) else ""
    choice = str(verdict.action.get("choice"))
    if i.aim.what == SPELL and _covered(ctx, i.aim.names[0], next((str(c.get("name")) for c in ctx.choices if str(choice_key(c)) == choice), "")):
        return "another answer of ours has the target"
    if i.aim.what == PERMANENT:
        if set(i.aim.ids) & set(player.csi.interact.taken(ctx)):
            return "another answer of ours has the target"
        whose = next((o.name for o in ctx.view.opponents if any(str(p.id) == choice for p in o.battlefield)), "")
        now = clock_now(player, ctx).get(whose)
        if now is not None and now <= i.clock.get(whose, 99.0) - NEARER:
            return f"{whose}'s win came nearer"
    return ""


def hold(player: Any, ctx: Any, i: Any, recs: list[Recommendation], weights: dict[str, float], legal: Any) -> list[Recommendation]:
    """The answer the play was for, where the advisers would give another one without a reason. What became of the aim is kept in ``i.outcome``."""
    if i is None or i.aim is None or "bound" in i.told or ctx.kind not in ASKS or not on():
        return []
    if i.aim.what != CARD and ((ctx.view.stack or [{}])[-1] or {}).get("targets"):
        return []                                   # it has its target: a redirect asks for the new one as it resolves
    hits = fits(ctx, i.aim)
    if not hits:
        if _asks_for(ctx, i.aim):
            i.told.add("bound")
            i.outcome = {"replanned": lost(ctx, i.aim)}
        return []
    if any(r.score > 0 and (r.features or {}).get("pays") for r in recs):
        return []                                   # this target makes the spell payable, and the one it was chosen for comes next
    i.told.add("bound")
    if len(i.aim.names) > 1:                        # a pile: its cards come one by one, in any order
        return []
    verdict = arbitrate_levels(recs, weights, legal)
    if str(verdict.action.get("choice")) in {str(choice_key(c)) for c in hits}:
        i.outcome = {"kept": i.aim.names[0]}
        return []
    if why := replan(player, ctx, i, verdict):
        i.outcome = {"replanned": why}
        return []
    i.outcome = {"kept": i.aim.names[0], "over": str(verdict.reason)[:140]}
    return [player.csi.rec({"choice": choice_key(hits[0])}, 5000.0, f"{i.card} was chosen for {i.aim.names[0]}", csi_level=1)]


def _own_answer(ctx: Any, i: Any) -> tuple[str, str] | None:
    """(choice, why): what the module that began a winning step or an answer says to the prompts of it that follow from the step alone."""
    text, asks = str(getattr(ctx.req, "message", "") or "").lower(), ctx.kind == "ask"
    rules = " ".join(str(r) for r in ((ctx.catalogue.get(i.card) if ctx.catalogue is not None else None) or {}).get("rules") or []).lower()
    if asks and PUT.match(text) and "repeat this process" in rules and i.aim is None and i.wins():
        return "no", f"{i.card} goes on: it was cast for the whole library, not for a card"
    if asks and COPY.match(text) and "storm" in rules:
        return "no", f"the copies of {i.card} stay where it was aimed"
    if text.startswith("you may choose an alternative cost") and i.how:
        other = [c for c in ctx.choices if "no alternative cost" not in str(c.get("description", "")).lower()]
        if len(other) == 1:
            return str(choice_key(other[0])), f"{i.card} was announced as {i.how}"
    return None


def own(player: Any, ctx: Any, i: Any, recs: list[Recommendation], weights: dict[str, float], legal: Any) -> list[Recommendation]:
    """The module that began a step (level 1 to 3) gives the answer that follows from it, where another layer gave the same one by luck. Where
    they differ it says nothing: ``intent.heard`` records that prompt as unanswered."""
    if i is None or i.level > WINS or not on() or (said := _own_answer(ctx, i)) is None:
        return []
    verdict = arbitrate_levels(recs, weights, legal)
    if verdict.lead == "csi" or str(verdict.action.get("choice")) != said[0]:
        return []
    return [player.csi.rec(dict(verdict.action), 100.0, said[1], csi_level=2)]


__all__ = ["Aim", "clock_now", "fits", "hold", "of_act", "of_play", "on", "own", "replan"]
