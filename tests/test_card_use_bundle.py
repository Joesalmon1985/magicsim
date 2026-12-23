"""Four card-use defects from training rounds tr-r01 and tr-r02 (commander_lab/agents/csi/card_use.py, goldfish.py).

Fixture tests/fixtures/card-use-bundle.json: the seat's own decision rows, cut from runs/tr-r0*/ (nothing privileged);
each row names its source game and 1-based row in decisions/seatN.jsonl. A row marked 'doctored' below is a real row
with one public fact changed, said so in the test.

  B1  Rain of Filth cast as 'early ramp' and the lands then sacrificed for a spell that does not win
      (tr-r02 gf g03-18cf BlueFarm rows 32-35; g01-6d30 BlueFarm1 rows 36-38).
  B2  goldfish: Kinnan evoked Endurance and Subtlety, BlueFarm cast Mnemonic Betrayal; interactive: Endurance evoked
      on turn 1 with nothing in any graveyard.
  B3  a channel land used while it is the only land in hand (or with fewer than three lands out)
      (tr-r02 ia g01-ca4a Sisay row 58; g06-a67a BlueFarm row 229).
  B4  Pact of Negation cast when {3}{U}{U} cannot be paid at the next upkeep (tr-r02 ia g06-a67a Kinnan row 140).
"""

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_csi import _catalogue

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/card-use-bundle.json").read_text(encoding="utf-8"))
GOLDFISH = {"bluefarm": "csi-001-goldfish", "kinnan": "csi-001-goldfish",
            "sisay": "csi-001-basic-goldfish", "rogthras": "csi-001-basic-goldfish"}
INTERACTIVE = {"bluefarm": "csi-001", "kinnan": "csi-001", "sisay": "csi-001-basic", "rogthras": "csi-001-basic"}


def _agent(deck, name, cfg_name):
    cfg = AgentConfig.load(ROOT / "configs/agents" / f"{cfg_name}.toml")
    a = CsiPlayer(config=cfg, catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    cmd, decklist = deck_lines(deck)
    a.on_game_start(SeatInfo(game_id="t", seat=0, name=name, commander=" + ".join(cmd), decklist=decklist))
    return a


def _decide(row, cfg_name=None, goldfish=False):
    cfg_name = cfg_name or (GOLDFISH if goldfish else INTERACTIVE)[row["deck"]]
    a = _agent(row["deck"], row["name"], cfg_name)
    # these rows pin the card-use bundle; with Joe's draw-the-deck rule a Kinnan engine with Thrasios digs first
    # (hard-7e00-918: Nyxbloom + Grim, pool 16, Thrasios draws down to 8 before Endurance)
    a.config.params["kinnan_draw_deck"] = 0
    req = _replay(row)
    req.player_name = row["name"]
    d = a.decide(req)
    names = {str(c.get("id", c.get("index"))): c for c in row["legal"]["choices"]}
    return names.get(str(d.params.get("choice"))), d


def _label(c):
    return None if c is None else (c.get("name") or c.get("description"))


def _row(key):
    return copy.deepcopy(ROWS[key])


def _is_pass(c):
    return c is None


# ---- B1: Rain of Filth ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", ["rain-18cf-32", "rain-6d30-36"])
def test_b1_rain_of_filth_is_not_cast_as_early_ramp(key):
    r = _row(key)
    assert any(c["name"] == "Rain of Filth" for c in r["legal"]["choices"])
    c, d = _decide(r, goldfish=True)
    assert _label(c) != "Rain of Filth", d.rationale


@pytest.mark.parametrize("key", ["rain-18cf-34", "rain-6d30-38"])
def test_b1_no_spell_outside_a_win_is_paid_by_sacrificing_lands(key):
    r = _row(key)
    assert "Rain of Filth" in {str(g.get("name")) for b in r["observation"]["board"] if b.get("is_you")
                               for g in b.get("graveyard") or []}      # Rain resolved earlier this turn
    c, d = _decide(r, goldfish=True)
    assert _is_pass(c), (c, d.rationale)                               # Tymna's mana_plan sacrificed both lands


@pytest.mark.parametrize("key", ["rain-18cf-32", "rain-18cf-34"])
def test_b1_also_in_the_interactive_config(key):
    c, d = _decide(_row(key))
    assert _label(c) not in ("Rain of Filth", "Tymna the Weaver"), d.rationale


@pytest.mark.parametrize("key", ["rainwin-c617-279"])
def test_b1_unchanged_rain_of_filth_inside_a_verified_win_is_still_cast(key):
    import copy
    r = copy.deepcopy(_row(key))
    # as recorded Sisay's Force of Will is on our Thassa's Oracle: Demonic Consultation in response would lose, so nothing is paid for it
    c, d = _decide(r, goldfish=True)
    assert _label(c) != "Rain of Filth", d.rationale
    # in response to the Oracle's trigger, and with Tainted Pact for Consultation, which Lotus Petal cannot pay alone, Rain wins
    me = next(p for p in r["observation"]["board"] if p.get("is_you"))
    for z in (me["hand"], r["legal"]["choices"]):
        for h in z:
            if isinstance(h, dict) and h.get("name") == "Demonic Consultation":
                h.update(name="Tainted Pact", mana_cost="{1}{B}")
    r["observation"]["stack"] = [{"owner": "BlueFarm", "name": "Thassa's Oracle", "source_card": "Thassa's Oracle",
                                  "ability_text": "When {this} enters, look at the top X cards of your library"}]
    c, d = _decide(r, goldfish=True)
    assert _label(c) == "Rain of Filth", d.rationale
    assert "verified win" in d.rationale


def test_rain_of_filth_win_through_gifts_is_no_win_under_lavinia():
    # 6c8c row 130: the 'verified win' began with Gifts Ungiven (mana value 4) while Sisay's Lavinia, Azorius
    # Renegade capped our noncreature spells at our 3 lands (F-080, the card model now reads the cap: tr-r08 finish);
    # with no win, Rain of Filth is not cast
    r = _row("rainwin-6c8c-130")
    c, d = _decide(r)
    assert _label(c) != "Rain of Filth", d.rationale


def test_b1_unchanged_rain_of_filth_for_necropotence_is_still_cast():
    # the established line (tests/test_csi_bench.py): Rain, then Necropotence paid by the lands' sacrifice
    import tests.test_csi_bench as tb
    d = tb._decide("rain_necro")
    assert tb._pick(tb.FX["rain_necro"], d) == "Rain of Filth", d.rationale
    d = tb._decide("rain_necro_pay")
    assert tb._pick(tb.FX["rain_necro_pay"], d) == "Necropotence", d.rationale


def test_b1_the_four_decklists_have_one_land_sacrifice_mana_card():
    # every card of the four lists whose rules turn a land into mana by sacrificing it (read from the catalogue)
    import re
    cat = _catalogue()
    found = set()
    for deck in ("bluefarm", "kinnan", "sisay", "rogthras"):
        for line in deck_lines(deck)[1]:
            n = re.sub(r"^\d+\s+", "", line).replace(" (commander)", "")
            e = cat.get(n) or {}
            text = " ".join(str(x) for x in e.get("rules") or []).lower()
            if "sacrifice this land: add" in text:
                found.add(n)
    assert found == {"Rain of Filth"}


# ---- B2: goldfish evoke and Mnemonic Betrayal ---------------------------------------------------------------------
def test_b2_goldfish_never_evokes_endurance():
    r = _row("endurance-613d-164")              # 'You may choose an alternative cost': 0 = evoke, 1 = normal
    assert r["legal"]["choices"][0]["description"].startswith("Cast with Evoke")
    c, d = _decide(r, goldfish=True)
    assert str(c["description"]).startswith("Cast with no alternative cost"), d.rationale


def test_b2_goldfish_never_evokes_subtlety():
    r = _row("subtlety-a9eb-100")
    c, d = _decide(r, goldfish=True)
    assert str(c["description"]).startswith("Cast with no alternative cost"), d.rationale


def test_b2_goldfish_does_not_start_a_cast_that_only_evoke_could_pay():
    r = _row("endurance-613d-163")              # every land tapped: only the evoke cost is left
    c, d = _decide(r, goldfish=True)
    assert _label(c) != "Endurance", d.rationale


@pytest.mark.parametrize("key", ["endurance-613d-169", "subtlety-dc30-709"])
def test_b2_goldfish_enter_trigger_takes_no_target(key):
    r = _row(key)
    assert r["legal"]["can_cancel"] and not r["legal"]["required"]       # 'up to one': the prompt allows no target
    old = r["decision"]["choice"]
    assert old not in (None, "no")                                         # the old pilot aimed it at a player
    c, d = _decide(r, goldfish=True)
    assert d.params.get("choice") == "no", d.rationale


def test_b2_goldfish_never_casts_mnemonic_betrayal():
    r = _row("mnemonic-a8d6-116")
    c, d = _decide(r, goldfish=True)
    assert _label(c) != "Mnemonic Betrayal", d.rationale


def test_b2_unchanged_goldfish_still_hard_casts_endurance_and_subtlety():
    # M3: Subtlety's hard cast in hard-ede0-302 was the stack specialist's counter of Shang-Chi (danger 7.5), an
    # interaction cast. With the stack specialist not loaded it is no longer made; Endurance's hard cast is development
    # since tr-r10 a live engine (Grim Monolith here) pays Kinnan's dig first; without those looks it is the cast
    # since f4864f6 the win search proves a win here with Finale back from the graveyard, and digs for it: off as well
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("COMMANDER_LAB_PARAMS", "csi_engine_looks=0,csi_win_exec=0")
        c, d = _decide(_row("hard-7e00-918"), goldfish=True)
    assert _label(c) == "Endurance", d.rationale
    c, d = _decide(_row("hard-7e00-919"), goldfish=True)
    assert str(c["description"]).startswith("Cast with no alternative cost"), d.rationale
    c, d = _decide(_row("hard-ede0-302"), goldfish=True)
    assert _label(c) != "Subtlety", d.rationale
    c, d = _decide(_row("hard-ede0-303"), goldfish=True)
    assert str(c["description"]).startswith("Cast with no alternative cost"), d.rationale


# ---- B2b: interactive Endurance evoked with nothing to aim at ------------------------------------------------------
def test_b2b_interactive_endurance_is_not_evoked_on_turn_one_with_empty_graveyards():
    r = _row("ia-endurance-43be-17")
    assert r["turn"] == 1
    assert all(not (b.get("graveyard") or []) for b in r["observation"]["board"])
    c, d = _decide(r)
    assert _label(c) != "Endurance", d.rationale
    p = _row("ia-endurance-43be-18")                    # had the cast gone ahead, the prompt takes the normal cost
    c, d = _decide(p)
    assert str(c["description"]).startswith("Cast with no alternative cost"), d.rationale


def _with_oracle_in_an_opponents_graveyard(r):
    for b in r["observation"]["board"]:
        if not b.get("is_you"):
            b["graveyard"] = [{"name": "Thassa's Oracle", "id": "p9999"}]
            return r
    raise AssertionError("no opponent")


def test_b2b_unchanged_interactive_endurance_is_evoked_for_a_named_graveyard_threat():
    # doctored: the same turn-1 row with Thassa's Oracle added to an opponent's graveyard (an opposing escape/recursion
    # piece is the reason the evoke guard accepts)
    p = _with_oracle_in_an_opponents_graveyard(_row("ia-endurance-43be-18"))
    c, d = _decide(p)
    assert str(c["description"]).startswith("Cast with Evoke"), d.rationale
    r = _with_oracle_in_an_opponents_graveyard(_row("ia-endurance-43be-17"))
    c, d = _decide(r)
    assert _label(c) == "Endurance", d.rationale


# ---- B3: channel lands ----------------------------------------------------------------------------------------------
def _channels(c):
    return c is not None and c.get("action") == "activate" and c.get("bridge_action") == "land"


def test_b3_otawara_is_not_channelled_as_the_only_land_with_two_lands_out():
    r = _row("channel-ca4a-58")                          # Sisay, own upkeep: two lands, Otawara the only land in hand
    c, d = _decide(r)
    assert not _channels(c), d.rationale


def test_b3_a_lone_land_in_hand_is_kept_before_the_land_drop_even_with_five_lands():
    r = _row("channel-a67a-229")                         # five lands out, own main phase, land drop to make
    c, d = _decide(r)
    assert not _channels(c), d.rationale


def test_b3_unchanged_channel_at_a_real_threat_is_still_allowed():
    r = _row("channel-7d53-246")                         # stops Kinnan's assembled Basalt Monolith line
    c, d = _decide(r)
    assert _channels(c), d.rationale
    assert "stop a win" in d.rationale


# ---- B4: Pact of Negation ----------------------------------------------------------------------------------------------
def test_b4_pact_of_negation_is_not_cast_when_the_upkeep_cost_cannot_be_paid():
    r = _row("pact-a67a-140")
    c, d = _decide(r)
    assert _label(c) != "Pact of Negation", d.rationale


def _with_untapped_blue_sources(r, n=5):
    for b in r["observation"]["board"]:
        if b.get("is_you"):
            for i in range(n):
                b["battlefield"].append({"name": "Island", "id": f"p9{i}", "tapped": False, "is_land": True,
                                         "rules": ["{T}: Add {U}."]})
            return r
    raise AssertionError("no me")


def test_b4_unchanged_pact_is_still_cast_when_the_upkeep_cost_can_be_paid():
    # doctored: the same row with five more untapped Islands, so {3}{U}{U} is payable next upkeep
    r = _with_untapped_blue_sources(_row("pact-a67a-140"))
    c, d = _decide(r)
    assert _label(c) != "Pact of Negation", d.rationale       # Underworld Breach is out with 19 cards in the graveyard: Oracle comes straight back
    r = _with_untapped_blue_sources(_row("pact-a67a-140"))
    for b in r["observation"]["board"]:
        b["battlefield"] = [p for p in b["battlefield"] if p["name"] != "Underworld Breach"]
    c, d = _decide(r)
    assert _label(c) == "Pact of Negation", d.rationale


def test_b4_unchanged_pact_protecting_our_own_win_is_still_cast():
    r = _row("pact-0db7-118")
    c, d = _decide(r)
    assert _label(c) == "Pact of Negation", d.rationale
    assert "protect our win" in d.rationale
