import json
import shutil
from pathlib import Path

import pytest

from commander_lab import export

FIX = Path(__file__).parent / "fixtures" / "games"
SENTINEL = "SENTINEL_PRIVILEGED_LEAK_9f3a"


def rows(out):
    return [json.loads(l) for l in (out / "train.jsonl").read_text(encoding="utf-8").splitlines()]


def run(tmp_path, **kw):
    m = export.export_dataset([FIX], tmp_path / "out", **kw)
    return m, rows(tmp_path / "out")


def test_defaults(tmp_path):
    m, r = run(tmp_path)
    # g01: 11 decisions - 1 not accepted - 2 restricted - 2 deterministic = 6; g03 completed: 1 heuristic row
    assert len(r) == 7
    assert {x["source"] for x in r} == {"heuristic", "random", "fallback"}
    c = m["counts"]
    assert c["rows_kept"] == 7 and c["games_seen"] == 4 and c["decisions_seen"] == 16
    assert c["dropped_by_reason"] == {
        "incomplete_game": 3, "unsupported_schema": 0, "not_accepted": 1, "restricted": 3, "deterministic": 2,
    }
    assert m["restricted_excluded"] == 3
    assert c["games_dropped_by_reason"] == {"incomplete_game": 2}
    assert m["source_game_ids"] == ["g01", "g03"]
    assert m["filters"]["include_restricted"] is False
    assert m["train_schema"] == "commander-lab/train/v1"
    assert m["created_at"]
    assert json.loads((tmp_path / "out" / "manifest.json").read_text(encoding="utf-8")) == m


def test_row_shape_and_outcome(tmp_path):
    _, r = run(tmp_path)
    x = next(y for y in r if y["decision_id"] == "g01:s3:00001")
    assert list(x) == ["schema", "decision_id", "game_id", "seat", "commander", "turn", "step", "decision_type",
                       "observation", "legal", "decision", "source", "outcome"]
    assert x["schema"] == "commander-lab/train/v1"
    assert x["commander"] == "Muldrotha, the Gravetide"
    assert x["outcome"] == {"won": False, "winner_seat": 1, "placement": 3, "game_status": "completed", "turns": 12}
    w = next(y for y in r if y["seat"] == 1)
    assert w["outcome"]["won"] is True and w["outcome"]["placement"] == 1


def test_include_flags(tmp_path):
    m, r = run(tmp_path, include_restricted=True)
    assert len(r) == 10 and m["restricted_excluded"] == 0
    assert any(x["source"] == "llm:claude-haiku" for x in r)
    m, r = run(tmp_path, include_deterministic=True)
    assert len(r) == 9 and m["counts"]["dropped_by_reason"]["deterministic"] == 0
    m, r = run(tmp_path, include_incomplete=True)
    # adds g02's accepted heuristic row; g04's only row is restricted
    assert len(r) == 8
    assert {x["game_id"] for x in r} == {"g01", "g02", "g03"}
    assert m["counts"]["games_dropped_by_reason"] == {}
    m, r = run(tmp_path, include_restricted=True, include_deterministic=True, include_incomplete=True)
    assert len(r) == 14  # g01 10 + g02 1 + g03 2 + g04 1
    assert m["counts"]["dropped_by_reason"]["not_accepted"] == 2


def test_incomplete_outcome_unknowns(tmp_path):
    _, r = run(tmp_path, include_incomplete=True)
    g2 = next(x for x in r if x["game_id"] == "g02")
    assert g2["outcome"] == {"won": None, "winner_seat": None, "placement": None, "game_status": "failed", "turns": 3}
    g3 = next(x for x in r if x["game_id"] == "g03")  # winner known, elimination order unknown
    assert g3["seat"] == 2 and g3["outcome"]["placement"] == 1 and g3["outcome"]["won"] is True


def test_placement_derivation():
    meta = {
        "winner": "W", "winner_seat": 0,
        "seats": [{"seat": i, "name": n} for i, n in enumerate(["W", "A", "B", "C"])],
        "elimination_order": ["C", "B", "A"],
    }
    p = {s["name"]: export.derive_placement(meta, s) for s in meta["seats"]}
    assert p == {"W": 1, "A": 2, "B": 3, "C": 4}
    meta["elimination_order"] = ["C", "B", "A", "W"]  # winner listed last is ignored
    assert export.derive_placement(meta, meta["seats"][1]) == 2
    meta["elimination_order"] = ["C"]  # truncated: first eliminated still known
    p = {s["name"]: export.derive_placement(meta, s) for s in meta["seats"]}
    assert p == {"W": 1, "A": None, "B": None, "C": 4}
    meta.update(winner=None, winner_seat=None, elimination_order=[])
    assert all(export.derive_placement(meta, s) is None for s in meta["seats"])


def test_sentinel_never_in_output(tmp_path):
    src = tmp_path / "games"
    shutil.copytree(FIX, src)
    extra = src / "run1" / "g01" / "privileged" / "claude_log.txt"
    extra.write_text("ANOTHER_SECRET_ZZZ hand: Black Lotus", encoding="utf-8")
    assert SENTINEL in (src / "run1" / "g01" / "privileged" / "notes.txt").read_text(encoding="utf-8")
    out = tmp_path / "out"
    export.export_dataset([src], out, include_restricted=True, include_deterministic=True, include_incomplete=True)
    for f in out.iterdir():
        text = f.read_text(encoding="utf-8")
        assert SENTINEL not in text and "ANOTHER_SECRET_ZZZ" not in text and "Black Lotus" not in text


def test_never_opens_privileged(tmp_path, monkeypatch):
    opened = []
    real_open = open
    real_read = Path.read_text

    def spy_open(file, *a, **k):
        opened.append(str(file))
        return real_open(file, *a, **k)

    def spy_read(self, *a, **k):
        opened.append(str(self))
        return real_read(self, *a, **k)

    monkeypatch.setattr("builtins.open", spy_open)
    monkeypatch.setattr(Path, "read_text", spy_read)
    export.export_dataset([FIX], tmp_path / "out", include_incomplete=True)
    assert opened
    assert not [p for p in opened if "privileged" in Path(p).parts]
    assert any(p.endswith("game.json") for p in opened)
