import pytest

from commander_lab.agents.csi import parts


def test_the_file_and_the_variable():
    text = "[parts]\na = false\nb = true\n"
    assert parts.read(text) == {"a": False, "b": True}
    assert parts.read(text, "a=on, b=off") == {"a": True, "b": False}
    for wrong in ("c=on", "a", "a=yes"):
        with pytest.raises(ValueError):
            parts.read(text, wrong)
    with pytest.raises(KeyError):
        parts.on("no such part")
