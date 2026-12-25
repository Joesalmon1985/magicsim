"""Three turns of round 20 that a pilot threw away, asked again as they were recorded."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.interact import keep
from commander_lab.agents.csi.model import only_trigger_mana, source_for_permanent
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r20-turns.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None):
    case = copy.deepcopy(ROWS[key])
    rows = case.get("rows") or [case["row"]]
    row = rows[0]
    if change:
        change(next(q for q in row["observation"]["board"] if q.get("is_you")))
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    for row in rows:
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    return next((c["name"] for c in row["legal"]["choices"] if str(c.get("id")) == str(d.params.get("choice"))), "pass"), d.rationale or ""


def test_the_one_ring_comes_before_the_mana_for_one_answer():
    name, why = ask("ring")
    assert name == "The One Ring" and "protects us until our next turn" in why


def test_without_a_lethal_attack_the_ring_has_no_such_reason():
    assert "protects us until our next turn" not in ask("ring", lambda me: me.update(life=40))[1]


def waiting(monkeypatch):
    """The names that wait for the answer's mana when the whole turn is asked."""
    held, plain = [], keep.Keeping.keep_mana

    def watch(self, ctx, recs):
        out = plain(self, ctx, recs)
        held.extend(r.reason.split(" waits:")[0] for r in out)
        return out
    monkeypatch.setattr(keep.Keeping, "keep_mana", watch)
    ask("whole turn")
    return set(held)


def test_a_weak_answer_does_not_hold_a_whole_turn(monkeypatch):
    assert waiting(monkeypatch) == {"Chatterstorm"}                 # no permanent: the clock reads nothing in it


def test_a_certain_answer_still_holds_it(monkeypatch):
    monkeypatch.setattr(keep.Keeping, "_works", lambda self, ctx, name, race: 1.0 if name == "This Town Ain't Big Enough" else 0.0)
    assert {"Pia, Aether Ascetic", "Samut, Tyrant of Naktamun", "Thrasios, Triton Hero"} <= waiting(monkeypatch)


def test_birgis_trigger_is_no_source_and_the_win_starts_with_the_tutor():
    name, why = ask("birgi")
    assert name == "Diabolic Intent" and "verified win" in why


@pytest.mark.parametrize("rules, trigger", [
    (["Whenever you cast a spell, add {R}. Until end of turn, you don't lose this mana."], True),
    (["{T}: Add {G}."], False),
    (["{T}, Pay 1 life: Add one mana of any color."], False),
    (["Whenever you tap a permanent for mana, add one mana.", "{T}: Add {C}."], False),
    ([], False)])
def test_only_a_trigger(rules, trigger):
    assert only_trigger_mana(rules) is trigger
    assert (source_for_permanent("Some Permanent", {"produces": ["R"], "rules": rules}) is None) is trigger


def test_a_bargained_beseech_takes_the_card_it_casts_free():
    name, why = ask("beseech")
    assert name == "Gifts Ungiven" and "next-turn win" in why
