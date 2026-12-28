"""Every name the engine has sent for a card of our six lists, from the records of played games: python tests/laws/names.py [FOLDER OF RUNS]
writes tests/pilot/fixtures/lists/engine_names.json, to which it only adds. ``tests/pilot/test_names.py`` holds the table of cards against it."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests.laws import records  # noqa: E402

FOUND = ROOT / "tests" / "pilot" / "fixtures" / "lists/engine_names.json"
_NAME = re.compile(rb'"(?:name|source_card|original_card)":\s*("(?:[^"\\]|\\.)*")')
_SHOWN = re.compile(r"^Face Down: |( \(-?\d+/-?\d+\))?( \[tapped\])?( \([^()]*('s|yours|you)\))?$")          # what a list of targets adds to a name
_NO_CARD = re.compile(r"^Unknown \(| Token$|^(Ability|All attack|Face Down|Done|None|White|Blue|Black|Red|Green|Colorless)$")


def collected(files: list[str]) -> set[str]:
    raw: set[bytes] = set()
    for f in files:
        raw.update(_NAME.findall(Path(f).read_bytes()))
    players = {s["name"] for f in files for s in records._game(f.rsplit("/decisions/", 1)[0])}
    names = {_SHOWN.sub("", json.loads(r)) for r in raw}
    return {n for n in names if n and not _NO_CARD.search(n)} - players


if __name__ == "__main__":
    old = set(json.loads(FOUND.read_text(encoding="utf-8"))) if FOUND.exists() else set()
    folders = [Path(f).glob("*/20*/decisions/seat*.jsonl") for f in sys.argv[1:]]
    new = old | collected([f.as_posix() for g in folders for f in g if not f.parts[-4].startswith(("human-", "ev-1"))] or records.files())
    FOUND.write_text(json.dumps(sorted(new), indent=0, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(len(new), "names,", len(new - old), "of them new:", sorted(new - old)[:40])
