"""Human benchmark 2 game 3 (Sisay): fixes from comparing the owner's game with the all-AI baseline on the same deal.
Rows are cut from the baseline's own decision records (tests/fixtures/hg2-sisay3.json, each with its `source`); each
test failed on cedh-agent-v1 (4429fc5).

1. Chrome Mox's colours are those of its imprinted card, and a dual paying a two-colour cost takes the colour that
   leaves the rest payable (csi/colour_pay.py; the shared payer in combo.py is frozen): Eladamri's Call {G}{W} from Savannah
   and a G/U Mox took G from Savannah and was rolled back.
2. Starting Town enters untapped in our first three turns, so it is the land drop then (sisay_dev land_units /
   _land_rec): the baseline played Wooded Foothills on turn 1 and Starting Town tapped on turn 5.
"""
import json
from pathlib import Path

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/hg2-sisay3.json").read_text(encoding="utf-8"))
CFG = "csi-001-basic-goldfish.toml"


def _agent(row, deck, config):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / config))
    cmd, decklist = deck_lines(deck)
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd),
                             decklist=decklist))
    return a


def _req(row, seq=1):
    req = _replay(row)
    req.player_name = row["player"]
    req.seq = seq
    return req


def test_call_paid_g_from_the_mox_and_w_from_savannah():
    """Rows 33-34: Eladamri's Call is cast with Savannah and Chrome Mox (Colossal Skyturtle: G/U) untapped. The
    prompt 'Choose which mana to produce from Savannah' was answered G (index 0); the Mox cannot make W, so the cast
    failed. Now Savannah makes W."""
    cast, prompt = ROWS["g3-33"], ROWS["g3-34"]
    a = _agent(cast, "sisay", CFG)
    d = a.decide(_req(cast, 1))
    assert d.params["choice"] == "p35", d.rationale
    if d.params.get("mana_plan"):
        # M1 (csi/resources.py): the shared payer reads the Mox's imprint, so the cast carries an exact plan: the
        # Mox (G) and Savannah's second ability ({W}); no colour prompt is left to answer
        assert set(d.params["mana_plan"].split(",")) == {"p33", "p231:1"}, d.params
        return
    assert prompt["decision"] == {"choice": "0"}
    d = a.decide(_req(prompt, 2))
    assert d.params == {"choice": "1"}, d.rationale
    assert "colour pay: Savannah makes W" in d.rationale, d.rationale


def test_imprinted_mox_colours():
    from types import SimpleNamespace as NS
    from commander_lab.agents.csi.colour_pay import imprinted_colours
    row = ROWS["g3-34"]
    a = _agent(row, "sisay", CFG)
    mox = next(c for b in row["observation"]["board"] if b.get("is_you") for c in b["battlefield"]
               if c["name"] == "Chrome Mox")
    ctx = NS(catalogue=a.catalogue)
    assert imprinted_colours(ctx, mox["rules"]) == {"G", "U"}
    assert imprinted_colours(ctx, mox["rules"][:2]) == set()


def test_starting_town_is_the_early_land_drop():
    """Row 14 (turn 1): Wooded Foothills was played with Starting Town in hand; rows 45 and 65 (turns 2 and 3) too
    (Bayou, Underground Sea). Starting Town enters untapped only in those turns: it is played first."""
    for key in ("g3-14", "g3-45", "g3-65"):
        row = ROWS[key]
        assert row["decision"]["choice"] != "p37"
        d = _agent(row, "sisay", CFG).decide(_req(row))
        assert d.params == {"choice": "p37"}, (key, d.rationale)
        assert "land drop first: Starting Town" in d.rationale, (key, d.rationale)


def test_starting_town_after_turn_three_is_a_tapped_land():
    from types import SimpleNamespace as NS
    from commander_lab.agents.csi.sisay_dev import early_untapped
    h = NS(name="Starting Town", rules=["{this} enters tapped unless it's your first, second, or third turn of the game."])
    assert early_untapped(NS(view=NS(turn=3)), h)
    assert not early_untapped(NS(view=NS(turn=4)), h)


# ---- the owner's turn-4 board (scenario hg2-g3-emiel-selvala): Emiel + Derevi + Selvala, Mount Doom in the library ----

def _convert_agent(row):
    a = _agent(row, "sisay", CFG)
    a.config.params["sisay_convert_budget"] = 2990
    return a


def test_emiel_counter_declined_on_the_loop_board():
    """Row 5: Emiel's 'Pay {G/W} and put a +1/+1 counter' was answered yes, tapping Derevi and Loki's Scepter (the
    first blink's mana). On the loop board the mana is the loop's: no."""
    row = ROWS["sc-5"]
    d = _convert_agent(row).decide(_req(row))
    assert d.params == {"choice": "no"}, d.rationale
    assert "Emiel's counter declined" in d.rationale


def test_loop_started_before_fetching_mount_doom():
    """Row 6: Selvala tapped, the pool empty, Bayou, Plateau, Volcanic Island, Derevi and Loki's Scepter untapped,
    Mount Doom in the library. Sisay's search for Doom took all five ('does not kill: ... no mana for the next
    blink') and the loop never started. Now Emiel blinks Derevi first, Derevi untaps Selvala (7 for {G}: net +3 a
    blink), and the plan kills every opponent."""
    row = ROWS["sc-6"]
    assert "mana_plan" in row["decision"] and row["decision"]["choice"] == "p20"     # Sisay's search
    a = _convert_agent(row)
    a.config.params["csi_win_exec"] = 0      # the reserve path by itself; the executor on this board: test_win_loops.py
    d = a.decide(_req(row))
    assert d.params["choice"] == "p13", d.rationale                                   # Emiel
    assert "blink Derevi, untap Selvala" in d.rationale and "kills every opponent" in d.rationale, d.rationale
