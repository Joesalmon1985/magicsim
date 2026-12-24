"""Blue Farm review items from training round tr-r05 (build tp-b6), replayed from the seats' own decision records
(tests/fixtures/tr-r05-bluefarm.json; each row carries its source game, seat and row number in '_source').

B1 3222 BlueFarm2 row 648: a Gifts pile line was counted as two steps (its continuation ignored) and outranked the
   three-step Oracle + Tainted Pact win in hand.
B2 5b74 BlueFarm1 row 101: Beseech the Mirror's bargain sacrificed the third artifact, switching Mox Opal off; the
   payment had used Fellwar Stone (Consultation's {B}) instead of Opal. Row 149: Sevinne's Reclamation's target was
   picked by the generic rule (Opposition Agent) instead of the planned Underworld Breach.
B3 55a1 BlueFarm2 rows 154/165: our own Grinding Station untap trigger above the loop step read as 'not all ours',
   and the staple cracked Lion's Eye Diamond mid-loop.
B4 1f51 BlueFarm rows 105/140: Enlightened Tutor cast with Cavern of Souls' creature-only mana, rolled back by the
   engine, retried; ea30 BlueFarm1 row 196: Force of Negation with no blue card to pitch.
B5 075f BlueFarm rows 120-128: Vampiric Tutor cast for the Oracle already tutored by Imperial Seal (Rhystic Study's
   trigger above the Seal hid it), then the Seal's search read the Oracle as refused and took Beseech the Mirror.
B6 0d8e BlueFarm rows 16/52/82, f680 row 418: rituals cast with nothing to spend the mana on (Gemstone Caverns'
   luck counter read as {C}; Underworld Breach with no Oracle, goldfish-vetoed interaction and other rituals counted
   as spells the mana 'enables').
B7 116d/bf73/e592/075f: Ad Nauseam cast as a dig with no win this turn; 3950 row 303: Necropotence's cleanup
   discarded Silence, Swan Song and An Offer You Can't Refuse with Thassa's Oracle in hand on eight lands."""

import json
from pathlib import Path

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_csi import _catalogue

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/tr-r05-bluefarm.json").read_text(encoding="utf-8"))
GOLDFISH = {"5b74", "55a1", "0d8e", "f680"}


def _agent(key):
    row = ROWS[key]
    cfg = "csi-001-goldfish" if key.split("-")[0] in GOLDFISH else "csi-001"
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{cfg}.toml"), catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    cmd, decklist = deck_lines("bluefarm")
    a.on_game_start(SeatInfo(game_id="t", seat=row["_seat"], name=row["_name"], commander=" + ".join(cmd),
                             decklist=decklist))
    return a


def _decide(a, key):
    row = ROWS[key]
    req = _replay(row)
    req.player_name = row["_name"]
    d = a.decide(req)
    names = {str(c["id"]): c["name"] for c in row["legal"].get("choices") or []}
    return names.get(str(d.params.get("choice")), d.params.get("choice")), d


def _recorded(key):
    row = ROWS[key]
    names = {str(c["id"]): c["name"] for c in row["legal"].get("choices") or []}
    return names.get(str(row["decision"].get("choice")), row["decision"].get("choice"))


def _one(key):
    return _decide(_agent(key), key)


def test_b1_oracle_pact_beats_a_longer_pile_line():
    pick, d = _one("3222-648")
    assert "oracle_pact" in d.rationale and "pile" not in d.rationale.split(";")[0], d.rationale


def test_b2_beseech_payment_keeps_consultations_black_source():
    assert _recorded("5b74-101") == "Beseech the Mirror"
    pick, d = _one("5b74-101")
    assert pick == "Beseech the Mirror"
    plan = d.params.get("mana_plan", "").split(",")
    assert "p17" in plan and "p16" not in plan, d.params     # p17 Mox Opal pays; p16 Fellwar Stone is kept


def test_b2_reclamation_returns_the_planned_breach():
    # rows 141-148 replayed first: the Reclamation is cast and its target chosen inside the win's execution
    assert _recorded("5b74-149") == "Opposition Agent"
    a = _agent("5b74-149")
    for i in (141, 142, 144, 146, 148):
        _decide(a, f"5b74-{i}")
    pick, d = _decide(a, "5b74-149")
    assert pick == "Underworld Breach", d.rationale


def test_b3_station_loop_lets_its_step_resolve_under_our_own_trigger():
    # rows 146-153 replayed first: the loop is started and running when the trigger lands above its step
    a = _agent("55a1-154")
    for i in (146, 149, 150, 152, 153):
        _decide(a, f"55a1-{i}")
    for key in ("55a1-154", "55a1-165"):
        assert _recorded(key) == "Lion's Eye Diamond"
        pick, d = _decide(a, key)
        assert d.params.get("choice") == "no", (key, pick, d.rationale)


def test_b4_cavern_mana_and_unpitchable_force_are_not_cast():
    for key in ("1f51-105", "ea30-196"):
        assert _recorded(key) in ("Enlightened Tutor", "Force of Negation")
        pick, d = _one(key)
        assert d.params.get("choice") == "no", (key, pick, d.rationale)


def test_b4_rollback_guard_vetoes_a_retry_on_the_same_mana():
    # row 140 casts Enlightened Tutor (Cavern of Souls not needed); the same prompt again, with the card back in hand
    # and the same untapped mana, is the engine having undone the cast: tried once more with another payment (null-cast
    # diagnosis, 21 Dec 2026), then vetoed
    assert _recorded("1f51-140") == "Enlightened Tutor"
    a = _agent("1f51-140")
    pick, first = _decide(a, "1f51-140")
    assert pick == "Enlightened Tutor"
    pick, second = _decide(a, "1f51-140")
    if pick == "Enlightened Tutor":
        assert second.params.get("mana_plan") != first.params.get("mana_plan")
        pick, second = _decide(a, "1f51-140")
    assert pick != "Enlightened Tutor", second.rationale


def test_b5_second_tutor_waits_for_the_first_and_the_search_keeps_its_target():
    a = _agent("075f-120")
    pick, _ = _decide(a, "075f-120")
    assert pick == "Imperial Seal"
    pick, d = _decide(a, "075f-121")
    assert _recorded("075f-121") == "Vampiric Tutor" and pick != "Vampiric Tutor", d.rationale
    a = _agent("075f-125")
    _decide(a, "075f-125")
    pick, d = _decide(a, "075f-128")
    assert _recorded("075f-128") == "Beseech the Mirror" and pick == "Thassa's Oracle", d.rationale


def test_b6_rituals_with_nothing_to_spend_on_are_held():
    for key in ("0d8e-16", "0d8e-52", "0d8e-82", "f680-418"):
        rec = _recorded(key)
        assert rec in ("Rite of Flame", "Dark Ritual", "Cabal Ritual")
        pick, d = _one(key)
        assert pick != rec, (key, d.rationale)


def test_b6_gemstone_caverns_with_luck_counter_makes_any_colour():
    a = _agent("0d8e-16")
    _decide(a, "0d8e-16")
    src = next(x for x in a.csi_last.state.sources if x.name == "Gemstone Caverns")
    assert set(src.colours) == set("WUBRG")


def test_b7_speculative_ad_nauseam_is_not_cast():
    for key in ("116d-182", "bf73-198", "e592-89"):
        assert _recorded(key) == "Ad Nauseam"
        pick, d = _one(key)
        assert pick != "Ad Nauseam", (key, d.rationale)


def test_b7_an_ad_nauseam_that_finds_the_one_missing_card_is_cast():
    """075f row 85 was judged a mistake by its formula (0.51, the cards lost to cleanup). Turn 4, 36 life, five mana, Demonic Consultation
    in hand, and nothing else wins next turn (0.00): only Thassa's Oracle or a tutor for it is missing. Dealt out over 132 other
    orders of the library, down to 10 life, the seven cards kept win next turn in 69%, nearly always with a counterspell or a silence
    beside them; the opponents' creatures there deal five damage at most. So it is cast; the other three rows still are not."""
    assert _recorded("075f-85") == "Ad Nauseam"
    pick, d = _one("075f-85")
    assert pick == "Ad Nauseam", d.rationale


def test_b7_cleanup_keeps_cheap_protection_with_the_oracle():
    assert _recorded("3950-303") == "An Offer You Can't Refuse"
    pick, d = _one("3950-303")
    assert pick not in ("An Offer You Can't Refuse", "Silence", "Swan Song"), d.rationale
