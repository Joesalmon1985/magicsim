"""Shared combination machinery for every CCA-001 pilot (reused across the four cEDH decks).

* **Intents.** A loop step is often several engine prompts: select a permanent, pick which of its abilities,
  choose the ability's target, then answer its triggers ("Untap that permanent?"). The specialist that chose the
  step attaches a ``combo_intent`` feature to its recommendation; when that recommendation wins, the player stores the
  intent and :class:`IntentSpecialist` answers the follow-up prompts the way the step needs them. An intent lives
  for one turn and a few decisions.
* **Loop guard.** Every loop is bounded: a per-turn action cap and a no-progress check (the loop's own progress
  measure, such as floating mana or opposing life, must move within a few cycles), so a loop never stalls a game.
* **Finisher.** :func:`finisher_target` gives the number of repetitions a "1 damage to each opponent" outlet needs
  (the highest opposing life total), so a loop stops once it has enough to win.
* **Board helpers.** Colours among our permanents, whether a permanent can tap now (summoning sickness and haste
  enablers), floating mana by colour.

Everything here reads seat-visible information only.
"""

from __future__ import annotations

from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from ..generalist.specialists import Specialist

INTENT = "cedh_intent"
GUARD = "cedh_loop_guard"

# Permanents that let our creatures use {T} abilities the turn they arrive (all in the pinned Sisay list)
HASTE_FOR_ABILITIES = {"Samut, Hazoret's Champion", "Shang-Chi, Master of Kung Fu", "Tyvar, Jubilant Brawler"}


# ---- intents --------------------------------------------------------------------------------------------------------

def intent(card: str, ability: str = "", targets: tuple[str, ...] | list[str] = (), answers: dict[str, str] | None = None,
           decisions: int = 14) -> dict[str, Any]:
    """The follow-up answers a step needs. ``ability``: a lowercase fragment of the ability text to pick when the
    engine asks which ability of ``card``; ``targets``: target names in the order the prompts come (the
    activation's own target first, then trigger targets); ``answers``: message fragment -> "yes"/"no"."""
    return {"card": card, "ability": ability.lower(), "targets": list(targets),
            "answers": {k.lower(): v for k, v in (answers or {}).items()}, "left": decisions}


def store_intent(ctx: Context, it: dict[str, Any]) -> None:
    ctx.memory.__dict__[INTENT] = dict(it, turn=ctx.view.turn, targets=list(it["targets"]))


def current_intent(ctx: Context) -> dict[str, Any] | None:
    it = ctx.memory.__dict__.get(INTENT)
    if not it:
        return None
    if it.get("turn") != ctx.view.turn or it.get("left", 0) <= 0:
        ctx.memory.__dict__.pop(INTENT, None)
        return None
    return it


class IntentSpecialist(Specialist):
    """Answers the prompts that follow a loop step the way the step was planned (see the module docstring)."""

    id = "intent"
    kinds = ("choose_ability", "target", "ask", "priority")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        it = current_intent(ctx)
        if it is None:
            return []
        it["left"] -= 1
        msg = (ctx.req.message or "").lower()
        if ctx.kind == "choose_ability" and it["ability"] and it["card"].lower() in msg:
            out = []
            for c in ctx.choices:
                d = str(c.get("description") or c.get("text") or "").lower()
                if it["ability"] in d:
                    out.append(self.rec({"choice": choice_key(c)}, 90.0, f"planned step: {it['card']} '{it['ability']}'"))
                    break
            return out
        if ctx.kind == "target" and it["targets"]:
            want = it["targets"][0]
            c = next((c for c in ctx.choices if str(c.get("name") or "") == want), None)
            if c is not None:
                it["targets"].pop(0)
                return [self.rec({"choice": choice_key(c)}, 90.0, f"planned step: target {want}")]
            return []
        if ctx.kind == "ask":
            for frag, ans in it["answers"].items():
                if frag in msg:
                    return [self.rec({"choice": ans}, 90.0, f"planned step: '{frag}' -> {ans}")]
        return []


# ---- loop guard -----------------------------------------------------------------------------------------------------

def loop_guard(ctx: Context, line: str, progress: float, *, cap: int, patience: int) -> tuple[bool, dict[str, Any]]:
    """Count one loop action for ``line`` this turn; False once the cap is reached or ``progress`` (any number
    that grows while the loop is productive: floating mana, damage dealt, cards drawn) has not grown for
    ``patience`` actions."""
    g = ctx.memory.__dict__.setdefault(GUARD, {})
    rec = g.get(line)
    if rec is None or rec["turn"] != ctx.view.turn:
        rec = g[line] = {"turn": ctx.view.turn, "actions": 0, "best": progress, "since": 0, "stopped": ""}
    if rec["stopped"]:
        return False, rec
    if progress > rec["best"]:
        rec["best"], rec["since"] = progress, 0
    else:
        rec["since"] += 1
    if rec["actions"] >= cap:
        rec["stopped"] = f"action cap {cap}"
    elif rec["since"] > patience:
        rec["stopped"] = f"no progress in {patience} actions"
    if rec["stopped"]:
        return False, rec
    rec["actions"] += 1
    return True, rec


# ---- board helpers --------------------------------------------------------------------------------------------------

def opposing_life(ctx: Context) -> list[int]:
    return [int(o.life) for o in ctx.view.opponents if o.alive and int(o.life) > 0]


def finisher_target(ctx: Context) -> int:
    """Repetitions a 'deal 1 damage to each opponent' outlet needs to win: the highest opposing life total."""
    return max(opposing_life(ctx), default=0)


def pool(ctx: Context) -> dict[str, int]:
    """Our floating mana by symbol (W U B R G C), from our own board entry."""
    for pl in (ctx.req.observation or {}).get("board") or []:
        if isinstance(pl, dict) and pl.get("name") == ctx.view.me.name:
            return {k: int(v) for k, v in (pl.get("mana_pool") or {}).items() if isinstance(v, (int, float)) and v}
    return {}


def colours_among_permanents(ctx: Context) -> set[str]:
    """Colours among the nonland permanents we control (the catalogue's colour identity stands in for a
    permanent's colour; for the cards these pilots use the two agree)."""
    out: set[str] = set()
    for p in ctx.view.me.battlefield:
        if p.is_land or p.is_token:
            continue
        e = ctx.catalogue.get(p.name) or {}
        out |= set(e.get("color_identity") or [])
    return out & set("WUBRG")


def can_tap(ctx: Context, perm) -> bool:
    if perm is None or perm.tapped:
        return False
    if perm.is_land or not perm.is_creature or not perm.summoning_sick:
        return True
    if perm.has("haste"):
        return True
    return any(p.name in HASTE_FOR_ABILITIES for p in ctx.view.me.battlefield)


def perm_named(ctx: Context, name: str):
    return next((p for p in ctx.view.me.battlefield if p.name == name), None)


def activate_choice(ctx: Context, name: str) -> dict[str, Any] | None:
    return next((c for c in ctx.choices if str(c.get("name") or "") == name and c.get("action") == "activate"), None)


# ---- card priority: what never to discard or bottom -----------------------------------------------------------------

class KeepSpecialist(Specialist):
    """Discard, bottom and similar 'lose a card from hand' prompts. The generalist throws away the cheapest card,
    which in cEDH is the combination: iteration 01 (Blue Farm goldfish) discarded Demonic Consultation, Tainted Pact
    and Thassa's Oracle at cleanup and bottomed Lotus Petal on two mulligans. This keeps, in order: pieces of a line
    that is not dormant, tutors that find a missing piece of the best line, mana while we are short of it (lands and
    fast mana with fewer than four lands out), and pieces of any catalogued line. Everything else is left to the
    generalist's lowest-value rule."""

    id = "keep"
    kinds = ("target",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        from ..generalist.specialists import target_intent
        from .plans import tutor_can_find
        from .roles import role_of

        what, _ = target_intent(ctx)
        if what not in ("discard", "bottom"):
            return []
        st = getattr(ctx, "cedh", None)
        if st is None:
            return []
        hand_ids = {str(h.id) for h in ctx.view.hand}
        live = {p for s in st.statuses if s.stage != "dormant" for p in s.line.pieces}
        every = {p for s in st.statuses for p in s.line.pieces}
        best = st.best
        missing = list(best.in_library) if best is not None else []
        lands_out = len(ctx.view.me.lands)
        out = []
        for c in ctx.choices:
            key = choice_key(c)
            if key not in hand_ids and ctx.view.perms_by_id.get(key) is not None:
                continue        # a permanent (sacrifice-like prompt): not a hand card
            name = str(c.get("name") or "")
            role = role_of(name, ctx.catalogue)
            e = ctx.catalogue.get(name) or {}
            if name in live:
                out.append(self.rec({"choice": key}, -30.0, f"keep {name}: a piece of a live line", keep="line"))
            elif missing and role.adviser in ("tutor", "finale") and any(tutor_can_find(name, p, ctx.catalogue)
                                                                         for p in missing):
                out.append(self.rec({"choice": key}, -15.0, f"keep {name}: it finds {missing[0]}", keep="tutor"))
            elif lands_out < 4 and ("Land" in (e.get("types") or []) or role.adviser in ("fast_mana", "mana_rock",
                                                                                          "mana_dork")):
                out.append(self.rec({"choice": key}, -10.0, f"keep {name}: mana while we have {lands_out} lands",
                                    keep="mana"))
            elif name in every:
                out.append(self.rec({"choice": key}, -6.0, f"keep {name}: a combination piece", keep="piece"))
        return out


# ---- colour needs (tutor priority for lands) --------------------------------------------------------------------------

def colours_produced(ctx: Context, name: str, rules: list[str] | None = None) -> set[str]:
    from .mana import source_options
    e = ctx.catalogue.get(name) or {}
    out: set[str] = set()
    for opt in source_options(name, rules if rules is not None else list(e.get("rules") or [])):
        for u in opt:
            out |= set(u.colors) & set("WUBRG")
    return out


# Colours that depend on opposing lands (Exotic Orchard makes nothing against the goldfish seats)
UNRELIABLE_COLOUR_SOURCES = {"Exotic Orchard"}


def colour_need(ctx: Context, st) -> dict[str, float]:
    """How much each colour of our identity is wanted from one more source: 4 plus its pips for a colour the best
    line needs and no permanent of ours makes, 2 for any other colour we cannot make, 2 for one made fewer times
    than the line needs it, otherwise a little.
    Counts tapped permanents too: they untap next turn."""
    import re
    ident = set(getattr(ctx.profile, "colors", "") or "") or set("WUBRG")
    have = {c: 0 for c in "WUBRG"}
    for p in ctx.view.me.battlefield:
        if p.name in UNRELIABLE_COLOUR_SOURCES:
            continue
        for c in colours_produced(ctx, p.name, list(p.rules) or None):
            have[c] += 1
    pips = {c: 0 for c in "WUBRG"}
    best = st.best if st is not None else None
    cost = ""
    if best is not None:     # the whole line: its own mana plus every piece still to be cast, wherever it is now
        cost = best.line.mana + "".join((ctx.catalogue.get(pc) or {}).get("mana_cost") or "" for pc in best.line.pieces
                                        if best.line.zone_of(pc) != "battlefield")
    for sym in re.findall(r"\{([WUBRG])\}", cost):
        pips[sym] += 1
    need = {}
    for c in ident & set("WUBRG"):
        if have[c] == 0:
            need[c] = 4.0 + pips[c] if pips[c] else 2.0
        elif have[c] < pips[c]:
            need[c] = 2.0
        else:
            need[c] = 0.3
    return need
