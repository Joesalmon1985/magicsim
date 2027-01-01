"""Exports of a commit on disk: the files of an older build beside this work tree, made once and kept.

``export_build(commit)`` gives the folder ``../CommanderAILab-frozen/<first 12 of the hash>`` with the files of that commit
(``git archive``: tracked files only, no .git) and makes it when it is not there yet. With ``engine=True`` the export can
also play in XMage: ``upstream`` and ``engine-tools/target`` are links to this tree's engine, which is shared, not copied.

A link must never be followed when an export is deleted: that would delete the engine. Use ``remove_export``, which takes the
links away first and stops if any other link is left. Never delete an export by hand with a recursive command.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT.parent / "CommanderAILab-frozen"
MARKER = ".export.json"                              # written last: a folder without it is not a finished export
ENGINE_LINKS = ("upstream", "engine-tools/target")   # what the engine needs and git does not hold


def full_hash(commit: str) -> str:
    r = subprocess.run(["git", "rev-parse", "--verify", "--end-of-options", f"{commit}^{{commit}}"], cwd=ROOT, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)         # not ours: the launcher reads notes from it meanwhile, and Windows lets nobody else near
    if r.returncode:
        raise ValueError(f"no commit {commit!r} in {ROOT}: {r.stderr.strip()}")
    return r.stdout.strip()


def is_link(p: Path) -> bool:
    return p.is_symlink() or os.path.isjunction(p)


def make_link(link: Path, target: Path) -> None:
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))      # needs no special rights, unlike a symbolic link
    else:
        link.symlink_to(target, target_is_directory=True)


def drop_link(link: Path) -> None:
    """Take a link away; what it points to is not touched."""
    if not is_link(link):
        raise ValueError(f"{link} is not a link")
    if os.path.isjunction(link):
        os.rmdir(link)                                      # removes the junction itself, never what is behind it
    else:
        link.unlink()


def export_build(commit: str, engine: bool = False, exports: Path | None = None) -> Path:
    """The folder with the files of ``commit``, made when it is not there. ``engine``: with the links XMage needs."""
    full = full_hash(commit)
    base = exports or EXPORTS
    dest = base / full[:12]
    if not (dest / MARKER).exists():
        if dest.exists():
            raise RuntimeError(f"{dest} exists but is not a finished export; look at it, then remove it")
        tar = subprocess.run(["git", "-c", "core.autocrlf=false", "archive", "--format=tar", full], cwd=ROOT, capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout
        base.mkdir(parents=True, exist_ok=True)
        tmp = base / f"{full[:12]}.tmp-{os.getpid()}"
        with tarfile.open(fileobj=io.BytesIO(tar)) as t:
            t.extractall(tmp, filter="data")
        (tmp / MARKER).write_text(json.dumps({"commit": full}), encoding="utf-8")
        try:
            tmp.rename(dest)
        except OSError:
            if not (dest / MARKER).exists():
                raise
            shutil.rmtree(tmp)                              # another process was first; this copy never had links
    if json.loads((dest / MARKER).read_text(encoding="utf-8"))["commit"] != full:
        raise RuntimeError(f"{dest} is the export of another commit")
    if engine:
        for name in ENGINE_LINKS:
            link, target = dest / name, (ROOT / name).resolve()
            if is_link(link):
                if link.resolve() != target:
                    raise RuntimeError(f"{link} leads to {link.resolve()}, not to {target}")
                continue
            if not target.is_dir():
                raise FileNotFoundError(f"{target}: this tree has no built engine to link to")
            try:
                make_link(link, target)
            except FileExistsError:
                if not is_link(link):
                    raise
    return dest


def remove_export(path: Path) -> None:
    """Delete an export: its links first (only the links), then its own files. Refuses a folder that is not an export."""
    path = Path(path)
    if is_link(path) or not (path / MARKER).is_file():
        raise ValueError(f"{path} is not an export made by export_build")
    for name in ENGINE_LINKS:
        if is_link(path / name):
            drop_link(path / name)
    for folder, dirs, files in os.walk(path):
        left = [n for n in dirs + files if is_link(Path(folder) / n)]
        if left:
            raise RuntimeError(f"{folder} still holds links ({', '.join(left)}); nothing deleted but the engine links")
    shutil.rmtree(path)
