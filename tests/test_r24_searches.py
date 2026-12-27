"""Round 24: what a play was made for reaches the prompt that asks (F-385, F-350), a search with too few lands takes a land (F-303, F-386), and Jeska's Will is proposed where its mana
has a use, against opponents too (F-383). The rows are asked again as they were recorded; siblings are made from them."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import choice
from commander_lab.players.base import SeatInfo
from tests import test_r21_planning as planning
from tests.test_r23_shared import card, seat, swap
from tests.test_r24_given_up import become

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-searches.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


def ask(key, change=None):
    with pytest.MonkeyPatch.context() as m:
        m.setenv(choice.VARIABLE, "explore")
        m.setattr(planning, "SeatInfo", lambda **k: SeatInfo(**k, choice_seed=ROWS[key]["seed"]))
        return planning.ask(key, change)


def others(row):
    return [p for p in row["observation"]["board"] if not p.get("is_you")]


# ---- the target a play was made for ----------------------------------------------------------------------------------------------------------------
def test_an_untap_of_ours_goes_to_our_own_land():
    """F-385, ia-seen-07 s3 row 224: "missing Gaea's Cradle" in the reason, and an opponent's Gaea's Cradle was untapped."""
    assert ask("Formidable Speaker")[1].count("untaps Ancient Tomb") == 1


def test_the_same_with_another_name_in_the_reason():
    def talon(row, me):
        for p in others(row):
            for c in p["battlefield"]:
                if c["name"] == "Gaea's Cradle":
                    c["name"] = "Earthcraft"
        for c in row["legal"]["choices"]:
            if c["name"] == "Gaea's Cradle":
                c["name"] = "Earthcraft"
    assert ask("Formidable Speaker", talon)[0] == "Ancient Tomb"


def test_the_card_we_search_for_is_no_permanent_of_an_opponent():
    """F-385, ia-fresh-11 s1 row 134: Enlightened Tutor was for our Mana Vault; Derevi's trigger asked, and Kinnan's Mana Vault was chosen to be untapped."""
    from commander_lab.agents.csi import sis_ahead, win_loops
    was = sis_ahead.answer

    def noted(spec, ctx):
        """The play noted last is the search, as it was in the game: from these rows alone the pilot plans another."""
        ctx.memory.__dict__.setdefault(sis_ahead.MEM, {}).update(turn=ctx.view.turn, act=win_loops.LoopAct("cast", "Enlightened Tutor", picks=("Mana Vault",)))
        return was(spec, ctx)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(sis_ahead, "answer", noted)
        name, why = ask("Derevi under a search")
    assert name != "Mana Vault" and "find Mana Vault" not in why


def test_a_land_search_with_no_coloured_land_left_takes_colours():
    """F-350, gf-seen-11 s3 row 42: cast for a red source, it gave up Tropical Island and took Gaea's Cradle."""
    assert ask("Crop Rotation")[0] in ("Command Tower", "City of Brass", "Mana Confluence", "Exotic Orchard")


def test_beside_another_coloured_land_the_piece_of_the_line_comes():
    assert ask("Crop Rotation", lambda r, me: me["battlefield"].append(card("Command Tower", id="t1", tapped=False)))[0] == "Gaea's Cradle"


# ---- few lands -----------------------------------------------------------------------------------------------------------------------------------
def test_a_search_for_the_land_that_pays_for_what_we_hold():
    """F-303, gf-fresh-12 s0 row 23 and ia-seen-12 s2 row 51: Gamble stayed in hand with the land drop open."""
    name, why = ask("Gamble, Rhystic Study")
    assert name == "Gamble" and "Ancient Tomb" in why and "Rhystic Study" in why
    name, why = ask("Gamble, Wheel")
    assert name == "Gamble" and "Wheel of Fortune" in why


def test_another_search_does_the_same():
    def tutor(row, me):
        become(row, me, "Gamble", "Demonic Tutor")
        me["battlefield"].append(card("Badlands", id="b1", tapped=False, is_land=True))
        become(row, me, "Wheel of Fortune", "Necropotence")
        swap(me["battlefield"], "Arcane Signet", "Vexing Bauble")
    name, _ = ask("Gamble, Wheel", tutor)
    assert name in ("Demonic Tutor", "Gamble")


def test_with_a_land_in_hand_nothing_is_searched_for():
    def land(row, me):
        become(row, me, "Flashback", "Badlands")
        next(c for c in me["hand"] if c["name"] == "Badlands")["is_land"] = True
    assert "and it pays for Rhystic Study this turn" not in ask("Gamble, Rhystic Study", land)[1]


def test_a_search_on_one_land_takes_a_land():
    """F-386, ia-fresh-09 s3 row 40: Thassa's Oracle on one Underground Sea, no land in hand."""
    assert ask("Demonic Tutor on one land")[0] == "Ancient Tomb"


def test_with_three_lands_the_piece_comes():
    def lands(row, me):
        for i in range(3):
            me["battlefield"].append(card("Watery Grave", id=f"w{i}", tapped=False, is_land=True))
    assert ask("Demonic Tutor on one land", lands)[0] not in ("Ancient Tomb", "City of Traitors")


# ---- Jeska's Will --------------------------------------------------------------------------------------------------------------------------------
def test_jeskas_will_is_cast_for_a_full_hand_and_three_cards():
    """F-383, ia-fresh-13 s0 row 63 (against opponents) and gf-seen-14 s3 row 16: passed with four mana and seven cards opposite."""
    assert ask("Will beside Birgi")[0] == "Jeska's Will"
    assert ask("Will on turn 1")[0] == "Jeska's Will"


def test_jeskas_will_is_cast_for_a_card_of_the_hand():
    """ia-seen-04 s2 after Paradise Mantle (row 72): Mox Opal is awake, and the red mana pays for Windfall beside it."""
    def mantle_in_play(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Paradise Mantle"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Paradise Mantle"]
        me["battlefield"].append(card("Paradise Mantle", id="m1", tapped=False))
    assert ask("Will, Mantle, Windfall", mantle_in_play)[0] == "Jeska's Will"


def test_with_small_hands_opposite_it_stays():
    def small(row, me):
        for p in others(row):
            p["hand_size"] = 2
    assert ask("Will beside Birgi", small)[0] != "Jeska's Will"


def test_jeskas_will_is_cast_from_the_graveyard_as_well():
    """F-383, gf-fresh-03 s3 row 80: given flashback, it is offered as an ability at {2}{R}; six red floated and were lost."""
    assert ask("Will with flashback")[0] == "Jeska's Will"

    def poor(row, me):
        me["mana_pool"] = {}
    assert ask("Will with flashback", poor)[0] != "Jeska's Will"


def test_no_search_for_an_opponent_who_takes_the_card():
    """ia-fresh-23 s0 row 132: Tezzeret's search under Opposition Agent."""
    assert "for Lion's Eye Diamond" not in ask("Tezzeret under Opposition Agent")[1]

    def gone(row, me):
        for p in others(row):
            p["battlefield"] = [c for c in p["battlefield"] if c["name"] != "Opposition Agent"]
    assert "Tezzeret, Cruel Captain for " in ask("Tezzeret under Opposition Agent", gone)[1]


# ---- the card on top -----------------------------------------------------------------------------------------------------------------------------
def test_the_card_put_on_top_is_not_shuffled_away():
    """F-055, gf-fresh-08 s3 row 14: Scheming Symmetry put Reanimate on top, and Polluted Delta, cracked to thin the deck, shuffled it away."""
    assert ask("Symmetry, then a fetch land")[0] == "no"


def test_once_it_is_drawn_the_fetch_land_is_free():
    def drawn(row, me):
        if any(c.get("name") == "Polluted Delta" and c.get("action") == "activate" for c in row["legal"].get("choices") or []):
            me["library_size"] -= 1
    assert ask("Symmetry, then a fetch land", drawn)[0] == "Polluted Delta"


def test_what_a_search_does_with_the_library_is_read_from_its_text():
    from types import SimpleNamespace

    from commander_lab.agents.csi import one_top
    from tests.test_r23_shared import CAT
    ctx = SimpleNamespace(catalogue=CAT)
    assert [one_top.puts(ctx, n) for n in ("Scheming Symmetry", "Vampiric Tutor", "Polluted Delta", "Gamble", "Brainstorm")] == ["top", "top", "shuffles", "shuffles", None]
