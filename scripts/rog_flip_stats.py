"""RogThras target-line statistics per own turn (I-001 / F-119): line flips, unreachable pieces, unused tutors,
mana spent off the line.

    .venv\\Scripts\\python.exe scripts\\rog_flip_stats.py "runs/tr-r07-gf-*" [--json OUT.json] [--replay]

Reads every RogThras seat's decision rows in the goldfish run folders matched by the glob. Own turn = a turn whose
active player is the seat. Per own turn, from the recorded plan JSON (`rog_lines`): the target line at the turn's
first planner record and every line named during the turn, the missing pieces, the planner's `next` steps, and from
the rows themselves the casts/lands/activations actually chosen in the main phases and the tutors that were
castable but never cast. A missing piece is "unreachable" when it is not in hand and no tutor in hand (by the line
table's tutor map) finds a card for its slot that is still in the library (decklist minus the visible zones).

--replay feeds each seat's rows, in order, through the current pilot (one agent per seat, memory kept across rows
as in a live game, boards as recorded) and counts the target line it names per own turn: flips with the code in the
working tree on the recorded boards. Later rows still show the recorded board, so these are first-step counts.
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from commander_lab.agents.csi import rogthras as rog  # noqa: E402
from train_report import own_turn  # noqa: E402

DECK = ROOT / "decks/benchmark/cedh-pod-v1/rogthras.txt"


def decklist() -> list[str]:
    out = []
    for ln in DECK.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(\d+)\s+(.+)$", ln.strip())
        if m:
            out.append(m.group(2).strip())
    return out


def catalogue():
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic-goldfish.toml"))
    return a.catalogue


class Shim:
    """The few Board fields rog.mana_card / rog.tutor_finds read."""

    def __init__(self, cat, hand):
        self.catalogue = cat
        self.hand = {h: "" for h in hand}


def me_of(row):
    return next((s for s in (row.get("observation") or {}).get("board") or [] if s.get("is_you")), {}) or {}


def visible(me) -> set[str]:
    names = set()
    for z in ("battlefield", "hand", "graveyard", "exile"):
        for c in me.get(z) or []:
            if isinstance(c, dict):
                names.add(str(c.get("name")))
    return names | set(me.get("commanders") or [])


def chosen(row):
    d = row.get("decision") or {}
    ch = (row.get("legal") or {}).get("choices") or []
    c = next((c for c in ch if isinstance(c, dict) and c.get("id") == str(d.get("choice"))), None)
    return c


def slot_cards(line, pc):
    return line.slot_cards(pc)


def seat_turns(game_dir: Path, seat_file: Path, cat, deck: list[str]):
    rows = [json.loads(x) for x in seat_file.read_text(encoding="utf-8").splitlines() if x.strip()]
    if not rows or not str(rows[0].get("player", "")).startswith("RogThras"):
        return None
    name = rows[0]["player"]
    lines, tutors = rog.table()
    turns: dict[int, dict] = {}
    order = []
    for i, r in enumerate(rows, 1):
        if r.get("active_player") != name:
            continue
        t = int(r.get("turn") or 0)
        if t not in turns:
            turns[t] = {"game_turn": t, "rows": [], "records": [], "acts": [], "tutors_offered": set(),
                        "tutors_cast": set(), "hand0": None, "me0": None}
            order.append(t)
        T = turns[t]
        T["rows"].append(i)
        main = "MAIN" in str(r.get("step") or "")
        if main and T["hand0"] is None and r.get("decision_type") == "GAME_SELECT":
            me = me_of(r)
            T["hand0"] = [h.get("name") for h in me.get("hand") or []]
            T["me0"] = me
        rl = None
        if r.get("plan"):
            try:
                rl = json.loads(r["plan"]).get("rog_lines")
            except ValueError:
                rl = None
        if rl:
            dev = rl.get("develop") if isinstance(rl.get("develop"), dict) else None
            T["records"].append({"row": i, "line": (dev or {}).get("line") or rl.get("line"),
                                 "engine": rl.get("line"), "kind": rl.get("kind"), "step": rl.get("step"),
                                 "missing": (dev or {}).get("missing"), "next": (dev or {}).get("next"),
                                 "abandoned": rl.get("abandoned"), "plan": rl.get("plan")})
        if main and r.get("decision_type") == "GAME_SELECT":
            for c in (r.get("legal") or {}).get("choices") or []:
                if isinstance(c, dict) and c.get("action") == "cast" and c.get("name") in tutors:
                    T["tutors_offered"].add(c.get("name"))
            c = chosen(r)
            if c is not None:
                T["acts"].append((i, c.get("action"), c.get("name")))
                if c.get("action") == "cast" and c.get("name") in tutors:
                    T["tutors_cast"].add(c.get("name"))
    out = []
    prev_line = None
    for n, t in enumerate(order, 1):
        T = turns[t]
        recs = [x for x in T["records"] if x["line"]]
        line0 = recs[0]["line"] if recs else None
        seen = []
        for x in recs:
            if not seen or seen[-1] != x["line"]:
                seen.append(x["line"])
        line_end = seen[-1] if seen else None
        hand0 = T["hand0"] or []
        me0 = T["me0"] or {}
        vis = visible(me0)
        library = [c for c in deck if c not in vis]
        missing = (recs[0]["missing"] or []) if recs else []
        unreach = []
        if line0 in lines and missing:
            ln = lines[line0]
            for pc in missing:
                cards = slot_cards(ln, pc)
                if any(c in hand0 for c in cards):
                    continue
                if not any(tn in hand0 and c in library and rog.tutor_finds(tutors[tn], c, cat)
                           for tn in tutors for c in cards):
                    unreach.append(pc)
        sh = Shim(cat, hand0)
        offline = []
        target_cards = set()
        if line0 in lines:
            ln = lines[line0]
            target_cards = {c for pc in ln.pieces for c in slot_cards(ln, pc)}
        for (i, action, card) in T["acts"]:
            if action != "cast" or card in target_cards or card in tutors or card in (rog.THRASIOS, rog.ROGRAKH):
                continue
            if rog.mana_card(sh, card) or card in ("Lotus Petal", "Elvish Spirit Guide"):
                continue
            offline.append(card)
        unused = sorted(T["tutors_offered"] - T["tutors_cast"])
        out.append({"own_turn": n, "game_turn": t, "line": line0, "line_end": line_end, "lines": seen,
                    "missing": missing, "unreachable": unreach, "all_unreachable": bool(missing) and len(unreach) == len(missing),
                    "nexts": [x["next"] for x in recs if x.get("next")][:12],
                    "engine": next((x["engine"] for x in recs if x.get("engine")), None),
                    "exec_steps": sorted({x["step"] for x in recs if x.get("step")}),
                    "acts": [f"{a}:{c}" for (_, a, c) in T["acts"]], "offline_casts": offline,
                    "tutors_in_hand": sorted(h for h in hand0 if h in tutors), "tutors_unused": unused,
                    "flip_from_prev": prev_line is not None and line0 is not None and line0 != prev_line,
                    "flips_in_turn": max(0, len(seen) - 1)})
        if line_end:
            prev_line = line_end
    return name, out


def game_result(gdir: Path):
    g = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    w = g.get("winner")
    ot = own_turn(gdir, w, g.get("winner_seat"))[0] if w else None
    return w, ot


def replay_lines(seat_file: Path):
    """Target line per own turn named by the working tree's pilot on the recorded rows (memory kept across rows)."""
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    rows = [json.loads(x) for x in seat_file.read_text(encoding="utf-8").splitlines() if x.strip()]
    name = rows[0]["player"]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic-goldfish.toml"))
    cmd, dl = deck_lines("rogthras")
    a.on_game_start(SeatInfo(game_id="r", seat=rows[0]["seat"], name=name, commander=" + ".join(cmd), decklist=dl))
    per: dict[int, list] = defaultdict(list)
    nexts: dict[int, list] = defaultdict(list)
    commits: dict[int, list] = defaultdict(list)
    for k, r in enumerate(rows, 1):
        if r.get("active_player") != name or "MAIN" not in str(r.get("step") or ""):
            continue
        if r.get("decision_type") != "GAME_SELECT" or not ((r.get("legal") or {}).get("choices")):
            continue
        req = _replay(r)
        req.player_name = name
        req.seq = k
        try:
            d = a.decide(req)
        except Exception as e:  # noqa: BLE001
            continue
        rl = (json.loads(d.plan or "{}") or {}).get("rog_lines") or {}
        dev = rl.get("develop") if isinstance(rl.get("develop"), dict) else {}
        ln = (dev or {}).get("line") or rl.get("line")
        if ln:
            per[int(r["turn"])].append(ln)
        if (dev or {}).get("next"):
            nexts[int(r["turn"])].append(dev["next"])
        if str((dev or {}).get("commit") or "").startswith("switched"):
            commits[int(r["turn"])].append(dev["commit"])
    out = []
    for t in sorted(per):
        out.append({"game_turn": t, "line": per[t][0], "lines": list(dict.fromkeys(per[t])), "nexts": nexts[t][:6],
                    "switches": commits[t]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pattern")
    ap.add_argument("--json")
    ap.add_argument("--replay", action="store_true")
    args = ap.parse_args()
    cat = catalogue()
    deck = decklist()
    seats = []
    for run in sorted(glob.glob(str(ROOT / args.pattern) if not Path(args.pattern).is_absolute() else args.pattern)):
        for gdir in sorted(Path(run).glob("20[0-9][0-9]*")):
            if not (gdir / "game.json").exists():
                continue
            winner, wturn = game_result(gdir)
            for sf in sorted((gdir / "decisions").glob("seat*.jsonl")):
                res = seat_turns(gdir, sf, cat, deck)
                if res is None:
                    continue
                name, turns = res
                s = {"run": Path(run).name, "game": gdir.name, "seat": name, "seat_file": str(sf),
                     "won": winner == name, "winner": winner, "winner_own_turn": wturn, "turns": turns}
                if args.replay:
                    s["replay"] = replay_lines(sf)
                seats.append(s)
    # ---- statistics
    c = Counter()
    trig = Counter()
    for s in seats:
        c["seats"] += 1
        c["wins"] += s["won"]
        prev = None
        for t in s["turns"]:
            if not t["line"]:
                continue
            c["turns_with_line"] += 1
            c["flip_turns"] += t["flip_from_prev"]
            c["in_turn_flips"] += t["flips_in_turn"]
            c["turns_in_turn_flip"] += t["flips_in_turn"] > 0
            if t["unreachable"]:
                c["turns_some_unreachable"] += 1
            if t["all_unreachable"]:
                c["turns_all_unreachable"] += 1
            if t["tutors_unused"]:
                c["turns_tutor_castable_unused"] += 1
            if t["offline_casts"]:
                c["turns_offline_casts"] += 1
                c["offline_casts"] += len(t["offline_casts"])
            if t["engine"]:
                c["turns_engine_assembled"] += 1
            if t["flip_from_prev"] and prev is not None:
                if len(t["missing"]) == len(prev["missing"]):
                    trig["same missing count (tie: target forgotten at turn start)"] += 1
                elif len(t["missing"]) < len(prev["missing"]):
                    trig["new line has fewer missing"] += 1
                else:
                    trig["new line has MORE missing"] += 1
                if prev["engine"]:
                    trig["previous turn had an assembled engine"] += 1
            prev = t
    seats_flip = sum(1 for s in seats if any(t["flip_from_prev"] for t in s["turns"]))
    print(f"RogThras goldfish seats: {c['seats']} (wins {c['wins']}); seats with a cross-turn flip: {seats_flip}")
    for k in ("turns_with_line", "flip_turns", "turns_in_turn_flip", "in_turn_flips", "turns_some_unreachable",
              "turns_all_unreachable", "turns_tutor_castable_unused", "turns_offline_casts", "offline_casts",
              "turns_engine_assembled"):
        print(f"  {k}: {c[k]}")
    print("  flip triggers:")
    for k, v in trig.most_common():
        print(f"    {k}: {v}")
    off = Counter(x for s in seats for t in s["turns"] for x in t["offline_casts"])
    print("  off-line casts by card:", dict(off.most_common(12)))
    unu = Counter(x for s in seats for t in s["turns"] for x in t["tutors_unused"])
    print("  castable tutors left uncast (turn count):", dict(unu.most_common()))
    unr = Counter(x for s in seats for t in s["turns"] for x in t["unreachable"])
    print("  unreachable missing pieces (turn count):", dict(unr.most_common()))
    wins = [s["winner_own_turn"] for s in seats if s["won"]]
    if wins:
        print(f"  RogThras win own turns: {sorted(wins)} median {statistics.median(wins)}")
    if args.replay:
        rf = sum(1 for s in seats for a, b in zip(s["replay"], s["replay"][1:]) if a["line"] and b["line"] and b["line"] != a["lines"][-1])
        rt = sum(1 for s in seats for t in s["replay"] if t["line"])
        rin = sum(1 for s in seats for t in s["replay"] if len(t["lines"]) > 1)
        print(f"  replay (working tree): turns with a line {rt}, cross-turn flips {rf}, turns with an in-turn flip {rin}")
        steps = Counter(n.split(" ")[0] if not n.startswith("side") else "side tutor" for s in seats for t in s["replay"]
                        for n in t["nexts"])
        print("  replay planner steps (first six a turn):", dict(steps.most_common()))
    if args.json:
        Path(args.json).write_text(json.dumps(seats, indent=1, default=list), encoding="utf-8")


if __name__ == "__main__":
    main()
