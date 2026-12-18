"""Compact view of a seat's decision records (read only). Fable analysis scratch tool.
usage: rec.py GAME_DIR SEAT_OR_DECK [--turn A-B] [--rows A-B] [--all] [--full]
Rows are 1-based line numbers in decisions/seatN.jsonl. Default hides passes with nothing on the stack.
"""
import json, sys, argparse, re
from pathlib import Path

def load(game, seat):
    g = json.loads((Path(game)/"game.json").read_text(encoding="utf-8"))
    if not str(seat).isdigit():
        seat = next(s["seat"] for s in g["seats"] if s["name"].lower() == str(seat).lower())
    rows = [json.loads(l) for l in open(Path(game)/"decisions"/f"seat{seat}.jsonl", encoding="utf-8")]
    return g, int(seat), rows

def plan(r):
    p = r.get("plan") or {}
    if isinstance(p, str):
        try: p = json.loads(p)
        except ValueError: p = {}
    return p if isinstance(p, dict) else {}

def me(r):
    return next((o for o in (r.get("observation") or {}).get("board") or [] if o.get("is_you")), {})

def bf(o, mine=False):
    out = []
    for c in o.get("battlefield") or []:
        n = c.get("name", "?")
        if c.get("tapped"): n += "(T)"
        if c.get("summoning_sick") and c.get("power") is not None: n += "(ss)"
        out.append(n)
    return ", ".join(out)

def chosen(r):
    ch = (r.get("legal") or {}).get("choices") or []
    names = {str(c.get("id")): c for c in ch}
    d = r.get("decision") or {}
    c = names.get(str(d.get("choice")))
    if c:
        s = f"{c.get('action','')} {c.get('name')}"
        ab = c.get("playable_abilities")
        if ab and c.get("action") == "activate": s += f" [{'; '.join(a[:50] for a in ab)}]"
    else:
        s = json.dumps(d)[:100]
    extra = {k: v for k, v in d.items() if k != "choice"}
    if c and extra: s += " " + json.dumps(extra)[:80]
    return s

def legal(r):
    ch = (r.get("legal") or {}).get("choices") or []
    return "; ".join(f"{c.get('action','')[:4]}:{c.get('name')}" for c in ch)

def show(i, r, full=False):
    m = me(r); p = plan(r); obs = r.get("observation") or {}
    st = " <- ".join(f"{s.get('name')}({s.get('owner')})" for s in obs.get("stack") or [])
    print(f"--- row {i} T{r.get('turn')} {r.get('step')} active={r.get('active_player')} type={r.get('decision_type')} msg={str(r.get('message'))[:90]!r}")
    print(f"    life {m.get('life')} lib {m.get('library_size')} hand: {', '.join(c.get('name','?') for c in m.get('hand') or [])}")
    print(f"    my bf: {bf(m)}")
    if st: print(f"    STACK(top first?): {st}")
    if full:
        for o in obs.get("board") or []:
            if not o.get("is_you"):
                print(f"    {o.get('name')} life {o.get('life')} hand {o.get('hand_size')} lib {o.get('library_size')} bf: {bf(o)}")
                print(f"       gy: {', '.join(c.get('name','?') for c in o.get('graveyard') or [])}")
        print(f"    my gy: {', '.join(c.get('name','?') for c in m.get('graveyard') or [])}")
    lg = legal(r)
    if lg: print(f"    legal: {lg[:700]}")
    print(f"    CHOSE: {chosen(r)}   pass={r.get('is_pass')}")
    print(f"    why: {str(r.get('rationale'))[:400]}")
    s = p.get("strategy") or {}
    if s: print(f"    strategy: {s.get('name')} | {str(s.get('reason'))[:200]} | util {s.get('utilities')}")
    tp = p.get("turn_plan") or p.get("turnplan")
    if tp: print(f"    turn_plan: {json.dumps(tp)[:600]}")
    if r.get("engine_error"): print(f"    ENGINE_ERROR: {r['engine_error']}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("game"); ap.add_argument("seat")
    ap.add_argument("--turn"); ap.add_argument("--rows"); ap.add_argument("--all", action="store_true"); ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    g, seat, rows = load(a.game, a.seat)
    def rng(s):
        if not s: return None
        x = s.split("-"); return int(x[0]), int(x[-1])
    tr, rr = rng(a.turn), rng(a.rows)
    for i, r in enumerate(rows, 1):
        if tr and not (tr[0] <= (r.get("turn") or 0) <= tr[1]): continue
        if rr and not (rr[0] <= i <= rr[1]): continue
        if not a.all and not rr and r.get("is_pass") and not (r.get("observation") or {}).get("stack"): continue
        show(i, r, a.full)
