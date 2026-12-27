"""Which mana and which cheap plays come first (round 24): is a card payable through a rock, a copy or a free artifact in between, and what the table forbids.
The recorded rows are asked again as they were; siblings and near boards are made from them."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning
from tests import test_r24_last_look as rows
from tests.test_r24_last_look import drop, turn_into

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-develop2.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)
    monkeypatch.setattr(rows, "ROWS", ROWS)


def ask(key, change=None):
    return rows.ask(key, change)


def on_table(row, name):
    """The opponents' permanents of that name."""
    return [p for q in row["observation"]["board"] if not q.get("is_you") for p in q.get("battlefield") or [] if p["name"] == name]


# ---- land_choice.py ----------------------------------------------------------------------------------------------------------------------------
def test_a_land_is_not_played_for_what_the_table_forbids():
    """tr-r24 ia-fresh-01 s1 row 8: City of Traitors for an Arcane Signet that Lavinia does not allow with one land."""
    assert ask("Lavinia")[0] in ("Command Tower", "Tundra")
    assert ask("Lavinia", lambda row, me: turn_into(row, me, "Arcane Signet", "Talisman of Dominance"))[0] in ("Command Tower", "Tundra")


def test_nor_for_a_spell_that_the_table_makes_too_dear():
    def thalia(row, me):
        for p in on_table(row, "Lavinia, Azorius Renegade"):
            p.update(name="Thalia, Guardian of Thraben", rules=["First strike", "Noncreature spells cost {1} more to cast."])
    assert ask("Lavinia", thalia)[0] in ("Command Tower", "Tundra")


def test_without_the_ban_the_land_that_makes_two_goes_down():
    def free(row, me):
        for p in on_table(row, "Lavinia, Azorius Renegade"):
            p.update(name="Bear Cub", rules=[])
    name, why = ask("Lavinia", free)
    assert name == "City of Traitors" and "two turns" in why or name == "Chrome Mox"


def test_the_land_that_pays_for_the_new_hand_goes_down():
    """tr-r24 gf-seen-01 s0 row 38 (F-128): Ancient Tomb pays for Grim Monolith or Timetwister; Bloodstained Mire for the Monolith alone, whose mana was counted this turn and next."""
    assert ask("Monolith, then Twister")[0] == "Ancient Tomb"
    assert ask("Monolith, then Twister", lambda row, me: turn_into(row, me, "Timetwister", "Windfall"))[0] == "Ancient Tomb"


def test_the_land_that_pays_through_the_rock_goes_down():
    """The One Ring: {C}{C} for the Monolith, its three and the blue."""
    assert ask("Monolith, then Twister", lambda row, me: turn_into(row, me, "Timetwister", "The One Ring"))[0] == "Ancient Tomb"


def test_with_nothing_for_the_two_colourless_the_fetch_land_stays_first():
    def plain(row, me):
        for n in ("Timetwister", "Grim Monolith", "Defense Grid"):
            drop(row, me, n)
    assert ask("Monolith, then Twister", plain)[0] == "Bloodstained Mire"


# ---- interact/keep.py: what floats now pays for a play, and the answer keeps its land ---------------------------------------------------------------
def test_a_play_that_floating_mana_pays_for_does_not_wait_for_the_answers_mana():
    """tr-r24 ia-seen-12 s0 row 72 (F-376): {G} floats, Delighted Halfling makes the blue, Tropical Island stays for Swan Song."""
    assert ask("green floats")[0] == "Thrasios, Triton Hero"


def test_so_does_a_card_of_the_hand():
    def held(name, cost, floats):
        def change(row, me):
            me["hand"].append({"name": name, "id": "p990"})
            me["mana_pool"] = {"G": floats}
            row["legal"]["choices"] = [{"id": "p990", "index": 0, "name": name, "action": "cast", "mana_cost": cost}]
            for p in me["battlefield"]:
                if p["name"] == "Delighted Halfling":
                    p.update(name="Llanowar Elves", rules=["{T}: Add {G}."])
        return change
    for name, cost, floats, cast in (("Bloom Tender", "{1}{G}", 1, True), ("Endurance", "{1}{G}{G}", 1, False)):
        got, why = ask("green floats", held(name, cost, floats))
        assert (got == name) == cast, (name, got, why)                                  # the last one takes the land too


def test_the_play_waits_where_the_answer_would_lose_its_land():
    def tapped(_row, me):
        for p in me["battlefield"]:
            if p["name"] == "Delighted Halfling":
                p["tapped"] = True
    assert ask("green floats", tapped)[0] == "no"


# ---- between.py: a free artifact in between ---------------------------------------------------------------------------------------------------------
MOX = "Chrome Mox, no imprint"


def test_a_free_artifact_goes_down_where_it_makes_mox_opal_pay():
    """tr-r24 gf-fresh-06 s3 row 16 (F-222): the third artifact, a Chrome Mox with nothing to imprint, and Tymna is cast on turn 1."""
    name, why = ask(MOX)
    assert name == "Chrome Mox" and "Tymna" in why


def test_so_does_another_free_artifact_and_for_a_card_of_the_hand():
    assert ask(MOX, lambda row, me: turn_into(row, me, "Chrome Mox", "Paradise Mantle"))[0] == "Paradise Mantle"

    def study(_row, me):
        me["commanders"] = []
        me["hand"].append({"name": "Rhystic Study", "id": "p991"})
    name, why = ask(MOX, study)
    assert name == "Chrome Mox" and "Rhystic Study" in why


def test_two_free_artifacts_together():
    def opal_in_hand(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Mox Opal"]
        me["hand"].append({"name": "Mox Opal", "id": "p992"})
        row["legal"]["choices"].append({"id": "p992", "index": 9, "name": "Mox Opal", "action": "cast"})
    name, why = ask(MOX, opal_in_hand)
    assert name in ("Chrome Mox", "Mox Opal") and "Tymna" in why


def test_a_blank_mox_that_opens_nothing_stays_in_hand():
    def other(_row, me):
        for p in me["battlefield"]:
            if p["name"] == "Mox Opal":
                p.update(name="Tormod's Crypt", rules=["{T}, Sacrifice {this}: Exile target player's graveyard."])
    assert ask(MOX, other)[0] != "Chrome Mox"

    def spent(_row, me):
        for p in me["battlefield"]:
            if p["name"] == "Underground Sea":
                p["tapped"] = True
    assert ask(MOX, spent)[0] != "Chrome Mox"


# ---- kinnan_dev.py: the set-up search -----------------------------------------------------------------------------------------------------------------
@pytest.fixture
def routes(monkeypatch):
    """The set-ups the search takes, as (kind, card, what it becomes or finds)."""
    from commander_lab.agents.csi import kinnan_dev
    got, plain = [], kinnan_dev.setup_route

    def watch(pos):
        out = plain(pos)
        got.append([(st.kind, st.name, (st.picks or ("",))[0]) for st in out.steps] if out is not None else [])
        return out
    monkeypatch.setattr(kinnan_dev, "setup_route", watch)
    return got


def casts(route):
    return [n for k, n, _p in route if k == "cast"]


def test_the_creature_that_makes_mana_comes_before_an_outlet_nothing_pays_for(routes):
    """tr-r24 ia-fresh-10 s0 rows 4 to 8 (F-292): one green on turn 1, Llanowar Elves and Prophet of Distortion, whose ability asks four."""
    ask("Elves or Prophet")
    assert casts(routes[-1]) == ["Llanowar Elves"]
    ask("Elves or Prophet", lambda row, me: turn_into(row, me, "Llanowar Elves", "Birds of Paradise"))
    assert casts(routes[-1]) == ["Birds of Paradise"]


def test_alone_the_outlet_goes_down(routes):
    ask("Elves or Prophet", lambda row, me: drop(row, me, "Llanowar Elves"))
    assert casts(routes[-1]) == ["Prophet of Distortion"]


BIG = ("cast", "Consecrated Sphinx", "")


def test_a_copy_of_a_burst_rock_pays_for_the_big_card(routes):
    """tr-r24 gf-seen-09 s2 rows 40, 44 (F-361): Mirrormade as Mana Vault, tapped as it is, makes four beside Kinnan."""
    for key in ("Mirrormade", "Mirrormade, land down"):
        ask(key)
        assert routes[-1][-2:] == [("cast", "Mirrormade", "Mana Vault"), BIG]


def test_also_of_an_opponents_rock(routes):
    def theirs(row, me):
        rock = next(p for p in me["battlefield"] if p["name"] == "Mana Vault")
        me["battlefield"].remove(rock)
        next(q for q in row["observation"]["board"] if not q.get("is_you"))["battlefield"].append(dict(rock, name="Grim Monolith", id="p995", rules=[
            "{this} doesn't untap during your untap step.", "{T}: Add {C}{C}{C}.", "{4}: Untap {this}."]))
    ask("Mirrormade, land down", theirs)
    assert routes[-1] == [("cast", "Mirrormade", "Grim Monolith"), BIG]


def test_a_big_card_our_mana_casts_already_needs_no_copy(routes):
    ask("Mirrormade, land down", lambda row, me: turn_into(row, me, "Consecrated Sphinx", "Seedborn Muse"))
    assert ("cast", "Mirrormade", "Mana Vault") not in routes[-1]


def test_without_a_big_card_the_copy_is_a_rock_that_untaps(routes):
    def small(row, me):
        for n in ("Consecrated Sphinx", "Hullbreaker Horror"):
            drop(row, me, n)
    ask("Mirrormade, land down", small)
    assert ("cast", "Mirrormade", "Mana Vault") not in routes[-1]
