"""Forced tactics, Blue Farm's wins and mana, and what RogSi shares of them (scripts/forced_tactics.py, data/training/forced-*.toml): the pilot does what it is told where it can be
done, and says why where it cannot. A case with ``known`` is a failure found and not mended yet: it may fail, and must not be hidden."""
from __future__ import annotations

import ast
import json
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import forced_tactics as F  # noqa: E402
from line_bench import deck_file  # noqa: E402

CASES = {c["id"]: c for deck in F.DECKS for c in F.load(deck)}


@pytest.mark.parametrize("name", CASES)
def test_case(name):
    got = F.run(CASES[name])
    if got["result"] == "FAIL" and got["known"]:
        pytest.xfail(got["known"])
    assert got["result"] == ("pass" if CASES[name]["expect"] == "can" else "said it cannot"), got["said"]


def test_the_set_has_every_kind_and_names_tactics_of_the_catalogue():
    assert {c["kind"] for c in CASES.values()} == {"plain", "short", "lock", "other", "impossible"}
    assert sum(c["kind"] == "impossible" for c in CASES.values()) >= 3
    ids = {t["id"] for d in json.loads((ROOT / "data/training/tactics.json").read_text(encoding="utf-8"))["decks"].values() for t in d}
    assert {c["tactic"] for c in CASES.values()} <= ids


def _found(*steps):
    from commander_lab.agents.csi.model import Act
    return F.Found(tuple(Act(*s) for s in steps), True)


def test_the_referee_is_no_echo_of_the_model():
    """Steps the model never offers are refused by the rules: mana, zone, timing, a win that is none."""
    case = CASES["bf-w01-oracle-consult"]
    state = F.ask(case["position"])[2]
    consult, oracle = ("cast", "Demonic Consultation"), ("cast", "Thassa's Oracle")
    assert F.referee(case, state, _found(oracle, consult)) == ""
    assert F.referee(case, state, _found(consult, oracle)) == ""                                    # the library first wins as well
    assert "nothing has won" in F.referee(case, state, _found(oracle))
    assert "not where it is cast from" in F.referee(case, state, _found(("cast", "Tainted Pact")))
    short = CASES["bf-w02-one-short"]
    assert "cannot be paid" in F.referee(short, F.ask(short["position"])[2], _found(oracle, consult))
    teferi = CASES["bf-w07-teferi-order"]
    assert "trigger is on the stack" in F.referee(teferi, F.ask(teferi["position"])[2], _found(oracle, consult))


def test_every_way_to_pay_is_kept_open():
    """{U} from Underground Sea or Tundra: the referee holds both until the black mana decides."""
    t = F.Table([], ["Underground Sea", "Tundra"], [], [], 90, set(), set(), {()})
    for land in t.bf:
        F._add(t, F.units(land, t))
    F._pay(t, "{U}", "one")
    assert len(t.ways) == 2
    F._pay(t, "{B}", "two")
    assert t.ways == {()}


def test_a_card_that_pays_from_the_hand_pays_once_and_only_from_there():
    case = CASES["bf-m18-guide-once"]
    state = F.ask(case["position"])[2]
    assert "cannot be paid" in F.referee(case, state, _found(("cast", "Chrome Mox", "Simian Spirit Guide")))
    t = F.Table(["Simian Spirit Guide"], [], [], [], 90, set(), set(), {("Rh",)})
    F._pay(t, "{R}", "a spell")
    with pytest.raises(F.Illegal):
        F._leaves(t, "Simian Spirit Guide")


def test_a_case_is_a_position_of_the_line_bench():
    sc = tomllib.loads(F.to_toml(CASES["bf-w07-teferi-order"]))
    assert sc["expect"] == "win" and sc["position"]["Sisay"]["battlefield"] == ["Teferi, Time Raveler"]
    assert sc["position"]["BlueFarm"] == CASES["bf-w07-teferi-order"]["position"]["BlueFarm"]


def test_the_catalogue_names_only_what_exists():
    """Every card is in its deck, every function, test and position in the tree; "full" has all four."""
    known: dict[str, set[str]] = {}

    def defined(file: str) -> set[str]:
        if file not in known:
            tree = ast.parse((ROOT / "commander_lab" / "agents" / file).read_text(encoding="utf-8"))
            known[file] = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))} \
                | {t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)} \
                | {n.target.id for n in tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
        return known[file]
    wrong = []
    for deck, tactics in json.loads((ROOT / "data/training/tactics.json").read_text(encoding="utf-8"))["decks"].items():
        cards = {ln.partition(" ")[2].strip() for ln in deck_file(deck).read_text(encoding="utf-8").splitlines() if ln[:1].isdigit()}
        for t in tactics:
            wrong += [(t["id"], c) for c in t["cards"] if c not in cards]
            wrong += [(t["id"], r) for r in t["finds"] + t["carries_out"] if r.partition(":")[2] not in defined(r.partition(":")[0])]
            wrong += [(t["id"], f) for f in t["tests"] + t["scenarios"] if not (ROOT / f).exists()]
            if t["coverage"] == "full" and not (t["finds"] and t["carries_out"] and t["tests"] and t["scenarios"]):
                wrong.append((t["id"], "full, and something is lacking"))
            if t["coverage"] != "full" and not t.get("gap"):
                wrong.append((t["id"], "no gap named"))
    assert not wrong
