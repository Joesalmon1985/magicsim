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
        if m.endswith("has lost the game.") or " lost the game" in m:
            who = m.split(" lost the game")[0].split(" has")[0].strip()
            if who in out:
                continue
            lt, lm = last_loss.get(who, (-1, ""))
            # combat only when the last life loss came this turn and the death was for life ('life is 0 or less')
            out[who] = {"turn": turn, "combat": lt == turn and " at combat " in lm and "life is 0" in m + last_reason.get(who, ""),
                        "attacker": attack.get(who), "last_loss": lm}
    return out


def winning_rows(rs: list[dict], winner: str) -> list[dict]:
    """Rows with one of the winner's win pieces on the stack (Thassa's Oracle, Consultation, a line's piece)."""
    from commander_lab.agents.csi.strategy import LIBRARY_EXILERS, ORACLE, combo_lines
    names = {ORACLE, *LIBRARY_EXILERS} | {p for _i, pc, _o in combo_lines() for p in pc}
    return [r for r in rs if any(str(x.get("owner") or x.get("controller") or "") == winner and
                                 str(x.get("name")) in names for x in (r.get("observation") or {}).get("stack") or [])]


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
    final_turn = max((r.get("turn") or 0) for r in win_rows) if win_rows else 0
    how = winner_line(win_rows)
    dead = deaths(d)
    for name, seat in seats.items():
        if name == winner:
            continue
        rs = rows(d, seat)
        info = dead.get(name) or {}
        if info.get("combat") and rs:
            dturn = rs[-1].get("turn") or 0      # decision rows count rounds; the game log counts every turn
            seen = [strategy_of(r) for r in rs if (r.get("turn") or 0) == dturn]
            seen = [s for s in seen if s and s.get("name") == "stop_win" and "combat" in str(s.get("reason"))]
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
        stops = [(r, s) for r, s in stops if s and s.get("name") == "stop_win"]
        countered = [r for r, _s in stops if chosen_name(r) in COUNTER_NAMES]
        castable = [(r, s) for r, s in stops if s.get("expert") == "stop_win"]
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
        else:
            has_layer = any(strategy_of(r) for r in rs)
            cause = "not seen"
            detail = "no win seen on the stack on the winner's final turn" if has_layer else "no strategy layer"
        out.append({"game": d.name, "deck": name, "winner": winner, "cause": cause, "detail": detail, "how": how})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--out")
    a = ap.parse_args()
    run = Path(a.run)
    losses = []
    for d in sorted(run.glob("2026*")):
        if (d / "game.json").exists() and json.loads((d / "game.json").read_text(encoding="utf-8")).get("finished_at"):
            losses.extend(classify(d))
    by = defaultdict(Counter)
    for x in losses:
        by[x["deck"]][x["cause"]] += 1
    causes = ["self-inflicted", "answer not used", "answered, still lost", "no answer castable", "combat lethal",
              "not seen", "eliminated earlier", "stalled"]
    lines = [f"# Loss causes: {run.name}", "", "| Deck | " + " | ".join(causes) + " | Losses |",
             "|---|" + "---|" * (len(causes) + 1)]
    for deck in sorted(by):
        lines.append(f"| {deck} | " + " | ".join(str(by[deck][c]) for c in causes) + f" | {sum(by[deck].values())} |")
    lines += ["", "| Game | Deck | Winner | Cause | Detail | Winner's last plays |", "|---|---|---|---|---|---|"]
    for x in losses:
        lines.append(f"| {x['game'][-9:]} | {x['deck']} | {x['winner']} | {x['cause']} | {x['detail']} | {x.get('how', '')} |")
    text = "\n".join(lines) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
