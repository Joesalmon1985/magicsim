"""Tainted Pact as a step of a committed win looks on for the card it was cast for (tr-r18 gf-fresh-01, RogSi, rows 223 to 291): with five
cards left a general rule took Mana Vault, the Oracle was one of the five, and the win was over."""
import copy
import json
from pathlib import Path

from tests.rogsi_rows import agent, decide, me

ROWS = json.loads((Path(__file__).parent / "fixtures" / "pact-dig-rows.json").read_text(encoding="utf-8"))
TO_THE_DIG = (223, 224, 225, 226, 227, 228)


def _ask(change=None, planned=True):
    a = agent(ROWS["223"])
    for k in TO_THE_DIG if planned else ():
        decide(a, copy.deepcopy(ROWS[str(k)]))
    assert (a.turn_plan is not None) == planned
    row = copy.deepcopy(ROWS["291"])
    if change:
        change(row)
    return decide(a, row)


def test_the_committed_win_looks_on_among_the_last_cards():
    d = _ask()
    assert d.params == {"choice": "no"} and "committed win goes on" in d.rationale, d.rationale


def test_it_takes_the_card_it_was_cast_for():
    def oracle(row):
        text = json.dumps(row).replace("Put Mana Vault into your hand?", "Put Thassa's Oracle into your hand?")
        row.clear()
        row.update(json.loads(text))
    assert _ask(oracle).params == {"choice": "yes"}


def test_with_a_card_of_ours_out_of_sight_the_library_is_kept():
    def face_down(row):                            # one of the six unseen cards is exiled face down: it may be the Oracle
        me(row)["library_size"] -= 1
        me(row)["exile"].append({"name": "Face Down: Thassa's Oracle", "face_down": True})
    assert _ask(face_down).params == {"choice": "yes"}


def test_an_oracle_that_is_exiled_is_not_looked_for():
    def exiled(row):
        me(row)["library_size"] -= 1
        me(row)["exile"].append({"name": "Thassa's Oracle"})
    assert _ask(exiled).params == {"choice": "yes"}


def test_without_a_committed_win_the_general_rule_stays():
    assert _ask(planned=False).params == {"choice": "yes"}
