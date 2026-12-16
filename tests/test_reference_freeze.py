"""BlueFarm-Reference-v1 is frozen (docs/cedh/bluefarm/reference-v1.md): its code, configuration, lines and
decklist must match the manifest written at freeze time. CSI-001 lives in commander_lab/agents/csi/."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def test_reference_pilot_files_are_unchanged():
    man = json.loads((ROOT / "data/csi/reference-v1-manifest.json").read_text(encoding="utf-8"))
    changed = [f for f, h in man["files"].items() if not (ROOT / f).exists() or _sha(ROOT / f) != h]
    assert not changed, f"frozen BlueFarm-Reference-v1 files changed: {changed}"
    patches = {p.name: _sha(p) for p in sorted((ROOT / "patches/mage-bench").glob("00*.patch"))}
    assert all(patches.get(k) == v for k, v in man["engine"]["patches"].items()), "an engine patch 0001-0010 changed"


def test_reference_pilot_files_cover_every_agent_module():
    man = json.loads((ROOT / "data/csi/reference-v1-manifest.json").read_text(encoding="utf-8"))
    for pkg in ("generalist", "competitive", "staple"):
        mods = {p.relative_to(ROOT).as_posix() for p in (ROOT / "commander_lab/agents" / pkg).rglob("*.py")}
        assert mods <= set(man["files"]), f"new module in the frozen {pkg} package: {sorted(mods - set(man['files']))}"
