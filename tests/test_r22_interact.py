"""What round 22's games showed about our answers to the opponents: recorded positions, asked again, and beside each one where the old play is right."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-interact.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def seat(row, name):
    return next(b for b in row["observation"]["board"] if b["name"] == name)


# F-142: a bounce goes on the turn of whose permanent it returns
@pytest.mark.parametrize("key,card", [
    ("maw at Sisay", "Into the Flood Maw"),                            # our own Mirage Mirror on the stack
    ("chain for the plan", "Chain of Vapor"),                          # a plan's step for 0.01 more chance to win next turn
    ("town over a creature", "This Town Ain't Big Enough"),
    ("channel at basalt", "Otawara, Soaring City"),                    # the general adviser's level for a danger
    ("rift in the draw step", "Cyclonic Rift"),
    ("snapback in an upkeep", "Snapback"),                             # another player's turn, their own ability on the stack
    ("snapback behind the commander", "Snapback"),
])
def test_a_bounce_waits_for_its_owners_turn(key, card):
    assert ask(key)[0] != card


def test_a_bounce_still_goes_at_what_stops_our_plays():
    def locked(row, me):
        seat(row, "Sisay")["battlefield"].append({"name": "Drannith Magistrate", "id": "dm1", "is_creature": True, "power": 1, "toughness": 3, "tapped": False,
                                                  "types": ["Creature"], "mana_cost": "{1}{W}", "mana_value": 2,
                                                  "rules": ["Your opponents can't cast spells from anywhere other than their hands."]})
    assert ask("maw at Sisay", locked)[0] == "no"                      # our Mirage Mirror is on the stack: the mana waits for it (waiting.py)

    def resolved(row, me):
        locked(row, me)
        row["message"], row["observation"]["stack"] = "Play spells and abilities", []
        me["battlefield"].append({"name": "Mirage Mirror", "id": "mm1", "tapped": False, "types": ["Artifact"], "rules": []})
    assert ask("maw at Sisay", resolved)[0] == "Into the Flood Maw"    # in the same main phase


# F-142, F-074: and its mana is there on that turn
def test_a_weak_free_answer_does_not_release_the_mana_of_a_strong_one(monkeypatch):
    assert ask("snap mana")[0] == "no"                                 # Mental Misstep does not stop Kinnan's monolith, Snap does

    def calm(row, me):
        for b in row["observation"]["board"]:
            if not b.get("is_you"):
                b["battlefield"] = [p for p in b["battlefield"] if p["name"] in ("Breeding Pool", "Llanowar Elves", "City of Brass")]
    assert ask("snap mana", calm)[0] == "no"                           # nothing else to buy: Silas Renn is never cast (owner's ruling, F-324)
    from commander_lab.agents.csi import specialist
    monkeypatch.setattr(specialist, "COLOURS_ALONE", frozenset())      # with a commander that may be cast, the mana is free: nobody is near a win
    assert ask("snap mana", calm)[0] == "Silas Renn, Seeker Adept"
    assert ask("snap mana")[0] == "no"


# F-071: endless mana in play and nothing to spend it on: what finds the outlet is the win
def test_a_planeswalkers_search_is_the_missing_outlet():
    assert ask("tezzeret for an outlet")[0] == "Force of Negation"

    def harmless(row, me):
        row["observation"]["stack"][0].update(name="Teferi, Time Raveler", rules=[])
        kin = seat(row, "Kinnan")
        kin["battlefield"] = [p for p in kin["battlefield"] if p["name"] not in ("Basalt Monolith", "Kinnan, Bonder Prodigy")]
    assert ask("tezzeret for an outlet", harmless)[0] == "no"


# F-256: the spell that brings the engine back is the engine
@pytest.mark.parametrize("key,card", [("reclamation at breach", "Flusterstorm"), ("reclamation and flare", "Flare of Denial")])
def test_the_return_of_the_engine_is_countered(key, card):
    assert ask(key)[0] == card

    def signet(row, me):
        top = row["observation"]["stack"][-1]
        gone = next(g for g in seat(row, "BlueFarm")["graveyard"] if g["name"] == "Arcane Signet")
        top["targets"] = [{"name": "Arcane Signet", "id": gone["id"]}]
    assert ask(key, signet)[0] == "no"


# F-267: the blue creature may be our commander
def test_flare_of_denial_is_free_with_a_commander():
    assert ask("flare with thrasios")[0] == "Flare of Denial"

    def red_only(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Thrasios, Triton Hero"]
    assert ask("flare with thrasios", red_only)[0] == "no"


# F-001: what it was cast for is what it takes
def test_a_search_finds_what_it_was_cast_for():
    assert ask("rotation for cradle")[0] == "Gaea's Cradle"

    def gone(row, me):
        row["legal"]["choices"] = [c for c in row["legal"].get("choices") or [] if c.get("name") != "Gaea's Cradle"]
    assert ask("rotation for cradle", gone)[0] == "Breeding Pool"


def test_a_graveyard_goes_back_where_the_pieces_lie():
    assert ask("endurance on whom")[0] == "BlueFarm"

    def spent(row, me):
        seat(row, "BlueFarm")["graveyard"] = []
        seat(row, "RogThras")["graveyard"].append({"name": "Finale of Devastation", "id": "fd1"})
    assert ask("endurance on whom", spent)[0] != "BlueFarm"


def test_the_record_names_the_permanent_the_removal_goes_to():
    card, why = ask("rollick at kinnan")
    assert card == "Deadly Rollick" and "goes to Kinnan, Bonder Prodigy" in why


# F-053: a lock that keeps our own win away is removed on our turn (our commander in play, its line known)
def test_the_totem_that_stops_our_line_goes():
    assert ask("decay under a totem")[0] == "Abrupt Decay"

    def free(row, me):
        for b in row["observation"]["board"]:
            b["battlefield"] = [p for p in b["battlefield"] if p["name"] != "Cursed Totem"]
    assert ask("decay under a totem", free)[0] != "Abrupt Decay"


# F-077: a new hand for everybody helps whoever wins sooner with it
def test_no_wheel_for_the_player_who_wins_next():
    assert ask("wheel for their hands")[0] != "Windfall"

    def quiet(row, me):
        sis = seat(row, "Sisay")
        sis["battlefield"] = [p for p in sis["battlefield"] if p["name"] in ("Bayou", "Plateau", "Savannah")]
    assert ask("wheel for their hands", quiet)[0] == "Windfall"


# F-089: what goes on top in our upkeep is drawn at once, so it can be the answer for the next player's win
def test_a_tutor_in_our_upkeep_finds_the_answer():
    assert ask("tutor in the upkeep")[0] == "Vampiric Tutor"

    def calm(row, me):
        for b in row["observation"]["board"]:
            if not b.get("is_you"):
                b["battlefield"] = [p for p in b["battlefield"] if "Land" in (p.get("types") or [])][:2]
    assert ask("tutor in the upkeep", calm)[0] == "no"


# F-075: a search for one kind of card our deck does not hold finds nothing
def test_demonic_counsel_waits_for_delirium():
    assert ask("counsel without a demon")[0] != "Demonic Counsel"

    def delirium(row, me):
        me["graveyard"] = [{"name": n} for n in ("Badlands", "Lotus Petal", "Dark Ritual", "Rograkh, Son of Rohgahh", "Gamble")]
    assert ask("counsel without a demon", delirium)[0] == "Demonic Counsel"


# F-078: a tax they can pay twice over is no answer
def test_a_small_tax_is_not_spent_on_nine_open_sources():
    assert ask("flusterstorm at nine lands")[0] != "Flusterstorm"

    def spent(row, me):
        for p in seat(row, "RogThras")["battlefield"]:
            p["tapped"] = True
        me["hand"] = [h for h in me["hand"] if h["name"] != "Commandeer"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Commandeer"]
    assert ask("flusterstorm at nine lands", spent)[0] == "Flusterstorm"


# F-135: one copy of many stops nothing
def test_the_original_of_a_storm_is_left_alone():
    assert ask("one brain freeze of ten")[0] == "no"
    assert ask("misstep at a storm")[0] == "no"                        # eight casts of a loop went by at prompts without a play

    def single(row, me):
        stack = row["observation"]["stack"]
        del stack[1:]
    assert ask("one brain freeze of ten", single)[0] == "Pact of Negation"


@pytest.mark.parametrize("card", ["Flusterstorm", "Mindbreak Trap"])
def test_what_meets_every_copy_still_answers_a_storm(card):
    def held(row, me):
        for x in [*me["hand"], *row["legal"]["choices"]]:
            if x["name"] == "Pact of Negation":
                x["name"] = card
    assert ask("one brain freeze of ten", held)[0] == card


# F-232: and the commander beside the Diamond, as the Diamond beside the commander
def test_the_last_piece_beside_the_diamond_is_countered():
    assert ask("hashaton beside the diamond")[0] == "Subtlety"

    def without(row, me):
        seat(row, "Hashaton")["battlefield"] = [p for p in seat(row, "Hashaton")["battlefield"] if p["name"] != "Lion's Eye Diamond"]
    assert ask("hashaton beside the diamond", without)[0] == "no"
