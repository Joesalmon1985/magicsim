"""New hands for the whole table, removal that slows nobody, and Blue Farm's first turns (rounds 17 to 19), asked again as they were recorded
(the ids are data/training/failures.json's)."""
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
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-bluefarm-answers.json").read_text(encoding="utf-8"))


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


@pytest.mark.parametrize("key", ["windfall", "jeskai"])
def test_a_new_hand_for_everybody_is_no_card_advantage(key):
    # F-077: Windfall throws away our Oracle and Mindbreak Trap, Hashaton's one card becomes seven; Will of the Jeskai: we keep, they draw five
    assert ask(key)[0] not in ("Windfall", "Will of the Jeskai")


def test_it_is_cast_where_it_helps_us_the_most():
    # round 1, the others have nothing in play yet
    assert ask("twister")[0] == "Timetwister"


def test_it_is_cast_when_the_others_hold_full_hands():
    def full(_row, _me, board):
        for b in board:
            if not b.get("is_you"):
                b["hand_size"] = 7
                b["battlefield"] = [c for c in b["battlefield"] if "Land" in (c.get("types") or [])][:1]
        _me["hand"] = [h for h in _me["hand"] if h["name"] != "Thassa's Oracle"]
    assert ask("windfall", full)[0] == "Windfall"


def test_our_only_answer_waits_when_the_win_stays_as_near():
    # F-072: Chain of Vapor at a copy of Sisay in reply to Gamble, which finds RogThras another way in the same time
    assert ask("chain")[0] == "pass"


def test_it_goes_when_nothing_else_is_on_the_way():
    # without the Gamble the copy is what makes the win
    def quiet(row, _me, _all):
        row["observation"]["stack"] = []
    assert ask("chain", quiet)[0] == "Chain of Vapor"


def test_a_tutor_waits_when_it_costs_the_only_black_mana():
    # F-122: Lotus Petal for Imperial Seal on turn 1, with Volcanic Island and City of Traitors
    assert ask("seal")[0] != "Imperial Seal"


def test_it_is_cast_from_a_land_that_stays():
    def black(_row, me, _all):
        land = next(c for c in me["battlefield"] if c["name"] == "Volcanic Island")
        land.update(name="Badlands", rules=["{T}: Add {B} or {R}."])
    assert ask("seal", black)[0] == "Imperial Seal"


def test_it_goes_while_its_owner_can_still_use_it_this_turn():
    # tr-r20 ia-fresh-05 row 144: Into the Flood Maw at Sisay with six mana up, which stopped that turn
    assert ask("maw")[0] == "Into the Flood Maw"


def test_the_tapped_land_goes_first_when_no_mana_is_used():
    # F-112: Mana Confluence went down for a Gamble that was not cast, Mistrise Village came tapped a round later
    assert ask("confluence")[0] == "Mistrise Village"


def test_the_untapped_land_goes_first_for_a_spell():
    def sentinel(_row, me, _all):
        me["hand"].append({"name": "Esper Sentinel", "id": "p900"})
    assert ask("confluence", sentinel)[0] == "Mana Confluence"


def test_the_untapped_land_goes_first_for_a_counterspell(monkeypatch):
    from commander_lab.agents.csi import turn_order
    monkeypatch.setattr(turn_order, "uses", lambda ctx, land: ["Swan Song"])
    assert ask("confluence")[0] == "Mana Confluence"


def test_the_only_land_stays_an_answer_while_a_spell_is_cast_without_it():
    # F-080: Boseiju as the land of the turn, its mana unused, with Kinnan's Basalt Monolith across the table
    def taxed(row, _me, _all):          # Rograkh costs {2} by now, which the rows before this one say
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Rograkh, Son of Rohgahh"]
    assert ask("rite", taxed)[0] == "Cryptolith Rite"


def rite_down(row, me, _all):
    spell = next(h for h in me["hand"] if h["name"] == "Cryptolith Rite")
    me["hand"].remove(spell)
    me["battlefield"].append({"name": spell["name"], "id": spell.get("id", "p269"), "types": ["Enchantment"], "rules": ['Creatures you control have "{T}: Add one mana of any color."']})
    for c in me["battlefield"]:
        c["tapped"] = c["name"] in ("Taiga", "Otawara, Soaring City")
        if c["name"] == "Thrasios, Triton Hero":
            c["rules"].append("{T}: Add one mana of any color.")
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Cryptolith Rite"]


def test_and_after_it_with_the_creatures_paying_for_the_channel():
    assert ask("rite", rite_down)[0] != "Boseiju, Who Endures"


def test_the_land_is_played_when_no_win_is_near():
    def far(_row, _me, board):
        for b in board:
            if not b.get("is_you"):
                b["battlefield"] = [c for c in b["battlefield"] if c["name"] == "Command Tower"]
                b["hand_size"] = 2
    assert ask("rite", far)[0] == "Boseiju, Who Endures"


def test_a_channel_costs_less_for_each_legendary_creature():
    from types import SimpleNamespace as P
    from commander_lab.agents.csi.interact.answers import channel_price
    legend = P(is_creature=True, card={"supertypes": ["Legendary"]})
    seen = [channel_price(P(me=P(battlefield=[legend] * n)), "Otawara, Soaring City", CAT) for n in (0, 1, 4)]
    assert seen == ["{3}{U}", "{2}{U}", "{U}"]


def test_the_land_stays_when_what_needs_its_mana_is_worth_less_than_the_answer():
    # one source fewer: Rite and the channel cannot both be paid. Until round 24 that let the land go down for any use of its mana; since F-080 of tr-r24
    # (ia-seen-05 s3 row 119) the two are weighed, and a part of a turn's development is worth less than the answer to a win of the next turn
    assert ask("rite", tapped("Chrome Mox", "Otawara, Soaring City", "Thrasios, Triton Hero"))[0] != "Boseiju, Who Endures"


def tapped(*names):
    def change(_row, me, _all):
        for c in me["battlefield"]:
            c["tapped"] = c.get("tapped") or c["name"] in names
    return change


def test_a_rock_that_untaps_when_there_is_nothing_to_spend_a_burst_on():
    # F-121, tr-r16 gf-seen-04 s1 row 6: over 800 draw orders Sol Ring wins 0.4 turns sooner than Mana Vault
    assert ask("nothing to spend a burst on")[0] == "Sol Ring"


def test_only_a_burst_is_compared_and_only_with_a_rock_near_the_top():
    from types import SimpleNamespace as NS
    from commander_lab.agents.csi import bf_mana
    V = NS(catalogue=CAT)
    assert bf_mana.steadier(V, {}, ["Sol Ring", "Mana Vault"]) is None
    assert bf_mana.steadier(V, {}, ["Mana Vault", "Underworld Breach", "Brain Freeze"]) is None
