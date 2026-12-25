"""The seven cards RogSi keeps at cleanup (round 19): mana that is discarded pays for nothing, and an answer is kept only with what it costs."""
from commander_lab.agents.csi import turbo
from commander_lab.agents.csi.goldfish import interaction_cards, shield_cards
from commander_lab.agents.csi.model import Src
from commander_lab.agents.csi.planner import Params, Valuer
from tests.test_turbo import CAT, SWAMP, seat, st, table

IDLE = interaction_cards() | shield_cards()
LANDS = [Src("Badlands", "BR"), Src("City of Brass", "WUBRG"), Src("Watery Grave", "UB")]
GUIDE = Src("Simian Spirit Guide", "R", one_shot=True)


def test_a_discarded_guide_pays_for_nothing():
    # tr-r19 ia-seen-08 rows 123-130: Simian Spirit Guide's {R}, discarded, was the fourth mana for Thassa's Oracle and Tainted Pact,
    # and Underground Sea, which makes it, went to the exile zone
    hand = ["Final Fortune", "Force of Will", "Gamble", "Pyroblast", "Ragavan, Nimble Pilferer", "Rite of Flame", "Simian Spirit Guide", "Tainted Pact",
            "Thassa's Oracle", "Underground Sea", "Underworld Breach", "Vampiric Tutor", "Wishclaw Talisman"]
    s = st(hand=hand, sources=[GUIDE, *LANDS], play=["Lion's Eye Diamond"], table=table(seat()))
    kept = turbo.cleanup(Valuer(CAT, Params()), s, IDLE)
    assert len(kept) == 7 and {"Thassa's Oracle", "Tainted Pact", "Force of Will"} <= set(kept)
    assert "Underground Sea" in kept


def test_an_answer_is_kept_with_what_it_costs():
    # tr-r17 ia-fresh-02 rows 216-217: Commandeer exiles two other blue cards, and none was kept; An Offer You Can't Refuse costs {U}
    hand = ["An Offer You Can't Refuse", "Chrome Mox", "Commandeer", "Mox Amber", "Rite of Flame", "Starting Town", "Tainted Pact", "The One Ring"]
    s = st(hand=hand, sources=[SWAMP, *LANDS], table=table(seat()))
    kept = turbo.cleanup(Valuer(CAT, Params()), s, IDLE)
    assert len(kept) == 7 and "An Offer You Can't Refuse" in kept and "Commandeer" not in kept
    # with two blue cards to exile beside it Commandeer is an answer
    assert turbo._affords(s, "Commandeer", ("Commandeer", "Daze", "Force of Will"), CAT)
    assert not turbo._affords(s, "Commandeer", ("Commandeer", "Tainted Pact", "Daze"), CAT)
