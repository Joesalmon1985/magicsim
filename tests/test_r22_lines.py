"""Winning lines round 22's games missed, dropped or played in the wrong order, asked again as they were recorded."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-wins.json").read_text(encoding="utf-8"))
ORACLE = "Thassa's Oracle"


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def without(*names):
    """The same position with these cards in hand gone."""
    def change(row, me):
        gone = {c["id"] for c in me["hand"] if c["name"] in names}
        me["hand"] = [c for c in me["hand"] if c["name"] not in names]
        row["legal"]["choices"] = [c for c in row["legal"].get("choices") or [] if c["name"] not in names and c.get("id") not in gone]
    return change


def test_a_ritual_cast_free_still_needs_its_creature():
    assert "verified win" not in ask("culling free")[1]                            # F-244: Beseech the Mirror for Culling the Weak, no creature


def test_a_ritual_cast_free_takes_the_creature_there():
    from commander_lab.agents.csi import model
    from tests.test_bf_payoff import CAT
    s = model.AState(hand=("Culling the Weak",), sources=(), creatures=1)
    got = model.beseech_free(s, "Culling the Weak", CAT)
    assert got.creatures == 0 and dict(got.pool)["B"] == 4
    assert model.beseech_free(model.replace(s, creatures=0), "Culling the Weak", CAT) is None


def test_the_third_spell_is_left_out_of_a_win():
    name, why = ask("amber or land")                                               # F-262: Mindbreak Trap is free at three spells
    assert name in (ORACLE, "Watery Grave") and "verified win" in why, why


def test_the_mox_the_win_needs_is_cast():
    def poor(row, me):
        for p in me["battlefield"]:
            if p["name"] == "City of Brass":
                p["tapped"] = True
        without("Watery Grave")(row, me)
    name, why = ask("amber or land", poor)
    assert name == "Mox Amber" and "verified win" in why, why


def test_a_win_planned_step_by_step_goes_behind_silence():
    name, why = ask("silence first")                                               # F-264: two free Mindbreak Traps met the third spell
    assert name == "Silence" and "verified win" in why, why


def test_silence_waits_when_the_win_needs_its_mana():
    def poor(row, me):
        next(p for p in me["battlefield"] if p["name"] == "Treasure Token")["tapped"] = True
    assert ask("silence first", poor)[0] != "Silence"


def test_the_commander_first_with_an_answer_that_is_free_beside_it():
    why = ask("commander before diamond")[1]                                       # F-255: Commandeer took Lion's Eye Diamond
    assert why.index("cast Hashaton") < why.index("cast Lion's Eye Diamond"), why


def test_the_diamond_first_without_such_an_answer():
    why = ask("commander before diamond", without("Fierce Guardianship"))[1]
    assert why.index("cast Hashaton") > why.index("cast Lion's Eye Diamond"), why


def test_the_card_that_empties_the_library_is_not_spent_as_the_tutor(monkeypatch):
    plans = []
    from commander_lab.agents.csi.player import CsiPlayer
    plain = CsiPlayer._plan_start

    def watch(self, ctx, csi):
        out = plain(self, ctx, csi)
        plans.append(self.turn_plan.labels() if self.turn_plan else [])
        return out
    monkeypatch.setattr(CsiPlayer, "_plan_start", watch)
    ask("pact as searcher")                                                        # F-252: Mental Misstep on Demonic Consultation
    assert f"cast Demonic Tutor -> {ORACLE}" in plans[-1] and not any("Tainted Pact" in x for x in plans[-1]), plans
    ask("pact as searcher", without("Demonic Tutor"))
    assert f"cast Tainted Pact -> {ORACLE}" in plans[-1], plans


def test_a_copy_of_a_searching_creature_searches():
    # F-274: Phantasmal Image as Formidable Speaker for Spellseeker, Snap (with Squirrel Girl in hand the same copy finds Samut: a kill, no dig)
    name, why = ask("chord for samut", without("The Unbeatable Squirrel Girl"))
    assert name == "Phantasmal Image" and "tutor Spellseeker -> Snap" in why, why


def test_without_the_copy_the_line_is_not_there():
    name, why = ask("chord for samut", without("Phantasmal Image"))
    assert "Formidable Speaker giving" not in why, why


def test_a_copier_is_no_discard_while_it_could_search():
    from types import SimpleNamespace as P
    from commander_lab.agents.csi import rog_setup
    from tests.test_bf_payoff import CAT
    hand, card = ("Flesh Duplicate", "Gemstone Caverns", "Force of Negation"), lambda n: CAT.get(n) or {}
    against, alone = P(goldfish=False, card=card), P(goldfish=True, card=card)
    assert rog_setup.given(against, hand, True) == "Gemstone Caverns" and rog_setup.given(against, hand[::2], True) == "Force of Negation"
    assert rog_setup.given(against, hand, False) == "Flesh Duplicate"              # nothing to copy: as before
    assert rog_setup._searcher(alone) is None                                      # goldfish games are planned as they were


def test_no_loop_with_a_spell_the_turn_forbids():
    why = ask("hushed setup")[1]                                                   # F-274, the replay: Ranger-Captain of Eos sacrificed over the Image
    assert "sets up an engine that runs this turn" not in why, why


@pytest.fixture
def running(monkeypatch):
    """Flusterstorm is a step of the line under way and the tenth spell, as it was in the game."""
    from commander_lab.agents.csi.interact import counters
    plain = counters.Countering.cases

    def cases(self, ctx, *a, **k):
        ctx.memory.__dict__["csi_steps"] = (ctx.view.turn, {"Flusterstorm"})
        ctx.memory.__dict__["csi_storm"] = (ctx.view.turn, ctx.view.active_player, 10)
        return plain(self, ctx, *a, **k)
    monkeypatch.setattr(counters.Countering, "cases", cases)


def test_the_original_is_let_go_while_the_storm_copies_win(running):
    assert ask("copies do the work")[0] == "no"                                    # F-246: Mindbreak Trap for a counter on the original


def test_the_spell_itself_is_protected_when_no_copies_come(running):
    def alone(row, me):
        row["observation"]["stack"] = [i for i in row["observation"]["stack"] if not i.get("ability_text")]
    assert ask("copies do the work", alone)[0] == "Mindbreak Trap"


def test_a_creature_that_wears_a_mana_ability_pays():
    name, why = ask("nauseam")                                                     # F-039: Rograkh under Paradise Mantle is the fifth mana
    assert name == "Ad Nauseam" and "for its cards" in why, why


def test_the_summoning_sick_wearer_pays_nothing():
    def sick(row, me):
        for p in me["battlefield"]:
            p["summoning_sick"] = p["name"].startswith("Rograkh")
    assert "for its cards" not in ask("nauseam", sick)[1]


def test_a_search_and_its_copy_bring_both_halves():
    name, why = ask("talisman and twincast")                                       # F-049: Wishclaw Talisman for Demonic Tutor, Twincast over it
    assert name == "Wishclaw Talisman" and "committed win" in why, why
    assert ask("offer at the talisman")[0] in ("Twincast", "Force of Negation")    # and the Talisman is protected


def test_the_talisman_waits_with_nothing_to_copy_its_search():
    assert "committed win" not in ask("talisman and twincast", without("Twincast"))[1]


def test_the_engine_in_hand_is_played_this_turn():
    name, why = ask("finale for the engine")                                       # F-253: Finale for Trophy Mage for Basalt Monolith, eight mana
    assert name == "Finale of Devastation" and "Trophy Mage" in why and "cast Basalt Monolith" in why, why


def test_without_the_mana_for_all_of_it_the_dig_goes_on():
    def poorer(row, me):
        for p in me["battlefield"]:
            if p["name"] == "Talisman of Curiosity":
                p["tapped"] = True
    assert ask("finale for the engine", poorer)[0] != "Finale of Devastation"


def test_tainted_pact_finds_ad_nauseam(monkeypatch):
    # F-140 had the Pact cast in both positions; the game of tr-v9 (ia-fresh-11 s3 rows 50-131) showed what it costs: 82% to fail, and then no win
    # is left in the deck. It goes where waiting loses (tests/test_v9_wins.py)
    from commander_lab.agents.csi import turbo
    assert ask("pact for nauseam")[0] != "Tainted Pact" != ask("pact for nauseam later")[0]
    monkeypatch.setattr(turbo.Table, "read", lambda self: (0.9, 0.0, 1.0))         # an opponent wins before our next turn, nine times in ten
    name, why = ask("pact for nauseam")                                            # 40 life, five mana and Lion's Eye Diamond, no Oracle in hand
    assert name == "Tainted Pact" and "-> Ad Nauseam [led, B]" in why, why
    assert ask("pact for nauseam later")[0] == "Tainted Pact"                      # a turn later, with a land more: the Diamond is kept


def test_the_diamond_is_cracked_under_the_pact(monkeypatch):
    from commander_lab.agents.csi import turbo
    monkeypatch.setattr(turbo.Table, "read", lambda self: (0.9, 0.0, 1.0))         # as above: only then is the Pact cast, and its plan goes on here
    assert ask("diamond under the pact")[0] == "Lion's Eye Diamond"                # the replay: it stayed whole, and nothing found could be paid


def test_the_pact_goes_on_to_ad_nauseam_without_the_oracle():
    assert ask("pact without the oracle")[0] == "no"                               # the replay: it stopped at Demonic Counsel, {B}{B}{B} in the pool


def test_the_reveals_leave_our_next_draws():
    assert ask("reveals with seven left")[0] == "yes"
    assert ask("reveals with two left")[0] == "no"                                 # F-140, the replay: all twelve cards came, and Gitaxian Probe next


def test_not_for_a_life_that_draws_nothing():
    def hurt(row, me):
        me["life"] = 15
    assert ask("pact for nauseam", hurt)[0] != "Tainted Pact"


def test_the_rock_that_does_not_untap_waits_for_the_tutor():
    assert ask("monolith for a cantrip")[0] == "no"                                # F-268: Grim Monolith for {1} of Borne Upon a Wind, Diabolic Intent in hand


def test_the_cantrip_is_cast_with_nothing_to_wait_for():
    assert ask("monolith for a cantrip", without("Diabolic Intent"))[0] == "Borne Upon a Wind"
