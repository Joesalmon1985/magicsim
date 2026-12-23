"""Whether two source trees of the pilots decide the same: every answer of every recorded prompt, not only the first
difference of a seat. No engine.

``record`` runs one tree over recorded prompts and writes each answer with its reasons and the time it took;
``compare`` reads two such files. The prompts are the recorded ones whatever the pilot answers, so both trees always see
the same questions.

    python scripts/pilot_equiv.py record --tree <old tree> --out old.jsonl perf-base
    python scripts/pilot_equiv.py record --tree .          --out new.jsonl perf-base
    python scripts/pilot_equiv.py compare old.jsonl new.jsonl

``--agents interactive`` plays the same prompts with the interactive configs, and ``--agents interactive --stress N`` also
puts opponents to work: about one priority prompt in N is changed (an opposing win or a counterspell on the stack, an engine
or a shield in play, a lethal attack, answers in our hand), and the target prompts that follow are asked too. Those
positions are made up; they are there to reach the interaction code, which recorded goldfish games never do.
"""

from __future__ import annotations

import argparse
import copy
import glob
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = {"BlueFarm": "csi-001", "Kinnan": "csi-001", "RogThras": "csi-001-basic", "Sisay": "csi-001-basic"}
# what the record holds beside the decision that may differ between two trees that decide the same
NOT_DECIDED = ("controller", "m0")

ORACLE, KINNAN, BASALT = "Thassa's Oracle", "Kinnan, Bonder Prodigy", "Basalt Monolith"
ANSWERS = ("Force of Will", "Swan Song", "Pact of Negation", "Fierce Guardianship", "Counterspell", "Commandeer",
           "Misdirection", "Flusterstorm", "Force of Negation", "Mental Misstep")
REMOVAL = ("Chain of Vapor", "Snapback", "Pongify", "Cyclonic Rift", "Abrupt Decay")
VARIANTS = ("oracle", "engine_spell", "engine_board", "shield", "shield_theirs", "attack", "board_attack", "near", "our_spell",
            "consult", "evoke", "own_shield", "trigger", "lock")


# ---- made-up positions ---------------------------------------------------------------------------------------------------

def _me(row):
    return next(p for p in row["observation"]["board"] if p.get("is_you"))


def _opp(row, i=0):
    out = [p for p in row["observation"]["board"] if not p.get("is_you") and (p.get("life") or 0) > 0]
    return out[i % len(out)] if out else None


def _card(cat, name, cid):
    e = cat.get(name.lower()) or {}
    return {"name": name, "mana_cost": e.get("mana_cost") or "", "rules": list(e.get("rules") or []), "id": cid}


def _hold(row, cat, names, action="cast"):
    """The cards in our hand and offered to us."""
    me, ch = _me(row), row["legal"].setdefault("choices", [])
    row["legal"]["response_type"] = "select"
    for n in names:
        cid = f"p9{900 + len(me.setdefault('hand', []))}"
        me["hand"].append(dict(_card(cat, n, cid), playable=True))
        ch.append({"mana_cost": _card(cat, n, cid)["mana_cost"], "name": n, "index": len(ch), "action": action, "id": cid})
    me["hand_size"] = len(me["hand"])


def _put(p, cat, names, power=None):
    for n in names:
        c = {"name": n, "rules": list((cat.get(n.lower()) or {}).get("rules") or []), "id": f"p8{800 + len(p['battlefield'])}"}
        if power is not None:
            c.update(power=str(power), toughness=str(power))
        p["battlefield"].append(c)


def mutate(row, variant, cat, k):
    """The row with the variant's position, or None where it does not fit."""
    r = copy.deepcopy(row)
    o, stack = r["observation"], r["observation"].setdefault("stack", [])
    opp, other = _opp(r, k), _opp(r, k + 1)
    if opp is None or other is None:
        return None
    me = _me(r)
    held = [ANSWERS[(k + j) % len(ANSWERS)] for j in range(3)]
    removal = [REMOVAL[(k + j) % len(REMOVAL)] for j in range(2)]
    if variant in ("oracle", "consult"):
        name = ORACLE if variant == "oracle" else "Demonic Consultation"
        stack.insert(0, {"owner": opp["name"], "name": name, "id": "p7700"})
        _hold(r, cat, held)
    elif variant == "engine_spell":
        _put(opp, cat, [KINNAN])
        stack.insert(0, {"owner": opp["name"], "name": BASALT, "id": "p7701"})
        _hold(r, cat, held)
    elif variant == "engine_board":
        _put(opp, cat, [KINNAN, BASALT])
        _hold(r, cat, removal + held[:1])
    elif variant in ("shield", "shield_theirs"):
        _put(opp, cat, ["Voice of Victory"])
        opp["hand_size"] = max(5, opp.get("hand_size") or 0)
        r["active_player"] = opp["name"] if variant == "shield_theirs" else other["name"]
        _hold(r, cat, removal)
    elif variant == "attack":
        _put(opp, cat, ["Craterhoof Behemoth"], power=60)
        r["active_player"], r["step"] = opp["name"], "DECLARE_ATTACKERS"
        o["combat"] = [{"blocked": False, "defending": me["name"], "attackers": [
            {"name": "Craterhoof Behemoth", "id": opp["battlefield"][-1]["id"], "power": "60", "toughness": "60"}]}]
        _hold(r, cat, removal)
    elif variant == "board_attack":
        _put(opp, cat, ["Craterhoof Behemoth", "Llanowar Elves"], power=50)
        r["active_player"], r["step"] = (opp["name"], "PRECOMBAT_MAIN") if k % 2 else (r["active_player"], r["step"])
        _hold(r, cat, removal)
    elif variant == "near":
        _put(opp, cat, [KINNAN, "Island", "Island", "Forest", "Sol Ring"])
        _hold(r, cat, [("Counterspell", "Swan Song", "Snapback")[k % 3], "Rhystic Study"])
    elif variant == "our_spell":
        _put(me, cat, [KINNAN])
        mine = (ORACLE, BASALT)[k % 2]
        stack.insert(0, {"owner": me["name"], "name": mine, "id": "p7702"})
        stack.insert(0, {"owner": opp["name"], "name": ("Force of Will", "Flare of Denial", "Counterspell")[k % 3], "id": "p7703",
                         "targets": [{"name": mine, "id": "p7702"}]})
        _hold(r, cat, held)
    elif variant == "evoke":
        opp.setdefault("graveyard", []).append(_card(cat, ORACLE if k % 2 else "Island", "p7704"))
        _hold(r, cat, ["Endurance", "Subtlety"])
    elif variant == "own_shield":
        _hold(r, cat, [("Voice of Victory", "Silence", "Grand Abolisher")[k % 3]])
    elif variant == "trigger":
        _put(opp, cat, ["Rhystic Study"])
        stack.insert(0, {"owner": opp["name"], "name": "Rhystic Study", "source_card": "Rhystic Study", "ability_text":
                         "Whenever an opponent casts a spell, you may draw a card unless that player pays {1}."})
        _hold(r, cat, held)
    elif variant == "lock":
        _put(opp, cat, ["Collector Ouphe"], power=2)
        _hold(r, cat, removal)
    return r


def followups(row, params, cat, k):
    """The prompts after the made-up position: our answer's targets, or a counterspell aimed at what we cast."""
    ch = next((c for c in row["legal"].get("choices") or [] if str(c.get("id") or c.get("index")) == str(params.get("choice"))), None)
    if ch is None or ch.get("action") not in ("cast", "activate"):
        return
    r = copy.deepcopy(row)
    name, o = str(ch["name"]), r["observation"]
    me, opp = _me(r), _opp(r, k)
    me["hand"] = [h for h in me.get("hand") or [] if str(h.get("id")) != str(ch.get("id"))]
    o.setdefault("stack", []).insert(0, {"owner": me["name"], "name": name, "id": "p7710"})
    if name in ANSWERS + REMOVAL + ("Otawara, Soaring City", "Boseiju, Who Endures"):
        t = copy.deepcopy(r)
        cards = [dict(name=it["name"], id=it["id"], target_type="card") for it in o["stack"][1:] if it.get("id")] + \
            [dict(name=c["name"], id=c["id"], target_type="permanent", controller=p["name"])
             for p in o["board"] for c in p["battlefield"] if p["name"] != me["name"] or k % 2]
        if cards:
            t.update(decision_type="GAME_TARGET", message="Select a target")
            t["legal"] = {"response_type": "index", "choices": [dict(c, index=i) for i, c in enumerate(cards)], "required": True,
                          "can_cancel": False}
            yield t
        return
    if opp is None:
        return
    o["stack"].insert(0, {"owner": opp["name"], "name": ("Force of Will", "Flare of Denial", "An Offer You Can't Refuse")[k % 3],
                          "id": "p7711", "targets": [{"name": name, "id": "p7710"}]})
    r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c.get("id") != ch.get("id")]
    _hold(r, cat, [ANSWERS[(k + j) % len(ANSWERS)] for j in range(3)])
    yield r


# ---- one seat ------------------------------------------------------------------------------------------------------------

def _plain(plan):
    """The decision's record without what is only bookkeeping, as text; the times it holds are left out."""
    try:
        d = json.loads(plan or "null")
    except ValueError:
        return "(cut)"
    if not isinstance(d, dict):
        return d

    def drop(x):
        if isinstance(x, dict):
            return {k: drop(v) for k, v in x.items() if not str(k).endswith("ms") and k not in ("timings", "seconds", "s", "ts")}
        return [drop(v) for v in x] if isinstance(x, list) else x
    d = drop({k: v for k, v in d.items() if k not in NOT_DECIDED})
    for c in d.get("contributions") or []:
        c.pop("part", None)
    return d


def seat(job):
    import hashlib
    gdir, i, turns, agents, stress = job
    from agent_replay import request_from_row

    from commander_lab.config import SeatConfig
    from commander_lab.deterministic import try_resolve
    from commander_lab.factory import make_player
    from commander_lab.players.base import SeatInfo
    from commander_lab.pool import fresh_process_state

    tree = Path(os.environ["PILOT_EQUIV_TREE"])
    fresh_process_state()
    game = json.loads((Path(gdir) / "game.json").read_text(encoding="utf-8"))
    cat = json.loads((tree / "data/catalogue/lab-decks-v1.json").read_text(encoding="utf-8"))
    cat = {k.lower(): v for k, v in cat.get("cards", cat).items()}
    s = game["seats"][i]
    agent = s["provider_config"]["agent"]
    if agents == "interactive":
        agent = AGENT[s["name"].split("-")[0].rstrip("0123456789")]
    deck = Path(s["deck_path"])
    if not deck.exists():
        deck = Path(gdir).parent / "decks" / deck.name
    player = make_player(None, SeatConfig(name=s["name"], type=s["type"], deck=deck,
                                          agent_config=tree / "configs" / "agents" / f"{agent}.toml"), i, tree, None)
    player.on_game_start(SeatInfo(game_id=game["game_id"], seat=i, name=s["name"], commander=s.get("commander") or "unknown",
                                  decklist=s.get("decklist") or [], deck_name=s.get("deck_name") or "",
                                  opponents=[{"name": o["name"], "commander": o.get("commander")}
                                             for j, o in enumerate(game["seats"]) if j != i]))
    out = []

    def ask(row, tag):
        req = request_from_row(row)
        player.on_prompt(req)
        dec = None if player.wants_empty(req) else try_resolve(req)
        t0 = time.perf_counter()
        own = dec is None
        if own:
            dec = player.decide(req)
        ms = (time.perf_counter() - t0) * 1000
        skip = player.skip_for(req) if dec.is_pass else None
        plain = _plain(dec.plan)
        out.append({"at": f"{Path(gdir).parent.name}:{s['name']}:{row['decision_id'].rsplit(':', 1)[1]}{tag}", "own": own,
                    "p": dec.params, "skip": repr(skip) if skip else "", "why": dec.rationale, "src": dec.source,
                    "rec": hashlib.sha256(json.dumps(plain, sort_keys=True, default=str).encode()).hexdigest()[:16],
                    "ctl": (json.loads(dec.plan).get("controller") if own and dec.plan and dec.plan.endswith("}") and
                            '"controller"' in dec.plan else None), "ms": round(ms, 2), "len": len(dec.plan or ""),
                    "lead": plain.get("lead") if isinstance(plain, dict) else None})
        return dec

    n = 0
    with open(Path(gdir) / "decisions" / f"seat{i}.jsonl", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if turns and (row.get("turn") or 0) > turns:
                break
            if stress and row.get("decision_type") == "GAME_SELECT" and row["legal"].get("choices") and (row.get("turn") or 0) > 1:
                n += 1
                if n % stress == 0:
                    k = n // stress
                    v = VARIANTS[(k + i) % len(VARIANTS)]
                    made = mutate(row, v, cat, k)
                    if made is not None:
                        dec = ask(made, f"+{v}")
                        for j, r in enumerate(followups(made, dec.params, cat, k)):
                            ask(r, f"+{v}+{j}")
            ask(row, "")
    stats = json.dumps(player.game_stats().get("csi", {}).get("levels"), sort_keys=True)
    bad = {k: v for k, v in player.memory.unsupported.items() if "error" in str(k)}
    return {"seat": f"{Path(gdir).parent.name}:{s['name']}", "rows": out, "levels": stats, "errors": bad}


def record(a) -> int:
    tree = Path(a.tree).resolve()
    os.environ.update(PYTHONHASHSEED="0", COMMANDER_LAB_DETERMINISTIC="1", PILOT_EQUIV_TREE=str(tree))
    sys.path[:0] = [str(tree), str(tree / "scripts")]
    os.environ["PYTHONPATH"] = os.pathsep.join([str(tree), str(tree / "scripts")])
    jobs = []
    for rnd in a.rounds:
        if rnd.startswith("human"):
            raise SystemExit("the human benchmark's games are not read")
        for g in sorted(glob.glob(f"{ROOT.as_posix()}/runs/{rnd}*/2*/game.json")):
            if a.only and not any(x in g for x in a.only.split(",")):
                continue
            for i in range(len(json.loads(Path(g).read_text(encoding="utf-8"))["seats"])):
                f = Path(g).parent / "decisions" / f"seat{i}.jsonl"
                if f.exists():
                    jobs.append((f.stat().st_size, (str(Path(g).parent), i, a.turns, a.agents, a.stress)))
    n, t0 = 0, time.perf_counter()
    with ProcessPoolExecutor(a.procs) as ex, open(a.out, "w", encoding="utf-8") as out:
        for f in as_completed([ex.submit(seat, j) for _, j in sorted(jobs, reverse=True)]):
            r = f.result()
            n += len(r["rows"])
            out.write(json.dumps(r) + "\n")
    print(f"{tree}: {len(jobs)} seats, {n} answers, {time.perf_counter() - t0:.0f} s -> {a.out}")
    return 0 if n else 1


def _load(path):
    with open(path, encoding="utf-8") as f:
        return {r["seat"]: r for r in map(json.loads, f)}


def compare(a) -> int:
    old, new = _load(a.old), _load(a.new)
    n = own = same = why = rec = made = 0
    shown = []
    ms = [0.0, 0.0]
    for s in sorted(set(old) | set(new)):
        x, y = (d.get(s) or {"rows": []} for d in (old, new))
        if len(x["rows"]) != len(y["rows"]) or x.get("levels") != y.get("levels") or x.get("errors") != y.get("errors"):
            shown.append(f"{s}: {len(x['rows'])} and {len(y['rows'])} answers; {x.get('errors')} {y.get('errors')}")
        for p, q in zip(x["rows"], y["rows"]):
            n += 1
            own += p["own"]
            made += "+" in p["at"]
            ms[0] += p["ms"] if p["own"] else 0
            ms[1] += q["ms"] if q["own"] else 0
            ok = (p["at"], p["p"], p["skip"], p["src"]) == (q["at"], q["p"], q["skip"], q["src"])
            same += ok
            why += p["why"] == q["why"]
            rec += p["rec"] == q["rec"]
            if not ok or p["why"] != q["why"] or p["rec"] != q["rec"]:
                shown.append(f"{p['at']}: {p['p']} {p['why'][:140]}\n     -> {q['p']} {q['why'][:140]}")
    for t in shown[:a.show]:
        print("  " + t)
    print(f"{len(old)} and {len(new)} seats, {n} answers ({own} by the pilot, {made} to made-up positions): {same} the same, "
          f"{why} with the same reason, {rec} with the same record; {ms[0] / max(1, own):.2f} and {ms[1] / max(1, own):.2f} ms a "
          "pilot decision")
    return 0 if n and not shown else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("rounds", nargs="+", help="run folder prefixes under runs/")
    r.add_argument("--tree", default=str(ROOT))
    r.add_argument("--out", required=True)
    r.add_argument("--agents", choices=("recorded", "interactive"), default="recorded")
    r.add_argument("--stress", type=int, default=0, help="change one priority prompt in this many")
    r.add_argument("--only")
    r.add_argument("--turns", type=int, default=0)
    r.add_argument("--procs", type=int, default=2)
    c = sub.add_parser("compare")
    c.add_argument("old")
    c.add_argument("new")
    c.add_argument("--show", type=int, default=12)
    a = ap.parse_args()
    return record(a) if a.cmd == "record" else compare(a)


if __name__ == "__main__":
    raise SystemExit(main())
