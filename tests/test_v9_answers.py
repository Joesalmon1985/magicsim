"""What the round of brief v9 showed about our answers: recorded positions, asked again, and beside each one where the old play is right."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import rogthras
from commander_lab.agents.csi.interact import Interaction
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.csi.stackread import id_of
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-answers.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def answers(key, change=None, params=False):
    """(id, name, why) at each row of the case. ``change`` edits a row before it is asked, given the seats by name."""
    case = copy.deepcopy(ROWS[key])
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    row = case["rows"][0]
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    out = []
    for row in case["rows"]:
        if change:
            change(row, {b["name"]: b for b in row["observation"]["board"]})
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
        if params:
            return d.params
        pick = str(d.params.get("choice"))
        out.append((pick, next((c.get("name") for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick), d.rationale or ""))
    return out


def ask(key, change=None):
    return answers(key, change)[-1][1:]


def act(key, change=None):
    return answers(key, change, True)


# a spell is remembered as that spell, not by its name

SWAT, FORCE = "Deflecting Swat", "Force of Will"


def test_a_redirect_takes_the_spell_it_was_cast_for_and_not_its_namesake():
    got = answers("two forces")                                                    # one Force of Will guards Sevinne's Reclamation from the other
    assert got[0][1] == SWAT
    assert got[2][0] == "p528" and got[-1][1] == "Sevinne's Reclamation"           # theirs, and at the spell it was to save


def item(name, *aims, **more):
    return {"name": name, "owner": "x", "targets": [{"name": n, "id": i} for n, i in aims], **more}


def test_spells_of_one_name_are_told_apart():
    stack = [item("Breach"), item(FORCE, ("Breach", "p10")), item(FORCE, (FORCE, "p11"))]
    offered = [{"name": FORCE, "id": "p12"}, {"name": FORCE, "id": "p11"}, {"name": "Breach", "id": "p10"}]
    assert [id_of(i, stack, offered) for i in range(3)] == ["p10", "p11", "p12"]    # in the order they were cast
    assert id_of(1, stack) == "p11" and id_of(2, stack) == ""                       # no prompt has named the second yet
    stack = [item(FORCE, ("Breach", "p9")), item(FORCE, ("Oracle", "p8"))]
    assert id_of(0, stack, [{"name": FORCE, "id": "p9"}]) == ""                     # one id for two spells tells nothing
    assert id_of(1, stack, [{"name": FORCE, "id": "p2"}, {"name": FORCE, "id": "p10"}]) == "p10"
    assert id_of(1, stack, [{"name": FORCE, "id": "p2"}, {"name": FORCE, "id": "p10"}, {"name": FORCE, "id": "p1"}], {"p1"}) == "p10"
    assert id_of(0, [item(FORCE, ability_text="When")], [{"name": FORCE, "id": "p1"}]) == ""


# our own answer on the stack is worth what it stops

def test_a_silence_that_holds_a_win_is_defended():
    pick, why = ask("silence")
    assert pick == SWAT and "our Silence goes with it" in why


def test_a_silence_that_holds_nothing_is_let_go():
    def calm(_row, seats):
        seats["Kinnan"]["battlefield"] = [p for p in seats["Kinnan"]["battlefield"] if "Land" in p.get("types", ())]
        seats["Kinnan"]["mana_pool"] = {}
    assert ask("silence", calm)[0] == "no"


def test_no_second_answer_goes_at_what_guards_a_spell_that_ours_already_takes():
    assert ask("guard")[0] == "no"                                                 # Mindbreak Trap has Basalt Monolith, Force of Will guards nothing


def test_an_answer_goes_at_the_guard_while_the_spell_still_comes():
    def alone(row, _seats):
        row["observation"]["stack"] = [it for it in row["observation"]["stack"] if it["name"] != "Mindbreak Trap"]
    pick, why = ask("guard", alone)
    assert pick == "Misdirection" and "it guards Basalt Monolith" in why


# what saves lands for later gives way when there is no later

BOSEIJU = "Boseiju, Who Endures"


def test_the_land_that_pays_for_the_winning_search_is_destroyed():
    pick, why = ask("cradle")
    assert pick == BOSEIJU and "Gaea's Cradle" in why


def test_boseiju_is_kept_where_the_cradle_is_tapped_already_or_nobody_wins():
    def tapped(_row, seats):
        next(p for p in seats["Sisay"]["battlefield"] if p["name"] == "Gaea's Cradle")["tapped"] = True

    def calm(_row, seats):
        seats["Sisay"]["battlefield"] = [p for p in seats["Sisay"]["battlefield"] if p["name"] in ("Gaea's Cradle", "Savannah", "Birds of Paradise", "Sisay, Weatherlight Captain")]
    assert ask("cradle", tapped)[0] == "no"
    assert ask("cradle", calm)[0] == "no"


# a note belongs to the spell or ability that it was made for

def test_a_countered_search_answers_no_later_prompt(monkeypatch):
    # Gamble for Oboro Breezecaller was countered; then Thrasios's scry shows her
    seen = rogthras._step_prompt

    def noted(spec, ctx, mem):
        mem["tutor"] = {"by": by, "want": ["Oboro Breezecaller"], "line": "the line", "turn": ctx.view.turn}
        return seen(spec, ctx, mem)
    monkeypatch.setattr(rogthras, "_step_prompt", noted)
    by = "Gamble"
    assert ask("gamble")[0] == "no"
    by = "Thrasios, Triton Hero"
    assert ask("gamble")[0] == "Oboro Breezecaller"                                # the note answers the object that it was made for


# the mana of an answer (F-074)

def test_a_cantrip_over_a_trigger_of_theirs_leaves_the_mana_of_the_answer():
    assert ask("rift")[0] == "no"                                                  # Kinnan's turn is next: {1}{U} is for Cyclonic Rift


def test_a_cantrip_goes_on_where_nobody_is_near_a_win():
    def calm(_row, seats):
        seats["Kinnan"]["battlefield"] = [p for p in seats["Kinnan"]["battlefield"] if "Land" in p.get("types", ())]
    assert ask("rift", calm)[0] == "Borne Upon a Wind"


def test_a_commander_that_makes_the_answer_free_does_not_wait_for_its_mana():
    assert ask("tymna")[0] == "Tymna the Weaver"                                   # Fierce Guardianship costs nothing then


def test_a_creature_that_adds_nothing_to_the_attack_stays_home_for_the_answer():
    d = act("attack")                                                              # Noble Hierarch, 0/1, is the only blue source up (F-210)
    assert d["attackers"] == "p10,p35"


def test_all_attack_where_nothing_is_held():
    def bare(row, seats):
        seats["Sisay"]["hand"] = []
    assert act("attack", bare)["attackers"] == "all"


# what cannot be paid for is not started (F-011)

def test_the_spell_that_is_cheaper_with_a_target_of_ours_takes_one_first():
    def second(row, _seats):
        if len(row["legal"].get("choices") or []) > 1:
            row["observation"]["stack"][0]["targets"] = [{"name": "Rograkh, Son of Rohgahh", "id": "p10"}] if "selected 1" in row["message"] else []
    got = answers("town", second)
    assert got[1][1] == "Rograkh, Son of Rohgahh" and "{1}{U} instead of {4}{U}" in got[1][2]
    case = ROWS["town"]["rows"]
    case.append({**copy.deepcopy(case[1]), "message": "Select nonland permanents (selected 1 of 2)"})
    try:
        assert answers("town", second)[-1][0] == "p421"                            # then the one it was cast for
    finally:
        case.pop()


def test_a_trap_is_not_free_because_lions_eye_diamond_is_there():
    assert ask("trap")[0] == "Daze"


def test_a_trap_offered_without_its_mana_is_free():
    def gone(_row, seats):
        seats["RogSi"]["battlefield"] = [p for p in seats["RogSi"]["battlefield"] if p["name"] != "Lion's Eye Diamond"]
    assert ask("trap", gone)[0] == "Mindbreak Trap"


def lands_only(seat):
    seat["battlefield"] = [p for p in seat["battlefield"] if "Land" in p.get("types", ())]
    seat["mana_pool"] = {}


def waits(monkeypatch, change=None):
    """What the rule for creatures with flash holds back at the row: the pilot casts its commander first either way."""
    held, plain = [], Interaction.flash_waits

    def seen(self, ctx, recs):
        got = plain(self, ctx, recs)
        held.extend(r.reason for r in got)
        return got
    monkeypatch.setattr(Interaction, "flash_waits", seen)
    ask("metamorph", change)
    return held


def test_a_creature_with_flash_leaves_the_mana_of_each_answer_that_helps(monkeypatch):
    held = waits(monkeypatch)                                                      # Swan Song stayed payable, Sink into Stupor did not
    assert held == ["Faerie Mastermind waits for the end step before our turn: Sink into Stupor needs this mana"]


def test_a_creature_with_flash_comes_where_nobody_is_near_a_win(monkeypatch):
    def calm(_row, seats):
        for n in ("Hashaton", "RogSi", "RogThras"):
            lands_only(seats[n])
    assert waits(monkeypatch, calm) == [] and ask("metamorph", calm)[0] == "Faerie Mastermind"


# Silence, theirs and ours

def test_a_silence_before_their_winning_turn_is_countered():
    pick, why = ask("hush")
    assert pick == "An Offer You Can't Refuse" and "we cast nothing on BlueFarm's turn" in why


def test_a_silence_before_nothing_resolves():
    assert ask("hush", lambda _row, seats: lands_only(seats["BlueFarm"]))[0] == "no"


def test_our_silence_goes_at_the_turn_that_underworld_breach_lasts():
    pick, why = ask("breach")
    assert pick == "Silence" and "Underworld Breach stays for this turn alone" in why


def test_our_silence_is_kept_from_a_breach_with_no_card_in_hand():
    def empty(_row, seats):
        seats["BlueFarm"]["hand_size"] = 0
    assert ask("breach", empty)[0] == "no"


# an answer that guards our own win of the next turn

def test_a_search_of_theirs_does_not_take_the_guard_of_our_known_win():
    assert ask("own win")[0] == "no"                                               # Demonic Consultation is on top, put there with Lim-Dul's Vault


def test_without_that_win_the_search_is_countered():
    case = ROWS["own win"]
    rows, case["rows"] = case["rows"], case["rows"][-1:]                           # the top of the library is not known
    try:
        assert ask("own win")[0] == "Fierce Guardianship"
    finally:
        case["rows"] = rows


# mana for Finale of Devastation (F-025)

SPEAKER, CRADLE = "Formidable Speaker", "Gaea's Cradle"


def floating(green, *tapped):
    def change(row, seats):
        me = seats["RogThras"]
        me["mana_pool"] = {"G": green}
        for p in me["battlefield"]:
            p["tapped"] = p["tapped"] or p["name"] in tapped
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] not in tapped]
    return change


def test_the_creature_that_untaps_the_cradle_pays_for_the_kill():
    assert act("speaker") == {"choice": "mana:p394", "auto_tap": True}             # Cradle's twelve float, Formidable Speaker untaps it, twelve more
    pick, why = ask("speaker", floating(12, CRADLE))
    assert pick == SPEAKER and "Finale of Devastation kills at X=21" in why
    assert ask("speaker", floating(11, SPEAKER))[0] == "Finale of Devastation"


def test_with_the_creature_tapped_there_is_no_kill():
    assert ask("speaker", floating(0, SPEAKER))[0] == "Thrasios, Triton Hero"


# what the mana of the turn pays beside the looks comes before them (tr-v9 ia-fresh-06 s2)

def test_what_leaves_as_many_looks_is_cast_before_them():
    pick, why = answers("nyxbloom")[0][1:]
    assert pick == "Nyxbloom Ancient" and "as many looks as without it" in why


def test_the_look_comes_first_where_the_card_would_take_its_mana():
    assert ask("nyxbloom")[0] == "Kinnan, Bonder Prodigy"           # row 161: seven mana are left, and Lotus Petal waits for nothing


# a channel goes where the interaction part lets it go (tr-v9 ia-seen-04 s3)

def test_a_channel_takes_what_it_was_let_go_for_and_not_the_advisers_target():
    got = answers("otawara")
    assert got[0][1] == "Otawara, Soaring City" and "goes to Sisay, Weatherlight Captain" in got[0][2]
    assert got[1][1] == "Sisay, Weatherlight Captain"


def test_a_channel_with_no_target_of_that_part_takes_the_one_it_names(monkeypatch):
    monkeypatch.setattr(Interaction, "small_target_vetoes", lambda *a: [])
    assert "was used for Orcish Bowmasters" in answers("otawara")[1][2]
