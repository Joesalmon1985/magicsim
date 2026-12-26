"""No statement stands after a return, raise, continue or break of the same block. On 26 Dec 2026 a function pasted into the middle of another
(rogthras.tapped_power, 82e6007d) left the first one returning nothing and its own work unreachable; every import still succeeded."""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ENDS = (ast.Return, ast.Raise, ast.Continue, ast.Break)


def unreachable(source: str) -> list[int]:
    out = []
    for node in ast.walk(ast.parse(source)):
        for part in ("body", "orelse", "finalbody"):
            block = getattr(node, part, None)
            if isinstance(block, list):
                out += [after.lineno for one, after in zip(block, block[1:]) if isinstance(one, ENDS)]
    return sorted(out)


@pytest.mark.parametrize("folder", ["commander_lab", "scripts"])
def test_every_statement_can_be_reached(folder):
    found = {str(p.relative_to(ROOT)): lines for p in sorted((ROOT / folder).rglob("*.py")) if (lines := unreachable(p.read_text(encoding="utf-8")))}
    assert found == {}


def test_a_function_pasted_into_another_is_seen():
    assert unreachable("def a():\n    'power'\ndef b():\n    return None\n    return 3\n") == [5]
