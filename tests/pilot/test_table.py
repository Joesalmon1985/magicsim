"""Sisay's lines played prompt by prompt, the prompts in the words of recorded games: abilities by their text, targets one by one,
triggers put on the stack in an order that is asked, mana floated and distributed. What a loop claims holds only if each answer arrives."""

import re

import pytest
from desk import Desk, carry_out
from test_deck_sisay import CARDS, LINES, made

from commander_lab.decisions import LegalSpec
from commander_lab.pilot.cards import find, vocabulary as v
from commander_lab.pilot.cards.generic import catalogue
from commander_lab.pilot.cards.text import effects_said
from commander_lab.pilot.execute.pilot import Pilot
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.choices import Asker, choices, targets_of
from commander_lab.pilot.model.mana import Source, sources
from commander_lab.pilot.model.rules import ability_cost, all_abilities, matches
from commander_lab.pilot.model.state import Action, Item, Kind, PASS, Payment, Pick, Ref, State, Thing, replace

EMIEL, DEREVI, SISAY = "Emiel the Blessed", "Derevi, Empyrial Tactician", "Sisay, Weatherlight Captain"
WUBRG = "WUBRG"
PAY = "Pay {G/W} and put a +1/+1 counter on it. If it's a Unicorn, put two +1/+1 counters on it instead?"


def printed(name: str, effects: tuple) -> str:
    """The engine's words for an ability or a trigger."""
    said = [re.sub(r"<[^>]+>", "", r) for r in catalogue()[name].get("rules") or ()]
    return next(t for r, t in zip(catalogue()[name]["rules"], said) if r and effects_said_of(name, t) == effects)


def effects_said_of(name: str, text: str) -> object:
    return effects_said(find(name), text)


def mana_text(t: Thing, a: v.Ability) -> str:
    try:
        return printed(t.card.name, a.effects) if not any(isinstance(c, v.TapOther) for c in a.extra) else next(
            x for x in map(lambda r: re.sub(r"<[^>]+>", "", r), catalogue()[t.card.name]["rules"]) if x.startswith("Tap an untapped"))
    except StopIteration:
        return ""


class Table(Desk):
    announced: dict | None = None                       # an ability stands on the stack while its targets are asked

    # ---- plays ----
    def _play(self, pilot: Pilot, id: str, plan: str) -> None:
        said, before = self.log[-1], self.state
        t = before.thing(id)
        assert t is not None
        if before.zone_of(id) != "battlefield":
            super()._play(pilot, id, plan)
            return
        usable = [a for a in all_abilities(before, t) if not a.is_mana]
        text = str(said.get("text", "")).lower()
        fit = [a for a in usable if text in printed(owner(t, a.key), a.effects).lower()] if len(usable) > 1 else usable
        assert len(fit) == 1, (t.card.name, said, [a.key for a in fit])
        a = fit[0]
        state = carry_out(before, ability_cost(before, t, a), plan, None, lambda s: self._distributed(pilot, s))
        targets: tuple[Ref, ...] = ()
        self.announced = {"name": t.card.name, "source_card": t.card.name, "owner": before.me.name, "ability_text": printed(owner(t, a.key), a.effects)}
        for e in a.effects:
            sets = targets_of(state, e, Asker(t)) if not isinstance(e, (v.Search, v.Damage)) else None
            if sets:
                every = {b.id: b.card.name for s in (state.me, *state.others) for b in s.battlefield if b.card.is_creature or isinstance(e, v.Untap)}
                fitting = [(i, n) for i, n in every.items() if i != id and allowed(state, e, i, t)]
                for k in range(len(sets[0])):
                    got = self.pick(pilot, f"Select targets (selected {k} of {len(sets[0])}, min {len(sets[0])})", [f for f in fitting if f[0] not in {r.id for r in targets}])
                    targets += (Ref(got, every[got]),)
        self.announced = None
        self.state = apply(state, Action(Kind.ACTIVATE, t.ref, a.key, targets=targets))
        self.plays.append(f"use {t.card.name}")

    def _float(self, pilot: Pilot, id: str) -> None:
        said, t = self.log[-1], self.state.thing(id)
        assert t is not None
        made_by = [s for s in sources(self.state) if s.ref.id == id]
        mana = all_mana(self.state, t)
        if len(made_by) > 1:
            text = str(said.get("text", ""))
            told = [s for s in made_by if text and text in mana_text(t, mana[s.index]).lower()]
            made_by = told or made_by
        if len(made_by) > 1:
            options = [{"index": k, "description": "{T}: Add {" + s.makes[0] + "}."} for k, s in enumerate(made_by)]
            got = self.ask(pilot, "GAME_CHOOSE_ABILITY", "Choose spell or ability to play", LegalSpec("index", options))
            made_by = [made_by[int(got["choice"])]]
        s, a = made_by[0], mana[made_by[0].index]
        paid = Payment()
        if s.cost.value:
            self.state = carry_out(self.state, s.cost, str(said.get("mana_plan", "")), None)
        for c in a.extra:
            if isinstance(c, v.TapOther):
                fit = [(b.id, b.card.name) for b in self.state.me.battlefield if b.id != id and not b.tapped and matches(c.what, b.card, thing=b)]
                got = self.pick(pilot, "Select an untapped creature you control", fit)
                paid = replace(paid, tapped=(Ref(got, dict(fit)[got]),))
        word = s.makes[0]
        if len(s.makes) > 1 and len(word) > 1:                                 # any combination
            word = self._distributed(pilot, s)
        elif len(s.makes) > 1:
            got = self.ask(pilot, "GAME_CHOOSE_CHOICE", "Choose a color", LegalSpec("index", [
                {"index": k, "description": n} for k, n in enumerate(("White", "Blue", "Black", "Red", "Green"))]))
            word = WUBRG[int(got["choice"])]
        self.state = apply(self.state, Action(Kind.MANA, t.ref, a.key, payment=paid, picks=(Pick("colour", word=word),)))
        assert not self.state.stopped, self.state.stopped
        self.plays.append(f"mana {t.card.name}")

    def _distributed(self, pilot: Pilot, s: Source) -> str:
        low = min(len(m) for m in s.makes)
        items = [{"default": 0, "min": 0, "max": low, "description": c} for c in WUBRG]
        got = self.ask(pilot, "GAME_GET_MULTI_AMOUNT", "Distribute mana among colors",
                       LegalSpec("multi_amount", total_min=low, total_max=low, items=items))["amounts"]
        return "".join(c * n for c, n in zip(WUBRG, got))

    # ---- what resolves ----
    def _resolve(self, pilot: Pilot) -> None:
        item, before = self.state.stack[0], self.state
        search = next((e for e in item.effects if isinstance(e, v.Search)), None) if not item.is_spell else None
        if search is not None:
            assert item.thing is not None
            fit = [n for n in sorted(self.library) if targets_find(before, search, n, item)]
            named = {f"p{self.ids + k}": n for k, n in enumerate(fit, 1)}
            self.ids += len(fit)
            got = self.pick(pilot, "Select a card", list(named.items()))
            item = replace(item, action=replace(item.action, picks=(Pick("search", (Ref("lib:" + named[got], named[got]),)),)))   # type: ignore[type-var]
        elif item.card.name == EMIEL and any(isinstance(e, v.May) for e in item.effects):
            yes = self.ask(pilot, "GAME_ASK", PAY, LegalSpec("boolean"))["choice"] == "yes"
            assert not yes, "the plan did not foresee this payment"
            self.state = replace(self.state, stack=self.state.stack[1:])
            return
        elif item.card.name == DEREVI:
            aim = before.thing(item.targets[0].id)
            assert aim is not None
            verb = "Untap" if aim.tapped else "Tap"
            yes = self.ask(pilot, "GAME_ASK", f"{verb} that permanent?", LegalSpec("boolean"))["choice"] == "yes"
            assert yes
            item = replace(item, action=Action(Kind.ANSWER, Ref("", DEREVI), picks=(Pick("mode", word="0" if verb == "Untap" else "1", of=DEREVI),)))
        self.state = replace(before, stack=(item, *before.stack[1:]))
        held = {id(i) for i in self.state.stack}
        self.state = self._real(apply(self.state, PASS))
        assert not self.state.stopped, self.state.stopped
        came = [i for i in self.state.stack if id(i) not in held and not i.is_spell]
        self._ordered(pilot, came)

    def _ordered(self, pilot: Pilot, came: list[Item]) -> None:
        """Several triggers at once: which goes on the stack first is asked, and then what each is aimed at."""
        below = tuple(i for i in self.state.stack if i not in came)
        self.state = replace(self.state, stack=below)
        while came:
            k = 0
            if len(came) > 1:
                options = [{"ability_text": printed(i.card.name, i.effects), "name": "Ability", "target_type": "card", "source_card": i.card.name,
                            "index": n, "id": f"t{n}"} for n, i in enumerate(came)]
                got = str(self.ask(pilot, "GAME_TARGET", "Pick triggered ability (goes to the stack first)", LegalSpec("index", options, required=True))["choice"])
                k = next(n for n, o in enumerate(options) if got in (o["id"], str(n)))
            item = came.pop(k)
            self.state = replace(self.state, stack=(replace(item, targets=()), *self.state.stack))
            if item.card.name == DEREVI:
                every = {b.id: b.card.name for s in (self.state.me, *self.state.others) for b in s.battlefield}
                aim = self.pick(pilot, "Select a permanent", list(every.items()))
                self.state = replace(self.state, stack=(replace(item, targets=(Ref(aim, every[aim]),)), *self.state.stack[1:]))

    def _playable(self) -> list[dict]:
        """With the abilities that can be used, cut short as the engine cuts them."""
        out = super()._playable()
        for c in out:
            t = self.state.thing(str(c.get("id")))
            if t is not None and self.state.zone_of(t.id) == "battlefield":
                words = [printed(owner(t, a.key), a.effects) for a in all_abilities(self.state, t) if not a.is_mana]
                c["playable_abilities"] = [x if len(x) <= 50 else x[:47] + "..." for x in words]
        return out

    def _observe(self) -> dict:
        seen = super()._observe()
        now = seen["stack"][:len(seen["stack"]) - len(self.state.stack)]
        for i, shown in zip(self.state.stack, seen["stack"][len(now):]):
            if i.targets:
                shown["targets"] = [{"id": r.id, "name": r.name} for r in i.targets]
            if not i.is_spell:
                key = i.action.ability if i.action is not None and i.action.kind is Kind.ACTIVATE else ""
                shown["ability_text"] = printed(owner_of(i, key), i.effects or named_effects(self.state, i))
        if self.announced:
            seen["stack"] = [self.announced, *seen["stack"]]
        return seen


def owner(t: Thing, key: str) -> str:
    return key.partition(" of ")[2] or t.card.name


def owner_of(i: Item, key: str) -> str:
    return key.partition(" of ")[2] or i.card.name


def named_effects(state: State, i: Item) -> tuple:
    assert i.thing is not None and i.action is not None
    return next(a.effects for a in all_abilities(state, i.thing) if a.key == i.action.ability)


def all_mana(state: State, t: Thing) -> list:
    return [a for a in all_abilities(state, t) if a.is_mana]


def allowed(state: State, e: object, id: str, asker: Thing) -> bool:
    b = next(b for s in (state.me, *state.others) for b in s.battlefield if b.id == id)
    what = getattr(e, "what")
    mine = any(b.id == t.id for t in state.me.battlefield)
    return matches(what, b.card, thing=b, whose=v.YOU if mine else v.OPPONENT, asker=asker.card)


def targets_find(state: State, e: v.Search, name: str, item: Item) -> bool:
    return any(name == r.name for t, picks in _chosen(state, e, item, name) for p in picks for r in p.refs)


def _chosen(state: State, e: v.Search, item: Item, name: str) -> list:
    assert item.thing is not None
    return choices(state, (e,), Asker(item.thing, wants=frozenset({name})))


def seat(line: str) -> tuple[Table, Pilot]:
    state = made(CARDS, **LINES[line])
    pilot = Pilot("Me", CARDS[1:], CARDS[:1], seed="1")
    return Table(state, sorted(state.unseen)), pilot


@pytest.mark.parametrize("line", LINES)
def test_the_line_is_played_to_its_end(line: str) -> None:
    table, pilot = seat(line)
    end = table.play(pilot, most=4000, until=lambda s: s.won)
    assert end.won, (table.plays[-6:], end.stopped, pilot.counts)
    assert not pilot.counts.broken and pilot.counts.plans == 1, pilot.counts
