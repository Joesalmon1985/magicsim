"""Blocks that let a survivable attack kill us, and planeswalkers never attacked: training round 13, replayed from the seats' own
decision records, each with its near miss."""

from commander_lab.agents.csi import blocks
from commander_lab.agents.generalist.combat import Fighter
from tests.test_pay_legal_mana import _agent, _decide, _me, _perm, _players, _row


# ---- blocks ----------------------------------------------------------------------------------------------------------

def _f(i, power, toughness, value=2.0, keywords=(), commander=False, dealt=0):
    f = Fighter(i, i, power, toughness, set(keywords), value, "", commander)
    f.commander_damage = {"Me": dealt}
    return f


class _Ctx:
    def __init__(self, life):
        self.view = type("V", (), {"me": type("M", (), {"name": "Me", "life": life})(), "perms_by_id": {}})()


def _best(life, foes, mine):
    got, lives, whole = blocks.best_blocks(_Ctx(life), foes, mine)
    assert whole
    return {a: sorted(b.id for b in bs) for a, bs in got.items()}, lives


def test_the_block_we_live_through_comes_first():
    d = _decide(_agent(_row("BlueFarm-fresh-01-310")), _row("BlueFarm-fresh-01-310"))
    assert d.params["blockers"] == "p344:p10"


def test_with_life_to_spare_the_usual_block_stands():
    row = _row("BlueFarm-fresh-01-310")
    _me(row)["life"] = 25
    d = _decide(_agent(row), row)
    assert d.params["blockers"] == "p344:p105" and "survive" not in d.rationale


def test_when_no_block_survives_it_is_said():
    row = _row("BlueFarm-fresh-01-310")
    _me(row)["life"] = 2
    d = _decide(_agent(row), row)
    assert "no block survives" in d.rationale and d.params["blockers"] == "p344:p105"      # nothing more is thrown away


def test_menace_needs_two_blockers():
    foes = [_f("m", 5, 5, keywords=["menace"]), _f("s", 2, 2)]
    assert _best(4, foes, [_f("a", 1, 1)]) == ({}, False)
    got, lives = _best(4, foes, [_f("a", 1, 1), _f("b", 1, 1)])
    assert lives and got == {"m": ["a", "b"]}


def test_twenty_one_from_a_commander_kills_at_any_life():
    foes = [_f("c", 3, 3, commander=True, dealt=18), _f("big", 6, 6)]
    got, lives = _best(30, foes, [_f("a", 1, 1)])
    assert lives and got == {"c": ["a"]}
    foes[0].commander_damage = {"Me": 17}           # near miss: twenty
    got, lives = _best(30, foes, [_f("a", 1, 1)])
    assert lives and "c" not in got


def test_trample_goes_over_a_small_blocker():
    foe = [_f("t", 6, 6, keywords=["trample"])]
    assert not _best(5, foe, [_f("a", 1, 1)])[1]
    assert _best(6, foe, [_f("a", 1, 1)])[1]


# ---- planeswalkers ---------------------------------------------------------------------------------------------------

def _attack(key, target, change=None, agent=None):
    row, aim = _row(key), _row(target)
    if change:
        change(row)
        change(aim)
    a = _agent(row, agent)
    return _decide(a, row), _decide(a, aim)


def test_attackers_that_kill_a_planeswalker_are_sent_at_it():
    for key, target in (("RogThras--seen-03-144", "RogThras--seen-03-145"), ("Kinnan--seen-03-148", "Kinnan--seen-03-149")):
        d, t = _attack(key, target)
        assert d.params["attackers"] != "all" and "Teferi" in d.rationale
        assert t.params["choice"] == "p56"


def _loyal(n):
    def change(row):
        p = _perm(row, "p56")
        p["loyalty"] = n
        p["counters"] = {"loyalty": n}
    return change


def test_a_planeswalker_they_cannot_kill_is_left_alone():
    d, t = _attack("Kinnan--seen-03-148", "Kinnan--seen-03-149", _loyal(9))
    assert "Teferi" not in d.rationale and t.params["choice"] != "p56"


def test_the_attack_that_kills_a_player_is_not_split():
    def change(row):
        for q in _players(row):
            if not q.get("is_you"):
                q["life"] = 1 if q["name"] in ("RogThras", "BlueFarm") else q["life"]
    d, t = _attack("Kinnan--seen-03-148", "Kinnan--seen-03-149", change)
    assert t.params["choice"] != "p56"


def test_goldfish_play_goes_for_the_players():
    d, t = _attack("Kinnan--seen-03-148", "Kinnan--seen-03-149", agent="csi-001-goldfish")
    assert t.params["choice"] != "p56"


# ---- a planeswalker that outlives the attack (a person's Tevesh Szat, Doom of Fools, 26 Dec 2026) --------------------

def _stranger(n):
    def change(row):
        _loyal(n)(row)
        _perm(row, "p56")["name"] = "Tevesh Szat, Doom of Fools"      # a card the catalogue does not have
    return change


def test_a_planeswalker_the_table_can_bring_down_is_worn_down():
    d, t = _attack("Kinnan--seen-03-148", "Kinnan--seen-03-149", _loyal(5))
    assert "Teferi" in d.rationale and t.params["choice"] == "p56", d.rationale


def test_a_planeswalker_is_known_by_its_loyalty():
    d, t = _attack("Kinnan--seen-03-148", "Kinnan--seen-03-149", _stranger(1))
    assert "Tevesh Szat" in d.rationale and t.params["choice"] == "p56", d.rationale


def test_a_player_the_attack_brings_near_death_is_attacked():
    def change(row):
        _loyal(5)(row)
        for q in _players(row):
            if not q.get("is_you"):
                q["life"] = 6
    d, t = _attack("Kinnan--seen-03-148", "Kinnan--seen-03-149", change)
    assert "Teferi" not in d.rationale and t.params["choice"] != "p56", d.rationale
