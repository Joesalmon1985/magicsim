import sys, os, json, time, collections, pickle
from pathlib import Path
ROOT = Path("~/Documents/Cursor/CommanderAILab-v11")
RUNS = Path("~/Documents/Cursor/CommanderAILab-perfbase/runs")
HERE = Path(__file__).parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "scripts")]
try:
    import psutil; psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
except Exception: pass
import cov; cov.start()
from commander_lab.agents.csi import player as P, arbiter as A, specialist as S, controller as K, coordinator as CO, intent, bound, calls, validate, convoke
from commander_lab.agents.csi.arbiter import arbitrate_levels, decided_level
C = collections.defaultdict(collections.Counter)
SITES = collections.Counter()
cur = {}
def pick(recs, w, legal):
    v = arbitrate_levels(recs, w, legal)
    return json.dumps(v.action, sort_keys=True), decided_level(v)
# proposal sites
orig_rec = S.CsiSpecialist.rec
def rec(self, action, score, reason, **f):
    fr = sys._getframe(1)
    while fr.f_code.co_name in ("rec", "<lambda>", "veto", "say") : fr = fr.f_back
    fn = fr.f_code.co_filename.replace("\\", "/").split("/agents/")[-1]
    SITES[(cur.get("kind"), "veto" if score < 0 else "for", f.get("csi_level"), fn, fr.f_code.co_name)] += 1
    return orig_rec(self, action, score, reason, **f)
S.CsiSpecialist.rec = rec
def wrap(mod, name, stage, out=lambda r: r, adds=False, ctxi=1):
    o = getattr(mod, name)
    def f(*a, **k):
        r = o(*a, **k)
        try:
            ctx = next(x for x in a if hasattr(x, "req") and hasattr(x, "view"))
            recs = next((x for x in a if isinstance(x, list)), None)
            w = next((x for x in a if isinstance(x, dict)), {})
            if recs is not None and r is not None:
                new = recs + (r or []) if adds else out(r)
                cur.setdefault("stages", []).append((stage, len(recs), len(new), pick(recs, w, ctx.req.legal), pick(new, w, ctx.req.legal)))
        except Exception as e:
            C["wraperr"][f"{stage}:{type(e).__name__}:{e}"[:90]] += 1
        return r
    f.__name__ = name
    setattr(mod, name, f)
wrap(validate, "settle", "validate.settle", lambda r: r[0])
wrap(intent, "answers", "intent.answers", adds=True)
wrap(bound, "hold", "bound.hold", adds=True)
wrap(bound, "own", "bound.own", adds=True)
wrap(calls, "settle", "calls.settle")
o_prune = P._prune_bulk
def prune(recs):
    r = o_prune(recs); cur["raw"] = list(r); return r
P._prune_bulk = prune
o_choose = K.Controller.choose
def choose(self, ctx, recs, weights, legal, held=False):
    cur["final"] = list(recs); cur["w"] = weights; cur["legal"] = legal; cur["held"] = held
    r = o_choose(self, ctx, recs, weights, legal, held=held)
    cur["chosen"] = json.dumps(r[0].action, sort_keys=True); cur["reason"] = r[0].reason; cur["level"] = decided_level(r[0])
    cur["nspec"] = len({x.specialist for x in recs if x.score > 0 and x.key == json.dumps(r[0].action, sort_keys=True)})
    return r
K.Controller.choose = choose
# payment stages
PAY = {}
def pw(cls, name, label=None):
    o = getattr(cls, name)
    st = isinstance(cls.__dict__.get(name), staticmethod)
    def f(*a, **k):
        r = o(*a, **k)
        PAY.setdefault("s", []).append((label or name, r))
        return r
    setattr(cls, name, staticmethod(f) if st else f)
from commander_lab.agents.competitive.player import CompetitivePlayer
CP = P.CsiPlayer
for n in ("_modelled_plan", "_rain_plan", "_pool_plan", "_mana_plan_for_raw", "_mana_plan_for", "_autotap_rescue", "_checked_plan", "_retry_payment"): pw(CP, n)
pw(CompetitivePlayer, "_mana_plan_for", "competitive._mana_plan_for"); pw(CompetitivePlayer, "_mana_plan", "competitive._mana_plan")
pw(convoke, "cast_plan", "convoke.cast_plan")
from pilot_replay import build_player
from agent_replay import request_from_row
from commander_lab.agents.csi.choice import seed_of
from commander_lab.deterministic import try_resolve
from commander_lab.players.base import SeatInfo
from commander_lab.pool import fresh_process_state
MEMK = collections.Counter()
def play(gdir, i, budget):
    fresh_process_state()
    game = json.loads((gdir / "game.json").read_text(encoding="utf-8")); s = game["seats"][i]
    p = build_player(game, s)
    p.on_game_start(SeatInfo(game_id=game["game_id"], seat=i, name=s["name"], commander=s.get("commander") or "unknown", decklist=s.get("decklist") or [],
        deck_name=s.get("deck_name") or "", opponents=[{"name": o["name"], "commander": o.get("commander")} for j, o in enumerate(game["seats"]) if j != i], choice_seed=seed_of(game.get("game_seed"))))
    p.on_engine(convoke=True)
    t0 = time.perf_counter(); n = same = 0
    for line in open(gdir / "decisions" / f"seat{i}.jsonl", encoding="utf-8"):
        if time.perf_counter() - t0 > budget: C["cut"][s["name"]] += 1; break
        row = json.loads(line); req = request_from_row(row)
        cur.clear(); PAY.clear()
        from commander_lab.agents.generalist.core import classify_request
        kind = classify_request(req)
        if req.action_type == "GAME_PLAY_MANA": kind = "play_mana"
        cur["kind"] = kind
        p.on_prompt(req)
        d = None if p.wants_empty(req) else try_resolve(req)
        if d is not None:
            C["owner"][(kind, "deterministic")] += 1; continue
        t1 = time.perf_counter()
        d = p.decide(req)
        C["ms"][kind] += (time.perf_counter() - t1) * 1000
        if d.is_pass: p.skip_for(req)
        n += 1; same += d.params == row["decision"]
        if "final" not in cur:
            C["owner"][(kind, "committed win" if '"committed_win"' in (d.plan or "")[:4000] or "[win]" in (d.rationale or "") or "[set-up]" in (d.rationale or "") else "empty pass/other")] += 1
            continue
        if cur["held"]: C["owner"][(kind, "turn plan")] += 1; continue
        C["owner"][(kind, "arbitration")] += 1
        w, legal = cur["w"], cur["legal"]
        C["recs"][kind] += len(cur["raw"]); C["recsfinal"][kind] += len(cur["final"])
        C["vetoes"][kind] += sum(r.score < 0 for r in cur["final"])
        C["level"][(kind, cur["level"])] += 1
        raw = pick(cur["raw"], w, legal)[0] if cur["raw"] else ""
        first = next((x[3][0] for x in cur.get("stages", []) if x[0] == "validate.settle"), cur["chosen"])
        if raw != first: C["changed"][(kind, "guards after specialists")] += 1
        for st, a, b, x, y in cur.get("stages", []):
            C["asked"][(kind, st)] += 1
            if x[0] != y[0]: C["changed"][(kind, st)] += 1
        C["rechosen"][kind] += raw != cur["chosen"]
        if kind == "priority":
            C["arbs"][len(cur.get("stages", []))] += 1
            if d.params.get("choice") not in ("no", None):
                C["plays"]["n"] += 1
                non = [(l, r) for l, r in PAY.get("s", []) if r]
                C["payproposed"][len({l for l, _ in non})] += 1
                vals = {json.dumps(r, default=str) if not isinstance(r, str) else r for l, r in non if l not in ("_retry_payment", "convoke.cast_plan")}
                C["paydistinct"][len(vals)] += 1
                for l in {l for l, _ in non}: C["paystage"][l] += 1
                if d.params.get("mana_plan"): C["plays"]["with mana_plan"] += 1
                C["plays"]["autotap flag"] += bool(d.params.get("auto_tap"))
    for k, v in p.memory.__dict__.items(): MEMK[k] += 1
    for k, v in p.memory.unsupported.items(): C["unsupported"][k[:110]] += v
    print(f"{gdir.parent.name} {s['name']}: {same}/{n} same, {time.perf_counter()-t0:.0f}s", flush=True)
def save(tag):
    cov.save(HERE / f"cov-{tag}.pkl")
    pickle.dump({"C": {k: dict(v) for k, v in C.items()}, "SITES": dict(SITES), "MEMK": dict(MEMK)}, open(HERE / f"trace-{tag}.pkl", "wb"))
if __name__ == "__main__":
    tag, limit = sys.argv[1], float(sys.argv[2]); t0 = time.time()
    for g in sys.argv[3].split(","):
        gd = next((RUNS / f"tr-r24-{g}").glob("20*/game.json")).parent
        for i in range(4):
            if time.time() - t0 > limit: break
            try: play(gd, i, 200)
            except Exception as e: print("ERR", g, i, repr(e)[:300], flush=True)
            save(tag)
    print("done", time.time() - t0)
