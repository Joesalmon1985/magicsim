"""RogThras's missed wins and lost turns of rounds 10 and 11, replayed: each key of rog-rows.json is one seat's recorded
decisions, put through the pilot in order; the last answer is the one checked."""
from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import combat
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rog-rows.json").read_text(encoding="utf-8"))


def play(key, config="csi-001-basic-goldfish"):
    """(each decision with the name it chose)."""
    rows = ROWS[key]
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{config}.toml"))
    cmd, dl = deck_lines("rogthras")
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="RogThras", commander=" + ".join(cmd), decklist=dl))
    out = []
    for k, r in enumerate(rows):
        q = _replay(r)
        q.player_name, q.seq = "RogThras", k
        d = ag.decide(q)
        got = str(d.params.get("choice")).removeprefix("mana:")
        names = {str(c.get("id")): c.get("name") for c in r["legal"].get("choices") or []}
        names.update({str(c.get("id")): c.get("name") for p in r["observation"].get("board", []) for c in p.get("battlefield", [])})
        out.append((names.get(got, got), d))
    return out


# ---- H: a lethal attack is not thrown away -----------------------------------------------------------------------------

@pytest.mark.parametrize("config", ["csi-001-basic-goldfish", "csi-001-basic"])
def test_an_opposing_trigger_does_not_end_a_lethal_attack(config):
    got = play("r11-fresh-02-hold", config)
    assert [n for n, _d in got[1:]] == ["no"] * 3, [d.rationale for _n, d in got[1:]]
    assert "pass until damage" in got[-1][1].rationale


def test_no_draw_from_an_empty_library():
    name, d = play("r11-fresh-02-cycle")[0]
    assert name == "no", d.rationale


def _ctx(stack=(), goldfish=0, library=0, choices=(), kind="priority", message="", main=False, step="DECLARE_ATTACKERS"):
    from tests.test_win_exec import CAT
    me = SimpleNamespace(name="Me", battlefield=[], library_size=library)
    return SimpleNamespace(view=SimpleNamespace(me=me, stack=list(stack), my_turn=True, is_main_phase=main, step=step), kind=kind,
                           choices=list(choices), catalogue=CAT, req=SimpleNamespace(message=message, observation={}),
                           p=lambda k, d=0: goldfish if k == "csi_goldfish" else d)


@pytest.mark.parametrize("item,yes", [
    ({"owner": "Me", "name": "Lightning Bolt"}, False),
    ({"owner": "Them", "name": "Fog"}, True),
    ({"owner": "Them", "name": "X", "ability_text": "Destroy target creature."}, True),
    ({"owner": "Them", "name": "X", "ability_text": "Whenever another creature enters, its controller may draw a card."}, False),
])
def test_what_is_worth_answering_during_a_lethal_attack(item, yes):
    assert combat.answerable(_ctx([item])) is yes
    assert combat.answerable(_ctx([item], goldfish=1)) is False


SPEC = SimpleNamespace(rec=lambda params, score, why, **kw: SimpleNamespace(params=params, score=score, why=why))


def test_the_empty_library_vetoes_draws_only():
    offers = [{"name": n, "id": n, "action": "cast"} for n in ("Cloud of Faeries", "Borne Upon a Wind", "Sol Ring",
                                                               "Birds of Paradise", "Snap")]
    combat_ = {r.params["choice"] for r in combat.empty_library(SPEC, _ctx(choices=offers))}
    assert combat_ == {"Cloud of Faeries", "Borne Upon a Wind"}
    # in the main phase the same offer casts the creature
    assert {r.params["choice"] for r in combat.empty_library(SPEC, _ctx(choices=offers, main=True))} == {"Borne Upon a Wind"}
    assert combat.empty_library(SPEC, _ctx(choices=offers, library=1)) == []
    ask = combat.empty_library(SPEC, _ctx(kind="ask", message="Draw a card?"))
    assert ask[0].params == {"choice": "no"}


# ---- the turns the two reviews named -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("key,name,says", [
    # C and J: wins on the recorded turn that the set-up search did not know the moves for
    ("r10-seen-06-32", "Sokenzan, Crucible of Defiance", "set-up for witness_snap_cradle"),
    ("r10-fresh-04-66", "Earthcraft", "tutor Finale of Devastation X=4 -> The Unbeatable Squirrel Girl"),
    ("r10-seen-07-53", "Badgermole Cub", "harmonize Nature's Rhythm X=4 -> The Unbeatable Squirrel Girl"),
    ("r11-fresh-12-44", "Nature's Rhythm", "chatter Chatterstorm"),
    ("r11-fresh-12-73", "Nature's Rhythm", "harmonize Nature's Rhythm X=3 -> Enduring Vitality"),
    ("r11-fresh-01-108", "Sowing Mycospawn", "tutor Sowing Mycospawn -> Gaea's Cradle"),
    ("r11-fresh-09-58", "Vibrance", "tutor Vibrance -> Gaea's Cradle"),
    # A and I: nothing starts this turn, and the engine runs next turn with the cards then in hand
    ("r10-seen-07-16", "Sylvan Scrying", "next turn: squirrel_vitality_shangchi"),
    ("r10-fresh-05-19", "Thrasios, Triton Hero", "next turn: squirrel_vitality_shangchi"),
    ("r10-seen-03-22", "Green Sun's Zenith", "next turn: squirrel_vitality_shangchi"),
    ("r11-fresh-02-40", "Spellseeker", "next turn: witness_snap_cradle"),
    # D: the fetch takes the basic that Earthcraft untaps
    ("r10-seen-12-19", "Forest", "squirrel_earthcraft"),
    # F, K, L
    ("r10-seen-02-16", "no", "Remora's upkeep"),
    ("r11-seen-06-31", "no", "no other land of ours"),
    ("r11-fresh-05-86", "no", ""),
    ("r11-seen-08-89", "no", ""),
    ("r11-fresh-01-117", "Sowing Mycospawn", "Springheart Nantuko goes on our"),
    ("r10-seen-09-32", "City of Brass", "Wild Growth goes on our"),
    ("r11-fresh-04-73", "0", "evoke"),
    ("r11-fresh-04-74", "4", "{G}{G} was spent"),
])
def test_the_reviewed_turn(key, name, says):
    got, d = play(key)[0]
    assert got == name and says in d.rationale, (got, d.rationale)


@pytest.mark.parametrize("key", ["r10-fresh-07-8", "r10-fresh-06-8"])
def test_crop_rotation_waits_while_it_would_cost_a_colour_or_mana(key):
    """B: turn 1, Gaea's Cradle and Talon Gates both missing, one land in play that makes the hand's colours."""
    assert ROWS[key][0]["decision"]["choice"] != "no"
    name, d = play(key)[0]
    assert name != "Crop Rotation", d.rationale


def test_a_copy_is_not_a_legend_we_control():
    name, d = play("r10-seen-10-86")[0]
    assert name not in ("Kinnan, Bonder Prodigy", "Rograkh, Son of Rohgahh"), d.rationale


# ---- what the engine boards showed (r11rog) ----------------------------------------------------------------------------------

def test_an_ability_is_paid_without_its_own_creature():
    """Thrasios's {2} from Tropical Island and Thrasios himself: the bridge never taps the payer, and the cast was undone."""
    name, d = play("r11-fresh-10-54")[0]
    assert name != "Thrasios, Triton Hero", d.rationale


def test_a_filter_is_fed_with_colourless():
    """Talon Gates's {1} took Dryad Arbor's green, and Sol Ring was left for Vibrance's {R/G}."""
    name, d = play("board-rs03-0")[0]
    row = ROWS["board-rs03-0"][0]
    ids = {p["name"]: p["id"] for s in row["observation"]["board"] if s.get("is_you") for p in s["battlefield"]}
    plan = [e.split(":")[0] for e in d.params["mana_plan"].split(",")]
    assert name == "Vibrance" and plan == [ids["Talon Gates of Madara"], ids["Sol Ring"], ids["Dryad Arbor"]], d.params


def test_squirrel_girls_own_mana_floats_first():
    got = play("board-rs02-19")                 # and of her two abilities the mana one is picked
    assert got[-2][1].params["choice"].startswith("mana:"), got[-2][1].rationale
    assert got[-1][1].params["choice"] == "1", got[-1][1].rationale


def test_nothing_is_cast_over_our_own_trigger_with_the_kill_in_hand():
    """rs03 rows 622-627: Flesh Duplicate copied Badgermole Cub, and over its trigger Wan Shi Tong was cast for X = 352."""
    assert [n for n, _d in play("board-rs03-627")][-1] == "no"


def test_a_large_x_draw_is_not_cast_into_a_small_library():
    offers = [{"name": "Wan Shi Tong, Librarian", "id": "w", "action": "cast", "mana_cost": "{X}{U}{U}"}]
    ctx = _ctx(choices=offers, library=3, main=True)
    ctx.view.me.battlefield = [SimpleNamespace(tapped=False, rules=[]) for _ in range(8)]
    ctx.memory = SimpleNamespace()
    assert combat.empty_library(SPEC, ctx)
    ctx.view.me.library_size = 60
    assert not combat.empty_library(SPEC, ctx)


def test_colourless_mana_does_not_count_as_squirrel_mana():
    """rs06 row 7: with Ancient Tomb ten mana, four of it colourless: the third activation could not be paid, so the land alone is
    no engine; Dryad Arbor or Chatterstorm with it is."""
    _name, d = play("board-rs06-7")[-1]
    assert "land Ancient Tomb; 1 positions" not in d.rationale, d.rationale


def test_a_thin_dig_casts_the_creatures_it_drew():
    """rs05: one mana an iteration, and Marwyn, Formidable Speaker and Training Grounds stayed in hand for a thousand decisions."""
    _name, d = play("board-rs05-dig")[-1]
    assert "during the dig" in d.rationale, d.rationale
