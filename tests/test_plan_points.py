"""The training lines (csi/plan_point.py) hold what the seat saw and nothing else: brief v9 section 6, D-control.md section 5. One recorded game of round 22
(ia-fresh-10, eight turns) goes through the engine's message, build_request, the pilot and the builder again."""

import json
import sys
import zipfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from plan_points import add_labels, points_of  # noqa: E402

from commander_lab.agents.csi import plan_point  # noqa: E402
from commander_lab.audit import audit_plan_points  # noqa: E402
from commander_lab.decisions import build_request  # noqa: E402

MARK = "Zzyzx Marker"
SEAT = 2            # Kinnan: the card model, set-ups, a clock


@pytest.fixture(scope="module")
def game(tmp_path_factory):
    to = tmp_path_factory.mktemp("game")
    with zipfile.ZipFile(ROOT / "tests/fixtures/plan-points-game.zip") as z:
        z.extractall(to)
    return to


@pytest.fixture(autouse=True)
def replayed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def through_the_engine(hands, library, extra, face_down="Forest", game_id="g"):
    """A change for points_of: the prompt as a raw engine message with more in it than the seat may see, read by build_request again."""
    def change(row, req):
        raw = deepcopy(row["observation"]) | {k: v for k, v in row["legal"].items()} | deepcopy(extra)
        raw |= {"context": row["context"], "action_type": row["decision_type"], "message": row["message"], "game_seq": row.get("game_seq")}
        for p in raw.get("board") or []:
            p["library"] = list(library)
            if not p.get("is_you"):
                p["hand"] = [{"name": n, "id": f"h{i}"} for i, n in enumerate(hands)]
            p["exile"] = [*(p.get("exile") or []), {"name": f"Face Down: {face_down}", "id": "p9999"}]
        return build_request(raw, game_id=game_id, seat=row["seat"], player_name=row["player"], seq=req.seq, last_board=None)
    return change


@pytest.fixture(scope="module")
def plain(game):
    import os
    os.environ["COMMANDER_LAB_DETERMINISTIC"] = "1"
    return points_of(game, SEAT)


def test_a_line_names_every_legal_choice_and_the_one_taken(game, plain):
    assert len(plain) >= 10
    rows = [json.loads(x) for x in (game / f"decisions/seat{SEAT}.jsonl").read_text(encoding="utf-8").splitlines()]
    for k, line in plain:
        legal = rows[k - 1]["legal"]["choices"]
        assert [o["name"] for o in line["options"][:len(legal)]] == [c["name"] for c in legal] and line["options"][-1]["action"] == "pass"
        assert all(set(plan_point.OPTION) <= set(o) for o in line["options"])
        took = rows[k - 1]["decision"]["choice"]
        name = next((c["name"] for c in legal if c["id"] == took), None)
        assert line["options"][line["chosen"]]["name"] == name and (line["options"][line["chosen"]]["action"] == "pass") is (took == "no")
        assert line["label"] is None and len(line["posture"]) == 11
    assert any(o["value"] is not None for _k, line in plain for o in line["options"]) and any(o["value"] is None for _k, line in plain for o in line["options"])


def test_poison_in_what_the_seat_may_not_see_never_reaches_a_line(game):
    extra = {k: MARK for k in ("next_observation", "winner", "game_seed", "privileged", "recent_chat", "note", "stop_reason")}
    lines = points_of(game, SEAT, through_the_engine([MARK], [MARK], extra, face_down=MARK, game_id=MARK))
    assert lines
    assert not [k for k, line in lines if MARK.lower() in plan_point.dumps(line).lower()]


def test_the_same_view_gives_the_same_line_whatever_is_hidden(game):
    """The proof: what differs lies in hands, library, seed, winner, the future and the game's name; pilot, values and line do not."""
    a = points_of(game, SEAT, through_the_engine(["Force of Will", "Thassa's Oracle"], ["Island", "Swamp"], {"game_seed": 1, "winner": "Kinnan"}, "Forest", "one"))
    b = points_of(game, SEAT, through_the_engine(["Pact of Negation"], ["Swamp", "Island"], {"game_seed": 2, "winner": "BlueFarm", "next_observation": {"x": 1}},
                                                 "Basalt Monolith", "two"))
    assert [k for k, _x in a] == [k for k, _x in b]
    for (_k, x), (_j, y) in zip(a, b):
        assert plan_point.dumps(plan_point.inputs(x)) == plan_point.dumps(plan_point.inputs(y))
        assert x["point"] != y["point"]


@pytest.mark.parametrize("seat", range(4))
def test_every_card_of_an_opponent_lay_open(game, seat):
    points = points_of(game, seat)
    got = audit_plan_points(game, seat, points)
    assert got["points"] and got["cards"] > 40 and not got["violations"], got["violations"][:3]


def test_the_audit_finds_a_shared_staple_from_a_hidden_hand(game, plain):
    meta = json.loads((game / "game.json").read_text(encoding="utf-8"))
    own = " ".join(meta["seats"][SEAT]["decklist"])
    first = next(json.loads(x) for x in (game / "privileged/game_events.jsonl").read_text(encoding="utf-8").splitlines() if '"state_snapshot"' in x)
    shared = [(p["name"], c["name"]) for p in first["players"] if p["name"] != meta["seats"][SEAT]["name"] for c in p["hand"] if c["name"] in own]
    assert shared, "the fixture holds a card that both lists run"
    caught = 0
    for _who, card in shared:
        k, line = deepcopy(plain[0])
        line["state"]["opponents"][0]["shown"] = [card]
        caught += bool(audit_plan_points(game, SEAT, [(k, line)])["violations"])
    assert caught


def test_a_target_has_its_name_and_nothing_else():
    table = plan_point._Table(NS(observation={"board": [{"name": "Us", "is_you": True}, {"name": "RogSi"}]}, player_name="Us"), None)
    for text, name in (("Silas Renn, Seeker Adept (2/2) [tapped] (RogSi's)", "Silas Renn, Seeker Adept"), ("Breeding Pool (yours)", "Breeding Pool"),
                       ("Forest [tapped] (RogThras's)", "Forest"), ("Thassa's Oracle", "Thassa's Oracle"), ("Face Down: Island", "face down"), ("Unknown (03ef5ed5)", "unknown")):
        assert table.target({"name": text}) == {"name": name}
    assert table.target({"name": "Us (you)"}) == {"seat": 0} and table.target({"name": "RogSi"}) == {"seat": 1}


def test_deals_are_kept_apart_not_lines():
    decks = [{"deck_name": n} for n in ("a", "b", "c", "d")]
    sides = {s: plan_point.split({"game_seed": s, "seats": decks, "run_id": "tr-r22-ia-seen-01"}) for s in range(300)}
    assert all(plan_point.split({"game_seed": s, "seats": decks[::-1], "run_id": "tr-r30", "winner_seat": 3}) == x for s, x in sides.items())
    assert 30 < sum(x == "held" for x in sides.values()) < 95


def test_the_outcome_is_told_apart_from_the_inputs(game, plain):
    meta = json.loads((game / "game.json").read_text(encoding="utf-8"))
    rows = [json.loads(x) for x in (game / f"decisions/seat{SEAT}.jsonl").read_text(encoding="utf-8").splitlines()]
    k, line = plain[0]
    got = plan_point.label(rows, k - 1, meta, SEAT, line["intention"])
    assert got["won"] is (meta["winner_seat"] == SEAT) and got["game_turn"] == meta["turns"] and got["carried_out"] is True
    assert not {"label", "point"} & set(plan_point.inputs(line | {"label": got}))


def test_the_outcome_says_undone_and_aimed_otherwise():
    def row(seq, **more):
        return {"player": "Us", "turn": 3, "active_player": "Us", "decision_type": "GAME_SELECT", "decision": {"choice": "p1"}, "observation": {}, **more}
    meta = {"winner_seat": 1, "turns": 9, "status": "completed"}
    told = {"card": "Snap", "target": "Kinnan"}
    undone = [row(1), row(2, observation={"cancelled": {"id": "p1", "reason": "no mana source left"}})]
    assert plan_point.label(undone, 0, meta, 1, told)["carried_out"] is False
    target = {"decision_type": "GAME_TARGET", "legal": {"choices": [{"id": "a", "name": "Kinnan"}, {"id": "b", "name": "Sisay"}]}}
    assert plan_point.label([row(1), row(2, decision={"choice": "a"}, **target)], 0, meta, 1, told)["target_as_meant"] is True
    other = plan_point.label([row(1), row(2, decision={"choice": "b"}, **target, plan=json.dumps({"intent": [{"for": "Snap", "replanned": "it has left"}]}))],
                             0, meta, 0, told)
    assert other["target_as_meant"] is False and other["replanned_because"] == "it has left" and other["won"] is False and other["win_turn"] is None


def test_a_game_that_writes_its_own_lines_is_labelled_after_it(game, plain, tmp_path):
    import shutil
    to = tmp_path / "g"
    shutil.copytree(game, to)
    kept = plan_point.Points()
    for k, line in plain[:3]:
        kept.last = deepcopy(line)
        kept.write(to, SEAT, k)
    kept.write(to, SEAT, 99)                    # no planning point: nothing is written
    assert add_labels(to) == 3
    lines = [json.loads(x) for x in (to / f"training/seat{SEAT}.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 3 and all(x["label"]["status"] == "completed" for x in lines)
    assert [plan_point.inputs(x) for x in lines] == [plan_point.inputs(json.loads(plan_point.dumps(line))) for _k, line in plain[:3]]


def test_off_in_play(monkeypatch):
    monkeypatch.delenv(plan_point.VARIABLE, raising=False)
    assert not plan_point.wanted()
