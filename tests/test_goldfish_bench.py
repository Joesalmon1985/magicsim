"""The absolute goldfish benchmark covers all six decks: a config each, the pilot the rounds use, own winning turns."""
import base64
import random
import sys
import tomllib
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import gate_compare as gc  # noqa: E402
import goldfish_gate as gg  # noqa: E402
import train_round as tr  # noqa: E402


@pytest.mark.parametrize("deck", gg.SIX)
def test_each_deck_has_a_fixed_goldfish_game(deck, tmp_path):
    out = gg.gate_config(deck, tmp_path / f"{deck}.toml", 10, 6000, gg.BENCH_GAMES, "csi-goldfish")
    seats = tomllib.loads(out.read_text(encoding="utf-8"))["seats"]
    assert sorted(s["type"] for s in seats) == ["competitive", "inert", "inert", "inert"]
    pilot = next(s for s in seats if s["type"] == "competitive")
    assert pilot["name"] == gg.PILOT[deck] and pilot["agent_config"] == tr.AGENT[("gf", gg.PILOT[deck])]
    assert gg.SEEDS[deck] and len(set(gg.SEEDS.values())) == 6


def test_the_deals_are_fixed_and_every_seat_is_used_three_times():
    cells = gg.bench_cells(list(gg.SIX))
    assert cells == gg.bench_cells(list(gg.SIX)) and len({c["game_seed"] for c in cells}) == 72
    for deck in gg.SIX:
        mine = [c for c in cells if c["deck"] == deck]
        assert Counter(c["seat_names"].index(c["pilot"]) for c in mine) == {0: 3, 1: 3, 2: 3, 3: 3}
    rng = random.Random(7500)                                   # the rule of docs/cedh/seeds.md
    assert [c["game_seed"] for c in cells if c["deck"] == "rogsi"] == [rng.randrange(2**31) for _ in range(12)]


@pytest.mark.parametrize("deck", gg.SIX)
def test_a_cell_is_played_by_the_rounds_goldfish_pilot(deck, tmp_path):
    from commander_lab.config import load_config
    cell = gg.bench_cells([deck])[1]
    (tmp_path / "c.toml").write_text(gg.bench_config(cell, 10, tmp_path), encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    assert [s.name for s in cfg.seats] == cell["seat_names"] and cfg.game.max_turns == 40 and cfg.sim.output_dir == tmp_path.resolve()
    assert Counter(s.type for s in cfg.seats) == {"inert": 3, "competitive": 1} and not cfg.sim.rotate_seats
    pilot = next(s for s in cfg.seats if s.type == "competitive")
    assert pilot.name == gg.PILOT[deck] and Path(pilot.agent_config).samefile(ROOT / tr.AGENT[("gf", pilot.name)])


def test_a_worker_stays_with_the_table_its_engine_is_set_up_for():
    cells = [{"id": "a", "seat_names": ["X", "Y"]}, {"id": "b", "seat_names": ["X", "Z"]}, {"id": "c", "seat_names": ["Y", "X"]}]
    secs = {"a": 5.0, "b": 90.0, "c": 40.0}
    assert gg.next_cell(cells, None, secs)["id"] == "b" and gg.next_cell(cells, ("X", "Y"), secs)["id"] == "c"
    cells.append({"id": "d", "seat_names": ["X", "Z"]})
    assert gg.next_cell(cells, ("X", "Y"), secs)["id"] == "a" and gg.next_cell(cells, ("X", "Y"), secs)["id"] == "d"


LOST = ["B has lost the game.", "C has lost the game.", "D has lost the game."]
DEAD = [f"{x} lost the game due life is 0 or less" for x in "BCD"]


@pytest.mark.parametrize("msgs,how", [
    (["A - Ability triggers: Thassa's Oracle [501] - When it enters, ... you win the game.",
      "A moves Snapback [2bd] from library to the exile zone (source: Leveler [80e])", *LOST], "Thassa's Oracle, library emptied by Leveler"),
    (["A - Ability triggers: Thassa's Oracle [501] - ... you win the game.", *LOST], "Thassa's Oracle"),
    (["A casts Finale of Devastation [aaa]", "B loses 9 life at combat from Squirrel Token [4a2]", "C loses 9 life at combat from Squirrel Token [4a2]",
      "D loses 9 life at combat from Squirrel Token [4a2]", *DEAD], "combat after Finale of Devastation"),
    (["D loses 1 life from Mount Doom [d54]", *DEAD], "damage: Mount Doom"),
    (["B lost the game due empty library", "C lost the game due empty library", "D lost the game due empty library"], "opponents decked"),
    ([], "unknown")])
def test_how_it_won_is_read_from_the_engines_log(msgs, how):
    assert gg.how_won(msgs, "A") == how


def deal(i, turn, asked="q1q2", said="a1a2", **kw):
    code = lambda s: base64.b64encode(s.encode()).decode()
    return {"deck": "rogsi", "deal": i, "game_seed": i, "seats": ["RogSi"], "result": "won" if turn else "not won", "own_turn": turn, "how": "x" if turn else None,
            "why": None if turn else "cut off", "run": {}, "rows": {"asked": code(asked), "said": code(said)}, "casts": 5, "undone": [], "wins": [], "begun": [], **kw}


def record(*deals, commit="aaaaaaaaaa"):
    return {"build": {"commit": commit, "engine_files": "e"}, "own_turns": 10, "deals": list(deals), "decks": {"rogsi": gg.figures(list(deals), 10)}}


def test_figures_count_each_thing_against_its_own_denominator():
    win = lambda sure, taken: {"sure": sure, "taken": taken, "own_turn": 2, "row": 7}
    f = gg.figures([deal(1, 4, wins=[win(True, False), win(True, True), win(False, False)], begun=[{"finished": False}, {"finished": True}], undone=[{}]),
                    deal(2, 2), deal(3, None), {"deck": "rogsi", "deal": 4, "result": "not played", "why": "engine"}], 10)
    assert (f["won"], f["played"], f["deals"], f["median"], f["mean"], f["earliest"], f["latest"], f["median_all"]) == (2, 3, 4, 3, 3, 2, 4, 4)
    assert f["win_missed"] == {"n": 1, "of": 2, "deals": 1, "unseen": 1} and f["win_missed_suspected"] == {"n": 1, "of": 1}
    assert f["win_finished"] == {"n": 1, "of": 2} and f["payment_failed"] == {"n": 1, "of": 15}
    assert [x["deal"] for x in f["not_won"]] == [3] and [x["deal"] for x in f["not_played"]] == [4]
    assert gg.figures([deal(1, 3), deal(2, None), deal(3, None)], 10)["median_all"] == ">10"


def test_the_comparison_names_the_first_answer_that_differs():
    old = record(deal(1, 3), deal(2, 3), deal(3, 3), deal(4, None), deal(5, 3))
    new = record(deal(1, 3), deal(2, 4, said="a1b2"), deal(3, None, asked="q1x2"), deal(4, 6, asked="q1q2q3", said="a1a2a3"), deal(5, 2, said="b1a2"))
    got = {d["deal"]: (d["result"], d["change"] and (d["change"]["kind"], d["change"]["row"])) for d in gc.bench_compare(old, new)["deals"]}
    assert got == {1: ("same", None), 2: ("slower", ("answer", 1)), 3: ("slower", ("question", 1)), 4: ("faster", ("length", 2)), 5: ("faster", ("answer", 0))}
    text = gc.bench_markdown(gc.bench_compare(old, new))
    assert "Decision for decision the same: 1 of 5" in text and "**slower**" in text


def test_another_deal_or_another_limit_is_not_compared():
    with pytest.raises(SystemExit):
        gc.bench_compare(record(deal(1, 3)), record(deal(1, 3, game_seed=9)))
    with pytest.raises(SystemExit):
        gc.bench_compare(record(deal(1, 3)), dict(record(deal(1, 3)), own_turns=12))


@pytest.mark.parametrize("command,play", [
    (r"C:\x\python.exe -m commander_lab play --config a.toml", True), ("python scripts/race.py --deck sisay", True), (r"python scripts\race.py", True),
    ("python race.py", True), ("python -m pytest tests/test_human_race.py", False), ("python -m commander_lab sim --run-id playtest", False),
    ("python -m commander_lab.pool --dir runs", False)])
def test_only_a_persons_game_holds_the_benchmark_back(command, play):
    assert gg.is_play(command) is play
