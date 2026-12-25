"""Among set-ups that win next turn, the one that leaves an answer to an opponent's win payable (tr-r18 ia-seen-04 seat 3 rows 94 to 104:
transmute and Basalt Monolith took all six mana, Colossal Skyturtle's channel stayed in hand, and Sisay won with Bloom Tender)."""
from __future__ import annotations

import json
from collections import Counter

import pytest

from commander_lab.agents.csi import coordinator as C
from commander_lab.agents.csi import kinnan_dev as K
from commander_lab.agents.csi import win_search as W
from tests.test_kin_r16ia import ROOT, ask, pilot

ROWS = json.loads((ROOT / "tests/fixtures/kin-keep-answer.json").read_text(encoding="utf-8"))
TURTLE = ("Colossal Skyturtle", "{1}{U}")


@pytest.fixture
def asked(monkeypatch):
    """What the set-up search was asked about: (position, the answer to keep)."""
    seen, real = [], K.setup
    monkeypatch.setattr(K, "setup", lambda pos, keep=(): (seen.append((pos, keep)), real(pos, keep))[1])
    return seen


def test_the_set_up_that_leaves_the_channel_payable(asked):
    d = ask(pilot(), ROWS["94"])
    assert asked[0][1] == TURTLE and "the next turn wins" in d.rationale
    pos = asked[0][0]
    before, after = K._setup(pos), K._setup(pos, TURTLE)
    assert before[3] is not None and after[3] is not None                   # both win next turn
    assert "cast Basalt Monolith" in [s.label() for s in before[2]]
    assert before[2] != after[2]


def test_an_engine_and_one_spell_are_not_given_up_for_an_answer():
    """tr-r16 ia-fresh-01 row 65: Imposter Mech and Transmute Artifact put the engine into play, and only Finale is left to cast. With Swan
    Song's mana kept, the same turn would need Transmute, a smaller Finale and Kinnan's dig."""
    assert "cast Imposter Mech -> Birds of Paradise; cast Transmute Artifact" in ask(pilot(), ROWS["r16-65"]).rationale


def test_without_an_opponent_about_to_win_nothing_changes(asked, monkeypatch):
    monkeypatch.setattr(C, "worth_keeping", lambda spec, ctx: ())
    d = ask(pilot(), ROWS["94"])
    assert asked[0][1] == () and "transmute Drift of Phantasms -> Basalt Monolith" in d.rationale


def test_a_spell_that_takes_the_answers_mana_waits():
    """Row 103: Basalt Monolith in hand, three mana left. Cast next turn it wins as soon."""
    assert ask(pilot(), ROWS["103"]).params["choice"] == "no"


def test_another_answer_does_not_wait(monkeypatch):
    """Row 103 as if the one-mana creature were an answer too: to use it now is not a waste of the other's mana."""
    names = {c["id"]: c["name"] for c in ROWS["103"]["legal"]["choices"]}
    monkeypatch.setattr(C, "worth_keeping", lambda spec, ctx: (TURTLE, ("Elvish Mystic", "{G}")))
    assert names.get(ask(pilot(), ROWS["103"]).params["choice"]) == "Elvish Mystic"


def test_in_goldfish_no_answer_is_kept(asked):
    ask(pilot("csi-001-goldfish"), ROWS["94"])
    assert asked and all(keep == () for _p, keep in asked)


def test_what_floats_or_is_tapped_does_not_pay_on_their_turn(asked):
    ask(pilot(), ROWS["94"])
    pos = asked[0][0]
    assert W.still_pays(pos, *TURTLE) and not W.still_pays(pos, "Snapback", "{1}{U}")       # not in hand
    q = pos.copy()
    for i, p in enumerate(q.bf):
        q.bf[i] = K.replace(p, tapped=True)
    q.pool = Counter({"U": 5})
    assert not W.still_pays(q, *TURTLE)
