"""Kinnan faults from training round tr-r05 (build tp-b6), replayed from the recorded rows
(tests/fixtures/tr-r05-kinnan.json; game dirs under runs/tr-r05-*/):

- K5 ia g03-bf73 seat1 row 142, gf g06-4db9 seat2 row 169: Tezzeret the Seeker on the battlefield, Basalt Monolith
  in the library, Kinnan out: the -X was offered and never activated.
- K6 gf g06-4db9 seat2 row 163: Emiel's trigger targeting Sisay's own token dropped the plan as 'opponent
  interaction'; row 241: Reshape's search took Arcane Signet with Basalt Monolith missing.
- K7 gf g04-892b seat0 row 163: Basalt tapped, Finale in hand, three lands: the untap spent Finale's green.
- K8 ia g01-d9f0 seat3 row 139: Kinnan + Basalt + Packbeast, no outlet, Kinnan's dig offered every turn and never
  used (Hullbreaker Horror, Prophet draws instead).
- K9 gf g06-7d1f seat0 row 64: Kinnan cast with Ancient Tomb, Fellwar Stone and Stonework Packbeast (three mana
  for {2}{G}{U}, the filter counted as a free source): the cast rolled back.
- K10 ia g01-7a81 seat3 rows 310, 314: Finale with five attackers into eight untapped blockers, Spellskite in hand;
  Finale's creature Badgermole Cub.
- K11 ia g06-075f seat0 row 611: under Deafening Silence Fellwar Stone was cast mid-loop with Finale in hand.
"""

import pytest
import copy
import json
from pathlib import Path

from commander_lab.agents.csi import kinnan as kn
from commander_lab.agents.csi.turnplan import _harmless_trigger

from tests.test_competitive import _replay
from tests.test_csi_pods import kinnan_agent

FIX = Path(__file__).parent / "fixtures" / "tr-r05-kinnan.json"
ROWS = json.loads(FIX.read_text(encoding="utf-8"))


def _decide(row, agent=None):
    req = _replay(row)
    req.player_name = row.get("player") or "Kinnan"
    agent = agent or kinnan_agent(seat=row["seat"])
    return agent.decide(req), agent


def _name_of(row, d):
    names = {c.get("id"): c.get("name") for c in row["legal"]["choices"]}
    return names.get(d.params.get("choice"))


def _details(d):
    return json.loads(d.plan) if isinstance(d.plan, str) else (d.plan or {})


@pytest.mark.fallback_loop
def test_k5_tezzeret_minus_x_for_basalt_bf73():
    row = ROWS["k5_bf73_142"]
    d, agent = _decide(row)
    assert _name_of(row, d) == "Tezzeret the Seeker"
    kd = _details(d)["kinnan_dev"]
    assert kd["next"] == "activate Tezzeret the Seeker -X=3 -> Basalt Monolith"
    # the activation's prompts, as the engine asks them: the loyalty ability, X, the search
    ab = copy.deepcopy(row)
    ab.update(decision_type="GAME_CHOOSE_ABILITY", message="Choose ability to activate")
    ab["legal"] = {"response_type": "select", "choices": [
        {"index": 0, "description": "+1: Untap up to two target artifacts."},
        {"index": 1, "description": "-X: Search your library for an artifact card with mana value X or less and "
                                    "put it onto the battlefield. Then shuffle."},
        {"index": 2, "description": "-5: Artifacts you control become artifact creatures with base power and "
                                    "toughness 5/5 until end of turn."}]}
    d2, _ = _decide(ab, agent)
    assert d2.params == {"choice": "1"}
    amt = copy.deepcopy(row)
    amt.update(decision_type="GAME_GET_AMOUNT", message="Announce the value for X (source: Tezzeret the Seeker)")
    amt["legal"] = {"response_type": "amount", "min": 0, "max": 4}
    d3, _ = _decide(amt, agent)
    assert d3.params.get("amount") == 3


def test_k5_tezzeret_minus_x_for_basalt_4db9():
    row = ROWS["k5_4db9_169"]
    d, _ = _decide(row)
    assert _name_of(row, d) == "Tezzeret the Seeker"
    assert "Tezzeret" in d.rationale


def test_k6_trigger_on_its_owners_permanent_is_harmless():
    row = ROWS["k6_4db9_163"]
    emiel, cabbage = row["observation"]["stack"][:2]
    opp = frozenset({"Emiel the Blessed", "The Cabbage Merchant"})
    players = frozenset({"BlueFarm", "RogThras", "Sisay", "Kinnan"})
    assert _harmless_trigger(emiel, opp, players)
    assert _harmless_trigger(cabbage, opp, players)
    # a target on our permanent still interferes
    ours = dict(emiel, targets=[{"name": "Kinnan, Bonder Prodigy (Kinnan's)"}])
    assert not _harmless_trigger(ours, opp, players)


def test_k6_reshape_finds_the_missing_monolith():
    row = ROWS["k6_4db9_241"]
    d, _ = _decide(row)
    assert _name_of(row, d) == "Basalt Monolith"


def test_k7_finale_green_is_not_spent_on_the_untap():
    row = ROWS["k7_892b_163"]
    d, _ = _decide(row)
    assert _name_of(row, d) != "Basalt Monolith"


def test_k7_check_win_counts_the_untap_against_finale_green():
    from commander_lab.agents.csi.model import AState, Src
    s = AState(hand=(kn.FINALE,), sources=(Src("Breeding Pool", "GU", land=True), Src("Island", "U", land=True),
                                           Src("Shifting Woodland", "G", land=True)),
               battlefield=frozenset({kn.KINNAN, kn.BASALT, "Breeding Pool", "Island", "Shifting Woodland"}),
               creatures=1, deck="kinnan")
    assert not kn.check_win(s, None).won        # the untap ({3}) takes all three lands: no {G}{G} after it


@pytest.mark.fallback_loop
def test_k8_kinnan_digs_for_the_outlet():
    row = ROWS["k8_d9f0_139"]
    d, agent = _decide(row)
    # a land drop is open: the land first (not Hullbreaker Horror, as recorded), then the dig
    assert row["legal"]["choices"][[c.get("action") for c in row["legal"]["choices"]].index("land")]
    assert d.params["choice"] in {c["id"] for c in row["legal"]["choices"] if c.get("action") == "land"}
    after = copy.deepcopy(row)
    after["legal"]["choices"] = [c for c in after["legal"]["choices"] if c.get("action") != "land"]
    d, _ = _decide(after, agent)
    assert _name_of(after, d) == "Kinnan, Bonder Prodigy"
    kd = _details(d)["kinnan_dev"]
    assert kd["missing"] == ["outlet"] and kd["next"] == "activate Kinnan's dig"
    assert set(kd) >= {"line", "missing", "next", "turns_to_engine"}


def test_k9_packbeast_is_no_free_source():
    row = ROWS["k9_7d1f_64"]
    d, _ = _decide(row)
    assert _name_of(row, d) != "Kinnan, Bonder Prodigy"
    assert not kn.model_source(["{2}: Add one mana of any color."])
    assert kn.model_source(["{T}: Add {C}{C}."])


@pytest.mark.fallback_loop
def test_k10_bodies_before_finale():
    row = ROWS["k10_7a81_310"]
    a = kinnan_agent(seat=row["seat"])
    a.config.params["kinnan_draw_deck"] = 0     # the pre-rule order (with the rule Thrasios digs the library first)
    d, _ = _decide(row, a)
    assert _name_of(row, d) == "Spellskite"


def test_k10_finale_takes_an_evasive_creature():
    row = ROWS["k10_7a81_314"]
    d, agent = _decide(row)
    pick = _name_of(row, d)
    rules = " ".join(agent.catalogue.get(pick)["rules"]).lower()
    assert "flying" in rules and pick != "Badgermole Cub"


def test_k11_deafening_silence_keeps_the_spell_for_finale():
    row = ROWS["k11_075f_611"]
    d, _ = _decide(row)
    assert _name_of(row, d) != "Fellwar Stone"
