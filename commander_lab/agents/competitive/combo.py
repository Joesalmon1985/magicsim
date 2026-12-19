"""Shared combination machinery for every CCA-001 pilot (reused across the four cEDH decks).

* **Intents.** A loop step is often several engine prompts: select a permanent, pick which of its abilities,
  choose the ability's target, then answer its triggers ("Untap that permanent?"). The specialist that chose the
  step attaches a ``combo_intent`` feature to its recommendation; when that recommendation wins, the player stores the
  intent and :class:`IntentSpecialist` answers the follow-up prompts the way the step needs them. An intent lives
  for one turn and a few decisions.
* **Loop guard.** Every loop is bounded: a per-turn action cap and a no-progress check (the loop's own progress
  measure, such as floating mana or opposing life, must move within a few cycles), so a loop never stalls a game.
* **Finisher.** :func:`finisher_target` gives the number of repetitions a "1 damage to each opponent" outlet needs
  (the highest opposing life total), so a loop stops once it has enough to win.
* **Board helpers.** Colours among our permanents, whether a permanent can tap now (summoning sickness and haste
  enablers), floating mana by colour.

Everything here reads seat-visible information only.
"""

from __future__ import annotations

import re
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from ..generalist.specialists import Specialist

INTENT = "cedh_intent"
GUARD = "cedh_loop_guard"

# Permanents that let our creatures use {T} abilities the turn they arrive (all in the pinned Sisay list)
HASTE_FOR_ABILITIES = {"Samut, Hazoret's Champion", "Shang-Chi, Master of Kung Fu", "Tyvar, Jubilant Brawler"}


# ---- intents --------------------------------------------------------------------------------------------------------

def intent(card: str, ability: str = "", targets: tuple[str, ...] | list[str] = (), answers: dict[str, str] | None = None,
           decisions: int = 14) -> dict[str, Any]:
    """The follow-up answers a step needs. ``ability``: a lowercase fragment of the ability text to pick when the
    engine asks which ability of ``card``; ``targets``: target names in the order the prompts come (the
    activation's own target first, then trigger targets); ``answers``: message fragment -> "yes"/"no"."""
    return {"card": card, "ability": ability.lower(), "targets": list(targets),
            "answers": {k.lower(): v for k, v in (answers or {}).items()}, "left": decisions}


def store_intent(ctx: Context, it: dict[str, Any]) -> None:
    ctx.memory.__dict__[INTENT] = dict(it, turn=ctx.view.turn, targets=list(it["targets"]))


def current_intent(ctx: Context) -> dict[str, Any] | None:
    it = ctx.memory.__dict__.get(INTENT)
    if not it:
        return None
    if it.get("turn") != ctx.view.turn or it.get("left", 0) <= 0:
        ctx.memory.__dict__.pop(INTENT, None)
        return None
    return it


class IntentSpecialist(Specialist):
    """Answers the prompts that follow a loop step the way the step was planned (see the module docstring)."""

    id = "intent"
    kinds = ("choose_ability", "target", "ask", "priority")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        it = current_intent(ctx)
        if it is None:
            return []
        it["left"] -= 1
        msg = (ctx.req.message or "").lower()
        if ctx.kind == "choose_ability" and it["ability"] and it["card"].lower() in msg:
            out = []
            for c in ctx.choices:
                d = str(c.get("description") or c.get("text") or "").lower()
                if it["ability"] in d:
                    out.append(self.rec({"choice": choice_key(c)}, 90.0, f"planned step: {it['card']} '{it['ability']}'"))
                    break
            return out
        if ctx.kind == "target" and it["targets"]:
            want = it["targets"][0]
            c = next((c for c in ctx.choices if str(c.get("name") or "") == want), None)
            if c is not None:
                it["targets"].pop(0)
                return [self.rec({"choice": choice_key(c)}, 90.0, f"planned step: target {want}")]
            return []
        if ctx.kind == "ask":
            for frag, ans in it["answers"].items():
                if frag in msg:
                    return [self.rec({"choice": ans}, 90.0, f"planned step: '{frag}' -> {ans}")]
        return []


# ---- loop guard -----------------------------------------------------------------------------------------------------

def loop_guard(ctx: Context, line: str, progress: float, *, cap: int, patience: int) -> tuple[bool, dict[str, Any]]:
    """Count one loop action for ``line`` this turn; False once the cap is reached or ``progress`` (any number
    that grows while the loop is productive: floating mana, damage dealt, cards drawn) has not grown for
    ``patience`` actions."""
    g = ctx.memory.__dict__.setdefault(GUARD, {})
    rec = g.get(line)
    if rec is None or rec["turn"] != ctx.view.turn:
        rec = g[line] = {"turn": ctx.view.turn, "actions": 0, "best": progress, "since": 0, "stopped": ""}
    if rec["stopped"]:
        return False, rec
    if progress > rec["best"]:
        rec["best"], rec["since"] = progress, 0
    else:
        rec["since"] += 1
    if rec["actions"] >= cap:
        rec["stopped"] = f"action cap {cap}"
    elif rec["since"] > patience:
        rec["stopped"] = f"no progress in {patience} actions"
    if rec["stopped"]:
        return False, rec
    rec["actions"] += 1
    return True, rec


# ---- board helpers --------------------------------------------------------------------------------------------------

def opposing_life(ctx: Context) -> list[int]:
    return [int(o.life) for o in ctx.view.opponents if o.alive and int(o.life) > 0]


def finisher_target(ctx: Context) -> int:
    """Repetitions a 'deal 1 damage to each opponent' outlet needs to win: the highest opposing life total."""
    return max(opposing_life(ctx), default=0)


def pool(ctx: Context) -> dict[str, int]:
    """Our floating mana by symbol (W U B R G C), from our own board entry."""
    for pl in (ctx.req.observation or {}).get("board") or []:
        if isinstance(pl, dict) and pl.get("name") == ctx.view.me.name:
            return {k: int(v) for k, v in (pl.get("mana_pool") or {}).items() if isinstance(v, (int, float)) and v}
    return {}


def colours_among_permanents(ctx: Context) -> set[str]:
    """Colours among the nonland permanents we control (the catalogue's colour identity stands in for a
    permanent's colour; for the cards these pilots use the two agree)."""
    out: set[str] = set()
    for p in ctx.view.me.battlefield:
        if p.is_land or p.is_token:
            continue
        e = ctx.catalogue.get(p.name) or {}
        out |= set(e.get("color_identity") or [])
    return out & set("WUBRG")


def can_tap(ctx: Context, perm) -> bool:
    if perm is None or perm.tapped:
        return False
    if perm.is_land or not perm.is_creature or not perm.summoning_sick:
        return True
    if perm.has("haste"):
        return True
    return any(p.name in HASTE_FOR_ABILITIES for p in ctx.view.me.battlefield)


def perm_named(ctx: Context, name: str):
    return next((p for p in ctx.view.me.battlefield if p.name == name), None)


def activate_choice(ctx: Context, name: str) -> dict[str, Any] | None:
    return next((c for c in ctx.choices if str(c.get("name") or "") == name and c.get("action") == "activate"), None)


# ---- card priority: what never to discard or bottom -----------------------------------------------------------------

# cards whose cost or trigger takes a card from our hand (pitch, evoke, imprint); the prompt names a card filter
HAND_COST_SOURCES = {"Force of Will", "Force of Negation", "Snapback", "Misdirection", "Commandeer", "Subtlety",
                     "Endurance", "Chrome Mox", "Gemstone Caverns"}


def hand_cost_prompt(ctx: Context, hand_ids: set[str]) -> bool:
    """A prompt choosing a card from our hand to exile or imprint as a cost (Force of Will's pitch, Chrome Mox)."""
    from ..generalist.specialists import pending_source
    keys = [choice_key(c) for c in ctx.choices]
    if not keys or not all(k in hand_ids for k in keys):
        return False
    msg = (ctx.req.message or "").lower()
    if ctx.view.turn <= 1 and not ctx.req.step and msg.startswith("select a card"):
        return True     # before the first turn: Gemstone Caverns's 'exile a card from your hand' (iteration 04)
    return "exile" in msg or "imprint" in msg or pending_source(ctx) in HAND_COST_SOURCES


class KeepSpecialist(Specialist):
    """Discard, bottom, pitch and imprint: the 'lose a card from hand' prompts. The generalist throws away the cheapest card,
    which in cEDH is the combination: iteration 01 (Blue Farm goldfish) discarded Demonic Consultation, Tainted Pact
    and Thassa's Oracle at cleanup and bottomed Lotus Petal on two mulligans. This keeps, in order: pieces of a line
    that is not dormant, tutors that find a missing piece of the best line, mana while we are short of it (lands and
    fast mana with fewer than four lands out), and pieces of any catalogued line. Everything else is left to the
    generalist's lowest-value rule."""

    id = "keep"
    kinds = ("target",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        from ..generalist.specialists import target_intent
        from .plans import tutor_can_find
        from .roles import role_of

        what, _ = target_intent(ctx)
        st = getattr(ctx, "cedh", None)
        if st is None:
            return []
        hand_ids = {str(h.id) for h in ctx.view.hand}
        cost = what not in ("discard", "bottom")
        if cost and not hand_cost_prompt(ctx, hand_ids):
            return []
        live = {p for s in st.statuses if s.stage != "dormant" for p in list(s.line.pieces) + list(s.line.outlets)}
        every = {p for s in st.statuses for p in s.line.pieces}
        best = st.best
        missing = list(best.in_library) if best is not None else []
        lands_out = len(ctx.view.me.lands)
        out = []
        for c in ctx.choices:
            key = choice_key(c)
            if key not in hand_ids and ctx.view.perms_by_id.get(key) is not None:
                continue        # a permanent (sacrifice-like prompt): not a hand card
            name = str(c.get("name") or "")
            role = role_of(name, ctx.catalogue)
            e = ctx.catalogue.get(name) or {}
            if name in live:
                out.append(self.rec({"choice": key}, -30.0, f"keep {name}: a piece of a live line", keep="line"))
            elif missing and role.adviser in ("tutor", "finale") and any(tutor_can_find(name, p, ctx.catalogue)
                                                                         for p in missing):
                out.append(self.rec({"choice": key}, -15.0, f"keep {name}: it finds {missing[0]}", keep="tutor"))
            elif lands_out < 4 and ("Land" in (e.get("types") or []) or role.adviser in ("fast_mana", "mana_rock",
                                                                                          "mana_dork")):
                out.append(self.rec({"choice": key}, -10.0, f"keep {name}: mana while we have {lands_out} lands",
                                    keep="mana"))
            elif name in every:
                out.append(self.rec({"choice": key}, -30.0 if cost else -6.0, f"keep {name}: a combination piece",
                                    keep="piece"))
            elif cost:
                # the generalist's card-target rule picks the best card, which for a cost is the wrong way round
                # (iteration 04, Sisay goldfish g01-25eb: Gemstone Caverns exiled Selvala)
                useful = role.adviser in ("haste_enabler", "untap", "protection_spell", "counterspell", "silence",
                                          "removal", "stax")
                out.append(self.rec({"choice": key}, 4.0 if useful else 8.0, f"pay the cost with {name}, a spare card",
                                    keep="spare"))
        return out


# ---- colour needs (tutor priority for lands) --------------------------------------------------------------------------

def colours_produced(ctx: Context, name: str, rules: list[str] | None = None) -> set[str]:
    from .mana import source_options
    e = ctx.catalogue.get(name) or {}
    out: set[str] = set()
    lines = rules if rules is not None else list(e.get("rules") or [])
    for opt in source_options(name, lines):
        for u in opt:
            out |= set(u.colors) & set("WUBRG")
    return out | imprinted_colours(ctx, lines)


def imprinted_colours(ctx: Context, rules: list[str] | None) -> set[str]:
    """Chrome Mox ("{T}: Add one mana of any of the exiled card's colors."): the colours of the card the engine shows
    as '[Imprinted card - X]'. Human benchmark 2 game 3 baseline (g01-1932 Sisay rows 33-35, 67-69): the Mox
    (Colossal Skyturtle, G/U) was read as making nothing, so paying Eladamri's Call {G}{W} took G from Savannah (both
    colours looked equally scarce), the Mox could not make W, the cast was rolled back, twice."""
    import re
    if not rules or not any("exiled card's colo" in str(r) for r in rules):
        return set()
    out: set[str] = set()
    for r in rules:
        r = str(r)
        if r.startswith("[Imprinted card") and "-" in r:
            card = r.split("-", 1)[1].strip(" ]")
            out |= set(re.findall(r"[WUBRG]", str((ctx.catalogue.get(card) or {}).get("mana_cost") or "")))
    return out


# Colours that depend on opposing lands (Exotic Orchard makes nothing against the goldfish seats)
UNRELIABLE_COLOUR_SOURCES = {"Exotic Orchard"}


def colour_need(ctx: Context, st) -> dict[str, float]:
    """How much each colour of our identity is wanted from one more source: 4 plus its pips for a colour the best
    line needs and no permanent of ours makes, 2 for any other colour we cannot make, 2 for one made fewer times
    than the line needs it, otherwise a little.
    Counts tapped permanents too: they untap next turn."""
    import re
    ident = set(getattr(ctx.profile, "colors", "") or "") or set("WUBRG")
    have = {c: 0 for c in "WUBRG"}
    for p in ctx.view.me.battlefield:
        if p.name in UNRELIABLE_COLOUR_SOURCES:
            continue
        for c in colours_produced(ctx, p.name, list(p.rules) or None):
            have[c] += 1
    pips = {c: 0 for c in "WUBRG"}
    best = st.best if st is not None else None
    cost = ""
    if best is not None:     # the whole line: its own mana plus every piece still to be cast, wherever it is now
        cost = best.line.mana + "".join((ctx.catalogue.get(pc) or {}).get("mana_cost") or "" for pc in best.line.pieces
                                        if best.line.zone_of(pc) != "battlefield")
    for sym in re.findall(r"\{([WUBRG])\}", cost):
        pips[sym] += 1
    need = {}
    for c in ident & set("WUBRG"):
        if have[c] == 0:
            need[c] = 4.0 + pips[c] if pips[c] else 2.0
        elif have[c] < pips[c]:
            need[c] = 2.0
        else:
            need[c] = 0.3
    return need


# ---- mana payment: answer colour prompts with what the cost still needs -------------------------------------------

PAYING = "cedh_paying"
COLOUR_WORDS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G", "colorless": "C"}
PAIN_WORDS = ("damage to you", "deals 1 damage", "deals 3 damage", "pay 1 life", "lose 1 life", "loses 1 life")


def cost_of_text(text: str) -> str:
    """Mana symbols in an ability's cost (the part before ':'), e.g. '{W}{U}{B}{R}{G}: Search ...' -> '{W}{U}{B}{R}{G}'."""
    import re
    head = text.split(":", 1)[0] if ":" in text else ""
    return "".join(re.findall(r"\{(?:[WUBRGC]|\d+)\}", head))


POOL_WORDS = {"W": "WHITE", "U": "BLUE", "B": "BLACK", "R": "RED", "G": "GREEN", "C": "COLORLESS"}


def pool_mana_plan(ctx: Context, cost: str) -> str | None:
    """The bridge's mana_plan paying ``cost`` wholly from our floating mana ('GREEN,GREEN,BLACK'), or None.

    The bridge's auto-payment counts every pool payment for the same source object and cancels the activation past
    ten (BridgeDecisionFlowService MAX_POOL_MANA_ATTEMPTS), marking it failed for the turn: Emiel's blinks ({3}
    each) from a pool of one colour tripped it after three or four blinks, 4 times in gate run g1 Sisay g02-df65
    and g04-f479, and the loop died with 18-40 mana floating. Plan entries are paid without that count. Coloured
    symbols take their colour; generic takes colourless first, then the colour we float most of."""
    import re
    pips = re.findall(r"\{([WUBRGC])\}", cost or "")
    generic = sum(int(n) for n in re.findall(r"\{(\d+)\}", cost or ""))
    if not pips and not generic:
        return None
    left = dict(pool(ctx))
    out: list[str] = []
    for p in pips:
        if left.get(p, 0) <= 0:
            return None
        left[p] -= 1
        out.append(POOL_WORDS[p])
    for _ in range(generic):
        pick = "C" if left.get("C", 0) > 0 else max((k for k in "WUBRG" if left.get(k, 0) > 0),
                                                     key=lambda k: left[k], default=None)
        if pick is None:
            return None
        left[pick] -= 1
        out.append(POOL_WORDS[pick])
    return ",".join(out)


def start_payment(ctx: Context, cost: str) -> None:
    """Remember the coloured pips a cost still needs. A hybrid pip ({R/G}) is kept as 'RG', paid by either colour:
    gate run g5 (RogThras g03-8144) cast Vibrance for its evoke {R/G}{R/G}, the payment was not tracked, and every
    colour prompt of the 87 Squirrels tapped through Enduring Vitality was answered Blue: the board was tapped out
    and never attacked, with 78 opposing life against 87 power."""
    import re
    pips = [p.replace("/", "") for p in re.findall(r"\{([WUBRG](?:/[WUBRG])?)\}", cost or "")]
    generic = sum(int(n) for n in re.findall(r"\{(\d+)\}", cost or "")) + len(re.findall(r"\{C\}", cost or ""))
    if pips or generic:
        ctx.memory.__dict__[PAYING] = {"turn": ctx.view.turn, "pips": pips, "generic": generic, "left": 16}


def paying(ctx: Context) -> dict[str, Any] | None:
    p = ctx.memory.__dict__.get(PAYING)
    if not p or p["turn"] != ctx.view.turn or p["left"] <= 0 or not (p["pips"] or p["generic"]):
        return None
    return p


def paid(ctx: Context, colour: str) -> None:
    p = paying(ctx)
    if p is None or not colour:
        return
    p["left"] -= 1
    pip = next((x for x in p["pips"] if x == colour), None) or next((x for x in p["pips"] if colour in x), None)
    if pip is not None:
        p["pips"].remove(pip)
    elif p["generic"]:
        p["generic"] -= 1


def _produces(desc: str) -> set[str]:
    import re
    d = desc.split(":", 1)[1] if ":" in desc else desc
    out = set(re.findall(r"\{([WUBRGC])\}", d))
    if "any color" in d.lower() or "any colour" in d.lower():
        out |= set("WUBRG")
    return out


def _supply(ctx: Context, exclude: str = "") -> dict[str, int]:
    """How many of our other untapped sources make each colour (the auto-payment's options): filter sources, whose
    ability costs mana (Simic Signet), are left out since the bridge's auto-tap never activates them."""
    from .mana import is_filter_source
    supply = {col: 0 for col in "WUBRG"}
    skipped = False
    for perm in ctx.view.me.battlefield:
        if perm.tapped:
            continue
        if exclude and perm.name == exclude and not skipped:
            skipped = True
            continue
        rules = list(perm.rules or [])
        if rules and is_filter_source(rules):
            continue
        for col in colours_produced(ctx, perm.name, rules or None):
            supply[col] += 1
    return supply


def _rest_payable(ctx: Context, need: list[str], col: str, exclude: str) -> bool:
    """Whether the coloured pips left after this source pays ``col`` can each be paid by a different untapped source
    of ours (or floating mana), the source being tapped (``exclude``) left out. Pips are 'G' or hybrid 'RG'."""
    rest = list(need)
    pip = next((x for x in rest if x == col), None) or next((x for x in rest if col in x), None)
    if pip is None:
        return False
    rest.remove(pip)
    if not rest:
        return True
    from .mana import is_filter_source
    sets: list[set[str]] = []
    for k, n in pool(ctx).items():
        sets += [{k}] * int(n)
    skipped = False
    for perm in ctx.view.me.battlefield:
        if perm.tapped:
            continue
        if exclude and perm.name == exclude and not skipped:
            skipped = True
            continue
        rules = list(perm.rules or [])
        if rules and is_filter_source(rules):
            continue
        if perm.is_creature and perm.summoning_sick and not perm.has("haste"):
            continue
        made = colours_produced(ctx, perm.name, rules or None)
        if made:
            sets.append(made)

    def match(i: int, used: frozenset[int]) -> bool:
        if i == len(rest):
            return True
        return any(j not in used and set(rest[i]) & sets[j] and match(i + 1, used | {j}) for j in range(len(sets)))
    return match(0, frozenset())


def _restriction_met(desc: str, entry: dict[str, Any]) -> bool:
    """Whether a 'Spend this mana only to ...' ability can pay for the spell whose catalogue entry is given."""
    types = entry.get("types") or []
    if "creature spell" in desc:
        return "Creature" in types
    if "legendary" in desc:
        return "Legendary" in (entry.get("supertypes") or []) or "legendary" in str(entry.get("type_line", "")).lower()
    return False


class PaymentSpecialist(Specialist):
    """While a cost is being paid, colour prompts ('Select a color of mana', 'Choose which mana to produce from X')
    get a colour the cost still needs, from a painless ability where there is one. Iteration 01 (Sisay goldfish):
    every colour prompt for Sisay's {W}{U}{B}{R}{G} answered Blue, the payment could not complete and was rolled
    back (23 of 30 activations), and the successful ones were paid with Tarnished Citadel's 3 damage."""

    id = "mana_pay"
    kinds = ("choose_choice", "choose_ability")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        p = paying(ctx)
        if p is None:
            return []
        msg = (ctx.req.message or "").lower()
        need = list(p["pips"])
        # 'Choose color' (Gemstone Caverns) and 'Pick the type of mana to produce' too: gate run g6 (Sisay g03-5981,
        # round 9) answered Gemstone's prompt Blue for Mount Doom's {1}{B}{R}, the payment failed, the bridge marked
        # Doom failed for the turn, and 64 blinks went by with 126 green floating and no ping
        if ctx.kind == "choose_choice" and ("color of mana" in msg or "mana color" in msg or msg == "choose color"
                                            or "type of mana to produce" in msg):
            # 'Pick a mana color' too (iteration 04, Kinnan goldfish g01-5696: Kinnan's {1}{G}{U} was cast twice
            # with Green picked, the payment failed and two turns went by). Colours already floating are paid;
            # of the rest, the one our other untapped sources make least, since the engine's auto-payment takes
            # the common colours from lands.
            floating = pool(ctx)
            rest = [pip for pip in need if not any(floating.get(col, 0) > 0 for col in pip)] or need
            supply = _supply(ctx)
            # each pip's colours (a hybrid has two), the one our other sources make least first
            wants = sorted({col for pip in rest for col in pip}, key=lambda col: (min(len(pip) for pip in rest
                                                                                       if col in pip), supply.get(col, 0)))
            for want in wants:
                for c in ctx.choices:
                    col = COLOUR_WORDS.get(str(c.get("name") or c.get("description") or c.get("text") or "")
                                           .strip().lower())
                    if col == want:
                        return [self.rec({"choice": choice_key(c)}, 30.0, f"pay: the cost still needs {col}",
                                         colour=col)]
            return []
        if ctx.kind == "choose_ability" and ("which mana" in msg or "to play:" in msg):
            descs = [(c, str(c.get("description") or "")) for c in ctx.choices]
            if not descs or not all("add" in d.lower() for _, d in descs):
                return []       # not a pure mana-ability choice
            best, best_score, best_col = None, -1.0, ""
            m = re.search(r"produce from (.+?) \(", ctx.req.message or "")
            supply = _supply(ctx, exclude=m.group(1).strip() if m else "")
            from .specialists import _name, mine, stack_items     # specialists imports this module
            spell = next((it for it in reversed(stack_items(ctx)) if mine(ctx, it)), None)
            entry = (ctx.catalogue.get(_name(spell)) or {}) if spell is not None else {}
            for c, d in descs:
                gives = _produces(d)
                pain = any(w in d.lower() for w in PAIN_WORDS)
                if "spend this mana only" in d.lower() and not _restriction_met(d.lower(), entry):
                    # Cavern of Souls' coloured mana pays only for a creature spell of the chosen type: gate run
                    # bf-v4 (BlueFarm g06-eab0, round 4) took it for Gifts Ungiven, Gamble and Dark Ritual, every
                    # payment failed and the turn was lost
                    continue
                # the needed colour our other sources make least: gate run g1 (Kinnan g04-5c73) took {G} from
                # Breeding Pool for Kinnan's {G}{U} with Forest and Llanowar Elves left for green and no other blue
                # (Simic Signet does not count: the auto-payment never uses a filter), every turn for five turns
                # a colour after which the rest of the coloured cost can still be paid comes first (a matching of the
                # remaining pips to our pool and other untapped sources), then the scarcer one
                hit = sorted({col for pip in need for col in pip if col in gives},
                             key=lambda col: (not _rest_payable(ctx, need, col, m.group(1).strip() if m else ""),
                                              supply.get(col, 0)))
                if hit:
                    score, col = 30.0 - 0.5 * min(supply.get(hit[0], 0), 10), hit[0]
                elif p["generic"] and gives:
                    score, col = 20.0, ("C" if "C" in gives else sorted(gives)[0])
                else:
                    continue
                if pain:
                    score -= 8.0
                if score > best_score:
                    best, best_score, best_col = c, score, col
            if best is not None:
                # an 'any colour' ability is followed by its own colour prompt, which is what gets counted
                anycol = _produces(str(best.get("description") or "")) >= set("WUBRG")
                return [self.rec({"choice": choice_key(best)}, best_score, f"pay: {best_col} for the cost",
                                 colour="" if anycol else best_col)]
        return []


class PlayManaSpecialist(Specialist):
    """GAME_PLAY_MANA ('Pay {3}Emiel the Blessed'): the engine wants us to pick which floating mana (or which source)
    pays the rest of a cost. Cancelling ('no') undoes the activation: iteration 02 (Sisay goldfish g01-afaf) cancelled
    every one, breaking the Emiel loop with 150 mana floating. Coloured symbols take their colour; generic takes
    colourless first, then the colour we float most of (scarce colours are kept for Mount Doom's {B}{R} and Sisay's
    {W}{U}{B}{R}{G}); a source is tapped only when the pool cannot pay, painless and on the battlefield first."""

    id = "play_mana"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        import re
        if ctx.req.action_type != "GAME_PLAY_MANA":
            return []
        msg = ctx.req.message or ""
        m = re.match(r"\s*Pay\s+((?:\{[^}]+\})+)", msg)
        syms = re.findall(r"\{([^}]+)\}", m.group(1)) if m else []
        coloured = [s for s in syms if s in "WUBRG" and len(s) == 1]
        pool_choices = [c for c in ctx.choices if c.get("choice_type") == "pool_mana"]
        word = {v: k for k, v in COLOUR_WORDS.items()}
        for col in coloured:
            c = next((c for c in pool_choices if str(c.get("name", "")).lower() == word.get(col, "?")), None)
            if c is not None:
                return [self.rec({"choice": choice_key(c)}, 50.0, f"pay {{{col}}} from the pool")]
        if pool_choices and (not coloured or not syms):
            def rank(c: dict[str, Any]) -> tuple[int, int]:
                name = str(c.get("name", "")).lower()
                return (1 if name == "colorless" else 0, int(c.get("count") or 0))
            c = max(pool_choices, key=rank)
            return [self.rec({"choice": choice_key(c)}, 50.0, f"pay generic from the pool ({c.get('name')} x{c.get('count')})")]
        sources = [c for c in ctx.choices if c.get("choice_type") in ("tap_source", "mana_source")]
        if sources:
            def srank(c: dict[str, Any]) -> tuple[int, int]:
                ab = str(c.get("ability", "")).lower()
                return (0 if any(w in ab for w in PAIN_WORDS) else 1, 1 if c.get("choice_type") == "tap_source" else 0)
            c = max(sources, key=srank)
            return [self.rec({"choice": choice_key(c)}, 40.0, f"pay with {c.get('name')}")]
        return []


# ---- combat: split a lethal army across opponents -------------------------------------------------------------------

class SplitAttackSpecialist(Specialist):
    """GCA-001's attack planner scores one defender with the whole attacking set, so an army big enough to kill two
    or three opponents is sent at one of them (iteration 04, RogThras goldfish g01-a038: 71 attackers into Kinnan at
    29 life while Sisay sat at 6; three rounds to finish what one swing could). When the attack can kill at least
    two opponents, this assigns attackers greedily, lowest life first: enough damage for each kill, assuming each of
    that opponent's untapped creatures blocks one of our biggest attackers, and the rest at the next opponent.
    Otherwise it leaves the decision to the generalist."""

    id = "split_attack"
    kinds = ("attackers",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        view = ctx.view
        if ctx.req.legal.response_type == "boolean" or not ctx.choices:
            return []
        mem = ctx.memory.attack_plan
        if mem.get("turn") == view.turn and mem.get("split"):
            return []       # already planned this turn; the generalist continues declaring from memory
        pool = []
        for c in ctx.choices:
            if c.get("choice_type") == "special" or choice_key(c) == "all":
                continue
            p = view.perms_by_id.get(choice_key(c))
            if p is None or p.has("defender"):
                continue
            dmg = (p.power or 0) * (2 if p.has("double strike") else 1)
            if dmg > 0:
                pool.append((dmg, choice_key(c)))
        pool.sort(key=lambda t: -t[0])
        opps = sorted((o for o in view.opponents if o.alive and o.life > 0), key=lambda o: o.life)
        if len(opps) < 2 or not pool:
            return []
        assign: dict[str, str] = {}
        left = list(pool)
        kills = 0
        for o in opps:
            blockers = sum(1 for p in o.creatures if not p.tapped)
            need = o.life
            chosen: list[tuple[int, str]] = []
            # blockers stop our biggest attackers first: send those as the sacrifice, then enough to get through
            for _ in range(min(blockers, len(left))):
                chosen.append(left.pop(0))
            through = 0
            # take the smallest attackers that still cover the need, keeping the big ones for the next opponent
            for a in sorted(left, key=lambda t: t[0]):
                if through >= need:
                    break
                chosen.append(a)
                through += a[0]
            if through < need:
                for a in chosen:
                    if a not in left:
                        left.append(a)
                left.sort(key=lambda t: -t[0])
                break
            for a in chosen:
                if a in left:
                    left.remove(a)
                assign[a[1]] = o.name
            kills += 1
        if kills < 2:
            return []
        survivors = [o for o in opps if o.name not in set(assign.values())]
        killed = [o.name for o in opps if o.name in set(assign.values())]
        for i, (_, cid) in enumerate(left):
            # the rest go at the next opponent, or (everyone lethal already) spread as a margin over the kills
            assign[cid] = survivors[0].name if survivors else killed[i % len(killed)]
        order = [cid for _, cid in pool if cid in assign]
        ctx.memory.attack_plan = {"turn": view.turn, "order": order, "declared": [], "defender_by_attacker": assign,
                                  "primary": opps[0].name, "split": True}
        ctx.memory.attack_turns.add(view.turn)
        names = sorted(set(assign.values()))
        return [self.rec({"attackers": ",".join(order)}, 30.0,
                         f"split the attack: {kills} lethal ({', '.join(names)})", kills=kills)]


class TymnaSpreadSpecialist(Specialist):
    """Tymna the Weaver draws one card for each opponent dealt combat damage this turn. The attack planner sends the
    whole attack at one defender: gate run bf-v1 (BlueFarm g01-ba74) attacked one opponent with Tymna and Kraum
    every turn and drew one card instead of two. With Tymna on our battlefield, this sends one attacker at each
    opponent that has no untapped creature to block (the largest at the lowest life), and the rest at the first."""

    id = "tymna_spread"
    kinds = ("attackers",)
    TYMNA = "Tymna the Weaver"

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        view = ctx.view
        if ctx.req.legal.response_type == "boolean" or not ctx.choices or perm_named(ctx, self.TYMNA) is None:
            return []
        mem = ctx.memory.attack_plan
        if mem.get("turn") == view.turn and mem.get("split"):
            return []
        open_opps = sorted((o for o in view.opponents if o.alive and o.life > 0
                            and not any(not p.tapped for p in o.creatures)), key=lambda o: o.life)
        if len(open_opps) < 2:
            return []
        pool = []
        for c in ctx.choices:
            if c.get("choice_type") == "special" or choice_key(c) == "all":
                continue
            p = view.perms_by_id.get(choice_key(c))
            if p is None or p.has("defender") or (p.power or 0) <= 0:
                continue
            pool.append(((p.power or 0), choice_key(c)))
        if len(pool) < 2:
            return []
        pool.sort(key=lambda t: -t[0])
        assign = {cid: open_opps[i].name for i, (_, cid) in enumerate(pool[:len(open_opps)])}
        for _, cid in pool[len(open_opps):]:
            assign[cid] = open_opps[0].name
        order = [cid for _, cid in pool]
        ctx.memory.attack_plan = {"turn": view.turn, "order": order, "declared": [], "defender_by_attacker": assign,
                                  "primary": open_opps[0].name, "split": True}
        ctx.memory.attack_turns.add(view.turn)
        hit = len(set(assign.values()))
        return [self.rec({"attackers": ",".join(order)}, 25.0,
                         f"Tymna: one attacker at each of {hit} unblocked opponents, {hit} cards", draws=hit)]


class TymnaDeploySpecialist(Specialist):
    """Tymna the Weaver is Blue Farm's card engine: a card a turn for each opponent its attackers reach. Cast as any
    commander (7.0), she lost to Orcish Bowmasters, Professional Face-Breaker and Rhystic Study, which draw or
    make nothing until an opponent acts: gate run bf-base (BlueFarm g08-62c7) could cast her from round 3 and did
    in round 7, and the game timed out. With at least two opponents open (no untapped creature) she gains +2 a
    card (below a tutor for a missing piece, 12); Kraum, a hasty second attacker, gains +3 once Tymna is out or
    castable."""

    id = "tymna_deploy"
    kinds = ("priority",)
    KRAUM = "Kraum, Ludevic's Opus"

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        view = ctx.view
        if not (view.my_turn and view.is_main_phase) or view.stack:
            return []
        open_n = sum(1 for o in view.opponents if o.alive and o.life > 0
                     and not any(not p.tapped for p in o.creatures))
        if open_n < 2:
            return []
        from .plans import READY, RISKY, TUTOR
        from .specialists import cedh
        st = cedh(ctx)
        if st is not None and st.best is not None and st.best.stage in (READY, RISKY, TUTOR):
            return []           # a line is ready or one tutor away: that comes first
        tymna_out = perm_named(ctx, TymnaSpreadSpecialist.TYMNA) is not None
        out = []
        for c in ctx.choices:
            name = str(c.get("name") or "")
            texts = " ".join(str(t) for t in (c.get("playable_abilities") or [])).lower()
            casting = c.get("action") == "cast" or texts.startswith("cast ")
            if not casting:
                continue
            if name == TymnaSpreadSpecialist.TYMNA:
                out.append(self.rec({"choice": choice_key(c)}, 2.0 * min(open_n, 3),
                                    f"Tymna: up to {open_n} cards a turn from open opponents"))
            elif name == self.KRAUM and (tymna_out or any(str(x.get("name")) == TymnaSpreadSpecialist.TYMNA
                                                           for x in ctx.choices)):
                out.append(self.rec({"choice": choice_key(c)}, 3.0, "Kraum: a hasty second attacker for Tymna's draws"))
        return out


# ---- Derevi's triggers outside the engine: untap our mana ----------------------------------------------------------

DEREVI_NAME = "Derevi, Empyrial Tactician"


class DereviSpecialist(Specialist):
    """Derevi: 'Whenever Derevi enters or a creature you control deals combat damage to a player, you may tap or untap
    target permanent.' The catalogue reads it as harmful, so the generalist aimed every trigger at our own Gemstone
    Caverns and then answered 'Tap that permanent?' yes, undoing each untap (iteration 04, Sisay goldfish g01-25eb:
    7-10 triggers a combat, no mana). Each trigger now targets a different tapped mana source of ours, biggest yield
    first (Gaea's Cradle, Bloom Tender, then other mana permanents); 'Untap that permanent?' yes, 'Tap that
    permanent?' no. The engine loop's own intents (score 90) still lead while it runs."""

    id = "derevi"
    kinds = ("target", "ask")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        from ..generalist.specialists import pending_source
        if perm_named(ctx, DEREVI_NAME) is None:
            return []
        msg = (ctx.req.message or "").lower()
        if ctx.kind == "ask":
            if msg.startswith("untap that permanent"):
                return [self.rec({"choice": "yes"}, 20.0, "Derevi: untap our mana source")]
            if msg.startswith("tap that permanent"):
                return [self.rec({"choice": "no"}, 20.0, "Derevi: never tap our own permanent")]
            return []
        if pending_source(ctx) != DEREVI_NAME or "permanent" not in msg:
            return []
        mem = ctx.memory.__dict__.setdefault("cedh_derevi", {})
        stamp = (ctx.view.turn, ctx.req.step)
        if mem.get("stamp") != stamp:
            mem.clear()
            mem["stamp"], mem["used"] = stamp, set()
        mine_ids = {p.id: p for p in ctx.view.me.battlefield}
        creatures = len(ctx.view.me.creatures)
        best, best_score = None, 0.0
        for c in ctx.choices:
            key = choice_key(c)
            p = mine_ids.get(key)
            if p is None or not p.tapped or key in mem["used"]:
                continue
            if p.name == "Gaea's Cradle":
                y = creatures
            elif p.name == "Bloom Tender":
                y = len(colours_among_permanents(ctx))
            else:
                prod = colours_produced(ctx, p.name, list(p.rules or []) or None)
                if not prod and not any("add" in r.lower() for r in (p.rules or [])):
                    continue
                y = 1 + 0.1 * len(prod)
            if y > best_score:
                best, best_score = key, y
        if best is None:
            return []
        mem["used"].add(best)
        return [self.rec({"choice": best}, 20.0, f"Derevi: untap our tapped mana source ({best_score:g})")]


# ---- haste for a lethal army that is summoning sick ----------------------------------------------------------------

HASTE_HUNT = "cedh_haste_hunt"


def haste_hunt(ctx: Context) -> bool:
    """Set this turn by HasteFinishSpecialist: the tutor we cast is for a haste enabler."""
    return ctx.memory.__dict__.get(HASTE_HUNT) == ctx.view.turn


def army_power(ctx: Context) -> tuple[int, int]:
    """(power of our untapped creatures that can attack now, power of our untapped summoning-sick ones)."""
    ready = sick = 0
    for p in ctx.view.me.creatures:
        if p.tapped:
            continue
        if p.summoning_sick:
            sick += max(0, p.power)
        else:
            ready += max(0, p.power)
    return ready, sick


class HasteFinishSpecialist(Specialist):
    """Before combat in our main phase, when our untapped creatures would kill an opponent if the summoning-sick
    ones could attack, cast a haste enabler (Samut, Hazoret's Champion) from hand, or else a tutor that can find
    one, which then picks it. Iteration 05 (RogThras goldfish g01-17d3): Squirrel Girl made 64 Squirrels in round
    7's first main phase, Samut was cast after combat, and the win came in round 10."""

    id = "haste_finish"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        from ..generalist.specialists import is_cast
        from .plans import tutor_can_find
        from .roles import role_of
        from .specialists import cedh
        v = ctx.view
        if not (v.my_turn and v.is_main_phase and v.precombat and not v.stack):
            return []
        opp_life = [o.life for o in v.opponents if o.life > 0]
        if not opp_life:
            return []
        ready, sick = army_power(ctx)
        if sick <= 0 or ready >= min(opp_life) or ready + sick < min(opp_life):
            return []
        if any(role_of(p.name, ctx.catalogue).adviser == "haste_enabler" for p in v.me.battlefield):
            return []
        out = []
        for c in ctx.choices:
            if not is_cast(c):
                continue
            nm = str(c.get("name") or "")
            if role_of(nm, ctx.catalogue).adviser == "haste_enabler":
                out.append(self.rec({"choice": choice_key(c)}, 45.0,
                                    f"haste: {nm} lets {sick} summoning-sick power attack now"))
        if out:
            return out
        st = cedh(ctx)
        library = sorted(st.zones.library_assumed) if st else []
        enablers = [n for n in library if role_of(n, ctx.catalogue).adviser == "haste_enabler"]
        if not enablers:
            return []
        for c in ctx.choices:
            if not is_cast(c):
                continue
            nm = str(c.get("name") or "")
            if role_of(nm, ctx.catalogue).adviser != "tutor":
                continue
            found = next((e for e in enablers if tutor_can_find(nm, e, ctx.catalogue)), None)
            if found:
                ctx.memory.__dict__[HASTE_HUNT] = v.turn
                out.append(self.rec({"choice": choice_key(c)}, 40.0,
                                    f"haste: {nm} for {found}; {sick} summoning-sick power could attack now"))
        return out
