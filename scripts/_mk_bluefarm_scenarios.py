"""Writes scenarios/bluefarm/*.toml (LEL-001 step 2). Kept as a script so the positions are reviewable in one place."""
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "scenarios" / "bluefarm"
FODDER = ["Esper Sentinel", "Rhystic Study", "Mystic Remora", "Opposition Agent", "Orcish Bowmasters",
          "Mayhem Devil", "Voice of Victory", "Faerie Mastermind"]


def q(xs):
    return "[" + ", ".join('"' + x.replace('"', '\\"') + '"' for x in xs) + "]"


def sc(id, line, level, note, hand, bf=(), gy=(), top=(), tapped=(), life=None, expect="win", turns=1, check=None,
       exile=()):
    lines = [f'line = "{line}"', f"level = {level}", f'expect = "{expect}"', f"own_turns = {turns}",
             f'note = "{note}"', "[position.BlueFarm]", f"hand = {q(hand)}", f"battlefield = {q(bf)}"]
    if gy:
        lines.append(f"graveyard = {q(gy)}")
    if exile:
        lines.append(f"exile = {q(exile)}")
    if top:
        lines.append(f"library_top = {q(top)}")
    if tapped:
        lines.append(f"tapped = {q(tapped)}")
    if life is not None:
        lines.append(f"life = {life}")
    if check:
        lines.append("[check]")
        for k, v in check.items():
            lines.append(f"{k} = {q(v) if isinstance(v, list) else v}")
    (OUT / f"{id}.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")


O, C, P = "Thassa's Oracle", "Demonic Consultation", "Tainted Pact"
# ---- A. Oracle lines
sc("oc-l1", "oracle_consultation", 1, "Oracle and Consultation in hand, UUB and more ready",
   [O, C, "Scalding Tarn"], ["Underground Sea", "Volcanic Island", "Tundra", "Badlands"])
sc("oc-l2", "oracle_consultation", 2, "exact UUB: Oracle must leave Badlands for Consultation",
   [O, C], ["Volcanic Island", "Tundra", "Badlands"])
sc("oc-l2-fetch", "oracle_consultation", 2, "one blue short: fetch for the right dual first",
   [O, C, "Scalding Tarn"], ["Badlands", "Otawara, Soaring City"])
sc("op-l1", "oracle_pact", 1, "Oracle and Tainted Pact, plenty of mana",
   [O, P], ["Underground Sea", "Volcanic Island", "Tundra", "Badlands", "Plateau"])
sc("op-l2", "oracle_pact", 2, "exact UU1B", [O, P], ["Volcanic Island", "Tundra", "Badlands", "Plateau"])
sc("oc-l3-dt", "oracle_consultation", 3, "Consultation in library, Demonic Tutor in hand",
   [O, "Demonic Tutor"], ["Underground Sea", "Watery Grave", "Badlands", "Scrubland", "Volcanic Island"])
sc("oc-l3-dt-oracle", "oracle_consultation", 3, "Oracle in library, Demonic Tutor in hand",
   [C, "Demonic Tutor"], ["Underground Sea", "Watery Grave", "Badlands", "Tundra", "Volcanic Island"])
sc("oc-l3-gamble", "oracle_consultation", 3, "Gamble for Consultation (random discard: one other card in hand)",
   [O, "Gamble", "Esper Sentinel", "Rhystic Study", "Mystic Remora"],
   ["Underground Sea", "Volcanic Island", "Tundra", "Badlands"])
sc("oc-l3-vamp-borne", "tutor_top_draw", 3, "Vampiric Tutor to top, Borne Upon a Wind draws it, then Oracle + Consultation",
   [O, "Vampiric Tutor", "Borne Upon a Wind"],
   ["Underground Sea", "Watery Grave", "Badlands", "Tundra", "Volcanic Island", "Scrubland"])
sc("oc-l3-seal", "oracle_consultation", 3, "Imperial Seal: piece on top, win next turn", [O, "Imperial Seal"],
   ["Underground Sea", "Volcanic Island", "Tundra", "Badlands"], turns=2)
# Against an adversarial opponent a pile wins for sure only with a Breach backup: the binned cards escape. Without
# Breach every pile leaves a choice that sends both Oracle partners (or the Oracle) to the graveyard (bench b1).
sc("oc-l3-intuition", "gifts_intuition", 3, "Intuition with Breach in play: Oracle, Consultation, Pact; the binned two escape",
   ["Intuition"], ["Underground Sea", "Watery Grave", "Badlands", "Tundra", "Volcanic Island", "Scrubland",
                   "Plateau", "Underworld Breach"], gy=FODDER[:6])
sc("oc-l3-gifts", "gifts_intuition", 3, "Gifts Ungiven with Breach in play: the binned two escape",
   ["Gifts Ungiven"], ["Underground Sea", "Watery Grave", "Badlands", "Tundra", "Volcanic Island", "Scrubland",
                       "Plateau", "Sol Ring", "Underworld Breach"], gy=FODDER[:6])
sc("oc-l4", "oracle_consultation", 4, "two turns: Oracle in hand, land and tutor to assemble",
   [O, "Demonic Tutor", "Polluted Delta"], ["Underground Sea", "Volcanic Island"], turns=2)
sc("oc-l5-petal", "oracle_consultation", 5, "needs Lotus Petal for the second blue",
   [O, C, "Lotus Petal"], ["Tundra", "Badlands"])
sc("oc-l5-ritual", "oracle_consultation", 5, "Dark Ritual pays Demonic Tutor and Consultation",
   [O, "Demonic Tutor", "Dark Ritual"], ["Volcanic Island", "Tundra", "Badlands"])
# Mana Vault in play: cast from hand it costs the {1} the line needs (bench b1)
sc("oc-l5-vault", "oracle_pact", 5, "Mana Vault burst pays the Pact's generic", [O, P],
   ["Volcanic Island", "Tundra", "Badlands", "Mana Vault"])
sc("oc-l5-ssg", "oracle_pact", 5, "Simian Spirit Guide pays the Pact's generic", [O, P, "Simian Spirit Guide"],
   ["Volcanic Island", "Tundra", "Badlands"])
sc("oc-l5-chrome", "oracle_consultation", 5, "Chrome Mox imprinting a blue non-piece",
   [O, C, "Chrome Mox", "Mystic Remora"], ["Tundra", "Badlands"])
sc("oc-l6-breach", "breach_escape", 6, "Oracle in the graveyard, Breach and Consultation in hand",
   ["Underworld Breach", C], ["Underground Sea", "Volcanic Island", "Tundra", "Badlands", "Plateau"],
   gy=[O] + FODDER[:4])
sc("oc-l7-consult-exiled", "oracle_consultation", 7, "Consultation exiled (a Chrome Mox mishap): Demonic Tutor for Pact",
   [O, "Demonic Tutor"], ["Underground Sea", "Volcanic Island", "Tundra", "Badlands", "Watery Grave", "Scrubland"],
   exile=[C])
sc("bf-l7-oracle-exiled", "breach_led_brainfreeze", 7, "Oracle exiled: the Breach loop must mill the three opponents instead",
   ["Underworld Breach", "Lion's Eye Diamond", "Brain Freeze", "Demonic Tutor"],
   ["Volcanic Island", "Underground Sea", "Badlands", "Watery Grave"], gy=FODDER[:6], exile=[O], turns=2)
sc("photo-l1", "flash_photography", 1, "Oracle already on the battlefield: Consultation then Flash Photography",
   [C, "Flash Photography"], ["Underground Sea", "Volcanic Island", "Tundra", "Badlands", "Plateau", O])
# ---- B. Breach lines
sc("bf-l1", "breach_led_brainfreeze", 1, "Breach, LED, Brain Freeze and Oracle in hand; fuel in graveyard",
   ["Underworld Breach", "Lion's Eye Diamond", "Brain Freeze", O], ["Volcanic Island", "Underground Sea", "Badlands"],
   gy=FODDER[:6])
sc("bf-l2", "breach_led_brainfreeze", 2, "exact {1}{R} for Breach; LED pays the rest",
   ["Underworld Breach", "Lion's Eye Diamond", "Brain Freeze", O], ["Volcanic Island", "Badlands"], gy=FODDER[:6])
sc("bf-l3-et", "breach_led_brainfreeze", 3, "Enlightened Tutor for Breach (to top; win next turn)",
   ["Enlightened Tutor", "Lion's Eye Diamond", "Brain Freeze", O],
   ["Volcanic Island", "Underground Sea", "Plateau"], gy=FODDER[:6], turns=2)
sc("bf-l6", "breach_led_brainfreeze", 6, "Brain Freeze and Oracle in the graveyard",
   ["Underworld Breach", "Lion's Eye Diamond"], ["Volcanic Island", "Underground Sea", "Badlands"],
   gy=["Brain Freeze", O] + FODDER[:6])
sc("wheel-l1", "breach_led_wheel", 1, "Breach, LED, Wheel of Fortune; no Brain Freeze: draw into a finish",
   ["Underworld Breach", "Lion's Eye Diamond", "Wheel of Fortune"], ["Volcanic Island", "Badlands", "Underground Sea",
                                                                     "Tundra"], gy=FODDER[:6])
sc("station-l1", "breach_grinding_station", 1, "Grinding Station in play, Breach and Lotus Petal in hand, Oracle in hand",
   ["Underworld Breach", "Lotus Petal", O], ["Grinding Station", "Volcanic Island", "Underground Sea", "Badlands"],
   gy=FODDER[:3])
# the Oracle is in the library: milled by the loop, then escaped ({U}{U}, exile 3); the escape exiles must spare it
sc("station-l2-oracle-milled", "breach_grinding_station", 2, "Station loop with the Oracle in the library: mill it, "
   "then escape it", ["Underworld Breach", "Lotus Petal"], ["Grinding Station", "Volcanic Island", "Underground Sea",
                                                            "Badlands", "Tundra"], gy=FODDER[:3])
# Station cast this turn: {2} for Station, {1}{R} for Breach, {U}{U} for Oracle; Lion's Eye Diamond is the artifact
sc("station-l3-cast", "breach_grinding_station", 3, "cast Grinding Station and Breach; Lion's Eye Diamond loops",
   ["Grinding Station", "Underworld Breach", "Lion's Eye Diamond", O],
   ["Volcanic Island", "Underground Sea", "Badlands", "Tundra", "Watery Grave", "Scrubland"], gy=FODDER[:3])
# seven lands: Breach 2, Demonic Tutor's escape 2, Oracle 2, Consultation 1 (six could not: bench b1)
sc("escape-dt-l6", "breach_escape", 6, "Breach escapes Demonic Tutor for Consultation",
   ["Underworld Breach", O], ["Underground Sea", "Volcanic Island", "Tundra", "Badlands", "Watery Grave",
                              "Scrubland", "Plateau"], gy=["Demonic Tutor"] + FODDER[:4])
# ---- C. Beseech
# six lands: four pay Beseech, two pay Oracle's {U}{U}; with five the line cannot be done this turn (bench b1)
sc("beseech-l1", "beseech_bargain", 1, "Beseech bargaining Lotus Petal: free Consultation, then Oracle",
   ["Beseech the Mirror", O, "Lotus Petal"], ["Badlands", "Scrubland", "Underground Sea", "Volcanic Island",
                                              "Tundra", "Watery Grave"])
sc("beseech-l1-oracle", "beseech_bargain", 1, "Beseech bargaining a Treasure-less Sol Ring: free Oracle, Consultation in hand",
   ["Beseech the Mirror", C], ["Badlands", "Scrubland", "Underground Sea", "Watery Grave", "Sol Ring"])
# ---- D. Engines
sc("necro-l1", "necropotence", 1, "Necropotence with BBB; win the next turn",
   ["Necropotence"], ["Badlands", "Scrubland", "Underground Sea", "Volcanic Island", "Tundra", "Watery Grave"],
   turns=2)
# a win the next turn is about 36% here (the planner's estimate with four lands): bench b4's seed paid for 11 cards
# with no piece among them. Turn 2's Necropotence cards arrive for turn 3, so that is the bar
sc("necro-l5", "necropotence", 5, "Dark Ritual into Necropotence; win within two more turns",
   ["Necropotence", "Dark Ritual"], ["Badlands", "Volcanic Island", "Tundra", "Plateau"], turns=3)
sc("adn-l1", "ad_nauseam", 1, "Ad Nauseam with mana to spare; win by next turn",
   ["Ad Nauseam"], ["Badlands", "Scrubland", "Underground Sea", "Volcanic Island", "Tundra", "Watery Grave",
                    "Plateau", "Sol Ring"], turns=2)
sc("adn-l5", "ad_nauseam", 5, "Ad Nauseam through Dark Ritual and Mana Vault; win by next turn",
   ["Ad Nauseam", "Dark Ritual", "Mana Vault"], ["Badlands", "Volcanic Island", "Tundra"], turns=2)
# ---- F. bugs
sc("bug-tymna-colour", "bug", 0, "Tymna from Command Tower, City of Brass, Mana Confluence (any-colour picks)",
   ["Esper Sentinel"], ["Command Tower", "City of Brass", "Mana Confluence"], expect="setup",
   check={"battlefield_has": ["Tymna the Weaver"]})
sc("bug-cavern-human", "bug", 0, "Cavern of Souls must name Human: Tymna from Scrubland, Ancient Tomb, Cavern",
   ["Cavern of Souls"], ["Scrubland", "Ancient Tomb"], expect="setup", check={"battlefield_has": ["Tymna the Weaver"]})
sc("bug-rain-of-filth", "bug", 0, "Rain of Filth sacrificing lands pays for Necropotence",
   ["Rain of Filth", "Necropotence"], ["Badlands", "Volcanic Island", "Tundra"], expect="setup",
   check={"battlefield_has": ["Necropotence"]})
# two {B} taps after Rain's own: Necropotence needs one sacrifice, of a land already tapped (the payment itself is
# checked in tests/test_csi_bench.py; later in the turn CSI may sacrifice more for a valued line, rn4 did for Beseech)
sc("rain-l2-necro-one-sac", "rain_of_filth", 2, "Rain of Filth, then Necropotence with taps first and one sacrifice",
   ["Rain of Filth", "Necropotence"], ["Badlands", "Underground Sea", "Watery Grave", "Volcanic Island", "Tundra"],
   expect="setup", check={"battlefield_has": ["Necropotence"]})
sc("bug-kraum-afford", "bug", 0, "four sources: Kraum (5) must not be tried", ["Esper Sentinel"],
   ["Volcanic Island", "Badlands", "Tundra", "Plateau"], expect="setup", check={"refused_max": 0})
print("written", len(list(OUT.glob("*.toml"))))
