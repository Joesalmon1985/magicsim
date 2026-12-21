"""The deck check under parallel start-up: one process at a time per engine, a DB that answers nothing is asked again, and a good
answer is reused for the same deck and build (no JVM is started here)."""
import json
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab import decks


@pytest.fixture
def fake_engine(tmp_path, monkeypatch):
    root = tmp_path / "engine"
    (root / "Mage.Server" / "target").mkdir(parents=True)
    (root / "Mage.Server" / "target" / "classpath.txt").write_text(str(tmp_path / "mage.jar"))
    (tmp_path / "mage.jar").write_text("jar")
    tool = tmp_path / "classes"
    (tool / "commanderlab").mkdir(parents=True)
    monkeypatch.setattr(decks, "TOOL_CLASSES", tool)
    monkeypatch.setattr(decks.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    monkeypatch.setattr(decks, "ENGINE_RETRY_WAIT_S", 0.0)
    deck = tmp_path / "d.dck"
    deck.write_text("1 [LEA:1] Sol Ring\nSB: 1 [XXX:0] Kinnan, Bonder Prodigy\n")
    return root, deck


def _answer(good: bool):
    if good:
        data = {"legal": True, "card_count": 2, "main_count": 1, "commanders": ["Kinnan, Bonder Prodigy"], "unknown_cards": [],
                "errors": [], "import_messages": ""}
    else:
        data = {"legal": False, "card_count": 0, "main_count": 0, "commanders": [], "unknown_cards": ["Sol Ring", "Kinnan, Bonder Prodigy"],
                "errors": [], "import_messages": "ERROR, can't find card [Sol Ring]"}
    return SimpleNamespace(returncode=0, stdout=json.dumps(data).encode(), stderr=b"")


def test_unread_db_is_asked_again(fake_engine, monkeypatch):
    root, deck = fake_engine
    answers = [_answer(False), _answer(False), _answer(True)]
    calls = []
    monkeypatch.setattr(decks.subprocess, "run", lambda cmd, **kw: calls.append(kw["cwd"]) or answers.pop(0))
    r = decks.engine_check(deck, root)
    assert r.tool_error is None and r.legal and r.card_count == 2 and not r.unknown_cards
    assert len(calls) == 3


def test_unread_db_every_time_is_a_tool_error_not_a_deck_verdict(fake_engine, monkeypatch):
    root, deck = fake_engine
    monkeypatch.setattr(decks.subprocess, "run", lambda cmd, **kw: _answer(False))
    r = decks.engine_check(deck, root)
    assert r.tool_error and "card DB" in r.tool_error and not r.legal


def test_good_answer_is_reused_for_the_same_deck_and_build(fake_engine, monkeypatch, tmp_path):
    root, deck = fake_engine
    calls = []

    def run(cmd, **kw):
        calls.append(1)
        out = Path(cmd[cmd.index("--write-resolved") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("resolved\n")
        return _answer(True)
    monkeypatch.setattr(decks.subprocess, "run", run)
    a = decks.engine_check(deck, root, resolved_out=tmp_path / "a" / "r.dck")
    b = decks.engine_check(deck, root, resolved_out=tmp_path / "b" / "r.dck")
    assert len(calls) == 1 and a.legal and b.legal
    assert (tmp_path / "b" / "r.dck").read_text() == "resolved\n"
    (tmp_path / "mage.jar").write_text("a new build")           # another engine build: checked again
    decks.engine_check(deck, root, resolved_out=tmp_path / "c" / "r.dck")
    assert len(calls) == 2


def test_an_unread_answer_is_never_reused(fake_engine, monkeypatch):
    root, deck = fake_engine
    answers = [_answer(False)] * 3 + [_answer(True)]
    monkeypatch.setattr(decks.subprocess, "run", lambda cmd, **kw: answers.pop(0))
    assert decks.engine_check(deck, root).tool_error
    assert decks.engine_check(deck, root).legal


def test_checks_of_one_engine_run_one_at_a_time(fake_engine, monkeypatch, tmp_path):
    root, _ = fake_engine
    inside, most = [0], [0]
    lock = threading.Lock()

    def run(cmd, **kw):
        with lock:
            inside[0] += 1
            most[0] = max(most[0], inside[0])
        time.sleep(0.05)
        with lock:
            inside[0] -= 1
        return _answer(True)
    monkeypatch.setattr(decks.subprocess, "run", run)
    threads = []
    for i in range(4):
        d = tmp_path / f"d{i}.dck"
        d.write_text(f"1 [LEA:1] Sol Ring\nSB: 1 [XXX:0] Kinnan, Bonder Prodigy\n# {i}\n")
        threads.append(threading.Thread(target=decks.engine_check, args=(d, root)))
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert most[0] == 1
