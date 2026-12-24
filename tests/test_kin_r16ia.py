"""Kinnan's faults of round 16's interactive games: Mana Vault's upkeep paid with the colours of the engine's looks, a commander's fourth
cast planned for the third's cost and without the filter it needs, and the creatures of a paid look declined."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import win_exec
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.deterministic import try_resolve
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import ROOT

ROWS = json.loads((ROOT / "tests/fixtures/kin-r16ia.json").read_text(encoding="utf-8"))
CONFIGS = ("csi-001", "csi-001-goldfish")


def pilot(config="csi-001"):
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{config}.toml"))
    cmd, dl = deck_lines("kinnan")
    ag.on_game_start(SeatInfo(game_id="t", seat=0, name="Kinnan", commander=" + ".join(cmd), decklist=dl))
    return ag


def ask(ag, row, change=None):
    """The prompt as the seat gets it: noted, then answered by the deterministic layer or by the pilot."""
    r = json.loads(json.dumps(row))
    if change is not None:
        change(next(p for p in r["observation"]["board"] if p.get("is_you")))
    q = _replay(r)
    q.player_name = "Kinnan"
    ag.on_prompt(q)
    return try_resolve(q) or ag.decide(q)


def ids(row):
    return {p["name"]: p["id"] for b in row["observation"]["board"] if b.get("is_you") for p in b["battlefield"]}


# ---- the creatures of a paid look -----------------------------------------------------------------------------------------------

def test_the_ninth_look_takes_its_creature_too():
    ag = pilot()
    got = [ask(ag, ROWS["ninth"][0]).params["choice"] for _ in range(12)]
    assert got == ["yes"] * 12


def test_a_question_nobody_paid_for_is_still_declined_in_the_end():
    row = json.loads(json.dumps(ROWS["ninth"][0]))
    row["observation"]["stack"][-1]["ability_text"] = "Whenever a creature enters, you may put a creature card onto the battlefield."
    ag = pilot()
    assert [ask(ag, row).params["choice"] for _ in range(12)][-1] == "no"


# ---- Mana Vault's upkeep ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("config", CONFIGS)
@pytest.mark.parametrize("key", ["vault", "vault-again"])
def test_the_colours_of_the_looks_are_not_paid_into_mana_vault(key, config):
    """Kinnan and Basalt Monolith run (in the second row the Monolith is tapped, and untapping it leaves one look)."""
    d = ask(pilot(config), ROWS[key][0])
    assert d.params["choice"] == "no" and "looks at the library" in d.rationale


def test_without_the_engine_the_offer_is_weighed_as_before():
    def alone(me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Basalt Monolith"]
    assert "looks at the library" not in ask(pilot(), ROWS["vault"][0], alone).rationale


def test_the_lands_left_untapped_pay_for_the_look():
    """The main phase of that turn as it would have been."""
    def kept(me):
        for p in me["battlefield"]:
            p["tapped"] = p["name"] == "Mana Vault"
    row = ROWS["unlooked"][0]
    d = ask(pilot(), row, kept)
    assert d.params["choice"] == ids(row)["Basalt Monolith"] and "a look, not a win" in d.rationale


# ---- the commander's cost -------------------------------------------------------------------------------------------------------

def test_a_cast_between_two_decisions_is_counted():
    """Cast a third time, in play and back in the command zone while the engine listed nothing to play: the fourth costs {6}{G}{U}, and
    seven lands pay that only through Simic Signet."""
    ag = pilot()
    last = None
    for row in ROWS["tax"]:
        last = ask(ag, row)
    assert ag.memory.__dict__["csi_cmd_tax"]["Kinnan, Bonder Prodigy"] == 3
    have = ids(ROWS["tax"][-1])
    plan = [e.split(":")[0] for e in last.params["mana_plan"].split(",")]
    lands = {have[n] for n in ("Boseiju, Who Endures", "Breeding Pool", "Gemstone Caverns", "Island", "Rejuvenating Springs", "Tropical Island", "Yavimaya Coast")}
    assert set(plan) == lands | {have["Simic Signet"]} and len(plan) == 8
    assert plan.index(have["Simic Signet"]) < 7                                    # the land after it feeds it


def test_a_short_plan_is_left_to_the_engine_when_plain_sources_pay():
    ag = pilot()
    d = ask(ag, ROWS["tax"][0])                                                   # {4}{G}{U} from six lands
    assert len(d.params["mana_plan"].split(",")) == 2


# ---- the loop's rock ----------------------------------------------------------------------------------------------------

def test_the_loops_rock_is_ours_when_an_opponent_has_the_same():
    choices = ROWS["two-rings"][0]["choices"]
    rings = [c for c in choices if c["name"] == "Sol Ring"]
    assert len(rings) == 2 and rings[0].get("controller")           # the opponent's is offered first
    c = win_exec._ours_by_name(SimpleNamespace(choices=choices), ("Sol Ring",))
    assert c["id"] == rings[1]["id"] and not c.get("controller")


# ---- a spell no mana is spent on ----------------------------------------------------------------------------------------------

def test_a_free_rock_is_not_cast_into_lavinia():
    row = ROWS["lavinia"][0]
    assert ask(pilot(), row).params["choice"] == "no"
    free = json.loads(json.dumps(row))
    for b in free["observation"]["board"]:
        b["battlefield"] = [p for p in b["battlefield"] if not p["name"].startswith("Lavinia")]
    assert ask(pilot(), free).params["choice"] == "p21"


def test_a_free_rock_whose_cast_is_wanted_is_still_cast():
    """Our own trigger on the cast is what we want of it: her counter comes too late for that."""
    row = json.loads(json.dumps(ROWS["lavinia"][0]))
    me = next(b for b in row["observation"]["board"] if b.get("is_you"))
    me["battlefield"].append({"id": "p900", "name": "Hullbreaker Horror", "power": 7, "toughness": 8, "rules": [
        "Whenever you cast a spell, choose up to one &mdash;: &bull Return target spell you don't control to its owner's hand.: "
        "&bull Return target nonland permanent to its owner's hand.: "]})
    assert "Lavinia-style" not in ask(pilot(), row).rationale
