"""M3 (docs/cedh/architecture/AUDIT.md): goldfish as a component selection, with goldfish.py as the last line.

Fixture tests/fixtures/goldfish-m3.json: seat decisions of round 9 (tr-r09, goldfish): Sisay's Colossal Skyturtle channel
(bounce of an opposing creature, g01-d9ae, g01-cfea, g01-9971) and BlueFarm's Mystic Remora upkeep (g01-d3c9)."""

import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig, Recommendation, choice_key
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_csi import _catalogue

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/goldfish-m3.json").read_text(encoding="utf-8"))
SKY = sorted(k for k in ROWS if "skyturtle" in k)
REMORA = sorted(k for k in ROWS if "remora" in k)
GOLD = {"bluefarm": "csi-001-goldfish", "sisay": "csi-001-basic-goldfish"}
OFF = ("disable_stack", "disable_removal", "disable_protection", "disable_threat", "disable_board_wipe")


def _agent(row, cfg_name, **params):
    cfg = AgentConfig.load(ROOT / "configs/agents" / f"{cfg_name}.toml")
    cfg.params.update(params)
    a = CsiPlayer(config=cfg, catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    cmd, decklist = deck_lines(row["deck"])
    a.on_game_start(SeatInfo(game_id="t", seat=0, name=row["name"], commander=" + ".join(cmd), decklist=decklist))
    return a


def _decide(key, cfg_name, **params):
    row = ROWS[key]
    a = _agent(row, cfg_name, **params)
    if "remora" in key:                              # opponents were seen casting noncreature spells since Remora came
        a.memory.__dict__["csi_opp_spells"] = {(1, "Brainstorm", "Kinnan"), (1, "Mind Stone", "RogThras")}
        a.memory.__dict__["csi_remora_since"] = 0
    req = _replay(row)
    req.player_name = row["name"]
    d = a.decide(req)
    names = {str(c["id"]): c["name"] for c in row["legal"]["choices"]} if row["legal"].get("choices") else {}
    return a, d, names.get(str(d.params.get("choice")))


def test_goldfish_configs_select_the_components():
    for name in set(GOLD.values()):
        p = AgentConfig.load(ROOT / "configs/agents" / f"{name}.toml").params
        assert all(p[k] == 1 for k in OFF), name
        assert p["scs_disable_interaction"] == 1 and p["scs_remora_goldfish"] == 1
        assert p["combo_risk_tolerance"] == 1.0 and p["scs_protection_required"] == 0
    for name in ("csi-001", "csi-001-basic"):
        p = AgentConfig.load(ROOT / "configs/agents" / f"{name}.toml").params
        assert not any(p[k] for k in OFF) and not p["scs_disable_interaction"], name
        assert p["combo_risk_tolerance"] == 0.6 and p["scs_protection_required"] == 1


def test_the_interaction_specialists_are_not_loaded_in_goldfish():
    from commander_lab.agents.competitive.player import CompetitivePlayer
    ids = lambda cfg: {s.id for s in CompetitivePlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{cfg}.toml")).specialists}  # noqa: E731
    gold, inter = ids("csi-001-goldfish"), ids("csi-001")
    for sid in ("stack", "removal", "protection", "threat", "board_wipe"):
        assert sid in inter and sid not in gold, sid
    assert {"win_planner", "assembly", "card_adviser", "loop", "reservation", "cedh_target"} <= gold   # the rest stays


@pytest.mark.parametrize("key", SKY)
def test_the_unguarded_pilot_channelled_skyturtle(key, monkeypatch):
    from commander_lab.agents.csi.interact import Interaction
    # without the interaction part's own rule that an instant answer waits for a target worth it (interact/aim.py)
    monkeypatch.setattr(Interaction, "small_target_vetoes", lambda *a: [])
    monkeypatch.setattr("commander_lab.agents.csi.ability_named.misread", lambda *a: [])       # nor the rule that a creature it cannot cast is not developed
    monkeypatch.setattr("commander_lab.agents.csi.waiting.guard", lambda *a: [])               # nor the wait for what our fetch land finds
    monkeypatch.setattr(Interaction, "not_yet", lambda *a: [])                                 # nor the wait for the turn of whose permanent it returns
    picked = _decide(key, "csi-001-basic", csi_goldfish=0, csi_sisay_dev=0)[2]
    assert picked == "Colossal Skyturtle"


@pytest.mark.parametrize("key", SKY)
def test_goldfish_does_not_channel_skyturtle_at_an_opposing_creature(key):
    a, d, picked = _decide(key, GOLD["sisay"])
    assert picked != "Colossal Skyturtle", d.rationale
    assert d.params.get("choice") == "no"


@pytest.mark.parametrize("key", SKY)
def test_the_channel_veto_works_without_the_component_selection(key):
    a, d, picked = _decide(key, GOLD["sisay"], **{k: 0 for k in OFF}, scs_disable_interaction=0)
    assert picked != "Colossal Skyturtle", d.rationale


def test_sisay_devs_graveyard_channel_is_kept():
    from commander_lab.agents.csi.goldfish import goldfish_channel_vetoes
    row = ROWS["sisay-skyturtle-d9ae"]
    a = _agent(row, GOLD["sisay"])
    cs = row["legal"]["choices"]
    sky = next(c for c in cs if c["name"] == "Colossal Skyturtle")
    key = {"choice": choice_key(sky)}
    ctx = _ctx(a, row)
    plain = [Recommendation(action=key, score=5.0, reason="develop", specialist="creature")]
    assert goldfish_channel_vetoes(a, ctx, plain, "priority")
    dev = plain + [a.csi.rec(dict(key), 40.0, "sisay dev: Colossal Skyturtle returns Mount Doom from the graveyard",
                             csi_level=5)]
    assert goldfish_channel_vetoes(a, ctx, dev, "priority") == []


def _ctx(a, row):
    from commander_lab.agents.csi.player import build_view, classify_request
    from commander_lab.agents.generalist.core import Context
    req = _replay(row)
    req.player_name = row["name"]
    view = build_view(req, a.catalogue)
    view.stack = list(reversed(view.stack or []))
    return Context(req=req, view=view, kind=classify_request(req), catalogue=a.catalogue, valuer=a.valuer,
                   profile=a.profile, config=a.config, memory=a.memory, seat_name=req.player_name)


def _choices(*names):
    return [{"action": "cast", "name": n, "id": f"p{i}", "index": i} for i, n in enumerate(names)]


def test_shields_are_vetoed_unless_a_line_step_supports_them():
    from commander_lab.agents.csi.goldfish import forbidden_choice, goldfish_vetoes
    a = _agent(ROWS["sisay-skyturtle-d9ae"], GOLD["sisay"])
    cs = _choices("Grand Abolisher", "Voice of Victory", "Sol Ring")
    assert [forbidden_choice(c) for c in cs] == [True, True, False]
    key = {"choice": choice_key(cs[0])}
    ordinary = [Recommendation(action=key, score=55.0, reason="win planner: cast Grand Abolisher before going off",
                               specialist="win_planner_untrusted")]
    out = goldfish_vetoes(cs, ordinary, a.csi, "priority")
    assert out and out[0].score < 0 and out[0].features["csi_level"] == 2
    line = [Recommendation(action=key, score=55.0, reason="line step", specialist="win_planner")]
    assert goldfish_vetoes(cs, line, a.csi, "priority") == []


@pytest.mark.parametrize("key", REMORA)
def test_remora_upkeep_is_paid_only_from_idle_mana_in_goldfish(key):
    row = ROWS[key]
    a, d, _ = _decide(key, GOLD["bluefarm"], scs_remora_goldfish=0)
    paid_before = d.params.get("choice")
    a, d, _ = _decide(key, GOLD["bluefarm"])
    assert paid_before == "yes", "the recorded decision (staple: draws are worth more than the mana)"
    assert d.params.get("choice") == "no", d.rationale


def test_the_audit_counts_what_gets_through():
    from commander_lab.agents.csi.arbiter import arbitrate_levels
    from commander_lab.agents.csi.goldfish import audit
    from commander_lab.decisions import LegalSpec
    row = ROWS["sisay-skyturtle-d9ae"]
    a = _agent(row, GOLD["sisay"])
    ctx = _ctx(a, row)
    sky = next(c for c in ctx.choices if c["name"] == "Colossal Skyturtle")
    key = {"choice": choice_key(sky)}
    recs = [Recommendation(action=key, score=5.0, reason="develop Colossal Skyturtle", specialist="creature"),
            Recommendation(action={"choice": "no"}, score=2.0, reason="hold the mana for a counterspell",
                           specialist="sequencing"),
            Recommendation(action={"choice": "no"}, score=1.0, reason="CARD: ready but win window risky (0.70); waiting",
                           specialist="win_planner"),
            Recommendation(action={"choice": "no"}, score=1.0, reason="counter it", specialist="stack")]
    v = arbitrate_levels(recs, {}, ctx.req.legal)
    kinds = {k for k, _d in audit(a, ctx, recs, v, None)}
    assert {"interaction_casts", "risky_waits", "interaction_recs"} <= kinds
    assert audit(a, ctx, recs, v, object()) == []                     # a plan step owns the decision
    clean = [Recommendation(action={"choice": "no"}, score=1.0, reason="pass", specialist="priority")]
    assert audit(a, ctx, clean, arbitrate_levels(clean, {}, ctx.req.legal), None) == []


def test_scs_interaction_categories_are_silent_when_switched_off():
    from commander_lab.agents.csi.goldfish import INTERACTION_CATEGORIES, make_staple_goldfish
    from commander_lab.agents.staple import build_registry
    reg = build_registry()
    sp = make_staple_goldfish()(reg)

    class S:
        def __init__(self, v): self.v = v
        def p(self, k, d=0.0): return self.v if k == "scs_disable_interaction" else d

    def off(state, name, hook, action):
        stats = {"errors": {}, "by_card": {}, "by_hook": {}}
        sp._call(state, name, hook, stats, {"action": action})
        return stats.get("interaction_off", 0) == 1

    for name in ("Silence", "Force of Will", "Swan Song", "Cyclonic Rift", "Farewell", "Opposition Agent",
                 "Grand Abolisher", "Chain of Vapor", "Deflecting Swat"):
        r = reg.registration(name)
        assert r is not None and r.category in INTERACTION_CATEGORIES, name
        for hook in ("cast", "activate", "target", "ask", "reserve", "mulligan", "modify"):
            assert off(S(1), name, hook, "cast"), (name, hook)
        assert not off(S(0), name, "cast", "cast")
    assert not off(S(1), "Sol Ring", "cast", "cast")
    assert not off(S(1), "Boseiju, Who Endures", "cast", "land")
    assert off(S(1), "Boseiju, Who Endures", "activate", "activate")


def test_the_goldfish_player_carries_the_goldfish_staple_specialist_and_the_others_do_not():
    from commander_lab.agents.staple.specialist import StapleCardSpecialist
    for cfg, goldfish in (("csi-001-goldfish", True), ("csi-001-basic-goldfish", True), ("csi-001", False),
                          ("csi-001-basic", False)):
        a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{cfg}.toml"), catalogue=_catalogue())
        staple = [s for s in a.specialists if isinstance(s, StapleCardSpecialist)]
        assert len(staple) == 1, cfg
        assert (type(staple[0]) is not StapleCardSpecialist) == goldfish, cfg


@pytest.mark.parametrize("when", ["another turn", "a stack"])
def test_a_channel_creature_that_cannot_be_cast_now_is_a_channel(when, monkeypatch):
    """However much mana we have: outside our own main phase, or over a stack, the offer is its channel."""
    from types import SimpleNamespace

    from commander_lab.agents.csi import goldfish
    row = ROWS["sisay-skyturtle-d9ae"]
    a = _agent(row, GOLD["sisay"])
    sky = next(c for c in row["legal"]["choices"] if c["name"] == "Colossal Skyturtle")
    from commander_lab.agents.csi import model
    monkeypatch.setattr(model, "pay", lambda *_a: {})          # payable
    monkeypatch.setattr(a, "_plan_state", lambda _c: None)
    view = SimpleNamespace(my_turn=when != "another turn", is_main_phase=True, stack=[1] if when == "a stack" else [])
    ctx = _ctx(a, row)
    monkeypatch.setattr(ctx, "view", view)
    out = goldfish.goldfish_channel_vetoes(a, ctx, [], "priority")
    assert any(r.score < -100 and r.action == {"choice": choice_key(sky)} for r in out), out
