"""What round tr-v9's games showed about floating mana that is bound to a use, and about engines and plans that were dropped."""
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import held_mana, tax_ways
from commander_lab.agents.csi.win_loops import LoopAct
from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-batch-f.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


# -- a tax while a win is under way ------------------------------------------------------------------------------------------------
def test_a_tax_is_not_paid_with_what_the_win_under_way_taps_next():
    pick, why = ask("tax beside an engine")                                 # ia-fresh-13 s1 row 249: "nothing of ours can use that mana"
    assert pick == "no" and "Selvala" in why


def test_the_plan_of_an_engine_says_what_a_tax_may_take(monkeypatch):
    from commander_lab.agents.csi import resources
    acts = [LoopAct("tap", "p1", "Selvala, Heart of the Wilds", ["G"], split={"W": 1, "U": 1}), LoopAct("search", "p2", "Sisay", ["W", "U"])]
    ctx = NS(req=NS(observation={"board": [{"is_you": True, "mana_pool": {"G": 2}}]}), view=NS(turn=1, step="M", me=NS(name="us")), memory=NS())
    monkeypatch.setattr(resources, "read", lambda *a, **k: [])
    assert tax_ways.beside_engine(ctx, 1, acts)[0]                          # one {G} feeds Selvala, the other is spare
    ctx.req.observation["board"][0]["mana_pool"] = {"G": 1}
    assert not tax_ways.beside_engine(ctx, 1, acts)[0]
    ctx.req.observation["board"][0]["mana_pool"] = {"G": 1, "C": 1}
    assert not tax_ways.beside_engine(ctx, 1, acts)[0]                      # the engine could take the green one


# -- mana that pays for some things only ---------------------------------------------------------------------------------------------
SHANG = {"id": "s", "name": "Shang-Chi, Master of Kung Fu", "power": "2", "rules": ["{T}: Add two mana of any one color. Spend this mana only to activate abilities of creature sources."]}
SISAY = {"id": "w", "name": "Sisay, Weatherlight Captain", "power": "2", "rules": ["{W}{U}{B}{R}{G}: Search your library for a legendary permanent card."]}
CAVERN = {"id": "c", "name": "Cavern of Souls", "rules": ["{T}: Add {C}.", "Chosen type: Human", "{T}: Add one mana of any color. Spend this mana only to cast a creature spell of the chosen type, and that spell can't be countered."]}
TUNDRA = {"id": "t", "name": "Tundra", "rules": ["{T}: Add {W}.", "{T}: Add {U}."]}


class Seat:
    def __init__(self, *board):
        self.memory, self.board = NS(), board

    def see(self, pool, tapped="", stack=(), kind="GAME_SELECT"):
        board = [dict(x, tapped=x["id"] in tapped) for x in self.board]
        self.req = NS(turn=3, step="MAIN", action_type=kind, observation={"board": [{"is_you": True, "name": "us", "battlefield": board, "mana_pool": pool}], "stack": list(stack)})
        self.view = NS(turn=3, step="MAIN", me=NS(name="us"))
        held_mana.note(self.memory, self.req, planning.CAT)
        return dict(held_mana.free(self))


def test_the_mana_of_a_bound_source_is_known_from_the_source():
    s = Seat(SHANG, SISAY, TUNDRA)
    assert s.see({}) == {}
    assert s.see({}, "s", kind="GAME_CHOOSE_CHOICE") == {}                  # its colour is asked, nothing floats yet
    assert s.see({"W": 2}, "s") == {}
    assert s.see({"W": 3}, "st") == {"W": 1}                                # Tundra's is free
    assert s.see({"W": 2}, "st", [{"name": "Sol Ring", "owner": "us"}]) == {}                      # a spell took the free one
    assert s.see({}, "st", [{"name": "Sisay, Weatherlight Captain", "owner": "us", "ability_text": "Search"}]) == {}


def test_a_creatures_ability_is_paid_with_the_bound_mana_first():
    s = Seat(SHANG, SISAY, TUNDRA)
    s.see({})
    s.see({"W": 3}, "st")
    assert s.see({"W": 1}, "st", [{"name": "Sisay, Weatherlight Captain", "owner": "us", "ability_text": "Search"}]) == {"W": 1}


def test_a_caverns_mana_pays_its_creature_spell_and_no_tax():
    from commander_lab.agents.csi import payment
    s = Seat(CAVERN, TUNDRA)
    s.see({})
    assert s.see({"C": 1}, "c") == {"C": 1}                                 # its first ability is like any land's
    s = Seat(CAVERN, TUNDRA)
    s.see({})
    assert s.see({"U": 1}, "c") == {}
    human, other = {"types": ["Creature"], "subtypes": ["Human"]}, {"types": ["Creature"], "subtypes": ["Elf"]}
    assert payment.spell_pool(s, human) == Counter("U") and not payment.spell_pool(s, other)


# -- an engine whose finisher lies in the graveyard (F-029) ------------------------------------------------------------------------------
class Game:
    """One seat asked prompt after prompt, each made from the recorded one."""
    def __init__(self, key):
        self.case = json.loads(json.dumps(ROWS[key]))
        row = self.case["rows"][0]
        self.player = planning.CsiPlayer(config=planning.AgentConfig.load(planning.ROOT / "configs/agents" / f"{self.case['agent']}.toml"), catalogue=planning.CAT)
        self.player.csi_params.decision_ms = 0
        self.player.on_game_start(planning.SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=self.case["commander"],
                                                    decklist=self.case["decklist"], opponents=self.case["opponents"]))

    def ask(self, change=None, message="", kind="", names=None, stack=()):
        row = json.loads(json.dumps(self.case["rows"][0]))
        me = next(q for q in row["observation"]["board"] if q.get("is_you"))
        if message:
            row["message"], row["decision_type"] = message, kind
            row["legal"] = {"response_type": "index" if names else "boolean", "choices": [{"id": i, "name": n} for i, n in (names or {}).items()]}
        row["observation"]["stack"] = [dict(x, owner=row["player"], controller=row["player"], id="top") for x in stack]
        if change:
            change(row, me)
        req = planning._replay(row)
        req.player_name = row["player"]
        self.player.on_prompt(req)
        d = self.player.decide(req)
        pick = str(d.params.get("choice"))
        return next((c["name"] for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick), d.rationale or ""


def test_the_engine_goes_on_for_a_finisher_that_a_clone_of_eternal_witness_returns():
    """ia-fresh-13 s0 row 373: Finale of Devastation and Squirrel Girl in the graveyard, Eternal Witness in play, Nature's Rhythm in hand, Flesh Duplicate
    in the library: "no finisher left", and the mana went into Birds of Paradise."""
    g = Game("engine without a finisher drawn")

    def more(row, me):
        me["mana_pool"] = {"G": 6}
    pick, why = g.ask(more)
    assert pick == "Nature's Rhythm" and "X=2 for Flesh Duplicate" in why
    search = [{"name": "Nature's Rhythm", "rules": ["Search your library for a creature card with mana value X or less, put it onto the battlefield, then shuffle."]}]
    assert g.ask(message="Select a creature card with mana value 2 or less", kind="GAME_TARGET", stack=search,
                 names={"a": "Cloud of Faeries", "b": "Flesh Duplicate"})[0] == "Flesh Duplicate"
    assert g.ask(message="Use effect of Flesh Duplicate?", kind="GAME_ASK", stack=search)[0] == "yes"
    assert g.ask(message="Select a creature", kind="GAME_TARGET", stack=search, names={"p8": "Thrasios, Triton Hero", "w": "Eternal Witness"})[0] == "Eternal Witness"
    enters = [{"name": "Eternal Witness", "source_card": "Eternal Witness", "ability_text": "When Eternal Witness enters, you may return target card from your graveyard to your hand."}]
    assert g.ask(message="Select a card from your graveyard", kind="GAME_TARGET", stack=enters,
                 names={"s": "Snap", "f": "Finale of Devastation"})[0] == "Finale of Devastation"


def test_without_eternal_witness_a_clone_returns_nothing():
    def gone(row, me):
        me["battlefield"] = [x for x in me["battlefield"] if x["name"] != "Eternal Witness"]
        me["mana_pool"] = {"G": 6}
    pick, why = Game("engine without a finisher drawn").ask(gone)
    assert "Flesh Duplicate" not in why
    assert pick == "Nature's Rhythm" and "for Eternal Witness" in why or pick != "Nature's Rhythm"     # she herself may still be found


# -- a priority with nothing listed, beside a tap for mana that costs mana ---------------------------------------------------------------
def _empty(change=None):
    g = Game("a tap that costs mana")
    row = json.loads(json.dumps(g.case["rows"][0]))
    if change:
        change(next(q for q in row["observation"]["board"] if q.get("is_you")))
    req = planning._replay(row)
    req.player_name = row["player"]
    assert not req.legal.choices                                            # the engine lists nothing
    g.player.on_prompt(req)
    return g.player, req


def test_a_priority_with_nothing_listed_is_asked_when_a_tap_that_costs_mana_pays_an_ability():
    """ia-fresh-13 s1 row 192: Selvala's {G}, {T}: Add X pays Sisay's search beside Shang-Chi's mana; the engine does not count it, and the turn was passed."""
    player, req = _empty()
    assert player.wants_empty(req)
    d = player.decide(req)
    assert str(d.params["choice"]).startswith("mana:") and "float Shang-Chi" in d.rationale


def test_without_the_mana_that_tap_costs_the_priority_is_passed():
    def tapped(me):
        me["mana_pool"] = {}
        for x in me["battlefield"]:
            x["tapped"] = x["name"] != "Selvala, Heart of the Wilds"
    player, req = _empty(tapped)
    assert not player._unlisted(req)


# -- a new hand against one that holds a piece and the search for the other ---------------------------------------------------------------
def test_a_search_in_hand_finds_the_other_piece_of_a_line_in_the_estimate_of_a_hand():
    """ia-fresh-13 s3 row 46: Lim-Dul's Vault beside Thassa's Oracle was read as a plain spell, and the hand was given up for five new cards."""
    pick, why = Game("five new cards for a search and a piece").ask()
    assert pick == "no" and "new cards" in why


def test_without_that_search_the_new_cards_are_taken():
    def other(row, me):
        me["hand"] = [h for h in me["hand"] if h["name"] not in ("Lim-Dul's Vault", "Thassa's Oracle")]
    pick, why = Game("five new cards for a search and a piece").ask(other)
    assert pick == "yes" and "new cards" in why


# -- a creature that searches by a later ability only, under Opposition Agent -------------------------------------------------------------
def test_a_creature_whose_cast_searches_nothing_is_cast_under_opposition_agent():
    """ia-seen-15 s0 rows 135 to 228: Magda, Brazen Outlaw ("Sacrifice five Treasures: Search your library") was kept as if she were a tutor."""
    assert Game("Magda under Opposition Agent").ask()[0] == "Magda, Brazen Outlaw"


def test_what_searches_when_it_is_cast_or_enters_is_no_such_card():
    from commander_lab.agents.csi.searching import later_only
    for name in ("Magda, Brazen Outlaw", "Tezzeret the Seeker"):
        assert later_only(name, planning.CAT), name
    for name in ("Spellseeker", "Trophy Mage", "Sowing Mycospawn", "Ranger-Captain of Eos", "Demonic Tutor", "Wishclaw Talisman", "Bloom Tender"):
        assert not later_only(name, planning.CAT), name
