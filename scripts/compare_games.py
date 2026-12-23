"""Compare two recorded games decision by decision (P9 reproducibility, P11 equivalence of execution paths).

Usage:
    python scripts/compare_games.py runs/<run-a>/<game-a> runs/<run-b>/<game-b> [--show 3]

For each seat, the decision sequence is reduced to what the agent saw and did: turn, step, game sequence
number, decision type, prompt message, the seat-visible board (card names, tapped state, counters, life,
hand) and the chosen parameters. Random identifiers (UUIDs) are masked, because XMage draws object ids
from UUID.randomUUID, which no engine seed controls. Reports the first difference per seat, if any, and
compares outcome (winner, turns, elimination order). By default an indexed choice list counts as the same
when it offers the same options and the same option was chosen, in any order (--strict requires the order).
--plans also compares each decision's rationale and plan JSON (the pilot's reasons), leaving out the M0 counters'
``m0`` key (csi/metrics.py) and M2's ``untap_loop`` record (csi/modules.py), which are instrumentation only, and
wall-clock ``timing_ms`` values.
Exit code 0 when the games are identical by this measure, 1 otherwise.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
VOLATILE = {"ts", "latency_ms", "usage", "game_id", "decision_id", "id", "object_id", "card_id"}


def scrub(o):
    if isinstance(o, dict):
        return {k: scrub(v) for k, v in sorted(o.items()) if k not in VOLATILE}
    if isinstance(o, list):
        return [scrub(v) for v in o]
    if isinstance(o, str):
        return UUID_RE.sub("<id>", o)
    return o


STRICT = False  # --strict: also require options in the same order
PLANS = False   # --plans: also compare the rationale and the plan JSON (without the M0 counters)
# top level: the M0 counters (csi/metrics.py), M2's untap_loop record and the controller's account (csi/controller.py)
IGNORED_PLAN_KEYS = ("m0", "untap_loop", "controller")
                                          # (csi/modules.py: the offer read from the same simulation, no decision)
VOLATILE_PLAN_KEYS = ("timing_ms", "seconds")  # anywhere: wall-clock timings (context snapshot, Kinnan's dig record)


def _drop_volatile(o):
    if isinstance(o, dict):
        return {k: _drop_volatile(v) for k, v in o.items() if k not in VOLATILE_PLAN_KEYS}
    if isinstance(o, list):
        return [_drop_volatile(v) for v in o]
    return o


def plan_sans_counters(plan):
    """The decision's plan JSON without the instrumentation keys and wall-clock timings (a truncated record is
    compared as it stands)."""
    if not isinstance(plan, str):
        return plan
    try:
        d = json.loads(plan)
    except ValueError:
        return plan
    if isinstance(d, dict):
        for k in IGNORED_PLAN_KEYS:
            d.pop(k, None)
    return _drop_volatile(d)


def _order_free(legal, decision):
    """Same options offered and the same option chosen, regardless of list order: index answers are replaced by
    the chosen option's description and the options are sorted. Some XMage choice lists (e.g. creature types)
    come from hash-ordered sets whose order depends on the JVM's history, not on the game."""
    if not isinstance(legal, dict) or not isinstance(legal.get("choices"), list):
        return legal, decision
    choices = legal["choices"]
    if not all(isinstance(c, dict) and "index" in c for c in choices):
        return legal, decision
    by_index = {str(c["index"]): c.get("description") for c in choices}
    decision = dict(decision or {})
    if str(decision.get("choice")) in by_index:
        decision["choice"] = {"chosen": by_index[str(decision["choice"])]}
    legal = dict(legal)
    legal["choices"] = sorted(({k: v for k, v in c.items() if k != "index"} for c in choices),
                              key=lambda c: json.dumps(c, sort_keys=True))
    return legal, decision


TRIGGER_KEYS = ("source_card", "ability_text")  # engine patch 0021 (live since 23 Dec 2026, 20:05)


def sans_trigger_keys(message, legal):
    """The trigger-order prompt without the two keys patch 0021 added to its choices, so that games recorded before and
    after it compare. Only in that prompt, only those keys: names, ids and order still count."""
    if not str(message or "").startswith("Pick triggered ability") or not isinstance(legal, dict):
        return legal
    if not isinstance(legal.get("choices"), list):
        return legal
    return dict(legal, choices=[{k: v for k, v in c.items() if k not in TRIGGER_KEYS} if isinstance(c, dict) else c
                                for c in legal["choices"]])


def signature(row: dict) -> dict:
    legal, decision = sans_trigger_keys(row.get("message"), row.get("legal")), row.get("decision")
    if not STRICT:
        legal, decision = _order_free(legal, decision)
    return scrub({
        "turn": row.get("turn"), "step": row.get("step"), "game_seq": row.get("game_seq"),
        "type": row.get("decision_type"), "message": row.get("message"),
        "observation": row.get("observation"), "legal": legal,
        "decision": decision, "accepted": row.get("accepted"),
        **({"rationale": row.get("rationale"), "plan": plan_sans_counters(row.get("plan"))} if PLANS else {}),
    })


def _first_decision(row: dict) -> dict:
    """A seat's first decision: the bridge's observation.stop_reason there records which came first at game start,
    the bridge's wait for its step or the engine's first prompt ('step_not_reached' / 'non_priority_action'), a race
    between processes that no seed controls. With engine patch 0013 it was the only difference in 6 seeded pairs
    (round tr-r07det5, gf-seen-single), so it is left out of the first decision only."""
    obs = row.get("observation")
    if isinstance(obs, dict) and "stop_reason" in obs:
        row = dict(row, observation={k: v for k, v in obs.items() if k != "stop_reason"})
    return row


def load(game: Path) -> dict[str, list[dict]]:
    seats = {}
    for f in sorted((game / "decisions").glob("seat*.jsonl")):
        with open(f, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        if rows:
            rows[0] = _first_decision(rows[0])
        seats[f.stem] = [signature(r) for r in rows]
    return seats


def digest(o) -> str:
    return hashlib.sha1(json.dumps(o, sort_keys=True).encode()).hexdigest()[:12]


def first_diff(a: dict, b: dict, path: str = "") -> str:
    if type(a) is not type(b):
        return f"{path}: {json.dumps(a)[:160]} != {json.dumps(b)[:160]}"
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                return first_diff(a.get(k), b.get(k), f"{path}.{k}")
    if isinstance(a, list):
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return first_diff(x, y, f"{path}[{i}]")
        if len(a) != len(b):
            return f"{path}: length {len(a)} != {len(b)}"
    return f"{path}: {json.dumps(a)[:160]} != {json.dumps(b)[:160]}"


def outcome(game: Path) -> dict:
    g = json.loads((game / "game.json").read_text(encoding="utf-8"))
    return {k: g.get(k) for k in ("status", "winner", "turns", "elimination_order")}


def compare(a: Path, b: Path) -> dict:
    sa, sb = load(a), load(b)
    report = {"a": str(a), "b": str(b), "outcome_a": outcome(a), "outcome_b": outcome(b), "seats": {}}
    identical = report["outcome_a"] == report["outcome_b"]
    for seat in sorted(set(sa) | set(sb)):
        ra, rb = sa.get(seat, []), sb.get(seat, [])
        common = 0
        for x, y in zip(ra, rb):
            if x != y:
                break
            common += 1
        same = common == len(ra) == len(rb)
        identical &= same
        entry = {"decisions_a": len(ra), "decisions_b": len(rb), "identical_prefix": common, "identical": same}
        if not same and common < min(len(ra), len(rb)):
            entry["first_difference"] = {"index": common, "turn": ra[common].get("turn"),
                                         "where": first_diff(ra[common], rb[common])}
        report["seats"][seat] = entry
    report["identical"] = identical
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("a", type=Path)
    ap.add_argument("b", type=Path)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="also require choice lists in the same order")
    ap.add_argument("--plans", action="store_true", help="also compare rationale and plan JSON (without the M0 counters)")
    args = ap.parse_args()
    global STRICT, PLANS
    STRICT = args.strict
    PLANS = args.plans
    rep = compare(args.a, args.b)
    if args.json:
        print(json.dumps(rep, indent=1))
    else:
        print(f"A {rep['a']}: {rep['outcome_a']}")
        print(f"B {rep['b']}: {rep['outcome_b']}")
        for seat, e in rep["seats"].items():
            line = f"  {seat}: {e['decisions_a']} vs {e['decisions_b']} decisions, identical prefix {e['identical_prefix']}"
            if "first_difference" in e:
                d = e["first_difference"]
                line += f"; first difference at #{d['index']} (turn {d['turn']}): {d['where']}"
            print(line)
        print("IDENTICAL" if rep["identical"] else "DIFFERENT")
    return 0 if rep["identical"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
