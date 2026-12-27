"""Mistakes of round 23 that a pilot made by the rules, asked again as they were recorded; beside each, a near board where the old answer stays."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-mistakes.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


# ---- endless mana (F-028) --------------------------------------------------------------------------------------------------------------

def test_single_draws_look_for_a_card_that_wins_when_the_library_may_not_be_drawn():
    """Orcish Bowmasters take a life for each card: 51 cards are too many at 32 life, a few are not."""
    pick, why = ask("draws under Bowmasters")
    assert "Prophet of Distortion" in why and "wins" in why, (pick, why)


def test_no_draw_when_our_life_is_short_of_the_cards_it_takes():
    pick, why = ask("draws under Bowmasters", lambda row, me: me.update(life=7))
    assert pick in ("no", "Basalt Monolith") and "Prophet of Distortion" not in why, (pick, why)      # what floats may untap the Monolith


def test_endless_mana_makes_the_colours_of_what_draws():
    """Mirage Mirror as an opponent's Arcane Signet is {U}{U} with Kinnan: Consecrated Sphinx."""
    pick, why = ask("endless mana and a Sphinx")
    assert pick == "Basalt Monolith" and "committed set-up" in why, (pick, why)


def test_the_mirror_needs_a_card_that_draws():
    def other(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Consecrated Sphinx"]
    pick, why = ask("endless mana and a Sphinx", other)
    assert pick == "Mirage Mirror" and "set-up" not in why, (pick, why)


def _mirror_in_play(row, me):
    text = "{2}: {this} becomes a copy of target artifact, creature, enchantment, or land until end of turn."
    me["hand"] = [c for c in me["hand"] if c["name"] != "Mirage Mirror"]
    me["battlefield"].append({"name": "Mirage Mirror", "id": "p47", "tapped": False, "rules": [text]})
    me["mana_pool"] = {"C": 9}
    row["legal"]["choices"] = [{"name": "Mirage Mirror", "id": "p47", "index": 0, "action": "activate", "playable_abilities": [text]}]


def test_a_mirror_cast_this_turn_becomes_no_creature_that_has_to_tap(monkeypatch):
    """Bloom Tender's {G}{U} would pay a look; an artifact that came this turn and becomes a creature cannot tap (the view marks only creatures)."""
    rows = json.loads(json.dumps(ROWS["endless mana and a Sphinx"]))
    rows["rows"] = rows["rows"] * 2
    monkeypatch.setattr(planning, "ROWS", {"now": rows, "before": ROWS["endless mana and a Sphinx"]})
    asked = []

    def second(row, me):
        asked.append(1)
        if len(asked) == 2:
            _mirror_in_play(row, me)
    pick, why = ask("now", second)
    assert pick == "Mirage Mirror" and "Bloom Tender" not in why and "Arcane Signet" in why, (pick, why)
    pick, why = ask("before", _mirror_in_play)
    assert pick == "Mirage Mirror" and "Bloom Tender" in why, (pick, why)


# ---- Crop Rotation ---------------------------------------------------------------------------------------------------------------------

def test_crop_rotation_brings_the_land_that_counts_our_creatures():
    """Five creatures: Gaea's Cradle pays for Nyxbloom Ancient this turn; Treasure Vault left three mana floating."""
    pick, why = ask("five creatures and Crop Rotation")
    assert pick == "Crop Rotation" and "Gaea's Cradle" in why, (pick, why)


def test_with_one_creature_that_land_is_not_asked_for():
    def alone(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] not in ("Badgermole Cub", "Enduring Vitality", "Spellskite", "Ancient Tomb")]
    _pick, why = ask("five creatures and Crop Rotation", alone)
    assert "Gaea's Cradle" not in why, why


# ---- Kinnan's look that the engine does not list --------------------------------------------------------------------------------------------

def test_the_mana_is_floated_for_a_look_the_engine_does_not_list():
    pick, why = ask("a look the engine does not list")
    assert pick.startswith("mana:") and "Kinnan's look" in why, (pick, why)


def test_nothing_is_floated_when_the_look_is_not_paid():
    def poorer(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] not in ("Lotus Petal", "Treasure Vault")]
    pick, why = ask("a look the engine does not list", poorer)
    assert not pick.startswith("mana:"), (pick, why)


def test_a_permanent_in_hand_goes_before_that_look():
    def cub(row, me):
        me["hand"].append({"name": "Fyndhorn Elves", "id": "p900", "mana_cost": "{G}", "power": "1", "toughness": "1", "rules": ["{T}: Add {G}."]})
        row["legal"]["choices"].append({"name": "Fyndhorn Elves", "id": "p900", "index": 9, "action": "cast", "mana_cost": "{G}"})
    pick, why = ask("a look the engine does not list", cub)
    assert pick == "Fyndhorn Elves", (pick, why)


# ---- the colour left over from a payment -------------------------------------------------------------------------------------------------------

def _tapped(name, **pool):
    def change(row, me):
        next(c for c in me["battlefield"] if c["name"] == name)["tapped"] = True
        me["mana_pool"] = pool
    return change


def test_a_source_of_any_colour_that_pays_the_generic_part_is_floated_with_its_colour_named():
    """The engine asks no colour for a generic part and took {W}; Nature's Rhythm needs the {G} that Kinnan adds."""
    pick, why = ask("Birds of Paradise pay for Reshape")
    assert pick == "mana:p25" and "for G" in why, (pick, why)


def test_with_that_mana_floating_the_spell_is_cast_and_the_win_goes_on():
    pick, why = ask("Birds of Paradise pay for Reshape", _tapped("Birds of Paradise", G=2))
    assert pick == "Reshape" and "[win]" in why and "Nature's Rhythm" in why, (pick, why)


# ---- a commander with another card's text ------------------------------------------------------------------------------------------------------

def test_a_commander_in_play_under_another_text_is_not_cast():
    """Deadpool has Kinnan's text box. "Cast Kinnan" was sent to the permanent, whose ability is '{3}, Sacrifice this creature'."""
    pick, why = ask("Kinnan with another card's text")
    assert pick != "Kinnan, Bonder Prodigy" and "cast Kinnan" not in why, (pick, why)


def test_from_the_command_zone_he_is_still_cast():
    def away(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "Kinnan, Bonder Prodigy"]
        k = next(c for c in row["legal"]["choices"] if c["name"] == "Kinnan, Bonder Prodigy")
        k["playable_abilities"] = ["Cast Kinnan, Bonder Prodigy"]
        if "commanders" in me:
            me["commanders"] = ["Kinnan, Bonder Prodigy"]
    _pick, why = ask("Kinnan with another card's text", away)
    assert "cast Kinnan" in why, why


# ---- convoke ---------------------------------------------------------------------------------------------------------------------------------

def _chord(monkeypatch, change=None, bridge=True):
    """(the answer's parameters, why) with creatures that may be tapped for a convoke spell."""
    from commander_lab.agents.csi import convoke
    from commander_lab.agents.csi.player import CsiPlayer
    got, decide = [], CsiPlayer.decide
    monkeypatch.setattr(convoke, "on", lambda ctx: bridge)
    monkeypatch.setattr(CsiPlayer, "decide", lambda self, req: got.append(decide(self, req)) or got[-1])
    _pick, why = ask("creatures pay for Chord of Calling", change)
    return got[-1].params, why


def test_creatures_pay_the_colours_of_a_tutor_while_the_engine_runs(monkeypatch):
    """Kinnan and Elvish Spirit Guide are two green for Chord of Calling: the win is there this turn, not the next."""
    params, why = _chord(monkeypatch)
    assert "[win] committed" in why and "Chord of Calling" in why, (params, why)


def test_the_payment_names_the_mana_first_and_then_the_creatures(monkeypatch):
    def running(row, me):
        for c in me["battlefield"]:
            c["tapped"] = c["name"] not in ("Kinnan, Bonder Prodigy", "Elvish Spirit Guide")
        me["mana_pool"] = {"C": 9, "G": 1}
    params, why = _chord(monkeypatch, running)
    plan = str(params.get("mana_plan")).split(",")
    assert params["choice"] == "p11" and plan[-2:] == ["convoke:p176:G", "convoke:p5:G"] and "GREEN" in plan[:-2], (params, why)


def test_without_the_bridge_the_old_set_up_stands(monkeypatch):
    params, why = _chord(monkeypatch, bridge=False)
    assert params["choice"] == "p11" and "[set-up]" in why, (params, why)


# ---- Blue Farm's Grinding Station loop -------------------------------------------------------------------------------------------------------

def test_a_ready_chrome_mox_is_half_of_the_oracles_blue():
    """Spider-Woman makes our artifacts enter tapped. Tundra and the Chrome Mox in play are the {U}{U}: Breach wins this turn."""
    pick, why = ask("Chrome Mox is half of the Oracle's blue")
    assert pick == "Underworld Breach" and "breach_grinding_station" in why, (pick, why)


def test_a_tapped_chrome_mox_is_not():
    def tapped(row, me):
        next(c for c in me["battlefield"] if c["name"] == "Chrome Mox")["tapped"] = True
    _pick, why = ask("Chrome Mox is half of the Oracle's blue", tapped)
    assert "breach_grinding_station" not in why, why


def test_the_mox_gives_its_blue_once_and_before_it_is_sacrificed():
    from commander_lab.agents.csi import bf_station as B
    p = B.Pos(30, frozenset({B.ORACLE}), frozenset(), 4, frozenset(), 0, {B.CHROME: True}, u=1, gem=True)
    assert B.step(p) == ("tap", B.CHROME)
    q = B._use(p, B.CHROME)
    assert (q.u, q.gem) == (2, False) and B.step(q) == ("mill", B.CHROME)
    back = B._enter(B._mill(q, B.CHROME, frozenset(), 3), B.CHROME)
    assert B._use(back, B.CHROME).u == 2
