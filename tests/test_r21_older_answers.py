"""Older open mistakes in answers and protection (rounds 16 to 20), asked again as they were recorded (docs: the ledger ids are data/training/failures.json's)."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-older-answers.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None):
    """(the card chosen at the last row, the reason, the whole answer). ``change(row, our board, all boards)`` on every row."""
    case = copy.deepcopy(ROWS[key])
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="t", seat=case["rows"][0]["seat"], name=case["rows"][0]["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    for row in case["rows"]:
        if change:
            board = row["observation"]["board"]
            change(row, next(q for q in board if q.get("is_you")), board)
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    names = {str(c.get("id")): c.get("name") for c in row["legal"].get("choices") or []}
    return names.get(str(d.params.get("choice")), "pass"), d.rationale or "", d.params


def gone(*names):
    """These permanents are not in play."""
    def change(_row, _me, board):
        for b in board:
            b["battlefield"] = [c for c in b.get("battlefield") or [] if c["name"] not in names]
    return change


def tapped(*names):
    def change(_row, me, _all):
        for c in me["battlefield"]:
            c["tapped"] = c.get("tapped") or c["name"] in names
    return change


def test_a_clone_does_not_copy_a_body_that_is_all_counters():
    # tr-r20 ia-fresh-06 Sisay row 126: an Orc Army of seven counters, copied, is a 0/0
    assert ask("army")[0] == "Noble Hierarch"


def test_a_token_with_a_size_of_its_own_may_be_copied():
    def plain(row, _me, board):
        for c in [c for b in board for c in b["battlefield"]]:
            if c["name"] == "Orc Army Token":
                c.pop("counters", None)
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Noble Hierarch"]      # her mana is worth more to us than a big body
    assert ask("army", plain)[0] == "Orc Army Token"


def test_nothing_is_searched_for_while_an_opponent_takes_it():
    # F-159: Bloodstained Mire under Blue Farm's Opposition Agent
    assert ask("mire")[0] != "Bloodstained Mire"


def test_the_fetch_land_is_used_without_the_agent():
    def silent(_row, _me, board):
        for c in [c for b in board for c in b["battlefield"]]:
            if c["name"] == "Opposition Agent":
                c["rules"] = ["Flash"]
    assert ask("mire", silent)[0] == "Bloodstained Mire"


def no_land(row, me, _all):
    me["hand"] = [h for h in me["hand"] if h["name"] != "Gemstone Caverns"]
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Gemstone Caverns"]


def test_the_probe_is_paid_with_mana_where_a_free_spell_is_countered():
    # F-092: Lavinia, Azorius Renegade counters what no mana was spent on
    assert ask("probe")[2]["choice"] == "no"
    assert ask("probe_cast", no_land)[0] == "Gitaxian Probe"


def test_the_probe_costs_life_without_lavinia():
    assert ask("probe", gone("Lavinia, Azorius Renegade"))[2]["choice"] == "yes"


def test_the_probe_waits_when_only_life_can_pay_for_it():
    def dry(row, me, board):
        no_land(row, me, board)
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] not in ("Mana Confluence", "Watery Grave")]
    assert ask("probe_cast", dry)[0] != "Gitaxian Probe"


def test_the_lock_that_holds_an_opponents_win_is_not_sacrificed():
    # F-158: Opposition Agent, our only creature, for Diabolic Intent, with Sisay's commander ready to search
    assert ask("agent")[0] not in ("Diabolic Intent", "pass")


def test_another_creature_may_go_for_the_same_spell():
    def two(_row, me, _all):
        me["battlefield"].append({"name": "Esper Sentinel", "id": "p900", "power": "1", "toughness": "1", "rules": []})
    assert ask("agent", two)[0] == "Diabolic Intent"


def test_a_bounce_spell_is_no_creature_to_develop():
    # F-156: Into the Flood Maw at a tapped Sisay in our own main phase; F-048: Strix Serenade at our own Grand Abolisher
    assert ask("maw")[0] != "Into the Flood Maw"
    assert ask("serenade")[0] != "Strix Serenade"


def test_a_piece_that_is_cast_again_is_returned_on_its_owners_turn():
    # F-142: Otawara at Ioreth in our own draw step, with Sisay's mana for her untapping before she wins
    assert ask("otawara")[0] != "Otawara, Soaring City"


def test_it_is_returned_when_its_owner_goes_for_the_win():
    offer = next(c for c in ROWS["otawara"]["rows"][0]["legal"]["choices"] if c["name"] == "Otawara, Soaring City")
    mine = next(b for b in ROWS["otawara"]["rows"][0]["observation"]["board"] if b.get("is_you"))

    def held(row, me, _all):
        row["legal"]["choices"] = [offer]
        me["hand"], me["battlefield"] = mine["hand"], mine["battlefield"]
    assert ask("hers", held)[0] == "Otawara, Soaring City"


def test_chain_of_vapor_is_not_spent_in_our_main_phase():
    assert ask("vapor")[0] != "Chain of Vapor"


def test_an_answer_comes_back_that_we_can_pay_for():
    # F-143: This Town Ain't Big Enough without a blue source left, Boseiju beside it, five legends and Earthcraft for its {G}
    assert ask("wit")[0] == "Boseiju, Who Endures"


def test_the_answer_with_its_mana_up_comes_back():
    def blue(_row, me, _all):
        for c in me["battlefield"]:
            c["tapped"] = c["tapped"] and c["name"] not in ("Breeding Pool", "Command Tower")
    assert ask("wit", blue)[0] == "This Town Ain't Big Enough"


def test_the_loop_takes_its_piece_home_before_a_draw_that_is_answered_with_damage():
    # F-166: Eternal Witness on the table, Snap in hand, and an opposing Orcish Bowmasters for each card that Thrasios draws
    assert ask("witness")[0] == "Snap"


def test_the_loop_draws_at_once_without_the_damage():
    assert ask("witness", gone("Orcish Bowmasters"))[0] == "Thrasios, Triton Hero"


def test_a_permanent_that_draws_on_every_turn_is_removed_before_development():
    # F-131: Snap (its lands untap) at Consecrated Sphinx, or one more clone
    assert ask("sphinx")[0] == "Snap"


def test_snap_waits_where_nothing_draws():
    assert ask("sphinx", gone("Consecrated Sphinx"))[0] != "Snap"


def test_a_permanent_about_to_go_is_used_first():
    # F-084: Ranger-Captain of Eos in answer to Deadly Rollick
    assert ask("captain")[0] == "Ranger-Captain of Eos"


def test_it_is_not_used_when_something_else_is_aimed_at():
    def other(row, _me, _all):
        row["observation"]["stack"][0]["targets"] = [{"name": "Professional Face-Breaker (yours)", "id": "p1"}]
    assert ask("captain", other)[0] == "pass"


def test_a_free_return_is_not_declined():
    # branch-v9-kinnan and tr-r16 ia-seen-04 row 151: Hullbreaker Horror's trigger got "no further mode" with Cursed Totem in play
    assert ask("horror")[2] == {"choice": "1"}


def test_the_free_return_takes_the_spell_that_nothing_answers():
    def bare(row, _me, _all):
        # Mental Misstep at our Sol Ring, and our Force of Negation is not there
        row["observation"]["stack"] = [x for x in row["observation"]["stack"] if x["name"] != "Force of Negation"]
    assert ask("misstep", bare)[2] == {"choice": "0"}
    assert ask("misstep")[2] == {"choice": "1"}           # answered already: a permanent


def test_a_land_too_many_is_discarded_before_a_free_counterspell():
    # F-051: Careful Study on turn 1, three lands in hand and one in play
    assert "Mire" in ask("study")[0]


def test_with_three_lands_the_narrow_counterspell_goes_first():
    def one_less(row, me, _all):
        for cards in (row["legal"]["choices"], me["hand"]):
            cards[:] = [c for c in cards if c["name"] != "Bloodstained Mire"]
    assert ask("study2", one_less)[0] == "Mental Misstep"


def freeze(row, me, _all):
    card = {"name": "Brain Freeze", "id": "p900", "mana_cost": "{1}{U}", "types": ["Instant"], "rules": CAT.get("Brain Freeze")["rules"]}
    me["hand"].append(card)
    row["legal"] = {"response_type": "select", "choices": [{"name": "Brain Freeze", "index": 0, "action": "cast", "id": "p900", "mana_cost": "{1}{U}"}]}
    for c in me["battlefield"]:
        c["tapped"] = c.get("tapped") and c["name"] not in ("Underground Sea", "Starting Town")


def test_a_mill_spell_answers_the_reveal_that_wins():
    # F-171: Dack Fayden's reveal on the stack; the played game's own log is gone, so the row is tr-r16 ia-fresh-04's with Brain Freeze in hand
    assert ask("dack", freeze)[0] == "Brain Freeze"


def test_the_mill_spell_stays_where_nothing_is_revealed():
    def other(row, me, boards):
        freeze(row, me, boards)
        for x in row["observation"]["stack"]:
            x["ability_text"] = "Draw a card."
    assert ask("dack", other)[0] == "pass"


@pytest.mark.parametrize("key, card", [
    ("reveal", "pass"),               # F-040 (tr-r17 ia-seen-01 RogSi row 386): no Ad Nauseam at an opponent's upkeep before an attack that kills
    ("vault", "pass"),                # F-056 (tr-r17 ia-seen-02 row 56): Lim-Dul's Vault is no reply to Urza's Saga
    ("led", "Force of Negation"),     # F-071 (tr-r17 ia-fresh-05 row 44): Hashaton's Lion's Eye Diamond is answered
    ("wishclaw", "Boseiju, Who Endures"),   # F-081 (tr-r17 ia-seen-06 row 54): the Talisman goes before the turn that uses it
    ("grace", "pass"),                # F-085 (tr-r17 ia-seen-02 row 190): Angel's Grace is no ramp
    ("study3", "pass"),               # F-134 (tr-r18 ia-fresh-03 row 65): Rhystic Study is worth less than Force of Will and its blue card
    ("early", "pass"),                # F-083 (tr-r16 ia-seen-04 row 28): Faerie Mastermind is worth less than the answer
    ("freeze", "Brain Freeze"),       # F-065 (tr-r20 ia-seen-07 Blue Farm row 58): Snapback takes the finisher, Force of Will stays
])
def test_what_was_settled_before_stays(key, card):
    assert ask(key)[0] == card


def test_a_land_that_can_return_a_permanent_is_still_played_as_a_land():
    # tr-r20 ia-fresh-02 Hashaton row 89: the wait for the owner's turn is for the channel, not for the land drop before Necropotence
    assert ask("landed")[0] == "Otawara, Soaring City"


def test_a_bounce_waits_for_the_winners_turn_and_comes_then():
    # tr-r20 ia-seen-08 Hashaton row 124: Kinnan holds an assembled engine and seven mana: returned on our turn, Basalt Monolith is simply cast again
    assert ask("chain")[0] != "Chain of Vapor"

    def theirs(row, _me, boards):
        row.update(active_player="Kinnan", step="DRAW", context="T5 Beginning/Draw (Kinnan)", decision_type="GAME_SELECT", message="Play instants and activated abilities")
        row["observation"].update(active_player="Kinnan", context=row["context"], stack=[])
        for b in boards:
            b["is_active"] = b["name"] == "Kinnan"
            if b["name"] == "Kinnan":
                for c in b["battlefield"]:
                    c["tapped"] = False
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] == "Chain of Vapor"]
    assert ask("chain", theirs)[0] == "Chain of Vapor"


def test_a_commander_back_in_the_hand_is_still_the_nearest_win(monkeypatch):
    # F-165 (tr-r19 ia-seen-05 RogThras row 134): Kinnan was returned to its owner's hand; the clock counts it as a cast to come, first of the table
    from commander_lab.agents.csi.interact import Interaction
    hold, seen = Interaction.hold_back, []

    def look(self, ctx, recs, kind):
        seen[:] = [(o.name, c.missing) for o, _seat, c in self._race(ctx)]
        return hold(self, ctx, recs, kind)
    monkeypatch.setattr(Interaction, "hold_back", look)
    ask("tohand")
    assert seen[0][0] == "Kinnan" and "Kinnan, Bonder Prodigy" in seen[0][1]


def test_the_free_return_has_a_purpose():
    # F-098 (tr-r16 ia-seen-05 Kinnan row 292): the trigger on our Commandeer returned nothing
    got = ask("freeturn")
    assert got[2] == {"choice": "1"} and "the free return takes" in got[1]
