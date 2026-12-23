import importlib.util
import json
import random
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("race", ROOT / "scripts" / "race.py")
race = importlib.util.module_from_spec(spec)
spec.loader.exec_module(race)


def test_the_seed_is_one_no_recorded_game_used(tmp_path):
    first = random.Random(5).randrange(10 ** 8, 2 ** 31 - 1)
    (tmp_path / "tr-x").mkdir()
    (tmp_path / "tr-x" / "manifest.json").write_text(json.dumps({"cells": [{"game_seed": first}]}), encoding="utf-8")
    got = race.new_seed(tmp_path, random.Random(5))
    assert got != first and got not in race.used_seeds(tmp_path)


def test_the_table_is_you_and_the_three_fastest_pilots_racing(tmp_path):
    for interactive in (False, True):
        cfg = tomllib.loads(race.config_text("rogthras", 123456789, interactive, tmp_path))
        seats = {s["name"]: s for s in cfg["seats"]}
        assert set(seats) == {"Joe", "Kinnan", "BlueFarm", "Sisay"} and seats["Joe"]["type"] == "human"
        assert cfg["sim"]["seed"] == 123456789 and cfg["game"]["engine_seed"] and cfg["perf"]["recording"] == "full"
        for s in seats.values():
            assert (ROOT / s["deck"]).exists()
            if s["name"] != "Joe":
                assert (ROOT / s["agent_config"]).exists() and ("goldfish" in s["agent_config"]) != interactive


def test_nobody_plays_your_deck_against_you(tmp_path):
    for deck in race.DECKS:
        cfg = tomllib.loads(race.config_text(deck, 123456789, True, tmp_path))
        decks = [s["deck"] for s in cfg["seats"]]
        assert len(decks) == len(set(decks)) == 4 and [s["deck"] for s in cfg["seats"] if s["type"] == "human"][0].endswith(f"{deck}.txt")


def test_a_recorded_deal_again_with_you_in_one_seat(tmp_path):
    order = ["Sisay", "BlueFarm", "Hashaton", "RogThras"]
    for run, gold in (("tr-x-ia-seen-01", False), ("tr-x-gf-seen-01", True)):
        g = tmp_path / run / "2026-g01"
        g.mkdir(parents=True)
        (g / "game.json").write_text(json.dumps({"game_seed": 123456789, "seats": [{"name": n} for n in order], "winner": "RogThras"}), encoding="utf-8")
        text, seed = race.deal_text(run, "sisay", tmp_path, tmp_path)
        cfg = tomllib.loads(text)
        assert seed == cfg["sim"]["seed"] == 123456789 and cfg["game"]["engine_seed"]
        assert [s["name"] for s in cfg["seats"]] == ["Joe", "BlueFarm", "Hashaton", "RogThras"]
        assert cfg["seats"][0]["type"] == "human" and cfg["seats"][0]["deck"].endswith("sisay.txt") and "RogThras wins" not in text
        for s in cfg["seats"]:
            assert (ROOT / s["deck"]).exists()
        assert all((ROOT / s["agent_config"]).exists() and ("goldfish" in s["agent_config"]) == gold for s in cfg["seats"][1:])


def test_the_next_players_first_moves_leave_the_turn_before():
    got = race.split_late(["Joe attacks Kinnan", "Kinnan loses 2 life", "Kinnan puts Command Tower from hand", "Kinnan casts Sol Ring"], "Joe", "Kinnan")
    assert got == (["Joe attacks Kinnan", "Kinnan loses 2 life"], ["Kinnan puts Command Tower from hand", "Kinnan casts Sol Ring"])
    assert race.split_late(["Kinnan casts Sol Ring", "**you passed priority**"], "Joe", "Kinnan")[1] == []


def _game(tmp_path):
    g = tmp_path / "play-1" / "20261222-000000-g01-aaaa"
    (g / "privileged").mkdir(parents=True)
    seats = [dict(name="Joe", commander="Thrasios"), dict(name="Kinnan", commander="Kinnan")]
    (g / "game.json").write_text(json.dumps(dict(winner="Kinnan", turns=2, seats=seats)), encoding="utf-8")
    st = lambda who: dict(active_player=who, players=[dict(name="Joe", life=40, hand=["Sol Ring"], battlefield=[]), dict(name="Kinnan", life=40)])
    ev = [dict(seq=1, type="decision", query_type="ASK", player="Joe", message="Mulligan?", response=dict(type="boolean", value=False)),
          dict(seq=2, type="turn_change", turn=1),
          dict(seq=3, type="decision", query_type="SELECT", player="Joe", message="Play spells and abilities",
               response=dict(type="uuid", id="p1", name="Sol Ring"), state=st("Joe")),
          dict(seq=4, type="game_action", message="<b>Joe</b> casts Sol Ring"),
          dict(seq=5, type="decision", query_type="SELECT", player="Joe", message="x", response=dict(type="boolean", value=False), state=st("Joe")),
          dict(seq=6, type="game_action", message="Kinnan casts Birds"),
          dict(seq=7, type="turn_change", turn=2),
          dict(seq=8, type="decision", query_type="SELECT", player="Joe", message="x", response=dict(type="boolean", value=False), state=st("Kinnan"))]
    (g / "privileged" / "server_game_events.jsonl").write_text("\n".join(map(json.dumps, ev)) + '\n{"cut', encoding="utf-8")
    clock = [dict(ts=f"2026-12-22T12:00:0{i}.1234567-08:00", game_seq=i) for i in range(1, 9)]
    (g / "privileged" / "game_events.jsonl").write_text("\n".join(map(json.dumps, clock)), encoding="utf-8")
    (g / "notes.jsonl").write_text(json.dumps(dict(ts="2026-12-22T20:00:04.500000+00:00", text="should have waited")), encoding="utf-8")
    return g


def test_the_review_numbers_your_moves_and_places_your_note(tmp_path):
    text = race.write_review(_game(tmp_path)).read_text(encoding="utf-8")
    assert "`0.1` **Mulligan?: no**" in text and "Your hand: Sol Ring" in text
    assert "`1.1` **you play or use Sol Ring**" in text and "`1.2` Joe casts Sol Ring" in text
    assert "`1.3` 📝 your note: should have waited" in text
    assert text.index("## Turn 2: Kinnan") < text.index("Kinnan casts Birds")


def test_typed_lines_are_kept_with_the_time(tmp_path):
    race.take_notes(tmp_path / "n.jsonl", ["why no Force here?\n", "\n"])
    got = race.rows(tmp_path / "n.jsonl")
    assert len(got) == 1 and got[0]["text"] == "why no Force here?" and got[0]["ts"].endswith("+00:00")
