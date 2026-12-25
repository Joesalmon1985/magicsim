"""Older planning mistakes of Kinnan, RogThras and Sisay (rounds 16 to 19), asked again as they were recorded."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import kinnan_dev
from commander_lab.agents.csi.context import own_routes
from commander_lab.agents.csi.kinnan import KINNAN
from commander_lab.agents.csi.model import CONSULT, ORACLE
from commander_lab.agents.csi.planner import ROUTES, RouteStatus
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-older-planning.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def asked(key, change=None):
    """(the player, the decision, {id: name} of what was offered) at the case's last row. ``change`` edits each row, given our board too."""
    case = copy.deepcopy(ROWS[key])
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    row = case["rows"][0]
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    for row in case["rows"]:
        if change:
            change(row, next(q for q in row["observation"]["board"] if q.get("is_you")))
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    return a, d, {str(c.get("id")): c["name"] for c in row["legal"].get("choices") or [] if "name" in c}


def ask(key, change=None):
    """(the card or answer chosen at the case's last row, why, how it is paid)."""
    _, d, names = asked(key, change)
    pick = str(d.params.get("choice"))
    return names.get(pick, pick), d.rationale or "", str(d.params.get("mana_plan") or "")


def test_kinnans_plan_names_only_cards_of_its_list():
    a, _, _ = asked("kinnan plan")                                                         # F-137
    plan = a.csi_last.snapshot()
    assert "Oracle" not in json.dumps({k: plan[k] for k in ("obstacle", "alternatives", "dependencies") if k in plan})
    assert "Basalt Monolith" in a.csi_last.obstacle
    assert not {"B", "R", "W"} & set(a.csi_last.colour_need)
    assert all(r.cls == "blocked" and r.obstacle.startswith("not in this deck") for r in a.csi_last.routes)


def test_a_deck_with_the_oracle_keeps_its_routes():
    deck = set(ROWS["kinnan plan"]["decklist"]) | {ORACLE, CONSULT, "Tainted Pact"}
    routes = [RouteStatus(r.id, "draw_dependent", [], {}, "missing") for r in ROUTES]
    assert [r.route for r in own_routes(routes, deck) if r.cls != "blocked"] == ["oracle_consultation", "oracle_pact"]


def test_the_first_land_is_the_one_that_casts_kinnan_next_turn():
    pick, why, _ = ask("first turn")                                                       # F-113
    assert pick == "Polluted Delta" and "Mana Vault" in why
    pick, why, _ = ask("kinnan on turn 1")                                                 # was Command Tower, then a Talisman
    assert pick == "Breeding Pool" and "cast Kinnan, Bonder Prodigy" in why


def test_mana_is_free_for_the_set_up_only_while_kinnan_waits_and_no_answer_needs_it():
    pos = SimpleNamespace(answer=(), command={KINNAN: "{G}{U}"}, bf=[], card=lambda n: CAT.get(n) or {})
    assert kinnan_dev._before_kinnan(pos)
    pos.answer = ("Flusterstorm", "{U}")
    assert not kinnan_dev._before_kinnan(pos)
    pos.answer, pos.command, pos.bf = (), {}, [SimpleNamespace(card=CAT.get(KINNAN))]
    assert not kinnan_dev._before_kinnan(pos)


def test_a_land_that_draws_stays_while_our_own_abilities_need_its_mana():
    assert ask("draw land")[0] != "Waterlogged Grove"                                      # F-110


def test_a_land_that_draws_goes_when_another_takes_its_place():
    def spare(row, me):
        me["hand"].append({"id": "p999", "name": "Island", "types": ["Land"]})
    assert ask("draw land", spare)[0] == "Waterlogged Grove"

    def no_looks(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] not in (KINNAN, "Thrasios, Triton Hero")]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if not c["name"].startswith("Thrasios")]
    assert ask("draw land", no_looks)[0] == "Waterlogged Grove"


def test_earthcraft_pays_for_all_that_the_turn_can_cast():
    pick, why, _ = ask("earthcraft pays")                                                  # F-024: was Birds of Paradise alone
    assert "Earthcraft pays: tutor Sowing Mycospawn" in why and "cast Birds of Paradise; cast Thrasios, Triton Hero" in why
    assert pick.startswith("mana:")                                                        # the Island's own mana, before a creature untaps it


def test_without_earthcraft_the_mana_creature_comes_first():
    def gone(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "Earthcraft"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Earthcraft"]
    assert ask("earthcraft pays", gone)[0] == "Birds of Paradise"


def test_earthcrafts_mana_draws_with_thrasios_before_the_attack():
    assert ask("earthcraft draws")[0] == "Earthcraft"                                      # F-024: tr-r16 ia-seen-02 row 144


def test_a_mana_doubler_comes_before_what_it_doubles_is_tapped():
    def early(row, me):                                                                    # F-127: Valley Floodcaller still in hand
        for c in me["battlefield"]:
            c["tapped"] = False
        flood = next(c for c in me["battlefield"] if c["name"] == "Valley Floodcaller")
        me["battlefield"].remove(flood)
        me["hand"].append({**me["hand"][0], "id": flood["id"], "name": flood["name"]})
        bird = next(c for c in row["legal"]["choices"] if c["name"] == "Mockingbird")
        row["legal"]["choices"].append({**bird, "id": flood["id"], "name": flood["name"], "mana_cost": "{2}{U}"})
    pick, why, plan = ask("doubler first", early)
    assert pick == "Mockingbird" and "Kinnan, Bonder Prodigy" in why
    lands = {c["id"] for c in next(q for q in ROWS["doubler first"]["rows"][0]["observation"]["board"] if q.get("is_you"))["battlefield"]
             if "Land" in (CAT.get(c["name"]) or {}).get("types", [])}
    assert {p.split(":")[0] for p in plan.split(",")} <= lands                             # paid by what he does not double


def test_a_colourless_rock_pays_first_and_silence_stays_payable():
    pick, _, plan = ask("vault pays")                                                      # F-152: was three lands, Mana Vault untapped
    board = next(q for q in ROWS["vault pays"]["rows"][-1]["observation"]["board"] if q.get("is_you"))["battlefield"]
    used = {p.split(":")[0] for p in plan.split(",")}
    assert pick == "Sisay, Weatherlight Captain" and next(c["id"] for c in board if c["name"] == "Mana Vault") in used
    left = {c["name"] for c in board if c["id"] not in used}
    assert left & {"Starting Town", "Exotic Orchard"}                                      # {W} for Silence on their turns


def test_haste_for_creature_mana_draws_this_turn():
    pick, why, _ = ask("haste is mana")                                                    # F-037: was one Thrasios draw, 13 looks missed
    assert pick == "Formidable Speaker" and "giving Swan Song" in why and "Chatterstorm" in why


def test_without_creature_mana_nothing_is_rushed():
    def bare(row, me):
        for c in [c for c in me["battlefield"] if c["name"] == "Cryptolith Rite"]:
            me["battlefield"].remove(c)
    assert "mana for the draws" not in ask("haste is mana", bare)[1]


def test_a_land_with_no_turn_to_be_played_goes_before_a_castable_spell():
    assert ask("spare land")[0] in ("Flooded Strand", "Verdant Catacombs")                 # F-105: Rhystic Study went, two lands stayed


def test_the_only_land_in_hand_is_kept():
    def one(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Verdant Catacombs"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Verdant Catacombs"]
    assert ask("spare land", one)[0] != "Flooded Strand"


def test_a_fetched_rock_has_its_place_in_the_next_turns():
    pick, why, _ = ask("rock without a place")                                             # F-121: Mana Vault, never cast
    assert pick == "Relic of Legends" and "pays Sisay's search" in why


def test_no_rock_is_named_when_none_pays_the_search_sooner():
    def drop(row, me):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Relic of Legends"]
    assert "pays Sisay's search" not in ask("rock without a place", drop)[1]


def test_what_taps_our_creatures_for_mana_comes_before_the_last_dig():
    pick, why, _ = ask("endless colour")                                                   # F-028: one dig, then {U}{U} was left
    assert pick == "Enduring Vitality" and "its colours first" in why
    pick, why, _ = ask("copied rite")                                                      # the opponent's Cryptolith Rite, copied
    assert "cast Copy Enchantment -> Cryptolith Rite" in why


def test_with_no_dig_left_the_engine_casts_what_draws():
    assert "cast Rhystic Study" in ask("endless study")[1]                                 # an earthbent land counts for Lavinia
    assert "cast The One Ring" in ask("ring in hand")[1]


def test_answers_are_not_cast_for_the_engines_mana():
    def no_ring(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "The One Ring"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "The One Ring"]
    assert "set-up" not in ask("ring in hand", no_ring)[1]


def test_a_planeswalker_used_this_turn_is_not_planned_again():
    assert "Tezzeret" not in ask("copied rite")[1]                                         # Treasure Vault by a second activation


def test_simian_spirit_guide_pays_from_the_hand():
    pick, _, plan = ask("guide pays")                                                      # F-119: the engine takes it (round 20's logs)
    me = next(q for q in ROWS["guide pays"]["rows"][0]["observation"]["board"] if q.get("is_you"))
    assert pick == "Rite of Flame" and plan == next(c["id"] for c in me["hand"] if c["name"] == "Simian Spirit Guide")


def test_the_land_that_casts_something_now_goes_first():
    assert ask("strand for ragavan")[0] == "Flooded Strand"                                # F-112: Forest, and Ragavan was never cast
    pick, why, _ = ask("cradle waits")                                                     # F-111: Gaea's Cradle with one creature
    assert pick == "Otawara, Soaring City" and "Thrasios" in why


def test_the_line_keeps_its_land_when_no_other_casts_more():
    def no_ragavan(_row, me):
        me["hand"] = [c for c in me["hand"] if not c["name"].startswith("Ragavan")]
    assert ask("strand for ragavan", no_ragavan)[0] == "Forest"

    def no_otawara(row, me):
        me["hand"] = [c for c in me["hand"] if not c["name"].startswith("Otawara")]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if not str(c.get("name")).startswith("Otawara")]
    assert ask("cradle waits", no_otawara)[0] == "Gaea's Cradle"


def test_talon_gates_is_the_land_and_boseiju_stays_an_answer():
    assert ask("gates for boseiju")[0] == "Talon Gates of Madara"                          # F-080


def test_ancient_tomb_opens_three_rocks():
    assert ask("tomb first")[0] == "Ancient Tomb"                                          # F-112: Boseiju, two rocks, Kinnan a round late


def test_at_cleanup_what_does_nothing_goes_before_the_free_counters():
    def without(*names):
        def change(row, me):
            me["hand"] = [c for c in me["hand"] if c["name"] not in names]
            row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") not in names]
        return change
    thrasios = "Thrasios, Triton Hero"
    assert ask("cleanup")[0] == thrasios                                                   # F-130: a second copy of a legend in play
    assert ask("cleanup", without(thrasios))[0] == "Grim Monolith"                         # a rock beside endless mana
    assert not ask("cleanup", without(thrasios, "Grim Monolith"))[0].startswith("Force of")

    def gone(_row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] != thrasios]
    assert ask("cleanup", gone)[0] != thrasios


def test_a_set_up_plays_the_plain_land_and_keeps_boseiju():
    from commander_lab.agents.csi import kinnan_dev as K

    class Pos:
        def __init__(self, *hand):
            self.hand = hand

        def card(self, n):
            return CAT.get(n) or {}
    assert K._spared_lands(Pos("Boseiju, Who Endures", "Yavimaya Coast", "Birds of Paradise")) == {"Boseiju, Who Endures"}       # F-080
    assert K._spared_lands(Pos("Boseiju, Who Endures", "Island", "Birds of Paradise")) == set()     # nothing else makes the green
