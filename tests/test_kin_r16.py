"""Kinnan's faults of round 16's goldfish games: a loop whose two rocks are both in play, the colours of the second dig, the rock a
Hullbreaker trigger returns, and a search for any card."""
from __future__ import annotations

import json

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import ROOT

ROWS = json.loads((ROOT / "tests/fixtures/kin-r16.json").read_text(encoding="utf-8"))


def decided(key, config="csi-001-goldfish", change=None):
    """(what was chosen by name, the decision, the row) of a pilot that sees the row first."""
    r = json.loads(json.dumps(ROWS[key][0]))
    if change is not None:
        change(r, next(p for p in r["observation"]["board"] if p.get("is_you")))
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{config}.toml"))
    cmd, dl = deck_lines("kinnan")
    ag.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="Kinnan", commander=" + ".join(cmd), decklist=dl))
    q = _replay(r)
    q.player_name = "Kinnan"
    d = ag.decide(q)
    return {str(c.get("id")): c.get("name") for c in r["legal"]["choices"]}.get(str(d.params.get("choice"))), d, r


# ---- both rocks in play ---------------------------------------------------------------------------------------------------

def test_a_free_spell_starts_the_loop_for_a_look():
    """tr-r16 gf-seen-01 row 112: Hullbreaker Horror, Sol Ring, a tapped Grim Monolith, and Mox Diamond with no land to discard."""
    name, d, _r = decided("loop")
    assert name == "Mox Diamond" and "a look, not a win" in d.rationale and "bounce" in d.rationale


def test_without_the_creature_there_is_no_loop():
    def gone(_r, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Hullbreaker Horror"]
    assert "a look" not in decided("loop", change=gone)[1].rationale


# ---- the trigger outside a plan ---------------------------------------------------------------------------------------------

def test_our_tapped_rock_comes_back_not_their_creature():
    assert decided("trigger")[0] == "Grim Monolith"                               # Tymna in the recorded game
    name, d, _r = decided("rock-under")                                           # Grim Monolith, being cast, will pay for Sol Ring
    assert name == "Sol Ring" and "comes back untapped" in d.rationale and d.params["choice"] in {
        p["id"] for b in ROWS["rock-under"][0]["observation"]["board"] if b.get("is_you") for p in b["battlefield"]}


def test_a_rock_we_cannot_cast_again_stays_and_so_does_one_that_is_untapped():
    def broke(_r, me):
        me["mana_pool"] = {}
        for p in me["battlefield"]:
            p["tapped"] = True
    assert "comes back untapped" not in decided("trigger", change=broke)[1].rationale

    def fresh(_r, me):
        for p in me["battlefield"]:
            p["tapped"] = False
    assert "comes back untapped" not in decided("trigger", change=fresh)[1].rationale


def test_at_an_interactive_table_the_trigger_is_not_for_mana():
    assert "comes back untapped" not in decided("trigger", config="csi-001")[1].rationale


# ---- the colours of the second dig --------------------------------------------------------------------------------------------

def test_the_first_dig_leaves_the_colours_of_the_second():
    """tr-r16 gf-fresh-01 row 109: both lands paid {G}{U}, and Elvish Mystic's {G}{G} paid for nothing."""
    _n, d, r = decided("digs")
    ids = {p["name"]: p["id"] for b in r["observation"]["board"] if b.get("is_you") for p in b["battlefield"]}
    used = {w.split(":")[0] for w in d.params["mana_plan"].split(",")}
    assert ids["Elvish Mystic"] in used and len(used & {ids["Breeding Pool"], ids["Tropical Island"]}) == 1


def test_one_payment_is_as_good_as_another_when_only_one_dig_can_be_paid():
    def alone(_r, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Elvish Mystic"]
    _n, d, r = decided("digs", change=alone)
    ids = {p["name"]: p["id"] for b in r["observation"]["board"] if b.get("is_you") for p in b["battlefield"]}
    assert {ids["Breeding Pool"], ids["Tropical Island"]} <= {w.split(":")[0] for w in d.params["mana_plan"].split(",")}


# ---- a search for any card ----------------------------------------------------------------------------------------------------

def test_any_card_is_the_half_of_the_engine_that_is_missing():
    name, d, _r = decided("symmetry")
    assert name == "Basalt Monolith" and "the engine running next turn" in d.rationale


def test_not_when_the_engine_would_not_run_next_turn():
    def poor(r, me):
        me["battlefield"] = []
        me["hand"] = [h for h in me.get("hand") or [] if h["name"] not in ("Hedge Maze", "Flooded Strand")]
    assert "the engine running next turn" not in decided("symmetry", change=poor)[1].rationale
