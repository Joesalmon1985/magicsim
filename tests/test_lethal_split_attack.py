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
    """Run the declare-attackers prompts like the engine: the first listed attacker takes the next defender prompt
    and is tapped; 'All attack' sends every attacker still untapped at one defender. Returns
    ({defender id: [attackers]}, rationale of the first attacker prompt, number of attackers declared one by one,
    prompts answered)."""
    row = copy.deepcopy(atk_row)
    by: dict[str, list[str]] = {}
    singles = prompts = 0
    first = None
    for _ in range(2000):
        d = a.decide(_req(row, name))
        prompts += 1
        first = first or d.rationale
        remaining = [c["id"] for c in row["legal"]["choices"] if c.get("choice_type") == "attacker"]
        if d.params.get("attackers") == "all":
            t = a.decide(_req(tgt_row, name))
            prompts += 1
            by.setdefault(t.params["choice"], []).extend(remaining)
            break
        if not d.params.get("attackers"):
            break
        att = d.params["attackers"].split(",")[0]
        t = a.decide(_req(tgt_row, name))
        prompts += 1
        by.setdefault(t.params["choice"], []).append(att)
        singles += 1
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("id") != att]
    return by, first, singles, prompts


@pytest.mark.parametrize("cfg", CONFIGS)
def test_i_every_opponent_dies_when_each_keeps_one_blocker(cfg):
    """(i) The ba10 shape (six 24-27 power hasty attackers, three opponents at 20/8/23). DERIVED from rows 398-399:
    each opponent keeps one untapped creature. Two attackers per opponent are lethal on all three through one chump
    block each; the pilot declares them individually and answers the defender prompts accordingly."""
    atk = _tap_blockers(ROWS["ba10-398"], {"BlueFarm": 1, "RogThras": 1, "Sisay": 1})
    by, why, singles, _ = _declare(_agent(cfg=cfg), atk, ROWS["ba10-399"])
    assert {k: len(v) for k, v in by.items()} == {IDS["BlueFarm"]: 2, IDS["RogThras"]: 2, IDS["Sisay"]: 2}, (by, why)
    assert "lethal split: 2 at RogThras (8), 2 at BlueFarm (20), All attack at Sisay (23, needs 2)" in why, why
    assert "kills every living opponent" in why and singles == 4


@pytest.mark.parametrize("cfg", CONFIGS)
def test_ii_real_ba10_position_kills_two_of_three(cfg):
    """(ii) The real ba10 rows 398-399: RogThras has five untapped creatures (it would need all six attackers), BlueFarm
    and Sisay two each (three attackers apiece). Under the stated blocker rule the most that can die is two; the
    pilot kills BlueFarm and Sisay, not one opponent with everything."""
    by, why, singles, _ = _declare(_agent(cfg=cfg), ROWS["ba10-398"], ROWS["ba10-399"])
    assert {k: len(v) for k, v in by.items()} == {IDS["BlueFarm"]: 3, IDS["Sisay"]: 3}, (by, why)
    assert IDS["RogThras"] not in by and singles == 3
    assert "3 at BlueFarm (20), All attack at Sisay (23, needs 3)" in why and "kills 2 of 3 (RogThras survives)" in why, why
    planeswalkers = {c["id"] for c in ROWS["ba10-399"]["legal"]["choices"] if c["target_type"] != "player"}
    assert not planeswalkers & set(by)


def test_ii_the_recorded_decision_was_all_six_at_one():
    r = ROWS["ba10-398"]
    assert r["decision"] == {"attackers": "all"} and ROWS["ba10-399"]["decision"] == {"choice": "p1"}


def test_iii_no_lethal_split_is_the_unchanged_decision():
    """(iii) Sisay g03-4c45 rows 129-130 and 173-174: three opponents at 33-37 life and a handful of small attackers;
    no two opponents can die, so the answers are the recorded ones (the reference planner's)."""
    for atk, tgt in (("4c45-129", "4c45-130"), ("4c45-173", "4c45-174")):
        a = _agent("sisay", "Sisay")
        d = a.decide(_req(ROWS[atk], "Sisay"))
        if "engine guard" in d.rationale:
            # engine_guard (F-087): the reference attack minus a line piece (Marvin, 1/1) a blocker would kill
            assert ROWS[atk]["decision"] == {"attackers": "all"} and d.params["attackers"] not in ("", "all"), d.params
        else:
            assert d.params == ROWS[atk]["decision"], d.rationale
        assert "lethal split" not in d.rationale
        t = a.decide(_req(ROWS[tgt], "Sisay"))
        assert t.params == ROWS[tgt]["decision"], t.rationale


def test_iv_blockers_change_the_allocation():
    """(iv) The same six attackers: with every opponent creature tapped one attacker per opponent kills the table
    (the others are margin); with the real untapped creatures the plan needs three apiece and cannot reach RogThras."""
    open_row = _tap_blockers(ROWS["ba10-398"], {"BlueFarm": 0, "RogThras": 0, "Sisay": 0})
    by, why, singles, _ = _declare(_agent(), open_row, ROWS["ba10-399"])
    assert set(by) == set(IDS.values()) and "kills every living opponent" in why, (by, why)
    real, why2, _, _ = _declare(_agent(), ROWS["ba10-398"], ROWS["ba10-399"])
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


# ---- round-4 follow-up: few prompts, budget, 150-token board ------------------------------------------------------
BUD = json.loads((ROOT / "tests/fixtures/lethal-split-budget.json").read_text(encoding="utf-8"))
# recorded DECLARE_ATTACKERS prompts of the whole declaration (seat records): 81f0 554, 26f8 504, a34d 526
RECORDED = {"81f0": ("rogthras", "RogThras", "csi-001-basic-goldfish", 554),
            "26f8": ("rogthras", "RogThras1", "csi-001-basic", 504),
            "a34d": ("rogthras", "RogThras2", "csi-001-basic", 526)}


@pytest.mark.parametrize("key", sorted(RECORDED))
def test_round4_boards_declare_a_handful_of_attackers_not_hundreds(key):
    deck, name, cfg, before = RECORDED[key]
    by, why, singles, prompts = _declare(_agent(deck, name, cfg), BUD[key + "-atk"], BUD[key + "-tgt"], name)
    # tr-r08 (c227): a split that kills every living opponent is not capped by csi_split_budget (it wins the game;
    # a prompt now takes about 0.1 s, c227 rows 372-414); each opponent still gets the fewest lethal attackers
    whole = "kills every living opponent" in why
    assert (whole or singles <= 40) and prompts < before / 3, (key, singles, prompts, before, why)
    assert "All attack at" in why and "lethal split" in why, why
    print(key, "prompts before", before, "after", prompts, "individual", singles)


def test_150_tokens_kill_everyone_within_budget():
    """150 one-power hasty tokens against three opponents (10/12/14 life, 1/2/3 untapped creatures): needs
    11 + 14 + 17 attackers, and one more each to spare (F-392); the largest need goes to one All attack, 27 are declared one by one."""
    atk = copy.deepcopy(ROWS["ba10-398"])
    me = next(b for b in atk["observation"]["board"] if b.get("is_you"))
    me["battlefield"] = [c for c in me["battlefield"] if c.get("power") is None]
    atk["legal"]["choices"] = [c for c in atk["legal"]["choices"] if c.get("choice_type") != "attacker"]
    for i in range(150):
        me["battlefield"].append({"tapped": False, "name": "Squirrel Token", "id": f"t{i}", "power": "1", "toughness": "1",
                                  "summoning_sick": False, "token": True, "rules": ["Haste"]})
        atk["legal"]["choices"].insert(i, {"name": "Squirrel Token", "index": i, "choice_type": "attacker", "id": f"t{i}",
                                          "power": "1", "toughness": "1"})
    for side, life, n in zip([b for b in atk["observation"]["board"] if not b.get("is_you")], (12, 10, 14), (2, 1, 3)):
        side["life"] = life
        keep = n
        for c in side["battlefield"]:
            if c.get("power") is not None:
                c["tapped"] = keep <= 0
                keep -= 1
    by, why, singles, prompts = _declare(_agent(), atk, ROWS["ba10-399"])
    assert sum(len(v) for v in by.values()) == 150 and singles == 27, (singles, why)
    assert len(by) == 3 and "kills every living opponent" in why, (by, why)
    got = {k: len(v) for k, v in by.items()}
    assert got[IDS["BlueFarm"]] >= 13 and got[IDS["RogThras"]] >= 11 and got[IDS["Sisay"]] >= 17, got


def test_budget_falls_back_to_fewer_kills_and_says_why():
    """The budget bounds partial kills only (tr-r08 c227): in the real ba10 position RogThras keeps five blockers and
    two kills are the most; with a budget of 0 the plan falls back to one kill with a bare All attack."""
    a = _agent()
    a.config.params["csi_split_budget"] = 0
    by, why, singles, _ = _declare(a, ROWS["ba10-398"], ROWS["ba10-399"])
    assert singles == 0 and "budget" in why and "csi_split_budget 0" in why, (singles, why)
    assert len(by) == 1


def test_budget_never_cuts_a_kill_of_every_opponent():
    atk = _tap_blockers(ROWS["ba10-398"], {"BlueFarm": 1, "RogThras": 1, "Sisay": 1})
    a = _agent()
    a.config.params["csi_split_budget"] = 2          # three kills need 4 individual declarations
    by, why, singles, _ = _declare(a, atk, ROWS["ba10-399"])
    assert singles == 4 and "kills every living opponent" in why and "budget" not in why, (singles, why)
    assert len(by) == 3


def test_vigilance_attackers_are_never_swept_twice():
    atk = _tap_blockers(ROWS["ba10-398"], {"BlueFarm": 1, "RogThras": 1, "Sisay": 1})
    for side in atk["observation"]["board"]:
        if side.get("is_you"):
            for c in side["battlefield"]:
                if c.get("power") is not None:
                    c["rules"] = list(c.get("rules") or []) + ["Vigilance"]
    by, why, singles, _ = _declare(_agent(), atk, ROWS["ba10-399"])
    assert singles == 6 and "All attack at" not in why, (singles, why)
