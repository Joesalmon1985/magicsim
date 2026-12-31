"""A small table to play at without the engine: it asks as XMage asks, and carries a mana plan out entry by entry as the
bridge does (docs/architecture-review/evidence/3-interface.md, sections 2 and 3).

Payment and legality are worked out here independently of the pilot's own payer; what resolves is put on the board by the
model, whose agreement with the engine is measured on recorded games by scripts/pilot_model_check.py.
"""

from __future__ import annotations

import json
from collections import Counter as Bag
from dataclasses import dataclass, field
from pathlib import Path

from commander_lab.decisions import DecisionRequest, LegalSpec, validate
from commander_lab.pilot.cards import called, find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.model import apply
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.read import bind_commanders, read
from commander_lab.pilot.model.rules import ability_cost, countered_if_free, holds, matches, spell_cost, ways
from commander_lab.pilot.model.state import Action, Item, Kind, PASS, Payment, Pick, Ref, Side, State, Thing, added, replace

FIXTURES = Path(__file__).parent / "fixtures"
WORDS = {"WHITE": "W", "BLUE": "U", "BLACK": "B", "RED": "R", "GREEN": "G", "COLORLESS": "C"}
STORM = "When you cast this spell, copy it for each spell cast before it this turn."
NAMES = {"W": "White", "U": "Blue", "B": "Black", "R": "Red", "G": "Green"}


def fixture(name: str) -> tuple[State, list[str], list[str]]:
    """A recorded position with the deck and commanders of the seat."""
    d = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    req = DecisionRequest("t", 0, d["player"], 1, "GAME_SELECT", d["message"], "", d["turn"], d["step"], d["active_player"], d["observation"],
                          LegalSpec("select", d["choices"]))
    known = Memory.new(d["player"], d["deck"], d["commanders"]).known
    return bind_commanders(read(req, known), d["choices"]), [called(n) for n in d["deck"]], d["commanders"]


class Undone(Exception):
    pass


@dataclass
class Desk:
    state: State
    library: list[str]                                  # its true order; the pilot never sees it
    log: list[dict] = field(default_factory=list)       # each priority answer
    plays: list[str] = field(default_factory=list)
    refuse: set[str] = field(default_factory=set)       # cards whose payment the engine will not carry out
    hide: set[str] = field(default_factory=set)         # cards the engine does not offer, whatever the model thinks
    cancelled: dict | None = None
    numbered: bool = False                              # the repaired bridge: prompt numbers and receipts
    receipts: list[dict] = field(default_factory=list)
    counter: set[str] = field(default_factory=set)      # spells of ours that are countered
    unlucky: str = ""                                   # the card that a discard at random takes
    seq: int = 0
    ids: int = 900
    casting: Thing | None = None                        # stands on the stack while its costs are asked

    # ---- the conversation ----------------------------------------------------------------------------------------
    def play(self, pilot, most: int = 400, until=lambda s: False) -> State:
        """Give the pilot prompts until it passes with an empty stack, or the model sees no further."""
        for _ in range(most):
            if self.state.over or until(self.state):
                break
            said = self.ask(pilot, "GAME_SELECT", "Play spells and abilities", LegalSpec("select", self._playable()))
            self.log.append(said)
            choice = str(said.get("choice"))
            if choice == "no":
                if not self.state.stack:
                    break
                self._resolve(pilot)
            elif choice.startswith("mana:"):
                self._float(pilot, choice[5:])
            else:
                self._play(pilot, choice, said.get("mana_plan", ""))
        return self.state

    def ask(self, pilot, kind: str, message: str, legal: LegalSpec) -> dict:
        self.seq += 1
        obs = self._observe()
        if self.numbered:
            self.cancelled = None
        if self.cancelled:
            obs["cancelled"], self.cancelled = self.cancelled, None
        s = self.state
        said = pilot.answer(DecisionRequest("t", 0, s.me.name, self.seq, kind, message, "", s.round, s.step, s.active, obs, legal,
                                            prompt=self.seq if self.numbered else None, receipts=self.receipts if self.numbered else []))
        self.receipts = []
        assert validate(said, legal) is None, (message, said, validate(said, legal))
        return said

    def pick(self, pilot, message: str, things: list[tuple[str, str]], player: bool = False) -> str:
        legal = LegalSpec("index", [{"name": n, "id": i, "index": k, "target_type": "player" if player else "card"}
                                    for k, (i, n) in enumerate(things)], required=True, can_cancel=False)
        said = str(self.ask(pilot, "GAME_TARGET", message, legal)["choice"])
        return next(i for k, (i, _) in enumerate(things) if said in (i, str(k)))

    # ---- plays ---------------------------------------------------------------------------------------------------
    def _play(self, pilot, id: str, plan: str) -> None:
        before = self.state
        t = before.thing(id)
        assert t is not None, f"{id} is nowhere"
        try:
            zone = before.zone_of(id)
            if t.card.is_land and zone == "hand":
                self.state = apply(before, Action(Kind.LAND, t.ref, picks=self._enters(pilot, t)))
                return
            if zone == "battlefield":
                a = next(a for a in t.card.abilities if not a.is_mana)
                state = carry_out(before, ability_cost(before, t, a), plan, None)
                self.state = apply(state, Action(Kind.ACTIVATE, t.ref, a.key))
                self.plays.append(f"use {t.card.name}")
                return
            way = next(iter(ways(before, t)))
            assert spell_cost(before, t, way, 0) is not None and ways(before, t), f"{t.card.name} may not be cast"
            x, self.casting = 0, t
            if t.card.cost.xs:
                x = int(self.ask(pilot, "GAME_GET_AMOUNT", f"Announce the value for {{X}} (source: {t.card.name})",
                                 LegalSpec("amount", min=0, max=2147483647))["amount"])
            targets = self._targets(pilot, t)
            given = self._extra(pilot, t, (*t.card.extra, *(way.extra if way else ())))
            if t.card.name in self.refuse:
                raise Undone
            state = carry_out(before, spell_cost(before, t, way, x), plan, t.card)
            self.plays.append(t.card.name)
            self.receipts += [{"n": self.seq, "state": s, "kind": "cast", "id": id, "name": t.card.name} for s in ("accepted", "on_stack")]
            self.state = apply(state, Action(Kind.CAST, t.ref, way.key if way else "", x=x, targets=targets, payment=given))
            self._locks(bool(plan))
        except Undone:
            self.state = before
            self.receipts.append({"n": self.seq, "state": "undone", "id": id, "name": t.card.name, "reason": "not paid"})
            self.cancelled = {"id": id, "prompt": f"Pay for {t.card.name}", "reason": "no mana source left"}
            self.plays.append(f"undone {t.card.name}")
        finally:
            self.casting = None

    def _locks(self, paid: bool) -> None:
        """A permanent of theirs that counters what cost no mana does it by a trigger, above our spell."""
        self.state = replace(self.state, stack=tuple(replace(i, free=i.free and not paid) if i.is_spell and i.mine else i for i in self.state.stack))
        spell = next((i for i in self.state.stack if i.is_spell and i.mine), None)
        who = next(((o, t) for o in self.state.others for t in o.battlefield if any(isinstance(e, v.CountersFree) for e in t.card.static)), None)
        if spell is not None and who is not None and countered_if_free(self.state, spell):
            self.state = replace(self.state, stack=(Item("lock", who[1].card, False, who[0].name, is_spell=False), *self.state.stack))

    def _targets(self, pilot, t: Thing) -> tuple[Ref, ...]:
        if any(isinstance(e, v.Mill) and e.who == "target" for e in t.card.cast):
            players = [(f"player{k}", s.name) for k, s in enumerate((self.state.me, *self.state.others))]
            who = self.pick(pilot, "Select a player", players, player=True)
            return (Ref(who, dict(players)[who]),)
        return ()

    def _extra(self, pilot, t: Thing, parts: tuple) -> Payment:
        gone, exiled = [], []
        for c in parts:
            if isinstance(c, v.Sacrifice):
                fit = [(b.id, b.card.name) for b in self.state.me.battlefield if matches(c.what, b.card, thing=b)]
                if not fit:
                    raise Undone
                gone.append(self.pick(pilot, "Select a creature (to sacrifice)", fit))
                if self.state.thing(gone[-1]).commander:
                    assert self.ask(pilot, "GAME_ASK", "Move it to the command zone or leave it in current zone (GRAVEYARD)?",
                                    LegalSpec("boolean"))["choice"] == "yes"
            elif isinstance(c, v.ExileCost) and c.zone == "graveyard":
                for k in range(c.count):
                    fit = [(g.id, g.card.name) for g in self.state.me.graveyard if g.id != t.id and g.id not in exiled]
                    exiled.append(self.pick(pilot, f"Select card to exile (selected {k} of {c.count}, min {c.count})", fit))
        find_ref = lambda i: self.state.thing(i).ref                                                          # noqa: E731
        return Payment(sacrificed=tuple(map(find_ref, gone)), exiled=tuple(map(find_ref, exiled)))

    def _float(self, pilot, id: str) -> None:
        t = self.state.thing(id)
        a = t.card.mana_abilities[0]
        options = [{"index": k, "description": n} for k, n in enumerate(NAMES.values())]
        said = self.ask(pilot, "GAME_CHOOSE_CHOICE", "Choose a color of mana to add 3 of it", LegalSpec("index", options))
        colour = list(NAMES)[int(said["choice"])]
        self.state = apply(self.state, Action(Kind.MANA, t.ref, a.key, picks=(Pick("colour", word=colour),), payment=Payment(
            sacrificed=(t.ref,), discarded=tuple(h.ref for h in self.state.hand))))
        self.plays.append(f"mana {t.card.name}")

    def _enters(self, pilot, t: Thing) -> tuple[Pick, ...]:
        return (Pick("enter paying", word="yes"),) if any(isinstance(e, v.EntersTapped) and e.unless for e in t.card.enters) else ()

    def _resolve(self, pilot) -> None:
        item = self.state.stack[0]
        if not item.mine:
            self.state = replace(self.state, stack=self.state.stack[1:])
            if item.id == "lock":                                       # the spell below it is countered, before anybody passes for it
                self.state = apply(self.state, PASS)
            return
        if item.is_spell and item.card.name in self.counter:
            self.receipts.append({"n": self.seq, "state": "countered", "id": item.id, "name": item.card.name, "by": "Counterspell"})
            me = replace(self.state.me, graveyard=(*self.state.me.graveyard, item.thing or Thing(item.id, item.card)))
            self.state = replace(self.state, stack=self.state.stack[1:], me=me)
            return
        picks: tuple[Pick, ...] = ()
        for e in self._words(item.card.cast) if item.is_spell else ():
            if isinstance(e, v.Search):
                x = item.action.x if item.action else 0
                fit = [n for n in sorted(self.library) if matches(e.what, find(n), x=x)]
                self.ids += len(fit)
                named = {f"p{self.ids + k}": n for k, n in enumerate(fit)}
                got = self.pick(pilot, "Select a card", list(named.items()))
                picks = (Pick("search", (Ref("lib:" + named[got], named[got]),)),)
            elif isinstance(e, v.ExileUntilNamed):
                said = self.ask(pilot, "GAME_CHOOSE_CHOICE", "Choose a card name", LegalSpec("index", [], respond_with="text=Name"))
                picks = (Pick("name", word=said["text"]),)
        self.state = replace(self.state, stack=(replace(item, action=replace(item.action, picks=picks)), *self.state.stack[1:])) if picks else self.state
        self.state = self._real(apply(self.state, PASS))

    def _words(self, effects: tuple) -> list:
        """What the card does now: of each "if" the half that holds."""
        return [e for x in effects for e in (self._words(x.then if holds(self.state, x.condition) else x.otherwise) if isinstance(x, v.If) else (x,))]

    def _real(self, state: State) -> State:
        """Found cards get ids of their own, milled cards their names."""
        def named(zone: tuple[Thing, ...]) -> tuple[Thing, ...]:
            out = []
            for t in zone:
                if t.id.startswith(("lib:", "token:")):
                    self.ids += 1
                    if t.id.startswith("lib:"):
                        self.library.remove(t.card.name) if t.card.name in self.library else None
                    t = replace(t, id=f"p{self.ids}")
                out.append(t)
            return tuple(out)
        me = replace(state.me, battlefield=named(state.me.battlefield), graveyard=named(state.me.graveyard))
        state = replace(state, hand=named(state.hand), me=me)
        if state.lots:                                                          # what is given up at random we choose here: this card, or any other
            gone = next(t for lot in state.lots for t in state.hand if t.card.name == self.unlucky or not self.unlucky)
            state = replace(state, hand=tuple(t for t in state.hand if t is not gone), milled=state.milled - 1, lots=(),
                            me=replace(state.me, graveyard=(*state.me.graveyard, gone)))
        state = replace(state, chance=1.0, luck=())                             # it has happened
        if state.milled:
            fallen, self.library = self.library[:state.milled], self.library[state.milled:]
            state = replace(state, milled=0, unseen=state.unseen - set(fallen),
                            me=replace(state.me, graveyard=(*state.me.graveyard, *named(tuple(Thing("lib:" + n, find(n)) for n in fallen)))))
        return state

    # ---- what the seat sees --------------------------------------------------------------------------------------
    def _playable(self) -> list[dict]:
        s = self.state
        return [_listed(t, zone) for z, zone in ((s.hand, v.HAND), (s.me.command, "command"), (s.me.graveyard, "graveyard"), (s.me.battlefield, "battlefield"))
                for t in z if t.card.name not in self.hide]

    def _observe(self) -> dict:
        s = self.state
        board = [_side(s.me, s, True), *(_side(o, s, False) for o in s.others)]
        now = [{"name": self.casting.card.name, "owner": s.me.name}] if self.casting else []
        return {"board": board, "stack": now + [{"name": i.card.name, "owner": s.me.name if i.mine else i.owner,
                                           **({} if i.is_spell else {"ability_text": STORM if i.id.startswith("storm:") else "{3}: Untap {this}.", "source_card": i.card.name})} for i in s.stack],
                "land_drops_used": s.lands_played, "shown_hands": {o.name: [c.name for c in o.known_hand] for o in s.others if o.known_hand}}


def _listed(t: Thing, zone: str) -> dict:
    """As the engine lists it: by one use, with the words of the abilities that can be used beside it."""
    use = "activate" if zone == "battlefield" else "land" if t.card.is_land else "cast"
    said = [f"{a.cost}, Discard this card:..." for a in t.card.abilities if a.zone == zone == v.HAND]
    return {"id": t.id, "name": t.card.name, "action": use, **({"playable_abilities": said} if said else {})}


def _side(side: Side, s: State, me: bool) -> dict:
    def cards(zone: tuple[Thing, ...]) -> list[dict]:
        return [{"id": t.id, "name": t.card.name, "tapped": t.tapped, "summoning_sick": t.sick, "token": t.token,
                 "counters": dict(t.counters), "rules": [], "mana_cost": "", "is_land": t.card.is_land,
                 **({"power": str(t.power if t.power is not None else t.card.power or 0),
                     "toughness": str(t.toughness if t.toughness is not None else t.card.toughness or 0)} if t.card.is_creature else {})} for t in zone]
    def played(c: dict) -> dict:
        n = dict(s.commander_casts).get(c["name"], 0) if me else 0
        return {**c, "rules": [f"Commander {n} times played from the command zone."]} if n else c
    out = {"name": side.name, "is_you": me, "life": side.life, "library_size": side.library_size, "hand_size": side.hand_size,
           "battlefield": [*map(played, cards(side.battlefield))], "graveyard": cards(side.graveyard), "exile": cards(side.exile),
           "commanders": [t.card.name for t in side.command]}
    if me:
        out.update(hand=cards(s.hand), hand_size=len(s.hand), mana_pool=dict(Bag(s.pool)))
    return out


# ---- the bridge's way with a mana plan ---------------------------------------------------------------------------
def carry_out(state: State, cost, plan: str, spell, distribute=None) -> State:
    """Pool words spend mana that floated before; a source's own cost is paid by the entries behind it; convoke comes last and
    ends the use of mana sources. What the sources made is spent by itself. Undone if the cost is not met in the end.
    ``distribute`` asks for the colours of a source that makes any combination."""
    entries = [e for e in plan.split(",") if e]
    floating, usable, tapped = Bag(state.pool), Bag(), set()
    helped: list[str] = []
    here = {t.id: t for t in state.me.battlefield}

    def take(k: int) -> tuple[int, str]:
        """Carry out entry ``k``; the next index and the mana it gives."""
        e = entries[k]
        if e in WORDS:
            if not floating[WORDS[e]]:
                raise Undone
            floating[WORDS[e]] -= 1
            return k + 1, WORDS[e]
        id, _, index = e.partition(":")
        if id in tapped or id not in here:
            raise Undone
        usable_now = [s for s in sources(state) if s.ref.id == id]                          # a tapped land that may be given up for mana is one too
        places = sorted({s.index for s in usable_now})                                      # the bridge numbers what can be used now, and nothing else
        found = [s for s in usable_now if s.index == dict(enumerate(places)).get(int(index or 0))]
        if not found or not found[0].allows(spell, None if spell else here[id].card):
            raise Undone
        tapped.add(id)
        k += 1
        for _ in range(found[0].cost.value):
            if k >= len(entries) or entries[k].startswith("convoke:"):
                raise Undone                                             # nothing pays the source's own cost
            k, fed = take(k)
            if len(fed) > 1:
                usable.update(fed[1:])
        makes = found[0].makes
        if distribute and len(makes) > 1 and len(set(map(len, makes))) == 1 and any(len(set(m)) > 1 for m in makes):      # two of one colour are not distributed
            return k, distribute(found[0])
        return k, makes

    k, choices = 0, [""]
    while k < len(entries):
        if entries[k].startswith("convoke:"):
            _, id, *colour = entries[k].split(":")
            if id in tapped or here[id].tapped or not here[id].card.is_creature or spell is None or "convoke" not in spell.keywords:
                raise Undone
            tapped.add(id)
            helped.append(colour[0] if colour else "1")
            k += 1
            continue
        if helped:
            raise Undone
        k, made = take(k)
        choices = [c + m for c in choices for m in (made if isinstance(made, tuple) else (made,))]
    left = min((r for c in choices if (r := _left(cost, c + "".join(usable.elements()), helped)) is not None), default=None, key=len)
    if left is None:
        raise Undone
    gone = {s.ref.id for s in sources(state) if s.ref.id in tapped and s.gone}
    pool = added("".join(floating.elements()), left)
    field = tuple(replace(t, tapped=t.tapped or t.id in tapped) for t in state.me.battlefield if t.id not in gone)
    return replace(state, pool=pool, me=replace(state.me, battlefield=field))


def _left(cost, mana: str, helped: list[str]) -> str | None:
    """What stays of this mana once the cost is paid, or None if it does not pay."""
    pips, generic = [set(p) for p in cost.pips], cost.generic
    for h in helped:
        hit = next((p for p in pips if h in p), None)
        if hit is not None:
            pips.remove(hit)
        elif generic:
            generic -= 1
        else:
            return None

    def pay(pips: list[set[str]], mana: str) -> str | None:
        if not pips:
            if len(mana) < generic:
                return None
            rest = sorted(mana, key=lambda c: c != "C")
            return "".join(rest[generic:])
        for c in sorted(set(mana) & pips[0]):
            r = pay(pips[1:], mana.replace(c, "", 1))
            if r is not None:
                return r
        return None
    return pay(sorted(pips, key=len), mana)
