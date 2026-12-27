"""RogSi's rows of round 23 (tr-r23): what a spell is aimed at, and the turbo plan's first turns."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import turbo
from commander_lab.agents.csi.model import AState, Src, _Same, replace
from tests.rogsi_rows import agent, decide
from tests.test_turbo import CAT, ROG

ROWS = json.loads((Path(__file__).parent / "fixtures" / "rogsi-r23.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None, casts=0, memory=None):
    """(the card or answer our pilot gives, why)."""
    row = json.loads(json.dumps(ROWS[key]))
    if change:
        change(row)
    a = agent(row)
    if casts:
        a.memory.__dict__["csi_cmd_tax"] = {ROG: casts}
    a.memory.__dict__.update(memory or {})
    d = decide(a, row)
    names = {str(c.get("id")): c.get("name") for c in row["legal"].get("choices") or []}
    return names.get(str(d.params.get("choice")), str(d.params.get("choice"))), d.rationale or ""


def me(row):
    return next(q for q in row["observation"]["board"] if q.get("is_you"))


# ---- what the spell was cast for reaches its target prompt ---------------------------------------------------------------
def test_jeskas_will_counts_the_fullest_hand():
    """ia-fresh-14 row 205: a verified win, and Kinnan, the greatest threat, had no card in hand."""
    assert ask("jeska at a hand")[0] == "BlueFarm"

    def fuller(row):
        next(q for q in row["observation"]["board"] if q["name"] == "RogThras")["hand_size"] = 7
    assert ask("jeska at a hand", fuller)[0] == "RogThras"


def test_flashback_goes_to_the_card_it_was_cast_for():
    pend = {"csi_pending": {"Flashback": (ROWS["flashback's card"]["turn"], "Strike It Rich", ())}}
    assert ask("flashback's card", memory=pend)[0] == "Strike It Rich"


def test_flashback_is_not_cast_for_a_card_that_cannot_follow_this_turn():
    """ia-fresh-16 row 91: Strike It Rich is a sorcery and it was Sisay's turn. Flashback is over at the end of the turn."""
    assert ask("flashback on their turn")[0] != "Flashback"


def test_flashback_needs_the_cost_of_its_card_too():
    s = AState(hand=("Flashback",), graveyard=frozenset({"Dark Ritual", "Windfall"}), sources=(Src("Volcanic Island", "UR", land=True), Src("Badlands", "BR", land=True)),
               sorcery=True, my_turn=True, main=True, kit="rogsi", cards=_Same(CAT), library=frozenset({"Swamp"}), library_size=60)

    def to(x):
        return {a.target for a in turbo._options(x, "Flashback", CAT)}
    assert to(s) == {"Dark Ritual"}
    assert to(replace(s, sources=s.sources + (Src("Sol Ring", "C", 2), Src("Lotus Petal", "WUBRG", one_shot=True)))) == {"Dark Ritual", "Windfall"}
    assert to(replace(s, battlefield=frozenset({"Lion's Eye Diamond"}))) == {"Dark Ritual", "Windfall"}      # its mana comes once the hand is cast
    assert to(replace(s, sorcery=False)) == {"Dark Ritual"}


def test_an_escape_leaves_four_types_counting_cards_without_an_entry():
    """gf-fresh-08 row 53: two lands are exiled; beside Lim-Dul's Vault, which the planner does not know, Dark Ritual can go and The One Ring cannot."""
    assert ask("exile for Demonic Counsel")[0] in ("Dark Ritual", "Lim-Dul's Vault")


def test_a_search_that_counts_card_types_is_not_escaped_when_its_price_takes_them():
    """gf-fresh-08 row 62: three of the five cards beside Demonic Counsel pay for it, the two that stay are no four types."""
    assert ask("Counsel without types")[0] != "Demonic Counsel"
    assert ask("Counsel with types")[0] == "Demonic Counsel"
