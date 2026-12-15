"""Underworld Breach + Lion's Eye Diamond + Brain Freeze, finished by Thassa's Oracle (card-specific intelligence).

With Breach on the battlefield every card in our graveyard can be cast by escape (its cost plus exiling three
other graveyard cards). Lion's Eye Diamond escapes for {0} and is sacrificed for three mana of one colour; Brain
Freeze escapes for {1}{U} and, targeting ourselves, mills three cards per storm copy. Each LED + Brain Freeze pair
nets one mana and two storm, so the library is soon gone. Then Thassa's Oracle (from hand, or escaped from the
graveyard: {U}{U}) wins when it enters with our devotion to blue at least the library size.

Joe's demonstration (docs/cedh/demonstrations/01-joe-bluefarm-gate-seed.md) won on own turn 6 with this engine
and finished through Demonic Tutor -> Oracle -> Consultation. Milling the whole library first needs neither.

The specialist plays the loop one step at a time from the main phase with the stack empty. It plans follow-up
prompts through the combo intent (Brain Freeze targets ourselves, its copies keep their target) and answers
LED's colour itself. Escape exile costs go through CedhTargetSpecialist._escape_exile, which spends lands and
spare cards before line pieces and tutors.
"""

from __future__ import annotations

from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from ..generalist.specialists import Specialist, is_cast
from .combo import intent, perm_named, pool
from .mana import parse_cost

BREACH = "Underworld Breach"
LED = "Lion's Eye Diamond"
FREEZE = "Brain Freeze"
ORACLE = "Thassa's Oracle"
# never exiled for an escape while the loop runs (CedhTargetSpecialist keeps line pieces too)
PROTECTED = {BREACH, LED, FREEZE, ORACLE, "Demonic Consultation", "Tainted Pact", "Demonic Tutor"}
MEMORY = "breach_loop"


def _escape(c: dict[str, Any]) -> bool:
    return c.get("action") == "activate" and any("with escape" in str(t).lower()
                                                 for t in (c.get("playable_abilities") or []))


def _choice(ctx: Context, name: str, how: str) -> dict[str, Any] | None:
    """The choice that casts ``name`` from hand ('cast'), by escape ('escape') or activates its mana ('mana')."""
    for c in ctx.choices:
        if str(c.get("name") or "") != name:
            continue
        if how == "cast" and is_cast(c):
            return c
        if how == "escape" and _escape(c):
            return c
        if how == "mana" and c.get("action") == "activate" and not _escape(c) and any(
                "add" in str(t).lower() for t in (c.get("playable_abilities") or [])):
            return c
    return None


def blue_devotion(ctx: Context) -> int:
    n = 0
    for p in ctx.view.me.battlefield:
        cost = (p.card or {}).get("mana_cost") or ""
        n += str(cost).count("{U}") + str(cost).count("U/")
    return n


def fodder(ctx: Context, excluding: str = "") -> int:
    """Graveyard cards an escape may exile: not a piece of this line or its finish."""
    names = [str(c.get("name")) for c in ctx.view.me.graveyard if isinstance(c, dict)]
    return sum(1 for n in names if n not in PROTECTED and n != excluding)


class BreachLoopSpecialist(Specialist):
    id = "breach_loop"
    kinds = ("priority", "choose_choice")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        view = ctx.view
        if not view.my_turn:
            return []
        mem = ctx.memory.__dict__.setdefault(MEMORY, {})
        if ctx.kind == "choose_choice":
            return self._colour(ctx, mem)
        if not view.is_main_phase or view.stack:
            return []
        from .plans import READY, RISKY
        from .specialists import cedh
        st = cedh(ctx)
        if st is not None and st.best is not None and st.best.stage in (READY, RISKY):
            return []           # an executable line is ready: the win planner plays it (Breach escapes included)
        if perm_named(ctx, BREACH) is None:
            return self._start(ctx, mem)
        return self._step(ctx, mem)

    # ---- the loop ------------------------------------------------------------------------------------------------

    def _step(self, ctx: Context, mem: dict[str, Any]) -> list[Recommendation]:
        view = ctx.view
        fp = pool(ctx)
        blue, total = fp.get("U", 0), sum(fp.values())
        lib = view.me.library_size
        # the finish: Oracle enters with its own {U}{U} of devotion
        if lib <= blue_devotion(ctx) + 2:
            for how in ("cast", "escape"):
                c = _choice(ctx, ORACLE, how)
                if c is None or (how == "escape" and fodder(ctx, ORACLE) < 3):
                    continue
                if blue >= 2 or ctx_can_pay(ctx, "{U}{U}"):
                    return [self.rec({"choice": choice_key(c)}, 170.0,
                                     f"breach loop: Thassa's Oracle with {lib} card(s) in the library, wins")]
        led_mana = _choice(ctx, LED, "mana")
        if lib > 0:
            freeze = _choice(ctx, FREEZE, "cast") or (
                _choice(ctx, FREEZE, "escape") if fodder(ctx, FREEZE) >= 3 else None)
            if freeze is not None and ((blue >= 1 and total >= 2) or (total == 0 and led_mana is None
                                                                       and ctx_can_pay(ctx, "{1}{U}"))):
                mem.update(turn=view.turn, freezes=mem.get("freezes", 0) + 1)
                it = intent(FREEZE, targets=[view.me.name],
                            answers={"change this": "no", "choose the order": "no"}, decisions=80)
                return [self.rec({"choice": choice_key(freeze)}, 160.0,
                                 f"breach loop: Brain Freeze on ourselves ({lib} cards left)",
                                 line="breach_led_brainfreeze", combo_intent=it)]
        if led_mana is not None:
            mem.update(turn=view.turn, colour="U", colour_once=True)
            return [self.rec({"choice": choice_key(led_mana)}, 160.0,
                             "breach loop: sacrifice Lion's Eye Diamond for blue", line="breach_led_brainfreeze",
                             combo_intent=intent(LED, ability="add"))]
        led = _choice(ctx, LED, "cast") or (_choice(ctx, LED, "escape") if fodder(ctx, LED) >= 3 else None)
        if led is not None and (lib > 0 or _choice(ctx, ORACLE, "cast") or _choice(ctx, ORACLE, "escape")):
            return [self.rec({"choice": choice_key(led)}, 160.0, "breach loop: Lion's Eye Diamond",
                             line="breach_led_brainfreeze")]
        return []

    def _start(self, ctx: Context, mem: dict[str, Any]) -> list[Recommendation]:
        """Cast Breach when the loop can run this turn: LED and Brain Freeze in hand or graveyard, Oracle not lost,
        and enough mana and graveyard to make the first escapes."""
        breach = _choice(ctx, BREACH, "cast")
        if breach is None:
            return []
        hand = {h.name for h in ctx.view.hand}
        gy = {str(c.get("name")) for c in ctx.view.me.graveyard if isinstance(c, dict)}
        if not ({LED, FREEZE} <= (hand | gy)):
            return []
        exile = {str(c.get("name")) for c in (getattr(ctx.view, "my_exile", None) or []) if isinstance(c, dict)}
        if ORACLE in exile:
            return []
        if not ctx_can_pay(ctx, "{1}{R}"):
            return []
        spare = fodder(ctx) + sum(1 for n in hand if n not in PROTECTED)
        after = ctx_total(ctx) - 2
        if LED in hand:
            # LED's mana discards the hand: those cards feed Brain Freeze's escape
            ok = (FREEZE in hand and after >= 2) or spare >= 3
        else:
            # LED escapes first (three graveyard cards), or Brain Freeze from hand mills them in
            ok = fodder(ctx) >= 3 or (FREEZE in hand and after >= 2)
        if not ok:
            return []
        mem.update(turn=ctx.view.turn, started=True)
        return [self.rec({"choice": choice_key(breach)}, 140.0,
                         "breach loop: Underworld Breach, then LED + Brain Freeze on ourselves into Thassa's Oracle",
                         line="breach_led_brainfreeze")]

    def _colour(self, ctx: Context, mem: dict[str, Any]) -> list[Recommendation]:
        msg = (ctx.req.message or "").lower()
        if mem.get("turn") != ctx.view.turn or not mem.get("colour_once") or ("color" not in msg and "colour" not in msg):
            return []
        mem["colour_once"] = False
        want = {"U": "blue", "B": "black", "R": "red", "W": "white", "G": "green"}[mem["colour"]]
        for c in ctx.choices:
            if str(c.get("description") or c.get("name") or "").lower() == want:
                return [self.rec({"choice": choice_key(c)}, 95.0, f"breach loop: {want} from Lion's Eye Diamond")]
        return []


def ctx_total(ctx: Context) -> int:
    from .specialists import cedh
    st = cedh(ctx)
    return st.spendable.total if st is not None else 0


def ctx_can_pay(ctx: Context, cost: str) -> bool:
    from .specialists import cedh
    st = cedh(ctx)
    return st is not None and st.spendable.can_pay(parse_cost(cost))
