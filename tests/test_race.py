import importlib.util
import json
import os
import random
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

from commander_lab import held_out
from commander_lab.cli import deck_to_pick
from commander_lab.xmage_local import prepare_client_profile

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("race", ROOT / "scripts" / "race.py")
race = importlib.util.module_from_spec(spec)
spec.loader.exec_module(race)


def test_your_deal_is_one_no_training_can_draw_and_none_comes_twice(tmp_path):
    first = race.new_seed(tmp_path, random.Random(5))
    assert first >= race.TRAINED_BELOW == 2 ** 31
    assert all(g < race.TRAINED_BELOW for g in held_out.tournament_deals(1761))
    configs = tmp_path / "human-race" / "configs"          # what an earlier launch leaves there, also when its game never began
    configs.mkdir(parents=True)
    (configs / "20261225-233000.json").write_text(json.dumps({"seed": first, "deck": "sisay"}), encoding="utf-8")
    got = race.new_seed(tmp_path, random.Random(5))
    assert got != first and got >= race.TRAINED_BELOW and race.used_seeds(tmp_path) == {first}


def table(deck: Path, tmp_path, interactive=True, mirror=True) -> dict:
    return tomllib.loads(race.config_text(deck, race.TRAINED_BELOW + 7, interactive, tmp_path, mirror))


def test_the_table_is_you_and_the_three_best_pilots_on_their_decks(tmp_path):
    for name, f in race.LAB.items():                       # the same three, whatever you bring
        for interactive in (True, False):
            cfg = table(ROOT / f, tmp_path, interactive)
            seats = {s["name"]: s for s in cfg["seats"]}
            assert set(seats) == {"Joe", "Hashaton", "Sisay", "Kinnan"} and seats["Joe"]["type"] == "human"
            assert Path(seats["Joe"]["deck"]).stem == name
            assert cfg["sim"]["seed"] == race.TRAINED_BELOW + 7 and cfg["game"]["engine_seed"] and cfg["perf"]["recording"] == "full"
            for s in seats.values():
                assert (ROOT / s["deck"]).exists()
                if s["name"] != "Joe":
                    assert Path(s["deck"]).stem == s["name"].lower()
                    assert (ROOT / s["agent_config"]).exists() and ("goldfish" in s["agent_config"]) != interactive


def test_the_pilots_play_with_the_settings_of_the_training_rounds():
    sys.path.insert(0, str(ROOT / "scripts"))
    from train_round import AGENT
    assert {n: f"configs/agents/{cfg}.toml" for n, _d, cfg in race.PILOTS} == {n: f for (mode, n), f in AGENT.items() if mode == "ia"}


def test_without_mirrors_the_next_best_pilot_plays_instead_of_your_deck(tmp_path):
    want = {"sisay": {"Hashaton", "Kinnan", "BlueFarm"}, "rogsi": {"Hashaton", "Sisay", "Kinnan"}}
    for name, others in want.items():
        copy = tmp_path / f"0 my {name}.txt"               # your own copy of the list counts as that deck
        copy.write_text((ROOT / race.LAB[name]).read_text(encoding="utf-8"), encoding="utf-8")
        assert {s["name"] for s in table(copy, tmp_path, mirror=False)["seats"]} == {"Joe", *others}


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / "Decks"
    d.mkdir()
    sisay = (ROOT / race.LAB["sisay"]).read_text(encoding="utf-8")
    for name, text in (("0 Sisay.dck", sisay), ("0 Sisay V2.dck", sisay.replace("1 Sol Ring", "1 Mind Stone")), ("B5.0 Ral V1.dck", "SB: 1 [MH3:1] Ral, Monsoon Mage\n1 [LEA:1] Island"),
                       ("B5.0 Ral V2.dck", "SB: 1 [MH3:1] Ral, Monsoon Mage\n2 [LEA:1] Mountain"), ("B3.0 Oloro V1.dck", "SB: 1 [C13:1] Oloro, Ageless Ascetic\n1 [LEA:1] Plains")):
        (d / name).write_text(text, encoding="utf-8")
    (d / "notes.pdf").write_text("no deck", encoding="utf-8")
    return d


def test_the_menu_is_the_six_and_your_own_cedh_lists_without_copies(folder):
    got = race.menu(folder)
    assert [n for n, _p, _w in got] == [*race.LAB, "0 Sisay V2", "B5.0 Ral V1", "B5.0 Ral V2"]
    assert dict((n, w) for n, _p, w in got)["rogsi"] == "Rograkh, Son of Rohgahh + Silas Renn, Seeker Adept"
    assert [n for n, _p, _w in race.menu(None)] == list(race.LAB)


def test_a_deck_by_its_name_or_a_part_of_it(folder):
    find = lambda text: race.find_deck(text, folder)
    assert find("Sisay") == ROOT / race.LAB["sisay"] and find("ral v2").name == "B5.0 Ral V2.dck" and find("oloro").name == "B3.0 Oloro V1.dck"
    assert find("0 sisay").name == "0 Sisay.dck" and find(str(folder / "B5.0 Ral V1.dck")).name == "B5.0 Ral V1.dck"
    with pytest.raises(ValueError, match="2 of your decks fit 'ral': B5.0 Ral V1, B5.0 Ral V2"):
        find("ral")
    with pytest.raises(ValueError, match="No deck is called 'najeela'"):
        find("najeela")


def test_asked_for_a_deck_you_may_answer_wrong_first(folder, monkeypatch, capsys):
    said = iter(["99", "", "ral", "8"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(said))
    assert race.ask(folder).name == "B5.0 Ral V1.dck"
    shown = capsys.readouterr().out
    assert " 7  0 Sisay V2" in shown and "2 of your decks fit 'ral'" in shown and "No deck is called '99'" in shown


def test_the_commands_he_types(folder, monkeypatch):
    calls = []
    monkeypatch.setattr(race, "my_folder", lambda: folder)
    monkeypatch.setattr(race, "ask", lambda _f: folder / "0 Sisay.dck")
    monkeypatch.setattr(race, "open_games", lambda: [])
    monkeypatch.setattr(race, "missing", lambda: None)
    monkeypatch.setattr(race, "play", lambda deck, interactive, run=None, mirror=True: calls.append((Path(deck).name, interactive, run, mirror)) or 0)
    for argv in ([], ["rogsi"], ["rogthras", "--interactive"], ["play", "Ral V2", "--no-mirror"], ["--goldfish"], ["deal", "tr-x-ia-seen-01", "Sisay"]):
        assert race.main(argv) == 0
    assert calls == [("0 Sisay.dck", True, None, True), ("rogsi.txt", True, None, True), ("rogthras.txt", True, None, True),
                     ("B5.0 Ral V2.dck", True, None, False), ("0 Sisay.dck", False, None, True), ("sisay", True, "tr-x-ia-seen-01", True)]
    assert race.main(["najeela"]) == 2 and len(calls) == 6


def test_no_second_game_beside_an_open_one_and_none_without_an_engine(folder, monkeypatch, capsys):
    monkeypatch.setattr(race, "my_folder", lambda: folder)
    monkeypatch.setattr(race, "play", lambda *a, **k: pytest.fail("a game began"))
    monkeypatch.setattr(race, "open_games", lambda: [4711])
    assert race.main(["sisay"]) == 2 and "open already (process 4711)" in capsys.readouterr().out
    monkeypatch.setattr(race, "open_games", lambda: [])
    monkeypatch.setattr(race, "missing", lambda: race._missing(folder))
    assert race.main(["sisay"]) == 2 and "can't find the game engine" in capsys.readouterr().out


race._missing = race.missing


def test_an_open_game_is_told_from_training_tests_and_itself():
    p = lambda pid, parent, line: dict(ProcessId=pid, ParentProcessId=parent, CommandLine=line)
    mine = [p(10, 1, r'"C:\x\python.exe" scripts\race.py'), p(11, 10, r'"C:\x\python.exe" scripts\race.py')]
    others = [p(20, 1, "python.exe -m commander_lab.pool --dir w1"), p(21, 1, "python.exe -m pytest tests/test_race.py"),
              p(22, 1, r"python.exe scripts\race.py review"), p(23, 1, "python.exe -m commander_lab sim --config x"), p(24, 1, None)]
    assert race.open_games(mine + others, me=11) == []
    games = [p(30, 1, r'"C:\y\python.exe" scripts\race.py rogsi'), p(31, 1, "python.exe -m commander_lab play --config x"), p(32, 1, "python scripts/human_goldfish.py")]
    assert race.open_games(mine + others + games, me=11) == [30, 31, 32]


def test_an_error_is_told_in_a_sentence(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(race, "OUT", tmp_path)
    assert race.safely(lambda: 1 / 0) == 1 and race.safely(lambda: 0) == 0
    shown = capsys.readouterr().out
    assert "stopped with an error: division by zero" in shown and "Traceback" not in shown
    assert "ZeroDivisionError" in (tmp_path / "last-error.txt").read_text(encoding="utf-8")


def test_a_folder_with_patch_classes_plays_with_them_and_one_without_as_before(tmp_path, monkeypatch):
    name = "COMMANDER_LAB_PATCH_CLASSES"
    monkeypatch.setenv(name, "")
    monkeypatch.delenv(name)
    race.use_patch(tmp_path)
    assert name not in os.environ
    (tmp_path / race.PATCH).mkdir(parents=True)
    race.use_patch(tmp_path)
    assert Path(os.environ[name]) == (tmp_path / race.PATCH).resolve()


def test_the_window_opens_at_the_deck_you_chose(tmp_path):
    (tmp_path / "decks").mkdir()
    made = tmp_path / "decks" / "rogsi.resolved.dck"
    made.write_text("NAME:rogsi", encoding="utf-8")
    pick = deck_to_pick(made, tmp_path)
    assert pick == tmp_path / "your-deck" / "rogsi.dck" and [p.name for p in pick.parent.iterdir()] == ["rogsi.dck"]
    prepare_client_profile(None, tmp_path, 33200, "Joe", private_dir=tmp_path / "private", deck_folder=pick.parent)
    line = next(x for x in (tmp_path / "client-prefs.properties").read_text(encoding="latin-1").splitlines() if "lastDeckFolder" in x)
    assert line.split("=", 1)[1].replace("\\\\", "\\") == str(pick.parent)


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


def test_a_closed_game_takes_its_programs_with_it():
    """The parent is killed without a chance to clean up, as when its window is closed; what it started must be gone."""
    if os.name != "nt":
        return
    code = ("import subprocess, sys, time; sys.path.insert(0, 'scripts'); import race; assert race.end_with_me();"
            "c = subprocess.Popen([sys.executable, '-c', 'import time; print(1, flush=True); time.sleep(60)'], stdout=subprocess.PIPE,"
            " creationflags=subprocess.CREATE_NEW_PROCESS_GROUP); c.stdout.readline(); print(c.pid, flush=True); time.sleep(60)")
    parent = subprocess.Popen([sys._base_executable, "-c", code], cwd=race.ROOT, stdout=subprocess.PIPE, text=True)
    child = int(parent.stdout.readline())
    assert running(child)
    parent.kill()
    parent.wait()
    for _ in range(50):
        if not running(child):
            return
        time.sleep(0.1)
    raise AssertionError("the child outlived its game")


def running(pid: int) -> bool:
    return f'"{pid}"' in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout


def test_each_game_has_a_server_port_of_its_own():
    ports = {race.own_port(random.Random(i)) for i in range(200)}
    assert len(ports) == 30 and 33171 not in ports and max(ports) < 34000
