"""A deck is checked by the engine once; the same list and the same engine need no second Java process."""
import os

import pytest

from commander_lab import decks


@pytest.fixture
def engine(tmp_path, monkeypatch):
    root = tmp_path / "engine"
    for d in ("Mage.Sets", "Mage.Server.Plugins/Mage.Deck.Constructed"):
        (root / d / "target").mkdir(parents=True)
        (root / d / "target" / "x.jar").write_bytes(b"1")
    tools = tmp_path / "tools"
    (tools / "commanderlab").mkdir(parents=True)
    (tools / "commanderlab" / "DeckCheck.class").write_bytes(b"1")
    monkeypatch.setattr(decks, "TOOL_CLASSES", tools)
    monkeypatch.setattr(decks, "DECK_CACHE", tmp_path / "cache")
    calls = []

    def check(p, engine_root=None, resolved_out=None):
        calls.append(p)
        ok = "Bad" not in p.read_text()
        if ok:
            resolved_out.write_text("resolved " + p.read_text())
        return {"ok": ok, "errors": []}

    monkeypatch.setattr(decks, "validate_deck_file", check)
    monkeypatch.setattr(decks, "render_report", str)
    return root, calls


def test_second_check_is_read(engine, tmp_path):
    root, calls = engine
    d = tmp_path / "a.txt"
    d.write_text("1 Sol Ring")
    one, r1 = decks.prepare_for_engine(d, tmp_path / "o1", root)
    two, r2 = decks.prepare_for_engine(d, tmp_path / "o2", root)
    assert len(calls) == 1 and r1 == r2 and one != two and one.read_bytes() == two.read_bytes()


def test_another_list_or_engine_is_checked(engine, tmp_path):
    root, calls = engine
    d = tmp_path / "a.txt"
    d.write_text("1 Sol Ring")
    decks.prepare_for_engine(d, tmp_path / "o", root)
    d.write_text("1 Mana Crypt")
    out, _ = decks.prepare_for_engine(d, tmp_path / "o", root)
    assert len(calls) == 2 and "Mana Crypt" in out.read_text()
    jar = root / "Mage.Sets" / "target" / "x.jar"
    jar.write_bytes(b"22")
    os.utime(jar, (1, 1))
    decks.prepare_for_engine(d, tmp_path / "o", root)
    assert len(calls) == 3


def test_a_refused_list_is_not_remembered(engine, tmp_path):
    root, calls = engine
    d = tmp_path / "b.txt"
    d.write_text("Bad")
    for _ in range(2):
        with pytest.raises(decks.DeckRejected):
            decks.prepare_for_engine(d, tmp_path / "o", root)
    assert len(calls) == 2
