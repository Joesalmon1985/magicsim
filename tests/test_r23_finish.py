"""Cards of round 23 that were spent for nothing and searches that took the wrong card, asked again as they were recorded; beside each, a near board where the
old answer stays."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-finish.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def without(*names):
    """These cards are not among the choices any more."""
    def change(row, me):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") not in names]
    return change


# ---- a card for an opponent as well (tr-r23 ia-seen-11, Hashaton) ---------------------------------------------------------------------------

def test_no_shared_search_where_each_opponent_wins_with_the_card_first(monkeypatch):
    from commander_lab.agents.csi.interact import Interaction
    assert ask("Symmetry")[0] == "Scheming Symmetry"                    # Sisay is a turn further away than we are
    monkeypatch.setattr(Interaction, "helped", lambda self, ctx, names, cost=0: [(0.0, n) for n in sorted(names)])
    assert ask("Symmetry")[0] != "Scheming Symmetry"


# ---- cards discarded one after another (tr-r23 ia-fresh-06, Hashaton) ------------------------------------------------------------------------

def test_the_last_land_stays_where_no_draw_step_brings_another():
    """Necropotence on the first turn, one land in play, six in hand: five of them are chosen, and still shown in hand."""
    assert ask("cleanup under Necropotence")[0] == "Gemstone Caverns"   # the land that makes no colour goes first
    assert ask("sixth card of that cleanup")[0] != "Watery Grave"


def test_of_many_lands_one_still_goes():
    def two(row, me):
        row["legal"]["choices"].append({**next(c for c in ROWS["cleanup under Necropotence"]["rows"][0]["legal"]["choices"] if c["name"] == "Underground Sea")})
    assert ask("sixth card of that cleanup", two)[0] in ("Watery Grave", "Underground Sea")

    def four_out(row, me):
        me["battlefield"] += [{**next(p for p in me["battlefield"] if p["name"] == "Scrubland"), "id": f"land{i}"} for i in range(3)]
    assert ask("sixth card of that cleanup", four_out)[0] == "Watery Grave"


# ---- a search that can find nothing (tr-r23 ia-fresh-02, RogSi with Mnemonic Betrayal) -------------------------------------------------------

def test_a_borrowed_search_for_x_or_less_waits_where_our_mana_reaches_no_card():
    assert ask("borrowed Finale")[0] != "Finale of Devastation"         # X=0

    def richer(row, me):
        me["mana_pool"] = {"C": 4}
    assert ask("borrowed Finale", richer)[0] == "Finale of Devastation"         # X=2


# ---- a tutor with one land in play and none in hand (tr-r23 ia-fresh-09, Blue Farm) ----------------------------------------------------------

def test_gamble_on_one_land_takes_a_land():
    from commander_lab.agents.csi.capability import facts
    from tests.test_bf_payoff import CAT
    assert "Land" in facts(ask("Gamble on one land")[0], CAT).types

    def lands(row, me):
        me["battlefield"] += [{**me["battlefield"][0], "id": f"land{i}", "tapped": False} for i in range(3)]
    assert ask("Gamble on one land", lands)[0] == "Thassa's Oracle"


# ---- a finisher that has entered already (tr-r23 ia-fresh-05, Blue Farm) ---------------------------------------------------------------------

def test_thassas_oracle_on_the_battlefield_completes_nothing():
    from commander_lab.agents.csi.model import AState, Src, dig_probability, replace
    from tests.test_bf_payoff import CAT
    assert ask("Oracle in play")[0] != "Beseech the Mirror"
    s = AState(hand=("Demonic Consultation", "Thassa's Oracle"), sources=tuple(Src(f"land{i}", "UB", land=True) for i in range(4)), library=frozenset({"Brain Freeze"}),
               library_size=60, dug=5)
    assert dig_probability(s, 0, CAT) == 1.0
    assert dig_probability(replace(s, hand=s.hand[:1], battlefield=frozenset({"Thassa's Oracle"})), 0, CAT) == 0.0


# ---- a rock that makes no mana (tr-r23 ia-fresh-10, RogThras) --------------------------------------------------------------------------------

def test_mox_diamond_without_a_land_pays_for_no_answer():
    assert ask("Diamond without a land")[0] == "no"

    def land(row, me):
        me["hand"].append({"id": "land", "name": "Island", "types": ["Land"], "mana_cost": ""})
        me["hand_size"] += 1
    assert ask("Diamond without a land", land)[0] == "Mox Diamond"


# ---- cards of ours that a spell turns up for this turn (tr-r23 gf-seen-19, RogSi) ------------------------------------------------------------

def test_the_cards_jeskas_will_exiles_are_played_this_turn():
    """Arcane Signet, Infernal Plunge and Pyroblast lie in exile, Rograkh is in play and five red mana floats: the ritual, not the new hand first."""
    assert ask("Jeska's three cards")[0] == "Infernal Plunge"

    def elsewhere_before(row, me):
        """The same cards, exiled before the spell was cast: nothing lets us play them."""
        me["exile"] = [*me["exile"], *({"id": f"old{i}", "name": n} for i, n in enumerate(("Arcane Signet", "Infernal Plunge", "Pyroblast"))
                                      if n not in {c["name"] for c in me["exile"]})]
        row["legal"]["choices"] = [c for c in row["legal"].get("choices") or [] if c.get("name") not in ("Arcane Signet", "Infernal Plunge", "Pyroblast")]
    assert ask("Jeska's three cards", elsewhere_before)[0] == "Will of the Jeskai"


def test_a_card_turned_up_is_ours_and_not_in_our_hand():
    from commander_lab.agents.csi import bf_model
    from commander_lab.agents.csi.model import Act, Src, next_turn, replace
    from tests.test_bf_payoff import CAT
    from tests.test_bluefarm_boards import state
    up = frozenset({"Dark Ritual", "Scrubland"})
    s = replace(state((), hand=("Chrome Mox",)), lent=up, ours=up, land_drop=True, sources=(Src("Badlands", "BR", land=True),))
    x = bf_model.apply(s, Act("cast", "Dark Ritual"), CAT)
    assert "Dark Ritual" in x.graveyard and x.lent == x.ours == {"Scrubland"}
    assert bf_model.apply(replace(s, sources=(Src("Tundra", "WU", land=True),)), Act("cast", "Dark Ritual"), CAT) is None       # its own colour
    assert Act("land", "Scrubland") in bf_model.actions(s, CAT) and "Scrubland" in bf_model.apply(s, Act("land", "Scrubland"), CAT).battlefield
    assert not next_turn(s).lent and not next_turn(s).ours


# ---- what the hand loses goes first (tr-r23 gf-fresh-16, RogSi) ------------------------------------------------------------------------------

def test_the_ritual_goes_before_the_new_hand_that_throws_it_away():
    assert ask("Windfall with a ritual")[0] == "Culling the Weak"       # Rograkh for four black: five mana are left for the new cards, not two

    def dear(row, me):
        """A creature worth more than the mana it would make."""
        me["battlefield"] = [{**p, "name": "Birgi, God of Storytelling"} if p["name"] == "Rograkh, Son of Rohgahh" else p for p in me["battlefield"]]
    assert ask("Windfall with a ritual", dear)[0] != "Culling the Weak"


# ---- a tutor for the sorcery that brings the enchantment (tr-r23 ia-fresh-14, RogSi) ---------------------------------------------------------

def test_mystical_tutor_reaches_underworld_breach_this_turn():
    pick, why = ask("Mystical Tutor, a cantrip and the mana")
    assert pick == "Mox Diamond" and "verified win" in why, (pick, why)

    def no_cantrip(row, me):
        me["hand"] = [{**h, "name": "Commandeer"} if h["name"] == "Borne Upon a Wind" else h for h in me["hand"]]
    assert "verified win" not in ask("Mystical Tutor, a cantrip and the mana", no_cantrip)[1]


# ---- Kinnan's set-ups (tr-r23 gf-fresh-05, ia-seen-18) ---------------------------------------------------------------------------------------

def test_a_talisman_waits_for_the_engine_that_pays_for_it():
    pick, why = ask("Basalt Monolith and a Talisman")
    assert pick == "Emergence Zone" and "cast Basalt Monolith" in why and "Talisman" not in why, (pick, why)     # then two digs are in reach

    def no_opal(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Mox Opal"]
    assert ask("Basalt Monolith and a Talisman", no_opal)[0] == "Talisman of Curiosity"        # alone it pays for no dig: it adds to the next turn


def test_the_tutor_for_the_win_is_cast_with_the_mana_of_this_turn():
    way = "cast Trophy Mage -> Basalt Monolith; committed"
    assert way in ask("Trophy Mage with mana this turn")[1]

    def tomb_tapped(row, me):
        me["battlefield"] = [{**p, "tapped": p.get("tapped") or p["name"] == "Ancient Tomb"} for p in me["battlefield"]]
    assert way not in ask("Trophy Mage with mana this turn", tomb_tapped)[1]
