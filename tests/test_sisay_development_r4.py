"""Training round 4 (tr-r04, build tp-b5) review of the Sisay development planner and the loop executor: replay
tests from the recorded rows (tests/fixtures/sisay-development-r4.json, each row's ``_source`` names its game,
seat file and 1-based row). Items S1-S8 of the round's Sisay review; see docs/cedh/training/SISAY-DEVELOPMENT.md."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from tests.test_competitive import _replay
from tests.test_sisay_development import SISAY, _agent, _decide, _is_search, _picked

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/sisay-development-r4.json").read_text(encoding="utf-8"))

@pytest.fixture
def old_plan(monkeypatch):
    """The search planner alone, which still answers where the exact-board plan (sis_ahead, round 11) has nothing sooner."""
    from commander_lab.agents.csi import sis_ahead
    monkeypatch.setattr(sis_ahead, "recommend", lambda *_a: ([], None))


def _row(key):
    return copy.deepcopy(ROWS[key])


def _recorded(row):
    return _picked(row, type("D", (), {"params": row["decision"]})())


def _capture(row):
    """Decide ``row`` and capture every sisay_convert simulation (model, plan) made on the way."""
    from commander_lab.agents.csi import sisay_convert as sc
    seen = []
    real = sc.simulate

    def spy(m, *a, **k):
        p = real(m, *a, **k)
        seen.append((m, p))
        return p
    sc.simulate = spy
    try:
        d, plan = _decide(row)
    finally:
        sc.simulate = real
    return d, plan, seen


# ---- S1: the activation's plan and the prompt's choice are one computation ---------------------------------------

@pytest.mark.parametrize("act,prompt", [("8cca-98", "8cca-102"), ("9b12-210", "9b12-218")])
def test_prompt_picks_the_fetch_the_activation_planned(act, prompt, old_plan):
    """ia g01-8cca Sisay1 rows 98/102 and gf g01-9b12 Sisay2 rows 210/218: the activation planned Gaea's Cradle and
    the prompt picked Ragavan / Lotho. Cause: the prompt replaced the library by the prompt's own list (mana value
    below the power), so Derevi and Emiel were missing from every candidate's later fetches and no candidate reached
    the loop board. Now the prompt keeps the assumed library and takes the power from its own text."""
    p_row = _row(prompt)
    assert _recorded(p_row)["name"] != "Gaea's Cradle"
    _, aplan = _decide(_row(act))
    d, pplan = _decide(p_row)
    assert aplan["next"] == "fetch Gaea's Cradle", aplan
    assert _picked(p_row, d)["name"] == "Gaea's Cradle", d.rationale
    assert pplan["goal"] and pplan["steps"] == aplan["steps"], (aplan, pplan)
    assert pplan["power_now"] == int(p_row["message"].rsplit(" ", 1)[1])     # the engine's prompt: 2 and 3


# ---- S2: the land drop first, then the plan's step -----------------------------------------------------------------

@pytest.mark.parametrize("key", ["ae5f-68", "b167-67", "7f9b-92", "9b12-94"])
def test_land_drop_comes_before_other_spells(key):
    """gf ae5f row 68 (Demonic Tutor), b167 row 67 (Colossal Skyturtle), 7f9b row 92 (Gleaming Splendor with Sisay
    castable), c4e2 row 52 (Kinnan), 9b12 row 94 (Loki's Scepter): a spell went before the land and the planner was
    silent. Now the land is played first, chosen for the plan, and the plan's next step is casting Sisay."""
    row = _row(key)
    assert _recorded(row).get("action") == "cast"
    d, plan = _decide(row)
    assert _picked(row, d).get("action") == "land" and "land drop first" in d.rationale, d.rationale
    assert plan["next"] == f"cast {SISAY}", plan


def test_land_drop_comes_first_in_the_old_plan(old_plan):
    """c4e2 row 52, the search planner alone. The exact-board plan has a line a turn sooner that gives the only land to Mox
    Diamond (test_sis_mana_makers: two turns, three with the land played first)."""
    test_land_drop_comes_before_other_spells("c4e2-52")


def test_fetch_land_is_cracked_when_the_plans_cast_needs_it():
    """gf g06-d160 row 54: the plan's 'cast Sisay' counted Misty Rainforest's land, Sisay was not offered until it
    was cracked, and Spider-Woman was cast instead."""
    row = _row("d160-54")
    d, plan = _decide(row)
    c = _picked(row, d)
    assert c["name"] == "Misty Rainforest" and c["action"] == "activate", d.rationale
    assert plan["next"] == f"cast {SISAY}" and plan.get("crack")


# ---- S3: Sisay does not attack into blockers that kill her --------------------------------------------------------

def _guarded(row, who):
    """The row with ``who``'s creatures at every opponent: since round 24 a piece that must not go at one player goes at an open one."""
    seats = row["observation"]["board"]
    theirs = [p for s in seats if s["name"] == who for p in s["battlefield"] if p.get("power") is not None]
    for s in seats:
        if not s.get("is_you") and s["name"] != who:
            s["battlefield"] += [dict(copy.deepcopy(p), id=f"{p['id']}-{s['name']}") for p in theirs]
    return row


def test_sisay_attacks_a_player_who_cannot_kill_her():
    """The same row: RogThras's blockers kill her, Kinnan's do not."""
    d, _ = _decide(_row("cad7-131"))
    assert "engine guard: attack Kinnan" in d.rationale, d.rationale


def test_sisay_stays_home_when_a_blocker_kills_her():
    """gf g05-cad7 row 131: Sisay attacked alone into RogThras's untapped blockers and died (rows 136-137)."""
    row = _guarded(_row("cad7-131"), "RogThras")
    assert row["decision"] == {"attackers": "p10"}
    d, _ = _decide(row)
    assert d.params.get("attackers") in (None, "") and d.params.get("choice") == "no", d.params
    assert "Sisay stays home" in d.rationale


def test_the_rest_attack_without_sisay():
    """gf g01-b074 Sisay2 row 149: 'All attack' (Sisay and Derevi); Sisay was blocked and died (rows 154-155). Now
    Derevi attacks alone."""
    row = _guarded(_row("b074-149"), "RogThras2")
    assert row["decision"] == {"attackers": "all"}
    d, _ = _decide(row)
    sid = next(p["id"] for s in row["observation"]["board"] if s.get("is_you") for p in s["battlefield"]
               if p["name"] == SISAY)
    assert d.params.get("attackers") not in ("all", None) and sid not in d.params["attackers"].split(","), d.params


def test_no_guard_when_no_blocker_can_kill_her():
    """gf g01-d714 Sisay2 row 110 (reviewer: 'Sisay died'): the blockers took Selvala (row 115) and Sisay is still on
    the battlefield at row 116. No defending creature can kill her, so she still attacks. Selvala (a line piece,
    2/3, with Subtlety 3/3 untapped: the very blocker that took her) stays home (engine_guard, F-087) where every player has
    such a blocker; as the row stands both go at Kinnan2, who has none."""
    d, _ = _decide(_row("d714-110x"))
    assert "engine guard: attack Kinnan2 with 2" in d.rationale, (d.params, d.rationale)
    d, _ = _decide(_guarded(_row("d714-110x"), "Sisay1"))
    assert d.params == {"attackers": "p8"}, (d.params, d.rationale)


# ---- S4: the goal test is the executor's own simulation -----------------------------------------------------------

def test_b5cf_305_converts_once_chrome_mox_counts():
    """g01-b5cf Sisay2 row 305 was in the test below ('Gaea's Cradle for 4 and three one-colour taps cannot pay
    {W}{U}{B}{R}{G}'). That missed Chrome Mox, imprinted with Abrupt Decay ({B}{G}): with it (tr-r08 e91e fix:
    sisay_convert.imprint_colours) the search is payable and the executor runs the loop, a blink first. 20 of the 34
    pings fit the ordinary budget (sisay_convert_budget); with r08-finish's verified-kill budget (kill_turn_budget,
    csi/killbudget.py) merged in (wip/r08-integrate), the re-plan holds all 34: the kill is verified this turn."""
    row = _row("b5cf-305")
    d, _ = _decide(row)
    assert "sisay convert: blink Derevi" in d.rationale and "34/34 pings" in d.rationale \
        and "kills every opponent" in d.rationale, d.rationale


@pytest.mark.parametrize("key", ["b074-209"])
def test_loop_pieces_out_but_not_convertible_is_not_assembled(key):
    """gf g01-b074 Sisay2 row 209 (no blue, black or red source: 'does not kill: 0/25 pings') and g01-b5cf Sisay2
    row 305 (Gaea's Cradle for 4 and three one-colour taps cannot pay {W}{U}{B}{R}{G}): the planner said 'loop
    board assembled' and the reference engine blinked Derevi for hundreds of rows. Now the plan is not 'assembled',
    the executor's reason is in the record and its abandonment vetoes the reference blink."""
    row = _row(key)
    assert _recorded(row)["name"] == "Emiel the Blessed"
    d, plan = _decide(row)
    assert plan["reason"] != "loop board assembled" and "does not kill" in plan.get("convert", ""), plan
    assert _picked(row, d).get("name") != "Emiel the Blessed", d.rationale


# ---- S5: Mount Doom in the graveyard -------------------------------------------------------------------------------

def test_mount_doom_is_the_land_drop():
    """ia g05-ad8b row 219: Flooded Strand was played with Mount Doom in hand; at row 232 a loot discarded Mount Doom.
    Now the land drop ties go to Mount Doom (the outlet on the battlefield)."""
    row = _row("ad8b-219")
    d, _ = _decide(row)
    assert _picked(row, d)["name"] == "Mount Doom", d.rationale


def test_discard_keeps_mount_doom():
    """ia g05-ad8b row 232 (Gran-Gran's loot, not a cleanup discard as the reviewer wrote): 'Mount Doom is the least
    useful (0.5)'."""
    row = _row("ad8b-232")
    assert _recorded(row)["name"] == "Mount Doom"
    d, _ = _decide(row)
    assert _picked(row, d)["name"] != "Mount Doom", d.rationale


def test_no_fetch_planned_for_mount_doom_in_the_graveyard():
    """ia g05-ad8b row 367 (one of about 20 such activations): 'sisay convert: Sisay finds Mount Doom (27/27 pings)'
    with Mount Doom in our graveyard. Now the executor reads where Doom is and has no outlet."""
    row = _row("ad8b-367")
    assert "Sisay finds Mount Doom" in row["rationale"]
    d, plan, sims = _capture(row)
    assert "Sisay finds Mount Doom" not in d.rationale
    assert sims and all(not p.win and "graveyard" in p.reason for m, p in sims if m.doom == "absent"), \
        [p.summary() for _, p in sims]


# ---- S6: protection from everything --------------------------------------------------------------------------------

def test_protected_opponent_is_not_counted():
    """ia g01-a17c Sisay1 row 215: Kinnan2 cast The One Ring ("you gain protection from everything until your next
    turn"); the executor counted Kinnan2's 31 life and looped about 1000 rows while the engine prevented every ping.
    Now Kinnan2 is not counted (the need is Sisay2's 27) and the record says why."""
    row = _row("a17c-215")
    d, _, sims = _capture(row)
    m, p = sims[0]
    assert "Kinnan2" in m.protected and 31 not in m.lives and p.need == 27, (m.protected, m.lives, p.need)
    assert "Kinnan2 not counted" in d.rationale


def test_protection_ends_on_the_rings_controllers_next_turn():
    from commander_lab.agents.csi import sisay_convert as sc
    row = _row("a17c-215")
    a = _agent(row)
    req = _replay(row)
    req.player_name = row["player"]
    a.decide(req)                                   # first sighting on Sisay1's turn
    mem = a.memory.__dict__["sisay_protect"]
    assert all(not v.get("expired") for v in mem.values())
    row2 = copy.deepcopy(row)
    row2["active_player"] = "Kinnan2"
    req2 = _replay(row2)
    req2.player_name = row["player"]
    a.decide(req2)                                  # Kinnan2's turn begins: the protection has ended
    assert all(v.get("expired") for v in mem.values()), mem
    assert sc.RING == "The One Ring"


# ---- S7: life paid ------------------------------------------------------------------------------------------------

def test_city_of_brass_is_painful_and_life_is_budgeted():
    """gf g01-409e Sisay2 row 294 (rows 276-1316: about 65 City of Brass taps, life 23 to 1). City of Brass's damage
    is a trigger ('Whenever {this} becomes tapped, it deals 1 damage to you'), not its mana line, so it was read as
    painless; the simulation did not count life. Now it is painful, painless sources are preferred, Derevi never
    untaps it, and its taps stop above the life floor (12)."""
    row = _row("409e-294")
    assert "untap City of Brass" in row["rationale"]
    d, _, sims = _capture(row)
    m, p = sims[0]
    cob = next(s for s in m.sources if s.name == "City of Brass")
    assert cob.pain
    assert p.win and "untap City of Brass" not in d.rationale, d.rationale
    untaps = [s for s in p.steps if s[0] == "blink" and s[3] == "City of Brass"]
    taps = sum(1 for s in p.steps for t in s[2] if str(t).split(":")[0] == cob.pid)
    assert not untaps and m.life - taps > m.floor, (len(untaps), taps, m.life)


# ---- S8: the planner's search carries an exact payment -------------------------------------------------------------

def test_planners_search_has_an_exact_mana_plan(old_plan):
    """gf g01-0a8b rows 144-150: the planner-started search was paid prompt by prompt (Bayou B, Hierarch R,
    Tropical Island G, then no blue) and rolled back. Now the activation carries a mana plan with one source per
    colour: Tundra, Tropical Island, Bayou, Mount Doom (pay 1 life) and Ignoble Hierarch."""
    row = _row("0a8b-144")
    d, plan = _decide(row)
    assert _is_search(_picked(row, d))
    entries = d.params.get("mana_plan", "").split(",")
    pids = [e.split(":")[0] for e in entries]
    assert len(entries) == 5 and len(set(pids)) == 5, entries
    me = next(s for s in row["observation"]["board"] if s.get("is_you"))
    by = {p["id"]: p["name"] for p in me["battlefield"]}
    assert {by[x] for x in pids} == {"Tundra", "Tropical Island", "Bayou", "Mount Doom", "Ignoble Hierarch"}
    assert plan["mana_plan"] == d.params["mana_plan"]
