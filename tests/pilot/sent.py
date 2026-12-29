"""A plan carried out as the link sends it: ids as the engine gives them, prices told before they are paid, and every question the engine
asks on the way put to the pilot in the engine's words (recorded in round 24), with the answer the plan has decided."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from functools import lru_cache

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.card import parts_of
from commander_lab.pilot.cards.words import TapSelf
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.execute.bind import bind
from commander_lab.pilot.execute.pilot import Phase, Pilot, Progress, Sent
from commander_lab.pilot.execute.send import entries, start
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.effects import Scene
from commander_lab.pilot.model.mana import abilities_of, outputs
from commander_lab.pilot.model.move import steps_of
from commander_lab.pilot.model.rules import ability_cost, all_abilities, matches, spell_cost, ways
from commander_lab.pilot.model.state import Action, Item, Kind, PASS, Pick, Ref, Spend, State, Tap, Thing, UNKNOWN, replace
from commander_lab.pilot.tactics import facts
from commander_lab.pilot.tactics.planner import in_order
from commander_lab.pilot.wire import answers as w
from commander_lab.pilot.wire.prompts import parse

COLOURS = dict(zip("WUBRG", ("White", "Blue", "Black", "Red", "Green")))
HOWS = {"evoke": "Cast with Evoke alternative cost: ...", "dash": "Cast with Dash alternative cost: ...", "free": "Cast without paying its mana cost",
        **dict.fromkeys(("pitch", "sacrifice", "return", "trap", "life"), "Cast with alternative cost: ...")}
ADDED = {"bargained": "Bargain? (To Bargain, sacrifice an artifact, enchantment, or token)", "kicked": "Pay Kicker {W} ?", "gift": "Promise an opponent a tapped Fish?"}
OPEN = 2147483647
TEXTS: list[str] = []                                                  # every question put so far
SETTLED = {"order", "none", "colour"}                                  # asked in other forms: by the order foreseen, or with the mana


class Misled(AssertionError):
    """The pilot said something else than its plan."""


@lru_cache(maxsize=None)
def _pilot(commanders: frozenset[str]) -> Pilot:
    return Pilot("me", (), sorted(commanders), seed="1")


def pilot_of(state: State) -> Pilot:
    ours = {t.card.name for z in (state.me.command, state.me.battlefield, state.me.graveyard, state.hand) for t in z if t.commander}
    return _pilot(next((d.commanders for d in DECKS if ours & d.commanders), frozenset()))


def renamed(state: State, count: list[int], needed: str) -> State:
    """What was found or made has the id the engine gave it, wherever it lies and wherever the stack speaks of it. What was milled has a
    name now: none the plan speaks of."""
    fallen = [n for n in sorted(state.unseen) if n not in needed][:state.milled]
    if len(fallen) == state.milled:
        state = replace(state, milled=0, unseen=state.unseen - set(fallen),
                        me=replace(state.me, graveyard=(*state.me.graveyard, *(Thing(f"lib:{n}", find(n)) for n in fallen))))
    new: dict[str, str] = {}

    def named(t: Thing | None) -> Thing | None:
        if t is None or not t.id.startswith(("lib:", "token:")):
            return t
        if t.id not in new:
            count[0] += 1
            new[t.id] = f"e{count[0]}"
        return replace(t, id=new[t.id])
    me = state.me
    me = replace(me, battlefield=tuple(map(named, me.battlefield)), graveyard=tuple(map(named, me.graveyard)), exile=tuple(map(named, me.exile)))
    hand = tuple(map(named, state.hand))
    stack = tuple(replace(i, thing=named(i.thing), cause=named(i.cause), id=new.get(i.id, i.id), source=new.get(i.source, i.source)) for i in state.stack)
    return replace(state, me=me, hand=hand, stack=stack)


class Questions:
    """The prompts of one play, or of one object that resolves. ``foreseen``: the position the plan goes on from."""

    def __init__(self, state: State, before: State, a: Action, foreseen: State) -> None:
        """``state``: as the engine shows it while it asks; ``before``: as it was when the pilot sent ``a``."""
        self.state, self.a, self.before = state, a, before
        self.pilot = pilot_of(state)
        p = self.pilot
        p.asked, p.memory.sent, p.current = Counter(), None if a is PASS else a, a if a is not PASS or not state.stack else state.stack[0].action
        p.sent, p.progress, p.attacked, p.decided = Sent(a, before, foreseen), Progress(Phase.ACTIVE, None, 1, foreseen), "", None

    def ask(self, kind: str, text: str, wanted: object, legal: LegalSpec, planned: bool = True) -> dict:
        """``planned``: the answer must come from the plan, not from a guess that happens to be right. ``wanted`` None: the caller judges."""
        prompt = parse(DecisionRequest("t", 0, "me", 1, kind, text, "", self.state.round, self.state.step, self.state.active, {}, legal))
        said = self.pilot._question(prompt, self.state)
        TEXTS.append(text)
        if wanted is not None and said != wanted:
            raise Misled(f"{self.a}: {text}, said {said}, meant {wanted}")
        if planned and self.pilot.record.kind != "answer":
            raise Misled(f"{self.a}: {text}, nobody planned it ({self.pilot.record.kind})")
        return said

    def yes(self, text: str, yes: bool, planned: bool = True) -> None:
        self.ask("GAME_ASK", text, w.YES if yes else w.NO, LegalSpec("boolean"), planned)

    def words(self, text: str, options: list[str], wanted: int, kind: str = "GAME_CHOOSE_CHOICE") -> None:
        self.ask(kind, text, w.choose(str(wanted)), LegalSpec("index", [{"index": k, "description": o} for k, o in enumerate(options)]))

    # ---- things ------------------------------------------------------------------------------------------------------
    def listed(self, r: Ref, ours: bool, library: bool) -> list[tuple[str, str, str]]:
        """Id, name and kind of everything that lies where this one lies."""
        s = self.state
        if any(r.id == o.id or r.name == o.name for o in (s.me, *s.others)):
            return [(o.id, o.name, "player") for o in (s.me, *s.others)]
        if library and (r.id.startswith("lib:") or s.thing(r.id) is None):
            return [(f"q{k}", n, "card") for k, n in enumerate(sorted(s.unseen))]
        sides = (s.me,) if ours else (s.me, *s.others)
        zones = [("card", [s.hand]), ("permanent", [o.battlefield for o in sides]), ("card", [o.graveyard for o in sides]), ("card", [o.exile for o in sides])]
        for kind, zone in zones:
            things = [(t.id, t.card.name, kind) for z in zone for t in z]
            if any(i == r.id for i, _, _ in things):
                return [t for t in things if self.a.source is None or t[0] != self.a.source.id or t[0] == r.id]
        return [(i.id, i.card.name, "spell") for i in s.stack]

    def pick(self, text: str, refs: tuple[Ref, ...], ours: bool = False, library: bool = False, count: bool = False) -> None:
        """One question for each, in the order of the plan; what is chosen is no longer on the list. ``count``: "(selected 1 of 3, min 3)"."""
        taken: set[str] = set()
        for k, r in enumerate(refs):
            if r.id == UNKNOWN.id:
                return                                                 # which card it is, is seen only then
            left = [o for o in self.listed(r, ours, library) if o[0] not in taken]
            meant = next((i for i, _, _ in left if i == r.id), None) or next((i for i, n, kind in left if n == r.name and (kind == "player" or i[0] == "q")), None)
            assert meant is not None, f"{self.a}: {text}: {r} is nowhere"
            taken.add(meant)
            more = f" (selected {k} of {len(refs)}, min {len(refs)})" if count else ""
            self.ask("GAME_TARGET", text + more, w.choose(meant), LegalSpec("index", [{"index": n, "id": i, "name": name, "target_type": kind}
                                                                                       for n, (i, name, kind) in enumerate(left)], required=True))

    def aim(self, refs: tuple[Ref, ...]) -> None:
        for r in refs:
            t = self.state.thing(r.id)
            lies = self.state.zone_of(r.id)
            self.pick("Select a player" if t is None and lies is None and any(r.name == o.name for o in (self.state.me, *self.state.others)) else
                      "Select a spell" if t is None else "Select a card from your graveyard" if lies == "graveyard" else _kind(t), (r,))

    def modes(self, name: str, wanted: tuple[int, ...], n: int, most: int, least: int) -> None:
        """A mode is numbered only where its place in the list is not its printed one. Those chosen, and those not possible, are left out."""
        for lacks in ((), tuple(range(min(wanted))) if wanted else ()):
            self.pilot.asked.clear()
            for k in range(len(wanted) + (len(wanted) < most)):
                left = [m for m in range(n) if m not in (*lacks, *wanted[:k])]
                options = [f"{m + 1}. words" if m != at else "words" for at, m in enumerate(left)] + ["Done"] * (k >= least) + ["Cancel"]
                self.words(f"Choose mode (selected {k} of {most}, min {least}): {name}", options, left.index(wanted[k]) if k < len(wanted) else len(left), "GAME_CHOOSE_ABILITY")

    # ---- mana --------------------------------------------------------------------------------------------------------
    def colours(self) -> None:
        """A source that makes one of several colours asks which, each time; a land with an ability for each colour does not. Another colour
        than meant is no fault if all of it is spent and it still pays."""
        s, made, wrong = self.state, [], ""
        steps = steps_of(self.a.payment)
        for t in steps:
            if isinstance(t, Tap):
                made.append(t.makes)
            thing = s.thing(t.source.id) if isinstance(t, Tap) else None
            if thing is not None and any(isinstance(c, TapSelf) for c in abilities_of(s, thing)[t.ability].extra):
                self.state = self.state.with_me(battlefield=tuple(replace(x, tapped=x.tapped or x.id == thing.id) for x in self.state.me.battlefield))
            could = [o for e in abilities_of(s, thing)[t.ability].effects if isinstance(e, v.AddMana) for o in outputs(s, thing, e)] if thing else []
            if len(set(could)) > 1 and max(map(len, could)) == 1:
                text, wanted = "Select a color of mana to add 1 of it", "WUBRG".index(t.makes[0])
                said = self.ask("GAME_CHOOSE_CHOICE", text, None, LegalSpec("index", [{"index": k, "description": o} for k, o in enumerate(COLOURS.values())]))
                if int(said["choice"]) != wanted:
                    wrong = wrong or f"{self.a}: {text}, said {said}, meant {w.choose(str(wanted))}"
                    made[-1] = "WUBRG"[int(said["choice"])] + t.makes[1:]
        paid = Counter(t.colour if isinstance(t, Spend) else t.pays for t in steps if not isinstance(t, Tap))
        floated = paid - Counter("".join(t.makes for t in steps if isinstance(t, Tap)))
        if wrong and (any(isinstance(t, Tap) and t.feeds for t in steps) or not self._pays("".join((*made, *floated.elements())))):
            raise Misled(wrong)
        self.state = s

    def _pays(self, mana: str) -> bool:
        s, a = self.state, self.a
        thing = s.thing(a.source.id)
        if a.kind is Kind.CAST:
            cost = spell_cost(s, thing, next((x for x in ways(self.before, thing) if x is not None and x.key == a.ability), None), a.x)
        else:
            cost = ability_cost(s, thing, next(x for x in all_abilities(s, thing) if x.key == a.ability), a.x)
        pips = sorted((p for p in cost.pips), key=len) if cost else []
        for _ in range(a.payment.phyrexian):
            pips.remove(next(p for p in pips if "P" in p))

        def fits(left: str, due: list[frozenset[str]]) -> bool:
            return not due or any(c in due[0] and fits(left[:k] + left[k + 1:], due[1:]) for k, c in enumerate(left))
        return cost is not None and len(mana) == len(pips) + cost.generic and fits(mana, pips)

    def floated(self) -> None:
        """Mana made for itself: one colour for all of it, or so much of each, and then what another permanent adds."""
        s, pick, thing = self.state, self.a.pick("colour"), self.state.thing(self.a.source.id)
        ability = next(a for a in abilities_of(s, thing) if a.key == self.a.ability)
        made = [o for e in ability.effects if isinstance(e, v.AddMana) for o in outputs(s, thing, e)]
        if pick is None or len(set(made)) < 2 or not pick.word or "C" in pick.word:
            return
        n = min(map(len, made))
        own, more = (pick.word[:n], pick.word[n:]) if len(pick.word) > 1 else (pick.word, "")
        if any(len(set(o)) > 1 for o in made):
            self.ask("GAME_GET_MULTI_AMOUNT", "Distribute mana among colors", w.amounts([own.count(c) for c in "WUBRG"]),
                     LegalSpec("multi_amount", items=[{"description": c} for c in "WUBRG"], total_min=n, total_max=n))
        else:
            self.words(f"Select a color of mana to add {n} of it", list(COLOURS.values()), "WUBRG".index(own[0]))
        produced = [c for c in "WUBRG" if c in own]
        if len(produced) > 1 and set(more) <= set(produced):
            said = [self.ask("GAME_CHOOSE_CHOICE", "Pick the type of mana to produce", None,
                             LegalSpec("index", [{"index": k, "description": COLOURS[c]} for k, c in enumerate(produced)])) for _ in more]
            if Counter(produced[int(x["choice"])] for x in said) != Counter(more):
                raise Misled(f"{self.a}: more mana, said {said}, meant {more}")


def asked_words(do: Callable[[], None]) -> list[str]:
    """The questions that are put while this is done."""
    n = len(TEXTS)
    do()
    return TEXTS[n:]


def _kind(t: Thing) -> str:
    return "Select a land" if t.card.is_land else "Select a creature" if t.card.is_creature else "Select a permanent"


# ---- a play is announced ---------------------------------------------------------------------------------------------
def played(state: State, a: Action) -> None:
    """What the engine asks before the play is on the stack: how it is cast, X, modes, targets, what is given up for it, and with what mana."""
    assert a.source is not None
    thing = state.thing(a.source.id)
    assert thing is not None, a
    card, spell = thing.card, a.kind is Kind.CAST
    here = replace(state, stack=(Item(a.source.id, card, True, state.me.name, is_spell=spell), *state.stack)) if a.kind in (Kind.CAST, Kind.ACTIVATE) else state
    q = Questions(here, state, a, apply(state, a))
    either = next((x for x in card.ways if x.instead), None) if spell else None
    if spell:
        hows = [x.key for x in card.ways if x.zone == v.HAND and x.key in HOWS]
        if hows and state.zone_of(thing.id) == "hand" and (a.ability in hows or not a.ability):
            q.words("You may choose an alternative cost", [*(f"{HOWS[k]} (source: {card.name})" for k in hows), "Cast with no alternative cost: {2}{U}"],
                    hows.index(a.ability) if a.ability else len(hows))
        for x in card.optional:
            q.yes(ADDED[x.key], x.key in parts_of(a.ability))
    if a.x or spell and card.cost is not None and card.cost.xs:
        q.ask("GAME_GET_AMOUNT", f"Announce the value for {{X}} (source: {card.name})", w.amount(a.x), LegalSpec("amount", min=0, max=OPEN))
    if a.mode:
        q.modes(card.name, a.mode, len(card.modes), card.choose if len(a.mode) == 1 else len(card.modes), 1)
    q.aim(a.targets)
    p, own = a.payment, a.source.id
    if a.kind in (Kind.CAST, Kind.ACTIVATE):                           # a mana ability gives up all of its kind, or itself
        given = {k: tuple(r for r in getattr(p, k) if r.id != own) for k in ("sacrificed", "discarded", "exiled", "returned", "tapped")}
        if either is not None:                                         # one of two prices: the printed one stands first
            first = "Pay 5 life" if any(isinstance(c, v.PayLife) for c in card.extra) else "Sacrifice a legendary creature"
            q.yes(f"{first} or {{2}}?", a.ability != either.key)
        q.pick("Select a permanent (to sacrifice)", given["sacrificed"], ours=True)
        q.pick("Select card to discard", given["discarded"], ours=True, count=True)
        q.pick("Select card to exile", given["exiled"], ours=True, count=True)
        for r in given["returned"]:                                    # in the words of a target
            q.pick(_kind(state.thing(r.id)), (r,), ours=True)
        q.pick("Select an untapped creature you control", given["tapped"], ours=True)
        for k in range(sum("P" in pip for pip in card.cost.pips) if spell and card.cost else 0):
            q.yes("Pay 2 life instead of {U} (phyrexian cost)?", k < p.phyrexian)
        q.colours()
    elif a.kind is Kind.MANA:
        q.floated()
    elif a.kind is Kind.LAND:
        q.pilot.asked.clear()
        _enters(q, find(card.back) if a.ability == "back" else card, tuple(k for k in a.picks if not k.of))


def in_turn(state: State, a: Action, after: State) -> None:
    """Triggers that come at once: "goes to the stack first" is asked until one is left."""
    here = {id(i) for i in state.stack}
    new = [i for i in after.stack if i.mine and id(i) not in here and not i.is_spell and i.id.startswith("trigger:")]
    placed = [i for i in after.stack if i not in new]
    while len(new) > 1:
        lowest = new[-1]
        names = [i.card.name for i in new]
        if len(set(names)) > 1:
            q = Questions(replace(after, stack=tuple(replace(i, trigger=not i.is_spell) for i in placed)), state, a, after)
            said = q.ask("GAME_TARGET", "Pick triggered ability (goes to the stack first)", None,
                         LegalSpec("index", [{"index": k, "id": f"t{k}", "name": "Ability", "source_card": n, "target_type": "card", "ability_text": "words"} for k, n in enumerate(names)], required=True))
            if names[int(said["choice"][1:])] != lowest.card.name:
                raise Misled(f"{a}: {said} of {names} first, meant {lowest.card.name}")
        new.remove(lowest)
        placed = [lowest, *placed]


# ---- an object resolves ----------------------------------------------------------------------------------------------
def _enters(q: Questions, card, picks: tuple[Pick, ...]) -> None:
    """How a permanent enters: what it copies, what is paid for it."""
    found = {k.what: k for k in reversed(picks)}
    if any(isinstance(e, v.EntersAsCopy) for e in card.enters):
        q.yes(f"Use effect of {card.name}?", "copy" in found)
        if "copy" in found:
            q.pick("Select a permanent", found["copy"].refs)
            card = next(t.card for o in (q.state.me, *q.state.others) for t in o.battlefield if t.id == found["copy"].refs[0].id)
    for e in card.enters:
        paid = found.get("enter paying")
        if isinstance(e, v.EntersTapped) and isinstance(e.unless, v.PayLife) and paid is not None:
            q.yes(f"pay 2 life? (otherwise {card.name} becomes tapped)", paid.word == "yes")
        elif isinstance(e, v.EntersOnlyIf) and paid is not None:
            q.yes(f"Discard land? (Otherwise {card.name} goes to graveyard)", paid.word == "yes")
            q.pick("Select a card to discard", paid.refs)


def _own_share(picks: tuple[Pick, ...], cause: Thing | None) -> tuple[Pick, ...]:
    """Of the answers for several triggers of one card those for this one: from its "may" on to the next."""
    at = [k for k, p in enumerate(picks) if p.what == "may" and p.refs]
    if cause is None or not at:
        return picks
    first = next((k for k in at if any(r.id == cause.id or r.id.startswith("lib:") and r.name == cause.card.name for r in picks[k].refs)), None)
    return picks if first is None else picks[first:next((k for k in at if k > first), len(picks))]


def resolves(state: State) -> None:
    """What is asked while the top of the stack resolves."""
    top = state.stack[0]
    if not top.mine or top.action is None:
        return
    a, name = top.action, top.card.name
    trigger = bool(Scene(top).asks)
    here = replace(state, stack=(replace(top, trigger=trigger), *state.stack[1:]))
    q = Questions(here, here, PASS, apply(state, PASS))
    if trigger:
        picks = _own_share(tuple(k for k in a.picks if k.of == name), top.cause)
        effects = top.effects
    else:
        picks, effects = tuple(k for k in a.picks if not k.of), top.effects
        if top.is_spell:
            effects = tuple(e for m in a.mode for e in top.card.modes[m]) if top.card.modes else top.card.cast
            if top.card.is_permanent:
                _enters(q, top.card, picks)
                picks = tuple(k for k in picks if k.what not in ("copy", "enter paying"))
    if any(isinstance(e, v.Imprint) for e in effects):                 # asked whether or not the plan imprints
        chosen = tuple(r for k in picks if k.what == "imprint" for r in k.refs)
        q.yes(f"Imprint &mdash; When {name} enters, you may exile a nonartifact, nonland card from your hand.", bool(chosen))
        q.pick("Select a nonartifact, nonland card", chosen)
        return
    words = tuple(facts.words(effects))
    may = next((k for k in picks if k.what == "may"), None)
    if may is not None:
        price = next((e.cost for e in words if isinstance(e, v.May) and e.cost), "")
        coming = any(t.when == v.ENTERS and t.effects == effects for t in top.card.triggers)
        q.yes(f"Pay {price} and do it? (Discarded card: {may.refs[0].name if may.refs else name})" if price else
              f"When {name} enters, you may do it." if coming else "Do it?", may.word == "yes")
        if may.word != "yes":
            return
    for k in picks:
        _answer(q, k, words, name, trigger)
    if top.action.kind is not Kind.PASS and any(isinstance(e, v.ExileUntilRepeat) for e in words) and not any(k.what == "search" for k in picks):
        q.yes("Put Ponder into your hand?", False)
    if (e := next((e for e in words if isinstance(e, v.Untap) and not e.each and not e.exactly and e.what.name != v.SELF), None)) is not None and not any(k.what in ("untap", "mode") for k in picks):
        _untaps(q, state, e)


def _answer(q: Questions, k: Pick, words: tuple, name: str, trigger: bool) -> None:
    if k.what in ("may", *SETTLED):
        return
    if k.what == "search":
        e = next((e for e in words if isinstance(e, v.Search)), None)
        if trigger and e is None and any(isinstance(x, v.Search) for t in q.state.stack[0].card.triggers for x in facts.words(t.effects)):
            return                                                     # said for another trigger of the same card
        if any(isinstance(x, v.ExileUntilRepeat) for x in words):      # card by card
            q.yes("Put Ponder into your hand?" if k.refs[0].name != "Ponder" else "Put Opt into your hand?", False)
            q.yes(f"Put {k.refs[0].name} into your hand?", True)
            return
        if e is not None and v.GRAVEYARD in e.zones:                   # both zones are asked for
            for zone in ("library", "graveyard"):
                q.yes(f"Search your {zone} for a creature card with mana value X or less?", any((q.state.zone_of(r.id) == "graveyard") == (zone == "graveyard") for r in k.refs))
        q.pick("Select a card", k.refs, library=True, count=len(k.refs) > 1)
        if e is not None and e.cast_free is not None:
            q.yes(f"Cast spell without paying its mana cost ({k.refs[0].name})?", any(x.what == "cast it" for x in q.state.stack[0].action.picks))
    elif k.what == "cast it":
        return
    elif k.what == "name":
        q.ask("GAME_CHOOSE_CHOICE", "Choose a card name", w.spell_out(k.word), LegalSpec("index", [], respond_with="text=Name"))
    elif k.what == "mode":
        e = next(e for e in words if isinstance(e, v.Choose))
        wanted = tuple(int(c) for c in k.word.split(",") if c)
        done = [x for m in wanted for x in e.modes[m] if isinstance(x, (v.Tap, v.Untap))]
        if done and len(e.modes) == 2:                                 # "you may tap or untap": one question, by how it stands
            q.yes(f"{type(done[0]).__name__} that permanent?", True)
        else:
            q.modes(name, wanted, len(e.modes), e.most, e.least)
    elif k.what == "enter paying":                                     # of a land that is fetched
        q.yes("pay 2 life? (otherwise the land becomes tapped)", k.word == "yes")
    elif k.what == "discard":
        q.pick("Select card to discard", k.refs, ours=True, count=True)
    elif k.what == "sacrifice":
        q.pick("Select a permanent (to sacrifice)", k.refs, ours=True)
    elif k.what == "put":
        q.pick("Select a permanent card (to put onto the battlefield)", k.refs, library=True)
    elif k.what == "copy":
        q.yes("Copy this spell?", True, planned=False)
        gone = {r.id for r in q.state.stack[0].targets if r not in k.refs}                # what the spell itself brought back lies there no longer
        q.state = replace(q.state, me=replace(q.state.me, graveyard=tuple(t for t in q.state.me.graveyard if t.id not in gone)))
        q.aim(k.refs)
    elif k.what in ("target", "untap"):
        q.aim(k.refs)
    else:
        raise AssertionError(f"nobody asks {k}")


def _untaps(q: Questions, state: State, e: v.Untap) -> None:
    """Up to so many: together those the model untaps, in any order, whoever answers. A planeswalker asks as it is announced."""
    after = apply(state, PASS)
    meant = {t.id for t in state.me.battlefield if t.tapped and (n := after.thing(t.id)) is not None and not n.tapped and after.zone_of(t.id) == "battlefield"}
    if not meant or "Planeswalker" in q.state.stack[0].card.types or q.state.stack[0].cause is not None and not q.state.stack[0].trigger:
        return
    said: set[str] = set()
    for k in range(len(meant)):
        left = [t for t in state.me.battlefield if t.id not in said and matches(e.what, t.card, thing=t)]
        got = q.ask("GAME_TARGET", f"Select permanents (selected {k} of {len(meant)})", None,
                    LegalSpec("index", [{"index": n, "id": t.id, "name": t.card.name, "target_type": "permanent"} for n, t in enumerate(left)], can_cancel=True), planned=False)
        said.add(str(got["choice"]))
    if said != meant:
        raise Misled(f"{q.state.stack[0].card.name}: untaps {sorted(said)}, meant {sorted(meant)}")


def as_sent(state: State, steps: tuple[Action, ...]) -> tuple[State, int]:
    """The end of the plan, and how many prices were paid while something resolved: each must have been sent with the play before it."""
    state, count, due, paid, needed = in_order(state), [0], [], 0, str(steps)
    for a in steps:
        if a.kind is not Kind.PASS:
            a = bind(a, state)
            if a.source is not None:
                played(state, a)
            own = list(entries(a.payment, state))
            sent = [e for e in start(a, True, None, state).get("mana_plan", "").split(",") if e]
            assert sent[:len(own)] == own, (str(a), sent, own)
            due = sent[len(own):]
        elif state.stack:
            resolves(state)
        after = apply(state, a)
        in_turn(state, a, after)
        for p in after.prices[len(state.prices):]:
            need = list(entries(p, state))
            assert due[:len(need)] == need, f"{a}: paid with {need}, but told the engine {due}"
            due, paid = due[len(need):], paid + 1
        state = renamed(after, count, needed)
    return state, paid


__all__ = ["ADDED", "COLOURS", "HOWS", "Misled", "Questions", "as_sent", "asked_words", "in_turn", "played", "resolves"]
