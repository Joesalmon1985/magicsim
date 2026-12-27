"""Kinnan loop executor and defence faults from round tr-r03 (build tp-b4), replayed from the recorded rows
(tests/fixtures/tr-r03-kinnan-exec.json):

- K1 g01-a31a (seat 3): a won Basalt + Finale position abandoned for 'no green' while Stonework Packbeast
  ('{2}: Add one mana of any color') turned the engine's colourless into green; the reference loop then pumped the
  pool to 32 for nothing.
- K2 g01-20b5 (Kinnan1): Basalt came in tapped from Transmute Artifact; the untap was auto-paid without Simic
  Signet's filter, failed, and the loop was abandoned.
- K3 g05-20cc (seat 3): Commandeer stole BlueFarm's Demonic Consultation and the forced name prompt exiled our
  library.
- K4 g05-74ad (Kinnan): Commandeer cast for its free cost under Lavinia, Azorius Renegade and countered.
"""

import pytest
import copy
import json
from pathlib import Path

from commander_lab.agents.csi import kinnan as kn
from commander_lab.deterministic import try_resolve

from tests.test_competitive import _replay
from tests.test_csi_pods import kinnan_agent

FIX = Path(__file__).parent / "fixtures" / "tr-r03-kinnan-exec.json"


def _rows():
    rows = json.loads(FIX.read_text(encoding="utf-8"))
    # tr-r07acc gate fix: Finale needs the lethal split to kill every opponent past untapped blockers; these tests'
    # subject is the payment and the cushion, so the opposing creatures of the K1 rows are tapped (no blockers)
    for key in ("k1-178", "k1-262"):
        for pl in rows[key]["observation"]["board"]:
            if not pl.get("is_you"):
                for c in pl["battlefield"]:
                    c["tapped"] = True
    return rows


def _decide(row, agent=None):
    req = _replay(row)
    req.player_name = row.get("player") or "Kinnan"
    agent = agent or kinnan_agent(seat=row["seat"])
    return agent.decide(req), agent


def _name_of(row, d):
    names = {c.get("id"): c.get("name") for c in row["legal"]["choices"]}
    return names.get(d.params.get("choice"))


def _me(row):
    return next(b for b in row["observation"]["board"] if b.get("is_you"))


def test_pool_filter_cost_reads_packbeast_and_signet():
    assert kn.pool_filter_cost(["{2}: Add one mana of any color."]) == 2
    assert kn.pool_filter_repeats(["{2}: Add one mana of any color."])
    assert kn.pool_filter_cost(["{1}, {T}: Add {G}{U}."]) == 1
    assert not kn.pool_filter_repeats(["{1}, {T}: Add {G}{U}."])
    assert kn.pool_filter_cost(["{T}: Add {C}{C}{C}.", "{3}: Untap {this}."]) == 0


@pytest.mark.fallback_loop
def test_k1_finale_win_with_packbeast_is_run_by_csi_not_abandoned():
    """Row 178: pool 4, Finale in hand, both green lands tapped, Stonework Packbeast untapped. CSI keeps the loop
    (goal X + Packbeast's two activations), instead of 'no green for Finale's {G}{G}'."""
    row = _rows()["k1-178"]
    d, agent = _decide(row)
    assert _name_of(row, d) == "Basalt Monolith"
    assert "Kinnan loop (kinnan_basalt)" in d.rationale, d.rationale
    assert "abandon" not in json.dumps(json.loads(d.plan) if isinstance(d.plan, str) else d.plan or {}).lower()


@pytest.mark.fallback_loop
def test_k1_finale_is_paid_through_packbeast_from_the_pool():
    """Row 262 with the pool at 36: Finale X=32 from the pool, then each {G} as Packbeast's activation followed by
    its {2} from the pool, in that order (the player's _tap_order must not move the pool words first)."""
    row = copy.deepcopy(_rows()["k1-262"])
    _me(row)["mana_pool"] = {"C": 36}
    agent = kinnan_agent(seat=row["seat"])
    agent.config.params["csi_cushion"] = 0          # the payment's order (the cushion's own tests follow)
    d, _ = _decide(row, agent)
    assert _name_of(row, d) == "Finale of Devastation", d.rationale
    pack = next(p["id"] for p in _me(row)["battlefield"] if p["name"] == "Stonework Packbeast")
    plan = d.params["mana_plan"].split(",")
    assert plan[:32] == ["COLORLESS"] * 32
    assert plan[32:] == [pack, "COLORLESS", "COLORLESS", pack, "COLORLESS", "COLORLESS"], plan[30:]


@pytest.mark.fallback_loop
def test_k1_cushion_loops_on_past_the_minimum_x_then_finale_at_large_x():
    """Joe's rule (19 Dec 2026, csi/cushion.py): with the engine running, the pool at 36 pays Finale's X=32, but the
    loop goes on until 250 colourless spare (after Packbeast's {2}{2} and Basalt's untap); then Finale is cast at
    X = min(500, the pool), here 300 - 4 - 3 = 293, and the decision record carries the cushion."""
    row = copy.deepcopy(_rows()["k1-262"])
    _me(row)["mana_pool"] = {"C": 36}
    d, _ = _decide(row)
    assert _name_of(row, d) == "Basalt Monolith", d.rationale
    assert "mana cushion" in d.rationale, d.rationale
    cush = json.loads(d.plan)["cushion"]
    assert cush["target"] == {"C": 250} and cush["stop"] == "building", cush
    row = copy.deepcopy(_rows()["k1-262"])
    _me(row)["mana_pool"] = {"C": 300}
    d, _ = _decide(row)
    assert _name_of(row, d) == "Finale of Devastation", d.rationale
    assert "X=293" in d.rationale, d.rationale
    plan = d.params["mana_plan"].split(",")
    assert plan[:293] == ["COLORLESS"] * 293
    cush = json.loads(d.plan)["cushion"]
    assert cush["stop"] == "cushion reached" and cush["finale_x"] == 293, cush


@pytest.mark.fallback_loop
def test_k1_cushion_stops_short_when_the_turn_has_no_interactions_left():
    """The cushion never makes the bridge's per-turn cap cut the turn off: with 60 interactions left the kill's own
    decisions (about 32 with the margin) leave no room for more Basalt cycles, so Finale is cast now at the X the
    pool pays, and the record says why the cushion stopped."""
    row = copy.deepcopy(_rows()["k1-262"])
    _me(row)["mana_pool"] = {"C": 50}
    agent = kinnan_agent(seat=row["seat"])
    agent.config.params["sisay_convert_budget"] = 60
    agent.config.params["kill_turn_budget"] = 60  # no verified-kill extra (csi/killbudget.py)
    d, _ = _decide(row, agent)
    assert _name_of(row, d) == "Finale of Devastation", d.rationale
    assert "X=43" in d.rationale, d.rationale
    assert json.loads(d.plan)["cushion"]["stop"].startswith("interaction budget"), d.plan


@pytest.mark.fallback_loop
def test_k1_abandoned_loop_stops_making_mana():
    """Kinnan and Badgermole Cub tapped: two hasty attackers for three opponents, so the loop is abandoned and, with
    mana floating, the monolith's activations are vetoed (the reference pumped the pool to 32 at rows 178-262)."""
    row = copy.deepcopy(_rows()["k1-178"])
    for p in _me(row)["battlefield"]:
        if p["name"] in ("Kinnan, Bonder Prodigy", "Badgermole Cub"):
            p["tapped"] = True
    d, agent = _decide(row)
    assert "attackers" in " ".join(agent.memory.__dict__["csi_kinnan"].get("log", []))
    # tapped, with mana floating that is gone otherwise: one untap leaves it ready for the next turn, and makes no mana (tr-r23 gf-fresh-05 row 82)
    assert _name_of(row, d) != "Basalt Monolith" or "the floating mana untaps" in d.rationale, d.rationale
    for p in _me(row)["battlefield"]:
        if p["name"] == "Basalt Monolith":
            p["tapped"] = False
    d, agent = _decide(row)
    assert "attackers" in " ".join(agent.memory.__dict__["csi_kinnan"].get("log", []))
    assert _name_of(row, d) != "Basalt Monolith", d.rationale          # and it is not tapped again


def test_k2_tapped_basalt_untap_is_paid_with_the_signet_filter():
    """Row 215: Basalt tapped from Transmute Artifact, pool empty; Simic Signet (with Kinnan: three mana) and
    Shifting Woodland paying its {1} untap it. The reference auto-pay skipped the Signet and failed."""
    row = _rows()["k2-215"]
    d, _ = _decide(row)
    assert _name_of(row, d) == "Basalt Monolith"
    ids = {p["name"]: p["id"] for p in _me(row)["battlefield"]}
    assert d.params["mana_plan"].split(",")[:2] == [ids["Simic Signet"], ids["Shifting Woodland"]]
    assert "Kinnan loop" in d.rationale


def test_k3_never_steal_an_opposing_consultation_without_our_oracle():
    row = _rows()["k3-148"]
    d, _ = _decide(row)
    assert _name_of(row, d) != "Commandeer", d.rationale


def test_k3_consultation_name_prompt_is_not_forced_and_names_a_library_card():
    """Row 153: one listed name ('Shapeshifter') and free text allowed. The forced layer leaves it to the pilot,
    which names a card still in our library."""
    row = _rows()["k3-153"]
    req = _replay(row)
    req.player_name = "Kinnan"
    assert try_resolve(req) is None
    d, agent = _decide(row)
    named = d.params.get("text")
    # the game's log (privileged events) revealed these still in Kinnan's library when the Consultation resolved
    in_library = {"Mox Amber", "Elvish Spirit Guide", "Imposter Mech", "Springleaf Drum", "Flusterstorm",
                  "Enduring Vitality", "Thrasios, Triton Hero", "Green Sun's Zenith", "Talisman of Curiosity",
                  "Fyndhorn Elves"}
    assert named in in_library, d.params


def test_k4_no_free_commandeer_under_lavinia():
    """Row 323: Commandeer's only way to be cast was exiling two blue cards; Lavinia counters a spell with no mana
    spent. At row 302 (the win defence) Commandeer was not offered: Lavinia limits us to mana value <= our six
    lands."""
    rows = _rows()
    row = rows["k4-323"]
    d, _ = _decide(row)
    assert _name_of(row, d) != "Commandeer", d.rationale
    assert "Commandeer" not in {c.get("name") for c in rows["k4-302"]["legal"]["choices"]}
