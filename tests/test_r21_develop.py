"""What round 21's games showed about mana, lands and development."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-develop.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def hand(*names):
    """Only these cards of our hand, on the table and among the choices."""
    def change(row, me):
        gone = {c["name"] for c in me["hand"]} - set(names)
        me["hand"] = [c for c in me["hand"] if c["name"] in names]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") not in gone]
    return change


def without(*names):
    def change(row, me):
        hand(*({c["name"] for c in me["hand"]} - set(names)))(row, me)
    return change


def test_a_land_search_brings_the_second_black_source():
    assert ask("volcanic-badlands")[0] == "Badlands"                               # ia-seen-01 row 64: Necropotence in hand, one black source in play
    # without a card that asks for black twice either land pays for the hand, and the planner's stays
    assert ask("volcanic-badlands", without("Necropotence"))[0] == "Volcanic Island"


def test_mana_that_waits_for_the_attack_is_not_spent_by_a_lesser_play():
    assert ask("kraum")[0] == "no"                                                     # held for Tymna's cards, then Kraum took all of it


def test_a_creature_with_haste_attacks_when_nothing_better_waits():
    assert ask("kraum-agent", hand("Simian Spirit Guide"))[0] == "Kraum, Ludevic's Opus"


def plan(key, change=None, monkeypatch=None):
    """(card, the ids that pay for it)"""
    seen = {}
    decide = planning.CsiPlayer.decide

    def watch(self, req):
        seen["d"] = decide(self, req)
        return seen["d"]
    planning.CsiPlayer.decide = watch
    try:
        name = ask(key, change)[0]
    finally:
        planning.CsiPlayer.decide = decide
    return name, str(seen["d"].params.get("mana_plan") or "").split(",")


def test_a_treasure_is_an_artifact_for_mox_opal():
    # ia-seen-09: Opal p329, City of Brass p255, Treasure p382. The turn before the Treasure went first, and the Opal was off (row 139: Praetor's
    # Grasp undone); at row 152 Ad Nauseam resolved because the three mana were not counted
    name, paid = plan("opal-force")
    assert name == "Force of Negation" and paid.index("p329") < paid.index("p382")


def test_mox_opal_with_two_artifacts_pays_nothing():
    def bare(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "The Underworld Cookbook"]
    assert ask("opal-force", bare)[0] == "no"


def test_an_untap_spell_is_paid_with_what_it_untaps():
    # ia-seen-09 row 70: with both lands tapped for Dramatic Reversal, Consecrated Sphinx was not offered after it
    assert plan("untap-sphinx") == ("Dramatic Reversal", ["p28"])                  # Mox Opal, and Kinnan's second mana

    def tapped(row, me):
        next(c for c in me["battlefield"] if c["name"] == "Mox Opal")["tapped"] = True
    assert "p28" not in plan("untap-sphinx", tapped)[1]


def test_the_card_engine_in_hand_comes_before_a_look_at_five_cards():
    assert ask("sphinx-dig")[0] == "Consecrated Sphinx"                            # the engine's row 72, once Reversal was paid with the Opal
    assert ask("sphinx-dig", without("Consecrated Sphinx"))[0] == "Kinnan, Bonder Prodigy"


@pytest.mark.parametrize("key,land", [("boseiju-tundra", "Tundra"), ("otawara-vault", "Vault of Champions"), ("otawara-taiga", "Taiga")])
def test_a_land_that_is_an_answer_stays_in_hand(key, land):
    assert ask(key)[0] == land


def test_a_land_that_is_an_answer_goes_down_for_the_colour_only_it_makes():
    def no_blue(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] in ("Hashaton, Scarab's Fist", "Rhystic Study")]
        for c in me["hand"] + row["legal"]["choices"]:
            if c["name"] == "Trickbind":
                c["name"] = "Mystic Remora"
    assert ask("otawara-vault", no_blue)[0] == "Otawara, Soaring City"


def test_mox_opal_without_three_artifacts_is_no_unknown_mana(monkeypatch):
    from commander_lab.agents.csi import resources
    from commander_lab.agents.csi.specialist import CsiSpecialist
    paid, priority = [], CsiSpecialist._priority

    def watch(spec, ctx, csi):
        paid.append(resources.pay("{1}{U}{B}", resources.read(ctx)) is not None)
        return priority(spec, ctx, csi)
    monkeypatch.setattr(CsiSpecialist, "_priority", watch)
    ask("silas")                                                                   # ia-fresh-04 row 61: {1}{U}{B} from two lands, undone on three turns
    assert paid and not any(paid)
    paid.clear()

    def three(row, me):
        me["battlefield"].append({"id": "p900", "name": "Treasure Token", "tapped": True, "rules": ["{T}, Sacrifice this artifact: Add one mana of any color."]})
        opal = next(c for c in me["battlefield"] if c["name"] == "Mox Opal")
        opal["rules"] = [r.replace("ICON_BAD", "ICON_GOOD") for r in opal["rules"]]
    ask("silas", three)                                                            # (the pilot no longer casts him: decks.COLOURS_ALONE)
    assert paid and all(paid)


def test_an_x_spell_at_instant_speed_has_one_payment_and_its_x():
    # ia-fresh-04 row 149: Talon Gates named alone, X = 4 announced, undone twice. The filter goes last: the engine takes its plain {C} while
    # generic mana is owed
    seen = {}
    decide = planning.CsiPlayer.decide

    def watch(self, req):
        d = decide(self, req)
        seen[req.message[:8]] = d.params
        return d
    planning.CsiPlayer.decide = watch
    try:
        ask("wan")
    finally:
        planning.CsiPlayer.decide = decide
    assert seen["Announce"] == {"amount": 6}
    assert seen["Play ins"]["mana_plan"].split(",")[-2:] == ["p426:1", "p27"]


def test_a_filter_land_is_fed_and_pays_the_colour():
    name, paid = plan("image")                                                     # ia-seen-01 row 124: {1}{U}, red and green floating
    assert name == "Phantasmal Image" and paid[1] == "p39:1" and {paid[0], paid[2]} == {"RED", "GREEN"}


def test_an_upkeep_does_not_take_the_mana_of_a_better_card_engine():
    assert ask("remora")[0] == "no"                                                # ia-seen-02 row 64: {2} for Mystic Remora, Necropotence payable

    def gone(name):
        def change(row, me):
            me["hand"] = [c for c in me["hand"] if c["name"] != name]
        return change
    assert "which draws more" not in ask("remora", gone("Necropotence"))[1]
    assert "which draws more" not in ask("remora", gone("Godless Shrine"))[1]      # two lands cast no Necropotence this turn


def test_the_answer_that_can_still_be_cast_is_not_exiled_for_another():
    assert ask("pitch")[0] == "Louisoix's Sacrifice"                               # ia-fresh-14 row 61: Flare of Denial is free with Thrasios in play

    def alone(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "Thrasios, Triton Hero"]
    assert "can still be cast" not in ask("pitch", alone)[1]


def test_no_mana_untaps_what_is_untapped_already():
    assert ask("vault")[0] == "no"                                                 # ia-seen-06 row 103: the engine's hint says Mana Vault is untapped

    def tapped(row, me):
        row["message"] = row["message"].replace("ICON_GOOD", "ICON_BAD")
        next(c for c in me["battlefield"] if c["name"] == "Mana Vault")["tapped"] = True
    assert "untapped already" not in ask("vault", tapped)[1]


def _no_card(name):
    def change(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != name]
        row["legal"]["choices"] = [c for c in row["legal"].get("choices") or [] if c.get("name") != name]
    return change


def test_a_ritual_pays_for_the_card_engine_before_a_small_creature_takes_the_lands():
    assert ask("ritual")[0] == "Cabal Ritual"                                      # ia-fresh-16 row 32: two lands, Necropotence in hand
    assert ask("ritual", _no_card("Necropotence"))[0] != "Cabal Ritual"


def test_an_untapped_dual_goes_down_before_a_shock_land_of_the_same_colours(monkeypatch):
    # ia-seen-16 row 175: the plan (which needs the cards revealed before it) asked for Steam Vents at 3 life, with Volcanic Island in hand
    from commander_lab.agents.csi import turn_order
    asked, usual = {}, turn_order.better

    def better(player, ctx, c, level, recs, held=""):
        c = next((x for x in ctx.choices if x.get("name") == "Steam Vents"), c)
        asked["lands"] = usual(player, ctx, c, 3, recs, held)
        asked["dual"] = usual(player, ctx, next(x for x in ctx.choices if x.get("name") == "Underground Sea"), 3, recs, held)
        return [], [], ""
    monkeypatch.setattr(turn_order, "better", better)
    ask("vents")
    assert [x["name"] for x in asked["lands"][1]] == ["Volcanic Island"] and not asked["dual"][1]
    ask("vents", _no_card("Volcanic Island"))
    assert not asked["lands"][1]                                                   # no other land in hand makes blue and red


def test_a_borrowed_ability_counter_is_not_cast_because_it_can_be():
    assert ask("trickbind")[0] != "Trickbind"                                      # ia-fresh-18 row 216: at the untap of a Grinding Station

    def mill(row, me):
        row["observation"]["stack"][0]["ability_text"] = "{T}, Sacrifice an artifact: Target player mills three cards."
    assert ask("trickbind", mill)[0] == "Trickbind"


def test_a_ritual_waits_for_the_main_phase_and_for_a_use():
    assert ask("upkeep")[0] == "no"                                                # ia-fresh-11 row 190: Dark Ritual under The One Ring's trigger

    def main(row, me):
        row["step"] = row["observation"]["step"] = "PRECOMBAT_MAIN"
        row["observation"]["stack"] = []
    assert ask("upkeep", main)[0] != "no"
    assert ask("rite")[0] == "no"                                                  # ia-seen-12 row 99: Rite of Flame for nothing in hand


def test_a_discard_keeps_the_answer_that_can_be_cast_before_our_next_turn():
    assert ask("speaker")[0] == "This Town Ain't Big Enough"                       # ia-fresh-02 row 290: Flare of Denial is free with Thrasios in play

    def alone(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "Thrasios, Triton Hero"]
    assert ask("speaker", alone)[0] == "Flare of Denial"
    # ia-fresh-02 rows 335-336: three lands up for Chain of Vapor and Silence; Dack Fayden for six mana is as good in the graveyard
    assert ask("cleanup")[0] == "Dack Fayden, Helping Hand"
    assert ask("cleanup2", _no_card("Dack Fayden, Helping Hand"))[0] not in ("Chain of Vapor", "Silence")


def test_a_pile_is_made_at_the_end_of_the_turn_before_ours_when_two_of_its_cards_win():
    assert ask("intuition")[0] == "Intuition"                                      # ia-fresh-02 row 390: Demonic Consultation in hand, three lands up

    def earlier(row, me):
        row["step"] = row["observation"]["step"] = "POSTCOMBAT_MAIN"
    assert ask("intuition", earlier)[0] != "Intuition"


def test_idle_mana_draws_a_card_before_our_turn_while_lands_are_few():
    assert ask("borne")[0] == "Borne Upon a Wind"                                  # ia-fresh-08 from row 54 on: two lands in play, none in hand

    def earlier(row, me):
        row["step"] = row["observation"]["step"] = "POSTCOMBAT_MAIN"

    def lands(row, me):
        one = next(c for c in me["battlefield"] if c["name"] == "Volcanic Island")
        me["battlefield"] += [dict(one, id="p998"), dict(one, id="p999")]
    assert ask("borne", earlier)[0] == "no"
    assert "few lands" not in ask("borne", lands)[1]


def _no_totem(row, me):
    for seat in row["observation"]["board"]:
        seat["battlefield"] = [c for c in seat["battlefield"] if c["name"] != "Cursed Totem"]


def test_no_fetch_of_sisay_is_planned_while_no_creature_ability_can_be_activated():
    assert "loop board in" not in ask("totem")[1]                                  # ia-fresh-08 row 162, Cursed Totem in play
    assert "loop board in" in ask("totem", _no_totem)[1]
    assert ask("totem-tutor")[0] == "Derevi, Empyrial Tactician"                   # Touch the Spirit Realm in hand takes the Totem away
    assert ask("totem-tutor", _no_card("Touch the Spirit Realm"))[0] == "Boseiju, Who Endures"


def test_our_permanents_are_not_untapped_for_nothing():
    assert ask("untap")[0] == "no"                                                 # ia-fresh-05 row 141: Dramatic Reversal with nothing to cast after it


def test_no_second_spell_with_lotho_at_one_life():
    assert ask("lotho")[0] == "no"                                                 # ia-fresh-10 row 483: Samut after Ignoble Hierarch

    def two(row, me):
        me["life"] = 2
    assert "takes 1 life" not in ask("lotho", two)[1] and ask("lotho", two)[0] != "no"


def test_crop_rotation_finds_the_land_that_pays_for_the_rocks():
    assert ask("crop")[0] == "Crop Rotation" and "Ancient Tomb" in ask("crop")[1]  # ia-fresh-18 row 31: City of Brass, Grim Monolith and a Signet

    def no_rocks(row, me):
        for n in ("Grim Monolith", "Simic Signet"):
            _no_card(n)(row, me)
    assert ask("crop", no_rocks)[0] == "no"


def test_a_copy_is_of_a_creature_whose_tap_gives_something():
    assert ask("mech")[0] == "Deathrite Shaman"                                    # ia-fresh-12 row 147: Bird Token beside it


def _end_step_before_ours(row, me):
    other = next(q["name"] for q in row["observation"]["board"] if not q.get("is_you"))
    row["step"], row["active_player"] = "END_TURN", other
    for q in row["observation"]["board"]:
        q["is_active"] = q["name"] == other


def test_a_tutor_for_the_top_waits_for_the_turn_before_ours_and_leaves_the_petal():
    assert ask("petal")[0] == "no"                                                 # ia-seen-12 row 15: Mystical Tutor in our own combat
    name = ask("petal", _end_step_before_ours)[0]
    assert name == "Mystical Tutor"


def test_lotus_petal_is_spared_while_an_untapped_land_pays(monkeypatch):
    from commander_lab.agents.csi import parts, payment
    monkeypatch.setitem(parts.ON, "pay_request", False)                            # the old stage by itself; the request's own: test_ledger.py
    seen = []
    old = payment.spare_once
    monkeypatch.setattr(payment, "spare_once", lambda c, a, p: seen.append((p, old(c, a, p))) or seen[-1][1])
    ask("petal", _end_step_before_ours)
    assert ("p43", "p39") in seen                                                  # Lotus Petal, City of Brass

    def tapped(row, me):
        _end_step_before_ours(row, me)
        next(c for c in me["battlefield"] if c["name"] == "City of Brass")["tapped"] = True
    seen.clear()
    ask("petal", tapped)
    assert seen and all(new == "p43" for _old, new in seen)


def test_a_cheap_tutor_is_cast_before_it_is_discarded():
    assert ask("overhand")[0] == "Enlightened Tutor"                               # ia-seen-11 row 49: eight cards in hand, {W} idle
    assert ask("overhand", _no_card("Silence"))[0] == "no"                         # seven: it can wait


def test_a_tapped_twin_of_a_rock_pays_for_a_search_before_the_only_colours():
    assert ask("twin")[0] == "Grim Monolith"                                       # ia-seen-03 row 113: Simic Signet went, two tapped Monoliths there

    def one_monolith(row, me):
        gone = [c for c in me["battlefield"] if c["name"] == "Grim Monolith"][1:]
        me["battlefield"] = [c for c in me["battlefield"] if c not in gone]
        ids = {str(c["id"]) for c in gone}
        row["legal"]["choices"] = [c for c in row["legal"].get("choices") or [] if str(c.get("id")) not in ids]
    assert ask("twin", one_monolith)[0] == "Simic Signet"                          # the one Monolith is kept for the loop


def test_cavern_of_souls_is_played_for_the_oracle_of_this_turns_win():
    card, why = ask("cavern")
    assert card == "Cavern of Souls" and "verified win (oracle_pact)" in why       # ia-fresh-04 row 70: Scrubland, and one blue source
    assert ask("cavern", _no_card("Tainted Pact"))[0] != "Cavern of Souls"         # no win: the land that develops


def test_a_cavern_still_to_be_named_makes_colour_for_the_oracle_or_tymna_only():
    from dataclasses import replace

    from commander_lab.agents.csi.model import CAVERN, ORACLE, TYMNA, UNNAMED, Act, Src, apply, cast_from_command
    from tests.test_bf_cavern import CAT, state
    s = replace(state((), hand=(CAVERN, ORACLE, "Brain Freeze", "Opposition Agent")), sources=(Src("Mistrise Village", "U", land=True), Src("Sol Ring", "C", 2)),
                land_drop=True)
    down = apply(s, Act("land", CAVERN), CAT)
    assert down.cavern == UNNAMED
    out = apply(down, Act("cast", ORACLE), CAT)
    assert out is not None and out.cavern == "Wizard"
    only = replace(down, sources=tuple(x for x in down.sources if x.name != "Mistrise Village"))
    assert apply(only, Act("cast", "Brain Freeze"), CAT) is None and apply(only, Act("cast", "Opposition Agent"), CAT) is None
    tymna = cast_from_command(replace(down, sources=(*only.sources, Src("Plains", "W", land=True))), TYMNA, "{1}{W}{B}")
    assert tymna is not None and tymna.cavern == "Human"
    assert apply(replace(tymna, sources=(*tymna.sources, *down.sources)), Act("cast", ORACLE), CAT) is None    # one type only
    assert not apply(replace(s, hand=(CAVERN, "Brain Freeze")), Act("land", CAVERN), CAT).cavern


def _daze_at_the_oracle(cavern):
    """The executor's move with our Oracle on the stack under an opponent's Daze, Cavern of Souls among the lands that paid or not."""
    from dataclasses import replace

    from commander_lab.agents.csi.model import CAVERN, ORACLE, Act, Src, apply
    from commander_lab.agents.csi.turnplan import Step, TurnPlan, next_action
    from tests.test_bf_cavern import CAT, state
    lands = (Src("Mistrise Village", "U", land=True), Src(CAVERN, "C", land=True) if cavern else Src("Island", "U", land=True))
    s = replace(state((), hand=(ORACLE, "Tainted Pact")), sources=(*lands, Src("Badlands", "BR", land=True), Src("Sol Ring", "C", 2)), cavern="Wizard" * cavern)
    cast = Act("cast", ORACLE)
    after = apply(s, cast, CAT)
    pact = Act("cast", "Tainted Pact")
    plan = TurnPlan(turn=3, objective="verified win (oracle_pact)", kind="victory", steps=[Step(act=cast, before=s, after=after), Step(act=pact, before=after, after=after)],
                    idx=1, issued=cast)
    stack = [{"owner": "B", "name": "Daze", "targets": [{"name": ORACLE, "id": "p1"}]}, {"owner": "A", "name": ORACLE}]
    return next_action(plan, after, [], stack, "A", CAT, lambda *_a: False, frozenset(), frozenset("AB"))


def test_a_counterspell_at_a_spell_paid_by_cavern_of_souls_ends_no_plan():
    assert _daze_at_the_oracle(True).kind == "pass"
    assert _daze_at_the_oracle(False).kind == "defend"


def test_no_tax_is_paid_for_a_spell_that_cannot_be_countered():
    assert ask("daze")[0] == "no"                                                  # the game from row 70 on: Daze's {1} was Tainted Pact's mana

    def island(row, me):                                                           # paid without Cavern of Souls: the tax saves the spell
        for c in me["battlefield"]:
            if c["name"] == "Cavern of Souls":
                c.update(name="Island", rules=["({T}: Add {U}.)"])
        for h in me.get("hand") or []:
            if h["name"] == "Cavern of Souls":
                h["name"] = "Island"
        for c in row["legal"].get("choices") or []:
            if c.get("name") == "Cavern of Souls":
                c["name"] = "Island"
    assert ask("daze", island)[0] == "yes"
