"""I-047: when a CSI seat hands its next priorities to the server (engine patch 0015), and until what.

A pilot that has decided to pass may answer with one of XMage's own skips instead (F5, F6, F10): the server then passes
the seat's further priorities itself, without a callback, a view or a decision. ``choose`` runs after the pilot has
decided; it never changes that decision, only how far the same pass reaches. It reads the current state alone (what the
engine offers the seat now, the stack, whose turn it is), never a deck's or a game's history.

Why a skip cannot outlive its reason: every skip carries a guard (mage.players.SkipGuard). The server records the
guarded facts while this seat's prompt is still open, so exactly the position the pilot passed on, and compares them
before each further pass. At the first difference it drops the skip and asks. The guards per rule:

* ``run`` (F10; own, top, stack): the pilot passed on an object with more copies of the same ability below it. While our
  hand, permanents, mana, graveyard and library are as they were and the next object is the same ability, the pilot would
  be asked the same question (not when one of them targets us or ours: then each is asked); a new object, another top or any change of ours is asked again.
* ``idle`` (F6; own, cards, and stack when a card of ours can use one): goldfish, an opponent's turn, and nothing the
  engine offers us has a use (``wanted``). What a seat can do at instant speed follows from its own cards and mana (own)
  and the permanents on the table (cards). With ``csi_skip_offer`` (engine patch 0018) the server answers the second part
  itself: when another player's permanents changed it works out what it would offer the seat and asks only if that is no
  longer what the pilot judged (offer); before, every blink of a combo asked three idle opponents again. F6 ends with the turn: a turn-long restriction (an opposing Grand Abolisher)
  can hide a card for one player's turn only, so each turn is judged afresh.
* ``end_step`` (F5; own, cards, stack): goldfish, the turn before ours, second main phase with an empty stack and
  something wanted: XMage passes an opponent's end step by default, so the window every 'at their end step' use waits for
  was never offered. F5 stops there. It passes nothing else: a non-empty stack is always asked under F5.
* ``end_step_again`` (F10; own, top, stack, ask): the same end step with objects on the stack (our own activation): asks
  for the window again once they have resolved, so a second activation is possible.
* ``upkeep`` (F7; step, ask): the end step before our turn, while we hold a card that searches for another and puts it on top
  (upkeep_tutor.py). F7 ("next main phase") is the one skip that outlives the change of turn; its guard breaks at the first priority
  in another step, which is our upkeep, everything untapped, and ``ask`` has that priority put to us though the stack is empty. The
  seat that holds such a card is brought to that end step first, by F5, whatever it could cast there.

``wanted`` is the safe side of a classification: every choice the engine offers counts (tutors, commander abilities, draw
outlets, mana engines, unknown cards) except those goldfish mode never uses against opponents
(goldfish.forbidden_choice). A seat with one wanted choice keeps every window of the turn, apart from ``run``.

Interactive seats: a window in which protection or disruption may matter is never skipped. ``run`` is used only when the
engine offers the seat no action at all, and its guard also watches every other permanent, graveyard, life total and
the step (board, life, step). ``end_step``, ``end_step_again`` and ``upkeep`` take no window away: they pass nothing that XMage would
have asked (a priority with an empty stack between the second main phase and our upkeep), and they add two that it does not ask. Any
change on the table hands the priority back.

Parameters: ``csi_skips`` (1), ``csi_end_step`` (end-step windows and our upkeep). The environment variable
``COMMANDER_LAB_PARAMS`` ("csi_skips=0,csi_end_step=0") overrides them for an A/B run on one build; ``csi_end_step_ia=0`` there takes
the end step from interactive seats alone. ``csi_upkeep=0`` takes our upkeep from all (four moments of Sisay's, Blue Farm's and RogSi's games played in the
engine: runs branch-v8-live and branch-v8-again2; a window named in OFF is asked only when the variable names it).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any

SOURCE = "plan:skip"
MEM = "csi_skip_order"
END_STEPS = ("END_TURN", "END", "END_STEP")
OBJECT_TARGET = re.compile(r"target (?:[\w,/-]+ ){0,6}(?:spell|ability|abilities)|copy (?:that|target|a) |on the stack|change the target", re.I)


@dataclass(frozen=True)
class Skip:
    mode: str           # the bridge's skip mode
    guard: str          # SkipGuard watches
    rule: str           # which rule above
    run: int = 0        # objects of the run on the stack

    def params(self) -> dict[str, Any]:
        return {"mode": self.mode, "guard": self.guard}

    def reason(self) -> str:
        return f"{self.rule}: {self.mode} until {self.guard} changes" + (f" ({self.run} identical objects)" if self.run else "")


def _owner(it: dict[str, Any]) -> str:
    return str(it.get("controller") or it.get("owner") or "")


def signature(it: dict[str, Any]) -> tuple:
    return (it.get("name"), _owner(it), it.get("ability_text") or json.dumps(it.get("rules") or "", default=str))


def run_length(stack: list[dict[str, Any]]) -> int:
    """Consecutive objects on top of the stack that are the same ability (stack: top first, as the bridge sends it)."""
    n = 0
    for it in stack:
        if not isinstance(it, dict) or signature(it) != signature(stack[0]):
            break
        n += 1
    return n


def _aimed_at_us(it: dict[str, Any], me: str) -> bool:
    """An opposing object that targets us or something of ours: copies of one ability can differ in their targets, so a
    run with such an object is not one question asked many times."""
    if _owner(it) == me or "target" not in str(it.get("ability_text") or it.get("rules") or "").lower():
        return False                          # the bridge also lists what a trigger refers to (Selvala: the creature)
    return any(str(t.get("name") if isinstance(t, dict) else t).replace("\u2019", "'").endswith((me, "(yours)", f"({me}'s)"))
               for t in it.get("targets") or [])


def note_prompt(memory: Any, req: Any) -> None:
    """Whose turn comes just before ours, from the turns seen (public information)."""
    act = str(req.active_player or "")
    if not act:
        return
    o = memory.__dict__.setdefault(MEM, {})
    if act == req.player_name and o.get("last") not in (None, act):
        o["before_us"] = o["last"]
    if act == req.player_name:
        o["acted"] = []
    elif act not in o.setdefault("acted", []):
        o["acted"].append(act)                  # had or has the turn since ours
    o["last"] = act


def _last_turn_before_ours(memory: Any, req: Any) -> bool:
    """The active player is the one before us; unknown (no turn of ours yet, or that player has left): any opponent."""
    before = (memory.__dict__.get(MEM) or {}).get("before_us")
    alive = {str(p.get("name")) for p in (req.observation or {}).get("board") or []
             if isinstance(p, dict) and not p.get("is_you") and (p.get("life") is None or int(p.get("life") or 0) > 0)}
    return before not in alive or before == str(req.active_player or "")


def _ours(req: Any) -> dict[str, Any]:
    return next((p for p in (req.observation or {}).get("board") or [] if isinstance(p, dict) and p.get("is_you")), {})


def _uses_stack(req: Any) -> bool:
    """A card of ours that acts on a spell or ability and is not interaction (a copy effect): offered only once there is
    something to aim it at, so a new object on the stack must be asked."""
    from .goldfish import interaction_cards, shield_cards
    me = _ours(req)
    cards = list((req.observation or {}).get("your_hand") or [])
    for zone in ("hand", "battlefield", "graveyard", "exile", "command"):
        cards += me.get(zone) or []
    inert = interaction_cards() | shield_cards()
    return any(isinstance(c, dict) and str(c.get("name")) not in inert
               and any(OBJECT_TARGET.search(str(r)) for r in c.get("rules") or []) for c in cards)


def wanted(req: Any, goldfish: bool) -> list[str]:
    """What the engine offers the seat now that it could have a use for (names)."""
    from .goldfish import forbidden_choice
    return [str(c.get("name") or c.get("id")) for c in req.legal.choices or []
            if not (goldfish and forbidden_choice(c))]


OFF: frozenset[str] = frozenset()                                               # asked only when COMMANDER_LAB_PARAMS names it


def _on(name: str) -> bool:
    """Whether a window is asked: what ``COMMANDER_LAB_PARAMS`` says, else its default."""
    for part in os.environ.get("COMMANDER_LAB_PARAMS", "").split(","):
        k, _, v = part.partition("=")
        if k.strip() == name:
            return v.strip() not in ("0", "0.0", "")
    return name not in OFF


def _top_tutor(req: Any) -> bool:
    """We hold a card that searches for another and puts it on top: our upkeep is the time for it."""
    from .upkeep_tutor import held
    return bool(held(_ours(req).get("hand") or (req.observation or {}).get("your_hand")))


def _before_our_turn(req: Any, *, step: str, stack: list, end_step: bool, plan_live: bool, memory: Any, goldfish: bool, offered: bool) -> Skip | None:
    """The two windows XMage passes by default with an empty stack: the end step before our turn, and our upkeep."""
    if not end_step or plan_live or not _last_turn_before_ours(memory, req):
        return None
    watch = "own,cards,stack" if goldfish else "own,board,life,stack,ask"
    tutor = _on("csi_upkeep") and _top_tutor(req)
    if step == "POSTCOMBAT_MAIN" and not stack and (tutor or offered and (goldfish or _on("csi_end_step_ia"))):
        return Skip("end_of_turn", watch, "end_step")
    if step in END_STEPS and not stack and tutor:
        return Skip("next_main", "step,ask", "upkeep")
    return None


def choose(req: Any, *, memory: Any, goldfish: bool, plan_live: bool, end_step: bool, offer: bool = False) -> Skip | None:
    """The skip with which this pass is sent, or None for a plain pass. Called only for a decided pass."""
    from ...deterministic import _anything_playable
    legal = req.legal
    if req.action_type != "GAME_SELECT" or legal.combat_phase or not legal.can_pass and legal.choices:
        return None
    me = req.player_name
    active = str(req.active_player or "")
    if not me or not active:
        return None
    stack = [it for it in (req.observation or {}).get("stack") or [] if isinstance(it, dict)]
    run = run_length(stack)
    if any(_aimed_at_us(it, me) for it in stack[:run]):
        run = 0                               # each of them is asked
    offered = bool(legal.choices) or _anything_playable(req.observation or {})
    mine = active == me
    step = str(req.step or "").upper()
    if not goldfish:
        if run >= 2 and not offered:
            return Skip("stack_resolved", "own,top,stack,board,life,step", "run", run)
        if not mine and end_step and len(stack) == 1 and step in END_STEPS and (legal.choices or _on("csi_upkeep") and _top_tutor(req)) \
                and _on("csi_end_step_ia") and _last_turn_before_ours(memory, req):
            return Skip("stack_resolved", "own,top,stack,board,life,ask", "end_step_again", run)
        return None if mine else _before_our_turn(req, step=step, stack=stack, end_step=end_step, plan_live=plan_live, memory=memory,
                                                  goldfish=False, offered=bool(legal.choices))
    window = None if mine else _before_our_turn(req, step=step, stack=stack, end_step=end_step, plan_live=plan_live, memory=memory, goldfish=True,
                                                offered=bool(wanted(req, True)))
    if window is not None:
        return window
    # F6 would pass the end step from which our upkeep is asked for
    waits = end_step and not mine and _on("csi_upkeep") and _top_tutor(req) and _last_turn_before_ours(memory, req)
    if not waits and not mine and not plan_live and not any(_owner(it) == me for it in stack) and not wanted(req, True):
        return Skip("next_turn_skip_stack", ("own,offer" if offer else "own,cards") + (",stack" if _uses_stack(req) else ""), "idle")
    if end_step and not mine and stack and step in END_STEPS and _last_turn_before_ours(memory, req):
        return Skip("stack_resolved", "own,top,stack,ask", "end_step_again", run)
    if run >= 2:
        return Skip("stack_resolved", "own,top,stack", "run", run)
    return None
