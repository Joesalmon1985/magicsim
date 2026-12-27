"""What round 24 left open of its wins (tr-r24 24, 26, 27, 17, 51), asked again as recorded. Beside each: the same mistake reached another way, and a near board
where the old answer stays."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-wins2.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def tap(me, *names):
    for n in names:
        next(p for p in me["battlefield"] if p["name"] == n and not p.get("tapped"))["tapped"] = True


# ---- Earthcraft pays an ability from any basic (tr-r24 gf-fresh-03 s0 rows 39, 82, RogThras; F-024) -------------------------------------------

LOOK = {"name": "Thrasios, Triton Hero", "id": "p10", "action": "activate", "playable_abilities": ["{4}: Scry 1, then reveal the top card of your library. ..."]}


@pytest.mark.parametrize("key", ["an Island and Earthcraft", "an Island and Earthcraft, a turn later"])
def test_the_look_is_paid_through_an_island(key):
    name, why = ask(key)
    assert name == "Earthcraft" and "untap Island for Thrasios' draw" in why


def test_the_last_creature_tapped_is_thrasios_himself():
    """His ability has no {T}: with Rograkh tapped he is the fourth mana."""
    def later(row, me):
        tap(me, "Rograkh, Son of Rohgahh")
        me["mana_pool"] = {"U": 1}
    name, why = ask("an Island and Earthcraft", later)
    assert name == "Earthcraft" and "tap Thrasios, Triton Hero, untap Island" in why

    def paid(row, me):
        tap(me, "Rograkh, Son of Rohgahh", "Thrasios, Triton Hero")
        me["mana_pool"] = {"U": 2}
        row["legal"]["choices"].append(LOOK)
    assert ask("an Island and Earthcraft", paid)[0] == "Thrasios, Triton Hero"


def test_no_creature_is_tapped_where_it_does_not_pay():
    """Three mana, and a basic that is none: the old answer."""
    for change in (lambda row, me: tap(me, "Mox Diamond"),
                   lambda row, me: next(p for p in me["battlefield"] if p["name"] == "Island").update(name="Steam Vents", rules=["({T}: Add {U} or {R}.)"], id="x9")):
        assert ask("an Island and Earthcraft", change)[0] == "no"


def test_a_loops_next_ability_is_paid_through_an_island_as_well(monkeypatch):
    """The other caller: Oboro's {2} one mana short, the basic an Island (tests/test_r24_wins.py has it with a Forest)."""
    from tests import test_r24_wins as first
    monkeypatch.setattr(planning, "ROWS", first.ROWS)

    def island(row, me):
        first._no_sphere(row, me)
        for p in me["battlefield"]:
            if p["name"] == "Forest":
                p.update(name="Island", rules=["({T}: Add {U}.)"], supertypes=["Basic"], subtypes=["Island"])
    name, why = ask("Oboro short of one mana", island)
    assert name == "Earthcraft" and "oboro_talon_cradle" in why, (name, why)


# ---- Underworld Breach casts a rock again (tr-r24 gf-fresh-06 s2 row 78, RogSi; n 26) --------------------------------------------------------------

def _at_breach():
    """The model's position of row 78 (4 life, {C}{C} floating) once Grim Monolith, Rain of Filth and Beseech the Mirror have put Underworld Breach into play."""
    from commander_lab.agents.csi import validate
    from commander_lab.agents.csi.bf_model import actions, apply
    from commander_lab.agents.csi.model import relevant_cards
    seen, settle = [], validate.settle

    def spy(player, ctx, *rest):
        seen.append((player.csi_valuer, ctx.csi.state))
        return settle(player, ctx, *rest)
    validate.settle = spy
    try:
        said = ask("Beseech for Underworld Breach")
    finally:
        validate.settle = settle
    V, first = seen[0]
    s = first
    for card, target in (("Rograkh, Son of Rohgahh", ""), ("Grim Monolith", ""), ("Rain of Filth", ""), ("Beseech the Mirror", "Underworld Breach")):
        s = apply(s, next(a for a in actions(s, V.catalogue, relevant_cards(s, V.catalogue)) if a.card == card and (not target or a.target == target and "free" in a.extra)), V.catalogue)
    return said, V, first, s


def test_the_win_through_a_bargained_search_for_underworld_breach_is_verified():
    said, V, first, breach = _at_breach()
    w = V.win(first)
    assert w.won and w.risk == 0 and any(a.card == "Beseech the Mirror" and a.target == "Underworld Breach" for a in w.acts), w
    assert said[0] == "Rograkh, Son of Rohgahh" and "[win]" in said[1]                 # it costs nothing, and gives Springleaf Drum its creature
    assert V.win(breach).won


def test_a_rock_is_cast_again_with_breach_where_it_makes_mana():
    from commander_lab.agents.csi.bf_model import actions
    from commander_lab.agents.csi.model import replace
    _said, V, _first, s = _at_breach()

    def escapes(x):
        return {a.card for a in actions(x, V.catalogue, set()) if a.kind == "escape"} & {"Springleaf Drum", "Mana Vault", "Grim Monolith"}
    assert escapes(s) == {"Springleaf Drum"}
    vault = replace(s, battlefield=s.battlefield - {"Mana Vault"}, graveyard=s.graveyard | {"Mana Vault"})
    assert escapes(vault) == {"Springleaf Drum", "Mana Vault"}
    assert escapes(replace(vault, tapped_bodies=len(vault.bodies))) == {"Mana Vault"}   # no creature to tap
    assert not escapes(replace(vault, artifact_lock=True)) and not escapes(replace(vault, sorcery=False)) and not escapes(replace(vault, breach=False))
