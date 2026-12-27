"""The card that is given up (round 24): cleanup, a deck's own seven, an imprint, the card exiled for Force of Will. What does nothing here goes first, whatever
its kind and whichever part chooses; an answer that can be cast stays when the clock asks for it; a piece of an announced win stays. The rows are asked again as they were
recorded; beside each, siblings made from one, and a near board where the old answer stays."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import choice, own_pieces
from commander_lab.players.base import SeatInfo
from tests import test_r21_planning as planning
from tests.test_r23_shared import card, seat, swap

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-given-up.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


def ask(key, change=None):
    """As the seat was asked, with what it drew in that game."""
    with pytest.MonkeyPatch.context() as m:
        m.setenv(choice.VARIABLE, "explore")
        m.setattr(planning, "SeatInfo", lambda **k: SeatInfo(**k, choice_seed=ROWS[key]["seed"]))
        return planning.ask(key, change)


def kept(why):
    """The seven of a cleanup, from what is said of the first card that goes."""
    return set(why.split("cleanup: keep ")[1].split(";")[0].replace("Delney, Streetwise", "Delney Streetwise").split(", "))


def become(row, me, old, new):
    """A card of the hand is another one, where it is offered too."""
    swap(me["hand"], old, new)
    for c in row["legal"]["choices"]:
        if c["name"] == old:
            c["name"] = new


# ---- a deck's own seven -------------------------------------------------------------------------------------------------------------------------
def test_a_free_answer_has_a_place_in_the_seven_when_they_win_before_us():
    """F-130, ia-seen-06 s1 row 186: Pact of Negation and Mental Misstep went, Hashaton 0.7 turns from its win; the win next turn is as likely with them."""
    got = kept(ask("seven before their win")[1])
    assert {"Pact of Negation", "Diabolic Intent", "Gamble"} <= got


def test_another_answer_and_another_deck():
    """The same with Force of Negation's kin in place of the Pact, and for RogSi, whose seven come by another way (F-354, ia-fresh-02 s1 row 179: one answer of six kept)."""
    got = kept(ask("seven before their win", lambda r, me: become(r, me, "Pact of Negation", "Fierce Guardianship"))[1])
    assert "Fierce Guardianship" in got
    got = kept(ask("five free answers")[1])
    assert len(got & {"Daze", "Commandeer", "Deflecting Swat", "Misdirection", "Fierce Guardianship"}) == 3 and "Demonic Consultation" in got and "Daze" not in got     # no Island to return
    assert got & {"Gemstone Caverns", "Watery Grave"}        # Necropotence: no draw brings the land of next turn


def test_with_nobody_near_no_answer_takes_a_place():
    def bare(row, me):
        for p in row["observation"]["board"]:
            if not p.get("is_you"):
                p["battlefield"] = [c for c in p["battlefield"] if c.get("name") in ("Island", "Swamp")]
    assert "Pact of Negation" not in ask("seven before their win", bare)[1]


def test_a_search_that_finds_nothing_is_none_of_the_seven():
    """F-130, ia-fresh-01 s0 row 143: Demonic Counsel without four card types, Wishclaw Talisman and Lim-Dul's Vault discarded."""
    got = kept(ask("Demonic Counsel")[1])
    assert "Demonic Counsel" not in got and {"Wishclaw Talisman", "Lim-Dul's Vault"} <= got


def test_with_four_types_in_the_graveyard_it_is():
    got = kept(ask("Demonic Counsel", lambda r, me: me["graveyard"].extend([card("Sol Ring", id="g1"), card("Gitaxian Probe", id="g2"), card("Ragavan, Nimble Pilferer", id="g3")]))[1])
    assert "Demonic Counsel" in got


def test_hashatons_seven_are_chosen_by_the_win_they_make():
    """F-334, gf-fresh-10 s1 row 110: Cabal Ritual, without which next turn does not win, went before a third search."""
    assert ask("Hashaton's seven")[0] == "Imperial Seal"


# ---- one card at a time -------------------------------------------------------------------------------------------------------------------------
def test_a_land_beyond_the_next_drops_goes_before_a_free_answer():
    """F-130, ia-fresh-17 s0 row 82."""
    assert ask("four lands")[0] in ("Polluted Delta", "Verdant Catacombs", "Gemstone Caverns", "Volcanic Island")


def test_the_last_two_lands_stay():
    def two(row, me):
        for n in ("Polluted Delta", "Verdant Catacombs"):
            become(row, me, n, "Commandeer")
    assert ask("four lands", two)[0] not in ("Gemstone Caverns", "Volcanic Island")


def test_a_copy_of_the_card_whose_entering_wins_is_a_piece():
    """F-352, ia-seen-03 s2 row 320: Flash Photography with Thassa's Oracle in play and Demonic Consultation in hand."""
    assert ask("a second Oracle")[0] != "Flash Photography"


def test_without_the_partner_it_is_none():
    assert "keep Flash Photography" not in ask("a second Oracle", lambda r, me: become(r, me, "Demonic Consultation", "Snap"))[1]
    assert own_pieces.COPIES.search("Create a token that's a copy of target creature you control, except it has haste.")


# ---- a cost ------------------------------------------------------------------------------------------------------------------------------------
def test_the_mox_takes_a_shield_before_a_piece_of_the_win():
    """F-103, ia-seen-05 s3 row 44: Tainted Pact, one spell before Intuition for Thassa's Oracle; Grand Abolisher beside it."""
    assert ask("Tainted Pact under the Mox")[0] == "Grand Abolisher"
    assert ask("Tainted Pact under the Mox", lambda r, me: become(r, me, "Tainted Pact", "Demonic Consultation"))[0] == "Grand Abolisher"


def test_the_mox_takes_the_card_our_life_cannot_pay():
    """F-103, ia-fresh-04 s2 row 306: Ranger-Captain of Eos went, Ad Nauseam stayed at 4 life."""
    assert ask("Ad Nauseam at 4 life")[0] == "Ad Nauseam"


def test_the_mox_takes_the_second_copy_of_a_legend():
    assert ask("Ad Nauseam at 4 life", lambda r, me: become(r, me, "Ad Nauseam", "Tymna the Weaver"))[0] == "Tymna the Weaver"


def test_with_life_to_pay_ad_nauseam_is_no_dead_card():
    assert ask("Ad Nauseam at 4 life", lambda r, me: me.update(life=30))[0] != "Ad Nauseam"


def test_a_piece_of_the_win_we_announced_is_not_exiled():
    """F-103, ia-seen-19 s2 row 87: the set-up said "the next turn wins, Tezzeret the Seeker X=3", and Force of Will took him; Mindbreak Trap lay beside him."""
    assert ask("announced win")[0] == "Mindbreak Trap"


def test_a_win_that_lost_what_it_stands_on_promises_nothing():
    """F-103, ia-fresh-11 s0 row 98: the set-up's Tezzeret was countered and Grim Monolith never came; Dramatic Reversal goes, Gilded Drake stops Sisay later."""
    assert ask("a promise broken")[0] == "Dramatic Reversal"


def test_while_it_stands_its_card_stays():
    def there(row, me):
        if "blue card" in str(row.get("message")):
            me["battlefield"] += [card("Tezzeret the Seeker", id="t9", tapped=False), card("Grim Monolith", id="g9", tapped=False)]
    assert ask("a promise broken", there)[0] == "Gilded Drake"


# ---- before the cleanup -------------------------------------------------------------------------------------------------------------------------
def test_a_free_permanent_is_cast_rather_than_discarded():
    """F-352, ia-fresh-23 s3 row 249 and, with Necropotence's cards to come, ia-fresh-04 s2 row 225."""
    assert ask("Petal before the cleanup")[0] == "Lotus Petal"
    assert ask("Mox before the cleanup")[0] == "Lotus Petal"
    assert ask("Petal before the cleanup", lambda r, me: become(r, me, "Lotus Petal", "Mox Opal"))[0] == "Mox Opal"


def test_with_seven_cards_it_may_wait():
    def fewer(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] not in ("Mental Misstep", "Wheel of Fortune", "Gamble")]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] not in ("Wheel of Fortune", "Gamble")]
    assert "rather than discarded" not in ask("Petal before the cleanup", fewer)[1]
