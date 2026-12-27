"""The committed win by entering creatures (win_enters): from the seat's view to the next action, and the prompts it raises.

``step`` stands before the coordinator's engine wins for a deck that holds the shape. It plans from the position in front of the
seat at every priority, whoever's turn it is, and never relies on a script: after a countered trigger or a drawn piece the same
question is asked afresh. A "may pay" trigger's mana is floated from the lands the plan chose while the trigger waits, so the
payment is ours and not the bridge's; then the trigger is let through.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from ..generalist.core import choice_key
from . import resources as R
from . import pace, tax_ways, trigger_order
from . import win_deckout
from . import win_enters as E
from . import win_exec as X
from . import win_loops, win_order
from . import win_search as W

SEEN = "csi_enters"             # {'turn', 'flash', 'top', 'grave', 'blind', 'asked'}


def _mem(ctx: Any) -> dict:
    m = ctx.memory.__dict__.setdefault(SEEN, {"turn": None, "flash": False, "waits": False, "top": None, "grave": frozenset(), "blind": False, "no": None,
                                                  "hand": frozenset(), "gone": frozenset()})
    if m["turn"] != ctx.view.turn:
        m.update(turn=ctx.view.turn, flash=False, waits=False)
    return m


def _ours(ctx: Any, it: dict) -> bool:
    return (it.get("controller") or it.get("owner")) in (None, ctx.view.me.name)


def note(ctx: Any) -> None:
    """What the view does not say: which creature card reached our graveyard last, which cards left our hand last, and that a spell gave
    our spells flash."""
    m, v, cat = _mem(ctx), ctx.view, ctx.catalogue
    now = frozenset(str(c.get("name")) for c in v.me.graveyard if isinstance(c, dict))
    new = [n for n in now - m["grave"] if "Creature" in ((cat.get(n) or {}).get("types") or [])]
    if new:
        m["top"] = new[0] if len(new) == 1 else None
    elif m["top"] not in now:
        m["top"] = None
    held = any(_ours(ctx, it) and not it.get("ability_text") and E.role(cat.get(str(it.get("name")))).flash for it in v.stack or [])
    if m["waits"] and not held and any(E.role(cat.get(n)).flash for n in now - m["grave"] or now):
        m["flash"] = True
    m["waits"], m["grave"] = held, now
    hand = frozenset(h.name for h in v.hand)
    if hand != m["hand"]:
        m["hand"], m["gone"] = hand, m["hand"] - hand


def _targets(it: dict) -> list[str]:
    out = []
    for t in it.get("targets") or []:
        n = str(t.get("name") if isinstance(t, dict) else t)
        out.append(re.sub(r"\s*\((?:yours|[^()]*'s)\)$", "", n))
    return out


def our_stack(ctx: Any, pos: W.Pos) -> tuple:
    """The stack as the search names it, bottom first. What is not ours, or has no part here, is ('other', name): it resolves."""
    out: list = []
    buried = {str(c.get("name")) for c in ctx.view.me.graveyard if isinstance(c, dict)}
    grave = buried | {str(c.get("name")) for c in getattr(ctx.view, "my_exile", None) or []}
    gone = _mem(ctx)["gone"]
    used: set = set()
    for it in ctx.view.stack or []:
        if not _ours(ctx, it):
            out.append(("other", ""))
            continue
        text = str(it.get("ability_text") or "")
        name = str(it.get("name") or "")
        if text:
            src = str(it.get("source_card") or name)
            r = E.role(ctx.catalogue.get(src))
            low = text.lower()
            if "whenever you discard a creature card" in low:
                m = re.search(r"discarded card: ([^<\n]+)", text, re.I)
                # where the trigger does not name the card: one that just left our hand, and none that a Consultation of ours has exiled
                cards = [m[1].strip()] if m else sorted((n for n in grave - used if E.role(ctx.catalogue.get(n)).enters),
                                                        key=lambda n: (n not in gone, n not in buried, ["reveal", "check", "empty"].index(E.role(ctx.catalogue.get(n)).enters), n))
                if cards:
                    used.add(cards[0])
                    out.append(("token", cards[0]))
                    continue
            if r.kind in ("wish", "walker", "transmute") and "search your library" in low:       # our own search waits: what it is for
                out.append(("spell", src, (ctx.memory.__dict__.get("csi_enters_pick") or {}).get(src, "")))
                continue
            if r.regain and E.REGAIN in low:
                out.append(("regain", src, next(iter(_targets(it)), "") or (ctx.memory.__dict__.get("csi_enters_pick") or {}).get(src, "")))
                continue
            out.append((r.enters,) if r.enters and ("enters" in low or "exile all cards" in low) else ("other", ""))
            continue
        r = E.role(ctx.catalogue.get(name))
        if r.kind in ("exiler", "raise", "raise_top", "bury", "tutor", "top", "draw", "copy"):
            t = next(iter(_targets(it)), "") if r.kind != "copy" else ""
            plan = ctx.memory.__dict__.get("csi_enters_pick") or {}
            if any(s[:2] == ("spell", name) for s in out):      # a copy of the spell under it: it looks for the copier's card
                plan = {name: next((plan[n] for n in plan if E.role(ctx.catalogue.get(n)).kind == "copy"), "")}
            out.append(("spell", name, t or plan.get(name, "")))
        elif r.enters:
            out.append(("cast", name))
        else:
            out.append(("other", name))
    return tuple(out)


def position(player: Any, ctx: Any) -> E.Table:
    from .specialist import _commander_cost
    p = W.position(ctx, player.deck_cards, player.commander_names, commander_cost=_commander_cost, goldfish=player.goldfish)
    t = E.from_pos(p)
    v, m = ctx.view, _mem(ctx)
    t.main = bool(v.my_turn and v.is_main_phase)            # the stack is the search's own
    t.casts_now = p.casts_now or 0
    t.stack = our_stack(ctx, p)
    t.flash_now, t.top_creature = m["flash"], m["top"]
    t.theirs = frozenset(str(c.get("name")) for o in v.opponents if o.alive for c in o.graveyard if isinstance(c, dict))
    # a card we may play from exile (Praetor's Grasp) counts with the hand until it is seen anywhere else
    kept = ctx.memory.__dict__.get("csi_enters_away") or set()
    seen = {q.name for q in v.me.battlefield} | set(p.gy) | {str(i.get("name")) for i in v.stack or [] if not i.get("ability_text")}
    kept -= seen
    t.away = frozenset(kept - set(p.hand))
    t.hand = tuple(p.hand) + tuple(sorted(t.away))
    t.known_top = tuple(n for n in getattr(player, "csi_top", None) or () if n in p.lib)
    return t


def find(pos: E.Table, blind: bool, banned: Any = ()) -> W.Route | None:
    """A line; where the engine does not name our triggers, one that needs no order of them if there is any."""
    if blind:
        pos.ordered = False
        got = E.solve(pos, banned)
        if got is not None:
            return got
        pos.ordered = True
    return E.solve(pos, banned)


# ---- one action ------------------------------------------------------------------------------------------------------

def _next_tap(pos: E.Table, step: W.Step) -> W.Step | None:
    """The source to float for a trigger's payment, or None when the pool holds it."""
    pay = step.pay
    if pay is None or not pay.taps:
        return None
    s, colour = min(pay.taps, key=lambda t: (t[0].sac, len(t[0].colours), t[0].key))
    return win_deckout._tap(pos, s, colour or sorted(s.colours, key="UBWCRG".find)[0])


def _words(step: W.Step | None) -> str | None:
    """The floated mana a trigger's payment takes, by colour. The bridge keeps the plan of the last mana ability until the payment
    asks; without one it taps two more lands and leaves the floated mana (bench h3: Oracle's {U}{U} went that way)."""
    pay = step.pay if step is not None else None
    if pay is None:
        return None
    out = list(pay.words)
    for s, colour in pay.taps:
        out += [R.POOL_WORDS[colour or sorted(s.colours, key="UBWCRG".find)[0]]] * s.amount
    return ",".join(out[:R.parse(step.cost).total]) or None


def _with_plan(action: dict, words: str | None) -> dict:
    return dict({k: v for k, v in action.items() if k != "auto_tap"}, mana_plan=words) if words else action


def act(ctx: Any, pos: E.Table, route: W.Route) -> tuple[X.Act | None, str]:
    step = route.steps[0]
    label = step.label()
    if step.kind == "resolve":
        tap = _next_tap(pos, step) if step.text == "token" else None
        if tap is not None:
            return X.Act(_with_plan(win_loops.action(ctx, tap.act), _words(step)), f"{tap.label()} for {step.name}'s token", tap), ""
        return X.Act({"choice": "no"}, f"let {step.text if step.text != 'token' else 'the token trigger for ' + step.name} resolve", step), ""
    if step.kind == "diamond":
        token = next((s for s in route.steps[1:2] if s.kind == "resolve" and s.text == "token"), None)
        return X.Act(_with_plan({"choice": win_loops.MANA_TAP + str(step.pid), "auto_tap": True}, _words(token)), f"{step.name}: the hand goes, three {step.give}", step, [step.give]), ""
    if step.kind in ("land", "crack", "cast", "transmute", "activate"):
        if step.kind == "land":
            c = X._choice(ctx, name=step.name, actions=("land",))
        elif step.kind in ("crack", "activate"):
            c = X._choice(ctx, pid=step.pid)
        else:
            c = X._choice(ctx, name=step.name, actions=("cast", "commander")) if step.kind == "cast" else None
            c = c or X._choice(ctx, name=step.name)
        if c is None:
            tap = X.float_next(pos, step) if step.pay is not None else None
            return (X.Act(win_loops.action(ctx, tap.act), f"{tap.label()} (for {label})", tap), "") if tap is not None else (
                None, f"{label}: the engine does not offer it")
        plan = R.plan_of(step.pay) if step.pay is not None else None
        a = X._send(c, plan)
        if step.kind in ("transmute", "activate"):
            a["text"] = step.text
        return X.Act(a, label, step, list(step.pay.colours) if step.pay is not None else [], step.text or "cast"), ""
    return None, f"{label}: no action"


def _pick(ctx: Any, names: Any) -> dict | None:
    return X._by_name(ctx, names)


def _named_card(ctx: Any, top: dict) -> str:
    """The card a spell of ours that exiles our library was cast for; "" when all of the library is to go."""
    return str((ctx.memory.__dict__.get("csi_enters_pick") or {}).get(str(top.get("source_card") or top.get("name") or ""), ""))


def _shield_of(ctx: Any, route: W.Route) -> str:
    """The spell of this route that keeps opponents from answering it."""
    return next((s.name for s in route.steps if s.kind == "cast" and E.role(ctx.catalogue.get(s.name)).shield), "")


def _waits(player: Any, ctx: Any, pos: E.Table, route: W.Route) -> bool:
    """A line whose first search may end us (a card named for Demonic Consultation) is held for the next turn where that is worth more."""
    from . import hashaton_dev, turbo
    if getattr(route, "named", 1.0) >= 1 or pos.stack or pace.daring(ctx, route.chance):
        return False
    later = max((getattr(r, "chance", 1.0) for r in [E.solve(hashaton_dev.next_turn(pos))] if r is not None), default=0.0)
    end, _power, answers = (0.0, 0.0, 1.0) if player.goldfish else turbo.Table(ctx).read()
    return not E.better_now(route.chance, later, end, answers)


def answer(player: Any, ctx: Any, last: X.Act | None, route: W.Route | None) -> tuple[dict, str] | None:
    """A prompt while one of our lines is under way, by its text: ours alone, else None."""
    low = re.sub(r"<[^>]+>", " ", ctx.req.message or "").lower()
    cat, kind = ctx.catalogue, ctx.kind
    order = trigger_order.answer(ctx)
    if order is not None:
        return order
    if trigger_order.asks(ctx):
        if trigger_order.unknown(ctx):
            _mem(ctx)["blind"] = True
        return ({"choice": choice_key(ctx.choices[0])}, trigger_order.unknown(ctx) or "trigger order: no reason known") if ctx.choices else None
    step = last.step if last is not None else None
    top = (ctx.view.stack or [None])[-1]
    top = top if isinstance(top, dict) and _ours(ctx, top) else {}
    src = E.role(cat.get(str(top.get("source_card") or top.get("name") or "")))
    if kind == "ask":
        if src.kind == "tokens" and low.startswith(("pay ", "discarded card")) or "create a tapped token" in low:
            if route is not None:
                yes = step is None or step.kind != "resolve" or step.text != "decline"
                return {"choice": "yes" if yes else "no"}, "the token" if yes else "no use for that token"
            return None
        if src.kind == "exiler" and "into your hand" in low:
            named = _named_card(ctx, top)
            if named:
                yes = low.startswith("put " + named.lower() + " into your hand")
                return {"choice": "yes" if yes else "no"}, f"{named}, the card it was cast for" if yes else f"on to {named}"
            return {"choice": "no"}, "the whole library goes"
        if (n := tax_ways.asked(ctx)) is not None:
            yes, why = tax_ways.answer(ctx, n)
            return {"choice": "yes" if yes else "no"}, f"tax {{{n}}} {'paid' if yes else 'declined'}: {why}"
        if step is None:
            return None
        if "2 life" in low:
            return {"choice": "yes"}, "untapped for the line"
        if re.search(r"imprint|exile a nonartifact|discard a? ?land", low):
            return {"choice": "yes" if step.picks else "no"}, "the step's own choice"
        if "search" in low:
            return {"choice": "yes"}, "the step's own choice"
        return None
    if not ctx.choices:
        return None
    if low.startswith("choose a card name"):
        if src.kind != "exiler":
            return None
        named = _named_card(ctx, top)
        if named:
            c = _pick(ctx, [named])
            return {"choice": choice_key(c)} if c is not None else {"text": named}, f"{named}: the piece the line lacks"
        gone = [p.name for p in ctx.view.me.battlefield] + [str(c.get("name")) for c in ctx.view.me.graveyard if isinstance(c, dict)] + list(player.commander_names or [])
        c = _pick(ctx, [n for n in gone if n in set(player.deck_cards) | set(player.commander_names or [])])
        return ({"choice": choice_key(c)}, "a card that is not in the library: all of it goes") if c is not None else None
    both = two_players(ctx)
    if both is not None:
        return both
    if src.kind == "pile" and kind == "target":
        got = pile_pick(ctx, low)
        if got is not None:
            return got
    if src.enters == "reveal" and ("gain control" in low or "opponent" in low):
        return opponent(ctx, low, cat)
    if step is None:
        return None
    if re.search(r"mana color|color of mana|which mana to produce|choose a? ?color|select a? ?color", low):
        want = last.colours.pop(0) if last.colours else getattr(step.act, "colour", "") or "U"
        c = next((c for c in ctx.choices if X.COLOUR[want] in X._text(c) or "{" + want.lower() + "}" in X._text(c)), None)
        return ({"choice": choice_key(c)}, f"colour {X.COLOUR[want]}") if c is not None else None
    if step.act is not None:
        return win_loops.answer(ctx, step.act, position(player, ctx))
    if kind == "choose_ability" or low.startswith("choose spell or ability"):
        want = X._norm(last.ability)
        c = next((c for c in ctx.choices if want and want[:40] in X._norm(X._text(c))), None)
        return ({"choice": choice_key(c)}, f"ability: {want[:40]}") if c is not None else None
    if "discard" in low and getattr(src, "drop", 0):
        cards = [n for s in (route.steps if route else []) if s.kind == "resolve" and s.name == str(top.get("name")) for n in s.picks]
        c = _pick(ctx, cards) or min(ctx.choices, key=lambda c: junk(cat, str(c.get("name"))))
        return {"choice": choice_key(c)}, f"discards {c.get('name')}"
    if getattr(src, "back", 0) and all(str(c.get("name")) in {h.name for h in ctx.view.hand} for c in ctx.choices):
        # Brainstorm: a drawn Leveler or Oracle goes back into the library for Dack, else what is missed least
        c = min(ctx.choices, key=lambda c: (E.role(cat.get(str(c.get("name")))).enters not in ("empty", "check"), junk(cat, str(c.get("name")))))
        return {"choice": choice_key(c)}, f"puts {c.get('name')} back"
    if step.kind == "cast" and E.role(cat.get(step.name)).aim == "ability":
        return {"choice": choice_key(ctx.choices[-1])}, f"{step.name} at what waits on the stack: the win is above it"
    if step.kind == "cast" and E.role(cat.get(step.name)).kind == "copy" and "target" in low:
        c = _pick(ctx, _targets(top) + [str(top.get("name"))]) or ctx.choices[-1]
        return {"choice": choice_key(c)}, f"{step.name} copies {c.get('name')}"
    c = next((c for c in ctx.choices if step.clear and str(c.get("id")) == step.clear), None) or _pick(ctx, step.picks)
    if c is not None:
        on_top(player, src, str(c.get("name")))
        return {"choice": choice_key(c)}, f"{step.kind} {step.name} takes {c.get('name')}"
    return None


def on_top(player: Any, src: Any, name: str) -> None:
    """What a search of ours that takes ``name`` leaves on top of the library, for every search this module reads from its text."""
    if src.kind in ("top", "tutor", "bury", "transmute", "wish", "walker"):
        player.csi_top = [name] if src.kind == "top" else []


def two_players(ctx: Any) -> tuple[dict, str] | None:
    """Scheming Symmetry's targets: ourselves, then the opponent least able to win with a card more (gift.py)."""
    top = (ctx.view.stack or [None])[-1]
    if ctx.kind != "target" or not isinstance(top, dict) or not E.role(ctx.catalogue.get(str(top.get("name") or ""))).shared:
        return None
    names = {str(c.get("name")): c for c in ctx.choices or [] if c.get("target_type") == "player" or c.get("name") in {o.name for o in ctx.view.opponents}}
    me = ctx.view.me.name
    if not names:
        return None
    done = re.search(r"selected ([1-9])", (ctx.req.message or "").lower())
    if me in names and not done and not names[me].get("selected"):
        return {"choice": choice_key(names[me])}, "a card for us"
    from . import gift
    who = gift.furthest(ctx, names)
    return ({"choice": choice_key(names[who[0]])}, who[1]) if who is not None else None


def pile_pick(ctx: Any, low: str) -> tuple[dict, str] | None:
    """Intuition's prompts, from the pile that was planned: who chooses, then the three cards one after another."""
    trio = ctx.memory.__dict__.get("csi_enters_pile") or ()
    if "opponent" in low or "player" in low:
        return {"choice": choice_key(ctx.choices[0])}, "whichever of the three they give will do"
    m = re.search(r"selected (\d+) of", low)
    c = _pick(ctx, trio[int(m[1]):] if m else trio)
    return ({"choice": choice_key(c)}, f"pile {', '.join(trio)}: {c.get('name')}") if c is not None else None


def no_token(ctx: Any) -> tuple[dict, str] | None:
    """The token maker's question with no win under way: a copy that empties our library, or that hands our pieces out, is no body."""
    low = re.sub(r"<[^>]+>", " ", ctx.req.message or "").lower()
    if ctx.kind != "ask" or "create a tapped token" not in low and not low.startswith("pay "):
        return None
    said = re.search(r"\(discarded card: ([^<)]+)\)", ctx.req.message or "", re.I)      # the question names it: no guess from our graveyard
    name = said[1].strip() if said else next((s[1] for s in reversed(our_stack(ctx, None)) if s[0] == "token"), "")
    e = E.role(ctx.catalogue.get(name)).enters
    return ({"choice": "no"}, f"no token of {name}: it would only cost us the library") if e in ("empty", "reveal") else None


def to_hand_size(player: Any, ctx: Any) -> tuple[dict, W.Route, tuple] | None:
    """The next card to discard at our cleanup when the token triggers win from there: (choice, line, the cards when newly chosen).
    Several cards are chosen one prompt at a time: the set is chosen once."""
    mem, turn = ctx.memory.__dict__, ctx.view.turn
    open_ = {str(c.get("name")): c for c in ctx.choices or [] if not c.get("selected")}
    done = re.search(r"selected (\d+) of", (ctx.req.message or "").lower())
    at, new = mem.get("csi_to_hand_size"), ()
    if at is None or at[0] != turn or not done or done[1] == "0":
        got = E.to_hand_size(position(player, ctx), lambda n: junk(ctx.catalogue, n))
        if got is None:
            return None
        at = mem["csi_to_hand_size"] = (turn, *got)
        new = got[1]
    c = next((open_[n] for n in at[2][int(done[1]) if done else 0:] if n in open_), None)
    return (c, at[1], new) if c is not None else None


def junk(cat: Any, name: str) -> tuple:
    """How much a card is missed when it is discarded: what the line needs last."""
    c = cat.get(name) or {}
    r = E.role(c)
    return (bool(r.enters), bool(r.kind), bool(r.mana), "Land" not in (c.get("types") or []), -int(c.get("mana_value") or 0), name)


def opponent(ctx: Any, low: str, cat: Any) -> tuple[dict, str]:
    """Who gets the creature. One that keeps its controller's opponents from casting (Grand Abolisher) goes to the player whose
    turn it is, so the others cannot answer; that player gets nothing else when there is a choice."""
    active = str(ctx.req.active_player or "")
    silencer = any("your opponents can't cast spells" in str(r).lower() for n in _named(low, cat) for r in (cat.get(n) or {}).get("rules") or [])
    order = sorted(ctx.choices, key=lambda c: ((str(c.get("name")) == active) is not silencer, str(c.get("name"))))
    return {"choice": choice_key(order[0])}, f"{order[0].get('name')} gets it"


def _named(low: str, cat: Any) -> list[str]:
    m = re.search(r"gain control of ([^(\[]+)", low)
    return [m[1].strip(" .[")] if m else []


# ---- the coordinator's call --------------------------------------------------------------------------------------------

def face_up(ctx: Any) -> None:
    """A card we may play from exile face down (Praetor's Grasp) is offered as "Face Down" with "Cast <name>": here it goes by its
    name, as a cast. The request itself stays as the engine sent it."""
    def named(c: dict) -> dict:
        text = next((str(t) for t in c.get("playable_abilities") or [] if str(t).startswith("Cast ")), "")
        return {**c, "name": text[5:], "action": "cast"} if c.get("name") == "Face Down" and text else c
    if any(c.get("name") == "Face Down" for c in ctx.choices or []):
        ctx.req = replace(ctx.req, legal=replace(ctx.req.legal, choices=[named(c) for c in ctx.choices]))


def step(player: Any, ctx: Any, kind: str) -> tuple[dict | None, str, dict | None]:
    """(action, why, record), the coordinator's contract: None leaves the decision to the rest."""
    from . import coordinator as C
    mem, view = ctx.memory.__dict__, ctx.view
    ctx.csi_player = player                     # the deck's development module asks the same search (hashaton_dev)
    note(ctx)
    if kind == "priority":
        face_up(ctx)
    elif kind == "ask" and (ctx.req.message or "").startswith("Look at "):
        return {"choice": "no"}, "we know the card: it is played, not looked at", None
    plan = mem.get(C.WIN)
    event = ""
    if plan is not None and (plan.turn != view.turn or getattr(plan, "whose", None) is not None and plan.whose != view.active_player):
        event = C._end_win(ctx, plan, "the turn ended without the win")
        plan = None

    def record() -> dict:
        return {"route": plan.first[:14], "steps": len(plan.route.steps), "now": plan.route.labels()[:6], "x": 0, "why": plan.route.why,
                "nodes": plan.route.nodes, "replans": plan.replans, "decisions": plan.decisions, "stale": plan.stale}

    if kind == "target" and not view.stack and view.my_turn and view.step == "CLEANUP" and "discard" in (ctx.req.message or "").lower() \
            and mem.get("csi_win_off") != view.turn:
        got = to_hand_size(player, ctx)
        if got is not None:
            c, route, cards = got
            if plan is None or cards:
                plan = mem[C.WIN] = C.WinPlan(view.turn, route, view.active_player)
                st = mem.setdefault("csi_win_stats", {"committed": 0, "decisions": 0, "replans": 0, "ended": {}})
                st["committed"] += 1
                event = f"committed: (discarding {', '.join(cards)} to hand size) " + "; ".join(route.labels()[:14])
            return {"choice": choice_key(c)}, f"committed win: discards {c.get('name')} to hand size; {event}".rstrip("; "), record()
    if kind != "priority":
        if kind in ("attackers", "attack_target", "blockers", "mulligan"):
            return None, event, None
        got = answer(player, ctx, plan.act if plan is not None else None, plan.route if plan is not None else None) \
            if plan is not None or trigger_order.asks(ctx) else no_token(ctx)
        if got is None:
            if plan is not None:
                C._bump(mem.setdefault("csi_win_prompts", {}), f"{kind}: {C._reason(ctx.req.message)[:80]}")
            return None, event, None
        return got[0], f"{'committed win' if plan is not None else 'triggers'}: {got[1]}", record() if plan is not None else None
    if mem.get("csi_win_off") == view.turn or plan is None and (tax_ways.waits(ctx) or pace.waits(ctx)):
        return None, event, None
    pool = C._floating(ctx)
    sig = C._position_key(view, pool) + (view.step, tuple((str(i.get("id")), str(i.get("name")), str(i.get("ability_text"))[:40]) for i in view.stack or []),
                                         view.land_drops_used)
    if plan is None and _mem(ctx)["no"] == (view.turn, sig):
        return None, event, None
    top_theirs = bool(view.stack) and not _ours(ctx, view.stack[-1]) and not C._passive(view.stack[-1])
    if top_theirs and not player.goldfish:
        return None, event, None                # an opponent acts: answers are weighed as ever, and the line is planned again after
    if C.silence_first(player, ctx):
        return {"choice": "no"}, "our Silence resolves first", record() if plan is not None else None
    sent = plan.act.step if plan is not None and plan.act is not None else None
    if sent is not None and sent.clear and view.stack and str(view.stack[-1].get("source_card") or view.stack[-1].get("name")) == sent.name:
        return {"choice": "no"}, f"committed win: {sent.name} takes {sent.picks[0]} away first", record()      # the line stands on the board after it
    pos = position(player, ctx)
    banned = plan.banned if plan is not None else set()
    if plan is not None and plan.act is not None and plan.act_sig == sig and plan.act.action.get("choice") != "no":
        key = plan.act.step.key if plan.act.step is not None else (plan.act.why,)
        plan.refused[key] = plan.refused.get(key, 0) + 1
        if plan.refused[key] >= C.REFUSED:
            plan.banned.add(key)
            plan.log.append(f"refused: {key}")
    pile = pos.stack and pos.stack[-1][0] == "other" and E.role(ctx.catalogue.get(pos.stack[-1][-1])).kind == "pile" and plan is not None
    route = W.Route([W.Step("resolve", pos.stack[-1][-1], text="pile")], why="whichever card they give") if pile else find(pos, _mem(ctx)["blind"], banned)
    if route is not None and plan is None and _waits(player, ctx, pos, route):
        route = None
    if route is None:
        _mem(ctx)["no"] = (view.turn, sig)
        return None, (C._end_win(ctx, plan, f"no line is left after {plan.act.why if plan.act else 'the start'}") if plan is not None else event), None
    if not player.goldfish:
        shield = pos.stack and pos.stack[-1][0] == "other" and E.role(ctx.catalogue.get(pos.stack[-1][-1])).shield
        if shield in ("quiet", "one"):                   # it resolves before the win starts
            route = W.Route([W.Step("resolve", pos.stack[-1][-1], text="other")] + [s for s in route.steps if s.text != "other"], why=route.why)
        else:
            route = E.shielded(pos, route, banned, mem.get("csi_win_shield") == view.turn) or C.shield_paid(
                player, ctx, pos, win_order.commander_first(pos, route, player.commander_names, banned), lambda q: E._mana_moves(q, set(), q.main, set("WUBRG")), lambda q: E.solve(q, banned))
    if plan is None:
        if pace.of(ctx) and pace.holds(ctx, pace.names_of(route), chance=getattr(route, "chance", 1.0), covered=_shield_of(ctx, route),
                                       beside=pace.beside_route(ctx, pos, lambda p: E.solve(p, banned))):
            return None, pace.WAITS, None
        if not tax_ways.starts(player, ctx, route, lambda n: ctx.catalogue.get(n) or {}):
            return None, tax_ways.WAITS, None
        plan = mem[C.WIN] = C.WinPlan(view.turn, route, view.active_player)
        st = mem.setdefault("csi_win_stats", {"committed": 0, "decisions": 0, "replans": 0, "ended": {}})
        st["committed"] += 1
        event = "committed: " + (f"({route.why}) " if route.why else "") + "; ".join(route.labels()[:14])
    else:
        plan.route = route
        plan.replans += 1
    plan.stale = plan.stale + 1 if sig in plan.seen else 0
    plan.seen.add(sig)
    if plan.stale > C.PROGRESS_STALL:
        mem["csi_win_off"] = view.turn
        return None, C._end_win(ctx, plan, "no progress"), None
    plan.decisions += 1
    mem["csi_win_stats"]["decisions"] += 1
    got, why = act(ctx, pos, plan.route)
    for _ in range(3):
        if got is not None:
            break
        plan.banned.add(plan.route.steps[0].key)
        plan.log.append(why)
        route = find(pos, _mem(ctx)["blind"], plan.banned)
        if route is None:
            break
        plan.route = route
        got, why = act(ctx, pos, route)
    if got is None or got.action is None:
        return None, C._end_win(ctx, plan, why or "no line is left"), None
    plan.act, plan.act_sig = got, sig
    if got.step is not None and got.step.kind == "cast" and E.role(ctx.catalogue.get(got.step.name)).shield in ("quiet", "one"):
        mem["csi_win_shield"] = view.turn       # one is enough
    if got.step is not None and got.step.kind in ("cast", "activate", "transmute") and got.step.picks:
        mem.setdefault("csi_enters_pick", {})[got.step.name] = got.step.picks[0]
        if len(got.step.picks) == 3:
            mem["csi_enters_pile"] = got.step.picks
    elif got.step is not None and got.step.kind == "cast":
        mem.setdefault("csi_enters_pick", {}).pop(got.step.name, None)      # this time for no card
    return got.action, (f"{event}; " if event else "") + f"committed win: {got.why}", record()


def wants(player: Any, req: Any) -> bool:
    """Priority with nothing listed is ours: a mana ability is the next step (the Diamond), or a trigger of ours waits for its mana."""
    from . import coordinator as C
    if player.memory.__dict__.get(C.WIN) is not None:
        return True
    obs = req.observation or {}
    if any((it.get("controller") or it.get("owner")) == req.player_name for it in obs.get("stack") or [] if isinstance(it, dict)):
        return True
    me = next((p for p in obs.get("board") or [] if p.get("is_you")), None) or {}
    return any(E.role(player.catalogue.get(str(c.get("name")))).kind == "diamond" for c in me.get("battlefield") or [])


__all__ = ["act", "answer", "find", "note", "our_stack", "position", "step", "wants"]
