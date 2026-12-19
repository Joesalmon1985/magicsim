"""Protection first: a verified win with a castable one-turn shield (Silence, Veil of Summer) casts the shield first
when an opponent could respond and the mana pays both; mandatory when the attempt is all-in (Final Fortune's extra
turn). bf9e BlueFarm2 row 202 (tr-r07): Underworld Breach was cast with Silence in hand and Pact of Negation
countered it. Goldfish mode is unchanged."""
from __future__ import annotations

import copy
import json
from types import SimpleNamespace as NS

from commander_lab.agents.csi import strategy as strat
from tests.test_csi import ROOT, _pick, _row, csi_agent

FX = "protect-first-bf9e-r202.json"


def _decide(mutate=None, goldfish=False):
    r, req = _row(FX, "r202")
    if mutate is not None:
        mutate(req.observation)
    a = csi_agent()
    if goldfish:
        from commander_lab.agents.generalist.core import AgentConfig
        a.config = AgentConfig.load(ROOT / "configs/agents/csi-001-goldfish.toml")
        assert a.goldfish
    d = a.decide(req)
    return a, _pick(r, d), d.rationale


def _only_untapped(*names):
    def mut(obs):
        for p in obs["board"]:
            if p.get("is_you"):
                for c in p["battlefield"]:
                    c["tapped"] = c["name"] not in names
    return mut


def test_bf9e_row_202_casts_silence_before_underworld_breach():
    a, pick, why = _decide()
    assert pick == "Silence", why
    assert a.csi_stats["win_mode"] == {"protected": 1}
    assert "forced: all-in (extra turn)" in a.win_mode_note


def test_when_the_mana_cannot_pay_both_the_breach_goes_and_the_choice_is_recorded():
    a, pick, why = _decide(_only_untapped("Arcane Signet", "Chrome Mox", "Gemstone Caverns", "Plateau"))
    assert pick == "Underworld Breach", why
    assert a.csi_stats["protect_unaffordable"] == {"Silence": 1}
    assert "unaffordable" in a.win_mode_note and a.csi_stats["win_mode"] == {"speed": 1}


def test_goldfish_mode_is_unchanged():
    a, pick, why = _decide(goldfish=True)
    assert pick == "Underworld Breach", why
    assert "win_mode" not in a.csi_stats


def test_win_mode_forced_protected_and_responders():
    def opp(name, hand, mana):
        return NS(name=name, alive=True, hand_size=hand,
                  battlefield=[NS(name=f"L{i}", tapped=False, is_land=True, rules=["{T}: Add {U}."]) for i in range(mana)])
    v = NS(opponents=[opp("A", 0, 3), opp("B", 2, 1)], me=NS(name="Me", battlefield=[]))
    assert strat.responders(v) == ["B"]
    v.opponents = [opp("A", 0, 3), opp("B", 3, 0)]
    assert strat.responders(v) == []                     # cards but no mana and no shown counter
    assert strat.responders(v, {(2, "Force of Will", "B")}) == ["B"]
