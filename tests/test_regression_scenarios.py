"""The library of gameplay scenarios (scenarios/regression): every file is complete, the recorded prompts among them are put to today's pilots, and the
runner counts honestly: what was not run is no pass, and what passed before and fails now stands out."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import scenario_facts as F  # noqa: E402
import scenario_rows as R  # noqa: E402
import scenario_suite as S  # noqa: E402

FILES = sorted((ROOT / "scenarios" / "regression").glob("*.toml"))
ROWS = [c for c in S.library() if c["kind"] == "row"]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_a_scenario_file_is_complete(path):
    from failures import CAPABILITIES
    sc = S.read(path)
    assert S.problems(sc) == [] and sc["id"] == path.stem and sc["capability"] in CAPABILITIES
    known = {e["id"] for e in json.loads((ROOT / "data/training/failures.json").read_text(encoding="utf-8"))["failures"]}
    assert sc["failure"] in known
    ids = [c["id"] for c in S.expand(sc)]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("case", ROWS, ids=lambda c: c["id"])
def test_a_recorded_moment(case, monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    result, why = R.judge(case)
    if result == "FAIL" and case.get("open"):
        pytest.xfail(f"{case['open']}: {why}")
    if result == "NOT RUN":
        pytest.skip(why)
    assert result == "PASS", why


# ---- the runner ------------------------------------------------------------------------------------------------------------------------

def _case(**k):
    return {"id": "a", "deck": "kinnan", "kind": "row", "capability": "x"} | k


def test_not_run_is_no_pass():
    rows = S.settle([_case(), _case(id="b"), _case(id="c")], {"a": ("PASS", ""), "b": ("NOT RUN", "no engine")}, {})
    assert [r["result"] for r in rows] == ["PASS", "NOT RUN", "NOT RUN"]
    assert S.table(rows).startswith("**1 of 1 run passed**, 0 failed, 0 open (known), 2 NOT RUN")


def test_an_open_scenario_that_passed_before_is_a_regression():
    past = {"a": {"last": "PASS", "passed": "abc1234"}}
    (row,) = S.settle([_case(open="known")], {"a": ("FAIL", "no")}, past)
    assert row["result"] == "FAIL" and "REGRESSION: passed on abc1234" in S.table([row])
    (row,) = S.settle([_case(open="known")], {"a": ("FAIL", "no")}, {})
    assert row["result"] == "OPEN"
    (row,) = S.settle([_case(open="known")], {"a": ("PASS", "")}, {})
    assert "take the open mark away" in row["note"]


def test_only_changed_results_are_noted(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "HISTORY", tmp_path / "history.jsonl")
    cases, raw = [_case(), _case(id="b")], {"a": ("PASS", ""), "b": ("NOT RUN", "")}
    assert S.record(S.settle(cases, raw, S.history())) == 1
    assert S.record(S.settle(cases, raw, S.history())) == 0
    S.record(S.settle(cases, {"a": ("FAIL", "x")}, S.history()))
    assert S.history()["a"]["last"] == "FAIL" and S.history()["a"]["passed"] and "b" not in S.history()


def test_a_variation_says_only_what_differs():
    sc = _case(kind="position", open="known", position={"Kinnan": {"battlefield": ["Forest", "Island"], "tapped": ["Island"]}}, result={"won": "Kinnan"},
               variation=[{"id": "v", "change": {"Kinnan": {"battlefield_remove": ["Island"], "hand_add": ["Island"], "life": 3}}}])
    base, v = S.expand(sc)
    assert v["id"] == "a/v" and "open" not in v and v["result"] == {"won": "Kinnan"}
    assert v["position"]["Kinnan"] == {"battlefield": ["Forest"], "tapped": [], "hand": ["Island"], "life": 3}
    assert base["position"]["Kinnan"]["battlefield"] == ["Forest", "Island"]


def test_a_change_that_changes_nothing_is_an_error():
    row = {"observation": {"board": [{"name": "Kinnan", "is_you": True, "battlefield": [], "hand": []}]}, "legal": {"choices": []}, "decision_type": "GAME_SELECT"}
    with pytest.raises(AssertionError):
        R.change(row, {"Kinnan": {"tap": ["Forest"]}})


# ---- what happened -------------------------------------------------------------------------------------------------------------------

LOG = ["RogSi casts Rite of Flame [aaa] from hand", "RogSi casts Mental Misstep [bbb] targeting Rite of Flame [aaa] from hand",
       "Rite of Flame [aaa] is countered by Mental Misstep [bbb]", "Kinnan casts Kinnan, Bonder Prodigy [ccc] from command",
       "BlueFarm casts Red Elemental Blast [ddd] targeting Kinnan, Bonder Prodigy [ccc] from hand",
       "Kinnan puts Kinnan, Bonder Prodigy [ccc] from stack onto the Battlefield", "RogSi attacks Kinnan with 2 creatures", "Kinnan has lost the game."]


def _game(tmp_path):
    p = tmp_path / "privileged"
    p.mkdir()
    rows = [{"seq": i, "type": "game_action", "message": m} for i, m in enumerate(LOG)]
    rows.append({"seq": 99, "type": "game_end", "winner": "RogSi", "life_totals": {"RogSi": 7, "Kinnan": 0},
                 "state": {"players": [{"name": "RogSi", "life": 7, "battlefield": [{"name": "Badlands"}], "hand": [{"name": "Dispel"}]}]}})
    (p / "server_game_events.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    return tmp_path


def test_what_happened_is_read_from_the_log(tmp_path):
    f = F.facts(_game(tmp_path))
    yes = {"won": "RogSi", "countered_own": ["RogSi"], "countered": ["RogSi: Rite of Flame"], "resolved": ["Kinnan, Bonder Prodigy"], "not_alive": ["Kinnan"],
           "cast_at": ["Red Elemental Blast -> Kinnan, Bonder Prodigy"], "attacked": ["RogSi -> Kinnan"], "life_min": {"RogSi": 7},
           "on_battlefield": ["RogSi: Badlands"], "in_hand": ["Dispel"], "had": ["Dispel"], "times_max": {"Mental Misstep": 1}}
    assert F.failed(f, yes) == []
    no = {"won": "Kinnan", "not_countered_own": ["RogSi"], "not_countered": ["Rite of Flame"], "not_resolved": ["Kinnan, Bonder Prodigy"], "alive": ["Kinnan"],
          "life_min": {"Kinnan": 1}, "cast": ["Kinnan: Rite of Flame"], "times_max": {"RogSi: Mental Misstep": 0}}
    assert [len(F.failed(f, {k: v})) for k, v in no.items()] == [1] * len(no)
    with pytest.raises(ValueError):
        F.failed(f, {"winner": "RogSi"})


def test_a_card_put_on_top_and_shuffled_away():
    turns = [(1, 5, "BlueFarm"), (9, 6, "RogSi"), (20, 9, "BlueFarm")]
    f = {"topped": [{"seq": 3, "who": "BlueFarm"}], "turns": turns, "shuffled": [{"seq": 5, "who": "RogSi"}, {"seq": 22, "who": "BlueFarm"}]}
    assert F.failed(f, {"topped": ["BlueFarm"], "top_kept": ["BlueFarm"]}) == []
    f["shuffled"].append({"seq": 8, "who": "BlueFarm"})
    assert F.failed(f, {"top_kept": ["BlueFarm"]}) and not F.failed(f, {"not_top_kept": ["BlueFarm"]})
    assert F.failed(f, {"top_kept": ["RogSi"]})                                   # no card on top: nothing was kept
    assert not F.failed(f, {"any_of": [{"topped": ["RogSi"]}, {"topped": ["BlueFarm"]}]}) and F.failed(f, {"any_of": [{"topped": ["RogSi"]}]})


def test_the_end_of_a_game_that_was_cut_off_does_not_count(tmp_path):
    f = F.facts(_game(tmp_path), until=7)
    assert f["winner"] is None and F.failed(f, {"alive": ["Kinnan", "RogSi"]}) == []


def test_a_situation_that_did_not_come_about_is_not_run(tmp_path):
    game = _game(tmp_path)
    assert F.verdict(game, {"needs": {"attacked": ["RogSi -> BlueFarm"]}, "result": {"won": "RogSi"}})[0] == "NOT RUN"
    assert F.verdict(game, {"result": {"won": "RogSi"}})[0] == "PASS"
    assert F.verdict(game, {"result": {"countered_own": ["RogSi"]}}, since=5)[0] == "FAIL"        # before the moment does not count


# ---- positions -----------------------------------------------------------------------------------------------------------------------------

def test_every_position_gets_a_table_with_the_seats_it_names(tmp_path):
    import tomllib

    import line_bench as lb
    cases = [c for c in S.library() if c["kind"] == "position"]
    cases.append({"id": "t", "deck": "hashaton", "pilots": ["RogSi"], "position": {"Hashaton": {"life": 4}, "RogSi": {"life": 18}}, "expect": "lose_not"})
    for i, c in enumerate(cases):
        c["id"] = c["id"].replace("/", "--")
        pilots = tuple(c.get("pilots") or ())
        cfg = lb.bench_config(c["deck"], [c], tmp_path / str(i), lb.agent_of(c["deck"], c.get("mode", "ia") == "ia"), "full", pilots=pilots, turns=c.get("turns") or 0)
        doc = tomllib.loads(cfg.read_text(encoding="utf-8"))
        kind = {s["name"]: s["type"] for s in doc["seats"]}
        assert len(kind) == 4 and set(c["position"]) <= set(kind) and {n for n, k in kind.items() if k == "competitive"} == {lb.PILOT[c["deck"]], *pilots}
        assert lb.playable([c], c["deck"]) == [c]


def test_an_older_board_keeps_its_table():
    import line_bench as lb
    text = (ROOT / "configs/cedh/goldfish-kinnan.toml").read_text(encoding="utf-8")
    assert lb.seat_table(text, "kinnan", [{"position": {"Kinnan": {}, "Sisay": {}}}], ()) == text


@pytest.mark.parametrize(("line", "what"), [
    (r"C:\x\.venv\Scripts\python.exe -m commander_lab play --config a.toml", "a person's game"),
    (r'"C:\x\python.exe" scripts\race.py --deck kinnan', "a person's game"), ("python scripts/train_round.py tr-r19", "a round"),
    ("python -m pytest -q tests/test_hash_race.py tests/test_train_round.py", ""), ("python -m commander_lab sim --games 1", "")])
def test_what_keeps_the_engine_from_being_started(line, what):
    assert S.of_games(line) == what


def test_rows_run_in_small_processes_of_one_deck():
    cases = [{"id": f"{d}{i}", "deck": d} for i in range(15) for d in ("sisay", "kinnan")]
    b = S.batches(cases)
    assert [len(x) for x in b] == [12, 3, 12, 3] and all(len({c["deck"] for c in x}) == 1 for x in b) and sorted(c["id"] for x in b for c in x) == sorted(c["id"] for c in cases)


def test_no_held_out_deal_and_no_persons_game_becomes_a_scenario(tmp_path):
    from commander_lab.held_out import HeldOut, refuse, refuse_run, register, tournament_deals
    seat = tmp_path / "decisions" / "seat0.jsonl"
    seat.parent.mkdir()
    seat.write_text("not to be read", encoding="utf-8")
    meta = {"run_id": "tr-r99-ia-fresh-01", "game_seed": tournament_deals(1762)[7], "app_version": "x", "seats": []}
    (tmp_path / "game.json").write_text(json.dumps(meta), encoding="utf-8")
    if any(1762 in r.seeds and not r.spent for r in register()):
        with pytest.raises(HeldOut):
            R.take(tmp_path, 0, [1])
    human = tmp_path / "human-1" / "game"                     # refused by its name alone: there is no game.json to open
    with pytest.raises(HeldOut):
        R.take(human, 0, [1])
    for p in sorted((S.LIB / "rows").glob("*.json")):          # and what is in the library already
        doc = json.loads(p.read_text(encoding="utf-8"))
        refuse([doc["game_seed"]], p.name)
        refuse_run(doc["run"], p.name)
    for c in S.library():
        refuse_run(c["source"]["round"], c["id"])


def test_a_commander_put_on_the_board_leaves_the_command_zone():
    row = R.load("sis-fetch-colour")["prompts"]["17"]
    who = "Sisay, Weatherlight Captain"
    me = next(p for p in R.change(row, {"Sisay": {"battlefield_add": [who]}})["observation"]["board"] if p.get("is_you"))
    assert not me.get("commanders") and [c["name"] for c in me["battlefield"]] == [who]
    assert next(p for p in row["observation"]["board"] if p.get("is_you"))["commanders"] == [who]
