"""What a card is good for, derived from its description. There is no other list."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from ..cards import TABLE, find
from ..cards import vocabulary as v
from ..cards.card import Card, Cost, cost_of
from ..cards.words import BASICS
from ..limits import limit
from ..model.rules import matches
from ..model.state import Thing
from ..weights import WEIGHTS, total


OF_OTHERS = ("legends", "own permanents", "opponents' lands")           # AddMana.among: whose colours it takes
SOME = 2                                              # cards an ability that costs mana finds while it matters
EACH_TURN = (v.UPKEEP, v.DRAW_STEP, "first main phase", "second main phase", v.END_STEP)
AGAIN = 4                                             # times something that happens again and again happens while it matters


def words(effects: tuple[v.Effect, ...]) -> Iterator[v.Effect]:
    """All effects, those inside conditions too."""
    for e in effects:
        yield e
        if isinstance(e, v.If):
            yield from words((*e.then, *e.otherwise))
        elif isinstance(e, v.May):
            yield from words(e.effects)


@lru_cache(maxsize=None)
def spell_words(card: Card) -> tuple[v.Effect, ...]:
    return tuple(words((*card.cast, *(e for m in card.modes for e in m))))


@lru_cache(maxsize=None)
def makes(card: Card) -> int:
    """Mana one use of it makes at most: a ritual resolving, a rock tapped."""
    best = 0
    for e in (*spell_words(card), *(e for a in card.abilities if a.is_mana for e in words(a.effects))):
        if isinstance(e, v.AddMana):
            n = len(e.mana) or (e.any if isinstance(e.any, int) else 3)
            best = max(best, n * (e.times if isinstance(e.times, int) else 5))
        elif isinstance(e, v.MakeToken) and e.who == v.YOU and find(e.token).mana_abilities:
            best = max(best, e.count if isinstance(e.count, int) else 1)
        elif isinstance(e, v.Grant) and isinstance(e.gives, v.Ability) and e.gives.is_mana:
            best = max(best, 3)
        elif isinstance(e, v.Untap) and e.each:
            best = max(best, 3)
    return best


@lru_cache(maxsize=None)
def untaps(card: Card) -> bool:
    """A use of it untaps other permanents, so that what made mana makes it again: cast, as it enters, or by an ability."""
    enters = (e for t in card.triggers if t.when == v.ENTERS for e in t.effects)
    used = (e for a in card.abilities if not a.is_mana and a.zone == v.BATTLEFIELD for e in a.effects)
    ways = list(words((*spell_words(card), *enters, *used)))
    ways += [e for w in ways if isinstance(w, v.Choose) for m in w.modes for e in words(m)]
    return any(isinstance(e, v.Untap) and e.what.name != v.SELF for e in ways)


@lru_cache(maxsize=None)
def needs_imprint(card: Card) -> bool:
    """It makes mana of the colours of what it exiled, and none without."""
    return any(isinstance(e, v.AddMana) and e.among == "imprint" for a in card.mana_abilities for e in words(a.effects))


@lru_cache(maxsize=None)
def varies(card: Card) -> bool:
    """What its mana abilities make hangs on what else is there: a count, a condition, colours of others."""
    return any(a.condition is not None or isinstance(e, v.AddMana) and not (isinstance(e.any, int) and isinstance(e.times, int) and e.among not in OF_OTHERS)
               for a in card.mana_abilities for e in words(a.effects))


@lru_cache(maxsize=None)
def searches(card: Card) -> tuple[v.Search, ...]:
    """What it can look for: when cast, as it enters, or by an ability."""
    from_hand = (e for a in card.abilities if a.zone == v.HAND for e in words(a.effects))
    looks = (v.Search(to=v.TOP) if isinstance(e, v.DigForLife) else e for e in (*spell_words(card), *from_hand))
    return tuple(e for e in looks if isinstance(e, v.Search)) + finds_in_play(card)


@lru_cache(maxsize=None)
def finds_only_basics(card: Card) -> bool:
    """All it looks for is a land of a basic kind: that is worth the land, not what a search for the card we need is."""
    looks = searches(card)
    return bool(looks) and all((e.what.types == (v.LAND,) and "Basic" in e.what.supers) or bool(e.what.subtypes) and set(e.what.subtypes) <= BASICS for e in looks)


@lru_cache(maxsize=None)
def finds_in_play(card: Card) -> tuple[v.Search, ...]:
    """The part of it that is left if it is put into play instead of cast."""
    enters = (e for t in card.triggers if t.when == v.ENTERS and t.what == v.SELF for e in words(t.effects))
    return tuple(e for e in (*enters, *(e for a in card.abilities if a.zone != v.HAND for e in words(a.effects))) if isinstance(e, v.Search))


@lru_cache(maxsize=None)
def finds_as_it_dies(card: Card) -> tuple[v.Search, ...]:
    """What it puts onto the battlefield from the library when it dies."""
    return tuple(e for t in card.triggers if t.when == v.DIES and t.what == v.SELF for e in words(t.effects) if isinstance(e, v.Search) and e.to == v.BATTLEFIELD)


@lru_cache(maxsize=None)
def searches_on(card: Card) -> bool:
    """An ability for mana alone puts what it finds into play: as often as we can pay."""
    return search_cost(card) is not None


@lru_cache(maxsize=None)
def search_cost(card: Card) -> Cost | None:
    """What such an ability asks for each time."""
    return next((cost_of(a.cost) for a in card.abilities if a.zone == v.BATTLEFIELD and not a.extra and a.cost
                 and any(isinstance(e, v.Search) and e.to == v.BATTLEFIELD for e in words(a.effects))), None)


@lru_cache(maxsize=None)
def hastens(card: Card) -> bool:
    """While it is there our creatures can be used the turn they come."""
    return any(isinstance(s, v.ActsAsHasty) for s in card.static)


@lru_cache(maxsize=None)
def taps(card: Card) -> bool:
    """An ability of it, for mana or not, taps it."""
    return any(isinstance(c, v.TapSelf) for a in card.abilities for c in a.extra)


@lru_cache(maxsize=None)
def ready_at_once(card: Card) -> bool:
    """Put into play it makes mana in the same turn, untaps something as it enters, or lets our creatures be used at once."""
    if any(isinstance(e, v.EntersTapped) and e.unless is None for e in card.enters):
        return False
    enters = (e for t in card.triggers if t.when == v.ENTERS and t.what == v.SELF for e in words(t.effects))
    if hastens(card):
        return True
    return makes(card) > 0 and bool(card.mana_abilities) and not card.is_creature or any(isinstance(e, v.Untap) for e in enters)


def finds(card: Card, name: str) -> bool:
    return any(matches(s.what, find(name), x=99, asker=card) for s in searches(card))


@lru_cache(maxsize=None)
def returns(card: Card, name: str) -> bool:
    """It brings this card back out of our graveyard, to the hand or into play."""
    enters = (e for t in card.triggers if t.when == v.ENTERS and t.what == v.SELF for e in words(t.effects))
    return any(isinstance(e, v.Return) and e.zone == v.GRAVEYARD and e.what.name != v.SELF and matches(e.what, find(name), x=99, asker=card)
               for e in (*spell_words(card), *enters, *(e for a in card.abilities for e in words(a.effects))))


def casts_found(card: Card, name: str) -> bool:
    """What it finds may be cast for nothing, for a further cost."""
    return any(s.cast_free is not None and matches(s.what, find(name), x=99, asker=card) and matches(s.cast_free, find(name)) for s in searches(card))


def digs(card: Card) -> bool:
    """Finds any card, for all that lies above it."""
    return any(isinstance(e, (v.ExileUntilNamed, v.ExileUntilRepeat)) for e in spell_words(card))


@lru_cache(maxsize=None)
def answers(card: Card) -> tuple[v.Counter | v.ExileObject | v.NewTargets, ...]:
    """The ways it stops a spell. New targets for itself or for a copy stop nothing."""
    return tuple(e for e in spell_words(card) if isinstance(e, v.Counter) or isinstance(e, v.NewTargets) and isinstance(e.what, v.Filter) and not e.copy
                 or isinstance(e, v.ExileObject) and e.zone == v.STACK)


@lru_cache(maxsize=None)
def removes(card: Card) -> bool:
    """A spell that takes a permanent of an opponent's away: one is bound to come that is worth more than the one that is there."""
    return not card.is_permanent and any(isinstance(e, (v.Destroy, v.ExileObject, v.GainControl)) and getattr(e, "zone", v.BATTLEFIELD) == v.BATTLEFIELD
                                         or isinstance(e, v.Damage) and not e.to in (v.OPPONENTS, "each opponent") for e in spell_words(card))


@lru_cache(maxsize=None)
def answers_from_hand(card: Card) -> bool:
    """Besides what it is, it can be given up from the hand to take something away: a land that is an answer too."""
    return any(isinstance(e, (v.Counter, v.Destroy, v.Bounce, v.ExileObject)) for a in card.abilities if a.zone == v.HAND for e in words(a.effects))


@lru_cache(maxsize=None)
def ends_casting(card: Card) -> bool:
    """While the turn lasts it lets opponents cast nothing more, whatever they hold."""
    return card.instant_speed and any(isinstance(e, v.Grant) and isinstance(e.gives, v.Forbid) and e.gives.action == v.CAST and e.gives.per_turn is None
                                      and e.gives.what == v.ANY and e.gives.who in (v.OPPONENTS, "target") for e in spell_words(card))


def brings_now(effects: tuple[v.Effect, ...]) -> float:
    """Cards the owner of these effects has in hand once they have resolved, to cast this very turn."""
    said, n = tuple(words(effects)), 0.0
    for e in said:
        if isinstance(e, v.Draw) and e.who in (v.YOU, v.EACH) or isinstance(e, v.NewHands):
            n += e.n if isinstance(e.n, int) else 7 if isinstance(e, v.NewHands) else 2
        elif isinstance(e, v.DrawForLife):
            n += 10
    return n


@lru_cache(maxsize=None)
def draws(card: Card) -> float:
    """Cards it brings, roughly."""
    n = 0.0
    for e in (*spell_words(card), *(e for t in card.triggers for e in words(t.effects)), *(e for a in card.abilities for e in words(a.effects))):
        if isinstance(e, v.Draw) and e.who == v.YOU:
            n += e.n if isinstance(e.n, int) else 2
        elif isinstance(e, (v.DrawForLife, v.ExileThenHand)):
            n += 10
        elif isinstance(e, v.NewHands):
            n += 4
    return n


@lru_cache(maxsize=None)
def draws_while_here(card: Card, life: int = 40) -> float:
    """Cards a permanent goes on to bring: what happens again and again brings several, what it did as it entered nothing more.
    ``life``: what we can still pay for them. A permanent that takes our draws away costs as many as another would bring."""
    n = 0.0 - AGAIN * any(isinstance(s, v.SkipDraw) for s in card.static)
    for a in card.abilities:
        price = sum(c.n for c in a.extra if isinstance(c, v.PayLife) and isinstance(c.n, int))
        if price and any(isinstance(e, (v.Draw, v.ExileThenHand)) for e in words(a.effects)):
            n += min(10 + AGAIN, max(0, life - limit(card.name).life_left) // price)
    often = [(_each(t.effects), AGAIN) for t in card.triggers if t.when != v.ENTERS]
    often += [(a.effects, 1 if any(isinstance(c, v.Sacrifice) and c.what == v.SELF for c in a.extra) else AGAIN)
              for a in card.abilities if a.zone == v.BATTLEFIELD and not any(isinstance(c, v.PayLife) for c in a.extra)]
    for effects, times in often:
        for e in words(effects):
            if isinstance(e, v.Draw) and e.who == v.YOU:
                n += times * (e.n if isinstance(e.n, int) else 2)
            elif isinstance(e, (v.DrawForLife, v.ExileThenHand)):
                n += 10
    return n


@lru_cache(maxsize=None)
def opens_graveyard(card: Card) -> bool:
    """While it is in play we may cast from our graveyard."""
    return any(isinstance(s, v.CastFromGraveyard) for s in card.static)


@lru_cache(maxsize=None)
def passes_on(card: Card) -> bool:
    """Who uses it gives it to an opponent, who can use it next."""
    return any(isinstance(e, v.GiveItself) for a in card.abilities for e in words(a.effects))


def _each(effects: tuple[v.Effect, ...]) -> tuple[v.Effect, ...]:
    """With what may be chosen, if all of it may be."""
    return tuple(x for e in effects for x in ((y for m in e.modes for y in m) if isinstance(e, v.Choose) and e.most >= len(e.modes) else (e,)))


@lru_cache(maxsize=None)
def treasures_while_here(card: Card) -> tuple[float, float]:
    """Tokens for mana that a permanent goes on to bring with nothing more from us; and the part of them that waits for an opponent."""
    n, theirs = 0.0, 0.0
    for t in card.triggers:
        if t.when in (v.ENTERS, v.HITS_PLAYER, v.TAPPED) or t.condition is not None or t.what == v.SELF and t.when not in EACH_TURN:
            continue
        for e in words(_each(t.effects)):
            if isinstance(e, v.MakeToken) and e.who == v.YOU and e.token and find(e.token).mana_abilities:
                n += AGAIN * (e.count if isinstance(e.count, int) else 1)
                theirs += AGAIN * (t.who == v.OPPONENT)
    return n, theirs


@lru_cache(maxsize=None)
def draws_from_others(card: Card) -> float:
    """The part of them that only comes when an opponent does something."""
    return AGAIN * sum(e.n if isinstance(e.n, int) else 2 for t in card.triggers if t.who == v.OPPONENT and t.when != v.ENTERS
                       for e in words(t.effects) if isinstance(e, v.Draw) and e.who == v.YOU)


@lru_cache(maxsize=None)
def dearer(card: Card) -> str:
    """The counters by which it asks for more each turn to stay; "" if it does not."""
    return next((e.times.kind for t in card.triggers for e in t.effects if isinstance(e, v.May) and isinstance(e.times, v.Counters)
                 and any(isinstance(x, v.MakeSacrifice) and x.what.name == v.SELF for x in e.otherwise)), "")


@lru_cache(maxsize=None)
def too_dear(card: Card, life: int) -> bool:
    """It draws for life, and its limit lets us spend none of what we have."""
    said = (*spell_words(card), *(e for a in card.abilities if any(isinstance(c, v.PayLife) for c in a.extra) for e in words(a.effects)))
    return life <= limit(card.name).life_left and any(isinstance(e, (v.DrawForLife, v.ExileThenHand)) for e in said)


@lru_cache(maxsize=None)
def finds_while_here(card: Card) -> int:
    """Cards a permanent can still find for us: one if it is gone by that, several if not. A search for nothing but lands is mana."""
    spells = [c for n in TABLE if not (c := find(n)).is_land]
    n = 0
    for a in card.abilities:
        if a.zone == v.BATTLEFIELD and any(isinstance(e, v.Dig) or isinstance(e, v.Search) and e.who == v.YOU and any(matches(e.what, c, x=99, asker=card) for c in spells)
                                           for e in words(a.effects)):
            gone = any(isinstance(c, v.Sacrifice) and c.what == v.SELF for c in a.extra) or passes_on(card)
            n += 1 if gone else SOME
    return n


@lru_cache(maxsize=None)
def leaves_by_itself(card: Card) -> bool:
    """Gone before our next turn."""
    return any(t.when == v.END_STEP and any(isinstance(e, v.MakeSacrifice) and e.what.name == v.SELF for e in t.effects) for t in card.triggers)


def goes(thing: Thing) -> bool:
    """This permanent of ours is not there any more in our next turn."""
    return bool(thing.until) or leaves_by_itself(thing.card)


def hurts(thing: Thing) -> int:
    """Life this permanent of ours is sure to cost us before our next main phase, as it stands now: tapped or not, with its counters."""
    return sum(n if isinstance(n, int) else thing.counter(n.kind) for n in _upkeep(thing.card, thing.tapped))


@lru_cache(maxsize=None)
def _upkeep(card: Card, tapped: bool) -> tuple[int | v.Counters, ...]:
    return tuple(e.n for t in card.triggers if t.when in (v.UPKEEP, v.DRAW_STEP) and t.who == v.YOU and (t.condition is None or t.condition == v.Was("tapped") and tapped)
                 for e in t.effects if isinstance(e, (v.Damage, v.LoseLife)) and isinstance(e.n, (int, v.Counters)) and getattr(e, "to", getattr(e, "who", "")) == v.YOU)


@lru_cache(maxsize=None)
def colours(card: Card) -> frozenset[str]:
    """Colours its own mana abilities can make."""
    return frozenset(m for a in card.abilities if a.is_mana for e in words(a.effects) if isinstance(e, v.AddMana)
                     for m in (e.mana or ("WUBRG" if e.any else "")))


@lru_cache(maxsize=None)
def fodder(card: Card) -> bool:
    """Something cheap to sacrifice."""
    return card.is_creature and card.value <= 1


@lru_cache(maxsize=None)
def wins(card: Card) -> bool:
    return any(isinstance(e, v.WinGame) for e in (*spell_words(card), *(e for t in card.triggers for e in words(t.effects))))


@lru_cache(maxsize=None)
def last_turn(card: Card) -> bool:
    """It gives us an extra turn at whose end we lose."""
    return any(isinstance(e, v.ExtraTurn) and e.lose_after for e in spell_words(card))


@lru_cache(maxsize=None)
def ends_game(card: Card) -> bool:
    """Its owner wins if it resolves, or empties their library, which is done for nothing else."""
    return wins(card) or any(isinstance(e, (v.ExileUntilNamed, v.ExileUntilRepeat)) for e in spell_words(card))


@lru_cache(maxsize=None)
def threat(card: Card) -> float:
    """How much we would like an opponent's spell not to resolve, from 0 to 10."""
    w = WEIGHTS.threat
    if wins(card):
        return 10.0
    least = max(w["empties_library"] * ends_game(card), w["opens_graveyard"] * any(isinstance(s, v.CastFromGraveyard) for s in card.static))
    return max(least, min(w["most"], total({"draws": draws(card), "searches": bool(searches(card) and not card.is_land),
                                            "static": bool(card.static), "mana_value": card.value}, w)))


def threat_of(effects: tuple[v.Effect, ...]) -> float:
    """The same for an ability: only what it does now counts."""
    said = tuple(words(effects))
    if any(isinstance(e, v.WinGame) for e in said):
        return 10.0
    drawn = sum(e.n if isinstance(e.n, int) else 2 for e in said if isinstance(e, v.Draw) and e.who == v.YOU)
    big = 10 * any(isinstance(e, (v.DrawForLife, v.ExileThenHand)) for e in said)
    return min(WEIGHTS.threat["most"], total({"draws": drawn + big, "searches": any(isinstance(e, v.Search) for e in said)}, WEIGHTS.threat))
