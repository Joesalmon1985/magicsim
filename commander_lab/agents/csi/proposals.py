"""What the pilot worked out at a planning point, as ``Tactic``s (tactics.py): one adapter for each shape it already has. Brief v10, section 4;
docs/cedh/architecture/TACTICS-AND-STRATEGY.md.

Nothing is worked out here. A figure is copied from where the pilot left it: the search's result, the planner's values, or the reason of a rule that weighed
two numbers and wrote them down ("worth 0.62 against 0.50"). What is not there is None. The order of a library, a hand of another player and the
future are in none of the shapes, so they cannot be in a tactic; plan_point_v2.py checks every name again before it is written.

In play a search asks ``kind_of`` (choice.py, `find` and `build`) and the planning points take the rest (plan_point_v2.py): the record, no answer."""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from typing import Any

from .arbiter import level_of
from .tactics import Figure, Tactic

OPEN_ENDED = {"engine", "loop", "bounce", "dig", "draw", "drawx", "copy", "treasure"}      # steps whose number or price a route does not fix
LEAVES_HAND = {"cast", "transmute", "guide"}
OTHER_COST = re.compile(r"rather than pay|without paying|\bevoke\b|\bdelve\b|\bconvoke\b|\bimprovise\b|additional cost|costs? \{?\w+\}? less", re.I)
MAKES_MANA = re.compile(r"\badd \{|\badd (?:one|two|three|x|an amount of) mana|\badds? .{0,30}\bmana\b", re.I)
DRAWS = re.compile(r"(?<!opponent )\bdraws? (?:a|two|three|four|seven|x|that many|\w+) (?:additional )?cards?\b|put (?:that|those|the revealed) cards? into your hand", re.I)
SEARCHES = re.compile(r"\bsearch your library for (?!(?:a|up to \w+) (?:basic )?land)", re.I)
KINDS = {"mana": "mana", "cards": "draw", "find": "find", "land": "mana"}      # any other kind develops

# the rules that hold a play back, by what they write: (reason, name in STRATEGIC-RULES.md, the question it settles). The reason itself is never
# recorded: it may name a card that is only suspected
RULES = tuple((re.compile(p), rule, question) for p, rule, question in (
    (r"nothing of ours can pay|no payment for|cannot be paid|cannot pay", "unpayable", None),
    (r"could only be evoked", "evoke", None),
    (r"interaction held|^hold |: held|waits for (?:our|a) win|waits: no win of ours is at hand", "held_for_a_win", "reserve"),
    (r"outside a line|is outside it$|is a part of the win|mana reserved for|kept for the finish", "own_line", None),
    (r"in our hand buys .* the new hand", "keep_hand", "new_hand"),
    (r"the new hands bring the opponents", "dear_hand", "new_hand"),
    (r"for its tax alone waits|waits: .* wins in .* buys .* the play", "keep_mana", "open_mana"),
    (r"waits for the end step before our turn", "flash_waits", "open_mana"),
    (r"counters as it enters: it waits", "body_waits", "open_mana"),
    (r"waits for the turn of", "not_yet", "removal"),
    (r"waits: without .* wins in", "no_slower", "removal"),
    (r"waits: the most it can hit", "small_target", "removal"),
    (r"waits: (?:the most on the stack|nothing here needs|they cast it again|its copies do)", "counter_by_clock", "answer"),
    (r"^(?:\[csi\] )?Ad Nauseam waits|pays life to the floor|waits for the permanent that protects us", "nauseam", "life"),
    (r"drops the plan value", "plan_value", None),
    (r"^protects the plan", "plan_rule", None)))

GAIN_COST = re.compile(r"\bworth (\d+\.\d+) against (\d+\.\d+)")
DANGER = re.compile(r"\(danger (\d+\.\d+)\)")
ON_STACK = re.compile(r"the most on the stack is .* \((\d+\.\d+): ")
PLAY = re.compile(r"wins in (-?\d+\.\d+) turns, .* buys (\d+\.\d+) .*the (?:play|new hand) (-?\d+\.\d+)")
HANDS = re.compile(r"bring the opponents (-?\d+\.\d+) nearer .* and us (-?\d+\.\d+)")


# ---- small readings --------------------------------------------------------------------------------------------------------------
def share(x: float | None, known: bool = False) -> Figure | None:
    """A probability as a figure; one that rounding took over the edge is cut back."""
    return None if x is None else Figure(min(1.0, max(0.0, float(x))), known)


def cost(text: str | None) -> tuple[tuple[str, int], ...] | None:
    """A printed cost by symbol, "C" for generic. None where it does not say what is paid: an X, a {C} that generic mana does not pay, no text at all."""
    if text is None or "{X}" in (text := str(text).upper()) or "{C}" in text:
        return None
    out: Counter = Counter()
    for symbol in re.findall(r"\{([^}]+)\}", text):
        out["C" if symbol.isdigit() else symbol] += int(symbol) if symbol.isdigit() else 1
    return tuple(sorted((k, n) for k, n in out.items() if n))


def step(kind: str, name: str = "", target: str = "") -> str:
    """One step as it is carried out; ``names_in`` reads the names out of it again."""
    return f"{kind} {name}".rstrip() + (f" -> {target}" if target else "")


def card_of(target: Any) -> str:
    """The card the model aims an action at; a pile (Intuition, Gifts Ungiven) is none."""
    return "" if target in (None, "pile") else str(target)


def names_in(said: str) -> list[str]:
    head, _, target = said.partition(" -> ")
    return [n for n in (head.partition(" ")[2], target) if n]


def _board(steps: Iterable[str]) -> str:
    """The aim of a set-up: two of them are for the same thing only where they do the same things, in whatever order."""
    return "board " + hashlib.sha1("|".join(sorted(steps)).encode()).hexdigest()[:8]


def kind_of(card: Mapping[str, Any] | None, commander: bool = False) -> str:
    """What a card is for a board, by its text: commander, land, find, mana, cards, body, or other."""
    if commander:
        return "commander"
    card = card or {}
    types, text = set(card.get("types") or ()), " | ".join(str(r) for r in card.get("rules") or ())
    if "Land" in types:
        return "land"
    return "find" if SEARCHES.search(text) else "mana" if MAKES_MANA.search(text) else "cards" if DRAWS.search(text) else "body" if "Creature" in types else "other"


# ---- a win or a set-up that a search found ---------------------------------------------------------------------------------------
def of_route(plan: Any, exposure: float | None = None) -> Tactic:
    """The coordinator's committed plan (``coordinator.WinPlan``), a win or a set-up. A win was proved on open cards: its chance is known, answers left
    out. A set-up has no chance of its own; what its search thinks of the board it leads to is not kept in the plan."""
    route, win = plan.route, plan.rank == "win"
    sure = float(getattr(route, "chance", 1.0))         # below 1 for a line that names a card it has not seen (win_enters)
    steps, uses, spent = [], [], Counter()
    for s in route.steps:
        act = getattr(s, "act", None)
        kind, name = (act.kind, act.name) if act is not None else (s.kind, s.name)
        picks = getattr(act, "picks", ()) or s.picks or ()
        steps.append(step(kind, name, str(picks[0]) if picks and picks[0] else ""))
        uses += [name] if act is None and kind in LEAVES_HAND else []
        uses += [str(s.give)] if getattr(s, "give", "") else []
        paid = None if act is not None or kind in OPEN_ENDED or s.x or kind == "cast" and not s.cost else cost(s.cost)
        spent = None if spent is None or paid is None else spent + Counter(dict(paid))
    own = tuple(n for n in uses if not re.fullmatch(r"[~\w]*\d\w*|[WUBRGC]", n))         # an id, or the colour of a Diamond that takes the hand: no card is named
    return Tactic("win" if win else "set-up", "" if win else _board(steps), tuple(steps), mana=None if spent is None else tuple(sorted(spent.items())),
                  uses=own if len(own) == len(uses) and spent is not None else None, keeps=None, chance=share(sure, sure >= 1) if win else None,
                  exposure=share(exposure), turns=Figure(0, True) if win else None, by="committed win" if win else "committed set-up",
                  replan=("the position is not the one the step was to leave", "an opponent acts"))


def of_search(found: Any, exposure: float | None = None) -> Tactic | None:
    """A win of this turn as the planner's search gives it (``planner.SearchResult``); None where it found none. Its risk is that of our own random
    outcomes, and three in a hundred for an Oracle after the library is gone: only a win without any is known."""
    if not found.won:
        return None
    return Tactic("win", "", tuple(step(a.kind, a.card, card_of(a.target)) for a in found.acts), mana=None, uses=None, keeps=None,
                  chance=share(1.0 - found.risk, not found.risk), exposure=share(exposure), next_win=share(1.0 - found.risk + found.risk * found.fail_next),
                  turns=Figure(0, True), by=f"search {found.won}")


def of_plan(plan: Any, exposure: float | None = None) -> Tactic:
    """The turn plan (``turnplan.TurnPlan``) from its next step on: the model holds the position before and after every step, so what leaves the hand
    and the life paid are known."""
    left, win = plan.steps[plan.idx:], plan.kind == "victory"
    steps = tuple(step(s.act.kind, s.act.card, card_of(s.act.target)) for s in left)
    first, last = (left[0].before, left[-1].after) if left else (None, None)
    risk = float(last.risk) if last is not None else None
    return Tactic("win" if win else "develop", "" if win else _board(steps), steps, mana=None,
                  uses=None if first is None else tuple(sorted((Counter(first.hand) - Counter(last.hand)).elements())), keeps=None,
                  life=None if first is None else max(0, first.life - last.life), chance=None if risk is None or not win else share(1.0 - risk, not risk),
                  exposure=share(exposure), turns=Figure(0, True) if win else None, by="turn plan",
                  replan=("a step was refused or undone", "the position is not the one the step was to leave"))


# ---- waiting ---------------------------------------------------------------------------------------------------------------------
def of_wait(p_next: float) -> Tactic:
    """The same objective a turn later: the planner's chance to win by our next turn if nothing is done now."""
    return Tactic("win", "", (step("pass"),), mana=(), uses=(), keeps=None, life=0, chance=share(p_next), next_win=share(p_next), turns=Figure(1), by="wait")


def of_hold(kept: Iterable[tuple[float, str, str]], p_next: float | None = None) -> Tactic:
    """The pass that keeps mana open. ``kept``: ``Interaction.worth_keeping``, (worth in turns, answer, its mana), the best first."""
    kept = tuple(kept)
    return Tactic("hold", "", (step("pass"),), mana=(), uses=(), keeps=tuple(dict.fromkeys(n for _w, n, _m in kept)), life=0, next_win=share(p_next),
                  worth=Figure(float(kept[0][0])) if kept else None, unit="turns" if kept else "", by="hold", action=(("choice", "no"),))


# ---- one play, by what the parts said of it ---------------------------------------------------------------------------------------
def weighed(recs: Iterable[Any]) -> tuple[float | None, float | None]:
    """(what the play brings, what it costs us), in the clock's turns, where a rule wrote them into its reason; the first that did."""
    for r in recs:
        text = str(r.reason)
        if m := GAIN_COST.search(text):
            return float(m[1]), float(m[2])
        if m := HANDS.search(text):
            return float(m[2]), float(m[1])             # what a new hand brings us, and what it brings the others
        if m := PLAY.search(text):
            return float(m[3]), None
        if m := DANGER.search(text) or ON_STACK.search(text):
            return float(m[1]), None
    return None, None


def of_play(choice: Mapping[str, Any], recs: Iterable[Any], card: Mapping[str, Any] | None, *, part: str = "develop", commander: bool = False,
            value: tuple | None = None, base: float | None = None, kept: Collection[tuple] | None = None, aimed: str = "", ours: bool = False) -> Tactic:
    """A legal choice of a priority prompt that somebody spoke for or against. ``part``: whose it is (controller.part_of); ``value``: the planner's
    (value, chance to win by next turn, wins now, target) and ``base`` its value of doing nothing; ``kept``: the answers worth their mana; ``aimed``: what it is
    aimed at; ``ours``: that is a spell of ours it defends. A held answer and a removal come here too: their gain and price are the rules'."""
    recs = list(recs)
    name, action = str(choice.get("name") or ""), str(choice.get("action") or "play")
    text = " | ".join(str(r) for r in (card or {}).get("rules") or ())
    kind = "land" if action == "land" else kind_of(card, commander)
    target = aimed or card_of(value[3] if value else "")
    wins = bool(value and value[2])
    objective = "win" if wins else ("protect" if ours else "remove") if part == "interact" else KINDS.get(kind, "develop") if part != "win" else "set-up"
    gain, price = weighed(recs)
    unit = "turns" if gain is not None else ""
    if gain is None and value is not None and base is not None and not wins:
        gain, unit = float(value[0]) - float(base), "plan"
    if gain is None and (said := [r.score for r in recs if r.score > 0 and level_of(r) == 6]):
        gain, unit = float(sum(said)), "support"
    plain = action == "land" or action == "cast" and not commander and not OTHER_COST.search(text)
    return Tactic(objective, "" if wins else target if objective in ("remove", "protect", "find") and target else name, (step(action, name, target),),
                  mana=() if action == "land" else cost(choice.get("mana_cost")) if plain else None, uses=(name,) if plain else None,
                  keeps=() if kept is not None and not kept else None, chance=None, turns=Figure(0, True) if wins else None,
                  next_win=share(value[1]) if value else None, worth=None if gain is None else Figure(gain), price=None if price is None else Figure(price), unit=unit,
                  by=part, action=(("choice", str(choice.get("id") if choice.get("id") is not None else choice.get("index"))),))


def rule_of(reason: str) -> tuple[str, str | None]:
    """(the rule that wrote this reason, the question it settles), or ("other", None)."""
    return next(((rule, question) for pattern, rule, question in RULES if pattern.search(str(reason))), ("other", None))


__all__ = ["RULES", "cost", "kind_of", "names_in", "of_hold", "of_plan", "of_play", "of_route", "of_search", "of_wait", "rule_of", "share", "step", "weighed"]
