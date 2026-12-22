"""A random discard (Gamble) takes any card of the hand, not only the card just found: the risk of a line is the share of
discards after which it no longer wins."""
import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model, planner
from commander_lab.agents.csi.knowledge import knowledge
from commander_lab.agents.csi.model import Act, AState, Src, pending
from commander_lab.agents.csi.planner import Params, Valuer, search_win
from tests.test_bf_tutors import _counted_limits, _play  # noqa: F401
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-gamble.json").read_text(encoding="utf-8"))
FREEZE, BREACH, ORACLE, CONSULT = "Brain Freeze", "Underworld Breach", "Thassa's Oracle", "Demonic Consultation"
FUEL = frozenset({"Dark Ritual", "Rite of Flame", "Ponder", "Mystic Remora", "Opt", "Consider", "Brainstorm", "Gitaxian Probe", "Duress"})
RED, UB, UB2 = Src("Mountain", "R", land=True), Src("Underground Sea", "UB", land=True), Src("Watery Grave", "UB", land=True)


def _gamble(s, target):
    return bf_model.apply(s, Act("cast", "Gamble", target), CAT)


def _risk(s):
    r = search_win(s, CAT, Params())
    return round(r.risk, 3) if r.won else 1.0


@pytest.fixture(scope="module")
def row():
    """tr-trybf-16 fresh-10 row 158: the state the pilot searched from, and its answer."""
    seen = []
    plain = Valuer.win

    def win(self, s, *a, **k):
        seen.append(s)
        return plain(self, s, *a, **k)
    Valuer.win = win
    try:
        name, d, _ag = _play(ROWS["gamble-first"])
    finally:
        Valuer.win = plain
    return seen[0], name, d


def test_gamble_before_the_line_is_cast_risks_the_line(row):
    # seven cards in hand once Gamble has found Brain Freeze: only Sol Ring can go. It was counted as 14% to fail; the discard
    # took Demonic Tutor
    s, _name, _d = row
    assert sorted(s.hand) == ["Arcane Signet", "City of Traitors", "Demonic Tutor", "Gamble", "Lotus Petal", "Rite of Flame", "Sol Ring"]
    for target in (FREEZE, BREACH):
        assert _risk(_gamble(s, target)) == round(6 / 7, 3)


def test_the_line_that_casts_gamble_last_is_the_safer_one(row):
    s, name, d = row
    first = bf_model.apply(s, Act("cast", "Demonic Tutor", FREEZE), CAT)
    r = search_win(first, CAT, Params())
    # Gamble goes after the land, Petal and Rite: Brain Freeze, Breach and two rocks the line leaves in hand
    assert r.won and r.risk == pytest.approx(0.5)
    assert [a.card for a in r.acts].index("Gamble") > max(i for i, a in enumerate(r.acts) if a.card in ("Lotus Petal", "Rite of Flame", "City of Traitors"))
    assert name != "Gamble", d.rationale


def test_a_line_found_with_gamble_early_is_played_with_gamble_late():
    s = AState(hand=("Gamble", ORACLE, "Lotus Petal", "Force of Will"), sources=(RED, UB, UB2), library=frozenset({CONSULT, "Sol Ring"}),
               library_size=60, life=30)
    early = (Act("cast", "Gamble", CONSULT), Act("cast", "Lotus Petal"), Act("cast", ORACLE), Act("cast", CONSULT))
    ch = planner._Chances(CAT, Params(), {CONSULT}, None, True)
    late, risk = ch.best(s, early, False)
    # early only Force of Will is spare, of four cards; with Lotus Petal gone first, of three
    assert ch.line(s, early, 6) == pytest.approx(1 / 4)
    assert risk == pytest.approx(2 / 3) and [a.card for a in late] == ["Lotus Petal", "Gamble", ORACLE, CONSULT]
    r = search_win(s, CAT, Params())
    assert r.won and r.acts[0].card == "Lotus Petal" and r.risk == pytest.approx(2 / 3)


def _breach(necro, *hand, graveyard=(ORACLE, CONSULT)):
    """Underworld Breach has resolved: the graveyard's cards can be escaped, three other cards each."""
    return AState(hand=("Gamble", *hand), sources=(RED, UB, UB2, Src("Swamp", "B", land=True)), graveyard=FUEL | set(graveyard), breach=True,
                  battlefield=frozenset({BREACH} | ({"Necropotence"} if necro else set())),
                  library=frozenset({ORACLE, CONSULT, "Sol Ring"}) - set(graveyard), library_size=60, life=30, land_drop=False)


def test_a_discard_the_line_does_not_need_is_no_risk():
    # the line's cards are in the graveyard already: whatever Necropotence exiles from hand, it still wins
    s = _gamble(_breach(True, "Force of Will", "Mental Misstep"), "Sol Ring")
    assert pending(s) and s.risk > 0
    assert _risk(s) == 0.0


def test_the_graveyard_makes_the_discard_harmless():
    # the card found is the line's own: under Underworld Breach a discarded card escapes, under Necropotence it is exiled
    for necro, risk in ((False, 0.0), (True, round(1 / 3, 3))):
        assert _risk(_gamble(_breach(necro, "Force of Will", "Mental Misstep", graveyard=(ORACLE,)), CONSULT)) == risk


def test_the_only_card_in_hand_is_the_one_discarded():
    s = AState(hand=("Gamble",), sources=(RED, UB), library=frozenset({ORACLE}), library_size=60)
    s = _gamble(s, ORACLE)
    assert s.hand == () and ORACLE in s.graveyard and not pending(s)
    s = _gamble(AState(hand=("Gamble",), sources=(RED,), library=frozenset({ORACLE}), library_size=60, battlefield=frozenset({"Necropotence"})), ORACLE)
    assert s.hand == () and ORACLE in s.exile


def test_the_random_discard_is_a_role_read_from_the_card():
    root = Path(__file__).resolve().parents[1]
    names = {ln.split(" ", 1)[1].strip() for f in (root / "decks/benchmark/cedh-pod-v1").glob("*.txt")
             for ln in f.read_text(encoding="utf-8").splitlines() if re.match(r"\d+ ", ln)}
    checked = 0
    for n in names:
        text = " ".join(str(x) for x in (CAT.get(n) or {}).get("rules") or [])
        k = knowledge(n)
        if k is not None and k.fx == "tutor":
            checked += 1
            assert (k.params.get("kind") == "random") == bool(re.search(r"discard a card at random", text, re.I)), n
    assert checked > 5
