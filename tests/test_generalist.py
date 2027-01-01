"""Deterministic scenario tests for the Generalist Combat Agent specialists.

Every scenario is a hand-built, seat-visible DecisionRequest. The benchmark catalogue
(data/catalogue/core-combat-pod-v1.json) supplies static card text.
"""

from __future__ import annotations

import builtins
import json
import socket
import subprocess
from pathlib import Path

import pytest

from commander_lab.agents.generalist import AgentConfig, GeneralistPlayer
from commander_lab.agents.generalist.arbiter import arbitrate
from commander_lab.agents.generalist.core import Recommendation
from commander_lab.decisions import DecisionRequest, LegalSpec, validate
from commander_lab.players.base import SeatInfo

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not (ROOT / "data/catalogue/core-combat-pod-v1.json").exists(),
                                reason="benchmark catalogue not built")

_ids = iter(range(1000, 100000))


def card(name, **kw):
    d = {"name": name, "id": kw.pop("id", f"p{next(_ids)}")}
    d.update(kw)
    return d


def perm(name, power=None, toughness=None, tapped=False, sick=False, rules=None, **kw):
    d = card(name, tapped=tapped, summoning_sick=sick, rules=rules or [], **kw)
    if power is not None:
        d["power"], d["toughness"] = str(power), str(toughness)
    return d


def land(name="Forest", tapped=False):
    rules = {"Forest": ["{T}: Add {G}."], "Swamp": ["{T}: Add {B}."], "Plains": ["{T}: Add {W}."],
             "Mountain": ["{T}: Add {R}."], "Island": ["{T}: Add {U}."]}.get(name, ["{T}: Add {C}."])
    return card(name, tapped=tapped, rules=rules, is_land=True)


def player(name, life=40, me=False, battlefield=(), hand=(), commanders=(), active=False):
    d = {"name": name, "life": life, "is_you": me, "is_active": active, "hand_size": len(hand),
         "library_size": 80, "commanders": list(commanders), "battlefield": list(battlefield), "graveyard": []}
    if me:
        d["hand"] = list(hand)
    return d


def request(*, me, opps, choices=(), response_type="select", action_type="GAME_SELECT", message="Play spells and abilities",
            turn=5, step="PRECOMBAT_MAIN", active=None, untapped=None, combat_phase=None, extra_obs=None, **legal_kw):
    board = [me] + list(opps)
    obs = {"board": board, "untapped_lands": untapped if untapped is not None else
           sum(1 for p in me["battlefield"] if p.get("is_land") and not p.get("tapped"))}
    obs.update(extra_obs or {})
    legal = LegalSpec(response_type=response_type, choices=list(choices), combat_phase=combat_phase, **legal_kw)
    return DecisionRequest(game_id="t", seat=0, player_name=me["name"], seq=1, action_type=action_type, message=message,
                           context=f"T{turn}", turn=turn, step=step, active_player=active or me["name"],
                           observation=obs, legal=legal)


def agent(commander="Lathril, Blade of the Elves", name="Me"):
    a = GeneralistPlayer()
    a.on_game_start(SeatInfo(game_id="t", seat=0, name=name, commander=commander, decklist=[]))
    return a


def decide(a, req):
    d = a.decide(req)
    assert validate(d.params, req.legal) is None, d.params
    assert d.source in ("generalist", "fallback")
    return d


# ---- mulligan ---------------------------------------------------------------------------------

def mull_req(hand, free=True):
    me = player("Me", me=True, hand=hand)
    return request(me=me, opps=[player("Opp")], response_type="boolean", action_type="GAME_ASK",
                   message="Mulligan for free, draw another 7 cards?" if free else "Mulligan down to 6 cards?")


def test_mulligan_keeps_good_hand_and_ships_bad_ones():
    a = agent()
    good = [land("Forest") | {"is_land": True}, land("Swamp") | {"is_land": True}, land("Forest") | {"is_land": True},
            card("Elvish Mystic", mana_cost="{G}", power="1", toughness="1"), card("Sol Ring", mana_cost="{1}"),
            card("Imperious Perfect", mana_cost="{2}{G}", power="2", toughness="2"), card("Putrefy", mana_cost="{1}{B}{G}")]
    assert decide(a, mull_req(good)).params == {"choice": "no"}
    one_land = [land("Forest") | {"is_land": True}] + [card("Elvish Archdruid", mana_cost="{1}{G}{G}", power="2", toughness="2")] * 6
    assert decide(a, mull_req(one_land)).params == {"choice": "yes"}
    six_lands = [land("Forest") | {"is_land": True}] * 6 + [card("Putrefy", mana_cost="{1}{B}{G}")]
    assert decide(a, mull_req(six_lands)).params == {"choice": "yes"}


# ---- land selection -------------------------------------------------------------------------------

def test_land_selection_prefers_untapped_land_with_the_needed_colour():
    a = agent("Pantlaza, Sun-Favored")
    hand = [card("Rampant Growth", mana_cost="{1}{G}"), land("Forest") | {"id": "pF"}, land("Mountain") | {"id": "pM"}]
    me = player("Me", me=True, battlefield=[land("Mountain")], hand=hand)
    req = request(me=me, opps=[player("Opp")], turn=2, choices=[
        {"name": "Forest", "action": "land", "id": "pF", "index": 0},
        {"name": "Mountain", "action": "land", "id": "pM", "index": 1}])
    assert decide(a, req).params == {"choice": "pF"}


def test_land_search_fetches_the_missing_colour():
    a = agent("Pantlaza, Sun-Favored")
    hand = [card("Pantlaza, Sun-Favored", mana_cost="{2}{R}{G}{W}")]
    me = player("Me", me=True, battlefield=[land("Forest"), land("Forest"), land("Mountain")], hand=hand)
    req = request(me=me, opps=[player("Opp")], action_type="GAME_TARGET", response_type="index",
                  message="Select a basic land card", required=True, can_cancel=False, choices=[
                      {"name": "Forest", "id": "c1", "index": 0, "target_type": "card"},
                      {"name": "Plains", "id": "c2", "index": 1, "target_type": "card"}])
    assert decide(a, req).params == {"choice": "c2"}


# ---- ramp / Sol Ring --------------------------------------------------------------------------------

def test_casts_sol_ring_early():
    a = agent()
    me = player("Me", me=True, battlefield=[land("Forest")], hand=[card("Sol Ring", id="pS", mana_cost="{1}")])
    req = request(me=me, opps=[player("Opp")], turn=1, choices=[
        {"name": "Sol Ring", "action": "cast", "id": "pS", "index": 0, "mana_cost": "{1}"}])
    assert decide(a, req).params == {"choice": "pS"}


# ---- creature development --------------------------------------------------------------------------

def test_develops_the_board_instead_of_passing():
    a = agent()
    me = player("Me", me=True, battlefield=[land("Forest")] * 4)
    req = request(me=me, opps=[player("Opp")], choices=[
        {"name": "Elvish Archdruid", "action": "cast", "id": "pA", "index": 0, "mana_cost": "{1}{G}{G}", "power": "2", "toughness": "2"},
        {"name": "Llanowar Tribe", "action": "cast", "id": "pT", "index": 1, "mana_cost": "{G}{G}{G}", "power": "3", "toughness": "3"}])
    d = decide(a, req)
    assert d.params["choice"] in ("pA", "pT")


def test_unknown_card_is_still_cast():
    a = agent()
    me = player("Me", me=True, battlefield=[land("Forest")] * 3,
                hand=[card("Totally Unknown Beast", id="pU", mana_cost="{2}{G}", power="4", toughness="4", rules=["Trample"])])
    req = request(me=me, opps=[player("Opp")], choices=[
        {"name": "Totally Unknown Beast", "action": "cast", "id": "pU", "index": 0, "mana_cost": "{2}{G}", "power": "4", "toughness": "4"}])
    assert decide(a, req).params == {"choice": "pU"}
    assert any(k.startswith("unknown_card:") for k in a.memory.unsupported)


# ---- card advantage --------------------------------------------------------------------------------

def test_casts_card_draw_with_a_small_hand():
    a = agent("Wilhelt, the Rotcleaver")
    me = player("Me", me=True, battlefield=[land("Island")] * 4, hand=[card("Distant Melody", id="pD", mana_cost="{3}{U}")])
    req = request(me=me, opps=[player("Opp")], choices=[
        {"name": "Distant Melody", "action": "cast", "id": "pD", "index": 0, "mana_cost": "{3}{U}"}])
    assert decide(a, req).params == {"choice": "pD"}


# ---- attacking --------------------------------------------------------------------------------------

def attack_req(my_creatures, opp_creatures, opp_life=40, my_life=40, opps=None):
    me = player("Me", me=True, life=my_life, battlefield=my_creatures, active=True)
    opps = opps or [player("Opp", life=opp_life, battlefield=opp_creatures)]
    choices = [{"name": c["name"], "id": c["id"], "index": i, "choice_type": "attacker", "power": c["power"],
                "toughness": c["toughness"]} for i, c in enumerate(my_creatures)]
    return request(me=me, opps=opps, choices=choices, message="Select attackers", combat_phase="declare_attackers",
                   step="DECLARE_ATTACKERS", turn=10)


def test_safe_attack_with_a_creature_nothing_can_block_profitably():
    a = agent()
    big = perm("Big", 5, 5, id="pB")
    d = decide(a, attack_req([big], [perm("Grizzly", 2, 2)]))
    assert d.params.get("attackers") in ("pB", "all")


def test_no_suicide_attack_into_a_bigger_blocker():
    a = agent()
    small = perm("Small", 2, 2, id="pS")
    d = decide(a, attack_req([small], [perm("Wall", 0, 6, rules=["Defender"]), perm("Ogre", 4, 4)]))
    assert d.params == {"choice": "no"}


def test_lethal_attack_targets_the_opponent_it_kills():
    a = agent()
    flyers = [perm(f"Bird{i}", 2, 2, id=f"pF{i}", rules=["Flying"]) for i in range(3)]
    opps = [player("Healthy", life=40, battlefield=[perm("Ground", 1, 1)]), player("Weak", life=5, battlefield=[perm("Ground2", 1, 1)])]
    d = decide(a, attack_req(flyers, [], opps=opps))
    assert d.params.get("attackers") in ("all", "pF0,pF1,pF2") or set(d.params["attackers"].split(",")) == {"pF0", "pF1", "pF2"}
    assert a.memory.attack_plan["primary"] == "Weak"
    me = player("Me", me=True, battlefield=flyers)
    target = request(me=me, opps=opps, action_type="GAME_TARGET", response_type="index", turn=10,
                     message="Select a player, planeswalker, or battle to attack", required=True, can_cancel=False,
                     choices=[{"name": "Healthy", "id": "pH", "index": 0, "target_type": "player"},
                              {"name": "Weak", "id": "pW", "index": 1, "target_type": "player"}])
    assert decide(a, target).params == {"choice": "pW"}


# ---- blocking -----------------------------------------------------------------------------------------

def block_req(my_creatures, attackers, my_life=40):
    me = player("Me", me=True, life=my_life, battlefield=my_creatures)
    opp = player("Opp", battlefield=attackers, active=True)
    choices = [{"name": c["name"], "id": c["id"], "index": i, "choice_type": "blocker", "power": c["power"],
                "toughness": c["toughness"]} for i, c in enumerate(my_creatures)]
    combat = [{"blocked": False, "defending": "Me", "attackers": [{"name": a["name"], "id": a["id"], "power": a["power"],
                                                                   "toughness": a["toughness"]}]} for a in attackers]
    return request(me=me, opps=[opp], choices=choices, message="Select blockers", combat_phase="declare_blockers",
                   step="DECLARE_BLOCKERS", active="Opp", extra_obs={"combat": combat, "incoming_attackers": combat[0]["attackers"] if combat else []})


def test_favourable_block_kills_the_attacker():
    a = agent()
    d = decide(a, block_req([perm("Wall", 4, 4, id="pW")], [perm("Bear", 2, 2, id="pA")]))
    assert d.params == {"blockers": "pW:pA"}


def test_avoids_unfavourable_block_at_healthy_life():
    a = agent()
    d = decide(a, block_req([perm("Elf", 1, 1, id="pE")], [perm("Dragon", 5, 5, id="pD")], my_life=40))
    assert d.params == {"choice": "no"}


def test_chump_blocks_to_survive_lethal_damage():
    a = agent()
    d = decide(a, block_req([perm("Elf", 1, 1, id="pE")], [perm("Dragon", 6, 6, id="pD")], my_life=5))
    assert d.params == {"blockers": "pE:pD"}


# ---- targeting ------------------------------------------------------------------------------------------

def target_req(choices, message, stack=None, me_bf=(), opp_bf=()):
    me = player("Me", me=True, battlefield=list(me_bf))
    opp = player("Opp", battlefield=list(opp_bf))
    return request(me=me, opps=[opp], action_type="GAME_TARGET", response_type="index", message=message, choices=choices,
                   required=True, can_cancel=False, extra_obs={"stack": stack or []})


def test_harmful_target_picks_the_best_opposing_permanent_never_our_own():
    a = agent()
    mine = perm("Elvish Archdruid", 2, 2, id="pMine")
    small = perm("Grizzly", 2, 2, id="pSmall")
    big = perm("Zetalpa, Primal Dawn", 4, 8, id="pBig", rules=["Flying", "Double strike", "Vigilance", "Trample"])
    choices = [{"name": "Elvish Archdruid", "id": "pMine", "index": 0, "target_type": "permanent"},
               {"name": "Grizzly", "id": "pSmall", "index": 1, "target_type": "permanent", "controller": "Opp"},
               {"name": "Zetalpa, Primal Dawn", "id": "pBig", "index": 2, "target_type": "permanent", "controller": "Opp"}]
    d = decide(a, target_req(choices, "Select a creature", stack=[{"owner": "Me", "name": "Putrefy"}], me_bf=[mine], opp_bf=[small, big]))
    assert d.params == {"choice": "pBig"}


def test_beneficial_target_picks_our_own_creature():
    a = agent("Pantlaza, Sun-Favored")
    mine = perm("Ripjaw Raptor", 4, 5, id="pMine")
    theirs = perm("Ogre", 3, 3, id="pTheirs")
    choices = [{"name": "Ripjaw Raptor", "id": "pMine", "index": 0, "target_type": "permanent"},
               {"name": "Ogre", "id": "pTheirs", "index": 1, "target_type": "permanent", "controller": "Opp"}]
    d = decide(a, target_req(choices, "Select a creature", stack=[{"owner": "Me", "name": "Chandra's Ignition"}],
                             me_bf=[mine], opp_bf=[theirs]))
    assert d.params == {"choice": "pMine"}


# ---- removal --------------------------------------------------------------------------------------------

def test_removal_is_cast_only_with_a_worthwhile_target():
    a = agent()
    me = player("Me", me=True, battlefield=[land("Forest"), land("Swamp"), land("Swamp")])
    choice = [{"name": "Feed the Swarm", "action": "cast", "id": "pR", "index": 0, "mana_cost": "{1}{B}"}]
    threat = perm("Death Baron", 2, 2, id="pT", rules=["Skeletons you control and other Zombies you control get +1/+1 and have deathtouch."])
    with_target = request(me=me, opps=[player("Opp", battlefield=[threat, perm("Diregraf Captain", 2, 2)])], choices=choice)
    assert decide(a, with_target).params == {"choice": "pR"}
    empty = request(me=me, opps=[player("Opp", battlefield=[land("Island")])], choices=choice)
    assert decide(a, empty).params == {"choice": "no"}


# ---- board wipes -------------------------------------------------------------------------------------------

def test_board_wipe_when_behind_not_when_ahead():
    a = agent("Eowyn, Shieldmaiden")
    choice = [{"name": "Supreme Verdict", "action": "cast", "id": "pV", "index": 0, "mana_cost": "{1}{W}{W}{U}"}]
    lands = [land("Plains")] * 4
    theirs = [perm(f"Dino{i}", 6, 6) for i in range(4)]
    behind = request(me=player("Me", me=True, battlefield=lands + [perm("Squire", 1, 1)]),
                     opps=[player("Opp", battlefield=theirs)], choices=choice)
    assert decide(a, behind).params == {"choice": "pV"}
    ahead = request(me=player("Me", me=True, battlefield=lands + [perm(f"Knight{i}", 4, 4) for i in range(4)]),
                    opps=[player("Opp", battlefield=[perm("Bear", 2, 2)])], choices=choice)
    assert decide(a, ahead).params == {"choice": "no"}


def test_one_sided_wipe_counts_only_the_creatures_it_kills():
    a = agent()
    choice = [{"name": "Eyeblight Massacre", "action": "cast", "id": "pE", "index": 0, "mana_cost": "{2}{B}{B}"}]
    elves = [perm("Elvish Archdruid", 2, 2), perm("Imperious Perfect", 2, 2), perm("Elvish Mystic", 1, 1)]
    req = request(me=player("Me", me=True, battlefield=[land("Swamp")] * 4 + elves),
                  opps=[player("Opp", battlefield=[perm("Zombie Token", 2, 2) for _ in range(5)] + [perm("Death Baron", 2, 2)])],
                  choices=choice)
    assert decide(a, req).params == {"choice": "pE"}


# ---- commander -----------------------------------------------------------------------------------------------

def test_casts_the_commander_from_the_command_zone():
    a = agent()
    me = player("Me", me=True, battlefield=[land("Forest"), land("Swamp"), land("Forest"), land("Swamp")],
                commanders=["Lathril, Blade of the Elves"])
    req = request(me=me, opps=[player("Opp")], choices=[
        {"name": "Lathril, Blade of the Elves", "action": "activate", "id": "pL", "index": 0,
         "playable_abilities": ["Cast Lathril, Blade of the Elves"]}])
    assert decide(a, req).params == {"choice": "pL"}
    assert a.memory.commander_casts == 1


# ---- tribal synergy ------------------------------------------------------------------------------------------

def test_tribal_payoff_preferred_with_tribe_members_on_board():
    a = agent()
    elves = [perm("Elvish Mystic", 1, 1), perm("Llanowar Tribe", 3, 3), perm("Elvish Archdruid", 2, 2)]
    me = player("Me", me=True, battlefield=[land("Forest")] * 5 + elves)
    req = request(me=me, opps=[player("Opp")], choices=[
        {"name": "Wolverine Riders", "action": "cast", "id": "pOff", "index": 0, "mana_cost": "{4}{G}{G}", "power": "4", "toughness": "4"},
        {"name": "Dwynen, Gilt-Leaf Daen", "action": "cast", "id": "pLord", "index": 1, "mana_cost": "{2}{G}{G}", "power": "3", "toughness": "4"}])
    d = decide(a, req)
    assert d.params == {"choice": "pLord"}


# ---- activated abilities ------------------------------------------------------------------------------------

def test_lathril_drain_activation_is_taken_and_activations_are_capped():
    a = agent()
    elves = [perm("Elf Warrior Token", 1, 1) for _ in range(10)]
    lathril = perm("Lathril, Blade of the Elves", 2, 3, id="pL", rules=["Menace"])
    me = player("Me", me=True, battlefield=elves + [lathril], commanders=["Lathril, Blade of the Elves"])
    choices = [{"name": "Lathril, Blade of the Elves", "action": "activate", "id": "pL", "index": 0,
                "playable_abilities": ["{T}, Tap ten untapped Elves you control: Each opponent loses 10 life and you gain 10 life."]}]
    req = request(me=me, opps=[player("Opp")], choices=choices, step="POSTCOMBAT_MAIN")
    assert decide(a, req).params == {"choice": "pL"}
    # a weak generic ability is not spammed: after the cap it is refused
    junk = [{"name": "Gadget", "action": "activate", "id": "pG", "index": 0, "playable_abilities": ["{1}: Gadget gets +1/+1 until end of turn."]}]
    for _ in range(int(a.config.params.get("activation_cap_per_turn", 3)) + 2):
        d = decide(a, request(me=me, opps=[player("Opp")], choices=junk, step="POSTCOMBAT_MAIN"))
    assert d.params == {"choice": "no"}


# ---- sacrifice and discard --------------------------------------------------------------------------------------

def test_sacrifice_picks_the_least_valuable_permanent():
    a = agent("Wilhelt, the Rotcleaver")
    token = perm("Zombie Token", 2, 2, id="pTok", rules=["Decayed"])
    baron = perm("Death Baron", 2, 2, id="pBaron")
    me = player("Me", me=True, battlefield=[token, baron])
    choices = [{"name": "Death Baron", "id": "pBaron", "index": 0, "target_type": "permanent"},
               {"name": "Zombie Token", "id": "pTok", "index": 1, "target_type": "permanent"}]
    req = request(me=me, opps=[player("Opp")], action_type="GAME_TARGET", response_type="index",
                  message="Select a creature to sacrifice", choices=choices, required=True, can_cancel=False)
    assert decide(a, req).params == {"choice": "pTok"}


# ---- arbiter, determinism, config -------------------------------------------------------------------------------

def test_arbiter_weights_change_the_outcome_and_invalid_actions_are_skipped():
    legal = LegalSpec(response_type="select", choices=[{"id": "p1", "index": 0}, {"id": "p2", "index": 1}])
    recs = [Recommendation({"choice": "p1"}, 3.0, "a", "creature"), Recommendation({"choice": "p2"}, 2.0, "b", "removal"),
            Recommendation({"choice": "p9"}, 99.0, "not listed", "ramp")]
    v = arbitrate(recs, {"creature": 1.0, "removal": 1.0, "ramp": 1.0}, legal)
    assert v.action == {"choice": "p1"} and v.rejected
    v2 = arbitrate(recs, {"creature": 1.0, "removal": 2.0, "ramp": 1.0}, legal)
    assert v2.action == {"choice": "p2"}


def test_same_request_gives_the_same_decision():
    me = player("Me", me=True, battlefield=[land("Forest")] * 4)
    choices = [{"name": "Elvish Archdruid", "action": "cast", "id": "pA", "index": 0, "mana_cost": "{1}{G}{G}"},
               {"name": "Imperious Perfect", "action": "cast", "id": "pI", "index": 1, "mana_cost": "{2}{G}"}]
    r = request(me=me, opps=[player("Opp")], choices=choices)
    assert agent().decide(r).params == agent().decide(r).params


def test_genome_round_trip():
    cfg = AgentConfig.load()
    g = cfg.genome()
    assert g["w.attack"] == 1.0 and "p.pass_score" in g
    cfg2 = cfg.with_genome({"w.attack": 2.5, "p.pass_score": 3.0})
    assert cfg2.weights["attack"] == 2.5 and cfg2.params["pass_score"] == 3.0 and cfg.weights["attack"] == 1.0


# ---- no hidden information, no LLM, no I/O during decisions --------------------------------------------------------

def test_decisions_use_no_files_network_or_subprocesses(monkeypatch):
    a = agent()  # loading the catalogue and profiles happens before play
    def boom(*args, **kwargs):
        raise AssertionError("I/O during a decision")
    monkeypatch.setattr(builtins, "open", boom)
    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    monkeypatch.setattr(socket, "socket", boom)
    me = player("Me", me=True, battlefield=[land("Forest")] * 3)
    req = request(me=me, opps=[player("Opp")], choices=[
        {"name": "Elvish Archdruid", "action": "cast", "id": "pA", "index": 0, "mana_cost": "{1}{G}{G}"}])
    assert decide(a, req).params == {"choice": "pA"}


def test_agent_package_never_imports_llm_code():
    pkg = ROOT / "commander_lab" / "agents"
    for f in pkg.rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "from ...llm" not in text and "import anthropic" not in text and "claude_code" not in text, f
        assert "import random" not in text and "from random" not in text, f


def test_decisions_ignore_opponent_hands_even_if_present():
    a = agent()
    me = player("Me", me=True, battlefield=[land("Forest")] * 3)
    opp = player("Opp")
    choices = [{"name": "Elvish Archdruid", "action": "cast", "id": "pA", "index": 0, "mana_cost": "{1}{G}{G}"}]
    base = a.decide(request(me=me, opps=[opp], choices=choices)).params
    leaked = dict(opp, hand=[card("Supreme Verdict", mana_cost="{1}{W}{W}{U}")])
    assert agent().decide(request(me=me, opps=[leaked], choices=choices)).params == base


def test_names_our_own_tribe_when_asked_for_a_creature_type():
    a = agent("Eowyn, Shieldmaiden")
    me = player("Me", me=True)
    req = request(me=me, opps=[player("Opp")], action_type="GAME_CHOOSE_CHOICE", response_type="index",
                  message="Choose a creature type", choices=[{"index": 0, "description": "Noble"},
                                                             {"index": 1, "description": "Human"},
                                                             {"index": 2, "description": "Soldier"}])
    assert decide(a, req).params == {"choice": "1"}


def test_fetch_land_is_cracked_from_truncated_ability_text():
    a = agent("Pantlaza, Sun-Favored")
    expanse = card("Terramorphic Expanse", id="pX", is_land=True, rules=["{T}, Sacrifice {this}: Search your library for a basic land card, put it onto the battlefield tapped, then shuffle."])
    me = player("Me", me=True, battlefield=[expanse, land("Mountain")])
    req = request(me=me, opps=[player("Opp")], choices=[
        {"name": "Terramorphic Expanse", "index": 0, "action": "activate", "id": "pX",
         "playable_abilities": ["{T}, Sacrifice {this}: Search your library for a ..."]}])
    assert decide(a, req).params == {"choice": "pX"}


def test_profile_cast_preferences_apply_to_non_creature_spells():
    a = agent("Wilhelt, the Rotcleaver")
    me = player("Me", me=True, battlefield=[land("Swamp")] * 6 + [perm(f"Zombie Token", 2, 2) for _ in range(4)])
    req = request(me=me, opps=[player("Opp")], choices=[
        {"name": "Empty the Laboratory", "action": "cast", "id": "pE", "index": 0, "mana_cost": "{X}{X}{U}"}])
    assert decide(a, req).params == {"choice": "no"}


def test_wilhelt_sacrifices_a_spare_zombie_to_draw_and_pays_for_tokens():
    a = agent("Wilhelt, the Rotcleaver")
    tok = perm("Zombie Token", 2, 2, rules=["Decayed"])
    me = player("Me", me=True, battlefield=[land("Swamp"), land("Swamp"), tok])
    ask = dict(response_type="boolean", action_type="GAME_ASK", step="END_TURN")
    assert decide(a, request(me=me, opps=[player("Opp")], message="Sacrifice a Zombie and draw a card?", **ask)).params == {"choice": "yes"}
    assert decide(a, request(me=me, opps=[player("Opp")], message="Pay {1}{B} and create a 2/2 black Zombie creature token?", **ask)).params == {"choice": "yes"}
    bare = player("Me", me=True, battlefield=[perm("Death Baron", 2, 2)])
    assert decide(a, request(me=bare, opps=[player("Opp")], message="Sacrifice a Zombie and draw a card?", **ask)).params == {"choice": "no"}


def test_a_blocker_listed_twice_blocks_only_once():
    a = agent()
    wall = perm("Wall", 4, 4, id="pW")
    req = block_req([wall], [perm("Bear", 2, 2, id="pA"), perm("Cub", 2, 2, id="pB")])
    req.legal.choices.append(dict(req.legal.choices[0]))
    blk = decide(a, req).params.get("blockers", "")
    assert blk.count("pW:") == 1


def test_play_deck_option_turns_one_pod_seat_into_the_human():
    import argparse
    from commander_lab.cli import _pod_with_human
    pod = str(ROOT / "configs" / "core-combat-pod-v1.toml")
    for deck in ("pantlaza", "lathril", "wilhelt", "eowyn"):
        cfg = _pod_with_human(argparse.Namespace(deck=deck, pod=pod, name="Joe"))
        humans = [s for s in cfg.seats if s.type == "human"]
        assert len(humans) == 1 and humans[0].deck.stem == deck and humans[0].name == "Joe"
        assert sorted(s.type for s in cfg.seats) == ["generalist", "generalist", "generalist", "human"]
        assert not cfg.llm_seats
    assert _pod_with_human(argparse.Namespace(deck="nope", pod=pod, name="Joe")) is None


def test_destroy_effects_skip_indestructible_creatures():
    # benchmark game ccp-bench20 g02: Putrefy was spent on a Theoden carrying an indestructible counter
    a = agent()
    small = perm("Bastion Protector", 3, 3, id="pSmall")
    theoden = perm("Theoden, King of Rohan", 4, 5, id="pTheo", counters={"indestructible": 1},
                   rules=["Whenever {this} or another Human you control enters, target creature gains double strike until end of turn.", "Indestructible"])
    choices = [{"name": "Bastion Protector", "id": "pSmall", "index": 0, "target_type": "permanent", "controller": "Opp"},
               {"name": "Theoden, King of Rohan", "id": "pTheo", "index": 1, "target_type": "permanent", "controller": "Opp"}]
    d = decide(a, target_req(choices, "Select a creature", stack=[{"owner": "Me", "name": "Putrefy"}], opp_bf=[small, theoden]))
    assert d.params == {"choice": "pSmall"}
    # and removal is not cast when the only worthwhile target is indestructible
    me = player("Me", me=True, battlefield=[land("Forest"), land("Swamp"), land("Swamp")])
    choice = [{"name": "Putrefy", "action": "cast", "id": "pR", "index": 0, "mana_cost": "{1}{B}{G}"}]
    only_theoden = request(me=me, opps=[player("Opp", battlefield=[dict(theoden)])], choices=choice)
    assert decide(a, only_theoden).params == {"choice": "no"}


def test_paid_mulligan_keeps_a_flooded_hand_rather_than_going_down_a_card():
    # benchmark game ccp-bench20 g02: Wilhelt shipped 5 lands + 2 spells and kept 6 cards with 2 lands
    a = agent("Wilhelt, the Rotcleaver")  # profile max_lands = 4
    L = lambda n: land(n) | {"is_land": True}
    flooded = [L("Island"), L("Swamp"), L("Swamp"), L("Swamp"), L("Island"),
               card("Feed the Swarm", mana_cost="{1}{B}"), card("Dread Summons", mana_cost="{X}{B}{B}")]
    assert decide(a, mull_req(flooded, free=False)).params == {"choice": "no"}
    assert decide(a, mull_req(flooded, free=True)).params == {"choice": "yes"}  # the free one is still taken


def test_never_a_lone_blocker_on_a_menace_attacker():
    # benchmark game ccp-bench20-final g06: a single block on menace Lathril was dropped by the engine, re-asked forever
    a = agent("Wilhelt, the Rotcleaver")
    wall = perm("Gleaming Overseer", 1, 4, id="pW")
    lathril = perm("Lathril, Blade of the Elves", 2, 3, id="pL", rules=["Menace",
                   "Whenever {this} deals combat damage to a player, create that many 1/1 green Elf Warrior creature tokens."])
    blk = decide(a, block_req([wall], [lathril])).params.get("blockers", "")
    assert "pW:pL" not in blk


def test_a_block_prompt_that_keeps_returning_gets_no_blocks():
    a = agent()
    wall = perm("Wall", 4, 4, id="pW")
    req = block_req([wall], [perm("Bear", 2, 2, id="pA")])
    assert decide(a, req).params.get("blockers") == "pW:pA"
    decide(a, req)
    assert decide(a, req).params == {"choice": "no"}


@pytest.mark.parametrize("lands,times,answer", [(6, 1, "yes"), (6, 2, "no"), (8, 2, "yes"), (12, 214, "no"), (5, 1, "no")])
def test_multikicker_is_paid_only_as_often_as_our_mana_allows(lands, times, answer):
    """Battle box, 28 Dec 2026: Marshal's Anthem ({2}{W}{W}) was kicked 227 times over, until the decision limit."""
    from commander_lab.catalogue import Catalogue
    a = agent()
    a.catalogue = Catalogue(cards={"marshal's anthem": {"name": "Marshal's Anthem", "mana_value": 4, "rules": [
        "Multikicker {1}{W} <i>(You may pay an additional {1}{W} any number of times as you cast this spell.)</i>"]}})
    req = request(me=player("Me", me=True, battlefield=[land("Plains") for _ in range(lands)]), opps=[player("Opp")],
                  response_type="boolean", action_type="GAME_ASK", message=f"Pay {times} times Multikicker {{1}}{{W}} ?")
    assert decide(a, req).params == {"choice": answer}


@pytest.mark.parametrize("selected,done", [(0, False), (1, True), (2, True)])
def test_modes_that_cost_life_are_not_cancelled_for_ever(selected, done):
    """Battle box, 28 Dec 2026: Black Market Connections was cancelled and asked again until the decision limit, in three games."""
    modes = [{"id": "m1", "name": "1. Create a Treasure token. You lose 1 life.", "index": 0},
             {"id": "m2", "name": "2. Draw a card. You lose 2 life.", "index": 1},
             {"id": "m3", "name": "3. Create a 3/2 colorless Shapeshifter creature token with changeling. You lose 3 life.", "index": 2}][selected:]
    ends = ([{"id": "d", "name": "Done", "index": 8}] if done else []) + [{"id": "c", "name": "Cancel", "index": 9}]
    req = request(me=player("Me", me=True, life=20), opps=[player("Opp")], action_type="GAME_CHOOSE_ABILITY", choices=modes + ends,
                  message=f"Choose mode (selected {selected} of 3, min 1)<br>Black Market Connections")
    got = decide(agent(), req).params["choice"]
    assert got == "d" if done else got in ("m1", "m2", "m3")
