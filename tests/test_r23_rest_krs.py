"""Mistakes of Kinnan, RogThras and Sisay in round 23 whose answer the first repairs had left as it was (runs/handover-20261226/UNCHANGED-R23.md, KRS). Each row is
asked again as it was recorded; beside it a near board where the old answer stays."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning
from tests.test_bf_payoff import CAT

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-rest-krs.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def card(name, **more):
    e = CAT.get(name) or {}
    return {**{k: e[k] for k in ("types", "subtypes", "supertypes", "rules", "mana_cost", "mana_value") if k in e}, "name": name, **more}


def swap(cards, old, new):
    """One card of a list for another, with its id."""
    i = next(i for i, c in enumerate(cards) if c["name"] == old)
    cards[i] = card(new, **{k: cards[i][k] for k in ("id", "tapped", "is_land", "playable") if k in cards[i]})


# ---- what cannot be paid --------------------------------------------------------------------------------------------------------------------

def test_an_evoke_without_a_card_to_exile_is_no_way_to_pay():
    """F-011, ia-seen-16 Kinnan: Endurance with every land tapped and no other green card in the hand."""
    assert ask("Endurance with no green card beside it")[0] == "no"


def test_with_another_green_card_the_evoke_is_left_to_the_older_rules():
    from commander_lab.agents.csi import unpayable
    seen = []
    plain = unpayable._way_shut

    def watch(ctx, name, rules):
        seen.append((name, plain(ctx, name, rules)))
        return seen[-1][1]
    unpayable._way_shut = watch
    try:
        ask("Endurance with no green card beside it", lambda _r, me: swap(me["hand"], "Mirage Mirror", "Llanowar Elves"))
    finally:
        unpayable._way_shut = plain
    assert ("Endurance", False) in seen and ("Endurance", True) not in seen


# ---- Kinnan's extra mana is of the type that the cost still lacks ----------------------------------------------------------------------------

def test_the_type_of_the_extra_mana_is_one_the_payment_needs():
    """ia-fresh-19 Kinnan: {1}{G}{G} from Simic Signet and Waterlogged Grove."""
    pick, _why = ask("Signet and Grove for Invasion of Ikoria")
    assert pick == "1"                              # green


def test_where_either_type_pays_the_general_rule_names_it():
    from commander_lab.agents.csi import colour_pay
    from collections import Counter
    from types import SimpleNamespace
    from commander_lab.agents.csi import resources
    signet = resources.Source(id="a", name="Simic Signet", entry="a", units=(frozenset("G"), frozenset("U")), extra=True)
    ctx = SimpleNamespace(kind="choose_choice", choices=[{"index": 0, "description": "Blue"}, {"index": 1, "description": "Green"}],
                          view=SimpleNamespace(turn=3), req=SimpleNamespace(message="Pick the type of mana to produce"), memory=SimpleNamespace())
    spec = SimpleNamespace(rec=lambda a, score, why, **k: (a["choice"], score))
    for cost, out in (("{1}{G}{U}", []), ("{G}{G}{U}", [("0", -60.0)]), ("{G}{G}{G}", [])):       # the last one is not payable either way
        ctx.memory.csi_paid_with = {"turn": 3, "cost": cost, "sources": [signet], "ability": False, "given": [], "words": Counter(), "legendary": False}
        assert [(str(c), s) for c, s in colour_pay.extra_type(spec, ctx)] == out


# ---- Mana Vault's offer ----------------------------------------------------------------------------------------------------------------------

def test_the_mana_of_a_second_vault_is_gone_when_it_pays_for_the_first():
    """gf-fresh-03 Kinnan, rows 23 and 33: one mana less, counted as two more."""
    assert ask("Two Mana Vaults in the upkeep")[0] == "no"


def test_only_the_tapped_vault_untaps():
    from dataclasses import make_dataclass
    from types import SimpleNamespace
    from commander_lab.agents.csi import kinnan_dev
    P = make_dataclass("P", ["id", "name", "tapped"])
    pos, q = SimpleNamespace(bf=[P(1, "Mana Vault", True), P(2, "Mana Vault", False)]), SimpleNamespace(bf=[P(1, "Mana Vault", True), P(2, "Mana Vault", True)])
    assert [p.tapped for p in kinnan_dev._one_vault(pos, q)] == [False, True]


# ---- a creature given up for a cost ------------------------------------------------------------------------------------------------------------

def test_a_free_commander_goes_before_a_card():
    """ia-fresh-15 RogThras: Samut, cast that turn, went and Rograkh stayed."""
    assert ask("Louisoix's Sacrifice takes a legend")[0] == "Rograkh, Son of Rohgahh"


def test_a_commander_that_costs_more_than_a_card_stays():
    def dear(row, me):
        gone = next(c["id"] for c in me["battlefield"] if c["name"] == "Rograkh, Son of Rohgahh")
        me["battlefield"] = [c for c in me["battlefield"] if c["id"] != gone]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["id"] != gone]
        swap(me["battlefield"], "Samut, Hazoret's Champion", "Rograkh, Son of Rohgahh")
        next(c for c in row["legal"]["choices"] if c["name"].startswith("Samut"))["name"] = "Rograkh, Son of Rohgahh"
    assert ask("Louisoix's Sacrifice takes a legend", dear)[0] == "Rograkh, Son of Rohgahh"         # {2} against Thrasios' {G}{U} and his tax


# ---- lands -------------------------------------------------------------------------------------------------------------------------------------

def test_a_fetched_land_pays_with_the_rock_that_is_on_its_way():
    """F-111, gf-fresh-20 Sisay: Bayou beside Chrome Mox; with a white land and Ertai under the Mox Lotho comes this turn."""
    assert ask("Windswept Heath below Chrome Mox")[0] in ("Savannah", "Tundra", "Plateau")


def test_without_the_rock_the_land_is_chosen_as_before():
    from commander_lab.agents.csi import fetch_colours
    seen = []
    plain = fetch_colours.Need.stays

    def watch(self, land):
        seen.append(plain(self, land))
        return seen[-1]
    fetch_colours.Need.stays = watch
    try:
        ask("Windswept Heath below Chrome Mox", lambda row, _me: row["observation"].update(stack=[s for s in row["observation"]["stack"] if s["name"] != "Chrome Mox"]))
    finally:
        fetch_colours.Need.stays = plain
    assert seen and not any(seen)


def test_a_land_that_enters_tapped_goes_first_where_the_turn_casts_nothing():
    """F-112, gf-fresh-11 Kinnan: Ancient Tomb on turn 1 with nothing to cast."""
    assert ask("Ancient Tomb or Hedge Maze first")[0] == "Hedge Maze"


def test_the_untapped_land_goes_first_where_it_casts_something():
    def with_rock(row, me):
        swap(me["hand"], "Mystic Remora", "Sol Ring")
        me["hand"] = [dict(c, playable=True) if c["name"] == "Sol Ring" else c for c in me["hand"]]
    assert ask("Ancient Tomb or Hedge Maze first", with_rock)[0] != "Hedge Maze"


# ---- a multiplier in the hand or a look for one ------------------------------------------------------------------------------------------------

def test_the_creature_that_multiplies_mana_goes_before_a_look_for_one():
    """F-292, ia-fresh-03 Kinnan: eight mana, Nyxbloom Ancient payable, and seven went into a look."""
    assert ask("Nyxbloom Ancient or a look")[0] == "Nyxbloom Ancient"


def test_a_creature_that_makes_no_mana_waits_for_the_look():
    def plain(row, me):
        swap(me["hand"], "Nyxbloom Ancient", "Consecrated Sphinx")
        me["hand"] = [c for c in me["hand"] if c["name"] != "Consecrated Sphinx"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Nyxbloom Ancient"]
    assert ask("Nyxbloom Ancient or a look", plain)[0] == "Kinnan, Bonder Prodigy"


# ---- a loop that draws under Orcish Bowmasters -------------------------------------------------------------------------------------------------

def test_the_mana_of_many_draws_is_made_before_the_first_one():
    """F-166, ia-fresh-04 Kinnan, rows 177 to 198: four mana a draw, Bowmasters shot Kinnan, and the mana ended."""
    def rich(_row, me):
        me["mana_pool"] = {"C": 8}
    pick, why = ask("Bowmasters over a loop that draws", rich)
    assert pick == "Basalt Monolith" and "goal 64" in why


def test_without_bowmasters_a_draw_is_paid_for_at_once():
    def quiet(row, me):
        me["mana_pool"] = {"C": 8}
        for p in row["observation"]["board"]:
            p["battlefield"] = [c for c in p["battlefield"] if c["name"] != "Orcish Bowmasters"]
    _pick, why = ask("Bowmasters over a loop that draws", quiet)
    assert "goal 64" not in why


# ---- mana that the engine does not list -------------------------------------------------------------------------------------------------------

def test_a_rock_is_cast_with_the_mana_that_kinnan_adds():
    """ia-fresh-13 Kinnan, row 32: nothing listed, Springleaf Drum and Kinnan make the two of Fellwar Stone."""
    assert ask("Drum and Kinnan with nothing listed")[0].startswith("mana:")


def test_a_tapped_kinnan_leaves_the_drum_alone():
    def tapped(_row, me):
        next(c for c in me["battlefield"] if c["name"].startswith("Kinnan"))["tapped"] = True
    assert ask("Drum and Kinnan with nothing listed", tapped)[0] == "no"


def test_an_untap_spell_pays_for_a_look_that_the_turn_has_not():
    """ia-fresh-14 Kinnan, row 50: six mana, and eight with Dramatic Reversal."""
    pick, why = ask("Dramatic Reversal for a look")
    assert pick.startswith("mana:") and "Dramatic Reversal" in why

    def floated(_row, me):
        me["mana_pool"] = {"U": 4}
        for c in me["battlefield"]:
            c["tapped"] = c["tapped"] or c["name"] in ("Birds of Paradise", "Chrome Mox")
    assert ask("Dramatic Reversal for a look", floated)[0] == "Dramatic Reversal"


def test_an_untap_spell_waits_where_it_pays_for_no_look():
    def poorer(_row, me):
        next(c for c in me["battlefield"] if c["name"] == "Gemstone Caverns")["tapped"] = True
        next(c for c in me["battlefield"] if c["name"] == "Breeding Pool")["tapped"] = True
    assert ask("Dramatic Reversal for a look", poorer)[0] == "no"


# ---- what multiplies mana before what spends it, and the mana of one kind of spell ---------------------------------------------------------------

def test_kinnan_goes_before_a_draw_that_costs_four():
    """F-292's kin, gf-fresh-22 RogThras, rows 52 to 55: Kinnan came last beside Cryptolith Rite."""
    assert ask("Kinnan beside Cryptolith Rite")[0] == "Kinnan, Bonder Prodigy"


def test_with_too_few_taps_left_the_older_order_stays():
    def asleep(_row, me):
        for c in me["battlefield"]:
            c["tapped"] = c["tapped"] or c["name"] in ("Cloud of Faeries", "Rograkh, Son of Rohgahh")
    assert "give its mana back" not in ask("Kinnan beside Cryptolith Rite", asleep)[1]


def _kept(change=None):
    from commander_lab.agents.csi import payment, specialist
    got, plain = [], specialist.CsiSpecialist.evaluate

    def watch(self, ctx, *a, **k):
        got.append(ctx)
        return plain(self, ctx, *a, **k)
    specialist.CsiSpecialist.evaluate = watch
    try:
        ask("Thrasios beside Swan Song", change)
    finally:
        specialist.CsiSpecialist.evaluate = plain
    return payment.keep_hand(got[-1], {"choice": "p10"}, "GREEN,p157:1")


def test_mana_for_legendary_spells_does_not_stand_in_for_an_answer():
    """F-074, ia-fresh-12 RogThras, row 72: Tropical Island paid for Thrasios, though Delighted Halfling's blue does, and Swan Song lost its mana."""
    assert _kept() == "GREEN,p59:1"


def test_without_another_source_the_payment_stands():
    def tapped(_row, me):
        next(c for c in me["battlefield"] if c["name"] == "Delighted Halfling")["tapped"] = True
    assert _kept(tapped) == "GREEN,p157:1"


def test_a_free_card_in_the_hand_is_no_multiplier():
    """Pact of Negation costs nothing, too: the rule above asked for its cast where it was not castable."""
    def pact(_row, me):
        swap(me["hand"], "Phantasmal Image", "Pact of Negation")
    assert ask("Kinnan beside Cryptolith Rite", pact)[0] == "Kinnan, Bonder Prodigy"

    def alone(row, me):
        pact(row, me)
        me["hand"] = [c for c in me["hand"] if c["name"] != "Kinnan, Bonder Prodigy"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Kinnan, Bonder Prodigy"]
    pick, why = ask("Kinnan beside Cryptolith Rite", alone)
    assert pick != "Pact of Negation" and "rog lines" in why


# ---- answers in the hand -------------------------------------------------------------------------------------------------------------------------

def test_a_set_up_plays_the_fetch_land_and_keeps_the_channel():
    """F-080, ia-seen-09 Kinnan, row 85: a committed set-up put Otawara down beside Flooded Strand."""
    assert ask("Otawara or Flooded Strand")[0] == "Flooded Strand"


def test_a_fetch_land_that_finds_no_such_colour_leaves_otawara_the_drop():
    def black(row, me):
        swap(me["hand"], "Flooded Strand", "Marsh Flats")
        next(c for c in row["legal"]["choices"] if c["name"] == "Flooded Strand")["name"] = "Marsh Flats"
    assert ask("Otawara or Flooded Strand", black)[0] == "Otawara, Soaring City"


def test_permanents_are_worth_no_more_of_the_turn_than_the_mana_that_is_left():
    """F-074, ia-fresh-16 Sisay, row 106: three mana of five left, and two permanents for five counted as the whole turn against Cyclonic Rift."""
    pick, _why = ask("The Cabbage Merchant or Cyclonic Rift")
    assert pick not in ("The Cabbage Merchant", "Samut, Hazoret's Champion")


def test_with_the_whole_turn_left_the_permanents_go_first():
    def fresh(_row, me):
        for c in me["battlefield"]:
            c["tapped"] = False
    assert ask("The Cabbage Merchant or Cyclonic Rift", fresh)[0] != "no"


def test_a_bounce_held_for_the_greatest_danger_goes_at_no_lesser_one():
    """F-001, ia-fresh-20 RogThras, row 53: Cyclonic Rift, held for Hashaton's Wishclaw Talisman, went at Blue Farm's Kraum in Blue Farm's turn."""
    pick, why = ask("Cyclonic Rift held for the Talisman")
    assert pick == "no", why


def test_with_nothing_better_elsewhere_it_goes_at_the_one_whose_turn_it_is():
    def alone(row, _me):
        for p in row["observation"]["board"]:
            if p["name"] in ("Hashaton", "Kinnan"):
                p["battlefield"] = []
    assert ask("Cyclonic Rift held for the Talisman", alone)[0] == "Cyclonic Rift"
