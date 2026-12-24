"""Recorder.event's own parameter is ``kind``: a caller that passes ``kind=`` as data raises TypeError. The stall watchdog did,
so a stalled game was recorded as a crash instead of ``engine_stall`` (24 Dec 2026)."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_no_caller_passes_kind_as_data():
    bad = []
    for f in sorted((ROOT / "commander_lab").rglob("*.py")):
        source = f.read_text(encoding="utf-8")
        if ".event(" not in source:
            continue
        for n in ast.walk(ast.parse(source)):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "event" and n.args
                    and any(k.arg == "kind" for k in n.keywords)):
                bad.append(f"{f.name}:{n.lineno}")
    assert not bad


def test_the_stall_is_recorded_with_its_kind():
    source = (ROOT / "commander_lab" / "runner.py").read_text(encoding="utf-8")
    assert 'where="stall_watchdog", stall=watch.kind' in source
