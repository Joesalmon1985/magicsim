"""scripts/compare_seat_streams.py: per-seat comparison of engine random traces (engine patch 0014)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import compare_seat_streams as css  # noqa: E402

SEATS = "seat id-a Alice key=0\nseat id-b Bob key=1\n"


def write(tmp: Path, name: str, text: str) -> Path:
    p = tmp / name
    p.write_text(text, encoding="utf-8")
    return p


def test_reads_seats_and_events(tmp_path):
    p = write(tmp_path, "t.txt", SEATS + "shuffle id-a 3 [x, y, z]\ndraw id-a Island\ndraw id-b Forest\n")
    names, events = css.read_trace(p)
    assert names == {"id-a": "Alice", "id-b": "Bob"}
    assert events["Alice"] == ["shuffle 3 [x, y, z]", "draw Island"]
    assert events["Bob"] == ["draw Forest"]


def test_keeps_the_last_game_only(tmp_path):
    p = write(tmp_path, "t.txt", SEATS + "draw id-a Island\n" + SEATS + "draw id-a Swamp\n")
    _, events = css.read_trace(p)
    assert events["Alice"] == ["draw Swamp"]


def test_names_from_another_trace(tmp_path):
    named = write(tmp_path, "a.txt", SEATS + "draw id-a Island\n")
    unnamed = write(tmp_path, "b.txt", "draw id-a Island\n")
    _, events = css.read_trace(unnamed, css.read_trace(named)[0])
    assert events["Alice"] == ["draw Island"]


def test_exit_code_judges_only_named_seats(tmp_path):
    a = write(tmp_path, "a.txt", SEATS + "draw id-a Island\ndraw id-b Forest\ndraw id-b Plains\n")
    b = write(tmp_path, "b.txt", SEATS + "draw id-a Swamp\ndraw id-b Forest\n")
    script = str(ROOT / "scripts" / "compare_seat_streams.py")
    all_seats = subprocess.run([sys.executable, script, str(a), str(b)], capture_output=True, text=True)
    assert all_seats.returncode == 1
    assert "Alice: DIFFERENT at event 1" in all_seats.stdout
    assert "Bob: IDENTICAL over 1 events" in all_seats.stdout
    only_bob = subprocess.run([sys.executable, script, str(a), str(b), "--seat", "Bob"], capture_output=True, text=True)
    assert only_bob.returncode == 0
