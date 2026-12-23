"""The master controller: at each decision, which part of the pilot acts, and why.

Three parts make proposals and none of them chooses (docs/cedh/architecture/INTERACTIVE-DESIGN.md):

  win        a win this turn, or a step of a line under way
  develop    the fastest way towards a win; also every ordinary play, and passing
  interact   what stops an opponent, protects our own win, or holds a card back for either (csi/interact/)

``Controller.choose`` takes every recommendation of the decision, gives each part's best action as a ``Proposal`` and picks
one. The order of precedence is the arbiter's (arbiter.py): a committed plan's step (1), then a win or the answer to an
opposing win (2), a verified win (3), what protects a line (4), progress (5), everything else (6). So a win goes before all
but an opposing win that must be answered first, and developing is what is left. The controller never adds a move of its own.

The record says what each part proposed and, for each proposal not taken, why: ``Decision.plan["controller"]``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..generalist.arbiter import Verdict
from ..generalist.core import Recommendation, choice_key
from .arbiter import LEVEL_NAMES, arbitrate_levels, decided_level, level_of

WIN, DEVELOP, INTERACT = "win", "develop", "interact"
PARTS = (WIN, DEVELOP, INTERACT)

# the reference advisers by the part they speak for; the others develop, except about an interaction card
WIN_ADVISERS = frozenset({"win_planner", "breach_loop", "loop", "sisay_engine", "derevi", "haste_finish"})
INTERACT_ADVISERS = frozenset({"stack", "removal", "protection", "threat", "board_wipe"})
AIMING_ADVISERS = frozenset({"targeting", "cedh_target"})        # they aim whatever is being cast: the card says for whom
MAX_CHOICES = 400                       # above it a prompt is a list of names, and no card is looked up
TEXT = 140


@dataclass(slots=True)
class Proposal:
    part: str
    action: dict[str, Any]
    purpose: str
    reason: str
    level: int
    score: float                        # the part's own weighted support at that level
    adviser: str
    key: str = ""                       # the action as the arbiter compares it
    cards: tuple[str, ...] = ()
    mana: str = ""
    turns: int | None = None            # turns until it wins, where the part knows it (0: this turn)
    confidence: float | None = None     # a verified win 1; developing: the chance to win next turn; an answer: the threat
    rejected: str = ""                  # why it was not taken; "" for the one chosen

    def record(self) -> dict[str, Any]:
        out: dict[str, Any] = {"part": self.part, "action": self.action, "for": self.purpose, "level": self.level,
                               "score": round(self.score, 1), "by": self.adviser, "why": self.reason[:TEXT]}
        if self.cards:
            out["cards"] = list(self.cards)
        if self.mana:
            out["mana"] = self.mana
        if self.turns is not None:
            out["turns"] = self.turns
        if self.confidence is not None:
            out["confidence"] = round(self.confidence, 2)
        if self.rejected:
            out["rejected"] = self.rejected[:TEXT]
        return out


class Controller:
    def __init__(self) -> None:
        self.stats: dict[str, dict[str, int]] = {"chose": {}, "over": {}}

    # -- which part a recommendation speaks for ----------------------------------------------------------------------------
    @staticmethod
    def _names(ctx: Any) -> tuple[dict[str, str], bool]:
        """(choice key -> card name at a priority prompt, whether this prompt aims an interaction card of ours)."""
        from .goldfish import interaction_cards
        choices = ctx.choices or []
        if ctx.kind == "priority":
            return ({choice_key(c): str(c.get("name") or "") for c in choices if c.get("action") != "land"}
                    if len(choices) <= MAX_CHOICES else {}), False
        me = ctx.view.me.name
        ours = next((it for it in reversed(ctx.view.stack or []) if (it.get("controller") or it.get("owner")) == me), None)
        return {}, ours is not None and str(ours.get("name")) in interaction_cards()

    @staticmethod
    def part_of(r: Recommendation, names: dict[str, str], aiming: bool = False) -> str:
        part = (r.features or {}).get("part")
        if part:
            return part
        if r.specialist == "csi":
            if str(r.reason).startswith(("development:", "committed set-up")):
                return DEVELOP
            return WIN if level_of(r) <= 3 and r.score > 0 else DEVELOP
        if r.specialist in WIN_ADVISERS:
            return WIN
        if r.specialist in INTERACT_ADVISERS or aiming and r.specialist in AIMING_ADVISERS:
            return INTERACT
        if r.specialist == "staple" and (r.features or {}).get("band") in ("victory", "combo") and r.score > 0:
            return WIN
        if names:
            from .goldfish import interaction_cards
            if names.get(str(r.action.get("choice"))) in interaction_cards():
                return INTERACT
        return DEVELOP

    # -- the decision ------------------------------------------------------------------------------------------------------
    def choose(self, ctx: Any, recs: list[Recommendation], weights: dict[str, float], legal: Any,
               held: bool = False) -> tuple[Verdict, dict[str, Any] | None]:
        """(the verdict, the record of every proposal). ``held``: a turn plan holds the decision, no other part was asked."""
        verdict = arbitrate_levels(recs, weights, legal)
        try:
            record = self.explain(ctx, recs, weights, verdict, held)
        except Exception as e:  # noqa: BLE001 - the record never costs a decision
            ctx.memory.unsupported[f"controller_error:{type(e).__name__}"] += 1
            record = None
        return verdict, record

    def proposals(self, ctx: Any, recs: list[Recommendation], weights: dict[str, float],
                  chosen: str) -> tuple[list[Proposal], dict[str, list[tuple[str, Recommendation]]]]:
        """Each part's best action (and the chosen one, where that is not its part's best), and the vetoes by action."""
        names, aiming = self._names(ctx)
        support: dict[tuple[str, str], list] = {}      # (part, action) -> [level, score at that level, best rec]
        vetoes: dict[str, list[tuple[str, Recommendation]]] = {}
        for r in recs:
            if not r.score:
                continue
            part, key = self.part_of(r, names, aiming), r.key
            if r.score < 0:
                if 2 <= level_of(r) <= 4:                       # the arbiter's vetoes
                    vetoes.setdefault(key, []).append((part, r))
                continue
            lv, w = level_of(r), float(weights.get(r.specialist, 1.0)) * r.score
            s = support.get((part, key))
            if s is None or lv < s[0]:
                support[(part, key)] = [lv, w, r, w]
            elif lv == s[0]:
                s[1] += w
                if w > s[3]:
                    s[2], s[3] = r, w
        out = []
        for part in PARTS:
            mine = {k: s for (p, k), s in support.items() if p == part}
            if not mine:
                continue
            best = min(mine, key=lambda k: (mine[k][0], -mine[k][1]))
            for k in {best: 0, chosen: 0} if chosen in mine else (best,):
                out.append(self._proposal(ctx, part, k, *mine[k][:3]))
        return out, vetoes

    @staticmethod
    def _proposal(ctx: Any, part: str, key: str, level: int, score: float, r: Recommendation) -> Proposal:
        p = Proposal(part, r.action, "", str(r.reason), level, score, r.specialist, key)
        choice = r.action.get("choice")
        c = next((c for c in ctx.choices if choice_key(c) == str(choice)), None) \
            if choice is not None and len(ctx.choices or []) <= MAX_CHOICES else None
        if c is not None and c.get("name"):
            p.cards = (str(c["name"]),)
            if ctx.kind == "priority" and c.get("action") != "land":
                p.mana = str(c.get("mana_cost") or "")
        purpose = (r.features or {}).get("purpose")
        base = getattr(getattr(ctx, "csi", None), "base", None)
        if part == WIN:
            purpose = purpose or {1: "the committed line's step", 2: "a win"}.get(level, "a line's step")
            if getattr(getattr(base, "win_now", None), "won", None):
                p.turns, p.confidence = 0, 1.0
        elif part == INTERACT:
            purpose = purpose or ("aim an answer" if ctx.kind != "priority" else "answer or remove")
            threats = getattr(getattr(ctx, "csi_strategy", None), "threats", None)
            if threats:
                p.confidence = max(t.score for t in threats)
        else:
            purpose = purpose or ("pass" if choice == "no" and ctx.kind == "priority" else "develop")
            p.confidence = getattr(base, "p_next", None)
        p.purpose = purpose
        return p

    def explain(self, ctx: Any, recs: list[Recommendation], weights: dict[str, float], verdict: Verdict,
                held: bool = False) -> dict[str, Any]:
        """Every proposal beside the verdict, each rejected one with its reason."""
        chosen = Recommendation(verdict.action, 0.0, "", "").key
        props, vetoes = self.proposals(ctx, recs, weights, chosen)
        level = decided_level(verdict)
        taken = [p for p in props if p.key == chosen]
        # several parts may want the same action: the one that carries it at the highest level has the decision
        lead = min(taken, key=lambda p: (p.level, -p.score)) if taken else None
        illegal = {Recommendation(x["action"], 0.0, "", "").key: str(x["problem"]) for x in verdict.rejected
                   if not str(x.get("problem")).startswith(("lower at level", "vetoed"))}
        best = {}                               # an action's highest level over all the parts: what a veto is held against
        for p in props:
            best[p.key] = min(best.get(p.key, 9), p.level)
        if held and lead is not None and lead.part == WIN:
            lead.turns, lead.confidence = 0, 1.0
        for p in props:
            if p is lead:
                continue
            veto = min(vetoes.get(p.key) or (), key=lambda v: level_of(v[1]), default=None)
            if p.key == chosen:
                p.rejected = f"the same action, carried by {lead.part}"
            elif p.key in illegal:
                p.rejected = f"not legal: {illegal[p.key]}"
            elif veto is not None and best[p.key] >= level_of(veto[1]):
                p.rejected = f"vetoed by {veto[0]}: {veto[1].reason}"
            elif p.level > level:
                p.rejected = f"{LEVEL_NAMES[level]} goes before {LEVEL_NAMES.get(p.level, 'the rest')}"
            else:
                p.rejected = "less support than the action chosen"
        part = lead.part if lead is not None else DEVELOP
        why = self._why(part, lead, level, held)
        self.stats["chose"][part] = self.stats["chose"].get(part, 0) + 1
        for p in props:
            if p.rejected and p.part != part:
                k = f"{part}>{p.part}"
                self.stats["over"][k] = self.stats["over"].get(k, 0) + 1
        out = {"chose": part, "why": why, "proposals": [p.record() for p in props]}
        if vetoes:
            out["vetoes"] = [{"part": by, "action": r.action, "why": str(r.reason)[:TEXT]} for by, r in
                             [v[0] for v in vetoes.values()][:4]]
            out["vetoed"] = len(vetoes)
        return out

    @staticmethod
    def _why(part: str, lead: Proposal | None, level: int, held: bool) -> str:
        if lead is None:
            return "no part proposed a legal action: the engine's default"
        if held:
            return "a committed plan holds the turn: the other parts were not asked"
        if part == INTERACT:
            return {2: "it stops an opposing win or protects ours, before our own next step",
                    3: "an answer on a line's level"}.get(level, "nothing of ours is worth more now")
        if part == WIN:
            return "a win of ours goes first" if level <= 3 else "the line's step is worth most now"
        return "no win of ours, and nothing that must be answered first" if level > 3 else "a rule of the game or of the plan"

    def committed(self, action: dict[str, Any], why: str) -> dict[str, Any]:
        """The record of a decision the committed win (or set-up) holds: no other part is asked."""
        part = DEVELOP if "committed set-up" in why else WIN
        self.stats["chose"][part] = self.stats["chose"].get(part, 0) + 1
        p = Proposal(part, action, "the committed line's step", why, 1, 1000.0, "csi", turns=0 if part == WIN else None,
                     confidence=1.0 if part == WIN else None)
        return {"chose": part, "why": self._why(part, p, 1, True), "proposals": [p.record()]}


def add_record(plan_json: str, record: dict[str, Any] | None, limit: int = 24000) -> str:
    """The controller's record as the last key of the decision's record, where it still fits whole; else in short."""
    import json
    if not record or not plan_json.endswith("}"):
        return plan_json
    for r in (record, {"chose": record["chose"], "why": record["why"], "cut": True}):
        extra = json.dumps(r, separators=(",", ":"), default=str)
        if len(plan_json) + len(extra) + 15 <= limit:
            return plan_json[:-1] + ("," if len(plan_json) > 2 else "") + '"controller":' + extra + "}"
    return plan_json


__all__ = ["Controller", "DEVELOP", "INTERACT", "PARTS", "Proposal", "WIN", "add_record"]
