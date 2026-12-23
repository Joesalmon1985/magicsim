"""Mana Vault does not untap, so it is not spent on the commander when the lands and rocks pay for her (tr-r14 gf-fresh-06 row 24: the
model paid Tymna's {1} with it, saw no mana left for the next turn, and cast her first with the Vault still in hand)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.bf_model import apply
from commander_lab.agents.csi.model import Act, cast_from_command, replace
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-vault.json").read_text(encoding="utf-8"))
VAULT, TYMNA, COST = "Mana Vault", "Tymna the Weaver", "{1}{W}{B}"


@pytest.fixture(scope="module")
def played():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        return _play(ROWS["vault"])


def after(s):
    return apply(s, Act("cast", VAULT), CAT)


def names(sources):
    return {x.name for x in sources}


def test_mana_vault_comes_before_tymna(played):
    name, d, _ = played
    assert name == VAULT and "p=1.00" in d.rationale, d.rationale


def test_the_vault_is_kept_when_the_rest_pays(played):
    x = cast_from_command(after(played[2].csi_last.state), TYMNA, COST)
    assert x is not None and VAULT in names(x.sources) and TYMNA in x.battlefield


def test_the_vault_pays_when_nothing_else_can(played):
    s = after(played[2].csi_last.state)
    two = replace(s, sources=tuple(x for x in s.sources if x.name in (VAULT, "Tundra", "Arcane Signet")))
    x = cast_from_command(two, TYMNA, COST)
    assert x is not None and VAULT not in names(x.sources)
    assert cast_from_command(replace(two, sources=tuple(x for x in two.sources if x.name == VAULT)), TYMNA, COST) is None


def test_tymna_s_payment_leaves_the_vault_untapped(monkeypatch):
    """The replay of that game: Mana Vault was tapped for one mana of Tymna's {1}."""
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    rows = ROWS["tymna"]
    name, d, _ = _play(rows)
    ids = {str(p["id"]): p["name"] for o in rows[-1]["observation"]["board"] if o["name"] == "BlueFarm" for p in o["battlefield"]}
    paid = [ids[e.split(":")[0]] for e in d.params["mana_plan"].split(",")]
    assert name == TYMNA and len(paid) == 3 and VAULT not in paid, d.params
