"""Sisay: the X of a spell is answered by the rule that cast it. The planner had proposed Worldly Tutor, another rule cast Mockingbird for Kinnan,
and the planner answered Mockingbird's prompt with its own play's X: 0, a copy of Delighted Halfling (the owner's win of 26 Dec 2026 put to the pilot)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from agent_replay import request_from_row  # noqa: E402
from scenario_rows import _player  # noqa: E402


def test_mockingbird_gets_the_x_that_reaches_kinnan():
    doc = json.loads((ROOT / "tests" / "fixtures" / "sisay-clone-x.json").read_text(encoding="utf-8"))
    pilot, said = _player(doc, "ia"), []
    for row in doc["rows"]:
        req = request_from_row(row)
        pilot.on_prompt(req)
        said.append(pilot.decide(req))
    names = {c["id"]: c["name"] for c in doc["rows"][1]["legal"]["choices"] if c.get("id")}
    assert names[said[1].params["choice"]] == "Mockingbird" and "Kinnan, Bonder Prodigy" in said[1].rationale
    assert said[2].params["amount"] >= 1, said[2].rationale         # {U} counts as well: X + 1 is Kinnan's mana value
