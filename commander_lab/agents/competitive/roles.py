"""Strategic roles of cEDH cards: every card in the four cedh-pod-v1 lists gets one adviser.

A role is (adviser id, parameters). Most cards share a reusable adviser with card-specific parameters (for
example ``tutor`` with ``finds="creature"`` and ``dest="battlefield"``); complicated cards have bespoke advisers
(``thassas_oracle``, ``kinnan``, ...). Roles come from three places, in order:

1. ``BESPOKE``: hand-written entries for cards whose strategy cannot be read off their text;
2. ``derive_role``: deterministic rules over the card's public rules text in the catalogue;
3. a ``generic_*`` default by card type.

``coverage()`` lists every card of the benchmark with the adviser it is assigned and how the assignment was made;
``docs/cedh/adviser-coverage.md`` is generated from it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ...catalogue import Catalogue, fold


@dataclass(frozen=True)
class Role:
    adviser: str
    params: dict[str, Any] = field(default_factory=dict)
    source: str = "derived"          # bespoke | derived | default

    def get(self, key: str, default: Any = None) -> Any:
        return self.params.get(key, default)


def _r(adviser: str, **params: Any) -> Role:
    return Role(adviser, dict(params), "bespoke")


# ---- bespoke and parameterised assignments -----------------------------------------------------------------
# Counterspell scope: any | noncreature | instant_sorcery | ench_inst_sorc | instant | mv1 | blue | creature |
# ability_or_noncreature. free: commander | pitch | trap | pact | sac_creature | none.
COUNTERS = {
    "Force of Will": _r("counterspell", scope="any", free="pitch", cost="{3}{U}{U}"),
    "Force of Negation": _r("counterspell", scope="noncreature", free="pitch_off_turn", cost="{1}{U}{U}"),
    "Fierce Guardianship": _r("counterspell", scope="noncreature", free="commander", cost="{2}{U}"),
    "Pact of Negation": _r("counterspell", scope="any", free="pact", cost="{0}", upkeep="{3}{U}{U}"),
    "Swan Song": _r("counterspell", scope="ench_inst_sorc", free="none", cost="{U}"),
    "Flusterstorm": _r("counterspell", scope="instant_sorcery", free="none", cost="{U}", soft=1),
    "Mental Misstep": _r("counterspell", scope="mv1", free="phyrexian", cost="{U/P}"),
    "Dispel": _r("counterspell", scope="instant", free="none", cost="{U}"),
    "An Offer You Can't Refuse": _r("counterspell", scope="noncreature", free="none", cost="{U}"),
    "Mindbreak Trap": _r("counterspell", scope="any", free="trap", cost="{2}{U}{U}", exile=1),
    "Red Elemental Blast": _r("counterspell", scope="blue", free="none", cost="{R}"),
    "Flare of Denial": _r("counterspell", scope="any", free="sac_creature", cost="{1}{U}{U}"),
    "Louisoix's Sacrifice": _r("counterspell", scope="ability_or_noncreature", free="none", cost="{U}{2}"),
    "Subtlety": _r("counterspell", scope="creature", free="none", cost="{2}{U}{U}", body=1),
    "Sink into Stupor": _r("counterspell", scope="any", free="none", cost="{1}{U}{U}", bounce=1),
    "Commandeer": _r("counterspell", scope="noncreature", free="pitch2", cost="{5}{U}{U}", steal=1),
    "Ertai Resurrected": _r("counterspell", scope="any", free="none", cost="{2}{U}{B}", body=1),
}

REDIRECTS = {
    "Deflecting Swat": _r("redirect", free="commander", cost="{2}{R}"),
    "Redirect Lightning": _r("redirect", free="none", cost="{R}"),
    "Misdirection": _r("redirect", free="pitch", cost="{3}{U}{U}"),
    "Spellskite": _r("redirect", free="none", cost="{2}", body=1),
}

TUTORS = {
    "Demonic Tutor": _r("tutor", finds="any", dest="hand", cost="{1}{B}", speed="sorcery"),
    "Vampiric Tutor": _r("tutor", finds="any", dest="top", cost="{B}", speed="instant", life=2),
    "Imperial Seal": _r("tutor", finds="any", dest="top", cost="{B}", speed="sorcery", life=2),
    "Diabolic Intent": _r("tutor", finds="any", dest="hand", cost="{1}{B}", speed="sorcery", sac="creature"),
    "Beseech the Mirror": _r("tutor", finds="any", dest="exile_cast", cost="{1}{B}{B}{B}", speed="sorcery"),
    "Gamble": _r("tutor", finds="any", dest="hand", cost="{R}", speed="sorcery", random_discard=1),
    "Enlightened Tutor": _r("tutor", finds="artifact_or_enchantment", dest="top", cost="{W}", speed="instant"),
    "Worldly Tutor": _r("tutor", finds="creature", dest="top", cost="{G}", speed="instant"),
    "Eladamri's Call": _r("tutor", finds="creature", dest="hand", cost="{G}{W}", speed="instant"),
    "Chord of Calling": _r("tutor", finds="creature", dest="battlefield", cost="{X}{G}{G}{G}", speed="instant", x=1),
    "Green Sun's Zenith": _r("tutor", finds="green_creature", dest="battlefield", cost="{X}{G}", speed="sorcery", x=1),
    "Finale of Devastation": _r("finale", finds="creature", dest="battlefield", cost="{X}{G}{G}", speed="sorcery", x=1),
    "Nature's Rhythm": _r("tutor", finds="creature", dest="battlefield", cost="{X}{G}{G}", speed="sorcery", x=1),
    "Invasion of Ikoria": _r("tutor", finds="nonhuman_creature", dest="battlefield", cost="{X}{G}{G}", speed="sorcery", x=1),
    "Fabricate": _r("tutor", finds="artifact", dest="hand", cost="{2}{U}", speed="sorcery"),
    "Transmute Artifact": _r("tutor", finds="artifact", dest="battlefield", cost="{U}{U}", speed="sorcery", sac="artifact"),
    "Reshape": _r("tutor", finds="artifact", dest="battlefield", cost="{X}{U}{U}", speed="sorcery", sac="artifact", x=1),
    "Sylvan Scrying": _r("tutor", finds="land", dest="hand", cost="{1}{G}", speed="sorcery"),
    "Crop Rotation": _r("tutor", finds="land", dest="battlefield", cost="{G}", speed="instant", sac="land"),
    "Intuition": _r("tutor", finds="any", dest="pile3", cost="{2}{U}", speed="instant"),
    "Gifts Ungiven": _r("tutor", finds="any", dest="pile4", cost="{3}{U}", speed="instant"),
    "Moonsilver Key": _r("tutor", finds="mana_artifact", dest="hand", cost="{2}", speed="sorcery"),
    "Drift of Phantasms": _r("tutor", finds="mv3", dest="hand", cost="{1}{U}{U}", speed="sorcery", transmute=1),
    "Tezzeret the Seeker": _r("tutor", finds="artifact", dest="battlefield", cost="{3}{U}{U}", speed="sorcery", walker=1),
    "Trophy Mage": _r("tutor", finds="artifact_mv3", dest="hand", cost="{2}{U}", speed="sorcery", body=1),
    "Spellseeker": _r("tutor", finds="instant_sorcery_mv2", dest="hand", cost="{2}{U}", speed="sorcery", body=1),
    "Ranger-Captain of Eos": _r("tutor", finds="creature_mv1", dest="hand", cost="{1}{W}{W}", speed="sorcery", body=1),
    "Formidable Speaker": _r("tutor", finds="creature", dest="hand", cost="{2}{G}", speed="sorcery", body=1, discard=1),
    "Pia, Aether Ascetic": _r("tutor", finds="enchantment", dest="hand", cost="{2}{G}", speed="sorcery", body=1, discard=1),
    "Magda, Brazen Outlaw": _r("generic_creature"),
}

FAST_MANA = {
    "Lotus Petal": _r("fast_mana", kind="one_shot"),
    "Lion's Eye Diamond": _r("lions_eye_diamond", kind="one_shot"),
    "Chrome Mox": _r("fast_mana", kind="mox"),
    "Mox Diamond": _r("fast_mana", kind="mox"),
    "Mox Opal": _r("fast_mana", kind="mox"),
    "Mox Amber": _r("fast_mana", kind="mox"),
    "Sol Ring": _r("fast_mana", kind="rock"),
    "Mana Vault": _r("fast_mana", kind="rock"),
    "Grim Monolith": _r("fast_mana", kind="rock", line="nyxbloom_grim"),
    "Basalt Monolith": _r("basalt_monolith", kind="rock"),
    "Dark Ritual": _r("fast_mana", kind="ritual"),
    "Cabal Ritual": _r("fast_mana", kind="ritual"),
    "Culling the Weak": _r("fast_mana", kind="ritual", sac="creature"),
    "Rite of Flame": _r("fast_mana", kind="ritual"),
    "Rain of Filth": _r("fast_mana", kind="ritual", sac="lands"),
    "Simian Spirit Guide": _r("fast_mana", kind="guide"),
    "Elvish Spirit Guide": _r("fast_mana", kind="guide"),
    "Springleaf Drum": _r("fast_mana", kind="rock"),
    "Treasure Vault": _r("generic_land"),
}

ENGINES = {
    "Rhystic Study": _r("draw_engine", priority=9),
    "Mystic Remora": _r("draw_engine", priority=8, early_only=1),
    "Necropotence": _r("necropotence", priority=9),
    "Esper Sentinel": _r("draw_engine", priority=6),
    "Faerie Mastermind": _r("draw_engine", priority=5, flash=1),
    "Gleaming Splendor": _r("draw_engine", priority=4),
    "Smothering Tithe": _r("draw_engine", priority=7),
    "The One Ring": _r("draw_engine", priority=7),
    "Consecrated Sphinx": _r("draw_engine", priority=5),
    "Tataru Taru": _r("draw_engine", priority=3),
    "Gran-Gran": _r("draw_engine", priority=2),
    "Lotho, Corrupt Shirriff": _r("draw_engine", priority=4),
    "Orcish Bowmasters": _r("draw_engine", priority=5, flash=1, punisher=1),
    "Professional Face-Breaker": _r("draw_engine", priority=3),
    "Prophet of Distortion": _r("draw_engine", priority=2),
    "Ad Nauseam": _r("ad_nauseam"),
    "Wheel of Fortune": _r("wheel"),
    "Borne Upon a Wind": _r("cantrip_flash"),
    "Mnemonic Betrayal": _r("hold", reason="only with Underworld Breach style lines; not scripted"),
    "Final Fortune": _r("never", reason="loses the game at the end of the extra turn unless that turn wins"),
}

STAX = {
    "Silence": _r("silence"),
    "Grand Abolisher": _r("stax", protects="my_turn", priority=8),
    "Voice of Victory": _r("stax", protects="my_turn", priority=6),
    "Lavinia, Azorius Renegade": _r("stax", hurts="free_spells", priority=5),
    "Deafening Silence": _r("stax", hurts="noncreature_chains", priority=3),
    "Collector Ouphe": _r("stax", hurts="artifact_abilities", priority=5),
    "Opposition Agent": _r("stax", hurts="tutors", priority=6, flash=1),
    "Teferi, Time Raveler": _r("stax", protects="sorcery_speed", priority=7),
    "Spider-Woman, Stunning Savior": _r("stax", hurts="haste", priority=3),
    "Samut, Tyrant of Naktamun": _r("stax", protects="split_second", priority=6),
    "Veil of Summer": _r("protection_spell", protects="uncounterable"),
    "Legolas's Quick Reflexes": _r("protection_spell", protects="creature"),
    "Mistrise Village": _r("generic_land"),
    "Cavern of Souls": _r("generic_land"),
}

REMOVAL = {
    "Abrupt Decay": _r("removal", scope="nonland_mv3", speed="instant"),
    "Dismember": _r("removal", scope="creature", speed="instant"),
    "Pongify": _r("removal", scope="creature", speed="instant"),
    "Into the Flood Maw": _r("removal", scope="creature_bounce", speed="instant"),
    "Chain of Vapor": _r("removal", scope="nonland_bounce", speed="instant"),
    "Snapback": _r("removal", scope="creature_bounce", speed="instant", free="pitch"),
    "Cyclonic Rift": _r("removal", scope="nonland_bounce", speed="instant", overload="{6}{U}"),
    "This Town Ain't Big Enough": _r("removal", scope="nonland_bounce", speed="instant"),
    "Touch the Spirit Realm": _r("removal", scope="artifact_creature", speed="sorcery"),
    "Boseiju, Who Endures": _r("generic_land", channel="removal"),
    "Otawara, Soaring City": _r("generic_land", channel="bounce"),
    "Gilded Drake": _r("removal", scope="creature_steal", speed="sorcery", body=1),
    "Loki's Scepter": _r("removal", scope="creature_steal", speed="sorcery"),
    "Redirect Lightning": REDIRECTS["Redirect Lightning"],
    "Vibrance": _r("generic_creature"),
    "Endurance": _r("generic_creature", flash=1),
}

COPIES = {n: _r("copy", what=w) for n, w in {
    "Phantasmal Image": "creature", "Flesh Duplicate": "creature", "Mockingbird": "creature",
    "Clever Impersonator": "nonland", "Phyrexian Metamorph": "artifact_or_creature",
    "Copy Enchantment": "enchantment", "Mirrormade": "artifact_or_enchantment", "Mirage Mirror": "temporary",
    "Imposter Mech": "opposing_creature", "Flash Photography": "permanent", "Flare of Duplication": "spell",
}.items()}

UNTAP = {n: _r("untap", target=t) for n, t in {
    "Dramatic Reversal": "nonland_all", "Candelabra of Tawnos": "lands", "Magus of the Candelabra": "lands",
    "Deserted Temple": "land", "Minamo, School at Water's Edge": "legendary", "Seedborn Muse": "all_each_turn",
    "Earthcraft": "basic_land", "Cloud of Faeries": "lands", "Teferi, Who Slows the Sunset": "mixed",
    "Tyvar, Jubilant Brawler": "creature", "Training Grounds": "cost_reduction",
    "Biomancer's Familiar": "cost_reduction", "Wild Growth": "extra_mana", "Snap": "lands",
    "Oboro Breezecaller": "land", "Candelabra": "lands",
}.items()}

COMMANDERS = {
    "Thassa's Oracle": _r("thassas_oracle", lines=["oracle_consultation", "oracle_pact"]),
    "Demonic Consultation": _r("combo_payoff", lines=["oracle_consultation"], name_choice="commander"),
    "Tainted Pact": _r("combo_payoff", lines=["oracle_pact"], decline_put=1),
    "Underworld Breach": _r("combo_piece", lines=["breach_led_brainfreeze", "breach_petal_brainfreeze",
                                                  "breach_led_wheel", "breach_grinding_station", "tithe_breach_wheel"],
                            hold=1),
    "Brain Freeze": _r("combo_piece", lines=["breach_led_brainfreeze", "breach_petal_brainfreeze"], hold=1),
    "Grinding Station": _r("combo_piece", lines=["breach_grinding_station"], hold=0),
    "Tymna the Weaver": _r("tymna"),
    "Kraum, Ludevic's Opus": _r("commander_engine", priority=6),
    "Kinnan, Bonder Prodigy": _r("kinnan", lines=["kinnan_basalt"]),
    "Nyxbloom Ancient": _r("combo_piece", lines=["nyxbloom_basalt", "nyxbloom_grim"], hold=0),
    "Hullbreaker Horror": _r("combo_piece", lines=["hullbreaker_sol_ring", "hullbreaker_mana_vault",
                                                   "hullbreaker_mox_amber"], hold=0, flash=1),
    "Thrasios, Triton Hero": _r("thrasios"),
    "Rograkh, Son of Rohgahh": _r("rograkh"),
    "Sisay, Weatherlight Captain": _r("sisay"),
    "Derevi, Empyrial Tactician": _r("combo_piece", lines=["derevi_emiel_bloomtender", "derevi_emiel_cradle",
                                                           "derevi_emiel_selvala"], hold=0),
    "Emiel the Blessed": _r("combo_piece", lines=["derevi_emiel_bloomtender", "derevi_emiel_cradle",
                                                  "derevi_emiel_selvala", "selvala_tyvar_emiel"], hold=0),
    "Bloom Tender": _r("combo_piece", lines=["derevi_emiel_bloomtender"], hold=0, mana=1),
    "Selvala, Heart of the Wilds": _r("combo_piece", lines=["derevi_emiel_selvala", "selvala_tyvar_emiel"], hold=0,
                                      mana=1),
    "Ioreth of the Healing House": _r("combo_piece", lines=["marvin_ioreth"], hold=0),
    "Marvin, Murderous Mimic": _r("combo_piece", lines=["marvin_ioreth"], hold=0),
    "Eternal Witness": _r("combo_piece", lines=["witness_snap_cradle"], hold=0),
    "Gaea's Cradle": _r("combo_piece", lines=["witness_snap_cradle", "derevi_emiel_cradle", "oboro_talon_cradle"],
                        hold=0, land=1),
    "Talon Gates of Madara": _r("combo_piece", lines=["oboro_talon_cradle"], hold=0, land=1),
    "The Unbeatable Squirrel Girl": _r("combo_piece", lines=["squirrel_girl_vitality_shangchi",
                                                             "squirrel_girl_rite_shangchi", "squirrel_girl_earthcraft"],
                                       hold=0),
    "Shang-Chi, Master of Kung Fu": _r("combo_piece", lines=["squirrel_girl_vitality_shangchi",
                                                             "squirrel_girl_rite_shangchi"], hold=0, mana=1),
    "Enduring Vitality": _r("combo_piece", lines=["squirrel_girl_vitality_shangchi"], hold=0, mana=1),
    "Cryptolith Rite": _r("combo_piece", lines=["squirrel_girl_rite_shangchi"], hold=0, mana=1),
    "Chatterstorm": _r("combo_piece", lines=["witness_snap_cradle"], hold=1),
    "Samut, Hazoret's Champion": _r("haste_enabler"),
    "Deadpool, Trading Card": _r("deadpool"),
}

BESPOKE: dict[str, Role] = {}
for table in (COUNTERS, REDIRECTS, TUTORS, FAST_MANA, ENGINES, STAX, REMOVAL, COPIES, UNTAP, COMMANDERS):
    BESPOKE.update(table)
# Untap entries that are also combo pieces keep the combo adviser.
BESPOKE["Snap"] = _r("combo_piece", lines=["witness_snap_cradle"], hold=1, untap="lands")
BESPOKE["Earthcraft"] = _r("combo_piece", lines=["squirrel_girl_earthcraft"], hold=0, untap="basic_land")
BESPOKE["Oboro Breezecaller"] = _r("combo_piece", lines=["oboro_talon_cradle"], hold=0)
BESPOKE.pop("Candelabra", None)


def derive_role(name: str, entry: dict[str, Any] | None) -> Role:
    """Deterministic rules over public card text for cards without a bespoke entry."""
    if not entry:
        return Role("generic_unknown", {}, "default")
    types = set(entry.get("types") or [])
    rules = " ".join(entry.get("rules") or []).lower()
    classes = set(entry.get("classes") or [])
    if "Land" in types:
        if "search your library" in rules and "sacrifice" in rules:
            return Role("fetch_land", {}, "derived")
        return Role("generic_land", {}, "derived")
    if re.search(r"counter target (?:\w+ )*spell", rules):
        return Role("counterspell", {"scope": "any", "free": "none", "cost": entry.get("mana_cost", "")}, "derived")
    if "search your library" in rules:
        return Role("tutor", {"finds": "any", "dest": "hand", "cost": entry.get("mana_cost", "")}, "derived")
    if "Creature" in types and ("mana_production" in classes) and int(entry.get("mana_value") or 0) <= 2:
        return Role("mana_dork", {}, "derived")
    if "Artifact" in types and "mana_production" in classes:
        return Role("mana_rock", {}, "derived")
    if "Planeswalker" in types:
        return Role("generic_planeswalker", {}, "derived")
    if "Creature" in types:
        return Role("generic_creature", {}, "derived")
    if "Instant" in types or "Sorcery" in types:
        return Role("generic_spell", {}, "derived")
    return Role("generic_permanent", {}, "derived")


_CACHE: dict[str, Role] = {}


def role_of(name: str | None, catalogue: Catalogue | None) -> Role:
    if not name:
        return Role("generic_unknown", {}, "default")
    key = fold(name)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    r = None
    for n, role in BESPOKE.items():
        if fold(n) == key:
            r = role
            break
    if r is None:
        r = derive_role(name, catalogue.get(name) if catalogue else None)
    _CACHE[key] = r
    return r


# Generic advisers implemented as code paths in advisers.py (the coverage report checks this list).
GENERIC_ADVISERS = {"generic_land", "fetch_land", "mana_dork", "mana_rock", "generic_creature", "generic_spell",
                    "generic_permanent", "generic_planeswalker", "generic_unknown"}
PARAM_ADVISERS = {"counterspell", "redirect", "tutor", "fast_mana", "draw_engine", "stax", "removal", "copy",
                  "untap", "protection_spell", "combo_piece", "combo_payoff", "commander_engine", "hold", "never",
                  "haste_enabler", "cantrip_flash"}
BESPOKE_ADVISERS = {"thassas_oracle", "kinnan", "basalt_monolith", "thrasios", "rograkh", "sisay", "tymna",
                    "necropotence", "ad_nauseam", "lions_eye_diamond", "silence", "finale", "wheel", "deadpool"}
ALL_ADVISERS = GENERIC_ADVISERS | PARAM_ADVISERS | BESPOKE_ADVISERS


def adviser_kind(adviser: str) -> str:
    if adviser in BESPOKE_ADVISERS:
        return "bespoke"
    if adviser in ("combo_piece", "combo_payoff"):
        return "combination"
    if adviser in PARAM_ADVISERS:
        return "reusable, card parameters"
    return "reusable, generic"


def coverage(catalogue: Catalogue, deck_cards: dict[str, list[str]]) -> list[dict[str, Any]]:
    """One row per unique card across the decks: card, decks, adviser, kind, assignment source, parameters."""
    seen: dict[str, dict[str, Any]] = {}
    for deck, cards in deck_cards.items():
        for name in cards:
            row = seen.get(name)
            if row is None:
                role = role_of(name, catalogue)
                row = {"card": name, "decks": [], "adviser": role.adviser, "kind": adviser_kind(role.adviser),
                       "source": role.source, "params": dict(role.params)}
                seen[name] = row
            row["decks"].append(deck)
    return sorted(seen.values(), key=lambda r: r["card"])
