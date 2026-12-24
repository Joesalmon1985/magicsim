"""Demonic Consultation as the search of a line, as it went in XMage on 24 Dec 2026 (position consult-oracle: Consultation, Leveler and Lion's
Eye Diamond, the Oracle in the library). The Consultation brought the Oracle and exiled Dack on the way; the Diamond then discarded Leveler, and
the trigger that waits for its mana does not name the card: it was taken for Dack's, and the line was given up with the win on the table."""
import copy
import json

from commander_lab.agents.csi import enters_exec
from tests.test_pact_debt import ROOT, _ctx, _me, _pilot, _request

ROWS = json.loads((ROOT / "tests/fixtures/hashaton-consult-rows.json").read_text(encoding="utf-8"))
LEVELER, DACK = "Leveler", "Dack Fayden, Helping Hand"


def test_the_waiting_token_is_the_card_that_just_left_our_hand():
    p, said = _pilot("Hashaton"), []
    for row in copy.deepcopy(ROWS):
        said.append(p.decide(_request(row)))
    assert "Lion's Eye Diamond" in said[1].rationale
    assert "Leveler" in said[3].rationale and "committed win" in said[3].rationale
    assert said[4].params["choice"] == "yes"


def _token(row, *hands):
    p = _pilot("Hashaton")
    ctx = _ctx(p, row)
    ctx.view.my_exile = _me(row)["exile"]               # as player.py sets it
    for names in hands:                                 # the hand as it was before, card by card
        enters_exec._mem(ctx)["hand"] = frozenset(names)
    enters_exec.note(ctx)
    return enters_exec.our_stack(ctx, None)[-1]


def test_a_card_in_exile_is_the_last_guess():
    row = copy.deepcopy(ROWS[3])
    assert DACK in {c["name"] for c in _me(row)["exile"]} and _token(row) == ("token", LEVELER)
    row = copy.deepcopy(ROWS[3])                        # Rest in Peace: what we discard is exiled too, and the hand tells which it was
    gone = next(c for c in _me(row)["graveyard"] if c["name"] == LEVELER)
    _me(row)["graveyard"].remove(gone)
    _me(row)["exile"].append(gone)
    assert _token(row, [LEVELER]) == ("token", LEVELER) and _token(row, [DACK]) == ("token", DACK)
