"""What Hashaton's next turn is made of: the spells it allows, and a card known to be on top of the library. The rows are those of
test_hashaton_regain.py (training round 16, ia-seen-03 rows 307 and 309)."""
from commander_lab.agents.csi import enters_exec, hashaton_dev
from tests.test_hashaton_regain import CONSULT, SYMMETRY, _name, _row, _without
from tests.test_pact_debt import _ctx, _me, _pilot, _request


def _next(row, casts=0):
    p = _pilot("Hashaton")
    ctx = _ctx(p, row)
    p.memory.__dict__["csi_noncreature"] = ctx.memory.__dict__["csi_noncreature"] = (row["turn"], casts)
    now = enters_exec.position(p, ctx)
    return now, hashaton_dev.next_turn(now)


def test_the_one_spell_of_this_turn_does_not_count_against_the_next():
    """Deafening Silence (Sisay's) is in play: one noncreature spell a turn, for everybody."""
    now, later = _next(_row())
    assert (now.hate.noncreature_left, later.hate.noncreature_left) == (1, 1)
    now, later = _next(_row(), casts=1)
    assert (now.hate.noncreature_left, later.hate.noncreature_left) == (0, 1)
    row = _row()
    for b in row["observation"]["board"]:
        b["battlefield"] = [c for c in b["battlefield"] if c["name"] != "Deafening Silence"]
    assert _next(row, casts=1)[1].hate.noncreature_left > 90


def test_the_search_takes_the_card_it_was_cast_for_and_knows_it_on_top():
    """The spell that searches is this turn's one noncreature spell; next turn allows one again."""
    row = _without(_row(), "hand", SYMMETRY)
    p, m = _pilot("Hashaton"), _me(row)
    seen = {c["name"] for zone in ("hand", "graveyard", "battlefield", "exile") for c in m.get(zone) or []}
    row.update(decision_type="GAME_TARGET", message="Select a card",
               legal={"response_type": "index", "choices": [{"index": i, "id": f"L{i}", "name": n, "target_type": "card"}
                                                            for i, n in enumerate(sorted(set(p.deck_cards) - seen))]})
    row["observation"]["stack"] = [{"owner": m["name"], "name": SYMMETRY}]
    assert _name(row, p.decide(_request(row))) == CONSULT and p.csi_top == [CONSULT]


def test_no_search_shuffles_the_known_card_away():
    row = _without(_row("combat"), "hand", SYMMETRY)
    p = _pilot("Hashaton")
    p.csi_top = [CONSULT]
    assert p.decide(_request(row)).params["choice"] == "no"
    q = hashaton_dev.next_turn(enters_exec.position(p, _ctx(p, row)))
    assert CONSULT in q.hand and CONSULT not in q.lib and q.hate.noncreature_left == 1
    lost = hashaton_dev.next_turn(enters_exec.position(p, _ctx(p, row)), drawn=False)
    assert CONSULT in lost.lib and CONSULT not in lost.hand
