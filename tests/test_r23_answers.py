"""Answers of round 23 that were not weighed, aimed at the wrong object or not paid for, asked again as they were recorded; beside each, a near board
where the old answer stays."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-answers.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def seat(row, name):
    return next(p for p in row["observation"]["board"] if p["name"] == name)


# ---- a discard of our own choice (F-355, tr-r23 ia-seen-02 RogThras) --------------------------------------------------------------------------

def test_the_last_land_stays_beside_answers_while_we_have_few():
    pick, why = ask("the last land and three answers")
    assert pick != "Shifting Woodland" and "missed least by the lines" in why, (pick, why)


def test_with_three_lands_in_play_the_land_goes_before_the_answers():
    def more(_row, me):
        me["battlefield"] += [dict(name=n, id=f"p99{i}", tapped=False, is_land=True, types=["Land"]) for i, n in enumerate(("Forest", "Island", "Breeding Pool"))]
    assert ask("the last land and three answers", more)[0] == "Shifting Woodland"


# ---- whose spell is answered ------------------------------------------------------------------------------------------------------------------

def test_a_spell_that_looks_for_an_answer_to_the_win_under_way_is_let_be():
    """F-327, tr-r23 ia-fresh-02 Hashaton: Sisay wins this turn, and RogSi's Demonic Consultation looks for what stops her."""
    assert ask("a dig for an answer to Sisay")[0] == "no"


def test_the_same_spell_is_countered_where_nobody_wins_this_turn():
    def still(row, _me):
        sisay = seat(row, "Sisay")
        sisay["battlefield"] = [c for c in sisay["battlefield"] if c["name"] not in ("Sisay, Weatherlight Captain", "Bloom Tender", "Gaea's Cradle")]
    pick, why = ask("a dig for an answer to Sisay", still)
    assert pick == "An Offer You Can't Refuse" and "Demonic Consultation" in why, (pick, why)


def test_the_answer_looked_for_is_one_to_the_engine_in_play():
    """F-326, tr-r23 ia-fresh-02 RogSi: Mental Misstep was named for Esper Sentinel, and Bloom Tender beside Sisay won without her."""
    pick, why = ask("Esper Sentinel on Sisay's winning turn")
    assert pick == "Demonic Consultation" and "Mental Misstep" not in why and "Esper Sentinel" not in why, (pick, why)


def test_a_spell_that_makes_the_win_is_still_the_one_to_counter():
    def last_piece(row, _me):
        sisay = seat(row, "Sisay")
        sisay["battlefield"] = [c for c in sisay["battlefield"] if c["name"] not in ("Sisay, Weatherlight Captain", "Bloom Tender")]
        for c in sisay["battlefield"]:
            c["tapped"] = False
        sisay["hand_size"] = 4
        row["observation"]["stack"] = [{"name": "Thassa's Oracle", "owner": "Sisay", "id": "p900"}]
    pick, why = ask("Esper Sentinel on Sisay's winning turn", last_piece)
    assert pick == "Demonic Consultation" and "with Thassa's Oracle" in why, (pick, why)


# ---- what the clock of an opponent did not know -------------------------------------------------------------------------------------------------

def test_one_noncreature_spell_a_turn_slows_a_line_of_several():
    """F-337, tr-r23 ia-fresh-09 Sisay: the one spell RogSi may cast is Diabolic Intent, and Ad Nauseam's own win needs a turn more."""
    assert ask("Intent under Deafening Silence")[0] == "no"


def test_without_the_lock_the_search_for_ad_nauseam_is_countered():
    def free(_row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "Deafening Silence"]
    assert ask("Intent under Deafening Silence", free)[0] == "Force of Will"


def test_a_creature_put_into_the_graveyard_is_the_first_half_of_the_win():
    """F-336, tr-r23 ia-fresh-07 Blue Farm: Entomb in Hashaton's upkeep, and Mental Misstep stayed for the sake of two life."""
    pick, why = ask("Entomb in an upkeep")
    assert pick == "Mental Misstep" and "Entomb" in why, (pick, why)


def test_the_two_life_are_not_paid_where_no_mana_is_left_for_the_other_half():
    def spent(row, _me):
        for c in seat(row, "Hashaton")["battlefield"]:
            c["tapped"] = True
    assert ask("Entomb in an upkeep", spent)[0] == "no"


# ---- the answer that is free beside our commander -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["Deadly Rollick at our commander", "Dismember at our commander"])
def test_the_answer_that_our_commander_pays_for_saves_him(case):
    """F-333, tr-r23 ia-fresh-05 Kinnan: with him goes what makes Fierce Guardianship free."""
    pick, why = ask(case)
    assert pick == "Fierce Guardianship" and "Kinnan" in why, (pick, why)


def test_a_creature_that_pays_for_nothing_does_not_take_it():
    def other(row, me):
        me["battlefield"].append({"name": "Elvish Mystic", "id": "p990", "tapped": False, "is_creature": True, "power": 1, "toughness": 1, "rules": ["{T}: Add {G}."]})
        for it in row["observation"]["stack"]:
            if it["name"] == "Dismember":
                it["targets"] = [{"name": "Elvish Mystic (1/1) (yours)", "id": "p990"}]
    assert ask("Dismember at our commander", other)[0] == "no"


# ---- endless mana ---------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["Nyxbloom beside a tapped Monolith", "the Monolith untaps"])
def test_silence_goes_before_endless_mana_has_found_its_outlet(case):
    """F-058, tr-r23 ia-seen-14 Sisay: it waited until Kinnan had Thrasios and eight mana to dig for an answer to it."""
    pick, why = ask(case)
    assert pick == "Silence" and "mana without end" in why, (pick, why)


def test_silence_waits_while_the_monolith_cannot_be_untapped():
    def spent(row, _me):
        kinnan = seat(row, "Kinnan")
        kinnan["mana_pool"] = {}
        for c in kinnan["battlefield"]:
            c["tapped"] = True
    assert ask("Nyxbloom beside a tapped Monolith", spent)[0] != "Silence"


def test_our_own_endless_mana_is_kept_from_a_silence():
    """F-328, tr-r23 ia-fresh-04 Kinnan: Swan Song was held for the very engine that Silence left with nothing to pay for."""
    pick, why = ask("Silence over endless mana")
    assert pick == "Swan Song" and "endless mana" in why, (pick, why)


def test_without_an_engine_a_silence_is_let_go():
    def no_engine(_row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "Kinnan, Bonder Prodigy"]
    assert ask("Silence over endless mana", no_engine)[0] == "no"


# ---- Tainted Pact as a search for an answer ---------------------------------------------------------------------------------------------------------

def test_tainted_pact_digs_for_the_counterspell_in_our_own_library():
    """F-335, tr-r23 ia-fresh-06 RogSi: six cards left, all known by counting our own deck, Pyroblast among them."""
    pick, why = ask("Oracle over six known cards")
    assert pick == "Tainted Pact" and "Pyroblast" in why, (pick, why)


@pytest.mark.parametrize("card,answer", [("Dark Ritual", "no"), ("Pyroblast", "yes")])
def test_the_dig_ends_at_the_answer(card, answer, monkeypatch):
    case = json.loads(json.dumps(ROWS["Oracle over six known cards"]))
    asked = json.loads(json.dumps(case["rows"][0]))
    asked.update(decision_type="GAME_ASK", message=f"Put {card} into your hand?", legal={"response_type": "boolean", "respond_with": "choice=yes or choice=no"})
    asked["observation"]["stack"].insert(0, {"name": "Tainted Pact", "owner": "RogSi", "id": "p274"})
    me = next(p for p in asked["observation"]["board"] if p.get("is_you"))
    me["hand"] = [c for c in me["hand"] if c["name"] != "Tainted Pact"]
    case["rows"].append(asked)
    monkeypatch.setattr(planning, "ROWS", {"dig": case})
    assert ask("dig")[0] == answer


def test_our_library_is_not_spent_where_they_still_have_to_find_a_piece():
    """tr-r23 ia-seen-07 Blue Farm row 62: Sisay is cast, and her line is without Ioreth. Our own win would go with the cards that the Pact exiles."""
    assert ask("a commander who still has to fetch")[0] == "no"


def test_no_dig_where_the_oracle_has_nothing_behind_her():
    def empty(row, _me):
        seat(row, "BlueFarm")["hand_size"] = 0
    assert ask("Oracle over six known cards", empty)[0] == "no"


# ---- what the mana is kept for ----------------------------------------------------------------------------------------------------------------------

def test_a_lock_on_abilities_is_an_answer_to_a_win_of_abilities():
    """F-395, tr-r23 ia-seen-23 Hashaton: Cursed Totem waited for the mana of a spell counter, before Sisay."""
    assert ask("Cursed Totem before Sisay")[0] == "Cursed Totem"


def test_a_permanent_that_shuts_nothing_waits_for_the_answers_mana():
    def grid(row, me):
        for c in [*me["hand"], *row["legal"]["choices"]]:
            if c["name"] == "Cursed Totem":
                c.update(name="Defense Grid", rules=["Each spell costs {3} more to cast except during its controller's turn."])
    assert ask("Cursed Totem before Sisay", grid)[0] != "Defense Grid"


@pytest.mark.parametrize("more", [0, 5])
def test_a_search_for_x_brings_what_this_turn_pays_for(more, monkeypatch):
    """F-074, tr-r23 ia-seen-17 RogThras: Nature's Rhythm for two was priced as the search for any piece."""
    from commander_lab.agents.csi.interact import keep
    seen, plain = [], keep.Keeping._gains

    def watch(self, ctx, c):
        got = plain(self, ctx, c)
        if c.get("name") == "Nature's Rhythm":
            seen.append(got)
        return got

    def lands(_row, me):
        me["battlefield"] += [{"name": "Forest", "id": f"p98{i}", "tapped": False, "is_land": True, "rules": ["{T}: Add {G}."]} for i in range(more)]
    monkeypatch.setattr(keep.Keeping, "_gains", watch)
    ask("Nature's Rhythm for two", lands)
    # five lands more bring a piece that wins sooner; two mana do not
    assert seen and (max(seen) > 1.0 if more else max(seen) < 1.0), seen


def test_removal_is_not_spent_on_the_table_under_our_own_win():
    """tr-r23 ia-seen-17 Kinnan rows 262 to 265: Pongify at Shang-Chi, "removal", between two steps of the win."""
    assert ask("removal under our own win")[0] != "Pongify"


def test_silence_keeps_an_army_of_this_turn_from_its_haste():
    """F-058, tr-r23 ia-fresh-18 Sisay: a hundred squirrels, and Thrasios digging for Samut."""
    pick, why = ask("an army without haste")
    assert pick == "Silence" and "haste" in why, (pick, why)


def test_silence_is_too_late_with_the_haste_on_the_stack():
    assert ask("Samut is on the stack")[0] == "no"


# ---- a card that is offered -------------------------------------------------------------------------------------------------------------------------

def test_a_card_on_their_turn_is_taken_with_a_full_hand():
    """F-107, tr-r23 ia-seen-06 Kinnan: seven cards of Mystic Remora declined on the turn RogThras won."""
    assert ask("Mystic Remora's card with a full hand")[0] == "yes"


@pytest.mark.parametrize("change", ["few cards left", "Bowmasters"])
def test_a_card_that_costs_us_is_declined(change):
    def worse(row, me):
        if change == "few cards left":
            me["library_size"] = 14
        else:
            seat(row, "RogSi")["battlefield"].append({"name": "Orcish Bowmasters", "id": "p991", "tapped": False, "rules": [
                "Flash", "When {this} enters and whenever an opponent draws a card except the first one they draw in each of their draw steps, {this} deals 1 damage to any target."]})
    assert ask("Mystic Remora's card with a full hand", worse)[0] == "no"


# ---- the mana for a debt ------------------------------------------------------------------------------------------------------------------------------

def test_a_source_of_every_colour_makes_the_one_that_the_debt_asks_for():
    """F-339, tr-r23 ia-fresh-10 RogThras: Dryad Arbor beside Enduring Vitality made {G} for Pact of Negation's {3}{U}{U}."""
    pick, why = ask("Dryad Arbor for the Pact")
    assert str(pick) != "0" and "debt" in why, (pick, why)


def test_the_plain_colour_is_right_where_the_debt_asks_for_it():
    def green(row, _me):
        for it in row["observation"]["stack"]:
            it["ability_text"] = it["ability_text"].replace("{3}{U}{U}", "{2}{G}{G}")
    assert str(ask("Dryad Arbor for the Pact", green)[0]) == "0"


# ---- a channel beside an open land drop -----------------------------------------------------------------------------------------------------------------

def test_an_answer_by_channel_names_the_ability_while_the_land_drop_is_open():
    """The engine offers the card as a land then, and the bridge plays it unless it is told "channel"."""
    from commander_lab.agents.csi.interact.answers import used_from_hand
    card = {"id": "p28", "name": "Otawara, Soaring City", "action": "land", "playable_abilities": ["Channel &mdash; {3}{U}, Discard this card:..."]}
    assert used_from_hand(card) == {"choice": "p28", "text": "channel"}
    assert used_from_hand({**card, "action": "activate"}) == {"choice": "p28"}
    assert used_from_hand({"id": "p1", "name": "Snap", "action": "cast"}) == {"choice": "p1"}


def test_the_land_of_the_turn_is_still_played_under_our_own_win():
    """"Stays with our win" is said of the channel, not of the card as a land."""
    def land(row, me):
        card = {"id": "p28", "name": "Boseiju, Who Endures", "action": "land", "playable_abilities": ["Channel &mdash; {1}{G}, Discard this card:..."]}
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != card["name"]] + [card]
    from commander_lab.agents.csi.interact import safe
    said, plain = [], safe.Safe.kept_for_the_win

    def watch(self, ctx, recs):
        out = plain(self, ctx, recs)
        said.extend(r.action["choice"] for r in out)
        return out
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(safe.Safe, "kept_for_the_win", watch)
        ask("removal under our own win", land)
    assert said and "p28" not in said, said
