"""A win the search finds is cast behind a shield from the hand when it stays certain (coordinator.win_step, interact/protect.py shield_win):
training round 17, ia-fresh-06 and ia-seen-02, where Sisay won with Silence unused in hand. tests/fixtures/win-shield-rows.json."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import coordinator
from commander_lab.agents.csi.interact.protect import shield_kind
from tests.test_csi import _catalogue
from tests.test_enters_exec import ask as ask_hashaton
from tests.test_enters_exec import pilot as hashaton
from tests.test_pay_legal_mana import _agent, _decide
from tests.test_sisay_r11_chains import ask, pilot

ROWS = json.loads((Path(__file__).parent / "fixtures" / "win-shield-rows.json").read_text(encoding="utf-8"))
MODE = "csi-001-basic"


def me(row):
    return next(b for b in row["observation"]["board"] if b.get("is_you"))


def changed(key, change=None):
    row = copy.deepcopy(ROWS[key])
    if change:
        change(row)
    return row


def played(row, got):
    return next((c["name"] for c in row["legal"]["choices"] if str(c.get("id")) == str(got.params.get("choice"))), got.params.get("choice"))


@pytest.mark.parametrize("key", ["doom", "tyvar"])
def test_silence_goes_first_and_the_win_stays(key):
    row = changed(key)
    got = ask(row, pilot(row, MODE))
    assert played(row, got) == "Silence" and "[win] committed: cast Silence; " in got.rationale
    assert got.params["mana_plan"]                      # paid as the search paid it: the rest of the win counts on what is left


def _no_hands(row):
    for b in row["observation"]["board"]:
        if not b.get("is_you"):
            b["hand_size"] = 0


def _abolisher(row):
    me(row)["battlefield"].append({"name": "Grand Abolisher", "id": "p997", "tapped": True, "summoning_sick": False, "power": "2", "toughness": "2",
                                   "rules": ["During your turn, your opponents can't cast spells or activate abilities of artifacts, creatures, or enchantments."]})


def _not_offered(row):
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Silence"]


@pytest.mark.parametrize("key,change", [("spent", None), ("doom", _no_hands), ("doom", _abolisher), ("doom", _not_offered)])
def test_the_win_goes_on_without_it(key, change):
    """Every mana of the win is needed (tr-r16 ia-seen-02); nobody has a card to answer with; a shield is in play; it cannot be cast."""
    row = changed(key, change)
    got = ask(row, pilot(row, MODE))
    assert "[win] committed: " in got.rationale and "Silence" not in got.rationale


def test_goldfish_wins_as_before():
    row = changed("doom")
    got = ask(row, pilot(row))
    assert "[win] committed: " in got.rationale and "; float Tundra for W; " in got.rationale and "Silence" not in got.rationale


def _cast(row, where):
    """The board after Silence was cast with Tundra: still on the stack, or in the graveyard."""
    mine = me(row)
    card = next(c for c in mine["hand"] if c["name"] == "Silence")
    mine["hand"].remove(card)
    mine["hand_size"] = len(mine["hand"])
    next(p for p in mine["battlefield"] if p["name"] == "Tundra")["tapped"] = True
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Silence"]
    if where == "stack":
        row["observation"]["stack"] = [{"name": "Silence", "owner": "Sisay", "id": "s1", "rules": card.get("rules") or []}]
    else:
        mine.setdefault("graveyard", []).append(card)


def test_it_resolves_and_the_win_follows():
    a = pilot(ROWS["doom"], MODE)
    ask(changed("doom"), a, 1)
    got = ask(changed("doom", lambda r: _cast(r, "stack")), a, 2)
    assert got.params == {"choice": "no"} and "let our step resolve" in got.rationale
    got = ask(changed("doom", lambda r: _cast(r, "graveyard")), a, 3)
    assert got.rationale.startswith("[win] committed win: float ")


def test_one_shield_a_turn():
    a = pilot(ROWS["doom"], MODE)
    ask(changed("doom"), a, 1)
    a.memory.__dict__[coordinator.WIN] = None           # the plan broke off, and the same win is found again
    got = ask(changed("doom"), a, 2)
    assert "[win] committed: " in got.rationale and "Silence" not in got.rationale


def _veil(row):
    me(row)["hand"].append({"name": "Veil of Summer", "id": "p998", "mana_cost": "{G}"})
    me(row)["hand_size"] = len(me(row)["hand"])
    row["legal"]["choices"].append({"name": "Veil of Summer", "id": "p998", "action": "cast", "mana_cost": "{G}"})


def _veil_and_no_elves(row):
    _veil(row)
    next(p for p in me(row)["battlefield"] if p["name"] == "Llanowar Elves")["tapped"] = True


@pytest.mark.parametrize("change,first", [(None, "Basalt Monolith"), (_veil, "Veil of Summer"), (_veil_and_no_elves, "Basalt Monolith")])
def test_another_deck_of_the_same_search(change, first):
    """Kinnan has no such card: as recorded; with Veil of Summer in hand it is cast first, unless Basalt Monolith needs all the mana."""
    row = changed("kinnan", change)
    got = _decide(_agent(row, MODE), row)
    assert "[win] committed: " in got.rationale and played(row, got) == first


def _abolisher_in_hand(row):
    me(row)["hand"].append({"name": "Grand Abolisher", "id": "p998", "mana_cost": "{W}{W}"})
    me(row)["hand_size"] = len(me(row)["hand"])
    row["legal"]["choices"].append({"name": "Grand Abolisher", "id": "p998", "action": "cast", "mana_cost": "{W}{W}"})
    me(row)["battlefield"] += [{"name": "Plains", "id": i, "tapped": False, "rules": ["{T}: Add {W}."]} for i in ("p996", "p997")]


def _one_spell_each(row):
    next(b for b in row["observation"]["board"] if not b.get("is_you"))["battlefield"].append(
        {"name": "Rule of Law", "id": "p990", "tapped": False, "rules": ["Each player can't cast more than one spell each turn."]})


@pytest.mark.parametrize("limit,first", [(False, "Grand Abolisher"), (True, "Basalt Monolith")])
def test_a_shield_does_not_take_the_one_spell_of_the_win(limit, first):
    """The engine is in play and Finale of Devastation is the win's only spell; Grand Abolisher has two Plains of its own."""
    row = changed("finale", lambda r: (_abolisher_in_hand(r), _one_spell_each(r) if limit else None))
    got = _decide(_agent(row, MODE), row)
    assert "[win] committed: " in got.rationale and "finish Finale of Devastation" in got.rationale and played(row, got) == first


def test_hashatons_own_search_puts_its_shield_first_as_before(monkeypatch):
    monkeypatch.setattr(coordinator, "win_behind", lambda *_a: pytest.fail("asked twice"))
    got = ask_hashaton(hashaton(""), changed("hashaton"))
    assert "[win] committed: cast Extirpate -> Cabal Ritual" in got.rationale


@pytest.mark.parametrize("name,kind", [("Silence", 1), ("Grand Abolisher", 2), ("Voice of Victory", 2), ("Teferi, Time Raveler", 2), ("Veil of Summer", 3),
                                       ("Orim's Chant", 0), ("Ranger-Captain of Eos", 0), ("Deafening Silence", 0), ("Mental Misstep", 0)])
def test_what_shields_a_win(name, kind):
    assert shield_kind(_catalogue().get(name)["rules"]) == kind
