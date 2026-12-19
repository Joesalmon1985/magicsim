"""Sisay untap loops (commander_lab/agents/csi/sisay_loops.py, issue I-037).

Fixture g5-1041: human benchmark game 5 (play-20261219-145249, server_game_events seq 1041): Sisay 5/5, Selvala
tapped, Ioreth and Marvin (haste from Samut) untapped, every mana source tapped, Emiel in hand, opponents at 26, 26
and 34. Before this module the pilot passed here (the record's AI never ran Ioreth or Marvin). The board is built by
the scratch script mkloops.py from the recorded state; Marvin's granted lines follow the engine's seq-1050 list.
"""
import copy
import json
from pathlib import Path

from commander_lab.agents.csi import sisay_loops as sl
from tests.test_sisay_loop_convert import _agent2, _req2

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/sisay-untap-loops.json").read_text(encoding="utf-8"))
CAT = json.loads((ROOT / "data/catalogue/lab-decks-v1.json").read_text(encoding="utf-8"))["cards"]
MARVIN, IORETH, SELVALA, KIN_MARVIN = "p118", "p107", "p139", "p56"


def _row():
    return copy.deepcopy(ROWS["g5-1041"])


def _me(row):
    return next(s for s in row["observation"]["board"] if s.get("is_you"))


def _perm(row, pid):
    return next(p for p in _me(row)["battlefield"] if p["id"] == pid)


def _prompt(row, decision_type, message, legal):
    r = copy.deepcopy(row)
    r.update(decision_type=decision_type, message=message, legal=legal)
    return r


def _plans(a, row):
    """The agent's decision and every plan the loop search returned for ``row``."""
    seen = []
    real = sl.plan
    sl.plan = lambda b, s0, *x, **k: seen.append(real(b, s0, *x, **k)) or seen[-1]
    try:
        d = a.decide(_req2(row))
    finally:
        sl.plan = real
    return d, seen


def test_g5_1041_finds_the_marvin_ioreth_selvala_loop_and_starts_it():
    row = _row()
    a = _agent2(row)
    d, seen = _plans(a, row)
    lp = seen[0]
    assert lp.win, lp.summary()
    kinds = [s[0] for s in lp.steps]
    # Marvin's copied any-colour line for the first {G}; Ioreth untaps Selvala and Marvin; Marvin's copy of Selvala's
    # X; Sisay finds Derevi while the X pool still covers {W}{U}{B}{R}{G} (the engine offers Sisay only then: run
    # sisloop1), paid by Selvala's tap, Derevi's trigger untapping Selvala; Emiel cast last, the board complete
    assert kinds[:4] == ["many", "untap2", "mx", "search"] and kinds[-1] == "cast", lp.steps
    assert lp.steps[1] == ("untap2", IORETH, SELVALA, MARVIN) or lp.steps[1] == ("untap2", IORETH, MARVIN, SELVALA)
    assert lp.steps[3][1] == "Derevi, Empyrial Tactician"
    assert "kills every opponent: 34/34" in lp.convert
    assert lp.cost < 60
    # first action: Marvin at priority, no mana_plan and auto_tap (a held mana plan makes the bridge answer his
    # ability prompt itself with the first ability: run sisloop1, Ioreth's single untap)
    assert d.params == {"choice": MARVIN, "auto_tap": True}, d.params
    assert "sisay loops: Marvin taps for one G" in d.rationale


def test_g5_1041_marvin_prompts_are_answered_for_the_planned_ability_and_colour():
    row = _row()
    a = _agent2(row)
    a.decide(_req2(row))
    abilities = ["{T}: Add {W}.", "{T}: Add one mana of any color.", "{T}: Untap another target permanent.",
                 "{T}: Untap two other target legendary creatures.",
                 "{G}, {T}: Add X mana in any combination of colors, where X is the greatest power among creatures "
                 "you control."]
    pick = _prompt(row, "GAME_CHOOSE_ABILITY", "Choose spell or ability to play Marvin, Murderous Mimic [030]",
                   {"response_type": "index", "choices": [{"index": i, "description": t}
                                                          for i, t in enumerate(abilities)]})
    d = a.decide(_req2(pick))
    assert str(d.params["choice"]) == "1", d.rationale
    colour = _prompt(row, "GAME_CHOOSE_CHOICE", "Select a color of mana to add",
                     {"response_type": "index", "choices": [{"index": i, "description": c} for i, c in
                                                            enumerate(["Black", "Blue", "Green", "Red", "White"])]})
    d = a.decide(_req2(colour))
    assert str(d.params["choice"]) == "2", d.rationale       # green
    assert "sisay loops" in d.rationale


def _after_marvin_g(row):
    _perm(row, MARVIN)["tapped"] = True
    _me(row)["mana_pool"] = {"G": 1}
    return row


def test_g5_ioreth_untaps_selvala_and_our_marvin_by_id():
    row = _after_marvin_g(_row())
    a = _agent2(row)
    d = a.decide(_req2(row))
    assert d.params == {"choice": IORETH, "auto_tap": True}, d.rationale
    assert "Ioreth of the Healing House untaps" in d.rationale
    # the two-target prompt lists Sisay2's Marvin (p56) too: ours is answered by id, one target at a time
    names = {"p6": "Kinnan, Bonder Prodigy", KIN_MARVIN: "Marvin, Murderous Mimic", "p8": "Sisay, Weatherlight Captain",
             SELVALA: "Selvala, Heart of the Wilds", "p7": "Sisay, Weatherlight Captain",
             MARVIN: "Marvin, Murderous Mimic", "p136": "Samut, Hazoret's Champion"}
    legal = {"response_type": "index", "choices": [{"index": i, "name": n, "id": pid, "target_type": "permanent"}
                                                   for i, (pid, n) in enumerate(names.items())]}
    picked = []
    for k in range(2):
        t = _prompt(row, "GAME_TARGET", f"Select other target legendary creatures (selected {k} of 2, min 2)", legal)
        d = a.decide(_req2(t))
        picked.append(d.params["choice"])
    assert sorted(picked) == sorted([SELVALA, MARVIN]), picked


def test_g5_marvin_x_split_keeps_the_next_search_offered():
    row = _after_marvin_g(_row())
    _perm(row, SELVALA)["tapped"] = False
    _perm(row, MARVIN)["tapped"] = False
    _perm(row, IORETH)["tapped"] = True
    a = _agent2(row)
    d, seen = _plans(a, row)
    assert d.params == {"choice": MARVIN, "auto_tap": True}, d.rationale
    assert "Selvala's X" in d.rationale
    split = _prompt(row, "GAME_GET_MULTI_AMOUNT", "Distribute mana among colors",
                    {"response_type": "multi_amount", "total_min": 5, "total_max": 5,
                     "items": [{"default": 0, "min": 0, "max": 5, "description": c} for c in "WUBRG"]})
    d = a.decide(_req2(split))
    w, u, b, r, g = d.params["amounts"]
    # the next step is Sisay's search: the engine offers it only if the pool covers {W}{U}{B}{R}{G} (run sisloop1)
    assert sum(d.params["amounts"]) == 5 and min(w, u, b, r, g) >= 1, d.params


def test_g5_search_finds_derevi_and_derevi_untaps_the_planned_permanent():
    row = _row()
    me = _me(row)
    _perm(row, MARVIN)["tapped"] = True
    _perm(row, IORETH)["tapped"] = True
    _perm(row, SELVALA)["tapped"] = False
    # the engine offers Sisay only when the pool and plain sources cover {W}{U}{B}{R}{G} (run sisloop1)
    me["mana_pool"] = {"W": 1, "U": 1, "B": 1, "R": 1, "G": 2}
    me["battlefield"].append({"tapped": False, "name": "Emiel the Blessed", "id": "p70", "power": "4",
                              "toughness": "4", "summoning_sick": True,
                              "rules": list(CAT["emiel the blessed"]["rules"])})
    me["hand"] = [h for h in me["hand"] if h["name"] != "Emiel the Blessed"]
    # Emiel is white: Sisay 6/6, Selvala's X 6 (the engine's hints)
    _perm(row, "p7")["power"] = "6"
    _perm(row, "p7")["rules"][-1] = "Colors among other legendary permanents you control: 4 (blue, white, red, green)"
    _perm(row, SELVALA)["rules"][-1] = "Greatest power among creatures you control: 6"
    row["legal"]["choices"] = [{"name": "Sisay, Weatherlight Captain", "index": 0, "action": "activate", "id": "p7",
                                "playable_abilities": ["{W}{U}{B}{R}{G}: Search your library for a legend..."]}]
    a = _agent2(row)
    d = a.decide(_req2(row))
    assert d.params["choice"] == "p7", d.rationale
    assert sorted(d.params["mana_plan"].split(",")) == sorted(["WHITE", "BLUE", "BLACK", "RED", "GREEN"]), d.params
    search = _prompt(row, "GAME_TARGET", "Select a legendary permanent card with mana value less than 6",
                     {"response_type": "index", "choices": [
                         {"index": 0, "name": "Mount Doom", "id": "c0", "target_type": "card"},
                         {"index": 1, "name": "Derevi, Empyrial Tactician", "id": "c1", "target_type": "card"},
                         {"index": 2, "name": "Lotho, Corrupt Shirriff", "id": "c2", "target_type": "card"}]})
    d = a.decide(_req2(search))
    assert d.params == {"choice": "c1"}, d.rationale
    ask = _prompt(row, "GAME_ASK", "Untap that permanent?", {"response_type": "boolean"})
    assert a.decide(_req2(ask)).params == {"choice": "yes"}


def _variant_tyvar():
    """Selvala + Emiel + Tyvar with no Derevi on the battlefield and Sisay's search not offered: Emiel blinks Selvala,
    paid by her own tap (Savannah for her {G}); Tyvar lets the returned Selvala tap at once."""
    row = _row()
    me = _me(row)
    me["battlefield"] = [p for p in me["battlefield"] if p["name"] not in (
        "Ioreth of the Healing House", "Marvin, Murderous Mimic", "Samut, Hazoret's Champion")]
    for p in me["battlefield"]:
        if p["name"] in ("Selvala, Heart of the Wilds", "Savannah"):
            p["tapped"] = False
        if p["name"] == "Sisay, Weatherlight Captain":
            p["power"] = "6"
            p["rules"][-1] = "Colors among other legendary permanents you control: 4 (white, black, red, green)"
        if p["name"] == "Selvala, Heart of the Wilds":
            p["rules"][-1] = "Greatest power among creatures you control: 6"
    me["battlefield"] += [
        {"tapped": False, "name": "Emiel the Blessed", "id": "p900", "power": "4", "toughness": "4",
         "summoning_sick": False, "rules": list(CAT["emiel the blessed"]["rules"])},
        {"tapped": False, "name": "Tyvar, Jubilant Brawler", "id": "p901", "rules": list(CAT["tyvar, jubilant brawler"]["rules"])}]
    me["hand"] = [h for h in me["hand"] if h["name"] != "Emiel the Blessed"]
    row["legal"]["choices"] = [
        {"name": "Emiel the Blessed", "index": 0, "action": "activate", "id": "p900",
         "playable_abilities": ["{3}: Exile another target creature you control, t..."]},
        {"name": "Tyvar, Jubilant Brawler", "index": 1, "action": "activate", "id": "p901",
         "playable_abilities": ["+1: Untap up to one target creature."]}]
    return row


def test_selvala_emiel_tyvar_without_derevi_blinks_selvala_then_finds_derevi():
    row = _variant_tyvar()
    a = _agent2(row)
    d, seen = _plans(a, row)
    lp = seen[0]
    assert lp.win and lp.steps[0][0] == "eblink" and lp.steps[0][1] == SELVALA, lp.steps
    assert any(s[0] == "search" and s[1] == "Derevi, Empyrial Tactician" for s in lp.steps), lp.steps
    assert d.params == {"choice": "p900", "mana_plan": f"{SELVALA},p137:0"}, d.params
    target = _prompt(row, "GAME_TARGET", "Select another target creature you control",
                     {"response_type": "index", "choices": [
                         {"index": 0, "name": "Sisay, Weatherlight Captain", "id": "p7", "target_type": "permanent"},
                         {"index": 1, "name": "Selvala, Heart of the Wilds", "id": SELVALA,
                          "target_type": "permanent"}]})
    assert a.decide(_req2(target)).params == {"choice": SELVALA}


def test_relic_of_legends_pays_the_producers_green_by_tapping_an_idle_legend():
    """The g5 board without Birds and Pilgrim (so Marvin copies no one-mana line) and a tapped Relic of Legends: the
    only {G} is Relic tapping an idle legend (Samut or Sisay); here Marvin has Selvala's X as his only mana line, so
    he is a producer inside a payment."""
    row = _row()
    me = _me(row)
    me["battlefield"] = [p for p in me["battlefield"] if p["name"] not in ("Birds of Paradise", "Avacyn's Pilgrim")]
    _perm(row, MARVIN)["rules"] = [r for r in _perm(row, MARVIN)["rules"]
                                   if r not in ("{T}: Add {W}.", "{T}: Add one mana of any color.")]
    me["battlefield"].append({"tapped": True, "name": "Relic of Legends", "id": "p902",
                              "rules": list(CAT["relic of legends"]["rules"])})
    a = _agent2(row)
    d, seen = _plans(a, row)
    lp = seen[0]
    assert lp.win, lp.summary()
    assert any(isinstance(s[2] if len(s) > 2 else None, tuple) and s[2][0] == "prod" and s[2][2] == "relic"
               for s in lp.steps), lp.steps
    assert d.params["choice"] in (IORETH, MARVIN) and d.params.get("auto_tap"), d.rationale


def test_no_untapper_and_no_emiel_leaves_the_board_to_the_other_experts():
    row = _row()
    me = _me(row)
    me["battlefield"] = [p for p in me["battlefield"] if p["name"] not in (
        "Ioreth of the Healing House", "Marvin, Murderous Mimic")]
    me["hand"] = [h for h in me["hand"] if h["name"] != "Emiel the Blessed"]
    row["legal"]["choices"] = []
    a = _agent2(row)
    d, seen = _plans(a, row)
    assert seen == [] and "sisay loops" not in d.rationale


def test_g5_1037_search_fetches_the_legend_that_completes_a_loop_this_turn():
    """Seq 1037 (power 5, Ioreth untapped, Selvala tapped, no mana, Emiel in hand; candidate list reconstructed from
    the decklist). sisay_dev alone fetched Derevi (overseer's offline check), after which no loop runs this turn:
    no {G} for Selvala. Marvin completes the Marvin + Ioreth + Selvala bootstrap (the g5-1041 board)."""
    row = copy.deepcopy(ROWS["g5-1037"])
    a = _agent2(row)
    d = a.decide(_req2(row))
    pick = next(c["name"] for c in row["legal"]["choices"] if c["id"] == d.params["choice"])
    assert pick == "Marvin, Murderous Mimic", d.rationale
    assert "completes a loop board this turn" in d.rationale


def test_relic_of_legends_counts_in_development_units():
    """sisay_dev's mana units: Relic of Legends adds one any-colour unit per untapped legendary creature of ours that
    makes no mana itself (g5-1041 board: Sisay, Ioreth, Samut untapped; Marvin makes mana of his own, Selvala is
    tapped); next turn every such legend counts."""
    from commander_lab.agents.csi import sisay_dev as sd
    row = _row()
    _me(row)["battlefield"].append({"tapped": True, "name": "Relic of Legends", "id": "p902",
                                    "rules": list(CAT["relic of legends"]["rules"])})
    got = {}
    real = sd.units_now
    sd.units_now = lambda ctx: got.setdefault("ctx", ctx) and real(ctx)
    try:
        _agent2(row).decide(_req2(row))
    finally:
        sd.units_now = real
    ctx = got["ctx"]
    wubrg = frozenset("WUBRG")
    assert sd.relic_units(ctx, False, now=True) == [wubrg] * 3
    assert len(sd.relic_units(ctx, False, now=False)) == 4      # Selvala untaps
    assert sd.relic_units(ctx, True, now=True) == []            # Collector Ouphe
