"""Interaction advisers: counterspells, free interaction, protection and win-window enablers (SCS-001, Agent D1).

Division of labour with CCA-001: its ``stack`` specialist decides WHETHER to counter the top opposing object
(+25 + danger) and picks the cheapest applicable counter. These advisers add what that rule lacks:

* a *state-dependent* importance of the opposing object (``stack_importance``): threat grading, Thassa's Oracle
  only a win with a small library or a follow-up in hand, interaction cast into our win window, counter wars;
* each counter's economics: scope (CCA's ``counter_applies``), free conditions (commander out, off-turn,
  Pact's upkeep, Mindbreak's three spells, pitch cards that are never live combination pieces), Mana Drain's
  mana, Flusterstorm's tax against the opponent's open mana, Misstep only on MV1 that matters;
* redirects (Misdirection / Deflecting Swat), which CCA's stack specialist never casts;
* protection that creates a window: Silence, Grand Abolisher, Ranger-Captain, Hexing Squelcher, Teferi's
  Protection, Glacial Chasm; and "protection" reservations that hold a counter for our imminent win.

Local helpers that belong in common.py: ``_cca_protects_costs``, ``win_window``, ``opposing_items``.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from ..framework import Advice, CardAdviser, Registry, Threat
from ..reservations import Reservation
from ..threat import opponent_win_imminent, threat_for
from .common import (affordable_now, blue_cards_in_hand, follow_ups, line_pieces_wanted, name_of, stack_top,
                     top_is_opponents)

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState

LIVE_STAGES = ("ready", "risky", "tutor", "develop")


# ---- local helpers -----------------------------------------------------------------------------------------------

def _cca_protects_costs(s: "StapleState") -> bool:
    """A CCA pilot guarantees a live line piece is never exiled/pitched (its KeepSpecialist + counter_castable)."""
    return s.cedh is not None


def _ctrl(it: dict[str, Any]) -> str:
    return str(it.get("controller") or it.get("owner") or "")


def opposing_items(s: "StapleState") -> list[dict[str, Any]]:
    return [it for it in (s.view.stack or []) if _ctrl(it) != s.me]


def win_window(s: "StapleState") -> Any:
    """Our line that is ready/risky right now (CCA planner), or None."""
    r = s.line_ready()
    if r is not None:
        return r
    b = s.best_line()
    if b is not None and getattr(b, "stage", "") in ("ready", "risky"):
        return b
    return None


def line_alive(s: "StapleState") -> bool:
    b = s.best_line()
    return b is not None and getattr(b, "stage", "") in LIVE_STAGES


def _role(s: "StapleState", name: str) -> str:
    try:
        from ...competitive.roles import role_of
        return role_of(name, s.ctx.catalogue).adviser
    except Exception:  # noqa: BLE001
        return ""


def _is_interaction(s: "StapleState", name: str) -> bool:
    return _role(s, name) in ("counterspell", "removal", "redirect", "stax", "silence", "board_wipe")


def _is_wipe(s: "StapleState", name: str) -> bool:
    if _role(s, name) == "board_wipe":
        return True
    rules = " ".join((s.ctx.catalogue.get(name) or {}).get("rules") or []).lower()
    return bool(re.search(r"(destroy|exile) all (creatures|nonland|permanents|artifacts|other|noncreature)|"
                          r"each creature|all creatures|choose one.*(destroy|exile) all|destroy each", rules))


def _our_key_pieces(s: "StapleState") -> set[str]:
    b = s.best_line()
    return set(b.line.pieces) if b is not None else set()


def counter_war(s: "StapleState") -> tuple[dict[str, Any], bool] | None:
    """(our spell, is_win_step) when an opposing counter/redirect/removal is on top of OUR key spell."""
    items = list(s.view.stack or [])
    if len(items) < 2 or _ctrl(items[-1]) == s.me or not _is_interaction(s, name_of(items[-1])):
        return None
    pieces = _our_key_pieces(s)
    for it in reversed(items[:-1]):
        if _ctrl(it) != s.me:
            continue
        nm = name_of(it)
        if nm in pieces:
            return it, win_window(s) is not None
        try:
            from ...competitive.specialists import danger_of
            if danger_of(nm, s.ctx, is_ability=bool(it.get("ability_text"))) >= 7:
                return it, False
        except Exception:  # noqa: BLE001
            pass
    return None


def stack_importance(s: "StapleState") -> tuple[float, str]:
    """0-10 importance of the top opposing stack object, from the threat grading and the actual state, falling
    back to CCA-001's public-knowledge danger (so both specialists share a scale)."""
    top = stack_top(s)
    if not top or not top_is_opponents(s):
        return 0.0, ""
    nm = name_of(top)
    ctrl = _ctrl(top)
    t = threat_for(s, nm, ctrl) or threat_for(s, nm)
    if t is not None:
        imp, why = float(t.danger), f"{nm}: {t.level} ({t.reason})"
    else:
        try:
            from ...competitive.specialists import danger_of
            imp, why = float(danger_of(nm, s.ctx, is_ability=bool(top.get("ability_text")))), f"{nm}: public danger"
        except Exception:  # noqa: BLE001
            imp, why = 3.0, nm
    # Thassa's Oracle is a win only with a small library or a follow-up (Consultation / Pact): with the
    # controller's hand empty after casting it there is no follow-up, so it is a 1/3 and not worth a counter.
    if nm == "Thassa's Oracle":
        opp = s.view.opponent(ctrl)
        if opp is not None and (t is None or t.level != "remove_now") and opp.hand_size == 0:
            return min(imp, 2.0), f"{nm}: no cards left in hand for a follow-up, library {opp.library_size}"
    # interaction cast into our own win window answers the win, so it matters more than its card suggests
    if win_window(s) is not None and s.my_turn and _is_interaction(s, nm):
        imp = max(imp, 8.0)
        why += " (cast into our win window)"
    if counter_war(s) is not None:
        imp = max(imp, 9.0)
        why += " (aimed at our key spell)"
    return imp, why


def _applies(s: "StapleState", counter: str, item: dict[str, Any], scope: str) -> bool:
    """CCA's counter_applies when the card has a CCA counter role, else the same scopes evaluated locally."""
    if scope == "blue":                      # Pyroblast / Red Elemental Blast: blue spells only
        return not item.get("ability_text") and "{U" in str((s.ctx.catalogue.get(name_of(item)) or {}).get("mana_cost") or "")
    try:
        from ...competitive.roles import role_of
        from ...competitive.specialists import counter_applies
        if role_of(counter, s.ctx.catalogue).adviser == "counterspell":
            return counter_applies(s.ctx, counter, item)
    except Exception:  # noqa: BLE001
        pass
    if item.get("ability_text"):
        return False
    e = s.ctx.catalogue.get(name_of(item)) or {}
    if scope == "blue":
        return "{U" in str(e.get("mana_cost") or "")
    return True


def _hard_payable(s: "StapleState", card: str) -> bool:
    c = s.cost_of(card)
    if not c or c == "{0}":
        return False
    try:
        return s.can_pay(c)
    except Exception:  # noqa: BLE001
        return False


def expendables(s: "StapleState", exclude: str) -> list[str]:
    """Blue cards in hand we can pitch without touching a live combination (never line pieces)."""
    wanted = line_pieces_wanted(s)
    return [n for n in blue_cards_in_hand(s, exclude=exclude) if n not in wanted]


def _opp_open(s: "StapleState", controller: str) -> int:
    o = s.view.opponent(controller)
    if o is None:
        return 0
    return sum(1 for p in o.battlefield if not p.tapped and (p.is_land or "mana_production" in p.classes))


def _commander_out(s: "StapleState") -> bool:
    return any(p.is_commander for p in s.view.me.battlefield)


def _wins_on_resolution(s: "StapleState", item: dict[str, Any]) -> bool:
    """An opposing Thassa's Oracle whose controller's library is within reach of their blue devotion."""
    if name_of(item) != "Thassa's Oracle":
        return False
    o = s.view.opponent(_ctrl(item))
    if o is None:
        return False
    dev = 2 + sum(str((p.card or {}).get("mana_cost") or "").count("{U}") for p in o.battlefield)
    return o.library_size <= dev


def _unpayable_next_upkeep(s: "StapleState") -> bool:
    """Pact: {3}{U}{U} at our next upkeep. Every mana permanent untaps (except "doesn't untap" ones already tapped):
    count the mana each produces from its rules text ({C}{C}{C} = 3, "for each creature" = our creatures), the
    blue-capable ones, and Kinnan's +1 per nonland mana ability. Conservative: a source we cannot read counts 0.
    (Round 1 g02: the previous land-and-class count missed moxen and Basalt Monolith and vetoed a payable Pact.)"""
    total, blue = 0, 0
    me = s.view.me.battlefield
    creatures = sum(1 for p in me if p.is_creature)
    kinnan = any(p.name == "Kinnan, Bonder Prodigy" for p in me)
    for p in me:
        text = " ".join(str(r) for r in (p.rules or []))
        low = text.lower()
        if "add {" not in low and "add one mana" not in low:
            continue
        if p.tapped and "doesn't untap" in low:
            continue
        m = re.search(r"add ((?:\{[^}]+\})+)", low)
        n = len(re.findall(r"\{[^}]+\}", m.group(1))) if m else 1
        if "for each creature" in low:
            n = max(n, creatures)
        if "metalcraft" in low and sum(1 for q in me if "Artifact" in ((q.card or {}).get("types") or [])) < 3:
            continue
        if kinnan and not p.is_land:
            n += 1
        total += n
        if "{u}" in low or "any color" in low or "one mana of any" in low \
                or "U" in ((p.card or {}).get("color_identity") or []) and p.is_land:
            blue += 1
    return not (total >= 5 and blue >= 2)


# ---- counterspells -----------------------------------------------------------------------------------------------

class Counterspell(CardAdviser):
    """params: pitch (n blue cards exiled), pitch_off_turn, free_commander, scope, bar (extra importance needed),
    gift (a score penalty for what the controller receives)."""

    id = "counterspell"
    category = "counterspell"

    def _hold(self, choice: dict[str, Any], why: str, score: float = -15.0, **kw: Any) -> list[Advice]:
        return [self.advise(choice, score, why, timing="hold", **kw)]

    def economics(self, s: "StapleState", top: dict[str, Any], imp: float) -> tuple[float, str, bool]:
        """(score adjustment, note, veto). Overridden by cards with special costs."""
        adj, notes = 0.0, []
        hard = _hard_payable(s, self.card)
        n = int(self.p("pitch", 0))
        if not hard and n:
            if self.p("pitch_off_turn") and s.my_turn:
                return 0.0, "free only on opponents' turns", True
            if len(expendables(s, self.card)) < n and not _cca_protects_costs(s):
                return 0.0, "only live line pieces left to pitch", True
            adj -= 1.5 * n
            notes.append(f"pitch {n} blue card(s)")
        if not hard and self.p("free_commander"):
            if not _commander_out(s):
                return 0.0, "needs a commander on the battlefield", True
            notes.append("free via commander")
        adj -= float(self.p("gift", 0.0))
        return adj, ", ".join(notes), False

    def threshold_relief(self, s: "StapleState", top: dict[str, Any]) -> float:
        return 0.0

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        if not top_is_opponents(s):
            return self._hold(choice, "interaction held for a dangerous stack object",
                              retain=["no opposing spell to answer"])
        top = stack_top(s)
        scope = str(self.p("scope", "any"))
        if not _applies(s, self.card, top, scope):
            return self._hold(choice, f"cannot counter {name_of(top)} ({scope} only)")
        war = counter_war(s)
        win = opponent_win_imminent(s)
        imp, why = stack_importance(s)
        adj, note, veto = self.economics(s, top, imp)
        stops_win = win is not None and name_of(top) == win.card
        if veto and getattr(self, "fatal_veto", False) and not stops_win:
            # a loss we would cause ourselves is decided at the victory band (round 1: two pilots countered
            # Earthcraft / Faerie Mastermind with Pact of Negation, CCA's stack specialist at +31, and lost at the
            # next upkeep; the card-band hold of -15 could not stop it)
            return [self.advise(choice, -150.0, f"{note}: casting it loses the game at our next upkeep",
                                band="victory", timing="hold", features={"importance": imp},
                                avoid=["self-inflicted loss"])]
        if veto and not (stops_win and getattr(self, "fatal_veto", False)):   # stopping a win: we lose either way
            return self._hold(choice, note, features={"importance": imp})
        if stops_win:
            return [self.advise(choice, 30.0 + adj, f"stop an imminent win: {win.reason}", band="victory",
                                target=win.card, features={"importance": imp}, timing="in_response")]
        if war is not None:
            ours, win_step = war
            if win_step:
                return [self.advise(choice, 35.0 + adj, f"counter the counter: protect our winning step "
                                    f"{name_of(ours)}", band="victory", target=name_of(top),
                                    features={"importance": imp}, timing="in_response")]
            return [self.advise(choice, 9.0 + adj, f"counter war: protect {name_of(ours)}", target=name_of(top),
                                features={"importance": imp}, timing="in_response")]
        thr = s.p("scs_counter_risk_tolerance", 6.0) + float(self.p("bar", 0.0)) - self.threshold_relief(s, top)
        graded = threat_for(s, name_of(top), _ctrl(top)) or threat_for(s, name_of(top))
        if "pitch" in (note or "") and not (graded is not None and graded.level in ("imminent", "remove_now")):
            # a pitched counter is a two-for-one: keep it for what matters (round 1 g03: BlueFarm pitched Force of
            # Will at Smothering Tithe, Bloom Tender and Marvin, then had nothing for the real threats)
            thr += s.p("scs_pitch_bar", 2.5)
        if imp >= thr:
            return [self.advise(choice, 4.0 + (imp - thr) + adj, f"answer {why}" + (f" [{note}]" if note else ""),
                                target=name_of(top), features={"importance": imp}, timing="in_response")]
        return self._hold(choice, f"not worth it: {why or 'low importance'}",
                          -(4.0 + (3.0 if self.p("pitch") else 0.0)),
                          avoid=["the opposing object is not currently dangerous"],
                          retain=["keep it for a win attempt or a key engine"], features={"importance": imp})

    # -- pitch selection (Force of Will, Force of Negation, Commandeer; Redirect delegates here)
    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        low = message.lower()
        if not self.p("pitch") or "exile" not in low or "blue" not in low:
            return []
        wanted = line_pieces_wanted(s)
        blue = set(blue_cards_in_hand(s, exclude=self.card))

        def cost(c: dict[str, Any]) -> tuple[int, int, str]:
            n = name_of(c)
            e = s.ctx.catalogue.get(n) or {}
            interaction = 1 if "counter" in " ".join(e.get("rules") or []).lower() else 0
            return (2 if n in wanted else 0, interaction + int(e.get("mana_value") or 0) // 3, n)
        options = [c for c in choices if name_of(c)]
        if not options:
            return []
        protect = not _cca_protects_costs(s)        # CCA pilots guarantee live pieces are never pitched
        pool = [c for c in options if not (protect and name_of(c) in wanted)] or options
        ranked = sorted(pool, key=lambda c: (name_of(c) not in blue, *cost(c)))
        out = []
        for i, c in enumerate(ranked):
            out.append(self.advise(c, max(2.0, 12.0 - 3.0 * i),
                                   f"pitch {name_of(c)}: " + ("the most expendable blue card" if i == 0
                                                              else "a less expendable choice"),
                                   target=name_of(c), timing="now"))
        if protect:
            for c in options:
                if name_of(c) in wanted:
                    out.append(self.advise(c, -40.0, f"never pitch {name_of(c)}: a live combination piece",
                                           band="reservation", avoid=["combination piece"]))
        return out

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 0.8))


class Commandeer(Counterspell):
    """Steals a noncreature spell: worth more against a game-deciding spell we could then cast ourselves."""

    def economics(self, s, top, imp):
        adj, note, veto = super().economics(s, top, imp)
        if imp >= 8:
            adj += 1.5
            note = (note + ", " if note else "") + "steal and re-aim it"
        return adj, note, veto


class ManaDrain(Counterspell):
    def _usable(self, s, top):
        gain = s.mv_of(name_of(top))
        return gain, bool(follow_ups(s, gain, exclude=self.card)) or bool(affordable_now(s, self.card))

    def economics(self, s, top, imp):
        adj, note, veto = super().economics(s, top, imp)
        gain, usable = self._usable(s, top)
        if usable and gain:
            adj += min(3.0, 0.6 * gain)
            note = f"refund {gain} mana next main phase"
        elif gain:
            adj += 0.5
        return adj, note, veto

    def threshold_relief(self, s, top):
        gain, usable = self._usable(s, top)
        return 1.5 if gain >= 4 and usable else 0.0

    def reserve(self, s):
        return protection_reservations(s, self.card)


class PactOfNegation(Counterspell):
    """Free now, {3}{U}{U} next upkeep or we lose: only when we can pay it or this is our winning turn."""

    fatal_veto = True

    def economics(self, s, top, imp):
        if win_window(s) is not None and s.my_turn:
            return 0.0, "our winning turn: the upkeep never comes", False
        if _unpayable_next_upkeep(s):
            return 0.0, "could not pay {3}{U}{U} next upkeep", True
        return -2.5, "payable next upkeep", False

    def ask(self, s, message):
        low = message.lower()
        if "pay" in low and ("{3}{u}{u}" in low or "pact" in low):
            ok = s.can_pay("{3}{U}{U}")
            return [self.advise({"choice": "yes" if ok else "no"}, 12.0, "pay the upkeep or lose the game")]
        return []

    def mulligan(self, s, hand):
        return 0.6


class Flusterstorm(Counterspell):
    """Soft counter: the controller pays {1} (plus {1} per storm copy). A hard counter only against a tapped-out
    opponent."""

    def economics(self, s, top, imp):
        copies = len(list(s.view.stack or [])) - 1     # spells already on the stack: a lower bound on storm
        need = 1 + max(0, copies)
        open_m = _opp_open(s, _ctrl(top))
        if open_m >= need:
            return 0.0, f"controller can pay the tax of {need} (open mana {open_m})", True
        return -0.5, f"controller has {open_m} open for a tax of {need}", False


class MentalMisstep(Counterspell):
    """Only on MV1 that matters: tutors, engines, or accelerants early; costs 2 life (never below 10)."""

    @staticmethod
    def _accel(s, top):
        rules = " ".join((s.ctx.catalogue.get(name_of(top)) or {}).get("rules") or []).lower()
        return "add {" in rules

    def economics(self, s, top, imp):
        if s.mv_of(name_of(top)) != 1:
            return 0.0, "not mana value 1", True
        if s.life <= 10 and not _hard_payable(s, self.card):
            return 0.0, "life too low to pay Phyrexian blue", True
        return 0.0, ("an MV1 accelerant early" if self._accel(s, top) and s.early else ""), False

    def threshold_relief(self, s, top):
        return 3.5 if (self._accel(s, top) and s.early) else 1.0    # a 2-life counter: lower bar than a Force


class MindbreakTrap(Counterspell):
    """Exiles any number of spells; free when an opponent cast three or more this turn (the engine offers it)."""

    def economics(self, s, top, imp):
        n = len(opposing_items(s))
        adj = 1.5 * max(0, n - 1)
        note = f"exile {n} opposing spells" if n > 1 else ""
        if not _hard_payable(s, self.card):
            note = (note + ", " if note else "") + "free: three spells cast this turn"
            adj += 1.0
        return adj, note, False


class Blast(Counterspell):
    """Pyroblast / Red Elemental Blast: counter a blue spell, or destroy a blue permanent."""

    def _blue_permanents(self, s: "StapleState") -> list[tuple[float, str]]:
        out = []
        try:
            from ...competitive.specialists import danger_of
        except Exception:  # noqa: BLE001
            return out
        for o in s.view.opponents:
            if not o.alive:
                continue
            for p in o.battlefield:
                if p.is_land or "{U" not in str((p.card or {}).get("mana_cost") or ""):
                    continue
                out.append((float(danger_of(p.name, s.ctx)), p.name))
        return sorted(out, reverse=True)

    def cast(self, s, choice):
        if top_is_opponents(s):
            return super().cast(s, choice)
        perms = self._blue_permanents(s)
        if perms and perms[0][0] >= 6.0 and s.stack_empty:
            d, nm = perms[0]
            return [self.advise(choice, 3.0 + (d - 6.0), f"destroy blue permanent {nm}", target=nm, timing="now",
                                features={"mode": "destroy", "danger": d})]
        return self._hold(choice, "held to counter a blue spell (our protection against Force/Counterspell)",
                          retain=["blue spells are common in this pod"])

    def target(self, s, choices, message):
        texts = [str(c.get("text") or c.get("name") or c.get("description") or "").lower() for c in choices]
        if not any("counter" in t or "destroy" in t for t in texts):
            return []
        counter_mode = top_is_opponents(s)
        out = []
        for c, txt in zip(choices, texts):
            if "counter" in txt:
                out.append(self.advise(c, 10.0 if counter_mode else -5.0,
                                       "counter the blue spell" if counter_mode else "no blue spell on the stack"))
            elif "destroy" in txt:
                out.append(self.advise(c, -5.0 if counter_mode else 10.0,
                                       "a spell is on the stack: counter it" if counter_mode
                                       else "destroy a blue permanent"))
        return out

    def mulligan(self, s, hand):
        return 0.2


# ---- redirects ---------------------------------------------------------------------------------------------------

def _aimed_at_ours(s: "StapleState", item: dict[str, Any]) -> tuple[bool, str]:
    """Is the opposing object aimed at something we need? Uses target data when the bridge gives it, otherwise
    infers it from an interaction spell sitting on one of our key spells or with a key piece in play."""
    mine = {p.name for p in s.view.me.battlefield} | {p.id for p in s.view.me.battlefield}
    mine |= {name_of(it) for it in (s.view.stack or []) if _ctrl(it) == s.me}
    tg = item.get("targets") or item.get("target") or []
    if isinstance(tg, (str, dict)):
        tg = [tg]
    for t in tg:
        n = t.get("name") if isinstance(t, dict) else str(t)
        if n and n in mine:
            return True, str(n)
    if tg:
        return False, ""
    nm = name_of(item)
    if _role(s, nm) not in ("counterspell", "removal", "redirect"):
        return False, ""
    war = counter_war(s)
    if war is not None:
        return True, name_of(war[0])
    keys = _our_key_pieces(s) & {p.name for p in s.view.me.battlefield}
    if keys:
        return True, sorted(keys)[0]
    return False, ""


class Redirect(CardAdviser):
    """Misdirection (exile a blue card) and Deflecting Swat (free with a commander): change the target of a
    removal or counter aimed at our key piece. CCA's stack specialist never casts a redirect: this carries it."""

    id = "redirect"
    category = "redirect"

    def cast(self, s, choice):
        if not top_is_opponents(s):
            return [self.advise(choice, -15.0, "redirect held for a spell aimed at our key piece", timing="hold")]
        top = stack_top(s)
        if top.get("ability_text") and self.p("spells_only"):
            return [self.advise(choice, -15.0, "Misdirection only changes a spell's target", timing="hold")]
        if not _hard_payable(s, self.card):
            if self.p("free_commander") and not _commander_out(s):
                return [self.advise(choice, -15.0, "free only with a commander on the battlefield", timing="hold")]
            if self.p("pitch") and not expendables(s, self.card) and not _cca_protects_costs(s):
                return [self.advise(choice, -15.0, "no expendable blue card to exile", timing="hold")]
        aimed, what = _aimed_at_ours(s, top)
        if not aimed:
            return [self.advise(choice, -12.0, f"{name_of(top)} is not aimed at anything we need",
                                retain=["wait for removal or a counter on our key piece"], timing="hold")]
        war = counter_war(s)
        if war is not None and war[1]:
            return [self.advise(choice, 25.0, f"redirect {name_of(top)} away from our winning step {what}",
                                band="victory", target=name_of(top), timing="in_response")]
        return [self.advise(choice, 11.0, f"redirect {name_of(top)} away from {what}", target=name_of(top),
                            timing="in_response", features={"protects": what})]

    def target(self, s, choices, message):
        low = message.lower()
        if self.p("pitch") and "exile" in low and "blue" in low:
            return Counterspell.target(self, s, choices, message)        # shared pitch selection
        out = []
        mine = {p.id for p in s.view.me.battlefield} | {p.name for p in s.view.me.battlefield}
        opp_names = {p.name for o in s.view.opponents for p in o.battlefield}
        for c in choices:
            n = name_of(c)
            if n in opp_names:
                out.append(self.advise(c, 9.0, f"new target {n}: an opposing permanent", target=n))
            elif n in mine or str(c.get("id")) in mine:
                out.append(self.advise(c, -12.0, f"never redirect onto our own {n}", avoid=["our own permanent"]))
        return out

    def reserve(self, s):
        return protection_reservations(s, self.card)

    def mulligan(self, s, hand):
        return 0.4


# ---- Silence and win-window enablers ------------------------------------------------------------------------------

class Silence(CardAdviser):
    """Opponents cannot cast spells this turn. NOT activated abilities, NOT spells already on the stack."""

    id = "silence"
    category = "protection"

    def cast(self, s, choice):
        top = stack_top(s)
        if top is not None and top_is_opponents(s):
            nm = name_of(top)
            t = threat_for(s, nm, _ctrl(top)) or threat_for(s, nm)
            if top.get("ability_text"):
                return [self.advise(choice, -20.0, "Silence does not stop activated abilities", timing="hold",
                                    avoid=["the object is an ability"])]
            if (t is not None and t.level == "remove_now") or _wins_on_resolution(s, top):
                return [self.advise(choice, -20.0, f"{nm} is already on the stack: Silence cannot stop it",
                                    timing="hold", avoid=["spell already cast"])]
            if t is not None and t.level == "imminent" and s.opp_hand_cards() > 0:
                return [self.advise(choice, 10.0, f"in response to {nm}: shut off the follow-up spell ({t.reason})",
                                    target=nm, timing="in_response", features={"threat": t.level})]
            return [self.advise(choice, -12.0, "nothing to stop with Silence", timing="hold")]
        if s.my_turn and s.main_phase and s.stack_empty:
            w = win_window(s)
            if w is not None and (s.opp_hand_cards() > 0 or s.opp_open_mana() > 0):
                return [self.advise(choice, 11.0, f"establish a protected window for {w.line.id}",
                                    features={"line": w.line.id, "opp_cards": s.opp_hand_cards()},
                                    timing="before_win_attempt")]
        step = str(s.view.step or "").upper()
        if not s.my_turn and ("UPKEEP" in step or "DRAW" in step) and s.opp_hand_cards() > 0:
            imm = [t for t in s.threats if t.level == "imminent" and t.controller == s.view.active_player]
            if imm:
                return [self.advise(choice, 9.0, f"at their {step.lower()} before they act: {imm[0].card} shows a "
                                    f"combo turn ({imm[0].reason})", target=imm[0].card, timing="their_upkeep")]
        return [self.advise(choice, -12.0, "held: cast it only to protect a win attempt or break a combo turn",
                            retain=["win window"], timing="hold")]

    def reserve(self, s):
        return protection_reservations(s, self.card)

    def mulligan(self, s, hand):
        return 0.8


class GrandAbolisher(CardAdviser):
    id = "grand_abolisher"
    category = "protection"

    def cast(self, s, choice):
        if line_alive(s) and s.stack_empty and s.main_phase:
            return [self.advise(choice, 9.0 if win_window(s) is not None else 7.0,
                                "deploy before our win turn: opponents cannot respond on our turn",
                                features={"line": s.best_line().line.id}, timing="main_phase")]
        if s.early and s.stack_empty:
            return [self.advise(choice, 3.0, "a two-mana body that protects later turns", timing="main_phase")]
        return [self.advise(choice, 1.5, "no win attempt to protect yet; deploy when mana is spare",
                            timing="main_phase")]

    def threat(self, s, controller, zone):
        if zone != "opp_battlefield":
            return None
        return Threat(self.card, controller, "imminent", 7.0, "protected win window",
                      restricts=("counter_our_spells",))

    def mulligan(self, s, hand):
        return 0.5


class RangerCaptain(CardAdviser):
    id = "ranger_captain"
    category = "protection"
    PRIORITY = ("Esper Sentinel", "Grand Abolisher", "Dark Confidant", "Mother of Runes", "Giver of Runes",
                "Deathrite Shaman", "Birds of Paradise", "Noble Hierarch", "Thalia, Guardian of Preludes")

    def cast(self, s, choice):
        wanted = [n for n in line_pieces_wanted(s) if s.mv_of(n) <= 1 and "Creature" in s.types_of(n)]
        if wanted:
            return [self.advise(choice, 7.0, f"a 3/3 that tutors {wanted[0]}, a piece of a live line",
                                timing="main_phase")]
        return [self.advise(choice, 4.0 if s.stack_empty else -8.0,
                            "a 3/3 that tutors a one-drop and keeps a one-shot Silence for later",
                            timing="main_phase")]

    def target(self, s, choices, message):
        low = message.lower()
        if "mana value 1" not in low and "creature" not in low and "search" not in low:
            return []
        wanted = line_pieces_wanted(s)
        cands = [c for c in choices if name_of(c)]
        ok = [c for c in cands if s.mv_of(name_of(c)) <= 1 and "Creature" in s.types_of(name_of(c))] or cands

        def rank(c):
            n = name_of(c)
            return (0 if n in wanted else 1, self.PRIORITY.index(n) if n in self.PRIORITY else 99, n)
        return [self.advise(c, 10.0 - 2.0 * i, f"tutor {name_of(c)}", target=name_of(c))
                for i, c in enumerate(sorted(ok, key=rank)[:4])]

    def activate(self, s, choice, texts):
        if "noncreature spells" not in texts:
            return []
        w = win_window(s)
        if s.my_turn and w is not None and (s.opp_hand_cards() > 0 or s.opp_open_mana() > 0):
            return [self.advise(choice, 10.0, f"sacrifice: opponents cannot cast noncreature spells during "
                                f"{w.line.id}", timing="before_win_attempt")]
        return [self.advise(choice, -15.0, "keep the sacrifice for a win attempt", timing="hold")]

    def mulligan(self, s, hand):
        return 0.5


class TeferisProtection(CardAdviser):
    id = "teferis_protection"
    category = "protection"

    def _combat_lethal(self, s):
        step = str(s.view.step or "").upper()
        if s.my_turn or not ("COMBAT" in step or "DECLARE" in step or "BLOCK" in step):
            return 0
        dmg = sum(p.power for o in s.view.opponents if o.alive and o.name == s.view.active_player
                  for p in o.battlefield if p.is_creature and p.tapped)
        return dmg if dmg >= s.life else 0

    def cast(self, s, choice):
        top = stack_top(s)
        board = sum(1 for p in s.view.me.battlefield if not p.is_land)
        if top is not None and top_is_opponents(s):
            nm = name_of(top)
            if _is_wipe(s, nm) and board >= 2:
                return [self.advise(choice, 11.0, f"in response to {nm}: phase our {board} permanents out",
                                    target=nm, timing="in_response", features={"board": board})]
            t = threat_for(s, nm, _ctrl(top)) or threat_for(s, nm)
            if t is not None and t.level in ("imminent", "remove_now") and any(
                    k in t.reason.lower() for k in ("damage", "life", "drain", "lose")):
                return [self.advise(choice, 30.0, f"survive {nm}: our life total cannot change ({t.reason})",
                                    band="victory", target=nm, timing="in_response")]
        lethal = self._combat_lethal(s)
        if lethal:
            return [self.advise(choice, 35.0, f"lethal attack ({lethal} damage vs {s.life} life): protection from "
                                f"everything", band="victory", timing="in_response")]
        return [self.advise(choice, -20.0, "not a value play: hold for a wipe, a lethal attack or a life-based win",
                            retain=["board wipe or lethal attack"], timing="hold")]

    def mulligan(self, s, hand):
        return 0.3


class HexingSquelcher(CardAdviser):
    id = "hexing_squelcher"
    category = "protection"

    def cast(self, s, choice):
        risk = s.opp_open_mana() >= 2 and s.opp_hand_cards() > 0
        if line_alive(s) and s.stack_empty and s.main_phase:
            ready = win_window(s) is not None
            return [self.advise(choice, 10.0 if ready and risk else 7.0,
                                "our spells cannot be countered: a win enabler against open blue mana",
                                features={"opp_open_mana": s.opp_open_mana()}, timing="before_win_attempt")]
        return [self.advise(choice, 3.5 if risk else 2.5,
                            "a ward 2/2; uncounterable spells matter once a line is live", timing="main_phase")]

    def threat(self, s, controller, zone):
        if zone != "opp_battlefield":
            return None
        return Threat(self.card, controller, "powerful", 3.5, "their spells cannot be countered",
                      restricts=("counter_our_spells",))

    def mulligan(self, s, hand):
        return 0.3


class GlacialChasm(CardAdviser):
    """Protection land: no damage to us, but our creatures cannot attack (and cumulative upkeep in life)."""

    id = "glacial_chasm"
    category = "protection"

    def cast(self, s, choice):
        b = s.best_line()
        must_attack = (b is not None and any("attack" in st for st in b.line.steps)) \
            or sum(1 for p in s.view.me.battlefield if p.is_creature) >= 3
        if must_attack:
            return [self.advise(choice, -30.0, "we need to attack: Chasm stops our creatures", timing="hold",
                                avoid=["creatures cannot attack"])]
        if s.life <= 8 and not s.early:
            return [self.advise(choice, 5.0, "fog lock while we recover (pay 2 life per age counter)",
                                timing="main_phase")]
        return [self.advise(choice, -15.0, "sacrifices a land and drains life: only for a fog lock when low",
                            timing="hold")]


# ---- protection reservations -------------------------------------------------------------------------------------

_RANK = {"Silence": 0, "Force of Will": 1, "Force of Negation": 2, "Fierce Guardianship": 2, "Grand Abolisher": 3,
         "Hexing Squelcher": 4, "Deflecting Swat": 4, "Misdirection": 5, "Swan Song": 5,
         "An Offer You Can't Refuse": 5, "Mana Drain": 6, "Mindbreak Trap": 6, "Ranger-Captain of Eos": 6}


def protection_reservations(s: "StapleState", card: str) -> list[Reservation]:
    """Soft-hold a protection card for our imminent win while a live line exists; released when the line dies
    (the book's validate calls ``check`` every decision). At most the two best protection cards are held."""
    b = s.best_line()
    if b is None or getattr(b, "stage", "") not in LIVE_STAGES or not s.in_hand(card) or card not in _RANK:
        return []
    mine = _RANK[card]
    better = sum(1 for n in s.hand_names if n != card and n in _RANK and _RANK[n] < mine)
    if better >= 2:
        return []

    def still_live(st: "StapleState") -> bool:
        bb = st.best_line()
        return bb is not None and getattr(bb, "stage", "") in LIVE_STAGES and st.in_hand(card)
    return [Reservation(id=f"protection:{card}:{b.line.id}", kind="protection", what=[card], hard=False,
                        reason=f"{card} is held to protect {b.line.id}", owner=card, combo=b.line.id,
                        created_turn=s.turn, prerequisite="a live line exists (planner)", check=still_live)]


class _Reserving(Counterspell):
    def reserve(self, s):
        return protection_reservations(s, self.card)


# ---- registration ------------------------------------------------------------------------------------------------

def register(reg: Registry) -> None:
    reg.add(_Reserving("Force of Will", pitch=1, scope="any", mulligan=1.2), kind="bespoke",
            summary="Free counter: stop wins/engines, counter-war protection; pitch the most expendable blue card")
    reg.add(_Reserving("Force of Negation", pitch=1, pitch_off_turn=True, scope="noncreature", mulligan=1.0,
                       bar=0.3), kind="parameterised",
            summary="Noncreature counter; free only on opponents' turns; pitch never a live piece")
    reg.add(_Reserving("Fierce Guardianship", free_commander=True, scope="noncreature", mulligan=1.0),
            kind="parameterised",
            summary="Free noncreature counter while a commander is out; hold for the win attempt")
    reg.add(PactOfNegation("Pact of Negation", scope="any"), kind="bespoke",
            summary="Free counter only if payable next upkeep or on our winning turn; upkeep payment prompt")
    reg.add(ManaDrain("Mana Drain", scope="any", mulligan=0.8), kind="bespoke",
            summary="Hard counter that refunds mana: prefer opponents' expensive spells when we can use the mana")
    reg.add(_Reserving("Swan Song", scope="ench_inst_sorc", gift=1.0, bar=0.5), kind="parameterised",
            summary="One-mana counter for enchantment/instant/sorcery; the Bird is a cost")
    reg.add(Flusterstorm("Flusterstorm", scope="instant_sorcery"), kind="bespoke",
            summary="Soft counter: only when the controller cannot pay the storm-scaled tax")
    reg.add(MentalMisstep("Mental Misstep", scope="mv1", mulligan=0.2), kind="bespoke",
            summary="Free counter for MV1 that matters (tutors, engines, early accelerants); keeps life above 10")
    reg.add(_Reserving("An Offer You Can't Refuse", scope="noncreature", gift=2.0, bar=1.0), kind="parameterised",
            summary="Cheap noncreature counter for a real threat; the two Treasures are weighed")
    reg.add(MindbreakTrap("Mindbreak Trap", scope="any", mulligan=0.3), kind="bespoke",
            summary="Free vs three-spell turns; exiles the whole opposing stack")
    reg.add(Commandeer("Commandeer", pitch=2, scope="noncreature", bar=1.0, mulligan=0.2), kind="bespoke",
            summary="Pitch two blue cards or seven mana to steal a game-deciding noncreature spell")
    reg.add(Blast("Pyroblast", scope="blue"), kind="bespoke",
            summary="Counter a blue spell or destroy a blue permanent (mode chosen by the stack)")
    reg.add(Blast("Red Elemental Blast", scope="blue"), kind="bespoke",
            summary="Counter a blue spell or destroy a blue permanent (mode chosen by the stack)")
    reg.add(Redirect("Misdirection", pitch=1, spells_only=True), kind="bespoke",
            summary="Redirect a single-target removal/counter aimed at our key piece; exile an expendable blue card")
    reg.add(Redirect("Deflecting Swat", free_commander=True), kind="bespoke",
            summary="Free redirect with a commander out: removal or counter aimed at our key piece")
    reg.add(Silence("Silence"), kind="bespoke",
            summary="Protected window before our win attempt, or break an opposing spell-based combo turn")
    reg.add(GrandAbolisher("Grand Abolisher"), kind="bespoke",
            summary="Deploy before our win turn; an opposing one means a protected win window")
    reg.add(RangerCaptain("Ranger-Captain of Eos"), kind="bespoke",
            summary="Tutor a one-drop; sacrifice during our win attempt to silence noncreature spells")
    reg.add(TeferisProtection("Teferi's Protection"), kind="bespoke",
            summary="Answer a wipe, a lethal attack or a life-based win; never a value play")
    reg.add(HexingSquelcher("Hexing Squelcher"), kind="bespoke",
            summary="Our spells cannot be countered: a win enabler against open mana")
    reg.add(GlacialChasm("Glacial Chasm"), kind="bespoke",
            summary="Protection/fog land; avoid when we must attack")
