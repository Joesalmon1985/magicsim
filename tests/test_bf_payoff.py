"""Ad Nauseam cast is worth what the plays before it are worth for it (tr-r15 ia-fresh-05 rows 148-160: a fetch, Borne Upon a Wind and Dark
Ritual were bought for an Ad Nauseam that wins three times in four, and the cast itself, read by a formula at 7%, was vetoed each time;
Brain Freeze then went at an opponent's library)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_dig
from commander_lab.agents.csi.model import LED, Act, apply, replace
from commander_lab.agents.csi.planner import Params, Valuer
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_tutors import ROOT, _replay, deck_lines
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-payoff.json").read_text(encoding="utf-8"))
NAUSEAM = Act("cast", "Ad Nauseam")


def interactive(rows):
    """The rows through the pilot that plays against opponents: the choice's name, the decision, the pilot."""
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, dl = deck_lines("bluefarm")
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="BlueFarm", commander=" + ".join(cmd), decklist=dl))
    for k, r in enumerate(rows):
        q = _replay(r)
        q.player_name, q.seq = "BlueFarm", k
        d = ag.decide(q)
    names = {str(c.get("id")): c.get("name") for c in rows[-1]["legal"].get("choices") or []}
    got = str(d.params.get("choice"))
    return names.get(got, got), d, ag


@pytest.fixture(scope="module")
def played():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        return {k: interactive(r) for k, r in ROWS.items()}


@pytest.mark.parametrize("key", list(ROWS))
def test_the_payoff_is_cast_and_nothing_more_is_bought(played, key):
    name, d, _ = played[key]
    assert name == "Ad Nauseam" and "protects the plan" not in d.rationale, d.rationale


def cast(s):
    V = Valuer(CAT, Params())
    nxt = apply(s, NAUSEAM, CAT)
    return V, V.value(nxt)


def test_the_cast_and_the_position_before_it_read_the_same_odds(played):
    s = played["ritual-paid"][2].csi_last.state
    V, by_formula = cast(s)
    now = V.win(s)
    assert now.won == "ad_nauseam" and now.acts[-1].card == "Ad Nauseam"
    dealt = V.dug_value(s, NAUSEAM, by_formula)
    assert dealt.win_now.risk == pytest.approx(now.risk, abs=0.05) and dealt.win_now.risk < 0.35
    assert by_formula.value < V.p.win_now * 0.1 < dealt.value


def test_what_wins_in_no_hand_keeps_its_old_worth(played, monkeypatch):
    s = played["ritual-paid"][2].csi_last.state
    V, val = cast(s)
    monkeypatch.setattr(bf_dig, "chance", lambda *a, **k: (0.0, ""))
    assert V.dug_value(s, NAUSEAM, val) is val


def test_with_the_diamond_in_hand_the_diamond_goes_first(played):
    s = played["ritual-paid"][2].csi_last.state
    s = replace(s, hand=(*s.hand, LED), library=s.library - {LED})
    V, val = cast(s)
    assert V.dug_value(s, NAUSEAM, val) is val


def test_a_long_shot_better_waited_for_is_not_pushed(played, monkeypatch):
    s = played["ritual-paid"][2].csi_last.state
    V, val = cast(s)
    monkeypatch.setattr(bf_dig, "chance", lambda *a, **k: (0.3, ""))
    monkeypatch.setattr(V, "_better_later", lambda s, w: True)
    assert V.dug_value(s, NAUSEAM, val) is val
    monkeypatch.setattr(V, "_better_later", lambda s, w: False)
    assert V.dug_value(s, NAUSEAM, val).win_now.risk == pytest.approx(0.7)


def test_no_allowance_left_to_deal_leaves_the_formula(played):
    s = played["ritual-paid"][2].csi_last.state
    V, val = cast(s)
    V.digs = 0
    assert V.dug_value(s, NAUSEAM, val) is val
