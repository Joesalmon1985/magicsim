"""Whether an effect is good for what it is aimed at comes from the card's words, for every card of the six lists."""

import re
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.cardfacts import helps_target
from commander_lab.agents.generalist.core import Recommendation, choice_key
from tests.test_aim import CAT, KINNAN, LANDS, Mem, position

DECKS = Path(__file__).resolve().parents[1] / "decks" / "benchmark"
QUICK = "Legolas's Quick Reflexes"
# every permanent-aiming text of the lists that is good for its target
HELPS = {QUICK, "Candelabra of Tawnos", "Magus of the Candelabra", "Cloud of Faeries", "Deserted Temple", "Earthcraft", "Formidable Speaker",
         "Ioreth of the Healing House", "Minamo, School at Water's Edge", "Oboro Breezecaller", "Tezzeret the Seeker", "Tezzeret, Cruel Captain",
         "Tyvar, Jubilant Brawler", "Agatha's Soul Cauldron"}


def names():
    out = set()
    for f in sorted(DECKS.glob("cedh-*-v1/*.txt")):
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*(?:SB:\s*)?\d+x?\s+(.+?)(?:\s+[\[(].*)?$", line.strip())
            if m and CAT.get(m.group(1).strip()):
                out.add(m.group(1).strip())
    return out


def test_every_card_of_the_six_lists():
    assert len(names()) > 290
    assert {n for n in names() if any(helps_target(r) for r in CAT.get(n).get("rules") or [])} == HELPS


@pytest.mark.parametrize("name, asked, helps", [
    ("Snap", "Select land(s) to untap (selected 0 of 2)", True), ("Snap", "Select a creature", False),
    ("Derevi, Empyrial Tactician", "Select a permanent", False),            # tap or untap: either side
    ("Loki's Scepter", "Select a creature", False),                         # it untaps what it takes from them
    ("Swords to Plowshares", "Select a creature", False), (QUICK, "Select a creature", True)])
def test_the_prompt_says_which_half_is_asked(name, asked, helps):
    assert helps_target(" | ".join(CAT.get(name)["rules"]), asked) is helps


def aimed(spell, asked, mine, theirs, plan=None, goldfish=False, can_pass=True):
    part, ctx = position({"Kinnan": theirs}, stack=[spell], mine=mine, goldfish=goldfish)
    boards = [ctx.view.me, *ctx.view.opponents]
    for p in ctx.view.me.battlefield:
        p.tapped = True
    ctx.memory = Mem()
    ctx.req = NS(seq=1, message=asked, legal=NS(can_pass=can_pass))
    ctx.choices = [{"id": p.id, "name": p.name, "target_type": "permanent"} for b in boards for p in b.battlefield]
    recs = [Recommendation({"choice": choice_key(c)}, 4.0, "", "targeting") for c in ctx.choices if c["name"] in theirs]
    if plan:
        recs.append(Recommendation({"choice": next(c["id"] for c in ctx.choices if c["name"] == plan)}, 90.0, "", "csi", features={"csi_level": 5}))
    said = part.ours_only(ctx, recs) if not part.aim(ctx) else [part.aim(ctx)[0]]
    name = {c["id"]: c["name"] for c in ctx.choices}
    return {name[r.action["choice"]] for r in said if r.score < 0}, [name[r.action["choice"]] for r in said if r.score > 0]


def test_snap_untaps_our_lands():
    """tr-r15b ia-seen-04 RogThras 303: it untapped Kinnan's Emergence Zone and Gemstone Caverns."""
    ask = "Select land(s) to untap (selected 0 of 2)"
    assert aimed("Snap", ask, ["Island", "Ancient Tomb"], ["Emergence Zone"]) == ({"Emergence Zone"}, ["Ancient Tomb"])
    assert aimed("Snap", ask, ["Island", "Ancient Tomb"], ["Emergence Zone"], plan="Island") == ({"Emergence Zone"}, [])      # a plan has its own
    assert aimed("Snap", ask, [], ["Emergence Zone"]) == ({"Emergence Zone"}, [])
    assert aimed("Snap", ask, ["Island"], ["Emergence Zone"], goldfish=True) == (set(), [])


def test_quick_reflexes_never_go_to_an_opposing_creature():
    """tr-r15b ia-seen-01 Sisay 121."""
    assert aimed(QUICK, "Select a creature", [], [KINNAN, *LANDS[:1]])[0] >= {KINNAN}
    assert aimed("Snap", "Select a creature", [], [KINNAN, "Basalt Monolith", *LANDS])[0] == set()           # bounce goes where it hurts


def test_quick_reflexes_are_no_removal():
    """tr-r15b ia-seen-01 Sisay 120: the general adviser cast it as removal; the veto was lost beside a remark on a tax."""
    part, ctx = position({"Kinnan": [KINNAN]}, kind="priority", hand=[(QUICK, "cast")])
    key = choice_key(ctx.choices[0])
    say = lambda who, score: Recommendation({"choice": key}, score, "", who)                                        # noqa: E731
    assert [r.score for r in part.small_target_vetoes(ctx, [say("removal", 10.3), say("staple", 0.5)], "priority")] == [-1000.0]
    assert part.small_target_vetoes(ctx, [say("protection", 8.0), say("removal", 3.0)], "priority") == []            # it saves one of ours
