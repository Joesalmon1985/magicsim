"""The interaction part's open mistakes of round 22 (the ids are data/training/failures.json's): each recorded row, and cases beside it in which the
rule has to answer otherwise."""
import json
from pathlib import Path

import pytest

from tests import test_r21_interact as asked

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-interact.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(asked, "ROWS", ROWS)


ask, drop = asked.ask, asked.drop


def named(part, name):
    return next(p for p in part["battlefield"] if p["name"].startswith(name))


# F-160: a redirect against an ability that untaps two of its controller's creatures

SWAT = "Deflecting Swat"


def test_the_untap_an_endless_engine_waits_for_is_turned_away():
    pick, why, _ = ask("untap-loop")                                               # Ioreth at the tapped Marvin and Selvala, one mana floating
    assert pick == SWAT and "Ioreth" in why


def test_it_is_let_go_where_the_engine_goes_on_without_it():
    assert ask("untap-loop", lambda _r, board, _me: named(board["Sisay"], "Marvin").update(tapped=False))[0] == "no"


def test_it_is_let_go_once_the_mana_for_the_win_floats():
    def late(_row, board, _me):
        board["Sisay"]["mana_pool"] = {c: 6 for c in "WUBRG"}
    assert ask("untap-loop", late)[0] == "no"


def test_it_is_let_go_where_no_engine_is_there():
    assert ask("untap-loop", lambda _r, board, _me: drop(board["Sisay"], "Marvin, Murderous Mimic"))[0] == "no"


def turned(*prompts):
    """The answers to the prompts that follow the cast: for each target whether it changes, and to what."""
    import copy

    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_aim import CAT
    from tests.test_competitive import _replay
    case = copy.deepcopy(ROWS["untap-loop"])
    a = CsiPlayer(config=AgentConfig.load(asked.ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    row, out = case["rows"][0], []
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=case["commander"], decklist=case["decklist"], opponents=case["opponents"]))

    def put():
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        return str(a.decide(req).params.get("choice"))
    put()
    ability = row["observation"]["stack"][0]
    creatures = {p["id"]: p["name"] for b in row["observation"]["board"] for p in b["battlefield"] if {"Legendary", "Creature"} <= {
        t for k in ("types", "supertypes") for t in (CAT.get(p["name"]) or {}).get(k) or ()} and p["name"] != ability["name"]}
    row["observation"]["stack"].insert(0, {"name": SWAT, "owner": row["player"]})
    for kind, message in prompts:
        ids = {"which": {"a1": ability["name"]}, "to": creatures}.get(kind)
        row["decision_type"], row["message"] = "GAME_ASK" if ids is None else "GAME_TARGET", message
        row["legal"] = {"response_type": "boolean", "respond_with": "choice=yes or choice=no", "choices": []} if ids is None else {
            "response_type": "index", "required": True, "choices": [{"id": i, "name": n, "index": k, "target_type": "card" if kind == "which" else "permanent"} for k, (i, n) in enumerate(ids.items())]}
        pick = put()
        out.append((ids or {}).get(pick, pick))
        if kind == "which":
            row["observation"]["stack"][0]["targets"] = [{"id": "a1", "name": ability["name"]}]
    return out


def test_each_of_its_targets_goes_where_it_brings_nothing():
    got = turned(("which", "Select target spell or ability"), ("ask", "Change this 1 of 2 target: Marvin, Murderous Mimic (2/2) [tapped]?"), ("to", "Select two other target legendary creatures"),
                 ("ask", "Change this 2 of 2 target: Selvala, Heart of the Wilds (2/3) [tapped]?"), ("to", "Select two other target legendary creatures"))
    assert got[:2] == ["Ioreth of the Healing House", "yes"] and got[3] == "yes"
    assert {got[2], got[4]} == {"Tymna the Weaver", "Kraum, Ludevic's Opus"}         # ours, tapped from their attack


# F-243: a lock that shuts the mana of the opponent whose turn runs

def spent(_row, board, _me):
    for p in board["BlueFarm"]["battlefield"]:
        p["tapped"] = True


def test_a_lock_stays_while_the_player_whose_turn_runs_would_use_its_end_first():
    assert ask("lock-bounce")[0] == "no"                                           # Chrome Mox is up under Collector Ouphe, Gifts Ungiven on the stack
    assert ask("lock-target")[0] != "Collector Ouphe"


def test_it_goes_where_that_player_has_nothing_left_to_open():
    assert ask("lock-target", spent)[0] == "Collector Ouphe"


def test_and_at_the_end_of_that_turn():
    def end(row, _board, _me):
        row["step"] = row["observation"]["step"] = "END_TURN"
    assert ask("lock-target", end)[0] == "Collector Ouphe"
