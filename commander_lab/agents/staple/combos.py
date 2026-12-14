"""Deck-independent staple combinations (brief sections 4, 9 and 11).

CCA-001's ``data/cedh/lines.toml`` holds *executable*, deck-specific lines for the four benchmark lists; the win
planner owns their execution. This table is the deck-independent knowledge a card adviser needs to recognise
the same combinations in any deck, on either side of the table:

* on our side, to decide whether a piece is worth reserving (only when the deck actually holds the partner
  pieces: our decklist is ours to know) and whether the combination is assembled;
* on an opponent's side, to grade a public permanent as ``imminent`` only from pieces we can SEE (never from
  assumed hidden cards).

Ids reuse Commander Spellbook naming where a line was found there; ``csb`` is left empty otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class StapleCombo:
    id: str
    pieces: tuple[str, ...]            # all required (alternatives are listed as separate combos)
    outcome: str                       # win | infinite_mana | infinite_draw | lock | engine
    mana: str = ""                     # mana needed beyond the pieces' own costs, if any
    zones: tuple[str, ...] = ()        # where each piece must be: battlefield | hand | graveyard | stack | any
    needs: tuple[str, ...] = ()        # further requirements in words: "outlet", "artifact untapper", ...
    csb: str = ""
    notes: str = ""
    interrupt: tuple[str, ...] = field(default=())   # how to break it: "counter Oracle", "remove Breach", ...


COMBOS: tuple[StapleCombo, ...] = (
    StapleCombo("oracle_consultation", ("Thassa's Oracle", "Demonic Consultation"), "win",
                zones=("hand", "hand"), csb="",
                notes="Consultation names a card not in the library (exiles it all) in response to Oracle's ETB "
                      "trigger, or before casting Oracle with devotion >= 0.",
                interrupt=("counter Oracle", "counter Consultation", "stifle the Oracle trigger",
                           "remove Oracle in response to its trigger")),
    StapleCombo("oracle_pact", ("Thassa's Oracle", "Tainted Pact"), "win", zones=("hand", "hand"),
                notes="Tainted Pact exiles until a duplicate name; singleton decks exile everything.",
                interrupt=("counter Oracle", "counter Tainted Pact")),
    StapleCombo("breach_led_brainfreeze", ("Underworld Breach", "Lion's Eye Diamond", "Brain Freeze"), "win",
                zones=("battlefield", "battlefield", "any"),
                notes="LED for mana, escape LED and Brain Freeze repeatedly; mills every opponent (storm).",
                interrupt=("remove Breach", "counter Breach", "graveyard hate in response to LED")),
    StapleCombo("breach_led_wheel", ("Underworld Breach", "Lion's Eye Diamond", "Wheel of Fortune"), "infinite_draw",
                zones=("battlefield", "battlefield", "any"),
                interrupt=("remove Breach", "graveyard hate")),
    StapleCombo("kitten_dockside", ("Displacer Kitten", "Dockside Extortionist"), "engine",
                zones=("battlefield", "battlefield"), needs=("cheap noncreature spells; opponents with artifacts/enchantments",),
                notes="Each noncreature spell blinks Dockside for more Treasure than the spell cost.",
                interrupt=("remove Kitten", "remove Dockside in response to the blink")),
    StapleCombo("seedborn_kinnan", ("Seedborn Muse", "Kinnan, Bonder Prodigy"), "engine",
                zones=("battlefield", "battlefield"),
                notes="Kinnan's untap plus a Muse untap on every opponent's turn: mana engine on each turn.",
                interrupt=("remove Seedborn Muse",)),
    StapleCombo("seedborn_selvala", ("Seedborn Muse", "Selvala, Heart of the Wilds"), "engine",
                zones=("battlefield", "battlefield"), interrupt=("remove Seedborn Muse",)),
    StapleCombo("floodcaller_birds", ("Valley Floodcaller", "Birds of Paradise"), "engine",
                zones=("battlefield", "battlefield"),
                notes="Each noncreature spell untaps the Bird: a mana engine with cheap spells.",
                interrupt=("remove Valley Floodcaller",)),
    StapleCombo("breach_led_oracle", ("Underworld Breach", "Lion's Eye Diamond", "Thassa's Oracle"), "engine",
                zones=("battlefield", "battlefield", "any"),
                notes="Escape and crack LED to fill the graveyard, then finish with Oracle once the library is low.",
                interrupt=("remove Breach", "graveyard hate")),
    StapleCombo("kinnan_basalt", ("Kinnan, Bonder Prodigy", "Basalt Monolith"), "infinite_mana",
                zones=("battlefield", "battlefield"), needs=("a mana outlet (Kinnan's ability, Thrasios, X spell)",),
                interrupt=("remove Kinnan", "remove Basalt Monolith", "Collector Ouphe / Null Rod")),
    StapleCombo("kinnan_grim", ("Kinnan, Bonder Prodigy", "Grim Monolith", "Power Artifact"), "infinite_mana",
                zones=("battlefield", "battlefield", "battlefield")),
    StapleCombo("basalt_rings", ("Basalt Monolith", "Rings of Brighthearth"), "infinite_mana",
                zones=("battlefield", "battlefield"), mana="{2}",
                interrupt=("remove either", "Stifle the copy")),
    StapleCombo("basalt_forsaken", ("Basalt Monolith", "Forsaken Monument"), "infinite_mana",
                zones=("battlefield", "battlefield")),
    StapleCombo("grim_power_artifact", ("Grim Monolith", "Power Artifact"), "infinite_mana",
                zones=("battlefield", "battlefield")),
    StapleCombo("basalt_power_artifact", ("Basalt Monolith", "Power Artifact"), "infinite_mana",
                zones=("battlefield", "battlefield")),
    StapleCombo("dramatic_scepter", ("Dramatic Reversal", "Isochron Scepter"), "infinite_mana",
                zones=("any", "battlefield"), needs=("3+ mana from nonland permanents",),
                interrupt=("remove Isochron Scepter", "counter Dramatic Reversal before it is imprinted")),
    StapleCombo("dockside_sabertooth", ("Dockside Extortionist", "Temur Sabertooth"), "infinite_mana",
                zones=("battlefield", "battlefield"), needs=("opponents control 5+ artifacts/enchantments",)),
    StapleCombo("heliod_ballista", ("Heliod, Sun-Crowned", "Walking Ballista"), "win",
                zones=("battlefield", "any"), mana="{1}{W}"),
    StapleCombo("food_chain_eternal", ("Food Chain", "Eternal Scourge"), "infinite_mana",
                zones=("battlefield", "any")),
    StapleCombo("food_chain_squee", ("Food Chain", "Squee, the Immortal"), "infinite_mana",
                zones=("battlefield", "any")),
    StapleCombo("dualcaster_twinflame", ("Dualcaster Mage", "Twinflame"), "win", zones=("hand", "hand"),
                notes="Infinite hasty Dualcaster tokens."),
    StapleCombo("dualcaster_ghostly", ("Dualcaster Mage", "Ghostly Flicker"), "engine", zones=("hand", "hand")),
    StapleCombo("niv_curiosity", ("Niv-Mizzet, Parun", "Curiosity"), "win", zones=("battlefield", "any")),
    StapleCombo("hullbreaker_rock", ("Hullbreaker Horror", "Sol Ring"), "infinite_mana",
                zones=("battlefield", "battlefield"), notes="Any rock making more than it costs."),
    StapleCombo("bomberman", ("Auriok Salvagers", "Lion's Eye Diamond"), "infinite_mana",
                zones=("battlefield", "battlefield")),
    StapleCombo("ad_nauseam_angels_grace", ("Ad Nauseam", "Angel's Grace"), "engine", zones=("hand", "hand"),
                notes="Draw the deck safely; finish with Oracle or Brain Freeze."),
    StapleCombo("doomsday_oracle", ("Doomsday", "Thassa's Oracle"), "win", zones=("hand", "any")),
    StapleCombo("worldgorger_animate", ("Worldgorger Dragon", "Animate Dead"), "infinite_mana",
                zones=("graveyard", "hand")),
    StapleCombo("hermit_druid_oracle", ("Hermit Druid", "Thassa's Oracle"), "win", zones=("battlefield", "any"),
                notes="No basics: mills the deck; Oracle flashed back or reanimated."),
    StapleCombo("displacer_kiki", ("Kiki-Jiki, Mirror Breaker", "Zealous Conscripts"), "win",
                zones=("battlefield", "any")),
    StapleCombo("splinter_twin_pestermite", ("Kiki-Jiki, Mirror Breaker", "Pestermite"), "win",
                zones=("battlefield", "any")),
    StapleCombo("chatterstorm_squirrel", ("Chatterstorm", "The Unbeatable Squirrel Girl"), "win",
                zones=("any", "battlefield")),
)

BY_PIECE: dict[str, tuple[StapleCombo, ...]] = {}
for _c in COMBOS:
    for _p in _c.pieces:
        BY_PIECE[_p] = BY_PIECE.get(_p, ()) + (_c,)


def combos_with(name: str) -> tuple[StapleCombo, ...]:
    return BY_PIECE.get(name, ())


def possible_in_deck(name: str, deck_cards: set[str]) -> list[StapleCombo]:
    """Combinations using ``name`` whose every other piece is in our own decklist."""
    return [c for c in combos_with(name) if all(p == name or p in deck_cards for p in c.pieces)]


def visible_progress(combo: StapleCombo, visible: set[str]) -> tuple[int, list[str]]:
    """How many pieces are visible (in the given set) and which are not. Never assumes hidden pieces."""
    missing = [p for p in combo.pieces if p not in visible]
    return len(combo.pieces) - len(missing), missing
