"""Card-advantage advisers: recurring and immediate draw, life-for-cards engines, tutors.

Owner: Agent C (RhysticStudy is the lead's reference adviser, deepened here).

Strategy in brief
* Recurring draw engines (Rhystic Study, Mystic Remora, Esper Sentinel): deploy before opponents start casting;
  accept the free draws; pay (or not) an opposing engine's tax by what the mana would otherwise do; pay a Remora's
  cumulative upkeep only while expected draws beat the mana's best alternative use.
* Life as a resource (Necropotence, Ad Nauseam, Bolas's Citadel, The One Ring, Griselbrand): a life budget from the
  life total, opposing visible damage and the deck's own mana-value distribution; never suicidal; stop when the
  resources found are enough (a win assembled) or the next reveal could kill us.
* Tutors: choose the card by purpose, in this order: an immediately winning card, a missing combination piece,
  protection when a win is close and opponents can interact, necessary mana, disruption against a visible imminent
  opposing combination, a card-advantage engine; never blindly the highest mana value. Where CCA-001's
  ``cedh_target`` already owns the choice (the tutor can find the current plan's missing piece) we defer.

Local helpers that belong in common.py (reported to the lead): ``cca_owns_tutor_target``, ``phase_of``,
``top_known`` / ``note_top_known``, ``life_budget``, ``tutor_candidates``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..combos import COMBOS, possible_in_deck
from ..framework import Advice, CardAdviser, Registry, Threat
from .common import deck_combos, line_pieces_wanted, name_of, note_top_known, top_known

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState


# ======================================================================================================================
# small shared helpers
# ======================================================================================================================

def _braces(text: str) -> str:
    return "".join(re.findall(r"\{[^}]+\}", text or ""))


def _total(cost: str) -> int:
    from ...competitive.mana import parse_cost
    try:
        return int(parse_cost(cost or "").total)
    except Exception:  # noqa: BLE001
        return 0


def phase_of(s: "StapleState") -> str:
    """my_upkeep | my_main | my_end | my_other | opp_end | opp_other (from the engine's step name)."""
    step = (s.view.step or "").upper()
    ending = "END_TURN" in step or step in ("END", "END_STEP") or "CLEANUP" in step
    if s.my_turn:
        if "UPKEEP" in step:
            return "my_upkeep"
        if "MAIN" in step:
            return "my_main"
        return "my_end" if ending else "my_other"
    return "opp_end" if ending else "opp_other"


def _hand_spell_costs(s: "StapleState", exclude: str = "") -> list[int]:
    out = []
    for h in s.view.hand:
        if h.is_land or h.name == exclude:
            continue
        cost = s.cost_of(h.name)
        c = _total(cost)
        if c and s.can_pay(cost):
            out.append(c)
    return out


def _best_spend(costs: list[int], total: int) -> int:
    sums = {0}
    for c in costs[:10]:
        sums |= {x + c for x in sums if x + c <= total}
    return max(sums)


def _spare_mana_use(s: "StapleState", pay: int, exclude: str = "") -> int:
    """Mana of useful hand spending lost if we pay ``pay`` mana now."""
    costs = _hand_spell_costs(s, exclude)
    return _best_spend(costs, s.mana_total) - _best_spend(costs, max(0, s.mana_total - pay))


def bowmasters_visible(s: "StapleState") -> bool:
    return any(p.name == "Orcish Bowmasters" for o in s.view.opponents if o.alive for p in o.battlefield)


def visible_power(s: "StapleState") -> int:
    return sum(max(0, int(p.power or 0)) for o in s.view.opponents if o.alive for p in o.battlefield
               if p.is_creature)


def life_budget(s: "StapleState", base: float) -> float:
    """Life floor we refuse to pay below: the configured base, raised by opposing visible damage and Bowmasters."""
    floor = max(base, min(25.0, visible_power(s) + 3.0))
    if bowmasters_visible(s):
        floor += 3.0
    return floor


def _types(s: "StapleState", n: str) -> set[str]:
    return s.types_of(n)


def _creature(s: "StapleState", n: str) -> bool:
    return "Creature" in _types(s, n)


def _green(s: "StapleState", n: str) -> bool:
    return "G" in ((s.ctx.catalogue.get(n) or {}).get("color_identity") or [])


def library_mv(s: "StapleState") -> list[int]:
    return [0 if "Land" in _types(s, n) else s.mv_of(n) for n in s.library_assumed]


def avg_library_mv(s: "StapleState") -> float:
    mvs = library_mv(s)
    return sum(mvs) / len(mvs) if mvs else 2.0


def blue_devotion(s: "StapleState") -> int:
    n = 0
    for p in s.view.me.battlefield:
        cost = (p.card or {}).get("mana_cost") or (s.ctx.catalogue.get(p.name) or {}).get("mana_cost") or ""
        n += cost.count("{U}")
    return n


def oracle_wins_with(s: "StapleState") -> bool:
    """Thassa's Oracle cast now would win: library cards <= devotion (Oracle's own {U}{U} counts)."""
    return s.library_size - 1 <= blue_devotion(s) + 2


DRAW_SPELLS = {"Brainstorm", "Ponder", "Preordain", "Gitaxian Probe", "Night's Whisper", "Sign in Blood", "Opt",
               "Consider"}


def draw_spell_in_hand(s: "StapleState", exclude: str = "") -> bool:
    return any(h.name in DRAW_SPELLS and h.name != exclude and s.can_pay(s.cost_of(h.name) or "{0}")
               for h in s.view.hand)


REANIMATE = {"Animate Dead", "Reanimate", "Necromancy", "Exhume", "Dance of the Dead", "Victimize",
             "Unburial Rites", "Shallow Grave", "Dread Return", "Zombify"}
REANIMATION_TARGETS = {"Griselbrand": 10.0, "Archon of Cruelty": 9.0, "Atraxa, Grand Unifier": 8.5,
                       "Sheoldred, Whispering One": 8.0, "Sheoldred, the Apocalypse": 7.0,
                       "Iona, Shield of Emeria": 7.5, "Emrakul, the Aeons Torn": 7.5,
                       "Elesh Norn, Grand Cenobite": 8.0, "Terror of the Peaks": 6.5, "Craterhoof Behemoth": 7.0}
GREEN_BOMBS = {"Sylvan Primordial": 10.0, "Craterhoof Behemoth": 9.5, "Terastodon": 8.5, "Woodfall Primus": 8.5,
               "Hornet Queen": 8.0, "Avenger of Zendikar": 8.0, "Primeval Titan": 7.0, "Worldspine Wurm": 6.5,
               "Progenitus": 6.0}
LAND_KEEP = {"Gaea's Cradle": 10.0, "Ancient Tomb": 6.0, "Cabal Coffers": 5.0, "Nykthos, Shrine to Nyx": 4.0,
             "Boseiju, Who Endures": 3.0, "Maze of Ith": 3.0}


# ---- top-of-library knowledge (for fetch-timing advisers: never shuffle away a tutored top card) -------------------

# ---- CCA ownership of the tutor target ---------------------------------------------------------------------------------

def _cca_owns_tutor_target(s: "StapleState", tutor: str) -> bool:
    """CCA-001's cedh_target keeps the choice when this tutor can find the current plan's missing piece (tied to
    lines.toml); otherwise (no reachable plan piece, or an agent without CCA state) our staple priorities apply."""
    if s.cedh is None:
        return False
    best = s.best_line()
    if best is None:
        return False
    from ...competitive.plans import tutor_can_find
    cat = s.ctx.catalogue
    return any(tutor_can_find(tutor, p, cat) for p in (best.in_library or []))


cca_owns_tutor_target = _cca_owns_tutor_target


# ---- card classification and candidate valuation ---------------------------------------------------------------------

def _class_of(s: "StapleState", nm: str) -> str:
    from ...competitive.roles import role_of
    role = role_of(nm, s.ctx.catalogue)
    a = role.adviser
    reg = s.registry.registration(nm) if hasattr(s.registry, "registration") else None
    cat = reg.category if reg else ""
    types = _types(s, nm)
    if a in ("counterspell", "silence", "protection_spell") or role.get("protects") \
            or any(k in cat for k in ("counter", "protect", "free_interaction")):
        return "protection"
    if "Land" in types or a in ("fast_mana", "mana_rock", "mana_dork", "basalt_monolith", "kinnan") or "mana" in cat:
        return "mana"
    if a == "removal" or any(k in cat for k in ("removal", "wipe")):
        return "removal"
    if a in ("draw_engine", "necropotence", "ad_nauseam", "commander_engine") or "card_advantage" in cat \
            or "life_" in cat:
        return "engine"
    if a in ("tutor", "finale") or "tutor" in cat:
        return "tutor"
    return "other"


@dataclass
class Cand:
    name: str
    score: float
    cat: str          # win | piece | protection | mana | disruption | engine | tutor | other
    why: str
    win: bool = False


def win_close(s: "StapleState") -> bool:
    st = s.cedh
    return st is not None and any(ls.stage in ("ready", "tutor", "risky") for ls in st.statuses)


def opp_can_interact(s: "StapleState") -> bool:
    return any(o.alive and o.hand_size > 0 for o in s.view.opponents) and s.opp_open_mana() >= 1


def wanted_pieces(s: "StapleState") -> dict[str, int]:
    """Cards a live CCA line still lacks (rank 0 = the best line) plus single missing pieces of deck combinations."""
    out: dict[str, int] = {}
    st = s.cedh
    if st is not None:
        # a win line with every piece in place (only mana short) makes other lines' pieces spares: they rank last
        # (7.5), below a land when none is in hand and fast mana. Gate run bf-v6 (BlueFarm g07-c344, round 4) held
        # Oracle and Consultation on two lands with no land in hand and spent Imperial Seal on Tainted Pact
        complete = any(ls.line.outcome == "win" and ls.line.executable and not ls.missing
                       and ls.stage not in ("dormant", "blocked") for ls in st.statuses)
        for rank, ls in enumerate(sorted(st.statuses, key=lambda x: -x.score())):
            if ls.stage in ("dormant", "blocked"):
                continue
            for p in ls.missing:
                out.setdefault(p, rank + (8 if complete else 0))
    have = set(s.hand_names) | {p.name for p in s.view.me.battlefield}
    for n in sorted(have):
        for c in deck_combos(s, n):
            miss = [p for p in c.pieces if p not in have]
            if len(miss) == 1 and miss[0] in s.library_assumed and c.outcome in ("win", "infinite_mana", "engine"):
                out.setdefault(miss[0], 6)
    return out


def immediate_win(s: "StapleState", nm: str, tutor_cost: int) -> str:
    """Why fetching ``nm`` wins this turn (empty when it does not)."""
    spare = s.mana_total - tutor_cost
    if nm == "Thassa's Oracle" and oracle_wins_with(s) and spare >= 2:
        return "Oracle wins now: library no larger than devotion"
    st = s.cedh
    if st is not None:
        for ls in st.statuses:
            if ls.line.outcome == "win" and ls.line.executable and ls.missing == [nm] and not ls.blocked_by \
                    and ls.stage not in ("dormant", "blocked") and spare >= _total(ls.mana_needed):
                return f"completes {ls.line.id} with mana to execute"
    have = set(s.hand_names) | {p.name for p in s.view.me.battlefield}
    for c in possible_in_deck(nm, set(s.deck_cards) | have):
        if c.outcome == "win" and all(p == nm or p in have for p in c.pieces):
            cost = sum(_total(s.cost_of(p)) for p in c.pieces if p in s.hand_names) + _total(s.cost_of(nm)) \
                + _total(c.mana)
            if cost <= spare:
                return f"completes {c.id}"
    return ""


def _net_mana(s: "StapleState", nm: str) -> int:
    """Mana a reusable nonland source adds per activation minus its mana value (Sol Ring +1, Mana Vault +2, Grim
    Monolith +1, Arcane Signet -1); one-shot sources (sacrifice) count 0."""
    entry = s.ctx.catalogue.get(nm) if hasattr(s.ctx.catalogue, "get") else None
    rules = " ".join(str(r) for r in ((entry or {}).get("rules") or [])).lower() if isinstance(entry, dict) else ""
    m = re.search(r"add ((?:\{[^}]+\})+)", rules)
    made = len(re.findall(r"\{[^}]+\}", m.group(1))) if m else (1 if "add one mana" in rules else 0)
    if "sacrifice" in rules:
        return 0
    return made - int(s.mv_of(nm) or 0)


def evaluate(s: "StapleState", nm: str, *, tutor_cost: int = 0, next_turn: bool = False) -> Cand:
    """Value of finding ``nm`` (0-12), by purpose. ``next_turn``: the card is only usable after our next draw."""
    why_win = immediate_win(s, nm, tutor_cost)
    if why_win:
        return Cand(nm, 11.5 if next_turn else 12.0, "win", why_win, win=not next_turn)
    wanted = wanted_pieces(s)
    if nm in wanted:
        return Cand(nm, max(7.5, 10.5 - 0.4 * wanted[nm]), "piece", "missing combination piece")
    klass = _class_of(s, nm)
    if klass == "protection":
        if win_close(s) and opp_can_interact(s):
            return Cand(nm, 10.0, "protection", "win is close and opponents can interact")
        if win_close(s):
            return Cand(nm, 6.0, "protection", "win is close")
        return Cand(nm, 3.0, "protection", "protection for a later win attempt")
    if klass == "mana":
        if "Land" in _types(s, nm):
            lands_in_hand = sum(1 for h in s.view.hand if h.is_land)
            lands_bf = sum(1 for p in s.view.me.battlefield if p.is_land)
            if lands_in_hand == 0 and lands_bf < 5 and s.turn >= 2:
                return Cand(nm, 9.0, "mana", "no land in hand and short of mana")
            return Cand(nm, 2.0, "mana", "a land")
        short = s.mana_total < s.p("scs_mana_goal", 5) and s.my_turn_number <= 6
        # a premium tutor for a plain rock is a poor trade (round 1 g02: turn-one Imperial Seal for Arcane Signet):
        # value nonland mana by the acceleration it gives (mana produced minus its own cost)
        net = _net_mana(s, nm)
        if short and net >= 1:
            return Cand(nm, 8.0, "mana", f"fast mana (+{net} net)")
        if short:
            return Cand(nm, 4.0, "mana", "necessary mana (a plain rock)")
        return Cand(nm, 3.0, "mana", "more mana")
    imminent = [t for t in s.threats if t.level in ("imminent", "remove_now")]
    if klass == "removal" and imminent:
        top = imminent[0]
        return Cand(nm, (11.0 if top.level == "remove_now" else 10.0) + min(1.0, top.danger / 10.0), "disruption",
                    f"answer for {top.card}")
    if klass == "removal":
        return Cand(nm, 2.5, "disruption", "answer for later")
    if klass == "engine":
        return Cand(nm, 6.5 if s.early else 3.5, "engine", "card-advantage engine")
    if klass == "tutor":
        return Cand(nm, 2.5, "tutor", "another tutor")
    return Cand(nm, 1.0, "other", "no stated purpose")


def tutor_candidates(s: "StapleState", pred: Any) -> list[str]:
    return sorted(n for n in s.library_assumed if pred(n))


# ======================================================================================================================
# recurring draw engines: Rhystic Study, Mystic Remora, Esper Sentinel
# ======================================================================================================================

class TaxDrawEngine(CardAdviser):
    """Rhystic Study / Mystic Remora / Esper Sentinel: an opponent's spell draws us a card unless they pay.

    params: tax (mana to pay), cumulative (Remora upkeep), early_only (Remora), noncreature, danger, mulligan."""

    id = "tax_draw_engine"
    category = "recurring_card_advantage"

    # ---- casting ---------------------------------------------------------------------------------------------
    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        opp_casters = sum(1 for o in s.view.opponents if o.alive and o.hand_size > 0)
        score = (s.p("scs_draw_engine_early", 7.0) if s.early else s.p("scs_draw_engine_late", 3.0))
        score += 0.5 * opp_casters - 1.0
        if self.p("early_only"):
            n = s.my_turn_number
            if n > int(s.p("scs_remora_last_turn", 4)):
                return [self.advise(choice, 0.8, "Remora: its upkeep grows every turn, little left to gain this late",
                                    features={"turn": n}, retain=["cumulative upkeep makes it a late-game liability"],
                                    timing="hold")]
            score += 1.0 if n <= 2 else 0.0
        ready = s.line_ready()
        if ready is not None and ready.stage == "ready" and s.mana_total - _total(s.cost_of(self.card)) < _total(
                ready.mana_needed):
            return [self.advise(choice, -6.0, f"{ready.line.id} is ready and needs this mana: win first",
                                avoid=["mana needed for the ready line"], timing="hold")]
        if opp_casters == 0:
            score -= 2.0
        return [self.advise(choice, score, f"recurring card advantage from {opp_casters} opponents; deploy early",
                            features={"opponents_with_cards": opp_casters, "early": s.early}, timing="main_phase")]

    # ---- decisions: our trigger, their tax, our upkeep -----------------------------------------------------------
    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        low = message.lower()
        theirs = self._theirs(s)
        if "pay" in low and theirs:
            return self._tax_payment(s, message)
        if "pay" in low and s.controls(self.card) and self.p("cumulative"):
            return self._upkeep(s, message)
        if "draw" in low:
            if bowmasters_visible(s) and s.life <= s.p("scs_bowmasters_life_floor", 8):
                return [self.advise({"choice": "no"}, 3.0, "decline: Orcish Bowmasters pings us at low life")]
            return [self.advise({"choice": "yes"}, 4.0, "accept the free card", timing="now")]
        return []

    def _theirs(self, s: "StapleState") -> bool:
        for it in s.view.stack or []:
            if str(it.get("name") or "") == self.card:
                return (it.get("controller") or it.get("owner")) != s.me
        return not s.controls(self.card) and bool(s.opp_controls(self.card))

    def _controller(self, s: "StapleState") -> Any:
        for it in s.view.stack or []:
            if str(it.get("name") or "") == self.card and (it.get("controller") or it.get("owner")) != s.me:
                nm = it.get("controller") or it.get("owner")
                return next((o for o in s.view.opponents if o.name == nm), None)
        names = s.opp_controls(self.card)
        return next((o for o in s.view.opponents if names and o.name == names[0]), None)

    def _tax_payment(self, s: "StapleState", message: str) -> list[Advice]:
        """An opposing engine asks us to pay: pay when the mana is otherwise unused or their card matters."""
        n = max(1, _total(_braces(message)) or int(self.p("tax", 1)))
        if s.mana_total < n:
            return [self.advise({"choice": "no"}, 5.0, f"cannot pay {n}")]
        ready = s.line_ready()
        need = _total(ready.mana_needed) if ready is not None and ready.stage in ("ready", "risky") else 0
        if need and s.mana_total - n < need:
            return [self.advise({"choice": "no"}, 9.0, "the mana is needed for our line this turn",
                                features={"need": need, "available": s.mana_total}, avoid=["tax payment"])]
        ctrl = self._controller(s)
        threats = [t for t in s.threats if ctrl is not None and t.controller == ctrl.name
                   and t.level in ("imminent", "remove_now")]
        matters = bool(threats) or (ctrl is not None and ctrl.hand_size <= 2)
        lost = _spare_mana_use(s, n)
        feats = {"cost": n, "lost_spending": lost, "their_card_matters": matters}
        if lost == 0:
            return [self.advise({"choice": "yes"}, 6.0 + (2.0 if matters else 0.0),
                                "pay: the mana is unused this turn" + ("; their card would matter" if matters else ""),
                                features=feats)]
        if matters and lost <= 1 and n <= 1:
            return [self.advise({"choice": "yes"}, 5.0, "pay: their extra card matters and it costs little",
                                features=feats)]
        return [self.advise({"choice": "no"}, 6.0, f"decline: the mana has a better use ({lost} mana of spells)",
                            features=feats, avoid=["tax payment"])]

    def _upkeep(self, s: "StapleState", message: str) -> list[Advice]:
        """Cumulative upkeep: pay while expected draws exceed the mana's best use; stop on a key use or age."""
        n = max(1, _total(_braces(message)))
        total = s.mana_total
        if total < n:
            return [self.advise({"choice": "no"}, 8.0, "cannot afford the upkeep")]
        rate = s.p("scs_remora_spell_rate", 0.7)
        draws = 0.0
        for o in s.view.opponents:
            if o.alive and o.hand_size > 0:
                pay_back = 0.3 if s.opp_open_mana() >= 4 else 0.1
                draws += rate * min(1.0, o.hand_size / 3.0) * (1.0 - pay_back)
        value = draws * s.p("scs_card_value_mana", 2.5)
        ready = s.line_ready()
        need = _total(ready.mana_needed) if ready is not None and ready.stage in ("ready", "risky", "tutor") else 0
        if need and total - n < need:
            return [self.advise({"choice": "no"}, 12.0, "stop paying: the mana wins or advances a ready line now",
                                features={"need": need}, avoid=["cumulative upkeep"])]
        lost = _spare_mana_use(s, n)
        cost = lost * 1.0 + max(0, n - lost) * s.p("scs_idle_mana_value", 0.3)
        cap = int(s.p("scs_remora_max_upkeep", 4))
        feats = {"upkeep": n, "expected_draws": round(draws, 2), "value": round(value, 2), "cost": round(cost, 2),
                 "lost_spending": lost}
        if n > cap:
            return [self.advise({"choice": "no"}, 9.0, f"stop paying: upkeep {n} passed the cap {cap}", features=feats)]
        if value > cost:
            return [self.advise({"choice": "yes"}, 7.0, f"pay {n}: expected draws are worth more than the mana",
                                features=feats)]
        return [self.advise({"choice": "no"}, 8.0, f"stop paying {n}: the mana has a more valuable use", features=feats,
                            avoid=["cumulative upkeep"])]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 1.5))

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        casting = s.opp_hand_cards()
        lvl = "useful" if casting >= 6 else "powerful"
        restricts = ("cast", "noncreature") if self.p("noncreature") else ("cast",)
        return Threat(self.card, controller, lvl, float(self.p("danger", 5.0)),
                      "draws its controller a card per untaxed spell", restricts=restricts)


class FaerieMastermind(CardAdviser):
    """Flash 2-drop: draws when opponents draw their second card each turn; its own activation feeds opponents."""

    id = "faerie_mastermind"
    category = "recurring_card_advantage"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        ph = phase_of(s)
        top = (s.view.stack or [])[-1] if s.view.stack else None
        reply = bool(top) and (top.get("controller") or top.get("owner")) != s.me and \
            _class_of(s, str(top.get("name") or "")) == "tutor"
        if ph == "opp_end":
            return [self.advise(choice, 7.0, "flash in at their end step: no sorcery-speed answer, ready to draw",
                                timing="end_of_turn", features={"phase": ph})]
        if reply:
            return [self.advise(choice, 6.0, "flash in response to their search: it draws on their second draw",
                                timing="in_response", features={"phase": ph})]
        if ph == "my_main":
            return [self.advise(choice, 1.2 if s.early else 0.4,
                                "castable now but flash: wait for their end step unless mana is idle",
                                retain=["cast at an opponent's end step"], timing="hold", features={"phase": ph})]
        return [self.advise(choice, 1.5, "flash body: prefer the end of an opposing turn", timing="end_of_turn")]

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "draw" in texts:
            if sum(1 for o in s.view.opponents if o.alive) >= 2:
                return [self.advise(choice, -6.0, "its activation draws for every opponent too: do not feed the table",
                                    avoid=["draw for each player"], timing="never")]
            return [self.advise(choice, 0.5, "only one opponent: a symmetrical draw is marginal")]
        return []

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.4

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone == "opp_battlefield":
            return Threat(self.card, controller, "powerful", 4.0, "draws when we draw a second card in a turn",
                          restricts=("extra_draw", "search"))
        return None


# ======================================================================================================================
# life as a resource: Necropotence, Ad Nauseam, Bolas's Citadel, The One Ring, Griselbrand
# ======================================================================================================================

def _necro_pending(s: "StapleState") -> int:
    """Cards exiled by Necropotence this turn that arrive at our end step (face-down exile, or library delta)."""
    mine = 0
    for pl in (s.ctx.req.observation or {}).get("board") or []:
        if isinstance(pl, dict) and pl.get("name") == s.me:
            for c in pl.get("exile") or []:
                if isinstance(c, dict) and (c.get("face_down") or str(c.get("name") or "").lower() in
                                            ("", "face-down card", "face down card", "unknown card")):
                    mine += 1
    mem = s.ctx.memory.__dict__.setdefault("scs_necro", {})
    delta = 0
    if "MAIN" in (s.view.step or "").upper():
        if mem.get("turn") != s.turn:
            mem.clear()
            mem.update({"turn": s.turn, "lib": s.library_size})
        delta = max(0, mem.get("lib", s.library_size) - s.library_size)
    return min(12, max(mine, delta))


class LifeForCards(CardAdviser):
    """Necropotence: pay 1 life: exile the top card face down; at OUR next end step it goes to hand.

    Parameters: scs_necro_life_floor, scs_life_per_card, scs_desired_hand_size."""

    id = "life_for_cards"
    category = "life_card_advantage"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        floor = life_budget(s, s.p("scs_necro_life_floor", 10.0))
        if s.life <= floor + 3:
            return [self.advise(choice, -4.0, f"life {s.life} too low to run a life-for-cards engine (floor {floor:g})",
                                retain=["not suicidal"], timing="hold")]
        score = 9.0 if s.early else 7.0
        if bowmasters_visible(s):
            score -= 1.0
        return [self.advise(choice, score, "premier engine: pay life for cards at our end step; cast early with life to spare",
                            features={"life": s.life, "floor": floor}, timing="main_phase")]

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "exile the top card" not in texts and "pay 1 life" not in texts:
            return []
        lpc = float(s.p("scs_life_per_card", 1.0))
        floor = life_budget(s, s.p("scs_necro_life_floor", 10.0))
        if s.life - lpc < floor:
            return [self.advise(choice, -30.0, f"never suicidal: life {s.life} would fall below {floor:g}",
                                band="reservation", features={"life": s.life, "floor": floor},
                                avoid=["life floor"], timing="never")]
        ph = phase_of(s)
        if ph != "my_main":
            return [self.advise(choice, -7.0, "the cards arrive at OUR next end step: pay only in our own main phase",
                                avoid=["no card arrives before our next end step"], timing="hold",
                                features={"phase": ph})]
        hand_now = len(s.view.hand)
        spent, casts = 0, 0
        for c in sorted(_hand_spell_costs(s)):
            if spent + c <= s.mana_total:
                spent += c
                casts += 1
        has_land = any(h.is_land for h in s.view.hand)
        land_drop = 1 if has_land and s.view.land_drops_used == 0 else 0
        hand_after = max(0, hand_now - casts - land_drop)
        pending = _necro_pending(s)
        desired = min(7, int(s.p("scs_desired_hand_size", 7)))
        room = max(0, desired - hand_after - pending)
        m_next = s.mana_total + (1 if has_land else 0)
        digging = bool(wanted_pieces(s))
        usable = max(2, (m_next + 1) // 2 + 1) + (3 if digging else 0)
        room = min(room, max(0, usable - hand_after - pending))
        feats = {"life": s.life, "floor": floor, "hand_after_plays": hand_after, "pending": pending,
                 "desired": desired, "room": room, "usable_next_turn": usable}
        if room <= 0:
            return [self.advise(choice, -7.0, "enough cards: the hand (with those arriving at the end step) is full or "
                                "unusable next turn", features=feats, avoid=["no use for more cards"], timing="hold")]
        return [self.advise(choice, 6.5 + min(2.0, 0.5 * room) + (1.0 if hand_after == 0 else 0.0),
                            f"pay {lpc:g} life: {room} more card(s) wanted, they arrive at the end step", features=feats,
                            timing="main_phase")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 1.5))

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone == "opp_battlefield":
            return Threat(self.card, controller, "powerful", 6.5, "life-for-cards engine")
        return None


class AdNauseam(CardAdviser):
    """Ad Nauseam: reveal and take cards, losing life equal to their mana value, as often as we like.

    Parameters: scs_ad_nauseam_life_floor, scs_ad_nauseam_kill_risk, scs_ad_nauseam_cast_life."""

    id = "ad_nauseam"
    category = "life_card_advantage"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        ready = s.line_ready()
        if ready is not None and ready.stage == "ready":
            return [self.advise(choice, -8.0, f"{ready.line.id} is ready: execute it instead of digging",
                                avoid=["a ready win"], timing="hold")]
        need = s.p("scs_ad_nauseam_cast_life", 25.0)
        floor = life_budget(s, s.p("scs_ad_nauseam_life_floor", 8.0))
        if s.life < need:
            return [self.advise(choice, -8.0, f"life {s.life} below {need:g}: too little life to draw the deck",
                                retain=["wait for more life"], features={"life": s.life}, timing="hold")]
        spare = s.mana_total - _total(s.cost_of(self.card))
        protect = win_close(s) or any(_class_of(s, h.name) == "protection" for h in s.view.hand)
        avg = avg_library_mv(s)
        score = 6.0 + (2.0 if protect else 0.0)
        if spare < 2:
            score -= 3.0
        if opp_can_interact(s) and not protect:
            score -= 3.0
        budget = int((s.life - floor) / max(0.5, avg))
        return [self.advise(choice, score, f"dig with {s.life} life (about {budget} cards at average MV {avg:.1f})",
                            features={"life": s.life, "avg_mv": round(avg, 2), "budget": budget, "spare_mana": spare,
                                      "protected": protect}, timing="main_phase",
                            retain=[] if protect else ["better with protection in hand"])]

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        low = message.lower()
        if "reveal" not in low and "lose life" not in low:
            return []
        floor = life_budget(s, s.p("scs_ad_nauseam_life_floor", 8.0))
        risk_cap = s.p("scs_ad_nauseam_kill_risk", 0.0)
        mvs = library_mv(s)
        n = len(mvs)
        life = s.life
        kill = (sum(1 for m in mvs if m >= life) / n) if n else 0.0
        low_life = sum(1 for m in mvs if life - m < floor) / n if n else 0.0
        avg = sum(mvs) / n if n else 2.0
        feats = {"life": life, "avg_mv": round(avg, 2), "kill_risk": round(kill, 3),
                 "below_floor_risk": round(low_life, 3), "library": s.library_size, "floor": floor}

        def stop(why: str, score: float = 26.0) -> list[Advice]:
            return [self.advise({"choice": "no"}, score, "stop: " + why, band="reservation", features=feats,
                                avoid=["further reveals"])]

        ready = s.line_ready()
        if ready is not None and ready.stage == "ready":
            return stop(f"{ready.line.id} is assembled (win in hand)", 30.0)
        have = set(s.hand_names) | {p.name for p in s.view.me.battlefield}
        for c in COMBOS:
            if c.outcome == "win" and all(p in have for p in c.pieces):
                return stop(f"{c.id} is in hand", 30.0)
        if "Thassa's Oracle" in have and oracle_wins_with(s):
            return stop("Thassa's Oracle wins with this library size", 30.0)
        if life <= floor:
            return stop(f"life {life} is at the floor {floor:g}")
        if kill > risk_cap:
            return stop(f"the next card could kill us ({kill:.0%} of the library costs {life} or more)")
        if s.library_size <= 2 and "Thassa's Oracle" not in have:
            return stop("the library is nearly empty")
        if len(s.view.hand) >= int(s.p("scs_ad_nauseam_hand_cap", 14)):
            return stop("enough resources: the hand is full")
        return [self.advise({"choice": "yes"}, 8.0,
                            f"continue: life {life}, average MV {avg:.1f}, still digging for the win", features=feats)]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.3

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone == "opp_stack":
            return Threat(self.card, controller, "imminent", 7.0, "Ad Nauseam on the stack: a draw-the-deck turn")
        return None


class BolasCitadel(CardAdviser):
    """Play cards from the top of the library paying life: life is the resource; the sacrifice ability finishes."""

    id = "bolas_citadel"
    category = "life_card_advantage"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        floor = life_budget(s, s.p("scs_citadel_life_floor", 12.0))
        if s.life < floor + 8:
            return [self.advise(choice, -3.0, f"life {s.life}: not enough life to fuel Citadel", retain=["life"],
                                timing="hold")]
        return [self.advise(choice, 6.5 if s.mana_total >= 8 else 5.0,
                            "life-fuelled engine: play the top card for life; wins with ten permanents",
                            features={"life": s.life}, timing="main_phase")]

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "sacrifice" in texts and ("ten" in texts or "10" in texts):
            nonland = sum(1 for p in s.view.me.battlefield if not p.is_land)
            alive = [o for o in s.view.opponents if o.alive]
            if nonland >= 10 and alive and all(o.life <= 10 for o in alive):
                return [self.advise(choice, 30.0, "ten nonland permanents and every opponent at 10 or less: win",
                                    band="victory", timing="now")]
            return [self.advise(choice, -10.0, "sacrificing ten permanents does not win here", avoid=["sacrifice ten"])]
        return []

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        low = message.lower()
        if "life" in low and "pay" in low:
            floor = life_budget(s, s.p("scs_citadel_life_floor", 12.0))
            ok = s.life > floor + 2
            return [self.advise({"choice": "yes" if ok else "no"}, 6.0,
                                f"play from the library for life only above {floor:g} (life {s.life})")]
        return []

    @staticmethod
    def _library_play(s: "StapleState", choice: dict[str, Any]) -> bool:
        """A choice that plays the top card of our library. The bridge lists such a card as an ``activate`` choice
        (BridgePublishedQueryBuilder.java: anything playable that is not in hand or on the stack), so it is recognised
        by its id being none of ours: not in hand, on the battlefield, in the graveyard or exile."""
        zone = str(choice.get("zone") or choice.get("from_zone") or "").lower()
        if "library" in zone or "top of" in str(choice.get("description") or "").lower():
            return True
        if choice.get("action") not in ("cast", "land", "activate") or choice.get("id") is None:
            return False
        known = {str(x.id) for x in s.seen if x.id is not None}
        for pl in (s.ctx.req.observation or {}).get("board") or []:
            if isinstance(pl, dict):
                known |= {str(c.get("id")) for c in pl.get("exile") or [] if isinstance(c, dict)}
        return str(choice["id"]) not in known and name_of(choice) not in s.view.me.commanders

    def modify(self, s: "StapleState", choice: dict[str, Any], controller_is_me: bool) -> list[Advice]:
        if not controller_is_me or not self._library_play(s, choice):
            return []
        mv = s.mv_of(name_of(choice))
        floor = life_budget(s, s.p("scs_citadel_life_floor", 12.0))
        if s.life - mv < floor:
            return [self.advise(choice, -12.0, f"Citadel: paying {mv} life drops us below {floor:g}", avoid=["life floor"])]
        return [self.advise(choice, 2.0 + (1.0 if mv <= 2 else 0.0), f"Citadel: {mv} life for a free card")]

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone == "opp_battlefield":
            return Threat(self.card, controller, "powerful", 6.0, "life-fuelled card engine and finisher")
        return None


class OneRing(CardAdviser):
    """The One Ring: protection from everything until our next turn, then a burden-counter draw engine."""

    id = "one_ring"
    category = "life_card_advantage"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        danger = [t for t in s.threats if t.level in ("imminent", "remove_now")]
        if danger:
            return [self.advise(choice, 9.5, f"survive: protection from everything against {danger[0].card}",
                                timing="now", features={"threat": danger[0].card})]
        if s.life < s.p("scs_ring_cast_life", 14.0):
            return [self.advise(choice, 1.0, "low life: the burden upkeep would hurt", timing="hold")]
        return [self.advise(choice, 5.5, "late engine and a turn of protection", timing="main_phase")]

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "burden" not in texts:
            return []
        counters = 0
        for p in s.view.me.battlefield:
            if p.name == self.card:
                counters = sum(int(v) for k, v in (p.counters or {}).items() if "burden" in str(k).lower())
        floor = life_budget(s, s.p("scs_ring_life_floor", 12.0))
        feats = {"burden": counters, "life": s.life, "floor": floor}
        if s.life - (counters + 1) * 2 < floor:
            return [self.advise(choice, -8.0, f"stop: life {s.life} cannot carry {counters + 1} burden counters",
                                features=feats, avoid=["burden counters"], timing="hold")]
        if s.library_size <= counters + 3:
            return [self.advise(choice, -10.0, "library too small to draw more", features=feats)]
        if bowmasters_visible(s) and s.life <= floor + 6:
            return [self.advise(choice, -6.0, "Orcish Bowmasters punishes every extra draw", features=feats)]
        return [self.advise(choice, 5.5 - 0.4 * counters, f"draw {counters + 1} cards at {counters + 1} burden",
                            features=feats, timing="main_phase" if s.my_turn else "end_of_turn")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.4

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone == "opp_battlefield":
            return Threat(self.card, controller, "useful", 6.0, "draw engine whose controller is protected this turn")
        return None


class Griselbrand(CardAdviser):
    """Griselbrand: a reanimation / cheat target; pay 7 life: draw seven, only with life to spare."""

    id = "griselbrand"
    category = "life_card_advantage"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        return [self.advise(choice, 6.0, "a hard cast is rare; once resolved it refills the hand (life permitting)",
                            timing="main_phase")]

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "draw seven" not in texts and "pay 7 life" not in texts:
            return []
        floor = life_budget(s, s.p("scs_griselbrand_life_floor", 7.0))
        feats = {"life": s.life, "floor": floor, "library": s.library_size}
        if s.life - 7 <= floor:
            return [self.advise(choice, -30.0, f"never suicidal: life {s.life} - 7 = {s.life - 7} is at or below {floor:g}",
                                band="reservation", features=feats, avoid=["life floor"], timing="never")]
        if s.library_size <= 8:
            return [self.advise(choice, -20.0, "drawing seven would nearly deck us", features=feats)]
        if bowmasters_visible(s):
            return [self.advise(choice, -12.0, "Orcish Bowmasters: six pings and a growing army", features=feats)]
        if len(s.view.hand) >= 4:
            return [self.advise(choice, -4.0, "hand already full: seven more would be discarded", features=feats)]
        return [self.advise(choice, 8.0 if len(s.view.hand) <= 2 else 5.0,
                            f"pay 7 life for seven cards (life {s.life} -> {s.life - 7})", features=feats, timing="now")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return -0.2

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone in ("opp_battlefield", "opp_stack"):
            o = next((x for x in s.view.opponents if x.name == controller), None)
            if o is not None and o.life > 7:
                return Threat(self.card, controller, "imminent", 8.0, "can draw seven right away; lifelink body")
            return Threat(self.card, controller, "powerful", 6.0, "big lifelink body, cannot afford its draw")
        return None


# ======================================================================================================================
# tutors
# ======================================================================================================================

def _finds_ok(s: "StapleState", finds: str, nm: str) -> bool:
    e = s.ctx.catalogue.get(nm) or {}
    types = set(e.get("types") or [])
    if finds == "creature":
        return "Creature" in types
    if finds == "green_creature":
        return "Creature" in types and "G" in (e.get("color_identity") or [])
    if finds == "artifact_or_enchantment":
        return bool(types & {"Artifact", "Enchantment"})
    if finds == "instant_sorcery":
        return bool(types & {"Instant", "Sorcery"})
    if finds == "land":
        return "Land" in types
    return True


class TutorAdviser(CardAdviser):
    """Single-card tutors to hand / top of library / exile: Demonic, Vampiric, Imperial Seal, Mystical, Enlightened,
    Worldly, Gamble, Beseech the Mirror.

    params: cost, finds, dest (hand | top | exile_cast), speed (instant | sorcery), life, random_discard."""

    id = "tutor"
    category = "tutor"

    def candidates(self, s: "StapleState") -> list[Cand]:
        cost = _total(self.p("cost", s.cost_of(self.card)))
        next_turn = self.p("dest") == "top"
        pool = tutor_candidates(s, lambda n: _finds_ok(s, str(self.p("finds", "any")), n))
        return sorted((evaluate(s, n, tutor_cost=cost, next_turn=next_turn) for n in pool),
                      key=lambda c: (-c.score, c.name))

    def _timing(self, s: "StapleState", best: Cand) -> tuple[float, str, str]:
        """(multiplier, timing, note) from the tutor's speed and destination."""
        ph = phase_of(s)
        if self.p("dest") == "top":
            if self.p("speed") == "instant":
                if ph in ("opp_end", "my_upkeep"):
                    return 1.15, "end_of_turn", "instant: at the end of their turn the card is drawn next"
                if ph == "my_main":
                    if draw_spell_in_hand(s, self.card):
                        return 1.0, "now", "a cantrip in hand draws the card this turn"
                    return 0.15, "hold", "instant: wait for their end step so the draw follows at once"
                return 0.5, "hold", "instant: the end of their turn is better"
            if ph == "my_main":
                return 0.85, "main_phase", "sorcery speed: we draw it next turn and do not shuffle before then"
            return 0.0, "hold", "only castable at sorcery speed"
        if self.p("speed") == "instant" and ph == "my_main" and not best.win:
            return 0.9, "end_of_turn", "instant: end of turn is as good"
        return 1.0, "main_phase", ""

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        cands = self.candidates(s)
        life = int(self.p("life", 0))
        if life and s.life - life <= life_budget(s, s.p("scs_tutor_life_floor", 5.0)):
            return [self.advise(choice, -8.0, f"life {s.life} too low to pay {life}", avoid=["life floor"],
                                timing="hold")]
        if not cands:
            return [self.advise(choice, 3.0, "tutor: library unknown, find what the plan lacks", timing="main_phase")]
        best = cands[0]
        mult, timing, note = self._timing(s, best)
        score = best.score * mult
        feats: dict[str, Any] = {"best": best.name, "purpose": best.cat, "value": best.score, "phase": phase_of(s)}
        retain: list[str] = []
        avoid: list[str] = []
        if self.p("dest") == "top" and top_known(s):
            score -= 6.0
            avoid.append(f"{top_known(s)} is already on top")
        if self.p("random_discard"):
            risk, rnote = self._gamble_risk(s)
            feats["discard_risk"] = round(risk, 2)
            score = best.score * (1.0 - risk) - (0.0 if risk < 0.4 else 3.0)
            if risk > s.p("scs_gamble_risk", 0.4):
                avoid.append(rnote)
                score = min(score, -3.0)
        if best.score < 3.0:
            score = -3.0
            retain.append("no card in the library serves a stated purpose yet")
        elif mult <= 0.2:
            retain.append("wait for the end of their turn")
            score = min(score, -2.5)
        why = f"tutor for {best.name} ({best.cat}: {best.why})" + (f"; {note}" if note else "")
        band = "combo" if best.win and mult >= 0.85 and self.p("dest") == "hand" and not avoid else "card"
        if band == "combo":
            score = 24.0
        return [self.advise(choice, score, why, band=band, features=feats, target=best.name, timing=timing,
                            retain=retain, avoid=avoid, requires={"mana": self.p("cost", "")})]

    def _gamble_risk(self, s: "StapleState") -> tuple[float, str]:
        hand = [h for h in s.view.hand if h.name != self.card]
        wanted = line_pieces_wanted(s) | set(wanted_pieces(s))
        key_n = 1.0  # the card we find is in hand before the discard
        lands = sum(1 for h in hand if h.is_land)
        for h in hand:
            if h.name in wanted or _class_of(s, h.name) == "protection":
                key_n += 1
            elif h.is_land:
                if lands > 2:
                    lands -= 1          # a spare land is fodder
                else:
                    key_n += 0.5
            elif not s.can_pay(s.cost_of(h.name) or "{0}") and _class_of(s, h.name) == "other":
                pass                    # an uncastable filler card is fodder
            else:
                key_n += 0.5
        size = len(hand) + 1
        risk = min(1.0, key_n / max(1, size))
        return risk, f"random discard would hit a key card {risk:.0%} of the time ({key_n:g} of {size})"

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        low = message.lower()
        if "sacrifice" in low:
            return self._side_choice(s, choices)
        if _cca_owns_tutor_target(s, self.card):
            return []
        return self._pick(s, choices, low)

    def _side_choice(self, s: "StapleState", choices: list[dict[str, Any]]) -> list[Advice]:
        """Bargain sacrifice (Beseech): the most expendable permanent."""
        wanted = line_pieces_wanted(s)
        out = []
        for c in choices:
            n = name_of(c)
            perm = next((p for p in s.view.me.battlefield if str(p.id) == str(c.get("id"))), None)
            is_token = bool(perm and perm.is_token)
            score = 6.0 if is_token else 2.0
            if n in wanted:
                score = -12.0
            elif perm is not None and "mana_production" in perm.classes:
                score = 3.0 if is_token else 0.5
            out.append(self.advise(c, score, f"sacrifice {n or 'token'}: " + ("a token" if is_token else "least useful"),
                                   avoid=["combination piece"] if n in wanted else []))
        return out

    def _pick(self, s: "StapleState", choices: list[dict[str, Any]], low: str) -> list[Advice]:
        from ...competitive.specialists import search_allows
        cost = _total(self.p("cost", s.cost_of(self.card)))
        top = self.p("dest") == "top"
        out: list[Advice] = []
        best: tuple[float, str] | None = None
        for i, c in enumerate(choices):
            nm = name_of(c)
            if not nm:
                continue
            if not search_allows(s.ctx, nm, low, None) or not _finds_ok(s, str(self.p("finds", "any")), nm):
                out.append(self.advise(c, -40.0, f"{nm}: outside this search", avoid=["restriction"]))
                continue
            cand = evaluate(s, nm, tutor_cost=cost, next_turn=top)
            if self.p("dest") == "exile_cast" and s.mv_of(nm) > 4:
                cand = Cand(nm, cand.score * 0.7, cand.cat, cand.why + " (MV above 4: cannot be cast free)")
            out.append(self.advise(c, cand.score - i * 0.001, f"{cand.cat}: {cand.why}",
                                   band="combo" if cand.win else "card", target=nm, features={"purpose": cand.cat}))
            if best is None or cand.score > best[0]:
                best = (cand.score, nm)
        if best is not None and top:
            note_top_known(s, best[1], self.card)
        return out

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        low = message.lower()
        if "bargain" in low or ("sacrifice" in low and ("token" in low or "artifact" in low)):
            wanted = line_pieces_wanted(s)
            # XMage's bargain filter: an artifact, enchantment, or token (BargainAbility.java), never a plain creature
            spare = [p for p in s.view.me.battlefield if p.is_token or (
                not p.is_land and p.name not in wanted and "mana_production" not in p.classes
                and _types(s, p.name) & {"Artifact", "Enchantment"})]
            cands = [c for c in self.candidates(s) if s.mv_of(c.name) <= 4 and c.score >= 6.0]
            if spare and cands:
                return [self.advise({"choice": "yes"}, 8.0,
                                    f"bargain: sacrifice {spare[0].name} to cast {cands[0].name} free",
                                    target=cands[0].name)]
            return [self.advise({"choice": "no"}, 6.0, "no expendable permanent or no cheap target: no bargain")]
        if "without paying" in low and "cast" in low:
            return [self.advise({"choice": "yes"}, 9.0, "cast the found card for free")]
        return []

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 0.8))


class WishclawTalisman(TutorAdviser):
    """Wishclaw Talisman: an opponent gains it after one use. Activate only when the win follows this turn."""

    id = "wishclaw"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        return [self.advise(choice, 2.0 if win_close(s) else 0.5,
                            "cheap artifact: only worth it as a one-shot tutor on the winning turn",
                            retain=["do not hand them a tutor"], timing="main_phase")]

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "search" not in texts:
            return []
        for c in self.candidates(s):
            if c.win:
                return [self.advise(choice, 24.0, f"win follows: fetch {c.name} ({c.why})", band="combo", target=c.name,
                                    timing="now")]
        return [self.advise(choice, -20.0, "the opponent would gain Wishclaw and tutor: only when we win this turn",
                            band="reservation", avoid=["gives the opponent a tutor"], timing="never")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        opp_names = {o.name for o in s.view.opponents}
        opps = [c for c in choices if c.get("name") in opp_names]
        if opps:
            def hurt(o: Any) -> float:
                return sum(1 for p in o.battlefield if p.is_land or "mana_production" in p.classes) + 0.5 * o.hand_size
            out = []
            for i, o in enumerate(sorted((o for o in s.view.opponents if o.alive), key=hurt)):
                for c in opps:
                    if c.get("name") == o.name:
                        out.append(self.advise(c, 6.0 - i, f"give it to {o.name}: weakest mana and hand to use it"))
            return out
        return super().target(s, choices, message)


# ---- pile tutors: Intuition and Gifts Ungiven ---------------------------------------------------------------------------

class PileTutor(TutorAdviser):
    """Intuition (three cards, the opponent chooses what we get) and Gifts Ungiven (four names, the opponent puts
    two in the graveyard). We choose the cards, they choose the pile: judge by the worst case."""

    id = "pile_tutor"

    def _pool(self, s: "StapleState") -> list[Cand]:
        cost = _total(self.p("cost", s.cost_of(self.card)))
        base = {n: evaluate(s, n, tutor_cost=cost) for n in s.library_assumed}
        best_piece = max((c.score for c in base.values() if c.cat in ("win", "piece")), default=0.0)
        reanimate = any(h.name in REANIMATE for h in s.view.hand) or any(x in s.library_assumed for x in REANIMATE)
        out = []
        for n, c in base.items():
            sc = c.score
            if c.cat == "tutor" and best_piece and s.mana_total - cost >= _total(s.cost_of(n)):
                sc = max(sc, 0.85 * best_piece)               # a chained tutor finds the piece after the pile
            if n in REANIMATION_TARGETS and reanimate:
                sc = max(sc, 0.6 * REANIMATION_TARGETS[n])    # fine in either pile when we can reanimate
            out.append(Cand(n, sc, c.cat, c.why, c.win))
        return sorted(out, key=lambda c: (-c.score, c.name))

    def _guarantee(self, pool: list[Cand]) -> tuple[float, list[Cand]]:
        k = int(self.p("pile", 3))
        top = pool[:k]
        if len(top) < k:
            return 0.0, top
        if k == 3:                                   # Intuition: they hand us the worst of the three
            return top[-1].score, top
        return (top[-1].score + top[-2].score) / 2.0, top   # Gifts: we keep the worst two

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        g, top = self._guarantee(self._pool(s))
        names = [c.name for c in top]
        ph = phase_of(s)
        feats = {"pile": names, "worst_case_value": round(g, 2), "phase": ph}
        if g < 4.0:
            return [self.advise(choice, -3.0, f"worst case of {names} is weak ({g:.1f}): hold", features=feats,
                                retain=["no pile whose worst case still gives what we need"], timing="hold")]
        mult = 1.0 if ph in ("opp_end", "my_main") else 0.8
        return [self.advise(choice, min(11.0, 1.0 + 0.9 * g) * mult,
                            f"pile {names}: whatever they choose still gives value {g:.1f}", features=feats,
                            timing="main_phase" if ph == "my_main" else "end_of_turn")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        names_here = {name_of(c) for c in choices}
        pool = {c.name: c for c in self._pool(s) if c.name in names_here}
        out = []
        for i, c in enumerate(choices):
            cand = pool.get(name_of(c))
            if cand is None:
                continue
            out.append(self.advise(c, cand.score - i * 0.001, f"pile card: {cand.cat} ({cand.why}); the opponent "
                                   "picks the worst for us", target=cand.name))
        return out


# ---- Entomb --------------------------------------------------------------------------------------------------------------

class Entomb(TutorAdviser):
    """Entomb: a creature to the graveyard, for reanimation (Animate Dead, Reanimate, Exhume...)."""

    id = "graveyard_tutor"

    def _enabler(self, s: "StapleState") -> tuple[bool, bool]:
        return (any(h.name in REANIMATE for h in s.view.hand), any(n in REANIMATE for n in s.library_assumed))

    def _targets(self, s: "StapleState") -> list[tuple[str, float]]:
        return sorted(((n, v) for n, v in REANIMATION_TARGETS.items() if n in s.library_assumed),
                      key=lambda t: (-t[1], t[0]))

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        in_hand, in_lib = self._enabler(s)
        targets = self._targets(s)
        feats = {"reanimate_in_hand": in_hand, "reanimate_in_library": in_lib, "targets": [t[0] for t in targets][:3]}
        if targets and in_hand:
            return [self.advise(choice, 9.5, f"Entomb {targets[0][0]}, then reanimate it this turn",
                                target=targets[0][0], features=feats, timing="main_phase")]
        if targets and in_lib:
            return [self.advise(choice, 4.0, "set up the graveyard: a reanimation spell is still in the library",
                                target=targets[0][0], features=feats, timing="end_of_turn")]
        return [self.advise(choice, -3.0, "no reanimation target or no way to use it: hold", features=feats,
                            retain=["no reanimation plan"], timing="hold")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        in_hand, in_lib = self._enabler(s)
        out = []
        for i, c in enumerate(choices):
            nm = name_of(c)
            if nm in REANIMATION_TARGETS and (in_hand or in_lib):
                sc, why = REANIMATION_TARGETS[nm] + (1.0 if in_hand else 0.0), "best reanimation target"
            elif "flashback" in " ".join((s.ctx.catalogue.get(nm) or {}).get("rules") or []).lower():
                sc, why = 5.0, "graveyard value (flashback)"
            elif _creature(s, nm):
                sc, why = 2.0 + min(4, s.mv_of(nm)) * 0.4, "a creature for later reanimation"
            else:
                sc, why = 0.5, "no graveyard value"
            out.append(self.advise(c, sc - i * 0.001, why, target=nm))
        return out


# ---- creature / land cheats ------------------------------------------------------------------------------------------

def creature_value(s: "StapleState", nm: str) -> tuple[float, str]:
    why_win = immediate_win(s, nm, 0)
    if why_win:
        return 12.0, why_win
    wanted = wanted_pieces(s)
    if nm in wanted:
        return max(7.5, 10.5 - 0.4 * wanted[nm]), "missing combination piece"
    creatures = sum(1 for p in s.view.me.battlefield if p.is_creature)
    if nm in GREEN_BOMBS:
        v = GREEN_BOMBS[nm]
        if nm == "Craterhoof Behemoth" and creatures < 3:
            v = 5.5
        return v, "game-ending green creature"
    if _class_of(s, nm) == "mana" and _creature(s, nm):
        return (5.0 if s.mana_total < 6 else 3.0), "mana creature"
    return 2.0 + min(8, s.mv_of(nm)) * 0.3, "a body"


class CreatureCheat(TutorAdviser):
    """Natural Order (sacrifice a green creature), Chord of Calling / Nature's Rhythm (X), onto the battlefield."""

    id = "creature_cheat"

    def _max_x(self, s: "StapleState") -> int:
        colored = int(self.p("colored", 3))
        convoke = sum(1 for p in s.view.me.battlefield if p.is_creature and not p.tapped) if self.p("convoke") else 0
        return max(0, s.mana_total + convoke - colored)

    def _cands(self, s: "StapleState", limit: int | None) -> list[tuple[float, str, str]]:
        out = []
        for n in sorted(s.library_assumed):
            if not _creature(s, n) or not _finds_ok(s, str(self.p("finds", "creature")), n):
                continue
            if limit is not None and s.mv_of(n) > limit:
                continue
            v, why = creature_value(s, n)
            out.append((v, n, why))
        return sorted(out, key=lambda t: (-t[0], t[1]))

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        ph = phase_of(s)
        if self.p("sac_green"):
            if not any(p.is_creature and _green(s, p.name) for p in s.view.me.battlefield):
                return [self.advise(choice, -8.0, "no green creature to sacrifice", avoid=["additional cost"],
                                    timing="hold")]
            cands = self._cands(s, None)
        else:
            cands = self._cands(s, self._max_x(s))
        if not cands or cands[0][0] < 5.0:
            return [self.advise(choice, -4.0, "nothing worth fetching yet" + (
                f" within X={self._max_x(s)}" if self.p("x") else ""), retain=["no creature that serves the plan"],
                timing="hold")]
        v, nm, why = cands[0]
        mult, timing = 1.0, "main_phase"
        if self.p("speed") == "instant" and v < 12.0:
            if ph == "opp_end":
                mult, timing = 1.15, "end_of_turn"
            elif ph == "my_main":
                mult, timing = 0.5, "hold"
        return [self.advise(choice, v * 0.9 * mult, f"fetch {nm}: {why}", target=nm, timing=timing,
                            features={"best": nm, "value": v, "x_max": self._max_x(s) if self.p("x") else None})]

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        low = message.lower()
        if "{x}" in low or "value for x" in low or "announce" in low:
            legal = s.ctx.req.legal
            lo = int(legal.min or 0)
            hi = min(int(legal.max if legal.max is not None else self._max_x(s)), self._max_x(s))
            cands = self._cands(s, hi)
            if not cands:
                return [self.advise({"amount": lo}, 2.0, "nothing to fetch: smallest X")]
            x = max(lo, min(hi, s.mv_of(cands[0][1])))
            return [self.advise({"amount": x}, 9.0, f"X={x}: exactly the mana value of {cands[0][1]}",
                                target=cands[0][1], features={"x": x, "max": hi})]
        return []

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        low = message.lower()
        if "sacrifice" in low:
            wanted = line_pieces_wanted(s)
            out = []
            for c in choices:
                n = name_of(c)
                perm = next((p for p in s.view.me.battlefield if str(p.id) == str(c.get("id"))), None)
                val = 2.0
                if n in wanted or n == "Gaea's Cradle":
                    val = -10.0
                elif perm is not None and perm.tapped:
                    val = 4.0
                elif perm is not None and perm.is_token:
                    val = 5.0
                elif perm is not None and "mana_production" in perm.classes:
                    val = 1.0
                out.append(self.advise(c, val, f"sacrifice {n}: least valuable"))
            return out
        if _cca_owns_tutor_target(s, self.card):
            return []
        from ...competitive.specialists import search_allows, x_announced
        x = x_announced(s.ctx, self.card) if self.p("x") else None
        out = []
        for i, c in enumerate(choices):
            n = name_of(c)
            if not search_allows(s.ctx, n, low, x) or not _creature(s, n) or (x is not None and s.mv_of(n) > x):
                out.append(self.advise(c, -40.0, f"{n}: not allowed here"))
                continue
            v, why = creature_value(s, n)
            out.append(self.advise(c, v - i * 0.001, why, target=n, band="combo" if v >= 12 else "card"))
        return out


class SurvivalOfTheFittest(CardAdviser):
    """Survival: {G}, discard a creature card: fetch a creature. Engine and reanimation enabler (discard fatties)."""

    id = "survival"
    category = "tutor"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        creatures = [n for n in s.library_assumed if _creature(s, n)]
        score = (6.0 if s.early else 4.0) - (3.0 if len(creatures) < 6 else 0.0)
        return [self.advise(choice, score, "creature-tutor engine: deploy early, convert spare creatures into the best one",
                            features={"creatures_in_library": len(creatures)}, timing="main_phase")]

    def _fodder(self, s: "StapleState") -> list[Any]:
        wanted = line_pieces_wanted(s) | set(wanted_pieces(s))
        return [h for h in s.view.hand if not h.is_land and _creature(s, h.name) and h.name not in wanted]

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "discard" not in texts:
            return []
        fodder = self._fodder(s)
        if not fodder:
            return [self.advise(choice, -6.0, "no creature card we can spare to discard", avoid=["discard a key piece"])]
        cands = sorted(((*creature_value(s, n), n) for n in s.library_assumed if _creature(s, n)),
                       key=lambda t: (-t[0], t[2]))
        if not cands or cands[0][0] < 5.0:
            return [self.advise(choice, -3.0, "nothing worth the mana in the library yet")]
        ready = s.line_ready()
        if ready is not None and ready.stage == "ready" and s.mana_total - 1 < _total(ready.mana_needed):
            return [self.advise(choice, -8.0, "the mana is needed for the ready line", avoid=["mana for the win"])]
        return [self.advise(choice, 5.0 + cands[0][0] * 0.2, f"discard {fodder[0].name} to fetch {cands[0][2]}",
                            target=cands[0][2], features={"fodder": fodder[0].name})]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        hand_ids = {str(h.id) for h in s.view.hand}
        if choices and all(str(c.get("id")) in hand_ids for c in choices):          # the discard
            wanted = line_pieces_wanted(s) | set(wanted_pieces(s))
            reanimate = any(h.name in REANIMATE for h in s.view.hand)
            out = []
            for c in choices:
                n = name_of(c)
                if n in wanted:
                    sc = -12.0
                elif n in REANIMATION_TARGETS and reanimate:
                    sc = 8.0
                else:
                    sc = 5.0 - 0.3 * s.mv_of(n)
                out.append(self.advise(c, sc, f"discard {n}: " + ("a piece we need" if n in wanted else "spare creature"),
                                       avoid=["combination piece"] if n in wanted else []))
            return out
        if _cca_owns_tutor_target(s, self.card):
            return []
        out = []
        for i, c in enumerate(choices):
            n = name_of(c)
            if not _creature(s, n):
                out.append(self.advise(c, -40.0, f"{n}: not a creature"))
                continue
            v, why = creature_value(s, n)
            out.append(self.advise(c, v - i * 0.001, why, target=n))
        return out

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.6


class CropRotation(CardAdviser):
    """Crop Rotation: sacrifice a land, fetch any land onto the battlefield (instant): Cradle, the colour we lack."""

    id = "crop_rotation"
    category = "tutor"

    def _creatures(self, s: "StapleState") -> int:
        return sum(1 for p in s.view.me.battlefield if p.is_creature)

    def _hand_colours(self, s: "StapleState") -> set[str]:
        need: set[str] = set()
        for h in s.view.hand:
            if not h.is_land:
                need |= set(re.findall(r"\{([WUBRG])\}", s.cost_of(h.name)))
        return need

    def _colour_gap(self, s: "StapleState") -> set[str]:
        return self._hand_colours(s) - set(s.mana.colors_available())

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        cradle = "Gaea's Cradle" in s.library_assumed
        n = self._creatures(s)
        gap = self._colour_gap(s)
        ph = phase_of(s)
        if cradle and n >= 3:
            return [self.advise(choice, 8.0, f"fetch Gaea's Cradle with {n} creatures", target="Gaea's Cradle",
                                features={"creatures": n}, timing="now")]
        if gap:
            return [self.advise(choice, 4.5 if ph in ("my_main", "opp_end") else 3.0,
                                f"fix a missing colour ({', '.join(sorted(gap))})", features={"gap": sorted(gap)},
                                timing="end_of_turn")]
        return [self.advise(choice, -4.0, "no land worth the sacrifice yet", retain=["keep as protection for Cradle"],
                            timing="hold")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        low = message.lower()
        if "sacrifice" in low:
            return self._sacrifice(s, choices)
        if _cca_owns_tutor_target(s, self.card):
            return []
        gap = self._colour_gap(s)
        n = self._creatures(s)
        out = []
        for i, c in enumerate(choices):
            nm = name_of(c)
            if "Land" not in _types(s, nm):
                out.append(self.advise(c, -40.0, f"{nm}: not a land"))
                continue
            produces = set(re.findall(r"Add \{([WUBRGC])\}", " ".join((s.ctx.catalogue.get(nm) or {}).get("rules") or [])))
            if nm == "Gaea's Cradle":
                sc, why = (12.0 if n >= 3 else 7.0 if n == 2 else 1.0), f"Cradle with {n} creatures"
            elif gap & produces:
                sc, why = 8.0, f"supplies {', '.join(sorted(gap & produces))}"
            elif nm == "Ancient Tomb":
                sc, why = 4.0, "explosive mana"
            else:
                sc, why = 1.5, "just a land"
            out.append(self.advise(c, sc - i * 0.001, why, target=nm))
        return out

    def _sacrifice(self, s: "StapleState", choices: list[dict[str, Any]]) -> list[Advice]:
        out = []
        need = self._hand_colours(s)
        lands = [p for p in s.view.me.battlefield if p.is_land]
        for c in choices:
            n = name_of(c)
            perm = next((p for p in lands if str(p.id) == str(c.get("id"))), None)
            keep = LAND_KEEP.get(n, 1.0)
            if perm is not None:
                for col in set(re.findall(r"Add \{([WUBRGC])\}", " ".join(perm.rules or []))) & need:
                    if not any(p is not perm and f"{{{col}}}" in " ".join(p.rules or []) for p in lands):
                        keep += 4.0        # our only source of a colour we need
                if perm.tapped:
                    keep -= 1.5
            out.append(self.advise(c, 6.0 - keep, f"sacrifice {n}: keep value {keep:.1f}",
                                   avoid=["Cradle"] if n == "Gaea's Cradle" else []))
        return out


# ---- Borne Upon a Wind -------------------------------------------------------------------------------------------------

class BorneUponAWind(CardAdviser):
    """Borne Upon a Wind: draws, and gives flash this turn. Best at their end step to win or to deploy at instant speed."""

    id = "borne"
    category = "immediate_card_advantage"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        ph = phase_of(s)
        cost = _total(s.cost_of(self.card))
        st = s.cedh
        win_line = None
        if st is not None:
            win_line = next((ls for ls in st.statuses if ls.stage in ("ready", "risky") and ls.line.outcome == "win"
                             and not ls.missing), None)
        tapped_out = s.opp_open_mana() <= 1
        if win_line is not None and ph == "opp_end" and s.mana_total - cost >= _total(win_line.mana_needed):
            return [self.advise(choice, 20.0 if tapped_out else 10.0,
                                f"flash enabler: execute {win_line.line.id} at their end step"
                                + (" while they are tapped out" if tapped_out else ""),
                                band="combo", combos=[win_line.line.id], timing="end_of_turn",
                                features={"opponent_open_mana": s.opp_open_mana()})]
        top = (s.view.stack or [])[-1] if s.view.stack else None
        if top and (top.get("controller") or top.get("owner")) != s.me and ph == "opp_other":
            wanted = line_pieces_wanted(s)
            held = [h.name for h in s.view.hand if h.name in wanted and not h.is_land]
            if held:
                return [self.advise(choice, 5.0, "flash in a held spell in response: protection for the plan",
                                    timing="in_response", features={"held": held[:3]})]
        if ph == "opp_end":
            return [self.advise(choice, 3.0, "a cantrip at their end step: spare mana becomes a card", timing="end_of_turn")]
        if ph == "my_main":
            return [self.advise(choice, -1.0, "its flash is wasted in our main phase: cast it at their end step",
                                retain=["end of an opponent's turn"], timing="hold")]
        return []

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.2


# ======================================================================================================================
# registration
# ======================================================================================================================

def register(reg: Registry) -> None:
    reg.add(TaxDrawEngine("Rhystic Study", tax=1, mulligan=1.8), kind="parameterised",
            summary="Recurring draw engine: deploy early, accept draws, recognise and pay its tax when it matters")
    reg.add(TaxDrawEngine("Mystic Remora", tax=4, cumulative=True, early_only=True, mulligan=1.2, noncreature=True,
                          danger=4.5), kind="parameterised",
            summary="Early draw engine; pay cumulative upkeep while expected draws beat the mana's best use")
    reg.add(TaxDrawEngine("Esper Sentinel", tax=1, mulligan=0.8, noncreature=True, danger=3.5), kind="parameterised",
            summary="One-mana tax body: deploy before opponents' first noncreature spell")
    reg.add(FaerieMastermind("Faerie Mastermind"), kind="bespoke",
            summary="Flash in at their end step or in response to a search; never use the symmetric draw")
    reg.add(LifeForCards("Necropotence", mulligan=1.5), kind="bespoke",
            summary="Pay life for cards from our main phase within a life floor, hand size and next-turn use")
    reg.add(AdNauseam("Ad Nauseam"), kind="bespoke",
            summary="Cast with life and protection; reveal until a win is in hand or the next card could kill us")
    reg.add(BolasCitadel("Bolas's Citadel"), kind="bespoke",
            summary="Life-fuelled engine; sacrifice ten only when it wins")
    reg.add(OneRing("The One Ring"), kind="bespoke",
            summary="Protection when threatened, otherwise a burden engine to a life floor")
    reg.add(Griselbrand("Griselbrand"), kind="bespoke",
            summary="Reanimation target; draw seven only with life to spare and room in the hand")
    reg.add(BorneUponAWind("Borne Upon a Wind"), kind="bespoke",
            summary="Flash enabler at their end step for a win or protection, else a cantrip")
    reg.add(TutorAdviser("Demonic Tutor", cost="{1}{B}", finds="any", dest="hand", speed="sorcery", mulligan=1.0),
            kind="parameterised", summary="Tutor by purpose: win, piece, protection, mana, disruption, engine")
    reg.add(TutorAdviser("Vampiric Tutor", cost="{B}", finds="any", dest="top", speed="instant", life=2, mulligan=0.9),
            kind="parameterised", summary="Instant top tutor: at their end step, card drawn next, no shuffle after")
    reg.add(TutorAdviser("Imperial Seal", cost="{B}", finds="any", dest="top", speed="sorcery", life=2, mulligan=0.7),
            kind="parameterised", summary="Sorcery top tutor: draw it next turn, no shuffle after")
    reg.add(TutorAdviser("Mystical Tutor", cost="{U}", finds="instant_sorcery", dest="top", speed="instant",
                         mulligan=0.6), kind="parameterised",
            summary="Instant or sorcery to the top at their end step")
    reg.add(TutorAdviser("Enlightened Tutor", cost="{W}", finds="artifact_or_enchantment", dest="top", speed="instant",
                         mulligan=0.6), kind="parameterised",
            summary="Artifact or enchantment to the top: engines and protection we can use, at their end step")
    reg.add(TutorAdviser("Worldly Tutor", cost="{G}", finds="creature", dest="top", speed="instant", mulligan=0.6),
            kind="parameterised", summary="Creature to the top at their end step: the missing piece or best body")
    reg.add(TutorAdviser("Gamble", cost="{R}", finds="any", dest="hand", speed="sorcery", random_discard=1,
                         mulligan=0.3), kind="parameterised",
            summary="Tutor with a random discard: only with junk or spare cards in hand")
    reg.add(TutorAdviser("Beseech the Mirror", cost="{1}{B}{B}{B}", finds="any", dest="exile_cast", speed="sorcery",
                         mulligan=0.2), kind="parameterised",
            summary="Tutor that casts a four-or-less card free when bargained with a token or spare artifact")
    reg.add(WishclawTalisman("Wishclaw Talisman", cost="{1}", finds="any", dest="hand", speed="sorcery"), kind="bespoke",
            summary="One-shot tutor that hands the artifact over: only when the win follows this turn")
    reg.add(PileTutor("Intuition", cost="{2}{U}", finds="any", dest="pile", speed="instant", pile=3), kind="bespoke",
            summary="Three-card pile where the worst card still serves: they choose, we search")
    reg.add(PileTutor("Gifts Ungiven", cost="{3}{U}", finds="any", dest="pile", speed="instant", pile=4), kind="bespoke",
            summary="Four-card pile: the worst two still serve; chain tutors and reanimation fodder")
    reg.add(Entomb("Entomb", cost="{B}", finds="any", dest="graveyard", speed="instant"), kind="bespoke",
            summary="Put the best reanimation target in the graveyard only with a way to reanimate it")
    reg.add(SurvivalOfTheFittest("Survival of the Fittest"), kind="bespoke",
            summary="Engine: discard spare creatures (or fatties to reanimate) for the best creature")
    reg.add(CreatureCheat("Natural Order", cost="{2}{G}{G}", finds="green_creature", speed="sorcery", sac_green=True,
                          dest="battlefield"), kind="parameterised",
            summary="Sacrifice a green creature for the best green creature (Sylvan Primordial, Craterhoof)")
    reg.add(CreatureCheat("Chord of Calling", cost="{X}{G}{G}{G}", finds="creature", speed="instant", x=True,
                          colored=3, convoke=True, dest="battlefield"), kind="parameterised",
            summary="Instant X creature tutor with convoke: exact X, at their end step")
    reg.add(CreatureCheat("Nature's Rhythm", cost="{X}{G}{G}", finds="creature", speed="sorcery", x=True, colored=2,
                          dest="battlefield"), kind="parameterised",
            summary="X creature tutor: X is exactly the target's mana value")
    reg.add(CropRotation("Crop Rotation"), kind="bespoke",
            summary="Instant land swap: Cradle with three creatures or a missing colour; never sacrifice the Cradle")
