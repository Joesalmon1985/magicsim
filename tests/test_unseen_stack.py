"""An ability on the stack that our view leaves out, because its owner has left the game: a placeholder stands for it (coordinator.begin)."""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import coordinator, win_search
from commander_lab.agents.csi.interact.threats import opposing_combo_on_stack, stack_threats
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import CAT, ROOT

ROWS = json.loads((ROOT / "tests/fixtures/unseen-stack.json").read_text(encoding="utf-8"))
INSTANTS, SPELLS = "Play instants and activated abilities", "Play spells and abilities"


def pilot(row, deck, cfg="csi-001"):
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{cfg}.toml"), catalogue=CAT)
    ag.csi_params.decision_ms = 0
    cmd, dl = deck_lines(deck)
    ag.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd), decklist=dl))
    return ag


def ask(ag, row):
    q = _replay(row)
    q.player_name = row["player"]
    d = ag.decide(q)
    return next((c.get("name") for c in row["legal"].get("choices") or [] if str(c.get("id")) == str(d.params.get("choice"))), d.params.get("choice")), d


def hidden(row):
    """The same position while an ability we are not shown is on the stack: an opponent is gone, no sorcery-speed spell is offered."""
    r = json.loads(json.dumps(row))
    r["message"] = INSTANTS
    gone = next(p for p in reversed(r["observation"]["board"]) if p["name"] != r["player"])
    gone.update(life=0, battlefield=[])
    r["legal"]["choices"] = [c for c in r["legal"].get("choices") or [] if "Instant" in ((CAT.get(c.get("name")) or {}).get("types") or [])]
    return r


@pytest.mark.parametrize("key", ["kinnan-376", "kinnan-378", "kinnan-381"])
def test_what_we_are_not_shown_resolves_first(key):
    """The owner's second game of 23 December: Kinnan dug again and again above a trigger whose owner had conceded."""
    got, d = ask(pilot(ROWS[key], "kinnan"), ROWS[key])
    assert got == "no" and "resolve" in d.rationale


# No other deck has met this in a recorded game: these are recorded winning turns with an ability of a player who left put on the stack.

def test_a_committed_win_waits_for_it_and_goes_on():
    row = ROWS["sisay"]
    ag = pilot(row, "sisay", "csi-001-basic")
    _, d = ask(ag, row)
    plan = ag.memory.__dict__[coordinator.WIN]
    assert plan is not None and d.params["choice"] != "no"
    got, waits = ask(ag, hidden(row))
    assert got == "no" and "let our step resolve" in waits.rationale and ag.memory.__dict__[coordinator.WIN] is plan
    assert ask(ag, row)[1].params["choice"] == d.params["choice"]


def test_a_turn_plan_keeps_its_sorcery_for_after_it():
    """tr-r13b fresh-04 Blue Farm: the second of five steps is Diabolic Intent.

    Brain Freeze is put in exile: with it in the graveyard the Diamond in hand starts the loop at once, and no plan is made. That win is real:
    the Diamond's {U}{U}{U}, eleven cards to exile once the hand is discarded, Brain Freeze for 6, 12, 18, 24 and the rest of the 77 cards, six
    exiled for each further one, and the last Diamond's blue for Thassa's Oracle: twelve spells, against one for every three cards with
    Grinding Station."""
    land, sorcery = json.loads(json.dumps([ROWS["bluefarm-1"], ROWS["bluefarm-2"]]))
    assert "breach_led_brainfreeze" in ask(pilot(land, "bluefarm"), land)[1].rationale
    for row in (land, sorcery):
        me = next(p for p in row["observation"]["board"] if p["name"] == row["player"])
        me["graveyard"] = [c for c in me["graveyard"] if c["name"] != "Brain Freeze"]
        me["exile"] = [*(me.get("exile") or []), {"name": "Brain Freeze"}]
    ag = pilot(land, "bluefarm")
    assert ask(ag, land)[0] == "Underground Sea"
    plan = ag.turn_plan
    got, d = ask(ag, hidden(sorcery))
    assert got == "no" and "trigger to resolve" in d.rationale and ag.turn_plan is plan
    assert ask(ag, sorcery)[0] == "Diabolic Intent" and ag.turn_plan is plan


def ctx_of(message=INSTANTS, stack=(), my_turn=True, main=True, kind="priority"):
    return NS(kind=kind, req=NS(message=message), memory=NS(), view=NS(my_turn=my_turn, is_main_phase=main, stack=list(stack), turn=5,
                                                                       me=NS(name="Us"), opponents=[NS(name="Kinnan", battlefield=[])]))


@pytest.mark.parametrize("case", [dict(message=SPELLS), dict(stack=[{"name": "Sol Ring", "owner": "Kinnan"}]), dict(my_turn=False),
                                  dict(main=False), dict(kind="target")])
def test_otherwise_the_stack_is_as_shown(case, monkeypatch):
    monkeypatch.setattr(coordinator, "live_step", lambda *a: None)
    ctx = ctx_of(**case)
    before = list(ctx.view.stack)
    coordinator.begin(ctx)
    assert ctx.view.stack == before


def test_the_placeholder_is_nobodys_threat_or_target(monkeypatch):
    from commander_lab.agents.competitive.specialists import counter_applies, danger_of
    from commander_lab.agents.csi.specialist import _ours_item
    monkeypatch.setattr(coordinator, "live_step", lambda *a: None)
    ctx = ctx_of()
    ctx.catalogue = CAT
    coordinator.begin(ctx)
    it, = ctx.view.stack
    assert win_search.unseen_stack(ctx) and not _ours_item(ctx, it) and coordinator._passive(it)
    assert stack_threats(ctx.view) == [] and opposing_combo_on_stack(ctx.view) is None
    assert danger_of(it["name"], ctx, is_ability=True) == 0 and not it.get("targets")
    assert not any(counter_applies(ctx, n, it) for n in ("Force of Will", "Swan Song", "Flusterstorm", "Mental Misstep"))
