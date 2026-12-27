"""Engine pieces do not attack into blockers that kill them (commander_lab/agents/csi/engine_guard.py, F-087).

Fixture: the recorded Kinnan decision of training round 7 (gf g04-a674 row 82; tests/fixtures/engine-attack-guard-r7.json):
Kinnan, Bonder Prodigy (2/2) was declared against Sisay, whose untapped Esper Sentinel 1/1 and Gran-Gran 1/2 kill her
in a double block (row 87)."""
import copy
import json
from pathlib import Path

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROW = json.loads((ROOT / "tests/fixtures/engine-attack-guard-r7.json").read_text(encoding="utf-8"))["a674-82"]
KINNAN = "Kinnan, Bonder Prodigy"


def _decide(row, cfg="csi-001-basic-goldfish.toml"):
    req = _replay(row)
    req.player_name = row["player"]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / cfg))
    cmd, decklist = deck_lines("kinnan")
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd),
                             decklist=decklist))
    return a.decide(req)


def _seat(row, name):
    return next(s for s in row["observation"]["board"] if s["name"] == name)


def test_recorded_attack_is_the_defect():
    assert ROW["decision"] == {"attackers": "p7"}


def _nobody_open():
    """The recorded row with Sisay's two creatures at every opponent: since round 24 she attacks a player whose creatures cannot kill her."""
    row = copy.deepcopy(ROW)
    theirs = [p for p in _seat(row, "Sisay")["battlefield"] if p.get("power") is not None]
    for s in row["observation"]["board"]:
        if not s.get("is_you") and s["name"] != "Sisay":
            s["battlefield"] += [dict(copy.deepcopy(p), id=f"{p['id']}-{s['name']}") for p in theirs]
    return row


def test_kinnan_is_not_sent_at_the_player_who_kills_her():
    d = _decide(copy.deepcopy(ROW))
    assert "engine guard: attack BlueFarm" in d.rationale, d.rationale


def test_kinnan_stays_home_against_a_killing_blocker():
    d = _decide(_nobody_open())
    assert d.params.get("attackers") in (None, "") and d.params.get("choice") == "no", d.params
    assert "stays home" in d.rationale


def test_kinnan_stays_home_in_the_interactive_pilot_too():
    d = _decide(_nobody_open(), "csi-001-basic.toml")
    assert d.params.get("attackers") in (None, ""), d.params


def test_empty_board_attack_is_still_declared():
    row = copy.deepcopy(ROW)
    for s in row["observation"]["board"]:
        if not s.get("is_you"):
            s["battlefield"] = [p for p in s["battlefield"] if p.get("power") is None]
    d = _decide(row)
    assert d.params == {"attackers": "p7"} or d.params.get("attackers") == "p7", (d.params, d.rationale)


def test_a_lethal_table_attack_still_declares_the_engine():
    row = copy.deepcopy(ROW)
    me = _seat(row, "Kinnan")
    kin = next(p for p in me["battlefield"] if p["name"] == KINNAN)
    for i in range(3):
        extra = dict(copy.deepcopy(kin), id=f"p9{i}", name="Hill Giant", summoning_sick=False)
        me["battlefield"].append(extra)
        row["legal"]["choices"].insert(1, {"name": "Hill Giant", "index": 5 + i, "choice_type": "attacker",
                                           "id": f"p9{i}", "power": "2", "toughness": "2"})
    for s in row["observation"]["board"]:
        if s["name"] == "Sisay":
            s["life"] = 1
        elif not s.get("is_you"):
            s["life"] = 2
            s["battlefield"] = [p for p in s["battlefield"] if p.get("power") is None]
    d = _decide(row)
    sent = set((d.params.get("attackers") or "").split(","))
    assert "all" in sent or "p7" in sent, (d.params, d.rationale)


def test_pieces_come_from_commanders_and_the_line_tables():
    from commander_lab.agents.csi.engine_guard import line_pieces
    pieces = line_pieces()
    for name in (KINNAN, "Derevi, Empyrial Tactician", "Emiel the Blessed", "Selvala, Heart of the Wilds",
                 "Bloom Tender", "The Unbeatable Squirrel Girl"):
        assert name in pieces, name
