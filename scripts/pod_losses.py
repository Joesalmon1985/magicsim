"""Pod loss causes (brief strategy-planner-pods-v1, phase 4): for every deck that lost a pod game, why.

    .\\.venv\\Scripts\\python.exe scripts\\pod_losses.py runs\\pod-r1 [--out runs\\pod-r1-losses.md]

Needs "full" recording (decision rows with rationale and plan). Each loss is put in one class, from the loser's own
decision records and the game record:

- stalled: the game ended with no winner (time-out, turn limit)
- self-inflicted: the loser was eliminated on its own turn with its library empty, or lost life to its own effects
  to 0 (read from its last observation)
- answer not used: on the winner's final turn the loser's strategy layer saw a win on the stack, an answer was
  castable, and the loser did not counter it (wrong strategy or a bad pick)
- answered, still lost: the loser countered the threat and the winner won anyway (protection, a second threat)
- no answer castable: the threat was seen on the stack and nothing in hand could stop it
- not seen: the winner won without the loser's strategy layer ever seeing a win on the stack (combat, a line not in
  data/cedh/lines.toml, a win through abilities) or the loser had no strategy layer
- combat lethal: the loser's last life loss before it lost was combat damage (read from the engine's game log,
  `privileged/server_game_events.jsonl`: an analysis input, never seen by a seat). The detail names the attacker,
  the number of creatures, and whether the loser's strategy layer saw lethal combat and had an answer castable
- eliminated earlier: the loser was eliminated before the winner's final turn, not by itself or by combat

Only recorded facts are used; nothing is inferred about hidden cards.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

COUNTER_NAMES = {"Force of Will", "Pact of Negation", "Mindbreak Trap", "Force of Negation", "Fierce Guardianship",
                 "Swan Song", "Flusterstorm", "Dispel", "Mental Misstep", "Red Elemental Blast",
                 "An Offer You Can't Refuse", "Mana Drain", "Counterspell"}


def rows(d: Path, seat: int) -> list[dict]:
    f = d / "decisions" / f"seat{seat}.jsonl"
    if not f.exists():
        return []
    return [json.loads(line) for line in f.open(encoding="utf-8")]


def me_obs(r: dict) -> dict:
    return next((p for p in (r.get("observation") or {}).get("board") or [] if p.get("is_you")), {})


def chosen_name(r: dict) -> str:
    ch = str((r.get("decision") or {}).get("choice", ""))
    return next((str(c.get("name")) for c in (r.get("legal") or {}).get("choices") or [] if str(c.get("id")) == ch), "")


def strategy_of(r: dict) -> dict | None:
    try:
        return (json.loads(r.get("plan") or "{}") or {}).get("strategy")
    except (TypeError, ValueError):
        return None


def winner_line(win_rows: list[dict]) -> str:
    """The winner's last few non-pass rationales: how it won, as its own pilot recorded it."""
    out = []
    for r in reversed(win_rows):
        if r.get("is_pass"):
            continue
        nm = chosen_name(r)
        if nm:
            out.append(nm)
        if len(out) >= 4:
            break
    return " <- ".join(out)


def deaths(d: Path) -> dict[str, dict]:
    """Per eliminated player, from the engine's game log: the turn, and whether its last life loss was combat."""
    f = d / "privileged" / "server_game_events.jsonl"
    if not f.exists():
        return {}
    out: dict[str, dict] = {}
    last_loss: dict[str, str] = {}
    attack: dict[str, tuple[str, str]] = {}
    last_reason: dict[str, str] = {}
    pact_turn: dict[str, int] = {}
    lib_src: dict[str, Counter] = defaultdict(Counter)    # where each player's library went, by source card
    casts: dict[str, list] = defaultdict(list)            # each player's cast and activate lines
    oracle_answer: dict[int, str] = {}                    # a spell aimed at a Thassa's Oracle trigger, by turn
    turn = 0
    for line in f.open(encoding="utf-8"):
        e = json.loads(line)
        turn = (e.get("state") or {}).get("turn") or turn
        m = str(e.get("message") or "")
        if e.get("type") != "game_action":
            continue
        if " attacks " in m and " with " in m:
            who, rest = m.split(" attacks ", 1)
            target, n = rest.split(" with ", 1)
            attack[target.strip()] = (who.strip(), n.strip())
        if " loses " in m and " life" in m:
            last_loss[m.split(" loses ", 1)[0].strip()] = (turn, m)
        if " lost the game due " in m:
            last_reason[m.split(" lost the game")[0].strip()] = m
        if " from library " in m and "(source: " in m:
            owner = m.split(" ", 1)[0].strip()
            src = m.split("(source: ", 1)[1].split(" [")[0].strip()
            lib_src[owner][src] += 1
        if " casts " in m or " activates" in m:
            casts[m.split(" ", 1)[0].strip()].append(m)
        if " casts " in m and "targeting stack ability" in m and "your devotion to blue" in m:
            oracle_answer[turn] = m.split(" casts ")[1].split(" [")[0]
        if "Ability triggers: Pact of Negation" in m:
            pact_turn[m.split(" - ", 1)[0].strip()] = turn
        if m.endswith("has lost the game.") or " lost the game" in m:
            who = m.split(" lost the game")[0].split(" has")[0].strip()
            if who in out:
                continue
            if pact_turn.get(who) == turn and not (last_loss.get(who, (-1, ""))[0] == turn):
                out[who] = {"turn": turn, "combat": False, "attacker": None, "last_loss": "", "pact": True}
                continue
            lt, lm = last_loss.get(who, (-1, ""))
            # combat only when the last life loss came this turn and the death was for life ('life is 0 or less')
            why = m + last_reason.get(who, "")
            # a death with no reason logged ('has lost the game.') after combat damage this turn counts as combat
            out[who] = {"turn": turn, "combat": lt == turn and " at combat " in lm and ("life is 0" in why or " due " not in why),
                        "attacker": attack.get(who), "last_loss": lm, "decked": "empty library" in why}
            if out[who]["decked"] and lib_src.get(who):
                src, n = lib_src[who].most_common(1)[0]
                out[who]["mill_source"] = src
                out[who]["milled"] = not any(src in c and "Commandeer" not in c for c in casts.get(who, []))
                out[who]["stolen"] = any(src in c and "Commandeer" in c for c in casts.get(who, []))
                # the answer comes on the attempt's turn; the decking at the next draw, a turn or more later
                recent = [k for k in oracle_answer if turn - 4 <= k <= turn]
                out[who]["oracle_answered"] = oracle_answer[max(recent)] if recent else None
    for who, (lt, lm) in last_loss.items():
        # the game ended in one combat: the last players' deaths are not logged, only their combat damage
        if who not in out and lt == turn and " at combat " in lm:
            out[who] = {"turn": turn, "combat": True, "attacker": attack.get(who), "last_loss": lm}
    return out


def winning_rows(rs: list[dict], winner: str) -> list[dict]:
    """Rows with one of the winner's win pieces on the stack (Thassa's Oracle, Consultation, a line's piece)."""
    from commander_lab.agents.csi.strategy import LIBRARY_EXILERS, ORACLE, combo_lines
    names = {ORACLE, *LIBRARY_EXILERS} | {p for _i, pc, _o in combo_lines() for p in pc}
    return [r for r in rs if any(str(x.get("owner") or x.get("controller") or "") == winner and
                                 str(x.get("name")) in names for x in (r.get("observation") or {}).get("stack") or [])]


def deck_of(seat_name: str) -> str:
    """The deck of a seat: a duplicated deck's second seat is <Deck>2 (scripts/pod_round.py)."""
    return re.sub(r"\d+$", "", seat_name)


HUMANS = {"Joe"}                      # human seats in play games: their losses are not attributed to a pilot
COMBAT_ANSWERS = {"Chain of Vapor", "Snapback", "Otawara, Soaring City", "Cyclonic Rift", "Pongify", "Dismember",
                  "Abrupt Decay", "Assassin's Trophy", "Swords to Plowshares", "Path to Exile", "Rapid Hybridization"}
ENGINE_ABORTS = ("step not offered", "payment or engine refused")
EXEC = {"stop_win": "disrupt"}        # round 1's name for the disrupt executioner


def _line_pieces() -> set[str]:
    from commander_lab.agents.csi.strategy import LIBRARY_EXILERS, ORACLE, combo_lines
    return {ORACLE, *LIBRARY_EXILERS} | {p for _i, pc, _o in combo_lines() for p in pc}


def wins_now(spell: str, battlefield: set[str]) -> bool:
    """Our spell wins or completes a known line with the other pieces on our battlefield."""
    from commander_lab.agents.csi.strategy import LIBRARY_EXILERS, ORACLE, combo_lines
    if spell == ORACLE or (spell in LIBRARY_EXILERS and ORACLE in battlefield):
        return True
    return any(spell in pc and len(pc) >= 2 and all(p in battlefield for p in pc if p != spell)
               for _i, pc, _o in combo_lines())


FREE_COUNTERS = {"Pact of Negation", "Force of Will", "Force of Negation", "Fierce Guardianship", "Mental Misstep",
                 "Mindbreak Trap", "Deflecting Swat"}


def protect_misses(rs: list[dict], name: str) -> list[dict]:
    """Rows where one of our line's spells was under an opposing counter (the observation's stack is top first), a
    counter was castable, and the pilot cast none."""
    pieces = _line_pieces()
    out = []
    for r in rs:
        st = (r.get("observation") or {}).get("stack") or []
        if len(st) < 2 or r.get("decision_type") != "GAME_SELECT":
            continue
        bf = {str(c.get("name")) for c in me_obs(r).get("battlefield") or []}
        ours = [i for i, it in enumerate(st) if it.get("owner") == name and str(it.get("name")) in pieces
                and wins_now(str(it.get("name")), bf)]
        theirs = [i for i, it in enumerate(st) if it.get("owner") not in (None, name) and str(it.get("name")) in COUNTER_NAMES]
        if not ours or not any(i < ours[0] for i in theirs):
            continue
        castable = {str(c.get("name")) for c in (r.get("legal") or {}).get("choices") or []
                    if c.get("action") == "cast" and str(c.get("name")) in COUNTER_NAMES}
        if castable and chosen_name(r) not in COUNTER_NAMES:
            out.append(r)
    return out


def attribute(x: dict, rs: list[dict], agent: dict, final_turn: int) -> tuple[str, str, str]:
    """(executioner, verdict, why) for one loss (brief addendum point 3). Verdicts: misplay (the right executioner
    was selected, or had to act, and missed or misplayed: a competence problem), selection (another executioner was
    selected when this one was needed: a weight or selector problem), outmatched (no executioner of this deck could
    have stopped it from what the seat held), stalled."""
    cause = x["cause"]
    if cause == "stalled":
        return "-", "stalled", ""
    wm = win_mode_outcome(rs)
    if wm and cause != "self-inflicted":
        return "win", "selection", wm
    if cause == "self-inflicted" and "Pact of Negation" in x["detail"]:
        pact = [r for r in rs if chosen_name(r) == "Pact of Negation"]
        st = strategy_of(pact[-1]) if pact else None
        if st and st.get("name") in ("stop_win", "disrupt"):
            return "disrupt", "outmatched", "Pact of Negation stopped a win (" + str(st.get("reason"))[:80] + "); its upkeep could not be paid"
        return "disrupt", "misplay", "Pact of Negation cast with its upkeep unpayable, not to stop a win"
    if cause == "self-inflicted":
        last = next((strategy_of(r) for r in reversed(rs) if strategy_of(r)), None) or {}
        return EXEC.get(last.get("name"), last.get("name") or "win"), "misplay", x["detail"]
    tp = ((agent or {}).get("csi") or {}).get("turn_plans") or {}
    aborts = {k: v for k, v in (tp.get("aborted") or {}).items() if any(a in k for a in ENGINE_ABORTS)}
    if aborts:
        return "win", "misplay", "verified win dropped: " + ", ".join(f"{k} x{v}" for k, v in aborts.items())
    miss = protect_misses(rs, x["deck"])
    if miss:
        return "protect", "misplay", f"our win countered with a counter castable (turn {miss[-1].get('turn')})"
    if cause == "answer not used":
        return "disrupt", "misplay" if "disrupt" in x["detail"] or "stop a win" in x["detail"] else "selection", x["detail"]
    if cause == "answered, still lost":
        if "our Oracle win was answered" in x["detail"]:
            # the speed / protected decision's risk came true: no win mode was offered (no shield castable)
            return "protect", "outmatched", x["detail"] + " (went unprotected: no shield castable)"
        return "disrupt", "outmatched", x["detail"]
    fin = [r for r in rs if (r.get("turn") or 0) == final_turn]
    from commander_lab.agents.csi.strategy import SHIELDS
    for r in reversed(fin or rs[-3:]):
        wb = next((o for o in (r.get("observation") or {}).get("board") or [] if o.get("name") == x["winner"]), {})
        sh = sorted({str(c.get("name")) for c in wb.get("battlefield") or []} & SHIELDS)
        if sh and cause in ("no answer castable", "not seen"):
            return "disrupt", "outmatched", f"{x['winner']}'s {sh[0]}: no spells on their turn (answer it a turn earlier)"
    hand = {str(h.get("name")) for h in me_obs(fin[-1] if fin else (rs[-1] if rs else {})).get("hand") or []}
    if cause == "no answer castable":
        held = sorted((hand & COUNTER_NAMES) - FREE_COUNTERS)
        if held:
            return "conserve", "selection", f"held {', '.join(held)} with no mana to cast it: development over conserve"
        free = sorted(hand & FREE_COUNTERS)
        return "disrupt", "outmatched", (f"held {', '.join(free)} but the engine never offered it (its alternative "
                                         "cost unpayable, or the win came through an ability)" if free else "no answer in hand")
    if cause == "combat lethal":
        if "answer used" in x["detail"]:
            return "disrupt", "outmatched", x["detail"]
        dturn = (rs[-1].get("turn") or 0) if rs else 0
        lethal = [r for r in rs if (r.get("turn") or 0) == dturn and (r.get("observation") or {}).get("combat")]
        castable = {str(c.get("name")) for r in lethal for c in (r.get("legal") or {}).get("choices") or []
                    if str(c.get("name")) in COMBAT_ANSWERS and c.get("action") in ("cast", "activate")}
        if castable:
            return "disrupt", "misplay", f"lethal attack with {', '.join(sorted(castable))} castable"
        held = sorted(hand & COMBAT_ANSWERS)
        if held:
            return "conserve", "selection", f"held {', '.join(held)} with no way to cast it in combat"
        return "disrupt", "outmatched", "no answer to the attack in hand"
    if cause == "not seen":
        if "Ability" in str(x.get("how") or ""):
            return "disrupt", "outmatched", "a win through activated or triggered abilities (no counter in these decks hits them)"
        return "disrupt", "misplay", "a win the strategy layer has no rule for: " + x["detail"]
    return "disrupt", "outmatched", x["detail"]


def classify(d: Path) -> list[dict]:
    g = json.loads((d / "game.json").read_text(encoding="utf-8"))
    seats = {s["name"]: s["seat"] for s in g["seats"]}
    winner = g.get("winner")
    out = []
    if g.get("status") != "completed" or not winner:
        for name in seats:
            out.append({"game": d.name, "deck": name, "winner": "-", "cause": "stalled",
                        "detail": f"{g.get('status')} {g.get('termination_reason')}"})
        return out
    win_rows = rows(d, seats[winner])
    if win_rows:
        final_turn = max((r.get("turn") or 0) for r in win_rows)
    else:
        # a human winner records no decisions (Joe's play games): the last turn any AI seat saw
        final_turn = max(((r.get("turn") or 0) for n, s in seats.items() for r in rows(d, s)), default=0)
    how = winner_line(win_rows)
    dead = deaths(d)
    for name, seat in seats.items():
        if name == winner or name in HUMANS:
            continue
        rs = rows(d, seat)
        info = dead.get(name) or {}
        if info.get("decked"):
            src = info.get("mill_source") or "draws"
            if info.get("oracle_answered") and not info.get("milled"):
                out.append({"game": d.name, "deck": name, "winner": winner, "cause": "answered, still lost",
                            "detail": f"our Oracle win was answered: {info['oracle_answered']} countered the Oracle "
                                      f"trigger after {src} had exiled the library", "how": how})
            elif info.get("stolen"):
                out.append({"game": d.name, "deck": name, "winner": winner, "cause": "no answer castable",
                            "detail": f"Commandeer took the winner's {src} to stop a win; it exiled our library", "how": how})
            elif info.get("milled"):
                out.append({"game": d.name, "deck": name, "winner": winner, "cause": "no answer castable",
                            "detail": f"milled out by an opponent's {src}", "how": how})
            else:
                out.append({"game": d.name, "deck": name, "winner": winner, "cause": "self-inflicted",
                            "detail": f"drew from an empty library (most of it went to its own {src})", "how": how})
            continue
        if info.get("pact"):
            out.append({"game": d.name, "deck": name, "winner": winner, "cause": "self-inflicted",
                        "detail": "Pact of Negation's upkeep cost not paid", "how": how})
            continue
        if info.get("combat") and rs:
            dturn = rs[-1].get("turn") or 0      # decision rows count rounds; the game log counts every turn
            seen = [strategy_of(r) for r in rs if (r.get("turn") or 0) == dturn]
            seen = [s for s in seen if s and s.get("name") in ("stop_win", "disrupt") and "combat" in str(s.get("reason"))]
            used = [r for r in rs if (r.get("turn") or 0) == dturn and "stop a win" in str(r.get("rationale"))
                    and "attack" in str(r.get("rationale"))]
            who, n = info.get("attacker") or ("?", "?")
            detail = f"round {dturn}: {who} attacked with {n}"
            if used:
                detail += "; answer used"
            elif seen:
                detail += "; lethal seen: " + str(seen[-1].get("reason"))[-80:]
            else:
                detail += "; lethal not seen by the strategy layer"
            out.append({"game": d.name, "deck": name, "winner": winner, "cause": "combat lethal", "detail": detail,
                        "how": how})
            continue
        if not rs:
            out.append({"game": d.name, "deck": name, "winner": winner, "cause": "not seen", "detail": "no records"})
            continue
        last = rs[-1]
        mo = me_obs(last)
        last_turn = last.get("turn") or 0
        lib = mo.get("library_size")
        life = mo.get("life")
        own_turn = last.get("active_player") == name
        if last_turn < final_turn:
            if own_turn and (lib == 0 or (life is not None and life <= 0)):
                cause, detail = "self-inflicted", f"turn {last_turn}: library {lib}, life {life} on its own turn"
            elif own_turn and lib is not None and lib <= 1:
                cause, detail = "self-inflicted", f"turn {last_turn}: library {lib} on its own turn"
            else:
                cause, detail = "eliminated earlier", f"turn {last_turn} (winner's final turn {final_turn}); life {life}, library {lib}"
            out.append({"game": d.name, "deck": name, "winner": winner, "cause": cause, "detail": detail, "how": how})
            continue
        fin = [r for r in rs if (r.get("turn") or 0) == final_turn]
        stops = [(r, strategy_of(r)) for r in fin]
        stops = [(r, s) for r, s in stops if s and s.get("name") in ("stop_win", "disrupt")]
        countered = [r for r, _s in stops if chosen_name(r) in COUNTER_NAMES]
        castable = [(r, s) for r, s in stops if s.get("expert") in ("stop_win", "stack")]
        if countered:
            cause = "answered, still lost"
            detail = f"countered with {', '.join(sorted({chosen_name(r) for r in countered}))}; threat: {stops[0][1]['reason'][:120]}"
        elif castable:
            r, s = castable[0]
            cause = "answer not used"
            detail = f"{s['reason'][:140]}; chose {chosen_name(r) or (r.get('decision') or {})}"
        elif stops:
            cause = "no answer castable"
            detail = stops[0][1]["reason"][:160]
        elif winning_rows(fin, winner) and all(not (r.get("legal") or {}).get("choices")
                                               for r in winning_rows(fin, winner)):
            # the winner's spells were on the stack and the engine offered the loser no play at all
            cause = "no answer castable"
            detail = "nothing castable while the winner's spells were on the stack (the engine offered no plays)"
        elif not (held_counters(rs[-1]) if rs else set()):
            cause = "no answer castable"
            detail = "no answer in hand when the winner won"
        else:
            has_layer = any(strategy_of(r) for r in rs)
            cause = "not seen"
            detail = "no win seen on the stack on the winner's final turn" if has_layer else "no strategy layer"
        out.append({"game": d.name, "deck": name, "winner": winner, "cause": cause, "detail": detail, "how": how})
    agents = json.loads((d / "agents.json").read_text(encoding="utf-8")) if (d / "agents.json").exists() else {}
    for x in out:
        seat = seats.get(x["deck"])
        x["executioner"], x["verdict"], x["why"] = attribute(x, rows(d, seat) if seat is not None else [],
                                                             agents.get(str(seat)) or {}, final_turn)
    return out


def win_mode_outcome(rs: list[dict]) -> str:
    """Speed or protected win (Joe, 17 Dec 21:50): the loss read against the last win mode chosen. 'went unprotected
    and was answered': a speed plan dropped for an opposing counterspell. 'waited for protection and was beaten':
    a wait plan, and the game lost before our next turn."""
    last = ""
    last_turn = 0
    for r in rs:
        p = r.get("plan") or {}
        if isinstance(p, str):
            try:
                p = json.loads(p)
            except ValueError:
                p = {}
        ev = str(((p if isinstance(p, dict) else {}).get("turn_plan") or {}).get("event") or "")
        m = re.search(r"\[(speed|protected|wait) r=([0-9.]+)", ev)
        if m:
            last, last_turn = ev, r.get("turn") or 0
    if not last:
        return ""
    mode, risk = re.search(r"\[(speed|protected|wait) r=([0-9.]+)", last).groups()
    final = max((r.get("turn") or 0) for r in rs)
    if mode == "speed" and "abandoned: opponent interaction" in last:
        return f"went unprotected (speed, answer risk {risk}) and was answered"
    if mode == "wait" and final <= last_turn + 1:
        return f"waited for protection (answer risk {risk}) and was beaten before the win"
    return ""


def held_counters(r: dict) -> set[str]:
    me = next((o for o in (r.get("observation") or {}).get("board") or [] if o.get("is_you")), {})
    return {str(c.get("name")) for c in me.get("hand") or []} & COUNTER_NAMES


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="run folders (pod rounds, or Joe's play-* folders: read only)")
    ap.add_argument("--out")
    a = ap.parse_args()
    run = Path(a.runs[0])
    losses = []
    for r in a.runs:
        for d in sorted(Path(r).glob("20[0-9][0-9]*")):
            if (d / "game.json").exists() and json.loads((d / "game.json").read_text(encoding="utf-8")).get("finished_at"):
                losses.extend(classify(d))
    by = defaultdict(Counter)
    for x in losses:
        by[deck_of(x["deck"])][x["cause"]] += 1
    causes = ["self-inflicted", "answer not used", "answered, still lost", "no answer castable", "combat lethal",
              "not seen", "eliminated earlier", "stalled"]
    lines = [f"# Loss causes: {run.name}", "", "| Deck | " + " | ".join(causes) + " | Losses |",
             "|---|" + "---|" * (len(causes) + 1)]
    for deck in sorted(by):
        lines.append(f"| {deck} | " + " | ".join(str(by[deck][c]) for c in causes) + f" | {sum(by[deck].values())} |")
    verdicts = ["misplay", "selection", "outmatched", "stalled"]
    vd = defaultdict(Counter)
    ve = defaultdict(Counter)
    for x in losses:
        vd[deck_of(x["deck"])][x.get("verdict", "-")] += 1
        ve[(deck_of(x["deck"]), x.get("executioner", "-"))][x.get("verdict", "-")] += 1
    lines += ["", "## Selection versus misplay", "",
              "misplay: the right executioner was selected (or had to act) and missed or misplayed (competence); "
              "selection: another executioner was selected when this one was needed (weights); outmatched: nothing "
              "the seat held could have stopped it.", "",
              "| Deck | " + " | ".join(verdicts) + " |", "|---|" + "---|" * len(verdicts)]
    for deck in sorted(vd):
        lines.append(f"| {deck} | " + " | ".join(str(vd[deck][v]) for v in verdicts) + " |")
    lines += ["", "| Deck | Executioner | misplay | selection | outmatched |", "|---|---|---|---|---|"]
    for (deck, ex) in sorted(ve):
        c = ve[(deck, ex)]
        if not (c["misplay"] or c["selection"] or c["outmatched"]):
            continue
        lines.append(f"| {deck} | {ex} | {c['misplay']} | {c['selection']} | {c['outmatched']} |")
    lines += ["", "| Game | Deck | Winner | Cause | Executioner | Verdict | Detail | Winner's last plays |",
              "|---|---|---|---|---|---|---|---|"]
    for x in losses:
        lines.append(f"| {x['game'][-9:]} | {x['deck']} | {x['winner']} | {x['cause']} | {x.get('executioner', '')} | "
                     f"{x.get('verdict', '')} | {x.get('why') or x['detail']} | {x.get('how', '')} |")
    text = "\n".join(lines) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
