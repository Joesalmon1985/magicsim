"""The interaction part stays apart: no winning or developing module imports csi/interact/, directly, inside a function or through
another module; without it the pilot's other parts load and every question to it is answered with "nothing"."""

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSI = ROOT / "commander_lab" / "agents" / "csi"
PKG = "commander_lab.agents.csi"
# the master side: the pilot itself, its selector and the old name of the rules. Everything else must do without interaction
MASTER = {"player", "strategy", "interaction"}
OTHERS = sorted(p.stem for p in CSI.glob("*.py") if p.stem not in MASTER | {"__init__"})


def imports(path: Path) -> set[str]:
    """Every module a file imports, those inside functions too (absolute names)."""
    parts = path.relative_to(ROOT).with_suffix("").parts
    package = parts[:-1]
    out: set[str] = set()
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            base = ".".join(package[:len(package) - n.level + 1]) if n.level else ""
            mod = ".".join(x for x in (base, n.module or "") if x)
            out |= {mod} | {f"{mod}.{a.name}" for a in n.names}
    return out


def csi_imports(stem: str) -> set[str]:
    found = {m[len(PKG) + 1:].split(".")[0] for m in imports(CSI / f"{stem}.py") if m.startswith(PKG + ".")}
    return {m for m in found if m == "interact" or (CSI / f"{m}.py").exists()}


def test_no_winning_or_developing_module_reaches_the_interaction_part():
    assert {"specialist", "win_search", "win_exec", "turnplan", "rogthras", "kinnan_dev", "goldfish", "coordinator"} <= set(OTHERS)
    graph = {m: csi_imports(m) for m in OTHERS}
    bad = {m: sorted(v & (MASTER | {"interact"})) for m, v in graph.items() if v & (MASTER | {"interact"})}
    assert not bad, f"these read the interaction part or the master's side: {bad}"


def test_the_other_parts_load_and_play_without_it():
    code = f"""
import sys, importlib, types
import commander_lab.agents
bare = types.ModuleType('{PKG}')         # the package's own __init__ loads the whole pilot
bare.__path__ = [{str(CSI)!r}]
sys.modules['{PKG}'] = bare
class Closed:
    def find_spec(self, name, path=None, target=None):
        if name.startswith('{PKG}.') and name.split('.')[3] in ('interact', 'strategy', 'interaction'):
            raise ImportError('closed: ' + name)
sys.meta_path.insert(0, Closed())
for m in {OTHERS!r}:
    importlib.import_module('{PKG}.' + m)
from {PKG}.specialist import CsiSpecialist
from {PKG}.port import NoInteraction
assert type(CsiSpecialist().interact) is NoInteraction
"""
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]


def test_the_part_answers_every_question_of_the_port():
    from commander_lab.agents.csi.interact import Interaction
    from commander_lab.agents.csi.port import NoInteraction
    questions = [n for n in vars(NoInteraction) if not n.startswith("_")]
    assert questions
    for q in questions:
        assert getattr(Interaction, q) is not getattr(NoInteraction, q), f"{q} is not answered"


def test_the_pilot_carries_the_part_and_its_words_are_tagged():
    from commander_lab.agents.csi.interact import Interaction
    from commander_lab.agents.csi.player import CsiPlayer
    a = CsiPlayer()
    assert isinstance(a.csi.interact, Interaction)
    r = a.csi.interact.rec({"choice": "x"}, 1.0, "why", purpose="stop a win", csi_level=2)
    assert r.specialist == "csi" and r.features["part"] == "interact" and r.features["purpose"] == "stop a win"
