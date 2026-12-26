"""Active-goldfish mode (csi_goldfish = 1): no counters, removal, bounce, theft or hate against opponents.

Replay tests from real training round tr-r01 goldfish games (runs/tr-r01-gf-*): each fixture row is a seat's decision
where the old goldfish pilot cast an interaction card (a counter at an opponent's spell, a removal or bounce at an
opponent's permanent, a stax creature, a theft). With the guard off (csi_goldfish = 0 on the goldfish config) the pilot
still chooses it, as recorded; with csi_goldfish = 1 it does not. Fixture: tests/fixtures/goldfish-tr-r01.json."""

import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_csi import _catalogue

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/goldfish-tr-r01.json").read_text(encoding="utf-8"))
GOLDFISH = {"bluefarm": "csi-001-goldfish", "kinnan": "csi-001-goldfish",
            "sisay": "csi-001-basic-goldfish", "rogthras": "csi-001-basic-goldfish"}
INTERACTIVE = {"bluefarm": "csi-001", "kinnan": "csi-001", "sisay": "csi-001-basic", "rogthras": "csi-001-basic"}


# M3: the goldfish configs also switch the interaction components off; the guard tests below put them back (the
# interactive pilot's values) so that goldfish.py is tested alone, as the last line behind the component selection
INTERACTIVE_PARAMS = {"disable_stack": 0, "disable_removal": 0, "disable_protection": 0, "disable_threat": 0,
                      "disable_board_wipe": 0, "scs_disable_interaction": 0, "scs_remora_goldfish": 0,
                      "combo_risk_tolerance": 0.6, "scs_combo_risk_tolerance": 0.6, "scs_protection_required": 1}


def _agent(deck, name, cfg_name, goldfish=None, components=True):
    cfg = AgentConfig.load(ROOT / "configs/agents" / f"{cfg_name}.toml")
    if goldfish is not None:
        cfg.params["csi_goldfish"] = goldfish
    if not components or goldfish is not None:
        cfg.params.update(INTERACTIVE_PARAMS)
    # the rows probe the goldfish guard: Sisay's development planner (sisay_dev.py) is off, or it casts Sisay
    # first on sisay-abrupt-decay (she is affordable there), which says nothing about the guard
    cfg.params["csi_sisay_dev"] = 0
    # likewise RogThras's plan, which casts its free Rograkh before rogthras-collector-ouphe since 396ec8a: here it is silent, as
    # it was, while an answer can be cast
    cfg.params["rog_plan_with_answers"] = 0
    a = CsiPlayer(config=cfg, catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    cmd, decklist = deck_lines(deck)
    a.on_game_start(SeatInfo(game_id="t", seat=0, name=name, commander=" + ".join(cmd), decklist=decklist))
    return a


def _decide(row, cfg_name, goldfish=None, components=True):
    a = _agent(row["deck"], row["name"], cfg_name, goldfish, components)
    req = _replay(row)
    req.player_name = row["name"]
    d = a.decide(req)
    names = {str(c["id"]): c["name"] for c in row["legal"]["choices"]}
    return names.get(str(d.params.get("choice"))), d


# every kind and every deck: counters (Force of Will, Swan Song, Mental Misstep), removal and bounce (Snapback,
# Chain of Vapor, Pongify, Cyclonic Rift, Dismember, Abrupt Decay, Legolas's Quick Reflexes), stax (Opposition Agent,
# Collector Ouphe) and theft (Gilded Drake)
KEYS = sorted(ROWS)
# instant answers recorded at Rograkh, a mana creature, a Signet or a Kinnan far from a win on turns 1 and 2: interactive play keeps
# them now for what is close to a win
WAITS = {"bluefarm-chain-of-vapor", "bluefarm-snapback", "kinnan-pongify", "rogthras-cyclonic-rift", "sisay-dismember",
         # Collector Ouphe holds the opponents' artifacts, and every one of them is over three turns from a win
         "sisay-abrupt-decay",
         # it removes nothing: it protects the creature it targets
         "kinnan-legolas-s-quick-reflexes", "sisay-legolas-s-quick-reflexes",
         # counters recorded at a Mystic Remora on turn 1 and at Kinnan on turn 2: worth less by the clock than the answer (interact/counters.py)
         "bluefarm-force-of-will", "kinnan-swan-song", "rogthras-mental-misstep"}


def _without_the_waiting(monkeypatch):
    """Without the interaction part's own rules that an instant answer waits for a target worth it (interact/aim.py) and that the
    clock, not a fixed danger for each card, says which spell is worth a counter (interact/counters.py); and without the rule that our mana
    waits for our own permanent on the stack (waiting.py): Legolas's Quick Reflexes took turn 1's only mana over our Lotus Petal, for an
    opponent's creature, since we had none."""
    from commander_lab.agents.csi import waiting
    from commander_lab.agents.csi.interact import Interaction
    monkeypatch.setattr(waiting, "guard", lambda *a: [])
    monkeypatch.setattr(Interaction, "small_target_vetoes", lambda *a: [])
    monkeypatch.setattr(Interaction, "replaces", lambda *a: frozenset(), raising=False)
    monkeypatch.setattr(Interaction, "counter_by_clock", lambda *a: [])
    monkeypatch.setattr(Interaction, "not_yet", lambda self, ctx, recs: recs)           # bounce waits for its owner's turn (interact/moment.py)
    monkeypatch.setattr(Interaction, "no_slower", lambda *a: [])


def test_fixture_covers_all_four_decks_and_all_kinds():
    assert {r["deck"] for r in ROWS.values()} == {"bluefarm", "kinnan", "sisay", "rogthras"}
    cards = {r["card"] for r in ROWS.values()}
    assert {"Force of Will", "Swan Song", "Mental Misstep"} <= cards                       # counters
    assert {"Snapback", "Pongify", "Cyclonic Rift", "Dismember", "Abrupt Decay", "Chain of Vapor"} <= cards   # removal
    assert {"Opposition Agent", "Collector Ouphe", "Gilded Drake"} <= cards                # stax and theft
    assert len(ROWS) >= 8


@pytest.mark.parametrize("key", KEYS)
def test_the_unguarded_pilot_chose_the_interaction_card_as_recorded(key, monkeypatch):
    _without_the_waiting(monkeypatch)
    r = ROWS[key]
    picked, d = _decide(r, GOLDFISH[r["deck"]], goldfish=0)
    assert picked == r["card"], d.rationale


@pytest.mark.parametrize("components", [True, False], ids=["configured", "guard-alone"])
@pytest.mark.parametrize("key", KEYS)
def test_the_goldfish_pilot_does_not_choose_it(key, components):
    r = ROWS[key]
    picked, d = _decide(r, GOLDFISH[r["deck"]], components=components)
    assert picked != r["card"], d.rationale


@pytest.mark.parametrize("key", KEYS)
def test_the_interactive_pilot_still_chooses_it(key, monkeypatch):
    r = ROWS[key]
    if key in WAITS:
        assert _decide(r, INTERACTIVE[r["deck"]])[0] != r["card"]
        _without_the_waiting(monkeypatch)
    picked, d = _decide(r, INTERACTIVE[r["deck"]])
    assert picked == r["card"], d.rationale


def test_the_interactive_configs_are_not_in_goldfish_mode():
    for name in set(INTERACTIVE.values()):
        assert not CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{name}.toml")).goldfish
    for name in set(GOLDFISH.values()):
        assert CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{name}.toml")).goldfish


def test_the_classification_is_built_from_existing_role_data():
    from commander_lab.agents.csi.goldfish import interaction_cards
    cards = interaction_cards()
    deck_cards = set()
    for deck in GOLDFISH:
        for line in (ROOT / f"decks/benchmark/cedh-pod-v1/{deck}.txt").read_text(encoding="utf-8").splitlines():
            deck_cards.add(line.strip().split(" ", 1)[-1])
    for name in ("Swan Song", "Force of Will", "Pact of Negation", "Deflecting Swat", "Chain of Vapor", "Cyclonic Rift",
                 "Into the Flood Maw", "Snapback", "Pongify", "Dismember", "Abrupt Decay", "Otawara, Soaring City",
                 "Boseiju, Who Endures", "Collector Ouphe", "Opposition Agent", "Gilded Drake",
                 "Legolas's Quick Reflexes", "Deafening Silence", "Mindbreak Trap"):
        assert name in cards, name
    # the combination and mana cards are never touched
    for name in ("Thassa's Oracle", "Demonic Consultation", "Basalt Monolith", "Thrasios, Triton Hero", "Sol Ring",
                 "Underworld Breach", "Brain Freeze", "Lion's Eye Diamond", "Kinnan, Bonder Prodigy"):
        assert name not in cards, name
    assert deck_cards  # the decklists were read


def _snapback_recs():
    from commander_lab.agents.csi.goldfish import goldfish_vetoes
    from commander_lab.agents.generalist.core import Recommendation, choice_key
    r = ROWS["bluefarm-snapback"]
    cs = r["legal"]["choices"]
    sb = next(c for c in cs if c["name"] == "Snapback" and c["action"] == "cast")
    agent = _agent("bluefarm", "BlueFarm", GOLDFISH["bluefarm"], components=False)
    key = {"choice": choice_key(sb)}
    return goldfish_vetoes, Recommendation, agent, cs, key


def test_a_line_step_that_uses_snapback_on_our_own_permanent_is_not_vetoed():
    # a verified loop (the competitive loop executor, level 3) or a CSI line step (level 1) supports the same action
    # (Snapback or Chain of Vapor on our own permanent, Legolas's Quick Reflexes untapping our own creature)
    from commander_lab.agents.csi.arbiter import arbitrate_levels
    from commander_lab.decisions import LegalSpec
    vetoes, Recommendation, agent, cs, key = _snapback_recs()
    ordinary = Recommendation(action=key, score=5.0, reason="removal Snapback on an opponent", specialist="removal")
    npass = Recommendation(action={"choice": "no"}, score=1.0, reason="pass", specialist="sequencing")
    for line in (Recommendation(action=key, score=60.0, reason="loop step: bounce our own permanent", specialist="loop"),
                 agent.csi.rec(dict(key), 1000.0, "Kinnan loop: untap our creature", csi_level=1)):
        recs = [ordinary, npass, line]
        assert vetoes(cs, recs, agent.csi, "priority") == []
        legal = LegalSpec(**{k: v for k, v in ROWS["bluefarm-snapback"]["legal"].items() if k in LegalSpec.__dataclass_fields__})
        assert arbitrate_levels(recs, {}, legal).action == key
    # without a line behind it the same action is vetoed, and a stack-specialist 'execution' score is no line
    for support in ([], [Recommendation(action=key, score=60.0, reason="counter", specialist="stack")]):
        recs = [ordinary, npass] + support
        extra = vetoes(cs, recs, agent.csi, "priority")
        assert extra and extra[0].score < 0 and extra[0].features["csi_level"] == 2
        legal = LegalSpec(**{k: v for k, v in ROWS["bluefarm-snapback"]["legal"].items() if k in LegalSpec.__dataclass_fields__})
        assert arbitrate_levels(recs + extra, {}, legal).action == {"choice": "no"}


def test_target_prompts_and_interactive_mode_are_untouched():
    vetoes, Recommendation, agent, cs, key = _snapback_recs()
    ordinary = Recommendation(action=key, score=5.0, reason="x", specialist="removal")
    assert vetoes(cs, [ordinary], agent.csi, "target") == []          # an already cast effect's prompts: no veto
    assert vetoes(cs, [ordinary], agent.csi, "ask") == []
    assert vetoes([c for c in cs if c["name"] != "Snapback"], [ordinary], agent.csi, "priority") == []


def test_lands_that_channel_are_only_vetoed_for_the_channel_ability():
    from commander_lab.agents.csi.goldfish import forbidden_choice
    assert forbidden_choice({"action": "activate", "name": "Boseiju, Who Endures"})
    assert forbidden_choice({"action": "activate", "name": "Otawara, Soaring City"})
    assert not forbidden_choice({"action": "play", "name": "Otawara, Soaring City"})
    assert not forbidden_choice({"action": "cast", "name": "Thassa's Oracle"})
