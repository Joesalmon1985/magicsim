"""The rules of docs/architecture-review/DESIGN.md, section 3, held by the machine."""

import ast
import importlib
import inspect
from dataclasses import is_dataclass
from pathlib import Path

import pytest

from commander_lab.pilot.cards import TABLE

ROOT = Path(__file__).parents[2] / "commander_lab" / "pilot"
FILES = sorted(ROOT.rglob("*.py"))
# who may import whom. Two differences from the table in DESIGN: decks/ is read by tactics, since recipes are its input, and
# learn/ is plain data written by execute/, not a reader of all the others.
MAY = {
    "wire": set(),
    "cards": set(),
    "model": {"cards", "limits", "budget"},
    "decks": {"cards"},
    "tactics": {"cards", "model", "decks", "weights", "limits", "budget"},
    "strategy": {"tactics.plan", "weights"},
    "learn": set(),
    "execute": {"cards", "wire", "model", "tactics", "strategy", "decks", "learn", "budget"},
    "player.py": {"execute", "wire"},
    "weights.py": set(),
    "limits.py": set(),
    "budget.py": set(),
    "__init__.py": set(),
}
CACHES = {"TABLE", "_ROWS"}                            # filled once, by the card files and the generic reader


def name(f: Path) -> str:
    return f.relative_to(ROOT).as_posix()


def tree(f: Path) -> ast.Module:
    return ast.parse(f.read_text(encoding="utf-8"))


@pytest.mark.parametrize("f", FILES, ids=name)
def test_imports_go_one_way(f: Path) -> None:
    part = f.relative_to(ROOT).parts[0]
    depth = len(f.relative_to(ROOT).parts)
    for node in ast.walk(tree(f)):
        if isinstance(node, ast.Import):
            assert not any(a.name.startswith("commander_lab") for a in node.names)
        if not isinstance(node, ast.ImportFrom):
            continue
        module = node.module or ""
        if node.level == 0:
            assert not module.startswith("commander_lab"), module
        elif node.level == depth:                                                   # another package of the pilot
            assert any(module == ok or module.startswith(ok + ".") for ok in MAY[part]), f"{part} imports {module}"
        elif node.level > depth:
            assert part == "player.py" and module in ("decisions", "players.base"), f"{part} reaches out to {module}"


@pytest.mark.parametrize("f", [f for f in FILES if f.relative_to(ROOT).parts[0] not in ("cards", "decks")], ids=name)
def test_no_card_is_named(f: Path) -> None:
    docs = {id(n.body[0].value) for n in ast.walk(tree(f)) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr)}
    # words that are cards and also plain words of the program
    words = {"Island"}
    for n in ast.walk(tree(f)):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and n.value not in words:
            assert n.value not in TABLE, n.value


@pytest.mark.parametrize("f", FILES, ids=name)
def test_modules_stay_small(f: Path) -> None:
    assert len(f.read_text(encoding="utf-8").splitlines()) <= 700


@pytest.mark.parametrize("f", FILES, ids=name)
def test_reasons_are_never_read(f: Path) -> None:
    """What was written for people (why the model stopped, why a plan broke, the sentence of a record) decides nothing: it may be
    asked whether there is one, not what it says."""
    for n in ast.walk(tree(f)):
        if isinstance(n, ast.Compare):
            sides = [n.left, *n.comparators]
            told = any(isinstance(s, ast.Attribute) and s.attr in ("stopped", "broken", "rationale", "reason", "text") for s in sides)
            assert not (told and any(isinstance(s, ast.Constant) and isinstance(s.value, str) and s.value for s in sides)), ast.dump(n)


@pytest.mark.parametrize("module", ["model.state", "tactics.plan", "tactics.search", "decks.recipe", "cards.card", "cards.vocabulary", "cards.words",
                                    "wire.prompts", "weights", "limits", "learn.record"])
def test_types_are_frozen(module: str) -> None:
    m = importlib.import_module(f"commander_lab.pilot.{module}")
    for _, c in inspect.getmembers(m, inspect.isclass):
        if c.__module__ == m.__name__ and is_dataclass(c):
            assert c.__dataclass_params__.frozen, c


@pytest.mark.parametrize("f", FILES, ids=name)
def test_no_state_in_modules(f: Path) -> None:
    """Tables written as constants may stand there; nothing may change them. Caches are declared above, or lru_cache."""
    held = set()
    for n in tree(f).body:
        if isinstance(n, (ast.Assign, ast.AnnAssign)):
            targets = n.targets if isinstance(n, ast.Assign) else [n.target]
            if isinstance(n.value, (ast.Dict, ast.List, ast.Set, ast.DictComp, ast.ListComp)) or isinstance(n.value, ast.Call) \
                    and getattr(n.value.func, "id", "") in ("dict", "list", "set"):
                held |= {t.id for t in targets if isinstance(t, ast.Name)}
    held -= CACHES
    for n in ast.walk(tree(f)):
        if isinstance(n, ast.Global):
            raise AssertionError(f"global {n.names}")
        if isinstance(n, (ast.Assign, ast.AugAssign)):
            for t in n.targets if isinstance(n, ast.Assign) else [n.target]:
                assert not (isinstance(t, ast.Subscript) and getattr(t.value, "id", "") in held), ast.dump(t)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and getattr(n.func.value, "id", "") in held:
            assert n.func.attr not in ("append", "add", "update", "clear", "pop", "setdefault", "extend"), ast.dump(n)
