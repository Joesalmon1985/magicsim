"""The scorecard of brief v9 (docs/briefs/pilot-architecture-v9.md, section 9): one short table a mode, decks as columns.

    from round_stats.py: Seat.see for each decision row, of_game once a game, then tally, compare and markdown.

What quality.py, scorecard.py and incidents.py measure is taken from them and only shown here; new are the figures nobody measured: relevant decisions,
execution errors apart from errors of judgement, plans and how they ended, decisions in which everything was vetoed, questions the engine asked that no
pilot saw, colours spent that were needed, how often each rule decided, repaired failures that come back, and thinking time.

A decision is RELEVANT when a pilot had a real choice: two or more different legal answers (passing is one), not answered by the harness (source
`deterministic`, `plan:skip`), not a question of payment and not a step of a committed plan, which its executor answers. Loops would otherwise fill the denominator.

EXECUTION: what has one right answer whatever the strategy. A payment undone, a target or mode against the reason, a verified win that did not go through or
was left, an action that could do nothing, a certain win not seen, one part against another. JUDGEMENT: a choice between things that all work: a win held
back, a reply or answer passed on, a loss by its own card, a card or life given up. A misplay is counted once a place (seat, kind, row).
"Confirmed" and "suspected" are never added. A judgement uses what the seat could see; where hindsight is used the label says so.
"""
from __future__ import annotations

import ast
import collections
import csv
import io
import json
import random
import re
import statistics
import subprocess
import tarfile
from pathlib import Path

import combo_reader
import quality
import win_audit
from scripts import failures, incidents

ROOT = Path(__file__).resolve().parents[1]
SURE, MAYBE = quality.SURE, quality.MAYBE
UNMEASURED = "not measured"
AUTOMATIC = ("deterministic", "plan:skip")
SLOW = 10.0                                    # seconds
EXECUTION, JUDGEMENT, HINDSIGHT = "execution", "judgement", "hindsight"


# ---------------------------------------------------------------- one decision

def real_choice(row: dict) -> bool:
    """Whether the prompt has two or more different legal answers."""
    kind, legal = row.get("decision_type"), row.get("legal") or {}
    choices = legal.get("choices") or []
    if kind == "GAME_PLAY_MANA":                                 # which source pays: the payment was chosen with the play
        return False
    if kind == "GAME_ASK":
        return True
    if kind == "GAME_SELECT":                                    # passing, or declaring nothing, is always the other answer
        return bool(choices)
    if kind == "GAME_GET_AMOUNT":
        return (legal.get("min") or 0) < (legal.get("max") or 0)
    if kind == "GAME_GET_MULTI_AMOUNT":
        items = legal.get("items") or []
        return len(items) > 1 and (legal.get("total_max") or 0) > 0 or any((x.get("min") or 0) < min(x.get("max") or 0, legal.get("total_max") or 0) and
                                                                         legal.get("total_min") != legal.get("total_max") for x in items)
    labels = {(c.get("name"), c.get("description"), c.get("controller"), bool(c.get("tapped"))) for c in choices}
    return len(labels) + bool(choices and legal.get("can_cancel") and not legal.get("required")) > 1


def held_by_plan(note: dict) -> bool:
    """A committed plan's own step: its executor answers and no part is asked."""
    return "route" in (note.get("committed_win") or {}) or str((note.get("controller") or {}).get("why")).startswith("a committed plan holds the turn")


def all_vetoed(note: dict, source: str | None) -> str | None:
    """Why nobody's proposal decided: the arbiter takes a vetoed answer only when every legal one is vetoed (csi/arbiter.py, `open_keys`). A veto on
    the card whatever its payment (`any_payment`) is not in the record, so a payment plan chosen under one is not seen."""
    if source == "fallback" or note.get("lead") == "fallback":
        return "no valid proposal"
    said = note.get("contributions") or []
    vetoes = {c.get("level") for c in said if (c.get("score") or 0) < 0 and c.get("level") in (2, 3, 4)}
    support = min((c.get("level") for c in said if (c.get("score") or 0) > 0 and (c.get("level") or 9) <= 5), default=9)
    if vetoes and support > (1 if 2 in vetoes else 2 if 3 in vetoes else 3):
        return "every answer vetoed"
    return None


def plain(text: str) -> str:
    return re.sub(r"\d+(?:\.\d+)?", "#", " ".join(str(text).split()))


class Seat:
    """The rows of one seat, reduced as they are read to what the figures need."""
    def __init__(self, me: str, cat=None):
        self.me, self.cat = me, cat
        self.rows: list[dict] = []                              # incidents.py's reading of each row
        self.by_seq: dict[int, dict] = {}                        # what the pilot answered at a place of the server's log
        self.relevant = self.held = 0
        self.fallback: list[tuple] = []                          # (row, turn, why, what it took)
        self.seconds: list[float] = []
        self.rules: collections.Counter = collections.Counter()  # (role, level, part, specialist, reason) -> decisions
        self.named: list[tuple] = []                             # (row, card, target named, taken)
        self.plans: list[dict] = []
        self.paid = 0                                            # casts whose payment could be judged for colours
        self.regrets: list[dict] = []
        self.own_planner = False                                 # RogThras's line planner spoke: it does not note how its plans end
        self._plan: dict = {}
        self._aim = self._cast = None

    def see(self, raw: dict, i: int) -> None:
        r = incidents.row(raw, i + 1)
        self.rows.append(r)
        text, note = raw.get("plan"), {}
        if text:
            try:
                note = json.loads(text) if isinstance(text, str) else text
            except ValueError:                                 # a note cut short: only its own figures are lost
                pass
        answer = raw.get("decision") or {}
        self.by_seq[r["seq"]] = {k: answer[k] for k in ("text", "blockers", "attackers", "choice") if k in answer} | {"row": r["i"], "act": r["act"]}
        if raw.get("latency_ms") is not None:
            self.seconds.append(raw["latency_ms"] / 1000)
        held = held_by_plan(note)
        if real_choice(raw) and raw.get("source") not in AUTOMATIC:
            self.held += held
            self.relevant += not held
            if not held and (why := all_vetoed(note, raw.get("source"))):
                self.fallback.append((r["i"], r["turn"], why, r["pick"] or str(answer.get("choice", ""))))
        if note:
            self._rule(note, held)
        self._target(r, note)
        self._follow(r, note)
        if self.cat is not None:
            self._colours(raw, r)

    # ---- which rule decided
    def _rule(self, note: dict, held: bool) -> None:
        part, said = (note.get("controller") or {}).get("chose") or "-", note.get("contributions") or []
        if held:
            self.rules[("decided", 1, part, "csi", "a step of the committed plan")] += 1
        elif not said and note.get("lead"):
            self.rules[("decided", note.get("level"), part, note["lead"], "(no reason kept)")] += 1
        for k, c in enumerate(said):
            self.rules[("supported" if k else "decided", note.get("level") if not k else c.get("level"), part if not k else "-", c.get("specialist"), plain(c.get("reason"))[:160])] += 1
        for v in (note.get("controller") or {}).get("vetoes") or ():
            self.rules[("vetoed", None, v.get("part") or "-", "-", plain(v.get("why"))[:160])] += 1

    # ---- the target a play was chosen for, as its note names it, against the one taken
    def _target(self, r: dict, note: dict) -> None:
        if incidents.acts(r):
            made = next((x for x in note.get("intent") or () if x.get("made") and x.get("target")), None)
            self._aim = made and made.get("for") == r["pick"] and (r["i"], r["pick"], str(made["target"]))
        elif self._aim and r["type"] == "TARGET" and r["pick"] and r["stack"] and r["stack"][0][:2] == (r["me"], self._aim[1]) and self._aim[2] in r["names"]:
            self.named.append((*self._aim, r["pick"], r["i"]))
            self._aim = None

    # ---- plans, from their first step to their end
    def _follow(self, r: dict, note: dict) -> None:
        self._committed(r, note.get("committed_win") or {})
        self._turn_plan(r, note.get("turn_plan") or {})
        self.own_planner |= bool((note.get("rog_lines") or {}).get("step"))

    def _open(self, which: str, r: dict, **more) -> dict:
        self._close(which)
        self._plan[which] = dict(source=which, turn=r["turn"], first=r["i"], last=r["i"], seq=r["seq"], until=r["seq"], end=None, why="", gave_way=0, left=1, **more)
        return self._plan[which]

    def _close(self, which: str, end: str | None = None, why: str = "") -> None:
        p = self._plan.pop(which, None)
        if p and p["begun"]:
            if which == "turn" and p["left"] == 0 and end in (None, "replaced"):
                end = "done"                                    # its last step was sent, and another part went on
            self.plans.append(p | dict(end=end, why=why))

    def _committed(self, r: dict, c: dict) -> None:
        p = self._plan.get("committed")
        if "route" in c:
            if p is None or p["turn"] != r["turn"] or c["decisions"] < p["at"]:
                kind = "set-up" if re.match(r"a set-up|a look", str(c.get("why"))) else "win"
                p = self._open("committed", r, kind=kind, name=str(c.get("why") or "a win")[:60], begun=True, at=0)
            p.update(at=c["decisions"], left=c.get("steps") or 0, last=r["i"], until=r["seq"])
        elif p and (event := str(c.get("event") or "")):
            if "gives way" in event:
                p["gave_way"] += 1
            elif "abandoned" in event or event.startswith("no set-up"):
                # "no route is left after X" with X the last step of the route: it ran to its end
                self._close("committed", "done" if p["left"] <= 1 else "ended", event.split(": ", 1)[-1])

    def _turn_plan(self, r: dict, t: dict) -> None:
        p, event = self._plan.get("turn"), str(t.get("event") or "")
        if p and (p["turn"] != r["turn"] or t.get("objective") and t["objective"] != p["name"]):
            self._close("turn", "replaced" if p["turn"] == r["turn"] else None, str(t.get("objective") or ""))
            p = None
        for piece in event.split("; "):
            if p and (piece.startswith("plan done") or piece.startswith("abandoned")):
                p.update(last=r["i"], until=r["seq"])
                self._close("turn", "done" if piece.startswith("plan done") else "ended", piece.split(": ", 1)[-1])
                p = None
            elif p is None and t.get("objective") and (piece.startswith("planned") or re.match(r"step \d+/\d+", piece)):
                p = self._open("turn", r, kind="win" if t.get("kind") == "victory" else "set-up", name=t["objective"], begun=False)
            if p and (step := re.match(r"step (\d+)/(\d+)", piece)):
                p.update(begun=True, left=int(step[2]) - int(step[1]))
        if p and t:
            p.update(last=r["i"], until=r["seq"])

    # ---- a colour spent that another card in hand needed, while another payment would have left it
    def _colours(self, raw: dict, r: dict) -> None:
        if r["type"] != "SELECT" or not r["mine"]:
            self._cast = self._cast if r["mine"] else None
            return
        was, self._cast = self._cast, None
        if was and not r["stack"] and was["turn"] == r["turn"]:
            self.paid += 1
            left = [c for c in was["others"] if c in r["hand"] and c not in r["names"]]
            if left:
                after = self._units(raw)
                for c in left:
                    cost = was["others"][c]
                    both = combo_reader.spend(was["units"], was["cost"] + cost)
                    if len(after) >= mana_value(cost) and combo_reader.spend(after, cost) is None and both is not None:
                        self.regrets.append(dict(row=was["row"], turn=r["turn"], seq=r["seq"], paid=was["card"], card=c, cost=cost))
                        break
        elif was and r["passed"]:                              # our spell is still on the stack
            self._cast = was
        if incidents.acts(r) and r["act"] == "cast" and not r["stack"]:
            offered = {c.get("name"): cost_of(c) for c in (raw.get("legal") or {}).get("choices") or [] if c.get("action") == "cast"}
            cost = offered.pop(r["pick"], None)
            if cost:
                self._cast = dict(row=r["i"], turn=r["turn"], card=r["pick"], cost=cost, units=self._units(raw), others={c: k for c, k in offered.items() if k and re.search(r"[WUBRG]", k)})

    def _units(self, raw: dict) -> list:
        me, opp, turn = combo_reader.from_row(raw)
        return list(combo_reader.S(self.cat, dict(me, hand=[]), opp, dict(turn, land_drop=False)).pay_units)

    def finish(self) -> None:
        for which in list(self._plan):
            self._close(which)


def cost_of(choice: dict) -> str | None:
    """The offered card's mana cost where it is one the simple payer reads: plain colours and numbers."""
    cost = str(choice.get("mana_cost") or "")
    return cost if re.fullmatch(r"(?:\{(?:\d+|[WUBRGC])\})+", cost) and cost != "{0}" else None


def mana_value(cost: str) -> int:
    return sum(int(x) if x.isdigit() else 1 for x in re.findall(r"\{(.*?)\}", cost))


# ---------------------------------------------------------------- questions of the engine that no pilot saw

MANA = re.compile(r"(?:^|: )(?:[^:]*\. )?Add ", re.I)


def options_of(ev: dict) -> tuple | None:
    """The part of a server question that is kept for `unseen`: (answers offered, None when the log does not list them; whether one is due)."""
    c = ev.get("choices") or {}
    if ev.get("query_type") in ("AMOUNT", "MULTI_AMOUNT"):
        low, high = (c.get("min"), c.get("max")) if "min" in c else (c.get("total_min"), c.get("total_max"))
        return (2 if low != high or len(c.get("items") or ()) > 1 else 1), True
    got = next((c[k] for k in ("abilities", "modes", "options", "targets") if isinstance(c.get(k), list)), None)
    return got and [str(x.get("description") or x.get("name") or "") if isinstance(x, dict) else str(x) for x in got[:40]], c.get("required", True)


def unseen(asked: list[tuple], seats: dict[str, Seat]) -> tuple[collections.Counter, list[tuple]]:
    """(questions with a real choice a player, [(player, seq, kind, message, the pilot's last row)] of those that reached no pilot).
    `asked`: (seq, player, query type, message, options, required) of every question in the order of the log, payments included. Left out: payments, choices with
    a single answer, and what the pilot had already said with its play (the ability named with an activation, a cast and not a cycling, the attackers of its blocks).
    Priority is left out as well: the log does not say what could have been played."""
    of, out, before, answered = collections.Counter(), [], {}, {}
    for seq, player, kind, message, options, required in asked:
        last, before[player] = before.get(player), (seq, kind)
        seat = seats.get(player)
        if seat is None or kind == "PLAY_MANA":
            continue
        met = seq in seat.by_seq
        fight = answered.get(player) or {}                      # the pilot's last answer: one list of blocks answers a whole run of questions
        if met:
            answered[player] = seat.by_seq[seq]
        if kind == "SELECT":
            continue
        said = seat.by_seq.get(last[0]) if last else None        # the answer that led to this question
        if kind == "CHOOSE_ABILITY" and options:
            if last and last[1] == "PLAY_MANA" or str((said or {}).get("choice")).startswith("mana:"):
                continue
            options = [x for x in options if not MANA.search(x) and not ((said or {}).get("act") == "cast" and x.startswith(("Cycling", "Channel", "Transmute")))]
        if kind == "CHOOSE_MODE" and options:
            options = [x for x in options if x not in ("Done", "Cancel")] + (["Done"] if "Done" in options else [])
        if kind == "PICK_TARGET" and message.startswith("Select a creature to tap for convoke"):
            continue
        if isinstance(options, list) and len(set(options)) + (not required and bool(options)) < 2 or options == 1 or options == []:
            continue
        of[player] += 1
        if met or kind == "CHOOSE_ABILITY" and (said or {}).get("text") or kind == "PICK_TARGET" and message.startswith("Select attacker to block") and "blockers" in fight:
            continue
        out.append((player, seq, kind, message, max((x["row"] for q, x in seat.by_seq.items() if q <= seq), default=None)))
    return of, out


# ---------------------------------------------------------------- misplays

# The log shows that the target is not the one the reason named, not that it is worse: of 44 such changes of round 22 that were read, 23 were better than the first
# name (REVIEW-2026-12.md, step 5a). So a changed target is only a suspicion here, whatever incidents.py and quality.py call it.
CHANGED = ("aimed at another permanent than its reason", "wrong_target_or_mode: target against the reason")
CONFLICT = ("search takes another card", "cast against its own note", "a repeat guard declines")


def side(kind: str, what: str, sure: str) -> str | None:
    """Which kind of error an incident is; None: it is told elsewhere on the scorecard."""
    if kind == "plan_change":
        return EXECUTION if what.startswith(CONFLICT) else None    # a dropped set-up stands under the plans
    if kind == "abandoned_win":
        return JUDGEMENT if what.endswith("recognised, not begun") else EXECUTION
    if kind in ("failed_payment", "wrong_target_or_mode"):
        return EXECUTION
    if kind == "missed_win":
        return EXECUTION if what.endswith("not seen") else JUDGEMENT
    if kind == "wasted_action":
        return EXECUTION if sure == SURE else JUDGEMENT
    if kind == "missed_disruption" and sure == SURE:
        return HINDSIGHT                                   # called missed by what the winner then did
    return JUDGEMENT


def weighed(x: dict) -> dict:
    return x | dict(sure=MAYBE) if x["what"] in CHANGED else x


def once(found: list[dict]) -> list[dict]:
    """One a place: finds of the same seat and kind that share a row are one, and the surest is kept. One part against another counts once a turn and card:
    a loop asks the same question fifty times."""
    out, met = [], set()
    for x in sorted(found, key=lambda x: x["sure"] != SURE):
        at = {(x["seat"], x["kind"], r) for r in x["rows"]} if x["kind"] != "plan_change" and x["rows"] else {(x["seat"], x["kind"], x["turn"], x["what"], x["card"])}
        if not at & met:
            out.append(x)
        met |= at
    return out


GIVEN = (("cards", ("win piece given up", "win piece exiled", "imprint rock with nothing", "card put on top is shuffled", "wasted_action: card on top shuffled")),
         ("mana", ("ritual with nothing", "wasted_action: ritual, nothing paid", "cast for X = 0", "wasted_action: X = 0")),
         ("answers", ("wheel throws away", "land that is an answer", "our counterspell is aimed at our own", "wrong_target_or_mode: at its own spell")),
         ("life", ("unforced_loss: paid its life down",)))


def given_up(what: str) -> str | None:
    return next((k for k, heads in GIVEN if what.startswith(heads)), None)


# ---------------------------------------------------------------- one game

def of_game(g: dict, seats: dict[str, Seat], q: quality.Game, items: tuple, asked: list[tuple], perf: dict, decks: dict, position: dict[str, int],
            won_round: int | None, winner: str | None) -> dict:
    """{fig: deck -> figure -> [n, of], tags: deck -> figure -> {word: n}, seconds, rules, places, raw}. `raw` is what incidents.py lists of the game."""
    fig: dict = {decks[n]: collections.defaultdict(lambda: [0, 0]) for n in seats}
    tags: dict = {decks[n]: collections.defaultdict(collections.Counter) for n in seats}
    places: list[dict] = []
    found, of = items
    cell, mode = g["cell"], g["mode"]

    def put(name, key, n, of_=0):
        x = fig[decks[name]][key]
        x[0] += n
        x[1] += of_

    def place(name, key, what, turn, rows, sure=SURE, note="", card=None):
        places.append(dict(cell=cell, k=g["k"], seat=position[name], deck=decks[name], mode=mode, figure=key, what=what, card=card, turn=turn, rows=[r for r in rows if r], sure=sure, note=note))

    for name, s in seats.items():
        s.finish()
        d = decks[name]
        put(name, "wins", name == winner, winner is not None)
        put(name, "winning_turn", 0, 0)
        if name == winner:
            put(name, "winning_turn", won_round, 1)
            tags[d]["winning_turn"][str(won_round)] += 1
        for metric in ("win_done", "win_missed", "win_abandoned", "unforced_loss", "wrong_target_or_mode", "payment_failed", "resources", "disruption", "protection", "attempt_protected"):
            if mode != "ia" and metric in quality.NEEDS_OPPONENTS:
                continue
            its = [x for x in found if x["deck"] == d and x["metric"] == metric and x["sure"] == SURE and x["result"] in quality.GOOD.get(metric, (x["result"],))
                   and x["result"] != "target against the reason"]
            n, total = len({x["turn"] for x in its}) if metric == "resources" else len(its), of.get(f"{d}|{metric}", 0)
            put(name, metric, *((total - n, total) if metric in ("wrong_target_or_mode", "payment_failed") else (n, total)))
        certain = {t for t, v in q.available(name).items() if v[0] == SURE and v[2] != "it won"}
        put(name, "discovery", len(certain & set(q.known(name))), len(certain))
        for row, card, meant, took, at in s.named:
            put(name, "target_kept", meant == took, 1)
            if meant != took:
                place(name, "target_kept", "another target than the one first named", s.rows[row - 1]["turn"], [row, at], MAYBE, f"{meant} named, {took} taken", card)
        later = [e for e in q.events if e[1] == "cast" and e[2] == name]
        wanted = [x for x in s.regrets if any(e[3] == x["card"] and e[0] > x["seq"] for e in later)]
        if s.cat is not None:
            put(name, "colour_regret", len(wanted), s.paid)
        for x in wanted:
            place(name, "colour_regret", "a colour spent that a card in hand needed", x["turn"], [x["row"]], MAYBE, f"{x['paid']} paid, {x['card']} {x['cost']} no longer payable, cast later", x["card"])
        put(name, "own_planner", s.own_planner, 1)
        if s.plans or not s.own_planner:
            for key in ("plan_dropped", "fidelity", "gave_way"):
                put(name, key, 0)
        for p in s.plans:
            end = ended(p, q, name, won_round if name == winner else None, s.rows[-1]["i"])
            put(name, "plan_dropped", end == "itself", 1)
            put(name, "fidelity", end == "done", end in ("done", "itself"))
            put(name, "gave_way", p["gave_way"], 1)
            tags[d]["plan_dropped"][end if end != "itself" else reason(p)] += 1
            if end == "itself":
                place(name, "plan_dropped", reason(p), p["turn"], [p["first"], p["last"]], SURE, f"{p['kind']}: {p['name']}; {p['why']}"[:240])
        put(name, "fallback", len(s.fallback), s.relevant)
        for row, turn, why, took in s.fallback:
            tags[d]["fallback"][why] += 1
            place(name, "fallback", why, turn, [row], SURE, f"took {took}")
        put(name, "slow", sum(x > SLOW for x in s.seconds), len(s.seconds))
        put(name, "relevant", s.relevant, 1)
        put(name, "held", s.held, 1)
        spent = (perf.get(str(position[name])) or {}).get("agent_s")
        if spent is not None:
            put(name, "cost", spent, 1)
    if asked is not None:
        questions, missed = unseen(asked, seats)
        for name, n in questions.items():
            put(name, "unseen", 0, n)
        for name, seq, kind, message, row in missed:
            put(name, "unseen", 1)
            tags[decks[name]]["unseen"][kind] += 1
            place(name, "unseen", kind, seats[name].rows[row - 1]["turn"] if row else None, [row], SURE, f"server event {seq}: {message}"[:200])

    own = [x | {"deck": decks[x["deck"]]} for x in incidents.of_game(cell, {position[n]: s.rows for n, s in seats.items() if s.rows}, q.messages)]
    said = incidents.from_items(found, mode)
    names = {position[n]: n for n in seats}
    for x in once([weighed(x) for x in own + said]):
        name, which = names[x["seat"]], side(x["kind"], x["what"], x["sure"])
        if what := given_up(x["what"]):
            put(name, "given_up" if x["sure"] == SURE else "given_up?", 1)
            tags[decks[name]]["given_up"][what] += 1
        if which:
            put(name, which if x["sure"] == SURE or which == HINDSIGHT else which + "?", 1)
            if x["sure"] == SURE:
                tags[decks[name]][which][x["kind"]] += 1
            place(name, which, f"{x['kind']}: {x['what']}", x["turn"], x["rows"], x["sure"], x["note"][:240], x["card"])
    for name, s in seats.items():
        for key in (EXECUTION, JUDGEMENT):
            put(name, key, 0, s.relevant)
            put(name, key + "?", 0, s.relevant)
        for key in ("given_up", "given_up?") + ((HINDSIGHT,) if mode == "ia" else ()):
            put(name, key, 0, 1)
    raw = incidents.beside(own, said)
    return dict(fig={d: {k: v for k, v in f.items()} for d, f in fig.items()}, tags={d: {k: dict(v) for k, v in t.items()} for d, t in tags.items()},
                seconds={decks[n]: [round(x, 4) for x in s.seconds] for n, s in seats.items()}, rules={decks[n]: s.rules for n, s in seats.items()}, places=places, raw=raw)


REASONS = (("engine or payment", quality.MODEL_FAULT), ("no route left", re.compile(r"no (?:route|line) is left")), ("another plan", re.compile(r"still wins this turn")))


def reason(p: dict) -> str:
    if p["end"] == "replaced":
        return "another plan"
    if p["end"] is None:
        return "no word"
    return next((k for k, rx in REASONS if rx.search(p["why"])), "other")


def ended(p: dict, q: quality.Game, name: str, won_round: int | None, last_row: int) -> str:
    """done | opponent | game over | itself."""
    if p["end"] == "done" or won_round == p["turn"]:
        return "done"
    if "opponent interaction" in p["why"] or q.against(dict(name=name, start=p["seq"], end=p["until"])):
        return "opponent"
    return "game over" if p["end"] is None and p["last"] >= last_row else "itself"


# ---------------------------------------------------------------- a round

# key, label, how it is shown, better is, only against opponents, what it counts
RATE, PER100, MEAN, GAME = "n of N", "per 100", "mean", "a game"
FIGURES = (
    ("", "**Results**", None, None, False, ""),
    ("wins", "games won", RATE, 1, False, "finished games of the deck; four decks share a game, so a quarter is even"),
    ("winning_turn", "winning turn, median (turn x wins)", MEAN, -1, False, "the table round of the deck's own wins"),
    ("discovery", "certain wins the pilot recognised", RATE, 1, False, "rounds in which the win audit is certain of a win, if nobody answers, and the pilot's own search or plan said so too"),
    ("win_done", "attempts that won", RATE, 1, False, "quality.py `win_done`; one attempt a seat and round"),
    ("win_missed", "available wins not tried, certain", RATE, -1, False, "quality.py `win_missed`, confirmed ones; a floor"),
    ("unforced_loss", "lost by its own card", RATE, -1, True, "quality.py `unforced_loss`, of its losses"),
    ("", "**Execution**", None, None, False, ""),
    (EXECUTION, "execution errors per 100 relevant decisions", PER100, -1, False, "confirmed; in brackets the number and that a game; `?` is suspected and not in it"),
    ("wrong_target_or_mode", "targets and modes right", RATE, 1, False, "own casts and activations with a target, less those proved wrong (own spell countered, uncounterable spell, mode against the reason); a changed target stands in the next row"),
    ("target_kept", "target as first named", RATE, None, False, "plays whose note names a target that was then offered; a change can be right, and nothing here judges it"),
    ("payment_failed", "payments that went through", RATE, 1, False, "own casts and activations not undone by the engine"),
    ("colour_regret", "colour regret, suspected", RATE, -1, False, "casts in our own turn after which a card in hand lacked a colour that another payment would have left; only if it was cast later"),
    ("fidelity", "plans carried out", RATE, 1, False, "plans begun and not stopped by others, that ran to their last step or won; RogThras's own line planner notes no ends and is not in it"),
    ("plan_dropped", "plans dropped by itself", RATE, -1, False, "plans begun; with what ended the rest. `no word`: steps were left and the notes say nothing"),
    ("fallback", "everything vetoed, fallback answered", RATE, -1, False, "relevant decisions; a payment plan under a veto of the card is not seen"),
    ("unseen", "questions no pilot saw", RATE, -1, False, "server questions with a real choice, left out: payments, priority (the log does not list what could be played) and what the play had already said"),
    ("back", "repaired failures that came back", None, None, False, "ledger entries fixed in this build, with a signature, that match an incident; interactive games only, as incidents.md"),
    ("", "**Judgement**", None, None, False, ""),
    (JUDGEMENT, "errors of judgement per 100 relevant decisions", PER100, -1, False, "confirmed, from what the seat could see; as above"),
    ("disruption", "answers that stopped a win", RATE, 1, True, "quality.py `disruption`, of confirmed moments (hindsight: judged by what the winner then did)"),
    (HINDSIGHT, "answers missed, a game (hindsight)", GAME, -1, True, "judged by what the winner then did, which the seat could not always know; not in the errors of judgement"),
    ("protection", "protection taken when it could be", RATE, 1, True, "quality.py `protection`, of confirmed moments"),
    ("attempt_protected", "attempts protected", RATE, 1, True, "quality.py `attempt_protected`"),
    ("resources", "turns with mana lost or a discard to hand size", RATE, -1, False, "quality.py `resources`, own turns"),
    ("given_up", "given up for nothing, a game", GAME, -1, False, "cards, life, mana and answers; confirmed, `?` suspected, the kinds of both in brackets"),
    ("", "**Time**", None, None, False, ""),
    ("relevant", "relevant decisions a game (steps of committed plans beside)", GAME, None, False, "see the top of scripts/scorecard_v9.py"),
    ("latency", "seconds a decision: median / 95th / slowest", None, None, False, "every answer a pilot computed, trivial ones too; wall time, so other load on the machine counts"),
    ("slow", f"decisions over {SLOW:.0f} s", RATE, -1, False, "of the same answers"),
    ("cost", "thinking time a game, s", GAME, -1, False, "wall time inside the pilot (game.json, `agent_s`); processor time is not measured by anything"),
)
OPPONENTS_ONLY = {f[0] for f in FIGURES if f[4]}


def pairs(games: list[dict], deck: str, key: str) -> list[tuple]:
    """(n, of) of each game in which the deck sat and the figure was measured."""
    return [tuple(g["v9"]["fig"][deck][key]) for g in games if g.get("v9") and key in g["v9"]["fig"].get(deck, {})]


def tally(games: list[dict], back: dict | None = None) -> dict:
    """mode -> deck -> figure -> {n, of, tags?}; a figure nothing measured is the words "not measured"."""
    out: dict = {}
    for mode in sorted({g["mode"] for g in games}):
        mine = [g for g in games if g["mode"] == mode and g.get("v9")]
        for deck in sorted({d for g in games if g["mode"] == mode for d in g.get("decks", [])}):
            e: dict = {"games": sum(deck in g.get("decks", []) for g in games if g["mode"] == mode)}
            keys = [f[0] for f in FIGURES if f[0] and f[0] not in ("latency", "back")] + [EXECUTION + "?", JUDGEMENT + "?", "given_up?", "held", "gave_way"]
            for key in keys:
                got = pairs(mine, deck, key)
                if mode != "ia" and key in OPPONENTS_ONLY:
                    continue
                e[key] = dict(n=round(sum(n for n, _ in got), 2), of=sum(o for _, o in got)) if got else UNMEASURED
                words: collections.Counter = collections.Counter()
                for g in mine:
                    words.update(g["v9"]["tags"].get(deck, {}).get(key) or {})
                if words:
                    e[key]["tags"] = dict(words.most_common())
            if any(n for n, _ in pairs(mine, deck, "own_planner")):          # plans were made that note no end: no plans seen is no zero
                e.update({k: UNMEASURED for k in ("plan_dropped", "fidelity", "gave_way") if e[k] != UNMEASURED and not e[k]["of"]})
            if isinstance(e["winning_turn"], dict):
                turns = [int(t) for t, n in e["winning_turn"].get("tags", {}).items() for _ in range(n)]
                e["winning_turn"]["median"] = statistics.median(turns) if turns else None
            sec = sorted(x for g in mine for x in g["v9"]["seconds"].get(deck, ()))
            e["latency"] = dict(median=round(statistics.median(sec), 3), p95=round(sec[max(0, -(-95 * len(sec) // 100) - 1)], 2), slowest=round(sec[-1], 1), of=len(sec)) if sec else UNMEASURED
            e["back"] = ((back or {}).get(deck) or dict(n=0, of=back["of"], ids={})) if back and mode == "ia" else UNMEASURED
            out.setdefault(mode, {})[deck] = e
    return out


def came_back(games: list[dict], build: str | None, led: dict | None = None, holds=failures.in_build) -> dict | None:
    """deck -> {n, of, ids: {failure: places}}, for the interactive games; `of` is the number of repaired entries that this build holds and a signature can
    recognise. None when the build of the round is not known. The ledger is read as it stands today."""
    if not build:
        return None
    led = led or failures.load()
    known: dict = {}

    def held(commit, b):
        return known[commit] if commit in known else known.setdefault(commit, holds(commit, b))
    fixed = {e["id"] for e in led["failures"] if e.get("signatures") and failures.reopens(e, build, held)}
    out: dict = {"of": len(fixed), "without_signature": sum(not e.get("signatures") and e["status"] == "fixed" for e in led["failures"])}
    found = incidents.merge([x for g in games if g["mode"] == "ia" and g.get("v9") for x in g["v9"]["raw"]], led["failures"])
    for x in found:
        if x["failure"] in fixed:
            e = out.setdefault(x["deck"], dict(n=0, of=len(fixed), ids={}))
            e["ids"].setdefault(x["failure"], []).append(f"{x['cell']} s{x['seat']}" + (f" r{x['rows'][0]}" if x["rows"] else ""))
            e["n"] = len(e["ids"])
    return out


def show(key: str, how, e: dict) -> str:
    x = e.get(key)
    if x is None:
        return "-"
    if x == UNMEASURED:
        return x
    words = ", ".join(f"{k} {n}" for k, n in (x.get("tags") or {}).items())
    beside = e.get(key + "?")
    if key == "latency":
        return f"{x['median']:.2f} / {x['p95']:.1f} / {x['slowest']:.0f} (of {x['of']})"
    if key == "back":
        return f"{x['n']} of {x['of']}" + (f" ({', '.join(f'{k} x{len(v)}' for k, v in x['ids'].items())})" if x["ids"] else "")
    if key == "winning_turn":
        return "no win" if x["median"] is None else f"{x['median']:g} (" + ", ".join(f"{t} x{n}" for t, n in sorted(x["tags"].items(), key=lambda t: int(t[0]))) + ")"
    if how == PER100:
        if not x["of"]:
            return "0 of 0"
        return f"{100 * x['n'] / x['of']:.2f} ({x['n']} of {x['of']}, {x['n'] / e['games']:.2f} a game; {beside['n']}?)"
    if how == GAME:
        text = f"{x['n'] / x['of']:.1f}" if key in ("relevant", "cost") else f"{x['n'] / x['of']:.2f}"
        if key == "relevant":
            text += f" (+{e['held']['n'] / x['of']:.0f})"
        if key == "given_up":
            text += f" ({beside['n']}?" + (f"; {words}" if words else "") + ")"
        return text + (f" of {x['of']} games" if key == "cost" else "")
    text = f"{x['n']} of {x['of']}"
    if x["of"] >= 20:
        text += f", {100 * x['n'] / x['of']:.1f}%"
    return text + (f" ({words})" if words else "")


def markdown(v9: dict, against: dict | None = None, old: str | None = None) -> list[str]:
    out = []
    for mode, decks in v9.items():
        name = {"ia": "interactive", "gf": "goldfish"}.get(mode, mode)
        out += [f"## Scorecard of brief v9: {name} games", "",
                "Confirmed figures; `n?` is suspected and never added. `-`: does not apply without opponents. What each row counts stands at the end.", "",
                "| | " + " | ".join(f"{d} ({e['games']})" for d, e in decks.items()) + " |", "|---|" + "---|" * len(decks)]
        for key, label, how, _better, only, _what in FIGURES:
            if key and (mode == "ia" or not only):
                out.append(f"| {label} | " + " | ".join(show(key, how, e) for e in decks.values()) + " |")
            elif not key:
                out.append(f"| {label} |" + " |" * len(decks))
        out.append("")
        if got := (against or {}).get(mode):
            out += versus(got, old, name)
    return out


def definitions() -> list[str]:
    return ["## What the scorecard of brief v9 counts", "", "| row | what it counts |", "|---|---|"] + [f"| {f[1]} | {f[5]} |" for f in FIGURES if f[0]] + [
        "", "A decision is relevant when a pilot had two or more different legal answers, the harness did not answer it, and it was no step of a committed plan. "
        "Execution errors have one right answer whatever the strategy; errors of judgement choose among things that all work. Each place is in scorecard.jsonl, each rule in rules.csv.", ""]


# ---------------------------------------------------------------- two rounds

SHUFFLES, CARRIED, HINT = 1000, 0.01, 0.05


def weigh(a: list[tuple], b: list[tuple], seed: int = 9) -> dict | None:
    """Two rounds' (n, of) by game: both rates, and how often games dealt at random to the two rounds differ as much. The game is the unit, because what happens inside one
    hangs together. `need`: about how many games a deck and round would show a difference of this size four times in five."""
    def rate(x):
        of = sum(o for _, o in x)
        return sum(n for n, _ in x) / of if of else None
    before, now = rate(a), rate(b)
    if before is None or now is None:
        return None
    gap, both, rnd, far, spread = now - before, a + b, random.Random(seed), 0, []
    if not gap:
        return dict(before=before, now=now, p=1.0, need=None)
    for _ in range(SHUFFLES):
        rnd.shuffle(both)
        x, y = rate(both[:len(a)]), rate(both[len(a):])
        if x is None or y is None:
            continue
        spread.append(y - x)
        far += abs(y - x) >= abs(gap) - 1e-12
    if len(spread) < SHUFFLES // 2:
        return dict(before=before, now=now, p=1.0, need=None)
    size = 2 / (1 / len(a) + 1 / len(b))
    return dict(before=before, now=now, p=(far + 1) / (len(spread) + 1), need=round(size * (2.8 * statistics.pstdev(spread) / abs(gap)) ** 2))


def compare(new: list[dict], old: list[dict]) -> dict:
    """mode -> deck -> [{figure, label, before, now, better, verdict, games, need}], the figures that moved; the same decks and mode in both rounds."""
    out: dict = {}
    for mode in sorted({g["mode"] for g in new} & {g["mode"] for g in old}):
        a, b = ([g for g in games if g["mode"] == mode] for games in (old, new))
        for deck in sorted({d for g in a for d in g.get("decks", [])} & {d for g in b for d in g.get("decks", [])}):
            rows = []
            for key, label, how, better, only, _what in FIGURES:
                if not better or only and mode != "ia":
                    continue
                x, y = pairs(a, deck, key), pairs(b, deck, key)
                got = weigh(x, y) if x and y else None
                if got is None:
                    rows.append(dict(figure=key, label=label, verdict=UNMEASURED))
                    continue
                change = "same" if got["now"] == got["before"] else "better" if (got["now"] > got["before"]) == (better > 0) else "worse"
                sure = "yes" if got["p"] <= CARRIED else "hint" if got["p"] <= HINT else "no"
                rows.append(dict(figure=key, label="winning turn, mean" if key == "winning_turn" else label, how=how, change=change, verdict=sure if change != "same" else "-", games=[len(x), len(y)], **got))
            out.setdefault(mode, {})[deck] = rows
    return out


def versus(decks: dict, old: str | None, name: str) -> list[str]:
    def number(r, v):
        small = 0 < min(r["before"], r["now"], abs(r["now"] - r["before"])) < 0.001 or 0 < max(r["before"], r["now"]) < 0.01
        return (f"{100 * v:.2f}%" if small else f"{100 * v:.1f}%") if r["how"] == RATE else f"{100 * v:.2f}" if r["how"] == PER100 else f"{v:.2f}"
    tried = sum(r["verdict"] in ("yes", "hint", "no") for rows in decks.values() for r in rows)
    out = [f"### Against {old}, {name} games: better or worse, and whether the games can carry it", "",
           f"`yes`: such a gap comes by chance in 1 of 100 comparisons or fewer; `hint`: in 5 of 100. {tried} comparisons are made, so about {tried * CARRIED:.0f} `yes` and "
           f"{tried * HINT:.0f} `hint` or more are to be expected from chance alone. Whole games are compared, not single decisions; shared deals are not paired. "
           "`needed`: about the games a deck and round that a gap of this size takes. Seconds also depend on what else the machine did.", "",
           "| deck | figure | before | now | change | carried | games | needed |", "|---|---|---|---|---|---|---|---|"]
    for deck, rows in decks.items():
        moved = [r for r in rows if r.get("change") in ("better", "worse")]
        for r in sorted(moved, key=lambda r: r["p"]):
            out.append(f"| {deck} | {r['label']} | {number(r, r['before'])} | {number(r, r['now'])} | {r['change']} | {r['verdict']} | {r['games'][0]}, {r['games'][1]} | {r['need']} |")
        silent = [r["label"] for r in rows if r["verdict"] == UNMEASURED]
        if silent:
            out.append(f"| {deck} | not measured in one of them: {'; '.join(silent)} | | | | | | |")
    return out + [""]


# ---------------------------------------------------------------- the rules

def _texts(node) -> list[list]:
    """The texts an expression can be, each a list of constant pieces and None for what is filled in."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [[node.value]]
    if isinstance(node, ast.JoinedStr):
        return [[v.value if isinstance(v, ast.Constant) else None for v in node.values]]
    if isinstance(node, ast.IfExp):
        return _texts(node.body) + _texts(node.orelse)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return [a + b for a in _texts(node.left) or [[None]] for b in _texts(node.right) or [[None]]][:8]
    return []


def _pattern(pieces: list) -> str | None:
    """A regular expression for the start of a reason; None when too little of it is fixed."""
    out, fixed = "", 0
    for p in pieces:
        if p is None:
            out += ".*?"
            continue
        p = re.sub(r"\d+(?:\.\d+)?", "#", re.sub(r"\s+", " ", p))[:60 - fixed]
        out, fixed = out + re.escape(p), fixed + len(p.strip())
        if fixed >= 40:
            break
    return out if fixed >= 8 else None


def sources(build: str | None, root: Path = ROOT) -> dict[str, str]:
    """path -> text of the pilots' code as the round played it (git), or as it is here when git does not have that commit."""
    if build:
        got = subprocess.run(["git", "archive", build, "commander_lab/agents"], cwd=root, capture_output=True)
        if got.returncode == 0:
            with tarfile.open(fileobj=io.BytesIO(got.stdout)) as tar:
                return {m.name: tar.extractfile(m).read().decode("utf-8") for m in tar if m.name.endswith(".py")}
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in sorted((root / "commander_lab/agents").rglob("*.py"))}


def written(files: dict[str, str]) -> list[tuple[str, str, str]]:
    """[(pattern, text, file:line)] of the reasons written out in a recommendation of the code (`rec(...)`, `Recommendation(...)`); a reason made elsewhere and passed
    in a variable is not found."""
    out = {}
    for path, text in files.items():
        try:
            tree = ast.parse(text)
        except SyntaxError:                                     # being edited at this moment
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and (getattr(node.func, "attr", None) or getattr(node.func, "id", None)) in ("rec", "Recommendation"):
                for arg in [*node.args[2:], *(k.value for k in node.keywords if k.arg == "reason")]:
                    for pieces in _texts(arg):
                        if rx := _pattern(pieces):
                            out.setdefault(rx, ("".join("~" if p is None else p for p in pieces)[:120], f"{path}:{node.lineno}"))
    return [(rx, *v) for rx, v in out.items()]


def rule_rows(games: list[dict], rules: list[tuple[str, str, str]]) -> list[dict]:
    """One row a mode, level, part, specialist and rule: how often it decided, stood behind the answer another rule led, or vetoed; and the rules of the code that did none of it."""
    ready = [(re.compile(rx), text, where) for rx, text, where in rules]
    fixed: dict = collections.defaultdict(list)                  # by the first characters, where they are fixed
    for x in ready:
        fixed[re.sub(r"\\(.)", r"\1", x[0].pattern)[:4] if not x[0].pattern.startswith(".*?") and "\\" not in x[0].pattern[:8] and ".*?" not in x[0].pattern[:6] else None].append(x)
    met: dict = {}

    def rule(reason: str) -> tuple[str, str]:
        if reason not in met:
            hits = [x for x in fixed.get(reason[:4], []) + fixed[None] if x[0].match(reason)]
            best = max(hits, key=lambda x: len(x[0].pattern), default=None)
            met[reason] = (best[1], best[2]) if best else (" ".join(re.split(r"[:;(]", reason)[0].split()[:5]), "")
        return met[reason]
    rows: dict = {}
    fired = collections.defaultdict(set)
    modes, decks = sorted({g["mode"] for g in games}), sorted({d for g in games for d in g.get("decks", [])})
    for g in games:
        for deck, counts in ((g.get("v9") or {}).get("rules") or {}).items():
            for (role, level, part, who, why), n in counts.items():
                text, where = rule(why)
                fired[g["mode"]].add((text, where))
                e = rows.setdefault((g["mode"], level, part, who, text, where), collections.Counter())
                e[role] += n
                if role == "decided":
                    e[deck] += n
    def line(key, e):
        return dict(mode=key[0], level="" if key[1] is None else key[1], part=key[2], specialist=key[3], rule=key[4], decided=e["decided"], supported=e["supported"], vetoed=e["vetoed"],
                    **{d: e[d] for d in decks}, source=key[5])
    out = [line(k, e) for k, e in sorted(rows.items(), key=lambda t: (t[0][0], -t[1]["decided"], -t[1]["vetoed"], str(t[0])))]
    for mode in modes:
        out += [line((mode, None, "", "", text, where), collections.Counter()) for _rx, text, where in sorted(ready, key=lambda x: x[2]) if (text, where) not in fired[mode]]
    return out


def write(out: Path, games: list[dict], build: str | None) -> None:
    """scorecard.jsonl (every place behind a figure) and rules.csv."""
    with open(out / "scorecard.jsonl", "w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for g in games for x in (g.get("v9") or {}).get("places", ()))
    rows = rule_rows(games, written(sources(build)))
    with open(out / "rules.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["rule"])
        w.writeheader()
        w.writerows(rows)


def catalogue_of(cats: dict, commander: str | None):
    return cats.get(win_audit.deck_of(commander))
