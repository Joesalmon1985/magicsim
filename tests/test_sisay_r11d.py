"""Round tr-r11d: Sisay's committed wins that the engine did not deliver, and turns her plan lost. Each row is replayed as
recorded; the cause and a case where the rule must not act stand beside it."""
import copy
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import win_chain as C
from commander_lab.agents.csi import win_loops as L
from tests.test_sisay_r11_chains import ask, pilot, position

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/sis-r11d-rows.json").read_text(encoding="utf-8"))
OLD = json.loads((ROOT / "tests/fixtures/sis-ahead-rows.json").read_text(encoding="utf-8"))


def prompt(row, items=None):
    legal = row["legal"]
    return SimpleNamespace(kind="target" if items is None else "multi_amount", choices=legal.get("choices") or [],
                           req=SimpleNamespace(message=row["message"], legal=SimpleNamespace(items=items, total_max=legal.get("total_max"))))


# ---- the enter trigger's target --------------------------------------------------------------------------------------

def test_a_card_just_found_untaps_the_planned_source_not_itself():
    """fresh-03 row 56: Derevi, found by the search, was the target of her own trigger; Selvala stayed tapped, the win was gone."""
    ctx = prompt(ROWS["r11d-fresh-03-56"])
    ids = {c["name"]: str(c["id"]) for c in ctx.choices}
    derevi, selvala = "Derevi, Empyrial Tactician", "Selvala, Heart of the Wilds"
    act = L.LoopAct("search", "p10", "Sisay, Weatherlight Captain", picks=(derevi,), untap=ids[selvala])
    pos = SimpleNamespace(bf=[SimpleNamespace(id=i) for i in ids.values()], life=30)
    assert L.answer(ctx, act, pos)[0] == {"choice": ids[selvala]}
    act = L.LoopAct("search", "p10", "Sisay, Weatherlight Captain", picks=(derevi,))
    assert L.answer(ctx, act, pos) is None              # nothing to untap: the card found is no answer to this prompt
    act = L.LoopAct("search", "p10", "Sisay, Weatherlight Captain", picks=(derevi,), untap=ids[selvala])
    ctx.choices = [{"id": "p900", "name": derevi}, {"id": "p901", "name": "Emiel the Blessed"}]
    assert L.answer(ctx, act, pos)[0] == {"choice": "p900"}         # the library's prompt: the card


# ---- Kinnan's extra mana ---------------------------------------------------------------------------------------------

def test_the_win_does_not_go_through_a_colour_the_tap_cannot_make(monkeypatch):
    """fresh-11 row 64: Selvala for four and Kinnan's one were to be five colours. Another line wins; with Kinnan already in
    play and only that mana (row 74) nothing does, and none is claimed."""
    p = position(ROWS["r11d-fresh-11-64"], monkeypatch)
    plan = L.solve(p)
    assert plan is not None
    for a in plan.acts:
        if a.kind == "tap" and a.name.startswith(("Selvala", "Marvin")) and len(a.split) == sum(a.split.values()) > 3:
            assert not any("Kinnan" in x for b in plan.acts[:plan.acts.index(a)] for x in b.picks), a.label()
    assert "[win] committed" not in ask(ROWS["r11d-fresh-11-74"]).rationale


def _pay(units, *pips):
    return C._seats(list(units), tuple(C.BIT[c] for c in pips))


def test_an_echo_is_never_a_colour_of_its_own():
    echo = C._echo((31,) * 4)
    assert echo == 31 | C.ECHO
    assert _pay((31,) * 4 + (echo,), *"WUBRG") is None
    assert _pay((31,) * 4 + (echo,), *"WUBR") is not None               # the echo is left over
    assert _pay((31,) * 4 + (echo, 16), *"WUBRG") is not None           # another green
    assert _pay((31, echo), *"GG") is not None and _pay((31, echo), *"GW") is None
    assert C._echo((1, 16)) == 17                                       # Bloom Tender's colours are known: any of them
    assert _pay((1, 16, 17), *"WGG") is not None


def test_an_echo_settles_with_its_tap():
    def tap(n):
        us = []
        for m in (31,) * n + (C._echo((31,) * n),):
            u = C.U(m)
            u.made, u.kin = [""], tuple(us) if m & C.ECHO else ()
            us.append(u)
        return us
    a, b, e = tap(2)
    assert C._settle(a, "W") and C._settle(b, "U") and not C._settle(e, "R") and C._settle(e, "W")
    a, b, e = tap(2)
    assert C._settle(e, "R") and Counter([a.made[0], b.made[0]])["R"] == 1      # one of the others is that colour now


# ---- paying with a source that asks for a split ------------------------------------------------------------------------

def test_selvala_is_tapped_on_her_own_for_a_spell():
    """seen-07 row 48: Selvala paid {1}{R} from inside the cast, was split into three white, and Samut was undone."""
    a = pilot(ROWS["r11d-seen-07-47"])
    ask(ROWS["r11d-seen-07-47"], a, 1)
    d = ask(ROWS["r11d-seen-07-48"], a, 2)
    assert str(d.params["choice"]).startswith("mana:") and "float Selvala" in d.rationale
    d = ask(ROWS["r11d-seen-07-49"], a, 3)
    red = next(k for k, i in enumerate(ROWS["r11d-seen-07-49"]["legal"]["items"]) if str(i["description"]).upper().startswith("R"))
    assert d.params["amounts"][red] >= 1


def test_a_split_is_only_answered_by_the_tap_that_planned_it():
    items = [{"description": c} for c in ("White", "Blue", "Black", "Red", "Green")]
    row = dict(ROWS["r11d-seen-07-49"], legal=dict(ROWS["r11d-seen-07-49"]["legal"], total_max=3))
    row["message"] = "Distribute mana among colors"
    assert L.answer(prompt(row, items), L.LoopAct("cast", "", "Samut"), None) is None


# ---- turns lost ------------------------------------------------------------------------------------------------------

def test_the_lands_of_the_winning_turn_do_not_pay_for_mana_vault():
    """fresh-09 row 59: {4} for Mana Vault in the upkeep of the turn the line was to go on; nothing was cast that turn."""
    row = ROWS["r11d-fresh-09-59"]
    d = ask(row)
    assert d.params["choice"] == "no" and "the mana is this turn's" in d.rationale
    row = copy.deepcopy(row)                            # with nothing to cast and no Sisay the plan spends nothing
    me = next(p for p in row["observation"]["board"] if p["name"] == "Sisay")
    row["observation"]["hand"] = []
    me["battlefield"] = [p for p in me["battlefield"] if not p["name"].startswith(("Sisay", "Kinnan"))]
    assert "the mana is this turn's" not in ask(row).rationale


def test_a_fetch_land_finds_the_line_s_land():
    """fresh-09 row 43: Windswept Heath was cracked for whatever fixed most, not for the colour the line lacked."""
    d = ask(ROWS["r11d-fresh-09-43"])
    assert "sisay dev: crack Windswept Heath" in d.rationale and "wins in 1 turn" in d.rationale


@pytest.mark.parametrize("key, turns", [("r11d-fresh-10-25", 1), ("r11d-fresh-07-41", 2)])
def test_a_sooner_line_is_found(key, turns):
    """fresh-10: the proof of the last turn was tried on too few boards. fresh-07: Sisay with power 2 finds only the
    cheapest legends, and none of those was looked at."""
    assert f"wins in {turns} turn(s)" in ask(ROWS[key]).rationale


def test_no_line_is_claimed_on_mana_that_cannot_be_made():
    """r11 fresh-03 row 2 said three turns, on five colours from Selvala's four and Kinnan's echo."""
    d = ask(OLD["r11-fresh-03-2"])
    assert "land drop first: Verdant Catacombs" in d.rationale and "wins in" not in d.rationale


def test_the_prompts_of_a_partial_kill_are_answered():
    """tr-r10c seen-05: Kinnan stood behind The One Ring and the other two were to die. Marvin's tap for five was answered as
    his land-exile ability, the first blink took Sisay instead of Derevi, and the engine stopped until combat."""
    a = pilot(ROWS["r10c-seen-05-80"])
    d = ask(ROWS["r10c-seen-05-80"], a, 1)
    assert "not yet a win, Kinnan cannot be reached this turn" in d.rationale and "[win] committed" not in d.rationale
    d = ask(ROWS["r10c-seen-05-81"], a, 2)
    texts = [str(c.get("text") or c.get("description") or c.get("name")) for c in ROWS["r10c-seen-05-81"]["legal"]["choices"]]
    assert "For each color among permanents" in texts[int(d.params["choice"])]
    a = pilot(ROWS["r10c-seen-05-84"])
    assert "blink Emiel the Blessed" in ask(ROWS["r10c-seen-05-84"], a, 1).rationale
    d = ask(ROWS["r10c-seen-05-85"], a, 2)
    assert next(c["name"] for c in ROWS["r10c-seen-05-85"]["legal"]["choices"] if str(c["id"]) == d.params["choice"]).startswith("Derevi")


def test_haste_for_abilities_does_not_attack(monkeypatch):
    """0a8b row 144: Tyvar lets a creature that just came use its abilities, not attack; the line had Derevi connect on the
    turn she was found."""
    from tests.test_sisay_development_r4 import _row
    p = position(_row("0a8b-144"), monkeypatch)
    p.partial = p.precombat = True
    ch = C.Chain(p)
    ch.start.hit = False
    old = ch.hitters(ch.start)
    st = ch.play(ch.start, C.Move("search", "Derevi, Empyrial Tactician"))
    assert "~Derevi, Empyrial Tactician" not in st.sick and ch.hitters(st) == old and len(old) == 2
    # haste itself does: Samut in play before the search, and Samut found, for herself and for those that came before her
    samut = "Samut, Hazoret's Champion"
    st = ch.play(ch.start, C.Move("search", samut))
    assert st.info.all_haste and not st.new and set(ch.hitters(st)) == set(old) | {"~" + samut}
    row = _row("0a8b-144")
    next(x for x in row["observation"]["board"] if x.get("is_you"))["battlefield"].append(
        {"name": samut, "id": "p998", "tapped": False, "power": 3, "toughness": 3, "summoning_sick": True, "types": ["Creature"],
         "rules": ["Flash", "Double strike, vigilance, haste", "Creatures you control have haste."]})
    p = position(row, monkeypatch)
    p.partial = p.precombat = True
    ch = C.Chain(p)
    assert set(ch.hitters(ch.play(ch.start, C.Move("search", "Derevi, Empyrial Tactician")))) == set(old) | {"~Derevi, Empyrial Tactician", "p998"}


def test_the_attack_that_wins_uses_the_creatures_that_can_attack():
    """0a8b row 144: every defender is tapped; Sisay and Spider-Woman connect, Derevi's triggers untap Selvala and Bloom
    Tender, and Emiel turns the engine after combat. The old plan won a turn later."""
    from tests.test_sisay_development_r4 import _row
    d = ask(_row("0a8b-144"))
    assert "kills all but Kinnan this turn" in d.rationale and "search Emiel the Blessed; attack" in d.rationale     # The One Ring is theirs
