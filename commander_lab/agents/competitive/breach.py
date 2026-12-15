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
        if how == "mana" and c.get("action") == "activate" and not _escape(c):
            # the bridge truncates the ability text ("Sacrifice Lion's Eye Diamond, Discard your hand: ..."); LED's
            # only activated ability on the battlefield is its mana ability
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
        if not float(ctx.p("led_activation", 1.0)):
            # a bridge without engine patch 0010 cannot activate LED (see the staple breach_eval): only the guard
            return self._guard(ctx) if perm_named(ctx, BREACH) is not None else []
        if perm_named(ctx, BREACH) is None:
            return self._start(ctx, mem)
        if not self._viable(ctx):
            return self._guard(ctx)
        return self._step(ctx, mem)

    @staticmethod
    def _viable(ctx: Context) -> bool:
        """The loop runs only with Lion's Eye Diamond reachable (battlefield, hand or graveyard) and Thassa's Oracle
        not exiled: without LED a self-targeted Brain Freeze only mills our own pieces. Gate run bf-v7 (BlueFarm
        g05-e376, round 8): Breach was cast to escape Demonic Tutor, and with no LED anywhere the loop step milled us
        twice with Brain Freeze (70, then 61 cards left); a round-9 win became a timeout."""
        hand = {h.name for h in ctx.view.hand}
        gy = {str(c.get("name")) for c in ctx.view.me.graveyard if isinstance(c, dict)}
        if not oracle_available(ctx):
            return False
        return perm_named(ctx, LED) is not None or LED in hand or LED in gy

    # ---- the loop ------------------------------------------------------------------------------------------------

    def _step(self, ctx: Context, mem: dict[str, Any]) -> list[Recommendation]:
        """One step of the loop. Lion's Eye Diamond is cracked at priority, as the rules require ('activate only as
        an instant': the engine refuses it during a payment), for three blue; it discards the hand, so Brain Freeze
        (or Thassa's Oracle) is escaped from the graveyard with the floating mana. Engine patch 0010 lists LED as
        an 'activate' choice; before it, LED's mana was unreachable (docs/cedh/bluefarm/02-breach-led-bridge.md)."""
        view = ctx.view
        fp = pool(ctx)
        blue, total = fp.get("U", 0), sum(fp.values())
        lib = view.me.library_size
        led = perm_named(ctx, LED)
        crack = _choice(ctx, LED, "mana") if led is not None else None
        hand = [h.name for h in view.hand]
        gy = {str(c.get("name")) for c in view.me.graveyard if isinstance(c, dict)}
        discarded = sum(1 for n in hand if n not in PROTECTED)       # fuel LED's discard adds
        out = self._guard(ctx)

        def crack_for(piece: str, why: str) -> list[Recommendation] | None:
            # LED's mana pays for the piece's escape: the piece must be in hand or graveyard with three spare cards
            if crack is None or piece not in (set(hand) | gy) or fodder(ctx, piece) + discarded < 3:
                return None
            mem.update(turn=view.turn, colour="U", colour_once=True)
            return out + [self.rec({"choice": choice_key(crack)}, 165.0, why, line="breach_led_brainfreeze")]

        # the finish: Oracle enters with its own {U}{U} of devotion
        if lib <= blue_devotion(ctx) + 2:
            for how in ("cast", "escape"):
                c = _choice(ctx, ORACLE, how)
                if c is None or (how == "escape" and fodder(ctx, ORACLE) < 3):
                    continue
                if blue >= 2 or ctx_can_pay(ctx, "{U}{U}"):
                    return out + [self.rec({"choice": choice_key(c)}, 170.0,
                                           f"breach loop: Thassa's Oracle with {lib} card(s) in the library, wins")]
            r = crack_for(ORACLE, f"breach loop: Lion's Eye Diamond for blue, Thassa's Oracle next ({lib} cards left)")
            if r is not None:
                return r
        if lib > 0:
            payable = (blue >= 1 and total >= 2) or (total < 2 and ctx_can_pay(ctx, "{1}{U}"))
            freeze = _choice(ctx, FREEZE, "cast") or (
                _choice(ctx, FREEZE, "escape") if fodder(ctx, FREEZE) >= 3 else None)
            if freeze is not None and payable:
                it = intent(FREEZE, targets=[view.me.name],
                            answers={"change this": "no", "choose the order": "no", "already selected": "no"},
                            decisions=80)
                mem.update(turn=view.turn, freezes=mem.get("freezes", 0) + 1)
                return out + [self.rec({"choice": choice_key(freeze)}, 160.0,
                                       f"breach loop: Brain Freeze on ourselves ({lib} cards left)",
                                       line="breach_led_brainfreeze", combo_intent=it)]
            r = crack_for(FREEZE, f"breach loop: Lion's Eye Diamond for blue, Brain Freeze escapes next ({lib} cards left)")
            if r is not None:
                return r
        if led is None:
            # with the library gone, LED's mana is what casts Oracle: gate run bf-final50 (BlueFarm g01-aaae, round
            # 9) milled to 0 holding {U}, with Oracle and LED in the graveyard, and passed into the losing draw
            c = _choice(ctx, LED, "cast") or (_choice(ctx, LED, "escape") if fodder(ctx, LED) >= 3 else None)
            if c is not None and (lib > 0 or ORACLE in set(hand) | gy):
                return out + [self.rec({"choice": choice_key(c)}, 160.0, "breach loop: Lion's Eye Diamond",
                                       line="breach_led_brainfreeze")]
        return out

    def _guard(self, ctx: Context) -> list[Recommendation]:
        """With Breach out, an escape outside the loop spends three graveyard cards the loop needs, and once the spare
        cards run out the exile takes line pieces: gate run bf-v1 (BlueFarm g01-ba74, round 7) escaped Grinding
        Station, Intuition and Lotus Petal, and the Petal's escape exiled Thassa's Oracle."""
        out = []
        gy = {str(c.get("name")) for c in ctx.view.me.graveyard if isinstance(c, dict)}
        live = float(ctx.p("led_activation", 1.0)) and (
            _choice(ctx, FREEZE, "cast") or _choice(ctx, FREEZE, "escape") or FREEZE in gy)
        at_risk = sorted(gy & PROTECTED - {BREACH})
        for c in ctx.choices:
            name = str(c.get("name") or "")
            if not _escape(c) or name in PROTECTED:
                continue
            n = fodder(ctx, name)
            if n < 3:
                out.append(self.rec({"choice": choice_key(c)}, -80.0,
                                    f"breach: escaping {name} would exile a line piece"))
            elif at_risk and n < 5:
                # the observation can lag a cancelled cast (the card still listed in the graveyard), so a margin of
                # two spare cards guards the pieces sitting there
                out.append(self.rec({"choice": choice_key(c)}, -30.0,
                                    f"breach: escaping {name} risks exiling {at_risk[0]}"))
            elif live:
                out.append(self.rec({"choice": choice_key(c)}, -25.0,
                                    f"breach loop: {name}'s escape spends fuel the loop needs"))
        return out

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
        if not oracle_available(ctx):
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
        if "color" not in msg and "colour" not in msg:
            return []
        if mem.get("colour_once"):
            mem["colour_once"] = False
            want = {"U": "blue", "B": "black", "R": "red", "W": "white", "G": "green"}[mem["colour"]]
        elif "add 3" in msg and perm_named(ctx, BREACH) is not None and self._viable(ctx):
            # LED cracked by another adviser (the staple's loop evaluation): the loop still wants blue for Brain
            # Freeze or Oracle. Gate run bf-final50b (BlueFarm g16-4390, round 6) took white and stalled the loop
            want = "blue"
        else:
            return []
        for c in ctx.choices:
            if str(c.get("description") or c.get("name") or "").lower() == want:
                return [self.rec({"choice": choice_key(c)}, 95.0, f"breach loop: {want} from Lion's Eye Diamond")]
        return []


def oracle_available(ctx: Context) -> bool:
    """Thassa's Oracle can still enter for the finish: not exiled, and not already on our battlefield with its
    trigger spent. Gate run bf-final50 (BlueFarm g48-068c, round 8) started the loop with Oracle in play, milled the
    library to 0 and lost at the draw."""
    exile = {str(c.get("name")) for c in (getattr(ctx.view, "my_exile", None) or []) if isinstance(c, dict)}
    return ORACLE not in exile and perm_named(ctx, ORACLE) is None


def ctx_total(ctx: Context) -> int:
    from .specialists import cedh
    st = cedh(ctx)
    return st.spendable.total if st is not None else 0


def ctx_can_pay(ctx: Context, cost: str) -> bool:
    from .specialists import cedh
    st = cedh(ctx)
    return st is not None and st.spendable.can_pay(parse_cost(cost))
