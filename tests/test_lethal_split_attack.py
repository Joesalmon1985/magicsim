"""Kill-the-table attack allocation (commander_lab/agents/csi/combat.py).

Rows are real decisions from training round 1: Kinnan g03-ba10 (tr-r01-gf-seen-single) rows 398-399, after Finale of
Devastation X=23 gave six creatures +23/+23 and haste with three opponents at 20 / 8 / 23 life, where the pilot sent
all six at BlueFarm; and Sisay g03-4c45 (tr-r01-ia-fresh-single) rows 129-130 and 173-174, attacks with no lethal
split anywhere. Variants of the ba10 position (tapped blockers) are derived from the real rows and marked as such.
"""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/lethal-split-attack.json").read_text(encoding="utf-8"))
CONFIGS = ["csi-001", "csi-001-basic", "csi-001-goldfish", "csi-001-basic-goldfish"]
IDS = {"BlueFarm": "p1", "RogThras": "p3", "Sisay": "p4"}


def _agent(deck="kinnan", name="Kinnan", cfg="csi-001-basic"):
    a = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{cfg}.toml"))
    cmd, decklist = deck_lines(deck)
    a.on_game_start(SeatInfo(game_id="t", seat=0, name=name, commander=" + ".join(cmd), decklist=decklist))
    return a


def _req(row, name):
    req = _replay(row)
    req.player_name = name
    return req


def _tap_blockers(row, keep):
    """Derived variant: every opponent creature is tapped except ``keep[name]`` untapped ones (None keeps all)."""
    row = copy.deepcopy(row)
    for side in row["observation"]["board"]:
        if side.get("is_you") or side["name"] not in keep or keep[side["name"]] is None:
            continue
        left = keep[side["name"]]
        for c in side["battlefield"]:
            if c.get("power") is not None and not c.get("tapped"):
                if left > 0:
                    left -= 1
                else:
                    c["tapped"] = True
    return row


def _declare(a, atk_row, tgt_row, name="Kinnan"):
    """Run the declare-attackers prompts like the engine: the first listed attacker takes the next defender
    prompt. Returns ({defender: attackers}, rationale of the attacker prompt, answers)."""
    d = a.decide(_req(atk_row, name))
    if d.params.get("attackers") == "all":
        ids = [c["id"] for c in atk_row["legal"]["choices"] if c.get("choice_type") == "attacker"]
        t = a.decide(_req(tgt_row, name))
        return {t.params["choice"]: ids}, d.rationale, [t.params["choice"]]
    order = d.params["attackers"].split(",")
    by: dict[str, list[str]] = {}
    answers = []
    for att in order:
        t = a.decide(_req(tgt_row, name))
        answers.append(t.params["choice"])
        by.setdefault(t.params["choice"], []).append(att)
    return by, d.rationale, answers


@pytest.mark.parametrize("cfg", CONFIGS)
def test_i_every_opponent_dies_when_each_keeps_one_blocker(cfg):
    """(i) The ba10 shape (six 24-27 power hasty attackers, three opponents at 20/8/23). DERIVED from rows 398-399:
    each opponent keeps one untapped creature. Two attackers per opponent are lethal on all three through one chump
    block each; the pilot declares them individually and answers the defender prompts accordingly."""
    atk = _tap_blockers(ROWS["ba10-398"], {"BlueFarm": 1, "RogThras": 1, "Sisay": 1})
    by, why, _ = _declare(_agent(cfg=cfg), atk, ROWS["ba10-399"])
    assert {k: len(v) for k, v in by.items()} == {IDS["BlueFarm"]: 2, IDS["RogThras"]: 2, IDS["Sisay"]: 2}, (by, why)
    assert "lethal split: 2 at RogThras (8), 2 at BlueFarm (20), 2 at Sisay (23)" in why, why
    assert "kills every living opponent" in why


@pytest.mark.parametrize("cfg", CONFIGS)
def test_ii_real_ba10_position_kills_two_of_three(cfg):
    """(ii) The real ba10 rows 398-399: RogThras has five untapped creatures (it would need all six attackers), BlueFarm
    and Sisay two each (three attackers apiece). Under the stated blocker rule the most that can die is two; the
    pilot kills BlueFarm and Sisay, not one opponent with everything."""
    by, why, answers = _declare(_agent(cfg=cfg), ROWS["ba10-398"], ROWS["ba10-399"])
    assert {k: len(v) for k, v in by.items()} == {IDS["BlueFarm"]: 3, IDS["Sisay"]: 3}, (by, why)
    assert IDS["RogThras"] not in by
    assert "lethal split: 3 at BlueFarm (20), 3 at Sisay (23)" in why and "kills 2 of 3 (RogThras survives)" in why, why
    planeswalkers = {c["id"] for c in ROWS["ba10-399"]["legal"]["choices"] if c["target_type"] != "player"}
    assert not planeswalkers & set(answers)


def test_ii_the_recorded_decision_was_all_six_at_one():
    r = ROWS["ba10-398"]
    assert r["decision"] == {"attackers": "all"} and ROWS["ba10-399"]["decision"] == {"choice": "p1"}


def test_iii_no_lethal_split_is_the_unchanged_decision():
    """(iii) Sisay g03-4c45 rows 129-130 and 173-174: three opponents at 33-37 life and a handful of small attackers;
    no two opponents can die, so the answers are the recorded ones (the reference planner's)."""
    for atk, tgt in (("4c45-129", "4c45-130"), ("4c45-173", "4c45-174")):
        a = _agent("sisay", "Sisay")
        d = a.decide(_req(ROWS[atk], "Sisay"))
        assert d.params == ROWS[atk]["decision"], d.rationale
        assert "lethal split" not in d.rationale
        t = a.decide(_req(ROWS[tgt], "Sisay"))
        assert t.params == ROWS[tgt]["decision"], t.rationale


def test_iv_blockers_change_the_allocation():
    """(iv) The same six attackers: with every opponent creature tapped one attacker per opponent kills the table
    (the others are margin); with the real untapped creatures the plan needs three apiece and cannot reach RogThras."""
    open_row = _tap_blockers(ROWS["ba10-398"], {"BlueFarm": 0, "RogThras": 0, "Sisay": 0})
    by, why, _ = _declare(_agent(), open_row, ROWS["ba10-399"])
    assert set(by) == set(IDS.values()) and "kills every living opponent" in why, (by, why)
    real, why2, _ = _declare(_agent(), ROWS["ba10-398"], ROWS["ba10-399"])
    assert IDS["RogThras"] not in real and len(real) == 2, (real, why2)


def test_iv_evasion_and_menace_are_read_from_the_observation():
    from types import SimpleNamespace as S
    from commander_lab.agents.csi.combat import through

    def perm(power, toughness=1, kws=()):
        return S(power=power, toughness=toughness, has=lambda k, ks=set(kws): k in ks)
    ground = [perm(1), perm(1)]
    assert through([perm(5), perm(5)], ground) == 0                                  # both chump-blocked
    assert through([perm(5, kws=("flying",)), perm(5)], ground) == 5                 # the flyer is not blocked
    assert through([perm(5, kws=("menace",))], ground) == 0 and through([perm(5, kws=("menace",))], ground[:1]) == 5
    assert through([perm(5, kws=("trample",))], ground[:1]) == 4                     # 5 power over a 1-toughness chump
    assert through([perm(5, kws=("double strike",))], []) == 10
