"""Migration step MK: the goldfish keep decision asks each deck's development plan how many turns a hand needs.

Round 9 (docs/cedh/training/ROUND-09.md, "Mulligan is the largest single layer") found that keep.py scores hands with
its own counting rules: a second model of "how fast does this hand develop", divergent from the development planners.
It counted goldfish-vetoed interaction as hand value (F-104), ignored colour sources (F-092 / F-070: RogThras green,
BlueFarm Cavern of Souls and Mox Opal), kept loose one-landers and threw back good hands (Kinnan Mox Diamond + Signet,
Sisay five lands that all feed her search).

This module replaces those rules in goldfish mode with one question per deck: on the shared resource model
(csi/resources.py, M1), how many turns does this hand need to reach its deck's first engine or win line?

The goldfish draw model
-----------------------
The seat knows its decklist and its hand only: the library is the decklist minus the hand and the commanders (never
its order). ``hand_turns`` plays the hand forward over a fixed sample of draw orders from a seeded shuffle (the
planner's xorshift ``_Shuffler``, seeded by a CRC of the sorted hand: deterministic, independent of PYTHONHASHSEED).
Every seat draws on its first turn (Commander multiplayer; the records show the starting player at 8 cards on turn 1).

Each simulated turn: untap (not "doesn't untap" rocks), draw, the land drop (the land that adds a colour the hand's
relevant cards need, untapped first; a fetch land is cracked at once for the library land that adds the most), then
the deck's actions in its planner's order, each paid by ``resources.pay`` from ``resources.read`` over the simulated
battlefield (Chrome Mox by its imprint, Mox Opal metalcraft, Mox Diamond's discarded land, Gemstone Caverns {C}
unless it began the game with a luck counter, Cavern of Souls' creature-only colour, Gaea's Cradle per creature,
summoning-sick dorks, Kinnan's extra mana, spirit guides in hand, Exotic Orchard on the pod's lands).

Only goldfish-relevant cards are ever cast: the deck's commanders, its line pieces, its tutors (each finds the
nearest missing piece: to hand, to the top of the library or onto the battlefield, X at the piece's mana value),
permanent mana and, for decks that count creatures (RogThras's Gaea's Cradle lines), cheap bodies. Interaction is
worth nothing in goldfish: it is never cast, and it is the first card a Chrome Mox imprints.

The deck goals (each the deck's own development planner's target)
-----------------------------------------------------------------
* Sisay (sisay_dev): Sisay on the battlefield and her search {W}{U}{B}{R}{G} payable, one unit per pip: her first fetch.
* Kinnan (kinnan_dev / kinnan.py): Kinnan (or Nyxbloom Ancient) with Basalt Monolith (Grim Monolith with Nyxbloom) on
  the battlefield, and an outlet (Thrasios on the battlefield, or Finale of Devastation in hand with {G}{G}); an
  engine with no outlet counts a turn later (kinnan_dev: Kinnan's dig finds Thrasios).
* Kinnan, mana-led (kinnan_dev rules 1, 3, 4): Kinnan on the battlefield with {5}{G}{U} for its dig, or with
  Thrasios and {4} for a draw: a turn later than an assembled engine.
* RogThras, first engine piece (rogthras's development planner): Thrasios on the battlefield with Gaea's Cradle
  making three or more, or with a line's own piece on the battlefield (Witness + Snap in hand): a turn later.
* RogThras (rogthras.py, data/csi/rogthras-lines.toml): an engine line's pieces in their zones with the line's
  creature count (Witness + Snap + Cradle + a blue land, N >= 5; Oboro + Talon + Cradle, N >= 6, 5 with a reducer;
  Squirrel Girl + Enduring Vitality or Cryptolith Rite + Shang-Chi or Samut), and Thrasios on the battlefield.
* BlueFarm (planner.ROUTES): a route's pieces in hand and its mana this turn (Thassa's Oracle with Demonic
  Consultation {U}{U}{B} or Tainted Pact {1}{U}{U}{B}; Underworld Breach with Lion's Eye Diamond, Brain Freeze and the
  Oracle, {1}{R}). Necropotence and Ad Nauseam draw (planner.rollout_turns' Necropotence count).

A sample that reaches no goal by the horizon counts as horizon + 1 plus half a turn per missing piece of the nearest
line: the hand's distance, so that two slow hands are still ordered.

The decision (``decide``)
-------------------------
A hand is kept when its expected turn is no later than the expected turn of the mulligan, plus a margin
(csi_keep_plan_margin). The mulligan's value comes from a per-deck table (data/csi/keep-plan-table.json,
scripts/keep_plan_table.py) computed the same way: V(4) is a random four-card hand's expected turn (the floor keeps
it); V(k) for k = 5, 6, the paid seven and the free seven is the value of keeping a random hand of that size when its
estimate is within the margin of V(k-1), else V(k-1); each random hand of k cards is a seven with its London bottom
chosen by ``bottom``, and its worth is re-estimated over independent draws (no winner's curse). Every estimate adds
CARD_COST turns per card under seven: the goals are first engines, and the cards the win still needs after them are
not in the simulation (without it a five-card hand of the best lands and mana looks as fast as a seven). The London
bottom choice is the same evaluation: the card whose removal leaves the earliest expected turn goes to the bottom.
"""

from __future__ import annotations

import json
import re
import zlib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterable

from ..generalist.view import Perm
from .decks import NEW_DECKS, new_deck_of
from . import capability as K, parts, resources as R, work
from .planner import _Shuffler

ROOT = Path(__file__).resolve().parents[3]
TABLE = ROOT / "data/csi/keep-plan-table.json"

SISAY = "Sisay, Weatherlight Captain"
KINNAN, NYX, BASALT, GRIM = "Kinnan, Bonder Prodigy", "Nyxbloom Ancient", "Basalt Monolith", "Grim Monolith"
THRASIOS, ROGRAKH, FINALE = "Thrasios, Triton Hero", "Rograkh, Son of Rohgahh", "Finale of Devastation"
TYMNA, KRAUM = "Tymna the Weaver", "Kraum, Ludevic's Opus"
ORACLE, CONSULT, PACT = "Thassa's Oracle", "Demonic Consultation", "Tainted Pact"
BREACH, LED, FREEZE = "Underworld Breach", "Lion's Eye Diamond", "Brain Freeze"
NECRO, ADNAUS = "Necropotence", "Ad Nauseam"
CRADLE = "Gaea's Cradle"
WITNESS, SNAP, OBORO, TALON = "Eternal Witness", "Snap", "Oboro Breezecaller", "Talon Gates of Madara"
GIRL, VITALITY, RITE, SHANGCHI, SAMUT = ("The Unbeatable Squirrel Girl", "Enduring Vitality", "Cryptolith Rite",
                                         "Shang-Chi, Master of Kung Fu", "Samut, Hazoret's Champion")
REDUCERS = ("Training Grounds", "Biomancer's Familiar")
BLUE_LANDS = ("Island", "Tropical Island", "Volcanic Island", "Breeding Pool", "Command Tower", "City of Brass",
              "Minamo, School at Water's Edge", "Otawara, Soaring City", "Mana Confluence", "Yavimaya Coast")
GUIDES = ("Elvish Spirit Guide", "Simian Spirit Guide")
BASIC_TYPES = ("Plains", "Island", "Swamp", "Mountain", "Forest")
WUBRG = "WUBRG"

# tutors: name -> (where the card goes, what it finds). X tutors pay X = the card's mana value.
TUTORS: dict[str, tuple[str, str]] = {
    "Demonic Tutor": ("hand", "any"), "Vampiric Tutor": ("top", "any"), "Imperial Seal": ("top", "any"),
    "Gamble": ("hand", "any"), "Intuition": ("hand", "any"), "Gifts Ungiven": ("hand", "any"),
    "Diabolic Intent": ("hand", "any"), "Enlightened Tutor": ("top", "artifact_enchantment"),
    "Mystical Tutor": ("top", "instant_sorcery"), "Worldly Tutor": ("top", "creature"),
    "Eladamri's Call": ("hand", "creature"), "Green Sun's Zenith": ("battlefield", "green_creature"),
    "Chord of Calling": ("battlefield", "creature"), "Finale of Devastation": ("battlefield", "creature"),
    "Nature's Rhythm": ("battlefield", "creature"), "Invasion of Ikoria": ("battlefield", "nonhuman_creature"),
    "Sylvan Scrying": ("hand", "land"), "Crop Rotation": ("battlefield", "land"),
    "Spellseeker": ("hand", "instant_sorcery_2"), "Fabricate": ("hand", "artifact"),
    "Trophy Mage": ("hand", "artifact_mv3"), "Reshape": ("battlefield", "artifact_sac"),
    "Transmute Artifact": ("battlefield", "artifact_sac"), "Tezzeret the Seeker": ("battlefield", "artifact"),
}
X_TUTORS = ("Green Sun's Zenith", "Chord of Calling", "Finale of Devastation", "Nature's Rhythm",
            "Invasion of Ikoria", "Reshape")
HORIZON = 8
CARD_COST = 0.3                         # turns per card under seven: what a first engine still needs for the win
HORIZONS = {"rogthras": 10}            # RogThras's lines need five or six creatures: a longer look
# BlueFarm's routes (planner.ROUTES, data/cedh/lines.toml): the mana the winning turn needs beyond free pieces
ROUTE_MANA = {"oracle_consultation": "{U}{U}{B}", "oracle_pact": "{1}{U}{U}{B}", "breach_led_brainfreeze": "{1}{R}",
              "breach_petal_brainfreeze": "{1}{R}", "breach_grinding_station": "{1}{R}"}
PETAL, STATION = "Lotus Petal", "Grinding Station"
ZERO_ARTIFACTS = ("Chrome Mox", "Mox Diamond", "Mox Opal", "Mox Amber", LED, "Lotus Petal")
RITUALS = {"Dark Ritual": ("{B}", "BBB"), "Cabal Ritual": ("{1}{B}", "BBB"), "Rite of Flame": ("{R}", "RR")}
DRAW_ENGINES = {"Rhystic Study": 99, "Mystic Remora": 3}   # a draw a turn in the pod (Remora: while its upkeep is low)
SAMPLES = 20
FREE_SAMPLES = 200      # the free seven: 11 of 192 opening sevens (rounds 10 and 11) were judged the other way with 20
MAX_ACTIONS = 14


def deck_of(commanders: Iterable[str]) -> str:
    c = set(commanders)
    if new_deck_of(c):
        return new_deck_of(c)
    if SISAY in c:
        return "sisay"
    if KINNAN in c:
        return "kinnan"
    if ROGRAKH in c or THRASIOS in c:
        return "rogthras"
    if TYMNA in c or KRAUM in c:
        return "bluefarm"
    return ""


def _seed(hand: Iterable[str], salt: str = "") -> int:
    return zlib.crc32(("|".join(sorted(hand)) + "#" + salt).encode("utf-8"))


@dataclass
class Estimate:
    turn: float                     # expected own turn of the deck's goal (censored samples: horizon + 1 + distance)
    confidence: float               # share of samples that reach the goal inside the horizon
    reason: str
    goal: str = ""
    firsts: list = field(default_factory=list)


# ---- the simulated seat ---------------------------------------------------------------------------------------------

class _Seat:
    """One sample's game state, with a seat-view shim that resources.read accepts."""

    def __init__(self, plan: "DeckPlan", hand: list[str], library: list[str], on_play: bool):
        self.p = plan
        self.hand = list(hand)
        self.lib = list(library)
        self.bf: list[Perm] = []
        self.gy: list[str] = []
        self.command = [c for c in plan.commanders]
        self.pool: Any = None
        self.land_drop = True
        self.n = 0
        self.turn = 0
        self.life = 40
        self.extra_draws = 0
        self.engines: dict[str, int] = {}
        self.on_play = on_play
        opp_land = Perm(id="o1", name="City of Brass", controller="opp", is_land=True,
                        rules=["{T}: Add one mana of any color."])
        self.opp = SimpleNamespace(battlefield=[opp_land], alive=True, life=40, name="opp")
        self.me = SimpleNamespace(battlefield=self.bf, name="me", life=40, commanders=list(plan.commanders))
        self.view = SimpleNamespace(me=self.me, opponents=[self.opp], hand=[], turn=1)
        self.ctx = SimpleNamespace(view=self.view, catalogue=plan.cat, cedh=None)

    # -- zones ----------------------------------------------------------------------------------------------------
    def snapshot(self) -> tuple:
        return (list(self.hand), list(self.bf), [q.tapped for q in self.bf], list(self.gy),
                None if self.pool is None else type(self.pool)(self.pool))

    def restore(self, snap: tuple) -> None:
        hand, bf, tapped, gy, pool = snap
        self.hand[:] = hand
        self.bf[:] = bf
        for q, t in zip(self.bf, tapped):
            q.tapped = t
        self.gy[:] = gy
        self.pool = pool

    def add_pool(self, made: str) -> None:
        from collections import Counter
        pool = Counter(self.pool or {})
        for c in made:
            pool[c] += 1
        self.pool = pool

    def names(self) -> set[str]:
        return {q.name for q in self.bf}

    def creatures(self) -> int:
        return sum(1 for q in self.bf if q.is_creature)

    def put(self, name: str, *, tapped: bool = False, rules: list[str] | None = None, counters: dict | None = None):
        e = self.p.entry(name)
        types = e.get("types") or []
        self.n += 1
        q = Perm(id=f"s{self.n}", name=name, controller="me", tapped=tapped, is_creature="Creature" in types,
                 is_land="Land" in types, summoning_sick="Creature" in types,
                 counters=dict(counters or {}), rules=list(rules if rules is not None else e.get("rules") or []),
                 card=e, subtypes=set(e.get("subtypes") or []))
        try:
            q.power = int(e.get("power") or 0)
        except (TypeError, ValueError):
            q.power = 0
        self.bf.append(q)
        return q

    def draw(self, k: int = 1) -> None:
        for _ in range(k):
            if self.lib:
                self.hand.append(self.lib.pop(0))

    def sources(self) -> list:
        self.view.hand = [SimpleNamespace(id=f"h{i}:{h}", name=h) for i, h in enumerate(self.hand) if h in GUIDES]
        return R.read(self.ctx, hand=True)

    def pay(self, cost: str, *, x: int = 0, legendary: bool = False, ability: bool = False,
            creature_ability: bool = False, dry: bool = False) -> bool:
        p = R.pay(cost, self.sources(), self.pool, x=x, legendary=legendary, ability=ability,
                  creature_ability=creature_ability)
        if p is None:
            return False
        if dry:
            return True
        byid = {q.id: q for q in self.bf}
        for g in p.used:
            if g.startswith("h") and ":" in g:
                nm = g.split(":", 1)[1]
                if nm in self.hand:
                    self.hand.remove(nm)
                continue
            q = byid.get(g)
            if q is None:
                continue
            q.tapped = True
            if any(s.sac and s.group == g for s, _ in p.taps):
                self.bf.remove(q)
                self.gy.append(q.name)
        self.pool = p.left
        return True


# ---- the deck plans -------------------------------------------------------------------------------------------------

class DeckPlan:
    """Built once per deck: the catalogue, the decklist, the commanders and the deck's goal."""

    def __init__(self, catalogue: Any, cards: Iterable[str], commanders: Iterable[str]):
        self.cat = catalogue
        self.commanders = [c for c in commanders]
        self.deck = deck_of(self.commanders)
        self.cards = [c for c in cards if c not in self.commanders]
        self._entries: dict[str, dict] = {}
        self.pieces = self._pieces()
        self.tutors = self._tutors()
        self.mana = {c for c in set(self.cards) if self._mana_piece(c)}
        self.bodies = {c for c in set(self.cards) if self.deck == "rogthras" and self._body(c)}

    # -- card facts -------------------------------------------------------------------------------------------------
    def entry(self, name: str) -> dict:
        e = self._entries.get(name)
        if e is None:
            e = (self.cat.get(name) if self.cat is not None else None) or {}
            self._entries[name] = e
        return e

    def types(self, name: str) -> list[str]:
        return list(self.entry(name).get("types") or [])

    def is_land(self, name: str) -> bool:
        return "Land" in self.types(name)

    def mv(self, name: str) -> int:
        try:
            return int(self.entry(name).get("mana_value") or 0)
        except (TypeError, ValueError):
            return 0

    def cost(self, name: str) -> str:
        return str(self.entry(name).get("mana_cost") or "")

    def pips(self, name: str) -> set[str]:
        return set(re.findall(r"[WUBRG]", self.cost(name)))

    def _mana_piece(self, name: str) -> bool:
        if self.is_land(name) or name in (LED, "Mox Amber") or name in GUIDES:
            return False
        e = self.entry(name)
        if not set(e.get("types") or []) & {"Artifact", "Creature", "Enchantment"}:
            return False
        if not R.mana_lines(e.get("rules") or []) or name == CRADLE:
            return False
        return self.mv(name) <= 3

    def _body(self, name: str) -> bool:
        e = self.entry(name)
        return "Creature" in (e.get("types") or []) and self.mv(name) <= 3 and name not in GUIDES

    def _pieces(self) -> set[str]:
        d = self.deck
        if d == "sisay":
            return {SISAY}
        if d == "kinnan":
            return {KINNAN, NYX, BASALT, GRIM, THRASIOS, FINALE}
        if d == "rogthras":
            return {WITNESS, SNAP, CRADLE, OBORO, TALON, GIRL, VITALITY, RITE, SHANGCHI, SAMUT, THRASIOS, FINALE}
        if d == "bluefarm":
            return {ORACLE, CONSULT, PACT, BREACH, LED, FREEZE, STATION}
        return set()

    def _tutors(self) -> dict[str, tuple[str, str]]:
        out = {n: v for n, v in TUTORS.items() if n in self.cards}
        if self.deck == "kinnan":
            out.pop(FINALE, None)                 # kinnan_dev: Finale is the outlet, never spent as a tutor
        if self.deck == "rogthras":
            try:
                from .rogthras import table
                for n, t in table()[1].items():
                    if n in self.cards and n not in out:
                        out[n] = ("battlefield" if t.kind == "battlefield" else "hand", t.finds)
            except Exception:  # noqa: BLE001 - the shared table still applies
                pass
            out.pop(FINALE, None)                 # the finisher, not a tutor here
        return out

    def finds(self, tutor: str, card: str) -> bool:
        if parts.on("card_facts") and (got := K.reach(tutor, card, K.Same(self.cat))) is not None:
            return got
        what = self.tutors[tutor][1]
        e = self.entry(card)
        types = set(e.get("types") or [])
        if what == "any":
            return True
        if what == "land":
            return "Land" in types
        if what == "artifact_enchantment":
            return bool(types & {"Artifact", "Enchantment"})
        if what in ("artifact", "artifact_sac"):
            return "Artifact" in types
        if what == "artifact_mv3":
            return "Artifact" in types and self.mv(card) == 3
        if what == "instant_sorcery":
            return bool(types & {"Instant", "Sorcery"})
        if what == "instant_sorcery_2":
            return bool(types & {"Instant", "Sorcery"}) and self.mv(card) <= 2
        if what == "enchantment":
            return "Enchantment" in types
        if "Creature" not in types:
            return False
        if what == "green_creature":
            return "G" in self.cost(card) or card == "Dryad Arbor"
        if what == "nonhuman_creature":
            return "Human" not in set(e.get("subtypes") or [])
        return True

    # -- the goal and the missing pieces ----------------------------------------------------------------------------
    def lines(self, st: _Seat) -> list[tuple[str, list[str], int]]:
        """(line, missing cards (one per unfilled slot, the first alternative), extra turns once assembled)."""
        bf, hand = st.names(), set(st.hand)
        have = bf | hand
        d = self.deck
        out: list[tuple[str, list[str], int]] = []
        if d == "sisay":
            out.append(("sisay_fetch", [] if SISAY in bf else [SISAY], 0))
        elif d == "kinnan":
            for maker, rocks in ((KINNAN, (BASALT,)), (NYX, (BASALT, GRIM))):
                miss = [] if maker in bf else [maker]
                if not any(r in bf for r in rocks):
                    miss.append(rocks[0])
                outlet = THRASIOS in bf or FINALE in hand
                out.append(("kinnan_basalt" if maker == KINNAN else "nyxbloom_monolith", miss, 0 if outlet else 1))
        elif d == "rogthras":
            thr = [] if THRASIOS in bf else [THRASIOS]
            blue = any(b in bf for b in BLUE_LANDS)
            out.append(("witness_snap_cradle", [x for x, ok in ((WITNESS, WITNESS in have), (SNAP, SNAP in hand),
                                                                 (CRADLE, CRADLE in bf), ("Island", blue)) if not ok] + thr, 0))
            out.append(("oboro_talon_cradle", [x for x, ok in ((OBORO, OBORO in bf), (TALON, TALON in have),
                                                                (CRADLE, CRADLE in bf)) if not ok] + thr, 0))
            out.append(("squirrel_vitality_shangchi",
                        [x for x, ok in ((GIRL, GIRL in bf), (VITALITY, VITALITY in bf or RITE in bf),
                                         (SHANGCHI, SHANGCHI in bf or SAMUT in bf)) if not ok] + thr, 0))
        elif d == "bluefarm":
            out.append(("oracle_consultation", [x for x in (ORACLE, CONSULT) if x not in hand], 0))
            out.append(("oracle_pact", [x for x in (ORACLE, PACT) if x not in hand], 0))
            out.append(("breach_led_brainfreeze", [x for x in (BREACH, LED, FREEZE) if x not in hand], 0))
            out.append(("breach_petal_brainfreeze", [x for x in (BREACH, PETAL, FREEZE) if x not in have], 0))
            zero = any(z in have for z in ZERO_ARTIFACTS)
            out.append(("breach_grinding_station", [x for x, ok in ((BREACH, BREACH in hand), (STATION, STATION in have),
                                                                     (LED, zero)) if not ok], 0))
        return out

    def goal(self, st: _Seat) -> tuple[str, int] | None:
        """(line, extra turns) when the deck's goal is reached now, else None."""
        d = self.deck
        bf, hand = st.names(), set(st.hand)
        if d == "sisay":
            if SISAY in bf and st.pay("{W}{U}{B}{R}{G}", ability=True, creature_ability=True, dry=True):
                return "sisay_fetch", 0
            return None
        if d == "kinnan":
            for name, miss, extra in self.lines(st):
                if not miss:
                    if extra == 0 and THRASIOS not in bf and not st.pay("{G}{G}", dry=True):
                        extra = 1                  # Finale in hand without {G}{G}
                    return name, extra
            # kinnan_dev's mana-led development: Kinnan on the battlefield with the mana for its dig ({5}{G}{U}, a
            # non-Human creature from the top five: Thrasios, Packbeast) or for Thrasios's draws runs the deck into
            # the loop or Finale (rules 1, 3 and 4: the dig is used while a piece is missing)
            if KINNAN in bf:
                if st.pay("{5}{G}{U}", ability=True, dry=True):
                    return "kinnan_dig", 1
                if THRASIOS in bf and st.pay("{4}", ability=True, dry=True):
                    return "kinnan_thrasios", 1
            return None
        if d == "rogthras":
            n = st.creatures()
            for name, miss, _ in self.lines(st):
                if miss:
                    continue
                if name == "witness_snap_cradle" and n + (0 if WITNESS in bf else 1) >= 5:
                    return name, 0
                if name == "oboro_talon_cradle" and n >= (5 if any(r in bf for r in REDUCERS) else 6):
                    return name, 0
                if name == "squirrel_vitality_shangchi":
                    return name, 0
            # rogthras's development target: the first engine piece online with Thrasios (its outlet and dig) -
            # Gaea's Cradle making three or more, or a line's own piece on the battlefield (Witness and Snap from
            # hand); the line itself still needs creatures and its other pieces (a turn later)
            if THRASIOS in bf:
                if CRADLE in bf and n >= 3:
                    return "rogthras_cradle", 1
                if any(p in bf for p in (OBORO, GIRL, VITALITY, RITE, SHANGCHI, TALON)) or \
                        (WITNESS in hand | bf and SNAP in hand):
                    return "rogthras_piece", 1
            return None
        if d == "bluefarm":
            ready = [(n, ROUTE_MANA[n] + ("{2}" if n == "breach_grinding_station" and STATION not in bf else ""))
                     for n, miss, _ in self.lines(st) if not miss]
            if not ready:
                return None
            for name, cost in ready:
                if st.pay(cost, dry=True):
                    return name, 0
            # one-shot mana for the winning turn: the rituals in hand (planner: kept for a win)
            rituals = [h for h in st.hand if h in RITUALS]
            if rituals:
                snap = st.snapshot()
                try:
                    for r in sorted(rituals, key=lambda h: RITUALS[h][0]):
                        cost, made = RITUALS[r]
                        if st.pay(cost):
                            st.hand.remove(r)
                            st.add_pool(made)
                            for name, c in ready:
                                if st.pay(c, dry=True):
                                    return name, 0
                finally:
                    st.restore(snap)
            return None
        return None

    def wanted(self, st: _Seat) -> set[str]:
        """Colours the hand's relevant cards and the uncast commanders need."""
        out: set[str] = set()
        for h in st.hand:
            if h in self.pieces or h in self.tutors or h in self.mana or h in self.bodies:
                out |= self.pips(h)
        for c in st.command:
            out |= self.pips(c)
        if self.deck == "sisay":
            out |= set(WUBRG)
        return out


# ---- one sample -----------------------------------------------------------------------------------------------------

def _land_units(plan: DeckPlan, name: str) -> set[str]:
    e = plan.entry(name)
    rules = " ".join(str(r) for r in e.get("rules") or []).lower()
    if name in ("Gemstone Caverns", "Cavern of Souls", "Talon Gates of Madara"):
        return {"C"}
    if name == CRADLE:
        return {"G"}
    if "any color" in rules or "any one color" in rules:
        return set(WUBRG)
    return set(re.findall(r"\{([WUBRGC])\}", " ".join(str(r) for r in e.get("rules") or []).replace("{T}", "")))


def _fetch_types(plan: DeckPlan, name: str) -> set[str]:
    e = plan.entry(name)
    text = " ".join(str(r) for r in e.get("rules") or [])
    if "search your library" not in text.lower() or "sacrifice" not in text.lower() or "Land" not in plan.types(name):
        return set()
    if "basic land" in text.lower():
        return set(BASIC_TYPES)
    return {t for t in BASIC_TYPES if t in text}


def _have_colours(st: _Seat) -> set[str]:
    out: set[str] = set()
    for s in R.read(st.ctx, tapped=True):
        out |= set(s.colours) - {"C"}
    return out


def _play_land(plan: DeckPlan, st: _Seat) -> None:
    lands = [h for h in st.hand if plan.is_land(h)]
    if not lands:
        return
    want = plan.wanted(st)
    have = _have_colours(st)
    need_cradle = plan.deck == "rogthras" or plan.deck == "sisay"

    def score(h: str) -> tuple:
        types = _fetch_types(plan, h)
        if types:
            cols: set[str] = set()
            for c in set(st.lib):
                if plan.is_land(c) and types & set(plan.entry(c).get("subtypes") or []):
                    cols |= _land_units(plan, c)
            tapped = False
        else:
            cols = _land_units(plan, h)
            tapped = bool(plan.entry(h).get("enters_tapped")) and "pay 2 life" not in \
                " ".join(str(r) for r in plan.entry(h).get("rules") or []).lower()
        if h == CRADLE:
            n = st.creatures()
            return (1 if need_cradle and n >= 2 else 0, n, 0, 0)
        new = len((cols - have) & want)
        return (1, new, 0 if tapped else 1, len(cols - {"C"}))
    best = max(lands, key=score)
    st.hand.remove(best)
    st.land_drop = False
    types = _fetch_types(plan, best)
    if types:
        cands = [c for c in st.lib if plan.is_land(c) and types & set(plan.entry(c).get("subtypes") or [])]
        st.gy.append(best)
        if not cands:
            return
        want, have = plan.wanted(st), _have_colours(st)
        pick = max(cands, key=lambda c: (len((_land_units(plan, c) - have) & want), len(_land_units(plan, c))))
        st.lib.remove(pick)
        st.put(pick)
        return
    tapped = bool(plan.entry(best).get("enters_tapped")) and "pay 2 life" not in \
        " ".join(str(r) for r in plan.entry(best).get("rules") or []).lower()
    st.put(best, tapped=tapped)


def _spare(plan: DeckPlan, st: _Seat, keep: set[str]) -> str | None:
    """The least useful nonland, nonartifact card of colour in hand (a Chrome Mox imprint): interaction first."""
    cands = [h for h in st.hand if not plan.is_land(h) and "Artifact" not in plan.types(h) and (K.of(plan.entry(h)).colours if parts.on("card_facts") else plan.pips(h))
             and h not in keep]
    if not cands:
        return None

    def rank(h: str) -> tuple:
        rel = h in plan.pieces or h in plan.tutors
        return (rel, h in plan.mana or h in plan.bodies, plan.mv(h))
    return min(cands, key=rank)


def _cast(plan: DeckPlan, st: _Seat, name: str, *, x: int = 0, from_command: bool = False) -> bool:
    cost = plan.cost(name)
    e = plan.entry(name)
    legendary = "Legendary" in (e.get("supertypes") or [])
    rules = None
    if name == "Mox Diamond":
        lands = [h for h in st.hand if plan.is_land(h)]
        if not lands:
            return False
    if name == "Chrome Mox":
        pitch = _spare(plan, st, set())
        if pitch is None:
            return False
    if not st.pay(cost, x=x, legendary=legendary):
        return False
    if from_command:
        st.command.remove(name)
    else:
        st.hand.remove(name)
    if name == "Mox Diamond":
        lands = [h for h in st.hand if plan.is_land(h)]
        worst = min(lands, key=lambda h: (h != CRADLE or st.creatures() < 2, len(_land_units(plan, h) - {"C"})))
        st.hand.remove(worst)
        st.gy.append(worst)
    if name == "Chrome Mox":
        pitch = _spare(plan, st, set())
        if pitch is None:
            st.gy.append(name)
            return True
        st.hand.remove(pitch)
        rules = list(e.get("rules") or []) + [f"[Imprinted card - {pitch}]"]
    types = e.get("types") or []
    if set(types) & {"Artifact", "Creature", "Enchantment", "Planeswalker", "Land"}:
        st.put(name, rules=rules)
    else:
        st.gy.append(name)
    return True


def _tutor_target(plan: DeckPlan, st: _Seat, tutor: str) -> str | None:
    lines = sorted(plan.lines(st), key=lambda l: (len(l[1]), l[2]))
    lib = set(st.lib)
    for _, miss, _ in lines:
        for m in miss:
            cands = [m]
            if m == "Island":
                cands = [b for b in BLUE_LANDS if b in lib]
            for c in cands:
                if c in lib and plan.finds(tutor, c):
                    return c
    return None


def _use_tutor(plan: DeckPlan, st: _Seat, tutor: str) -> bool:
    target = _tutor_target(plan, st, tutor)
    if target is None:
        return False
    second = None
    dest, what = plan.tutors[tutor]
    if what == "artifact_sac" and not any("Artifact" in plan.types(q.name) for q in st.bf):
        return False
    if tutor == "Diabolic Intent" and not st.creatures():
        return False
    if tutor == "Crop Rotation" and not any(q.is_land for q in st.bf):
        return False
    x = plan.mv(target) if tutor in X_TUTORS else 0
    if not _cast(plan, st, tutor, x=x):
        return False
    st.lib.remove(target)
    if tutor == "Gifts Ungiven":
        # Gifts names four; in goldfish the two pieces of the nearest route come to hand
        st.hand.append(target)
        second = _tutor_target(plan, st, tutor)
        st.hand.remove(target)
        if second is not None and second != target:
            st.lib.remove(second)
            st.hand.append(second)
    if dest == "battlefield":
        st.put(target)
    elif dest == "top":
        st.lib.insert(0, target)
    else:
        st.hand.append(target)
    return True


def _main_phase(plan: DeckPlan, st: _Seat) -> tuple[str, int] | None:
    for _ in range(MAX_ACTIONS):
        g = plan.goal(st)
        if g is not None:
            return g
        if not _act(plan, st):
            break
    return plan.goal(st)


def _act(plan: DeckPlan, st: _Seat) -> bool:
    """One development action in the deck planner's order; False when nothing more is worth casting."""
    d = plan.deck
    bf = st.names()
    # 1. the free and engine commanders (Sisay, Kinnan, Rograkh, Thrasios; BlueFarm: Tymna for her draws later)
    order = {"sisay": [SISAY], "kinnan": [KINNAN], "rogthras": [ROGRAKH, THRASIOS], "bluefarm": []}.get(d, [])
    for c in order:
        if c in st.command and _cast(plan, st, c, from_command=True):
            return True
    # 2. free mana (moxen, Lotus Petal kept for the goal turn)
    for h in sorted(set(st.hand)):
        if h in plan.mana and plan.mv(h) == 0 and h != "Lotus Petal" and _cast(plan, st, h):
            return True
    # 3. the plan's own pieces in hand that go onto the battlefield
    for h in sorted(set(st.hand)) if d != "bluefarm" else ():   # BlueFarm's routes start from the hand
        if h in plan.pieces and h not in bf and plan.cost(h) and set(plan.types(h)) & {"Artifact", "Creature", "Enchantment"}:
            if d == "rogthras" and h in (WITNESS,):
                continue                          # Witness is cast by the loop (from hand)
            if d == "kinnan" and h == FINALE:
                continue
            if _cast(plan, st, h):
                return True
    # 4. a tutor for the nearest missing piece
    for h in sorted(set(st.hand)):
        if h in plan.tutors and _use_tutor(plan, st, h):
            return True
    # 5. permanent mana, cheapest first
    for h in sorted(set(st.hand), key=lambda h: (plan.mv(h), h)):
        if h in plan.mana and h != "Lotus Petal" and _cast(plan, st, h):
            return True
    # 6. bodies for creature-count lines
    for h in sorted(set(st.hand), key=lambda h: (plan.mv(h), h)):
        if h in plan.bodies and h not in plan.mana and _cast(plan, st, h):
            return True
    # 7. draws that work in goldfish: Thrasios with four spare mana; Necropotence (BlueFarm)
    if d == "bluefarm" and NECRO in st.hand and _cast(plan, st, NECRO):
        return True
    if d == "bluefarm" and ADNAUS in st.hand and st.pay("{3}{B}{B}", dry=True):
        _cast(plan, st, ADNAUS)
        st.draw(10)
        return True
    for h in sorted(set(st.hand)):
        if h in DRAW_ENGINES and h in plan.cards and _cast(plan, st, h):
            st.engines[h] = DRAW_ENGINES[h]
            return True
    if THRASIOS in bf and st.pay("{4}", dry=True):
        st.pay("{4}")
        st.draw(1)
        return True
    return False


def _distance(plan: DeckPlan, st: _Seat) -> int:
    lines = plan.lines(st)
    return min((len(m) for _, m, _ in lines), default=3)


def _sample(plan: DeckPlan, hand: list[str], library: list[str], on_play: bool,
            horizon: int, start: Iterable[Any] = (), seat: list | None = None) -> tuple[float, str, bool]:
    st = _Seat(plan, hand, library, on_play)
    if seat is not None:
        seat.append(st)
    for x in start:                                # what is on the battlefield already; (Mox, card) names the card it was given
        name, given = x if isinstance(x, tuple) else (x, None)
        if name in st.command:
            st.command.remove(name)
        rules = [*(plan.entry(name).get("rules") or []), f"[Imprinted card - {given}]"] if given and name == "Chrome Mox" else None
        st.put(name, rules=rules, counters={"luck": 1} if name == "Gemstone Caverns" else None)
    if "Gemstone Caverns" in st.hand and not on_play:
        # it begins the game on the battlefield (any colour) for the least useful card; not for a piece or a tutor
        rest = list(st.hand)
        rest.remove("Gemstone Caverns")
        lands = sum(1 for h in rest if plan.is_land(h))

        def use(h: str) -> tuple:
            if h in plan.pieces or h in plan.tutors:
                return (4, plan.mv(h))
            if plan.is_land(h):
                return (0 if lands > 3 else 3, 0)
            if h in plan.mana or h in plan.bodies or h in DRAW_ENGINES:
                return (2, -plan.mv(h))
            return (1, 0)                          # interaction: worth nothing in goldfish
        spare = min(rest, key=use) if rest else None
        if spare is None or use(spare)[0] < 4:
            st.hand.remove("Gemstone Caverns")
            st.put("Gemstone Caverns", counters={"luck": 1})
            if spare is not None:
                st.hand.remove(spare)
    for t in range(1, horizon + 1):
        st.turn = t
        st.view.turn = t
        st.pool = None
        st.land_drop = True
        for q in list(st.bf):
            q.summoning_sick = False
            if not any("doesn't untap during your untap step" in str(r) for r in q.rules):
                q.tapped = False
        st.draw(1 + st.extra_draws)
        st.extra_draws = 0
        _play_land(plan, st)
        g = _main_phase(plan, st)
        if g is not None:
            return float(t + g[1]), g[0], True
        if NECRO in st.names():
            k = max(0, min(10, st.life - 20))
            st.extra_draws, st.life = k, st.life - k
        for e in list(st.engines):
            if st.engines[e] > 0 and e in st.names():
                st.extra_draws += 1
                st.engines[e] -= 1
    return float(horizon + 1) + 0.5 * _distance(plan, st), "", False


def library_of(plan: DeckPlan, hand: Iterable[str]) -> list[str]:
    lib = list(plan.cards)
    for h in hand:
        if h in lib:
            lib.remove(h)
    return sorted(lib)


def hand_turns(plan: DeckPlan, hand: Iterable[str], on_play: bool = False, mode: str = "goldfish",
               samples: int = SAMPLES, horizon: int | None = None, library: list[str] | None = None,
               salt: str = "", line: float | None = None, start: Iterable[Any] = (), deal: str | None = None) -> Estimate:
    """The expected own turn at which this hand reaches the deck's first engine or win line (see the module
    docstring). ``mode`` is 'goldfish' (interaction worth nothing); other modes are not modelled here.
    With ``line`` the question is only which side of it the hand is on: sampling stops, checked every SAMPLES, once the
    mean is four standard errors away. ``start`` is what stands on our battlefield before the first turn, and hands with one ``deal``
    are played over the same draws, so that two of them can be compared closely."""
    hand = list(hand)
    horizon = horizon or HORIZONS.get(plan.deck, HORIZON)
    lib = library_of(plan, hand) if library is None else sorted(library)
    rng = _Shuffler(_seed(hand if deal is None else [deal], plan.deck + salt))
    firsts: list[float] = []
    goals: dict[str, int] = {}
    hits = 0
    for _ in range(samples):
        order = list(lib)
        rng.shuffle(order)
        t, g, ok = _sample(plan, hand, order, on_play, horizon, start)
        firsts.append(t)
        if ok:
            hits += 1
            goals[g] = goals.get(g, 0) + 1
        n = len(firsts)
        if line is not None and n % SAMPLES == 0:
            mean = sum(firsts) / n
            if abs(mean - line) > 4 * (sum((x - mean) ** 2 for x in firsts) / (n - 1) / n) ** 0.5:
                break
    samples = len(firsts)
    exp = sum(firsts) / len(firsts) if firsts else float(horizon + 1)
    goal = max(goals, key=goals.get) if goals else ""
    reason = (f"{plan.deck} plan: expected turn {exp:.2f} to " + (goal or "no goal") +
              f" ({hits}/{samples} samples by turn {horizon})")
    return Estimate(round(exp, 3), hits / max(1, samples), reason, goal, firsts)


@dataclass
class Hand:
    """One of the hands ``compare`` plays: ``less``, the card it lacks beside the hand named ``of``; ``drawn``, the card it has more, which is not drawn again."""
    cards: list[str]
    start: Iterable[Any] = ()
    of: str | None = None
    less: str = ""
    drawn: str = ""


def compare(plan: DeckPlan, hands: dict[str, Hand], library: list[str], deal: str, samples: int, until: float = float("inf")) -> tuple[dict[str, float], int]:
    """``hand_turns`` for several hands at once, over the same draws: (the expected turn of each, how many draws each was played over). Where the hand with a
    card never used it, the hand without that card played the same game, and it is not played again. ``until``: the count of work (work.py) after which
    no further draw is begun, so that every hand has met the same ones."""
    lib, rng, horizon = sorted(library), _Shuffler(_seed([deal], plan.deck)), HORIZONS.get(plan.deck, HORIZON)
    total, done = dict.fromkeys(hands, 0.0), 0
    while done < samples and work.NOW.spent < until:
        order, left, turn = list(lib), {}, {}
        rng.shuffle(order)
        for key, h in hands.items():
            seat: list = []
            if h.of is not None and left[h.of].count(h.less) >= hands[h.of].cards.count(h.less):
                turn[key] = turn[h.of]
                continue
            draws = order
            if h.drawn in order:
                draws = list(order)
                draws[draws.index(h.drawn)] = draws[-1]
                draws.pop()
            turn[key] = _sample(plan, h.cards, draws, False, horizon, h.start, seat)[0]
            left[key] = seat[0].hand
        for key, t in turn.items():
            total[key] += t
        done += 1
    return {key: round(t / done, 3) if done else 0.0 for key, t in total.items()}, done


def bottom(plan: DeckPlan, hand: Iterable[str], k: int = 1, on_play: bool = False, **kw: Any) -> list[str]:
    """The London mulligan's bottom: k cards, one at a time, each the card whose removal leaves the earliest
    expected turn (ties: the card of least use to the plan, then the dearer card). Same evaluation as the keep."""
    cur = list(hand)
    out: list[str] = []
    lib = library_of(plan, hand)
    for _ in range(k):
        best = None
        for c in sorted(set(cur)):
            rest = list(cur)
            rest.remove(c)
            est = hand_turns(plan, rest, on_play, library=lib, **kw)
            useful = c in plan.pieces or c in plan.tutors or c in plan.mana or plan.is_land(c)
            key = (est.turn, useful, -plan.mv(c), c)
            if best is None or key < best[0]:
                best = (key, c)
        out.append(best[1])
        cur.remove(best[1])
    return out


# ---- the calibrated mulligan values ---------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _table_file() -> dict:
    try:
        return json.loads(TABLE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def table() -> dict[str, dict[str, float]]:
    return _table_file().get("values", {})


def card_cost(deck: str) -> float:
    """Turns per card under seven the deck's table was calibrated with (CARD_COST when it does not say)."""
    return float(((_table_file().get("detail") or {}).get(deck) or {}).get("card", CARD_COST))


def mulligan_value(deck: str, n: int, free: bool) -> float | None:
    """The expected turn of mulliganing a hand of n cards: the free seven goes to the paid seven, the paid seven to
    six, six to five, five to four."""
    vals = table().get(deck) or {}
    key = "paid7" if (free and n == 7) else str(n - 1)
    v = vals.get(key)
    return float(v) if v is not None else None


_PLANS: dict[tuple, DeckPlan] = {}


def plan_for(catalogue: Any, cards: Iterable[str], commanders: Iterable[str]) -> DeckPlan:
    key = (id(catalogue), tuple(sorted(cards)), tuple(commanders))
    p = _PLANS.get(key)
    if p is None:
        p = DeckPlan(catalogue, cards, commanders)
        _PLANS[key] = p
    return p


# ---- the decisions --------------------------------------------------------------------------------------------------

@dataclass
class KeepVerdict:
    mulligan: bool
    why: str
    level: str
    estimate: Estimate | None = None
    value: float | None = None          # the mulligan's expected turn (the table)


FREE_MARGIN = 1.0       # csi_keep_plan_margin_free: the free seven's margin (see decide)


def decide(plan: DeckPlan, hand: list[str], free: bool, *, floor: int = 4, margin: float = 0.25,
           on_play: bool = False, free_margin: float | None = FREE_MARGIN) -> KeepVerdict | None:
    """Keep when the hand's expected turn is no later than the mulligan's (the calibrated table) plus ``margin``.
    A hand of ``floor`` cards or fewer is kept. Without a table entry the hand is kept (and the reason says so).
    (None is reserved for a prompt the plan leaves to keep.py; no deck does today.)"""
    n = len(hand)
    if n <= floor:
        return KeepVerdict(False, f"keep: {n} cards is the floor ({floor})", "floor")
    if plan.deck in NEW_DECKS and mulligan_value(plan.deck, n, free) is None:
        return None             # no calibrated table for this deck yet: keep.py's rules decide
    # keep.py's no-land floor stays (a hand with no land, or five cards with no mana at all, goes back): the
    # simulation's capped horizon makes a landless hand's slow draws look better than they are
    try:
        from .keep import KeepRule
        kr = KeepRule(plan.cat, plan.cards + plan.commanders, plan.commanders).decide(hand, free)
    except Exception:  # noqa: BLE001 - the plan still decides
        kr = None
    if kr is not None and kr.mulligan and kr.level in ("no-land", "no-mana"):
        return KeepVerdict(True, f"mulligan: {kr.why} (keep.py's no-land floor)", kr.level)
    if plan.deck == "rogthras" and not free and n == 7:
        lands = sum(1 for h in hand if plan.is_land(h))
        bodies = sum(1 for h in hand if h in plan.bodies)
        if lands >= 3 and bodies >= 2:
            # rogthras's Cradle lines are built from cheap bodies, which the plan's horizon undervalues against a
            # paid mulligan's card: tp-b10m1 fresh-01 won on turn 7 from such a paid seven (Tropical Island, two
            # fetches, Badgermole Cub, Faerie Mastermind) that the plan rated 7.45 against 5.41 (MK review)
            return KeepVerdict(False, f"keep: paid seven with {lands} lands and {bodies} cheap creatures "
                                      "(rogthras's Cradle bodies)", "rogthras-bodies")
    if n == floor + 1:
        # the table's V(floor) keeps every random four-card hand and CARD_COST is linear: a four-card hand's real
        # handicap is larger, so a five-card hand with land goes to four only by the no-land floor above
        return KeepVerdict(False, f"keep: {n} cards with land (a mulligan to {floor} only for no land)", "floor")
    v = mulligan_value(plan.deck, n, free)
    seven = free and n == 7
    est = hand_turns(plan, hand, on_play, samples=FREE_SAMPLES if seven else SAMPLES,
                     line=v + (margin if free_margin is None else free_margin) if seven and v is not None else None)
    cost = card_cost(plan.deck) * (7 - n)
    if cost:
        # the goal is a first engine: the cards the win still needs after it are worth something (the table counts
        # them the same way)
        est = Estimate(round(est.turn + cost, 3), est.confidence,
                       est.reason + f" + {cost:.2f} for {7 - n} card(s) fewer than seven", est.goal, est.firsts)
    if free and n == 7 and free_margin is not None:
        # the free seven: the estimate's noise (20 samples, a pessimistic simulator: BlueFarm ~7.6 against a real
        # median of 4) makes a small margin throw back average sevens - tr-r09mkb doubled Sisay's mulligans
        # (14 -> 32) and BlueFarm's (11 -> 18) on the free seven; a free mulligan needs a clearly worse hand
        margin = free_margin
    nxt = "the paid seven" if (free and n == 7) else f"{n - 1} cards"
    if v is None:
        return KeepVerdict(False, f"keep: {est.reason}; no calibrated mulligan value for {plan.deck}", "plan-no-table",
                           est, None)
    if est.turn > v + margin:
        return KeepVerdict(True, f"mulligan: {est.reason}, later than a mulligan to {nxt} ({v:.2f} + {margin:g})",
                           "plan", est, v)
    return KeepVerdict(False, f"keep: {est.reason}, no later than a mulligan to {nxt} ({v:.2f} + {margin:g})",
                       "plan", est, v)


BOTTOM_RE = re.compile(r"^select a card \((\d+) more\) to put on the bottom of your library", re.I)


def bottom_count(message: str) -> int:
    m = BOTTOM_RE.match(message or "")
    return int(m.group(1)) if m else 0
