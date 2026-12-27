"""What each spell and ability of ours on the stack was chosen for, until it has left the stack.

The prompts that follow a cast (mode, target, price, a new target at the resolution) are answered from notes: what an answer was cast at, which
permanent a removal is for. There was one note of each kind for the whole turn. Kinnan cast Misdirection at a Daze, then Flusterstorm at a
Mindbreak Trap; when Misdirection resolved, the note spoke of Flusterstorm, nobody knew what the new target was for, and the prompt was
answered "no" eleven times (tr-r16 ia-seen-04 seat 2 rows 264 to 316).

``note`` makes one ``Intent`` for each cast or activation, from the reasons that decided it, and keeps the notes left for it. ``recall`` puts them back
when that object asks. ``heard`` compares the answer to every prompt with the intention: an answer against it goes into the record of the decision with the
adviser that gave it (``details["intent"]``), and so do a prompt of a winning step that no part of that step answered, and the end of an intention that
did not run its course (undone, its target gone).
``answers`` holds an ability to the permanent it was used for, and a price to what was announced. The other prompts are read where they were: by the
deck's executors, the interaction part and the general advisers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..generalist.core import Recommendation, choice_key
from .cardfacts import comes_back, helps_target
from . import bound
from .arbiter import decided_level, level_of

PHYREXIAN = re.compile(r"pay (\d+) life instead of (\{[WUBRG]\})", re.I)
OPEN, ENDED = "csi_intents", "csi_intents_ended"
# the notes other parts leave for the card just cast; one that is not of this turn, or names another card, is not kept
NOTES = ("csi_answer_intent", "csi_removal_for", "csi_moment", "csi_engine_target", "csi_combat_target", "csi_shield_target", "csi_counter_target",
         "csi_grave_target", "csi_hush", "csi_kicker")
FREE = re.compile(r"\((free|pitch|life|sacrifice|land|commander|evoke)\)", re.I)
STRONGER = re.compile(r"do not win this turn|live through their attack|stop a win", re.I)
FINDS = re.compile(r"\bcast [^>\[]* -> (?!pile)([^(\[]+?)(?: \[| \(|$)")        # "cast Enlightened Tutor -> Sol Ring (+3.2; ..."
X = re.compile(r"\bX=(\d+)")
LATER_STEPS = re.compile(r" \[[^\]]*\]")         # "[towards next turn: ...]": the steps after this one, which name cards of their own
WINNING = 3                     # a step of a verified win, or the answer that keeps one alive
MOST = 12


@dataclass
class Intent:
    turn: Any
    card: str
    key: str                                    # the choice it was
    purpose: str                                # the reason that decided it
    by: str                                     # and whose it was
    level: int
    ability: bool = False
    target: str = ""                            # the name of what it is for, where the reason or a note gives one
    target_id: str = ""
    how: str = ""                               # paid otherwise than with its mana
    x: int | None = None
    notes: dict[str, Any] = field(default_factory=dict)
    told: set[str] = field(default_factory=set)
    seen: bool = False                          # it has been on the stack
    aim: bound.Aim | None = None                # what its prompt is held to (bound.py), from the module that proposed it
    clock: dict[str, float] = field(default_factory=dict)          # each opponent's turns to a win as it was chosen
    outcome: dict[str, str] | None = None       # what became of the aim: kept, or replanned and why

    def wins(self) -> bool:
        return _of_a_win(self)

    def record(self) -> dict[str, Any]:
        out = {"for": self.card, "purpose": self.purpose[:140], "by": self.by, "level": self.level}
        return out | {k: v for k, v in (("target", self.target), ("how", self.how), ("x", self.x)) if v not in ("", None)}


def _items(ctx: Any) -> list[dict]:
    from .specialist import _ours_item
    return [it for it in ctx.view.stack or [] if _ours_item(ctx, it)]


def _open(ctx: Any) -> list[Intent]:
    return ctx.memory.__dict__.setdefault(OPEN, [])


def _is(i: Intent, it: dict) -> bool:
    name = str(it.get("source_card") or it.get("name")) if i.ability else str(it.get("name"))
    return i.card == name and bool(it.get("ability_text")) == i.ability


def _note_fits(note: Any, turn: Any, card: str) -> bool:
    if isinstance(note, dict):
        return note.get("turn") == turn and note.get("card", card) == card
    return isinstance(note, tuple) and bool(note) and note[0] == turn


def note(ctx: Any, action: dict[str, Any], reason: str, by: str, level: int, target: str = "") -> Intent | None:
    """The action that goes out at a priority prompt, with what it is for."""
    c = next((c for c in ctx.choices or [] if str(choice_key(c)) == str(action.get("choice"))), None)
    if c is None or c.get("action") == "land" or str(action.get("choice")).startswith("mana:"):
        return None
    casts = c.get("action") == "cast" or any(str(t).lower().startswith("cast ") for t in c.get("playable_abilities") or ())
    card, mem = str(c.get("name")), ctx.memory.__dict__
    notes = {k: mem[k] for k in NOTES if k in mem and _note_fits(mem[k], ctx.view.turn, card)}
    said = notes.get("csi_answer_intent") or {}
    removal = notes.get("csi_removal_for") or (None, "", "")
    if removal[1] != card:
        notes.pop("csi_removal_for", None)
    i = Intent(ctx.view.turn, card, str(choice_key(c)), re.sub(r"^L\d \w+: ", "", str(reason)), by, level, not casts,
               str(said.get("target") or (removal[2] if removal[1] == card else "") or target or ""), notes=notes)
    if m := FREE.search(str(reason)):
        i.how = m[1].lower()
    if m := X.search(str(reason)):
        i.x = int(m[1])
    held = {**{str(p.id): p.name for pl in [ctx.view.me, *ctx.view.opponents] for p in pl.battlefield}}
    ids = [k for k, n in held.items() if n == i.target]
    # which of two of one name: as the note of the part that chose it says
    chosen = [str(n[k]) for n, k in ((notes.get("csi_moment") or (), 2), (removal, 3)) if len(n) > k and n[1] == card and held.get(str(n[k])) == i.target]
    i.target_id = chosen[0] if chosen and not said else ids[0] if len(ids) == 1 and not said else ""
    out = _open(ctx)
    out.append(i)
    del out[:-MOST]
    return i


def note_verdict(ctx: Any, verdict: Any, player: Any = None) -> Intent | None:
    if ctx.kind != "priority" or verdict.action.get("choice") in (None, "no"):
        return None
    if player is not None and bound.on():
        aim = bound.of_play(player, ctx, verdict)
        i = note(ctx, verdict.action, verdict.reason, verdict.lead, decided_level(verdict), aim.names[0] if aim else _named(ctx, verdict))
        if i is not None and aim is not None:
            i.aim, i.target, i.target_id, i.clock = aim, aim.names[0], (aim.ids or ("",))[0], bound.clock_now(player, ctx)
        return i
    return note(ctx, verdict.action, verdict.reason, verdict.lead, decided_level(verdict), _named(ctx, verdict))


def _named(ctx: Any, verdict: Any) -> str:
    """The target as the reason names it, where the proposal does not give it as data."""
    # the interaction part let the play go because of what it takes there, not for the adviser's target (tr-v9 ia-seen-04 Blue Farm row 95: Otawara "goes
    # to Sisay", and was used for Orcish Bowmasters)
    for c in verdict.contributions:
        f = c.get("features") if c.get("score", 0) > 0 else None
        if isinstance(f, dict) and f.get("part") == "interact" and f.get("purpose") == "aim an answer" and f.get("target"):
            return str(f["target"])
    # whoever decided it says what for: others who would have used it otherwise do not (tr-r19 ia-seen-09 seat 2 row 7: a search for Sol Ring)
    named = next((str(c["features"]["target"]) for c in verdict.contributions if c.get("specialist") == verdict.lead and c.get("score", 0) > 0
                  and isinstance(c.get("features"), dict) and c["features"].get("target")), "")
    why = str(verdict.reason).split("; [", 1)[0]
    if not named and (m := FINDS.search(why)):
        named = m[1]
    if not named:                               # else the opposing permanent that the first reason names for this step (tr-r22 ia-fresh-02 seat 2
        why = LATER_STEPS.sub("", why)          # row 119: our plan went on with "cast Rograkh", and the untap for Gaea's Cradle went to RogSi's Rograkh)
        named = max((p.name for o in ctx.view.opponents for p in o.battlefield if re.search(rf"(?<!\w){re.escape(p.name)}(?!\w)", why)), key=len, default="")
    return named


def of(ctx: Any) -> Intent | None:
    """The intention of the object on top of the stack, where it is ours."""
    top = (ctx.view.stack or [None])[-1]
    if top is None or not any(top is it for it in _items(ctx)):
        return None
    return next((i for i in reversed(_open(ctx)) if _is(i, top)), None)


def sweep(ctx: Any) -> None:
    """Ends the intentions whose object has left the stack. A decision starts with it."""
    mem = ctx.memory.__dict__
    kept: list[Intent] = []
    ended: list[dict[str, Any]] = []
    items = _items(ctx)
    undone = (ctx.req.observation or {}).get("cancelled") if isinstance(ctx.req.observation, dict) else None
    ids = {str(p.id) for pl in [ctx.view.me, *ctx.view.opponents] for p in pl.battlefield}
    for i in reversed(_open(ctx)):
        at = next((n for n, it in enumerate(items) if _is(i, it)), None)
        if at is not None:
            items.pop(at)
            i.seen = True
            if i.target_id and i.target_id not in ids and "gone" not in i.told:
                i.told.add("gone")
                ended.append(i.record() | {"change": f"{i.target} has left: it is aimed again"})
            kept.append(i)
        elif isinstance(undone, dict) and str(undone.get("id")) == i.key and i.turn == ctx.view.turn:
            ended.append(i.record() | {"change": f"undone: {undone.get('reason')}"})
        elif not i.seen and i.turn == ctx.view.turn and ctx.kind != "priority":
            kept.append(i)                      # asked for a price or a target before the engine shows it on the stack
    mem[OPEN] = kept[::-1]
    mem[ENDED] = [*(mem.get(ENDED) or []), *ended][-MOST:]     # told with the next decision that keeps a record


def recall(ctx: Any) -> Intent | None:
    """The notes of the object that asks now, put back where the readers of the prompt look for them."""
    if ctx.kind == "priority":
        return None
    i = of(ctx)
    if i is not None:
        ctx.memory.__dict__.update(i.notes)
    return i


def _used_for(player: Any, ctx: Any, i: Intent, recs: Any) -> list[Recommendation]:
    """The target of an ability is the permanent it was used for (F-001: tr-r16 ia-seen-03, Otawara for Earthcraft took Kinnan, Boseiju for
    Cryptolith Rite took Enduring Vitality). What stops a win of this turn, or keeps us alive, goes before it."""
    if not i.ability or not i.target or "aimed" in i.told or (_items(ctx) or [{}])[-1].get("targets"):
        return []
    theirs = {str(p.id) for o in ctx.view.opponents for p in o.battlefield}
    hits = [c for c in ctx.choices if str(c.get("name")) == i.target and str(choice_key(c)) in theirs]
    ours = {str(choice_key(c)) for c in ctx.choices if str(c.get("name")) == i.target} - {str(choice_key(c)) for c in hits}
    if hits and helps_target(re.sub(r"<[^>]+>", "", str((_items(ctx) or [{}])[-1].get("ability_text") or "")), str(ctx.req.message or "")):
        return []                               # what helps its target is for one of ours; the reason named theirs for something else (F-385, tr-r24 ia-seen-07 s3
        #                                         row 224: "missing Gaea's Cradle", and Formidable Speaker untapped an opponent's instead of our Ancient Tomb)
    if not hits or any(r.score > 0 and level_of(r) <= 2 and STRONGER.search(str(r.reason)) for r in recs):
        return []
    if not i.target_id and any(r.score > 0 and level_of(r) <= WINNING and str(r.action.get("choice")) in ours for r in recs):
        return []                               # ours of the same name, by the line itself (tr-r23 gf-seen-24 row 98: Oboro untapped Kinnan's Gaea's Cradle)
    c = next((c for c in hits if str(choice_key(c)) == i.target_id), hits[0])
    if "destroy target" in str((_items(ctx) or [{}])[-1].get("ability_text")).lower() and comes_back(ctx.view.perms_by_id.get(str(choice_key(c)))):
        return []                               # nothing is gained by it (tr-v9 ia-seen-05 s3 row 119): our aim chooses again
    return [player.csi.rec({"choice": choice_key(c)}, 700.0, f"{i.card} was used for {i.target}", csi_level=2)]


def answers(player: Any, ctx: Any, recs: Any = ()) -> list[Recommendation]:
    """What the intention itself answers: the target of an ability, and the price. An answer that keeps a win of ours alive, announced as free,
    leaves the win its mana (tr-r17 ia-fresh-01 seat 1 row 1360: Force of Will was announced as free and paid with {3}{U}{U}). On another
    player's turn our mana comes back before we need it, and the card or the land is worth more (tr-r19 ia-fresh-08 seat 2 rows 278, 429)."""
    i = of(ctx)
    if i is not None and ctx.kind == "target":
        return _used_for(player, ctx, i, recs)
    if i is not None and ctx.kind == "ask" and (m := PHYREXIAN.match(str(ctx.req.message or ""))):
        return _symbol(player, ctx, i, int(m[1]), m[2])
    if i is None or not i.how or i.level > WINNING or not str(ctx.req.message or "").lower().startswith("you may choose an alternative cost"):
        return []
    if not ctx.view.my_turn and not _unpaid(ctx, i.card):
        return []
    other = [c for c in ctx.choices if "no alternative cost" not in str(c.get("description", "")).lower()]
    if len(other) != 1 or len(ctx.choices) != 2:
        return []
    return [player.csi.rec({"choice": choice_key(other[0])}, 60.0, f"{i.card} was announced as {i.how}: the mana is kept", csi_level=4)]


def _unpaid(ctx: Any, card: str) -> str:
    """Why the mana cost of the spell that asks how it is paid cannot be: it would be undone (F-242, tr-v9 ia-seen-18 s2 row 348: Force of Negation at
    the winning Finale of Devastation, two Treasures under Collector Ouphe counted for it)."""
    from . import payment, unpayable
    normal = next((str(c.get("description")) for c in ctx.choices if "no alternative cost" in str(c.get("description", "")).lower()), "")
    cost = "".join(re.findall(r"\{[^}]+\}", normal))
    return unpayable._no_mana(ctx, card, cost, payment._card(ctx, card)) if cost and hasattr(ctx, "catalogue") else ""


def _symbol(player: Any, ctx: Any, i: Intent, life: int, symbol: str) -> list[Recommendation]:
    """"Pay 2 life instead of {U}?": yes where nothing makes that mana and the life is not our last; refused, the spell would be undone (F-011, tr-v9 ia-seen-18
    s0 rows 447, 448: Mental Misstep for our Squirrel Girl with every blue source tapped or locked)."""
    from . import payment, unpayable
    if (ctx.view.me.life or 0) <= life or not unpayable._no_mana(ctx, i.card, symbol, payment._card(ctx, i.card)):
        return []
    return [player.csi.rec({"choice": "yes"}, 60.0, f"nothing of ours makes {symbol}: {life} life pay for {i.card}", csi_level=4)]


def _of_a_win(i: Intent) -> bool:
    return i.level <= 1 or "verified win" in i.purpose or "committed" in i.purpose


def heard(ctx: Any, verdict: Any, i: Intent | None) -> list[dict[str, Any]]:
    """For the record: the change of plan since the last decision, an answer that goes against what the object was for, and a prompt of a
    winning step that its executor left to somebody else (Tainted Pact for Thassa's Oracle stopped at Mana Vault, tr-r18 gf-fresh-01 seat 0
    row 291)."""
    out = list(ctx.memory.__dict__.pop(ENDED, None) or [])
    if i is None or ctx.kind == "priority":
        return out
    names = {str(choice_key(c)): str(c.get("name") or c.get("description")) for c in ctx.choices or []}
    took = names.get(str(verdict.action.get("choice")), str(verdict.action.get("choice", "no")))
    if i.outcome is not None:
        out.append(i.record() | i.outcome | {"took": took})
        i.outcome = None
    against = ctx.kind == "target" and i.target in names.values() and took != i.target and "aimed" not in i.told
    if against and bound.on() and (i.aim is None or "bound" in i.told or took in i.aim.names):
        against = False                         # nobody proposed that name as an aim, or the change has its reason
    if ctx.kind == "target" and i.target in names.values():
        i.told.add("aimed")
    if against:
        out.append(i.record() | {"against": took, "who": verdict.lead, "why": str(verdict.reason)[:140]})
    elif _of_a_win(i) and verdict.lead != "csi" and len(ctx.choices or []) != 1:
        out.append(i.record() | {"unanswered": str(ctx.req.message or "")[:80], "took": took, "who": verdict.lead, "why": str(verdict.reason)[:140]})
    return out


__all__ = ["Intent", "answers", "heard", "note", "note_verdict", "of", "recall", "sweep"]
