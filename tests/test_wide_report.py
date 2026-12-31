import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from wide_report import joined, written  # noqa: E402


def game(deal: str, version: str, winner: str | None, state: str = "done") -> dict:
    seats = ["B3Aa", "B3Bb", "B3Cc", "B3Dd"]
    return {"deal": deal, "version": version, "seats": seats, "focal": 1, "deck": "B3Bb", "winner": winner, "win": winner == "B3Bb", "state": state, "why": "game_over"}


def test_a_deal_played_again_stands_for_the_first_time() -> None:
    first = [game("p1", "A", "B3Aa"), game("p1", "B", "B3Bb"), game("p2", "A", None), game("p2", "B", "B3Bb")]
    again = [game("p1", "A", "B3Bb"), game("p1", "B", None, "open")]
    deals = joined([first, again])
    assert deals["p1"]["A"]["win"] and deals["p1"]["B"]["win"]                    # not finished again: the first stays
    lines, f = written(deals, "AB")
    assert f["deals"] == 2 and f["wins"] == {"A": 1, "B": 2} and f["pairs"]["AB"][:2] == [0, 1] and f["won_by"] == {"p1": "AB", "p2": "B"}
    assert any("no winner" in x for x in lines)


def test_what_is_not_finished_by_all_is_told_and_not_counted() -> None:
    lines, f = written(joined([[game("p1", "A", "B3Aa"), game("p1", "B", None, "open")]]), "AB")
    assert f["deals"] == 0 and lines[0].startswith("0 of 1 deals")

