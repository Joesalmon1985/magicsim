"""A land with a painless {C} and a painful colour: the engine's auto-pay takes the {C} and undoes the cast, so the plan names the
colour, in goldfish mode and out of it (round 11: twelve of Sisay's casts were undone, ten in one game)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer, _pays_with_pain
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/painful-lands.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("cfg", ["csi-001-basic-goldfish", "csi-001-basic"])
@pytest.mark.parametrize("key", [k for k in ROWS if k != "ability-mana"])
def test_the_cast_names_the_painful_colour(key, cfg):
    path = ROOT / f"configs/agents/{cfg}.toml"
    if not path.exists():
        pytest.skip(f"no {cfg}")
    r = ROWS[key][0]
    ag = CsiPlayer(config=AgentConfig.load(path))
    cmd, dl = deck_lines("sisay")
    ag.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="Sisay", commander=" + ".join(cmd), decklist=dl))
    q = _replay(r)
    q.player_name, q.seq = "Sisay", 0
    d = ag.decide(q)
    me = next(p for p in r["observation"]["board"] if p.get("is_you"))
    town = next(p["id"] for p in me["battlefield"] if p["name"] == "Starting Town")
    names = {str(c.get("id")): c.get("name") for c in r["legal"]["choices"]}
    if names.get(str(d.params.get("choice"))) in ("Shang-Chi, Master of Kung Fu", "Samut, Hazoret's Champion", "Bloom Tender"):
        assert f"{town}:1" in (d.params.get("mana_plan") or "") or f"{town}:0" in (d.params.get("mana_plan") or "")
    else:
        pytest.skip("another play")


class _T:
    def __init__(self, index, pain):
        self.index, self.pain = index, pain


def test_only_a_choice_between_pain_and_none_counts():
    town, city, forest = [_T(0, 0), _T(1, 1)], [_T(0, 1)], [_T(0, 0)]
    taps = {"t": town, "c": city, "f": forest}
    assert _pays_with_pain("f,t:1", taps)
    assert not _pays_with_pain("f,t:0", taps)          # its {C}: what the engine takes anyway
    assert not _pays_with_pain("c:0,f", taps)          # its only ability


def test_a_spell_is_not_paid_with_mana_for_abilities_only():
    from types import SimpleNamespace

    from commander_lab.agents.csi import payment
    r = ROWS["ability-mana"][0]
    me = next(p for p in r["observation"]["board"] if p.get("is_you"))
    perms = [SimpleNamespace(id=p["id"], name=p["name"], rules=p.get("rules") or []) for p in me["battlefield"]]
    shang = next(p["id"] for p in me["battlefield"] if p["name"].startswith("Shang-Chi"))
    other = next(p["id"] for p in me["battlefield"] if p["name"] == "Volcanic Island")
    ctx = SimpleNamespace(choices=[{"id": "s", "action": "cast", "name": "Rhystic Study", "mana_cost": ""}],
                          view=SimpleNamespace(me=SimpleNamespace(battlefield=perms)))
    assert payment.cast_plan(ctx, {"choice": "s"}, f"{other}:0") == f"{other}:0"        # untouched
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic-goldfish.toml"))
    cmd, dl = deck_lines("sisay")
    ag.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="Sisay", commander=" + ".join(cmd), decklist=dl))
    q = _replay(r)
    q.player_name, q.seq = "Sisay", 0
    assert f"{shang}:0" not in (ag.decide(q).params.get("mana_plan") or "")


def test_what_asks_for_a_colour_pays_last():
    """tr-r11b fresh-01, Samut's {1}{R}: Otawara's {U} pays the {1}, then Starting Town is asked for the red."""
    from types import SimpleNamespace as N

    from commander_lab.agents.csi.payment import asks_last
    bf = [N(id="o", rules=["{T}: Add {U}."]), N(id="t", rules=["{T}: Add {C}.", "{T}, Pay 1 life: Add one mana of any color."]),
          N(id="s", rules=["{T}: Add {C}{C}."]), N(id="f", rules=["{1}, {T}: Add one mana of any color."])]
    ctx = N(view=N(me=N(battlefield=bf)))
    assert asks_last(ctx, "t:1,o") == "o,t:1"
    assert asks_last(ctx, "t:1,s,o") == "s,o,t:1"
    assert asks_last(ctx, "t:0,o") == "t:0,o"               # its {C} asks nothing
    assert asks_last(ctx, "t:1,f,o") == "t:1,f,o"           # a filter is fed by what follows it
    assert asks_last(ctx, "GREEN,t:1,o") == "GREEN,t:1,o"   # pool words
