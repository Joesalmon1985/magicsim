"""Exports of older builds: complete, made once, and removed without touching the engine they link to."""
import json
import os

import pytest

from commander_lab import exports as E


@pytest.fixture
def small(tmp_path, monkeypatch):
    """A repository of its own with a stand-in engine, so the real one is never at risk here."""
    root = tmp_path / "repo"
    (root / "upstream").mkdir(parents=True)
    (root / "upstream" / "engine.jar").write_text("keep me")
    (root / "engine-tools" / "target").mkdir(parents=True)
    (root / "engine-tools" / "target" / "x.class").write_text("keep me")
    (root / "engine-tools" / "pom.xml").write_text("<a/>")
    (root / "a.py").write_bytes(b"x = 1\n")
    (root / ".gitignore").write_text("upstream/\nengine-tools/target/\n")

    def git(*a):
        E.subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], cwd=root, check=True, capture_output=True)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "one")
    monkeypatch.setattr(E, "ROOT", root)
    return root, tmp_path / "frozen"


def test_the_export_holds_the_commit_and_is_made_once(small):
    root, out = small
    (root / "a.py").write_text("changed and not committed")
    d = E.export_build("HEAD", exports=out)
    assert (d / "a.py").read_bytes() == b"x = 1\n" and not (d / "upstream").exists()
    assert json.loads((d / E.MARKER).read_text())["commit"] == E.full_hash("HEAD") and d.name == E.full_hash("HEAD")[:12]
    (d / "own.txt").write_text("still here")
    assert E.export_build("HEAD", exports=out) == d and (d / "own.txt").exists()
    assert [p.name for p in out.iterdir()] == [d.name]


def test_removing_an_export_leaves_the_engine_alone(small):
    root, out = small
    d = E.export_build("HEAD", engine=True, exports=out)
    assert E.export_build("HEAD", engine=True, exports=out) == d
    assert (d / "upstream" / "engine.jar").exists() and (d / "engine-tools" / "target" / "x.class").exists()
    E.remove_export(d)
    assert not d.exists()
    assert (root / "upstream" / "engine.jar").exists() and (root / "engine-tools" / "target" / "x.class").exists()


def test_an_unknown_link_or_a_folder_that_is_no_export_stops_the_removal(small):
    root, out = small
    d = E.export_build("HEAD", exports=out)
    E.make_link(d / "other", root / "upstream")
    with pytest.raises(RuntimeError, match="still holds links"):
        E.remove_export(d)
    assert (d / "a.py").exists() and (root / "upstream" / "engine.jar").exists()
    with pytest.raises(ValueError, match="not an export"):
        E.remove_export(root)
    E.drop_link(d / "other")
    E.remove_export(d)
    assert (root / "upstream" / "engine.jar").exists() and not os.path.lexists(d)


def test_an_unfinished_folder_and_an_unknown_commit_are_reported(small):
    _, out = small
    (out / E.full_hash("HEAD")[:12]).mkdir(parents=True)
    with pytest.raises(RuntimeError, match="not a finished export"):
        E.export_build("HEAD", exports=out)
    with pytest.raises(ValueError, match="no commit"):
        E.export_build("nonesuch", exports=out)
