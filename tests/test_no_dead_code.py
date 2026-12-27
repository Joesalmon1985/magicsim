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


def test_no_file_gives_one_name_to_two_functions():
    """The later one takes the place of the first without a word: Hashaton's search rule called ``_brings`` and got another function of that name, which
    ended the whole rule with an error in play (27 Dec 2026)."""
    twice = []
    for path in sorted((Path(__file__).parents[1] / "commander_lab").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for scope in [tree, *(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef))]:
            plain = [n.name for n in scope.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not n.decorator_list]
            twice += [f"{path.name}: {n}" for n in sorted(set(plain)) if plain.count(n) > 1]
    assert not twice, twice
