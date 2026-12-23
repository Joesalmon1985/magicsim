"""CSI-001 card knowledge: one entry for every card in the adviser registry (brief section 3).

The registry is the union of the Blue Farm list (both commanders and every land) and every card SCS-001 covers,
deduplicated. Each entry names the card's *adviser* (advisers.py), the knowledge *layer* it belongs to (brief
section 21) and the per-card parameters the adviser and the planner's action model read. Costs, types and colours
come from the lab catalogue at run time; nothing here alters a card's rules.

Layers:
  universal    Magic knowledge any deck can reuse (lands, mana rocks, card draw)
  competitive  cEDH staples (fast mana, tutors, free counters, stax)
  card         bespoke intelligence for one card's unusual rules (Lion's Eye Diamond, Gifts Ungiven)
  deck         deck-specific combination knowledge (routes.py); a card whose value is mostly a Blue Farm route

Planner effect kinds (``fx``), read by model.py:
  land, fetch, rock, mox_chrome, mox_diamond, mox_opal, petal, led, guide, ritual, ritual_cabal, ritual_culling,
  rain_of_filth, tutor, oracle, oracle_partner, breach, brain_freeze, wheel, draw, necro, ad_nauseam, borne,
  flash_creature, photo, none
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Knowledge:
    name: str
    adviser: str
    layer: str
    fx: str = "none"
    params: dict[str, Any] = field(default_factory=dict)
    in_deck: bool = True
    summary: str = ""


# basic land types of each dual (Blue Farm has no basics; fetches find these)
DUAL_TYPES = {
    "Badlands": ("Swamp", "Mountain"), "Plateau": ("Mountain", "Plains"), "Scrubland": ("Plains", "Swamp"),
    "Tundra": ("Plains", "Island"), "Underground Sea": ("Island", "Swamp"), "Volcanic Island": ("Island", "Mountain"),
    "Watery Grave": ("Island", "Swamp"), "Tropical Island": ("Forest", "Island"),
    # Kinnan's fetchable lands
    "Breeding Pool": ("Forest", "Island"), "Forest": ("Forest",), "Island": ("Island",),
    # the turbo lists' (turbo.KNOWN)
    "Blood Crypt": ("Swamp", "Mountain"), "Steam Vents": ("Island", "Mountain"),
}
_GREEN_LANDS = ("Tropical Island", "Breeding Pool", "Forest", "Island")     # Kinnan's, not Blue Farm's
_TURBO_LANDS = ("Blood Crypt", "Steam Vents")
TYPE_COLOUR = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}
FETCH_TYPES = {
    "Arid Mesa": ("Mountain", "Plains"), "Bloodstained Mire": ("Swamp", "Mountain"),
    "Flooded Strand": ("Plains", "Island"), "Marsh Flats": ("Plains", "Swamp"),
    "Misty Rainforest": ("Forest", "Island"), "Polluted Delta": ("Island", "Swamp"),
    "Scalding Tarn": ("Island", "Mountain"), "Verdant Catacombs": ("Swamp", "Forest"),
    "Windswept Heath": ("Forest", "Plains"), "Wooded Foothills": ("Mountain", "Forest"),
}


def _k(name: str, adviser: str, layer: str, fx: str = "none", summary: str = "", in_deck: bool = True,
       **params: Any) -> Knowledge:
    return Knowledge(name, adviser, layer, fx, dict(params), in_deck, summary)


def _blue_farm() -> list[Knowledge]:
    out = [
        # commanders
        _k("Kraum, Ludevic's Opus", "commander", "card", "none", "commander: hasty flyer, draws off opponents' second "
           "spells (idle against inert seats)", engine="opponent_second_spell"),
        _k("Tymna the Weaver", "commander", "card", "none", "commander: lifelink, draws per opponent hit in combat",
           engine="combat_draw"),
        # lands
        *[_k(n, "dual_land", "universal", "land", f"dual land ({'/'.join(t)})",
             colours="".join(TYPE_COLOUR[x] for x in t), types=t) for n, t in DUAL_TYPES.items() if n not in _GREEN_LANDS + _TURBO_LANDS],
        *[_k(n, "fetch_land", "universal", "fetch", f"fetch land ({'/'.join(t)})", finds=t)
          for n, t in FETCH_TYPES.items() if n != "Wooded Foothills"],
        _k("City of Brass", "utility_land", "universal", "land", "any colour, 1 damage", colours="WUBRG", pain=1),
        _k("Mana Confluence", "utility_land", "universal", "land", "any colour, 1 life", colours="WUBRG", pain=1),
        _k("Command Tower", "utility_land", "universal", "land", "commander colours", colours="WUBR"),
        _k("Exotic Orchard", "utility_land", "universal", "land", "colours opponents' lands could make",
           colours="opponents"),
        _k("Gemstone Caverns", "utility_land", "card", "land", "opening-hand luck counter: any colour; else {C}",
           colours="C", luck="WUBRG"),
        _k("Cavern of Souls", "utility_land", "card", "land", "{C}; any colour for the named creature type",
           colours="C", creature_colours="WUBRG"),
        _k("Mistrise Village", "utility_land", "universal", "land", "{U}; tapped without a Mountain/Forest",
           colours="U", tapped_unless=("Mountain", "Forest")),
        _k("Starting Town", "utility_land", "universal", "land", "{C}, or any colour for 1 life; untapped turns 1-3",
           colours="WUBRG", pain=1, free_c=1, untapped_turns=3),
        _k("City of Traitors", "utility_land", "competitive", "land", "{C}{C}; sacrificed by a later land drop",
           colours="C", amount=2),
        _k("Ancient Tomb", "utility_land", "competitive", "land", "{C}{C} for 2 damage", colours="C", amount=2,
           pain=2),
        _k("Otawara, Soaring City", "utility_land", "universal", "land", "{U}; channel: bounce", colours="U"),
        # fast mana
        _k("Sol Ring", "mana_rock", "competitive", "rock", "{1}: {C}{C}", colours="C", amount=2),
        _k("Mana Vault", "mana_rock", "competitive", "rock", "{1}: {C}{C}{C}, does not untap", colours="C",
           amount=3, once=True),
        _k("Arcane Signet", "mana_rock", "universal", "rock", "{2}: one commander colour", colours="WUBR", amount=1),
        _k("Fellwar Stone", "mana_rock", "universal", "rock", "{2}: a colour opponents' lands could make",
           colours="opponents", amount=1),
        _k("Chrome Mox", "mox", "competitive", "mox_chrome", "{0}, imprint a nonland card from hand: its colours"),
        _k("Mox Diamond", "mox", "competitive", "mox_diamond", "{0}, discard a land: any colour"),
        _k("Mox Opal", "mox", "competitive", "mox_opal", "{0}, metalcraft: any colour"),
        _k("Lotus Petal", "one_shot_mana", "competitive", "petal", "{0}, sacrifice: one mana of any colour"),
        _k("Lion's Eye Diamond", "lions_eye_diamond", "card", "led", "{0}, sacrifice and discard the hand: three "
           "mana of one colour; Breach fuel and engine"),
        _k("Simian Spirit Guide", "spirit_guide", "competitive", "guide", "exile from hand: {R}", colour="R"),
        _k("Dark Ritual", "ritual", "competitive", "ritual", "{B}: {B}{B}{B}", gives="BBB"),
        _k("Cabal Ritual", "ritual", "competitive", "ritual_cabal", "{1}{B}: {B}{B}{B}, five with threshold",
           gives="BBB", threshold="BBBBB"),
        _k("Rite of Flame", "ritual", "competitive", "ritual", "{R}: {R}{R}", gives="RR"),
        _k("Culling the Weak", "ritual", "competitive", "ritual_culling", "{B}, sacrifice a creature: {B}{B}{B}{B}",
           gives="BBBB"),
        _k("Rain of Filth", "ritual", "card", "rain_of_filth", "{B}: each land can be sacrificed for {B}"),
        _k("Smothering Tithe", "treasure_engine", "competitive", "none", "a Treasure per opponent draw unless they "
           "pay {2}: the model counts the observed rate (inert seats never pay: 3 a round, 21 per Wheel)",
           trigger="opponent_draw"),
        _k("Gleaming Splendor", "treasure_engine", "competitive", "none", "treasure off opponents' second draw",
           trigger="opponent_second_draw"),
        _k("Lotho, Corrupt Shirriff", "treasure_engine", "competitive", "none", "treasure off second spells",
           trigger="second_spell"),
        _k("Tataru Taru", "treasure_engine", "competitive", "draw", "draws a card on entry; treasure off "
           "opponents' off-turn draws", draws=1, trigger="opponent_offturn_draw"),
        _k("Professional Face-Breaker", "treasure_engine", "competitive", "none", "treasure off combat damage",
           trigger="combat_damage"),
        # tutors
        _k("Demonic Tutor", "tutor", "competitive", "tutor", "any card to hand", kind="direct", speed="sorcery"),
        _k("Vampiric Tutor", "tutor", "competitive", "tutor", "any card on top, 2 life", kind="top",
           speed="instant", life=2),
        _k("Imperial Seal", "tutor", "competitive", "tutor", "any card on top, 2 life", kind="top", speed="sorcery",
           life=2),
        _k("Enlightened Tutor", "tutor", "competitive", "tutor", "artifact or enchantment on top", kind="top",
           speed="instant", restrict=("Artifact", "Enchantment")),
        _k("Gamble", "tutor", "card", "tutor", "any card to hand, then discard a random card", kind="random",
           speed="sorcery"),
        _k("Diabolic Intent", "tutor", "competitive", "tutor", "sacrifice a creature: any card to hand",
           kind="direct", speed="sorcery", sacrifice="creature"),
        _k("Beseech the Mirror", "tutor", "card", "tutor", "any card; bargained, cast it free if mana value <= 4",
           kind="beseech", speed="sorcery"),
        _k("Intuition", "pile_tutor", "card", "tutor", "three cards, an opponent puts one in our hand and two in "
           "our graveyard", kind="pile", speed="instant", pile=3, get=1),
        _k("Gifts Ungiven", "pile_tutor", "card", "tutor", "up to four cards, an opponent puts two in our hand and "
           "the rest in our graveyard", kind="pile", speed="instant", pile=4, get=2, bin=2),
        _k("Ranger-Captain of Eos", "tutor", "competitive", "tutor", "creature: a creature of mana value 1 or less "
           "to hand; sacrifice: opponents can't cast noncreature spells", kind="direct", speed="sorcery",
           restrict=("Creature",), max_mv=1, creature=True),
        # win pieces and combination cards
        _k("Thassa's Oracle", "thassas_oracle", "deck", "oracle", "wins on entry with devotion >= library size"),
        _k("Demonic Consultation", "oracle_partner", "deck", "oracle_partner", "names a card not in the library: "
           "exiles it all (Oracle partner)"),
        _k("Tainted Pact", "oracle_partner", "deck", "oracle_partner", "exiles the singleton library (Oracle "
           "partner)"),
        _k("Underworld Breach", "underworld_breach", "deck", "breach", "escape from the graveyard this turn"),
        _k("Brain Freeze", "brain_freeze", "deck", "brain_freeze", "storm mill; with Breach + LED the loop mills "
           "us into Oracle (or opponents out)"),
        _k("Grinding Station", "grinding_station", "deck", "station", "self-mill with Breach and a free artifact"),
        _k("Wheel of Fortune", "wheel", "card", "wheel", "discard hands, draw seven"),
        _k("Final Fortune", "extra_turn", "card", "none", "an extra turn, then lose: only on a sure win"),
        _k("Flash Photography", "copy_spell", "card", "photo", "token copy of a permanent: a second Thassa's "
           "Oracle trigger"),
        _k("Mnemonic Betrayal", "recursion", "card", "none", "cast opponents' graveyards (empty in goldfish)"),
        _k("Sevinne's Reclamation", "recursion", "card", "reclamation", "returns a permanent of mana value <= 3 from "
           "our graveyard: Thassa's Oracle (its trigger answered by Consultation or Pact), LED, Lotus Petal; "
           "flashback {4}{W}"),
        # card advantage
        _k("Necropotence", "necropotence", "card", "necro", "pay life: cards at our next end step"),
        _k("Ad Nauseam", "ad_nauseam", "card", "ad_nauseam", "reveal cards for life: draws most of the deck"),
        _k("Rhystic Study", "draw_engine", "competitive", "none", "draws off opponents' spells (idle against inert "
           "seats)", trigger="opponent_spell"),
        _k("Mystic Remora", "draw_engine", "competitive", "none", "draws off opponents' noncreature spells "
           "(idle against inert seats); cumulative upkeep", trigger="opponent_spell"),
        _k("Esper Sentinel", "draw_engine", "competitive", "none", "draws off opponents' first noncreature spell",
           trigger="opponent_spell"),
        _k("Faerie Mastermind", "draw_engine", "competitive", "none", "draws off opponents' second draw",
           trigger="opponent_second_draw"),
        _k("Borne Upon a Wind", "flash_enabler", "card", "borne", "spells have flash this turn; draw a card"),
        _k("Valley Floodcaller", "flash_enabler", "card", "flash_creature", "noncreature spells have flash"),
        # interaction
        *[_k(n, "counterspell", "competitive", "none", s, free=f) for n, s, f in (
            ("An Offer You Can't Refuse", "counter a noncreature spell for {U}", False),
            ("Fierce Guardianship", "free counter with a commander out", True),
            ("Flusterstorm", "counter an instant/sorcery with storm", False),
            ("Force of Negation", "free counter on opponents' turns", True),
            ("Force of Will", "free counter, exile a blue card", True),
            ("Mental Misstep", "counter a mana value 1 spell, Phyrexian", True),
            ("Mindbreak Trap", "free against a third spell", True),
            ("Pact of Negation", "free counter, pay next upkeep", True),
            ("Red Elemental Blast", "counter a blue spell", False),
            ("Swan Song", "counter an enchantment/instant/sorcery", False))],
        _k("Deflecting Swat", "redirect", "competitive", "none", "free redirect with a commander out", free=True),
        _k("Redirect Lightning", "redirect", "competitive", "none", "redirect a single-target spell"),
        _k("Silence", "silence", "competitive", "none", "opponents can't cast spells this turn"),
        _k("Grand Abolisher", "silence", "competitive", "none", "opponents can't cast spells on our turn",
           static=True),
        _k("Voice of Victory", "silence", "competitive", "none", "opponents can't cast spells on our turn",
           static=True),
        _k("Chain of Vapor", "bounce", "universal", "none", "bounce a nonland permanent"),
        _k("Into the Flood Maw", "bounce", "universal", "none", "bounce a creature (or nonland permanent)"),
        _k("Snapback", "bounce", "universal", "none", "bounce a creature; free by exiling a blue card"),
        _k("Opposition Agent", "hate_creature", "competitive", "none", "flash: we control opponents' searches"),
        _k("Orcish Bowmasters", "hate_creature", "competitive", "none", "punishes opponents' extra draws"),
        _k("Delney, Streetwise Lookout", "value_creature", "card", "none", "doubles triggers of small creatures "
           "(a second Thassa's Oracle trigger)"),
        _k("Mayhem Devil", "value_creature", "universal", "none", "pings when permanents are sacrificed"),
    ]
    return out


KINNAN = "Kinnan, Bonder Prodigy"


def _kinnan() -> list[Knowledge]:
    """Kinnan, Bonder Prodigy (Simic): the cards CSI models beyond those Blue Farm shares (Sol Ring, Mana Vault, the
    moxen, Lotus Petal, the fetches, the free counters). The engine: Kinnan + Basalt Monolith (tap for four, untap
    for three) or Nyxbloom Ancient + a monolith makes unbounded colourless mana; the outlets are Thrasios (draws the
    library, lands onto the battlefield) and Finale of Devastation (X >= 10: haste and +X/+X). Lines are executed by
    the reference loop executor with an exact count (data/cedh/lines.toml kinnan_basalt)."""
    return [
        _k(KINNAN, "commander", "deck", "kinnan", "commander: nonland permanents tapped for mana add one more; "
           "{5}{G}{U}: a non-Human creature from the top five"),
        _k("Thrasios, Triton Hero", "outlet", "deck", "thrasios", "{4}: scry 1, land onto the battlefield tapped "
           "or draw: with unbounded mana, the library"),
        _k("Basalt Monolith", "monolith", "deck", "basalt", "{C}{C}{C}, untap for {3}: with Kinnan, unbounded {C}",
           colours="C", amount=3),
        _k("Grim Monolith", "monolith", "deck", "rock", "{C}{C}{C}, untap for {4} (does not untap)", colours="C",
           amount=3, once=True),
        _k("Nyxbloom Ancient", "mana_engine", "deck", "nyxbloom", "triples mana from tapped permanents: with a "
           "monolith, unbounded {C}"),
        _k("Finale of Devastation", "finisher", "deck", "tutor", "X: a creature of mana value X or less onto the "
           "battlefield; X >= 10: haste and +X/+X", kind="x_battlefield", restrict=("Creature",), finale=True),
        _k("Green Sun's Zenith", "tutor", "competitive", "tutor", "X: a green creature of mana value X or less onto "
           "the battlefield", kind="x_battlefield", restrict=("Creature",), green=True),
        _k("Chord of Calling", "tutor", "competitive", "tutor", "X (convoke): a creature onto the battlefield",
           kind="x_battlefield", restrict=("Creature",), speed="instant"),
        _k("Nature's Rhythm", "tutor", "competitive", "tutor", "X: a creature onto the battlefield",
           kind="x_battlefield", restrict=("Creature",)),
        _k("Invasion of Ikoria", "tutor", "competitive", "tutor", "X: a non-Human creature onto the battlefield",
           kind="x_battlefield", restrict=("Creature",)),
        _k("Fabricate", "tutor", "competitive", "tutor", "an artifact to hand", kind="direct", restrict=("Artifact",)),
        _k("Trophy Mage", "tutor", "competitive", "tutor", "enters: an artifact of mana value 3 to hand",
           kind="direct", restrict=("Artifact",), mv_eq=3),
        _k("Reshape", "tutor", "competitive", "tutor", "sacrifice an artifact: an artifact of mana value X or less "
           "onto the battlefield", kind="x_battlefield", restrict=("Artifact",), sacrifice="artifact"),
        _k("Transmute Artifact", "tutor", "competitive", "tutor", "sacrifice an artifact: an artifact onto the "
           "battlefield (pay the difference)", kind="x_battlefield", restrict=("Artifact",), sacrifice="artifact",
           x_discount="sacrificed"),
        _k("Tezzeret the Seeker", "tutor", "competitive", "tutor", "-X: an artifact of mana value X <= 4 onto the "
           "battlefield", kind="battlefield", restrict=("Artifact",), max_mv=4),
        # mana
        *[_k(n, "mana_creature", "competitive", "dork", s, colours=c) for n, s, c in (
            ("Llanowar Elves", "{T}: {G}", "G"), ("Fyndhorn Elves", "{T}: {G}", "G"), ("Elvish Mystic", "{T}: {G}", "G"),
            ("Birds of Paradise", "{T}: any colour", "WUBRG"),
            ("Delighted Halfling", "{T}: {C}, or any colour for a legendary spell", "GU"))],
        _k("Elvish Spirit Guide", "spirit_guide", "competitive", "guide", "exile from hand: {G}", colour="G"),
        _k("Simic Signet", "mana_rock", "universal", "rock", "{1}, {T}: {G}{U}", colours="GU", amount=1),
        _k("Talisman of Curiosity", "mana_rock", "universal", "rock", "{C}, or {G}/{U} for 1 damage", colours="GU",
           amount=1),
        *[_k(n, "dual_land", "universal", "land", f"dual land ({'/'.join(DUAL_TYPES[n])})", colours="GU",
             types=DUAL_TYPES[n]) for n in ("Tropical Island", "Breeding Pool")],
        _k("Forest", "basic_land", "universal", "land", "{G}", colours="G", types=("Forest",)),
        _k("Island", "basic_land", "universal", "land", "{U}", colours="U", types=("Island",)),
        _k("Yavimaya Coast", "utility_land", "universal", "land", "{C}, or {G}/{U} for 1 damage", colours="GU", pain=1, free_c=1),
        _k("Waterlogged Grove", "utility_land", "universal", "land", "{G}/{U} for 1 life", colours="GU", pain=1),
        _k("Rejuvenating Springs", "utility_land", "universal", "land", "{G}/{U}", colours="GU"),
        _k("Hedge Maze", "utility_land", "universal", "land", "{G}/{U}, enters tapped", colours="GU",
           untapped_turns=0),
        _k("Shifting Woodland", "utility_land", "universal", "land", "{G}; tapped without a Forest", colours="G",
           tapped_unless=("Forest",)),
        _k("Gaea's Cradle", "utility_land", "competitive", "land", "{G} for each creature", colours="G"),
        _k("Boseiju, Who Endures", "utility_land", "universal", "land", "{G}; channel: removal", colours="G"),
        _k("Emergence Zone", "utility_land", "universal", "land", "{C}; sacrifice: flash this turn", colours="C"),
        _k("Treasure Vault", "utility_land", "universal", "land", "{C}", colours="C"),
    ]


# SCS-001 cards outside Blue Farm: their SCS adviser is reused for threat assessment; CSI evaluates their absence
_SCS_ONLY = {
    "Aura Shards": "removal", "Basalt Monolith": "mana_rock", "Birds of Paradise": "mana_creature",
    "Bolas's Citadel": "draw_engine", "Boseiju, Who Endures": "utility_land", "Braids, Cabal Minion": "stax",
    "Chord of Calling": "tutor", "Collector Ouphe": "stax", "Commandeer": "counterspell", "Crop Rotation": "tutor",
    "Cyclonic Rift": "removal", "Delighted Halfling": "mana_creature", "Displacer Kitten": "value_creature",
    "Drannith Magistrate": "stax", "Elvish Spirit Guide": "spirit_guide", "Emergence Zone": "utility_land",
    "Entomb": "tutor", "Farewell": "removal", "Field of the Dead": "utility_land", "Gaea's Cradle": "utility_land",
    "Glacial Chasm": "protection", "Grand Arbiter Augustin IV": "stax", "Grim Monolith": "mana_rock",
    "Griselbrand": "draw_engine", "Hexing Squelcher": "protection", "Humility": "removal",
    "Jeska's Will": "ritual", "Mana Drain": "counterspell", "Misdirection": "redirect",
    "Mishra's Workshop": "utility_land", "Mockingbird": "value_creature", "Mox Amber": "mox",
    "Mystical Tutor": "tutor", "Narset, Parter of Veils": "stax", "Natural Order": "tutor",
    "Nature's Rhythm": "tutor", "Notion Thief": "stax", "Pyroblast": "counterspell",
    "Ragavan, Nimble Pilferer": "value_creature", "Seedborn Muse": "value_creature", "Serra's Sanctum": "utility_land",
    "Springleaf Drum": "mana_rock", "Survival of the Fittest": "tutor", "Sylvan Primordial": "removal",
    "Talon Gates of Madara": "utility_land", "Teferi's Protection": "protection", "Tergrid, God of Fright": "stax",
    "The One Ring": "draw_engine", "The Tabernacle at Pendrell Vale": "stax", "Tropical Island": "dual_land",
    "Wishclaw Talisman": "tutor", "Wooded Foothills": "fetch_land", "Worldly Tutor": "tutor",
}


def _scs_only() -> list[Knowledge]:
    return [_k(n, "outside_card", "competitive", "none", f"not in Blue Farm; {fn} (SCS-001 threat knowledge)",
               in_deck=False, function=fn) for n, fn in _SCS_ONLY.items()]


_TABLE: dict[str, Knowledge] | None = None


def table() -> dict[str, Knowledge]:
    global _TABLE
    if _TABLE is None:
        t: dict[str, Knowledge] = {}
        for k in _blue_farm() + _kinnan():
            if k.name in t:
                raise ValueError(f"duplicate CSI knowledge for {k.name!r}")
            t[k.name] = k
        from .turbo import KNOWN
        for k in KNOWN:
            t.setdefault(k.name, k)       # cards only the turbo lists play, with effects the model already has
        for k in _scs_only():
            t.setdefault(k.name, k)       # a deck CSI models replaces the SCS-only threat entry
        _TABLE = t
    return _TABLE


def knowledge(name: str) -> Knowledge | None:
    return table().get(name)
