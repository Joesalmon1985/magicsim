"""One table of what stops a spell on the stack (cardfacts), read against every card's own words: what our answers can hit and
what an opponent can answer us with are the same cards."""

import re

import pytest

from commander_lab.agents.csi.cardfacts import ABILITY_COUNTERS, COUNTER_BODIES, COUNTERS, LAND_COST, REDIRECTS, can_counter, stops_spells
from commander_lab.agents.csi.goldfish import interaction_cards
from tests.test_csi import _catalogue

CAT = _catalogue()
SCOPES = [("noncreature spell", ("noncreature",)), ("instant or sorcery spell", ("Instant", "Sorcery")), ("instant spell", ("Instant",)),
          ("enchantment, instant, or sorcery spell", ("Instant", "Sorcery", "Enchantment")), ("mana value 1", ("mv1",)), ("mana value 2", ("mv2",)),
          ("blue spell", ("blue",)), ("spell if it's blue", ("blue",)), ("artifact, creature, or planeswalker spell", ("Artifact", "Creature", "Planeswalker")),
          ("creature spell or planeswalker spell", ("Creature", "Planeswalker"))]
# their own activated abilities or triggers, not a card cast at a spell; X costs only
OTHER = {"Hullbreaker Horror", "Spellskite", "Frontline Medic", "Flare of Duplication", "Twincast", "Lightning Greaves"}


def words(card):
    return re.sub(r"<[^>]+>|&bull;?", " ", " ".join(str(r) for r in card.get("rules") or []))


def test_the_table_is_what_the_cards_say():
    seen = set()
    for c in CAT.cards.values():
        name, text = c["name"], words(c)
        turn = re.search(r"(Change the target of|choose new targets for) target spell", text)
        m = re.search(r"(Counter target|Exile any number of target|Gain control of target|Return target|choose up to one target) ([^.]*?spells?\b[^.]*)", text)
        if name in OTHER or not (m or turn):
            assert not stops_spells(name) or name in OTHER, name
            continue
        seen.add(name)
        if turn and not m:
            assert name in REDIRECTS, name
            continue
        kinds = COUNTERS.get(name) or COUNTER_BODIES.get(name)
        assert kinds, f"{name} stops a spell and is not in the table"
        what = max((w for w, _k in SCOPES if w in m.group(2)), key=len, default="")
        assert set(kinds) == set(dict(SCOPES).get(what, ("any",))), (name, m.group(2))
        assert (name in COUNTER_BODIES) == ("Creature" in c["types"]), name
    assert set(COUNTER_BODIES) | set(REDIRECTS) <= seen and set(COUNTERS) - seen <= {"Mana Drain", "Counterspell"}


@pytest.mark.parametrize("card, spell, stops", [
    ("Flare of Denial", "Basalt Monolith", True), ("Sink into Stupor", "Sisay, Weatherlight Captain", True),
    ("Commandeer", "Underworld Breach", True), ("Commandeer", "Kinnan, Bonder Prodigy", False),
    ("Louisoix's Sacrifice", "Demonic Consultation", True), ("Louisoix's Sacrifice", "Thassa's Oracle", False),
    ("Ertai Resurrected", "Thassa's Oracle", True), ("Subtlety", "Thassa's Oracle", True), ("Subtlety", "Demonic Consultation", False),
    ("Misdirection", "Demonic Consultation", False), ("Daze", "Thassa's Oracle", True), ("Pyroblast", "Thassa's Oracle", True),
    ("Pyroblast", "Demonic Consultation", False), ("Spell Snare", "Thassa's Oracle", True), ("Spell Snare", "Demonic Consultation", False),
    ("Spell Snare", "Kinnan, Bonder Prodigy", True), ("Spell Snare", "Ad Nauseam", False), ("Strix Serenade", "Thassa's Oracle", True),
    ("Strix Serenade", "Underworld Breach", False), ("Trickbind", "Thassa's Oracle", False)])
def test_the_missing_cards_stop_what_they_can(card, spell, stops):
    assert can_counter(card, spell, CAT) is stops


def test_what_stops_an_ability_says_so():
    assert ABILITY_COUNTERS == {c["name"] for c in CAT.cards.values() if re.search(r"[Cc]ounter target (?:noncreature spell or )?activated|counter target [^.]*\bability", words(c))}


def test_a_land_pays_only_where_the_card_says_it():
    says = {c["name"]: m.group(1) for c in CAT.cards.values() if (m := re.search(r"may return an? (\w+) you control to its owner's hand rather than pay", words(c)))}
    assert LAND_COST == says


def test_a_body_is_no_interaction_in_a_goldfish_game():
    assert not set(COUNTER_BODIES) & interaction_cards()          # Sisay casts Ertai as a creature
    assert set(COUNTERS) | set(REDIRECTS) <= interaction_cards()
