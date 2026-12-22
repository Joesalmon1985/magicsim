import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("round_table", Path(__file__).parents[1] / "scripts" / "round_table.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


def _game(root, run, deal, winner, seat, turns, last_round):
    g = root / f"{run}-rp-gf24-{deal}-g1" / "20261222-000000-g01-aaaa"
    (g / "decisions").mkdir(parents=True)
    (g / "game.json").write_text(json.dumps(dict(winner=winner, winner_seat=seat, turns=turns)), encoding="utf-8")
    if seat is not None:
        rows = [dict(turn=t, pad="x" * 300) for t in range(1, last_round + 1)]
        (g / "decisions" / f"seat{seat}.jsonl").write_text("\n".join(map(json.dumps, rows)) + "\n", encoding="utf-8")


def test_the_winning_round_is_the_winners_own_even_after_players_died(tmp_path):
    """tr-r11d fresh-12: two players died in round 3, so the 12th turn of the game was in round 4."""
    _game(tmp_path, "a", "fresh-12", "RogThras", 0, 12, 4)
    assert rt.load("a", str(tmp_path)) == {"fresh-12": ("RogThras", 4)}


def test_a_game_without_a_winner_is_named_and_not_counted(tmp_path):
    _game(tmp_path, "a", "seen-01", "Kinnan", 1, 16, 4)
    _game(tmp_path, "b", "seen-01", None, None, None, 0)
    assert rt.compare(rt.load("a", str(tmp_path)), rt.load("b", str(tmp_path)))["no result"] == ["seen-01"]


def test_a_last_row_longer_than_the_block_is_read_whole(tmp_path):
    p = tmp_path / "s.jsonl"
    p.write_text(json.dumps(dict(turn=1)) + "\n" + json.dumps(dict(turn=2, pad="x" * 5000)) + "\n", encoding="utf-8")
    assert rt.last_row(p, block=100)["turn"] == 2


def test_a_pruned_game_uses_its_turn_count_and_says_so(tmp_path):
    _game(tmp_path, "p", "seen-02", "Sisay", 2, 14, 4)
    next(tmp_path.glob("p-*/20*/decisions/seat2.jsonl")).unlink()
    assert rt.load("p", str(tmp_path)) == {"seen-02": ("Sisay", 4)} and rt.PRUNED["p"] == 1
