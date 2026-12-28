"""The interface cases can be read and speak only words the driver knows (the cases themselves need the engine)."""

import tomllib
from pathlib import Path

import pytest

CASES = sorted((Path(__file__).parent / "interface" / "cases").glob("*.toml"))
STEP = {"seat", "when", "expect", "message", "answer", "reply", "repeat", "tool", "offers", "note"}
CHECK = {"at", "seat", "tapped", "untapped", "stack", "pool", "life", "zone", "has", "lacks", "count", "log", "not_log", "asked",
         "not_asked", "receipts", "never"}


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_case_is_well_formed(path):
    case = tomllib.loads(path.read_text(encoding="utf-8"))
    assert case["title"] and case["position"] and case["step"] and case["check"]
    assert all(set(s) <= STEP and "expect" in s for s in case["step"])
    assert all(set(c) <= CHECK for c in case["check"])
