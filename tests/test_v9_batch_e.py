"""What round tr-v9's games showed about an attack that is set, payments under a lock, the last life, endless mana and lock pieces of our own."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-batch-e.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def paid_with(key, change=None):
    """(the card chosen, the names of the permanents its payment taps, the ids)."""
    got, plain = [], planning.CsiPlayer.decide
    with pytest.MonkeyPatch.context() as m:
        m.setattr(planning.CsiPlayer, "decide", lambda self, req: got.append((req, plain(self, req))) or got[-1][1])
        name = ask(key, change)[0]
    req, d = got[-1]
    me = next(q for q in req.observation["board"] if q.get("is_you"))
    ids = [e.partition(":")[0] for e in str(d.params.get("mana_plan") or "").split(",") if e]
    return name, [p["name"] for i in ids for p in me["battlefield"] if p["id"] == i], ids


# -- an attack that wins, and an opponent acts before it ----------------------------------------------------------------------------
def test_nothing_is_cast_while_the_attack_survives_the_answer():
    pick, why = ask("one attacker taken")                                   # ia-fresh-05 s3 row 635: Valley Floodcaller, then Chord of Calling with the army's mana
    assert pick == "no" and "survives" in why


def _wipes(row, me):
    row["observation"]["stack"] = [{"owner": "Hashaton", "name": "Cyclonic Rift", "ability_text": "", "targets": []}]


def test_an_answer_that_saves_the_attack_is_cast_and_taps_no_attacker():
    pick, why = ask("one attacker taken", _wipes)
    assert pick in ("Swan Song", "Pact of Negation", "Force of Will", "Force of Negation", "Fierce Guardianship", "Commandeer", "Mental Misstep"), (pick, why)


def _only_swan_song(row, me):
    _wipes(row, me)
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] in ("Swan Song", "Chord of Calling")]
    me["hand"] = [h for h in me["hand"] if h["name"] in ("Swan Song", "Chord of Calling")]


def test_an_answer_is_paid_without_what_the_attack_needs():
    name, taps, ids = paid_with("one attacker taken", _only_swan_song)      # every land is tapped: one spare attacker pays, the smallest that has the colour
    assert name == "Swan Song" and len(ids) == 1, (name, taps)


def _aimed_at(card):
    def change(row, me):
        up = [p for p in me["battlefield"] if not p.get("tapped") and p.get("power")]
        for p in up[4:]:
            p["tapped"] = True                                               # four attackers are left, one more than there are opponents
        row["observation"]["stack"][0]["targets"] = [{"name": card, "id": next(p["id"] for p in me["battlefield"] if p["name"] == card)}]
    return change


def test_with_no_attacker_to_spare_the_answer_is_given():
    pick, why = ask("one attacker taken", _aimed_at("Badgermole Cub"))      # three left for three opponents, one of them with a blocker
    assert pick == "Pact of Negation" and "the attack that wins is kept" in why


# -- a win by attack belongs to the turn's attack ------------------------------------------------------------------------------------
def test_after_combat_the_army_is_for_the_next_turn():
    pick, why = ask("after combat")                                         # ia-fresh-05 s3 row 702: "wins this turn" with no attack left
    assert pick == "The Unbeatable Squirrel Girl" and "wins this turn" not in why and "next turn" in why


def test_before_combat_the_same_army_wins_this_turn():
    def before(row, me):
        row["step"] = "PRECOMBAT_MAIN"
    assert "wins this turn" in ask("after combat", before)[1]


# -- artifacts whose abilities are switched off pay for nothing (F-242) ----------------------------------------------------------------
def test_an_answer_announced_as_free_is_not_paid_with_silenced_treasures():
    pick, why = ask("answer under a lock")                                  # ia-seen-18 s2 rows 347, 348: Force of Negation at the winning Finale was undone
    assert pick == "0", why


def _no_lock(row, me):
    for q in row["observation"]["board"]:
        q["battlefield"] = [p for p in q["battlefield"] if p["name"] != "Collector Ouphe"]
        for p in q["battlefield"]:
            p["rules"] = [r for r in p.get("rules") or [] if "Collector Ouphe" not in r]


def test_with_the_lock_gone_the_mana_pays_on_another_players_turn():
    assert ask("answer under a lock", _no_lock)[0] == "1"


def _seven_cards(row, me):
    me["hand"] = [h for h in me["hand"] if h["name"] != "Sevinne's Reclamation"]


def test_a_petal_is_not_cast_for_mana_it_cannot_make():
    assert ask("petal under a lock", _seven_cards)[0] != "Lotus Petal"
    assert ask("petal under a lock")[0] == "Lotus Petal"                    # ia-seen-18 s3 row 411: with eight cards it saves us a discard
    assert ask("petal under a lock", lambda row, me: (_no_lock(row, me), _seven_cards(row, me)))[0] == "Lotus Petal"


# -- our last life pays for nothing (F-168) ---------------------------------------------------------------------------------------------
def test_a_counter_is_not_paid_with_our_last_life():
    assert ask("one life")[0] == "no"                                       # ia-fresh-05 s2 row 479: Force of Will with Mana Confluence at 1 life


def _more_land(row, me):
    me["battlefield"].append({**next(p for p in me["battlefield"] if p["name"] == "Tundra"), "id": "p999"})


def test_with_another_land_the_counter_is_cast_and_the_life_stays():
    name, taps, _ids = paid_with("one life", _more_land)
    assert name == "Force of Will" and len(taps) == 5 and "Mana Confluence" not in taps


def test_a_card_to_exile_is_no_way_out_at_one_life():
    def blue(row, me):
        me["hand"].append({"name": "Twincast", "id": "p998", "mana_cost": "{U}{U}"})
    assert ask("one life", blue)[0] == "no"

    def two(row, me):
        blue(row, me)
        me["life"] = 2
    assert ask("one life", two)[0] == "Force of Will"


def test_what_saves_us_takes_the_life_that_is_lost_anyway():
    name, taps, _ids = paid_with("grace")                                   # row 473: Godless Shrine paid, and the five lands left for Force of Will held Mana Confluence
    assert name == "Angel's Grace" and taps == ["Mana Confluence"]


# -- an endless engine makes enough to start again (tr-v9 ia-fresh-05 s1) -----------------------------------------------------------------
def test_an_endless_engine_keeps_its_next_untap_when_it_casts_the_finisher():
    pick, why = ask("finisher countered")                                   # row 258: Finale took all 48 mana, Mindbreak Trap exiled it and Basalt Monolith stayed tapped
    assert pick == "Basalt Monolith" and "pool 45 of 48" in why


def _made(row, me):
    me["mana_pool"] = {**me["mana_pool"], "C": 48}


def test_with_the_untap_beside_it_the_finisher_is_cast():
    assert ask("finisher countered", _made)[0] == "Finale of Devastation"


def _countered(row, me):
    me["mana_pool"] = {"C": 3, "U": 1}
    me["exile"] = [*(me.get("exile") or []), next(h for h in me["hand"] if h["name"] == "Finale of Devastation")]
    me["hand"] = [h for h in me["hand"] if h["name"] != "Finale of Devastation"]
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Finale of Devastation"]


def test_after_the_counterspell_the_engine_starts_again():
    pick, why = ask("finisher countered", _countered)
    assert pick in ("Basalt Monolith", "Mana Vault") and "engine Basalt Monolith; dig Kinnan" in why, (pick, why)


def _nothing_kept(row, me):
    _countered(row, me)
    me["mana_pool"] = {"U": 1}


def test_without_that_mana_the_turn_was_over():
    assert "engine Basalt Monolith" not in ask("finisher countered", _nothing_kept)[1]


def _goldfish(monkeypatch):
    from commander_lab.agents.csi import win_search
    plain = win_search.position

    def alone(*a, **k):
        return plain(*a, **{**k, "goldfish": True})
    monkeypatch.setattr(win_search, "position", alone)


def test_alone_at_the_table_nothing_more_is_made(monkeypatch):
    _goldfish(monkeypatch)
    assert ask("finisher countered")[0] == "Finale of Devastation"


# -- our own lock piece locks us too (tr-v9 ia-seen-18 s0) ----------------------------------------------------------------------------------
ARTIFACTS = ("Mana Vault", "Treasure Token", "Springleaf Drum", "Lotus Petal", "Mox Amber")


def test_our_ouphe_is_not_cast_for_mana_where_it_costs_us_more():
    pick, why = ask("own Ouphe")                                            # row 334: one mana gained, Mana Vault, two Treasures and Springleaf Drum lost
    assert pick != "Collector Ouphe", why


def test_a_position_that_adds_it_counts_no_artifact_any_more():
    from commander_lab.agents.csi import win_search
    from tests.test_bf_payoff import CAT
    pos = win_search.Pos.__new__(win_search.Pos)
    pos.__dict__.update(cat=CAT, name="us", bf=[], opps=(), serial=0, copies={}, hate=win_search.Hate(), _src=None, _cards={})
    vault = pos.add("Mana Vault")
    assert not pos.off(vault)
    pos.add("Collector Ouphe")
    assert pos.off(vault)


def test_without_artifacts_of_ours_it_may_still_come_down_for_its_mana():
    def bare(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] not in ARTIFACTS]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] in ("Collector Ouphe", "no") or not c.get("name")]
        me["hand"] = [h for h in me["hand"] if h["name"] == "Collector Ouphe"]
    assert ask("own Ouphe", bare)[0] == "Collector Ouphe"


# -- a permanent's mana is read once for a search (tr-v9 ia-fresh-05 s3 rows 267, 268: 34 s a prompt) -----------------------------------------
def test_what_a_search_remembers_of_a_permanent_is_what_it_would_read(monkeypatch):
    from commander_lab.agents.csi import resources, rog_setup, work
    plain, seen = rog_setup.SetupPos.sources, []

    def both(self):
        if self._src is None:
            before = work.NOW.spent
            got, spent = plain(self), work.NOW.spent - before
            ctx = rog_setup._view(self)
            haste = resources.haste_for_abilities(ctx.view)
            up = [p for p in self.bf if not p.tapped and (p.rules or not p.is_token) and not self.off(p)
                  and not (p.is_creature and p.summoning_sick and not (haste or p.has("haste")))]
            read = [s for p in up for s in resources.perm_sources(ctx, p, creatures=sum(q.is_creature for q in self.bf), ouphe=False, check_tap=False,
                                                                  kinnan=any(q.name == rog_setup.KINNAN for q in self.bf), cubs=resources.cubs(ctx.view))]
            seen.append(([s for s in got if s.rank not in ((2,), (9,))] == read, spent in (0, pytest.approx(len(up) * work.READ))))
        return plain(self)
    monkeypatch.setattr(rog_setup.SetupPos, "sources", both)
    ask("own Ouphe")
    ask("one attacker taken", lambda row, me: row["observation"].update(stack=[]))
    assert len(seen) > 20 and all(a and b for a, b in seen), (len(seen), sum(not a for a, _b in seen), sum(not b for _a, b in seen))


# -- an answer that takes one attacker of an attack that stays lethal (tr-v9 ia-fresh-05 s2) --------------------------------------------------
def test_one_of_many_attackers_is_no_answer():
    assert ask("one of many")[0] == "no"                                    # row 381: 43 attackers, 2246 damage against 23 life


def test_the_attacker_that_makes_it_lethal_is_answered():
    def alone(row, me):
        them = next(q for q in row["observation"]["board"] if q["name"] == "RogThras")
        them["battlefield"] = [p for p in them["battlefield"] if not p.get("power") or p["name"] == "Sowing Mycospawn"]
        me["battlefield"] = [p for p in me["battlefield"] if not p.get("power")]
    assert ask("one of many", alone)[0] == "Into the Flood Maw"


# -- a spell whose worth is our own permanent back in hand goes at that permanent (F-001) -------------------------------------------------------
def _meant_for(monkeypatch, target):
    """Chain of Vapor on the stack, asked for its target, cast by the planner for ``target``."""
    from types import SimpleNamespace

    from commander_lab.agents.csi import bound, intent
    act, plain = SimpleNamespace(kind="cast", card="Chain of Vapor", target=target, extra=()), planning.CsiPlayer.decide

    def decide(self, req):
        view = SimpleNamespace(me=SimpleNamespace(battlefield=_perms(req, True)), opponents=[SimpleNamespace(battlefield=_perms(req, False))])
        aim = bound.of_act(act, view).get("aim")
        spell = req.observation["stack"][-1]
        self.memory.__dict__[intent.OPEN] = [intent.Intent(req.turn, "Chain of Vapor", str(spell.get("id")), "progress", "csi", 5, aim=aim, clock={"RogThras": 0.0})] if aim else []
        return plain(self, req)
    monkeypatch.setattr(planning.CsiPlayer, "decide", decide)
    return ask("Chain at our Oracle")


def _perms(req, ours):
    from types import SimpleNamespace
    return [SimpleNamespace(name=p["name"], id=p["id"]) for q in req.observation["board"] if bool(q.get("is_you")) == ours for p in q["battlefield"]]


def test_a_bounce_cast_for_our_own_permanent_goes_at_it(monkeypatch):
    assert _meant_for(monkeypatch, "Thassa's Oracle")[0] == "Thassa's Oracle"          # ia-seen-18 s3 rows 390, 391


def test_a_bounce_cast_at_an_opponent_is_still_aimed_when_it_is_asked(monkeypatch):
    assert _meant_for(monkeypatch, "Mana Vault")[0] == "The Unbeatable Squirrel Girl"


# -- Chrome Mox: the cast and the imprint give one answer (F-094) ------------------------------------------------------------------------------
def test_with_more_than_seven_cards_the_imprint_costs_nothing():
    assert ask("imprint asked")[0] == "yes"                                 # ia-fresh-05 s3 row 685: declined with 37 cards in hand


def _holding(*names):
    def change(row, me):
        me["hand"] = [h for h in me["hand"] if h["name"] in names]
        for p in me["battlefield"]:
            p["tapped"] = p["tapped"] or bool(p.get("power"))                # no attack is set
        if "Imprint" not in row["message"]:
            row["observation"]["stack"] = []
            row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") == "Chrome Mox" or not c.get("name")]
    return change


def test_a_mox_whose_imprint_will_be_declined_is_not_cast():
    assert ask("imprint asked", _holding("Spellseeker", "Commandeer"))[0] == "no"
    assert ask("Mox for nothing", _holding("Chrome Mox", "Spellseeker", "Commandeer"))[0] == "no"


def test_with_a_full_hand_the_mox_is_cast():
    def full(row, me):
        keep = [h["name"] for h in me["hand"]]
        _holding(*keep)(row, me)
    assert ask("Mox for nothing", full)[0] == "Chrome Mox"


# -- Cursed Totem forbids the Squirrel Girl's ability in every line that uses it (F-178) --------------------------------------------------------
def test_under_cursed_totem_no_line_of_her_ability_is_planned():
    assert "towards squirrel" not in ask("Totem")[1]             # ia-fresh-04 s2 row 106

    def free(row, me):
        for q in row["observation"]["board"]:
            q["battlefield"] = [p for p in q["battlefield"] if p["name"] != "Cursed Totem"]
            for p in q["battlefield"]:
                p["rules"] = [r for r in p.get("rules") or [] if "Cursed Totem" not in r]
    assert "towards squirrel" in ask("Totem", free)[1]


# -- a Phyrexian symbol that no mana of ours pays (F-011) -----------------------------------------------------------------------------------------
def test_two_life_pay_where_no_mana_does():
    assert ask("Misstep")[0] == "yes"                                       # ia-seen-18 s0 rows 447, 448: refused, and Mental Misstep was undone
    assert ask("Misstep", lambda row, me: me.update(life=2))[0] == "no"


def test_with_the_mana_there_the_life_stays():
    def island(row, me):
        me["battlefield"].append({"tapped": False, "name": "Island", "rules": ["{T}: Add {U}."], "id": "p999"})
    assert ask("Misstep", island)[0] == "no"
