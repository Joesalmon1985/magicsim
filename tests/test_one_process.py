"""The fast engine runs server and seats in one process (LabNode): no seat may reach the server's objects past its own connection."""

import re
from pathlib import Path

BRIDGE = Path(__file__).resolve().parents[1] / "engine-tools" / "src" / "main" / "java" / "mage" / "client" / "bridge"


def test_only_the_start_names_the_server() -> None:
    said = {f.name: re.findall(r'mage\.server[\w.]*', re.sub(r"/\*.*?\*/|//[^\n]*", "", f.read_text(encoding="utf-8"), flags=re.S)) for f in BRIDGE.glob("*.java")}
    assert "LabNode.java" in said and {k: v for k, v in said.items() if v} == {"LabNode.java": ["mage.server.Main"]}
