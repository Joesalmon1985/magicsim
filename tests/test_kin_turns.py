"""Round 15's failed game and the audit's rows: a loop that turns without coming nearer its end is left, a colour asked for over an
opponent's ability is the plan's, a loop that waits for a spell draws before it digs, and mana a filter costs is not counted twice.
Each recorded prompt is replayed."""
from __future__ import annotations

import copy
import json
from collections import Counter
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import kinnan_dev as K
from commander_lab.agents.csi import resources as R
from commander_lab.agents.csi import win_exec as E
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import BASALT, CAT, KINNAN, ROOT, board

ROWS = json.loads((ROOT / "tests/fixtures/kin-turns.json").read_text(encoding="utf-8"))
HORROR, THRASIOS, VAULT, RING = "Hullbreaker Horror", "Thrasios, Triton Hero", "Mana Vault", "Sol Ring"


def replayed(rows: list) -> list:
    """[(what was chosen by name, the decision)] for the prompts, one pilot for all of them."""
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, dl = deck_lines("kinnan")
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="Kinnan", commander=" + ".join(cmd), decklist=dl))
    out = []
    for r in rows:
        q = _replay(r)
        q.player_name = "Kinnan"
        d = ag.decide(q)
        names = {str(c.get("id")): c.get("name") for c in r["legal"].get("choices") or []}
        out.append((names.get(str(d.params.get("choice")), d.params.get("choice")), d))
    return out


# ---- Treasure Vault as the one artifact -----------------------------------------------------------------------------------

def test_the_only_artifact_is_given_up_for_the_engine():
    (name, d), = replayed(ROWS["vault"])
    assert name == "Reshape" and "X=3 -> Basalt Monolith" in d.rationale


def test_treasure_vault_goes_last():
    p = board([KINNAN, "Treasure Vault", "Arcane Signet", "Forest"], ("Reshape",))
    ids = {str(b.id): b.name for b in p.bf}
    assert [ids[i] for i in W._sacrifices(p, "artifact")] == ["Arcane Signet"]
    p = board([KINNAN, "Treasure Vault", "Forest"], ("Reshape",))
    ids = {str(b.id): b.name for b in p.bf}
    assert [ids[i] for i in W._sacrifices(p, "artifact")] == ["Treasure Vault"]
    p = board([KINNAN, BASALT, "Forest"], ("Reshape",))
    assert not W._sacrifices(p, "artifact")                                         # the engine itself never


# ---- mana that a filter costs ---------------------------------------------------------------------------------------------

def test_a_win_is_not_promised_on_mana_counted_twice():
    """Simic Signet's own {1} was left out of what floats after Dramatic Reversal: the win was one mana short, and ended as a set-up."""
    (_n, d), = replayed(ROWS["signet"])
    assert "committed win" not in d.rationale


@pytest.mark.parametrize("keep", [[], ["{G}"], ["{G}{G}"], ["{U}"], ["{1}{G}"], ["{U}", "{G}"]])
def test_what_floats_is_what_was_made_less_the_cost(keep):
    g, u = frozenset("G"), frozenset("U")
    src = [R.Source("b", "Boseiju", "b", (g,), land=True), R.Source("o", "Otawara", "o", (u,), land=True),
           R.Source("s", "Signet", "s", (g, u), cost=R.Cost((), 1), extra=True, artifact=True)]
    p = R.pay("{1}{U}", src, keep=keep)
    if p is not None:
        assert sum(p.left.values()) == sum(s.amount - s.cost.total for s, _c in p.taps) - 2
        assert not any(s.cost.total for s, _c in p.taps) or p.order
    assert p is not None or keep == ["{1}{G}"] or len(keep) == 2
