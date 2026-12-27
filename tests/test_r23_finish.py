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
        me["battlefield"] = [{**p, "name": "Birgi, God of Storytelling", "rules": ["Whenever you cast a spell, add {R}. Until end of turn, you don't lose this mana as steps and phases end."]}
                             if p["name"] == "Rograkh, Son of Rohgahh" else p for p in me["battlefield"]]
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


# ---- Sevinne's Reclamation cast from the graveyard is copied (tr-r23 gf-fresh-17, Blue Farm) -------------------------------------------------

def test_the_diamond_discards_reclamation_and_its_flashback_returns_two_cards():
    pick, why = ask("Sevinne's Reclamation from the graveyard")
    assert pick == "Dark Ritual" and "verified win" in why, (pick, why)

    def stone_tapped(row, me):
        """Nothing pays for the Ritual, and three white mana alone do not pay {4}{W}."""
        me["battlefield"] = [{**p, "tapped": p.get("tapped") or p["name"] == "Fellwar Stone"} for p in me["battlefield"]]
    assert "verified win" not in ask("Sevinne's Reclamation from the graveyard", stone_tapped)[1]


def test_the_copy_is_answered_as_the_plan_counted_it():
    from types import SimpleNamespace as NS

    from commander_lab.agents.csi.coordinator import plan_prompt
    from commander_lab.agents.csi.model import Act

    def answer(kind, message, extra, names=()):
        act = Act("flashback", "Sevinne's Reclamation", "Thassa's Oracle", extra)
        plan = NS(picking=None, issued=act, steps=[], idx=0, objective="win", under_pick=None)
        choices = [{"id": n, "name": n} for n in names]
        ctx = NS(req=NS(message=message, legal=NS(min=0)), memory=memory, view=NS(turn=4), choices=choices)
        rec, _ = plan_prompt(NS(csi=NS(rec=lambda action, *a, **k: action), catalogue=None), ctx, kind, plan, {"prompts": 0})
        return rec and rec["choice"]
    memory = NS()
    two = ("Underworld Breach",)
    assert answer("ask", "Copy this spell?", two) == "yes"
    assert answer("ask", "Change this 1 of 1 target: Thassa's Oracle?", two) == "yes"
    assert answer("target", "Select a permanent card with mana value 3 or less from your graveyard", two, ("Badlands", "Underworld Breach")) == "Underworld Breach"
    assert answer("ask", "Copy this spell?", ()) == "no"                # a line that counted one card is not disturbed by a second (F-212)


# ---- the land a search brings (tr-r23 gf-seen-05, gf-seen-07, gf-fresh-09) -------------------------------------------------------------------

def swap(**names):
    """Cards of our hand under another name."""
    def edit(row, me):
        me["hand"] = [{**h, "name": names[h["name"].split()[0]]} if h["name"].split()[0] in names else h for h in me["hand"]]
    return edit


def test_a_dual_comes_before_the_basic_where_the_hand_asks_for_its_other_colour():
    assert ask("Forest beside blue cards")[0] == "Tropical Island"
    assert ask("Forest beside Flusterstorm")[0] == "Tropical Island"
    # nothing blue in hand: the basic, which Earthcraft untaps, costs nothing
    assert ask("Forest beside Flusterstorm", swap(Flusterstorm="Mox Amber", Gilded="Mox Amber"))[0] == "Forest"


def test_a_ritual_in_hand_asks_for_its_colour():
    assert ask("A land for Dark Ritual")[0] == "Scrubland"
    assert ask("A land for Dark Ritual", swap(Dark="Force of Will"))[0] == "Plateau"


# ---- what a clone copies (tr-r23 ia-fresh-10, RogThras) --------------------------------------------------------------------------------------

def test_a_clone_is_no_second_enduring_vitality():
    assert ask("Phantasmal Image beside Enduring Vitality")[0] == "Lotho, Corrupt Shirriff"

    def another(row, me):
        """Without it a creature that taps for mana is worth its copy."""
        me["battlefield"] = [{**p, "name": "Elvish Mystic"} if p["name"] == "Enduring Vitality" else p for p in me["battlefield"]]
        for c in row["legal"]["choices"]:
            c["name"] = "Elvish Mystic" if c["name"] == "Enduring Vitality" else c["name"]
    assert ask("Phantasmal Image beside Enduring Vitality", another)[0] in ("Elvish Mystic", "Dryad Arbor")
