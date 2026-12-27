"""Tactical mistakes of round 23's goldfish games, asked again as they were recorded (tests/fixtures/r23-goldfish.json)."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-goldfish.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def chosen(key, change=None, monkeypatch=None):
    """The id of what the last row takes: two cards of one name are told apart."""
    got = []
    from commander_lab.agents.csi.player import CsiPlayer
    plain = CsiPlayer.decide

    def watch(self, req):
        got.append(plain(self, req))
        return got[-1]
    monkeypatch.setattr(CsiPlayer, "decide", watch)
    ask(key, change)
    return str(got[-1].params.get("choice"))


def test_an_untap_for_our_own_land_does_not_go_to_an_opponents_of_that_name(monkeypatch):
    key = "Oboro untaps a Cradle"                       # gf-seen-24 s0 row 98: Kinnan's Gaea's Cradle was untapped, and a won game was lost
    mine = next(q for q in ROWS[key]["rows"][-1]["observation"]["board"] if q.get("is_you"))
    assert chosen(key, monkeypatch=monkeypatch) == next(p["id"] for p in mine["battlefield"] if p["name"] == "Gaea's Cradle")


def test_a_spirit_guide_that_is_cast_is_no_mana_for_the_loops_next_step():
    assert ask("guide in the dig")[0] == "Oboro Breezecaller"            # gf-fresh-19 s3 row 103: its own {G} was counted for Oboro's {1}

    def rich(_row, me):
        me["mana_pool"] = {"G": 6}
    assert ask("guide in the dig", rich)[0] == "Elvish Spirit Guide"     # with the mana for both it makes Gaea's Cradle one better


def hand(*names, gone=()):
    """Our hand without ``gone`` and with ``names``, no longer offered either."""
    def change(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] not in gone] + [{"name": n, "id": f"p99{i}"} for i, n in enumerate(names)]
        if row["legal"].get("choices") and row["decision_type"] == "GAME_SELECT":
            row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") not in gone]
    return change


# ---- land_choice.py: one choice of the land for every deck (F-111, F-112) -----------------------------------------------------------------

def test_a_search_brings_the_land_that_casts_the_most_of_two_turns():
    assert ask("tropical for the hand")[0] == "Tropical Island"          # gf-fresh-15 row 14 (Sisay): Plateau, with Deathrite Shaman and Enduring Vitality held
    assert ask("farm's land")[0] == "Scrubland"                          # gf-seen-04 row 14 (Blue Farm): white for Esper Sentinel, black for Tymna
    assert ask("earthcraft's basic")[0] == "Tropical Island"             # gf-seen-09 s0 row 8 (RogThras): Forest, with neither half of Earthcraft's pair
    assert ask("earthcraft's basic", hand("Earthcraft"))[0] == "Forest"  # with it in hand the basic is what it untaps


def test_the_land_drop_casts_the_most_of_two_turns():
    assert ask("vault for the hand")[0] == "Vault of Champions"          # gf-seen-20 row 25 (Hashaton): both colours of Necropotence and Rhystic Study
    assert ask("arbor for a finale")[0] == "Flooded Strand"              # gf-fresh-08 row 6 (RogThras): Dryad Arbor, with Birds of Paradise in hand
    assert ask("delta for rogsi")[0] == "Polluted Delta"                 # gf-fresh-03 row 8 (RogSi): Badlands, with Mystic Remora in hand
    assert ask("delta for rogsi", hand(gone=("Mystic Remora",)))[0] == "Badlands"


def test_two_mana_first_where_a_signet_makes_the_colours():
    assert ask("tomb and signet")[0] == "Ancient Tomb"                   # gf-fresh-22 s2 row 4 (Hashaton): Vault of Champions, and Arcane Signet a turn later
    assert ask("tomb and signet", hand(gone=("Arcane Signet",)))[0] != "Ancient Tomb"


def test_a_land_that_goes_with_the_next_one_is_not_counted_beside_it():
    assert ask("city of traitors")[0] != "City of Traitors"              # ia-seen-01 row 3 (Blue Farm): nothing to cast with it, three other lands in hand


def test_a_fetch_land_waits_for_the_permanent_on_its_way():
    assert ask("cracked before the mox")[0] == "no"                      # gf-fresh-20 s3 row 10 (Sisay): Bayou came before Chrome Mox had a colour

    def there(row, _me):
        row["observation"]["stack"] = []
    assert ask("cracked before the mox", there)[0] == "Windswept Heath"


def test_remoras_upkeep_is_paid_with_mana_that_casts_nothing():
    assert ask("remora's upkeep")[0] == "yes"                            # gf-fresh-06 row 42 (Sisay): kept for Force of Will, and one land's {C} was left over
    assert ask("remora's upkeep", hand("Sol Ring"))[0] == "no"


def test_mana_that_floats_at_the_end_untaps_the_rock_that_does_not_untap_by_itself():
    assert ask("basalt and three floating")[0] == "Basalt Monolith"      # gf-fresh-05 s1 row 82, gf-fresh-06 row 75, gf-fresh-14 row 32 (Kinnan)

    def two(_row, me):
        me["mana_pool"] = {"C": 2}
    assert ask("basalt and three floating", two)[0] == "no"


def test_kinnan_doubles_a_colour_we_choose():
    assert ask("kinnan beside a hierarch")[0] == "Kinnan, Bonder Prodigy"      # gf-fresh-04 row 44 (Sisay): he "cost the line", as Noble Hierarch then made {G}{G} alone


def test_no_tutor_in_the_upkeep_for_the_mana_the_commander_needs_with_the_land_drop():
    assert ask("tutor in the upkeep")[0] == "no"                         # gf-fresh-07 row 32 (Sisay): two of three mana were left, and stayed unused
    assert ask("tutor in the upkeep", hand(gone=("Tarnished Citadel", "Windswept Heath")))[0] == "Enlightened Tutor"


def test_creatures_that_make_mana_come_first_where_they_pay_it_back():
    assert ask("vitality and four creatures")[0] == "Enduring Vitality"  # gf-fresh-20 row 62 (RogThras): Biomancer's Familiar and one dig, with five more mana to be had

    def asleep(_row, me):
        for p in me["battlefield"]:
            if "Creature" in (p.get("types") or []) or p.get("power") is not None:
                p["tapped"] = True
    assert ask("vitality and four creatures", asleep)[0] != "Enduring Vitality"
