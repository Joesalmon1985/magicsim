import importlib.util
import json
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("game_story", Path(__file__).parents[1] / "scripts" / "game_story.py")
gs = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gs)


def row(seat=0, seq=1, message="Play spells and abilities", *, player="Sisay", kind="GAME_SELECT", is_pass=False,
        pick="p1", choices=None, answers=(), source="competitive", rationale="why", ts="1", number=1):
    plan = {"strategy": {"name": "conserve", "answers": list(answers)}} if answers else {}
    return {"seat": seat, "game_seq": seq, "message": message, "player": player, "decision_type": kind, "ts": ts,
            "is_pass": is_pass, "decision": {"choice": pick}, "source": source, "rationale": rationale, "plan": plan,
            "legal": {"choices": choices or [{"id": "p1", "name": "Taiga", "action": "land"}]},
            "row": f"s{seat}:{number}", "turn": 1}


def event(seq, player="Sisay", message="Play spells and abilities", kind="decision"):
    return {"seq": seq, "type": kind, "player": player, "message": message}


def test_merge_is_in_engine_order_across_seats_and_keeps_unmatched_rows():
    events = [event(3, "Kinnan"), event(1), event(2, kind="game_action"), event(4, "BlueFarm")]
    rows = [row(1, 3, player="Kinnan"), row(0, 1), row(2, 2, player="RogThras", number=9)]
    timeline, orphans = gs.merge(events, rows)
    assert [(k, r and r["player"]) for k, _e, r in timeline] == [
        ("decision", "Sisay"), ("game_action", None), ("orphan", "RogThras"), ("decision", "Kinnan"), ("state", None)]
    assert [r["row"] for r in orphans] == ["s2:9"]


def test_merge_does_not_join_a_row_to_another_prompt_or_player():
    _t, orphans = gs.merge([event(1, "Sisay", "Pay {G}")], [row(0, 1), row(1, 1, "Pay {G}", player="Kinnan")])
    assert len(orphans) == 2


def test_merge_joins_rows_sharing_a_key_in_time_order():
    timeline, orphans = gs.merge([event(1)], [row(ts="2", number=2), row(ts="1", number=1)])
    assert [r["row"] for _k, _e, r in timeline] == ["s0:1", "s0:2"] and not orphans


def test_board_reading_splits_lands_counts_mana_and_prints_zones_only_on_change():
    state = {"players": [{"name": "Sisay", "life": 40, "library_size": 90,
                          "command_zone": [{"name": "Sisay, Weatherlight Captain"}],
                          "hand": [{"name": "Island"}, {"name": "Island"}],
                          "battlefield": [{"name": "Taiga", "tapped": True},
                                          {"name": "Birds of Paradise", "tapped": False, "power": 0, "toughness": 1,
                                           "summoning_sick": True}],
                          "graveyard": [{"name": "Worldly Tutor"}], "exile": []}]}
    rules = {"Taiga": ["{T}: Add {G}."], "Birds of Paradise": ["{T}: Add one mana of any color."]}
    shown = {}
    first = "\n".join(gs.board_lines(state, rules, shown, {"Taiga"}))
    assert "life 40" in first and "untapped mana permanents 1" in first
    assert "hand (2): 2x Island" in first
    assert "lands: Taiga (tapped)" in first
    assert "other permanents: Birds of Paradise (0/1, sick)" in first
    assert "graveyard now: Worldly Tutor" in first and "exile" not in first
    assert "graveyard now" not in "\n".join(gs.board_lines(state, rules, shown, {"Taiga"}))


def test_idle_pass_filter():
    swat = [{"id": "p2", "name": "Deflecting Swat", "action": "cast"}]
    assert gs.keep(row()) == "decision"
    assert gs.keep(row(is_pass=True, pick="no")) is None
    assert gs.keep(row(is_pass=True, pick="no", choices=swat, answers=["Deflecting Swat"])) == "held"
    # held by name but not castable now, or the engine offered nothing: an idle window
    assert gs.keep(row(is_pass=True, pick="no", answers=["Deflecting Swat"])) is None
    assert gs.keep(row(is_pass=True, pick="no", choices=swat, answers=["Deflecting Swat"], source="deterministic")) is None
    assert gs.keep(row(message="Pay {G}")) is None
    assert gs.keep(row(kind="GAME_TARGET", is_pass=True, message="Choose a target")) == "decision"


def test_repeats_collapse_a_loop_but_not_a_different_choice():
    out = []
    again = gs.Repeats(out)
    steps = [row(rationale="[win] committed win: tap (pool 1 of 4)", number=1),
             row(rationale="[win] committed win: tap (pool 2 of 4)", number=2)]
    assert [again.is_repeat(s, "") for s in steps] == [False, True]
    again.flush()
    assert "1 more steps" in out[-1] and "s0:2" in out[-1]
    assert not again.is_repeat(row(rationale="develop", number=3), "")


def test_refuses_the_human_folders(tmp_path):
    for name in ("human-goldfish", "human-race"):
        with pytest.raises(SystemExit):
            gs.game_dir(tmp_path / "runs" / name / "x")


def test_whole_story_from_a_small_game(tmp_path):
    folder = tmp_path / "game"
    (folder / "decisions").mkdir(parents=True)
    (folder / "privileged").mkdir()
    state = {"turn": 1, "step": "PRECOMBAT_MAIN", "active_player": "Sisay", "stack": [],
             "players": [{"name": "Sisay", "life": 40, "hand": [{"name": "Taiga"}], "battlefield": []}]}
    events = [{**event(1), "state": state},
              {"seq": 2, "type": "game_action", "message": "Sisay puts Taiga [1ab] from hand onto the Battlefield"}]
    record = {k: v for k, v in row().items() if k not in ("row", "plan")}
    record["plan"] = json.dumps({"controller": {"chose": "develop", "why": "no win"},
                                 "sisay_dev": {"next": "cast Magda"}})
    (folder / "decisions" / "seat0.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    (folder / "privileged" / "server_game_events.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    (folder / "game.json").write_text(json.dumps({"game_id": "g", "winner": "Sisay", "seats": [
        {"name": "Sisay", "decklist": ["1 Taiga"], "deck_path": "secret/path"}]}), encoding="utf-8")
    stats = gs.run(folder, tmp_path / "story.md")
    text = (tmp_path / "story.md").read_text(encoding="utf-8")
    assert stats["kept"] == 1 and stats["rows_without_event"] == 0
    assert "chose **Taiga [land]**" in text and "plan's next step: cast Magda" in text
    assert "> Sisay puts Taiga from hand onto the Battlefield (#2)" in text
    assert "secret/path" not in text
