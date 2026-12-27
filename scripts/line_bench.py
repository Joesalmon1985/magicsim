"""Line bench (brief LEL-001, step 2): play chosen positions through the real XMage engine and the real pilot.

Each scenario (`scenarios/<deck>/*.toml`) is a position plus an expected outcome. The bench writes the position as an
engine scenario file (engine patch 0011: the cards come from the seat's own deck), starts one real game per scenario
with the pilot against three inert seats, and reads the result from the game record: won, on which own turn, the
plans made and dropped, payments XMage refused, and the time taken. Scenarios run in parallel shards (at most 4, each
on its own port range), so a suite takes minutes.

    .\\.venv\\Scripts\\python.exe scripts\\line_bench.py --deck bluefarm --label b1
    .\\.venv\\Scripts\\python.exe scripts\\line_bench.py --deck bluefarm --only oracle --label b2 --shards 2
    .\\.venv\\Scripts\\python.exe scripts\\line_bench.py --deck bluefarm --label b1 --summary-only

Scenario file:

    id = "oc-l1"                       # unique; defaults to the file name
    line = "oracle_consultation"       # the catalogue line it tests (docs/cedh/<deck>/lines.md)
    level = 1                          # brief levels 1-7, or 0 for a bug or interaction scenario
    expect = "win"                     # win: win within own_turns | lose_not: the pilot must not lose | setup
    own_turns = 1                      # 0: before its own first turn (then first = "<seat>" names who starts)
    not_before = 1                     # a win on an earlier own turn is a failure too (a win that had to be held)
    pace = "shielded"                  # played only with --pace shielded: how the pilot goes about its win (csi/pace.py)
    note = "all pieces and mana ready"
    [position.BlueFarm]                # any seat by name; the pilot's seat starts and skips its first draw
    hand = ["Thassa's Oracle", "Demonic Consultation"]
    battlefield = ["Underground Sea", "Volcanic Island", "Tundra"]
    tapped = []
    graveyard = []
    exile = []
    library_top = []
    life = 40

A `setup` scenario also needs `[check]` (for example `hand_min = 12`, `life_min = 10`, `battlefield_has = [..]`),
read from the pilot's last decision of the turn limit. `expect = "happened"` needs `[result]`, read from the engine's log
(scripts/scenario_facts.py, words in scenarios/regression/README.md), and may have `[needs]`: without them the situation did not
come about and the scenario is an ERROR, not a result. `pilots = ["RogSi"]` seats the rounds' pilots at the other places named.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from train_round import AGENT  # noqa: E402
from goldfish_gate import PILOT as GATE_PILOT, _loss, own_turns  # noqa: E402

PILOT = dict(GATE_PILOT, rogsi="RogSi", hashaton="Hashaton")

PY = sys.executable
MAX_SHARDS = 4
PORT_BASE = 18600            # clear of the goldfish gate (17600+) and the lab default (17171)
SEAT_ORDER = ("bluefarm", "kinnan", "sisay", "rogthras", "rogsi", "hashaton")


def agent_of(deck: str, interactive: bool = False) -> str:
    """The agent config the training rounds give the deck (train_round.AGENT), for goldfish games or for interactive ones."""
    return AGENT["ia" if interactive else "gf", PILOT[deck]]


def deck_file(deck: str) -> Path:
    p = ROOT / "decks" / "benchmark" / "cedh-pod-v1" / f"{deck}.txt"
    return p if p.exists() else p.parent.parent / "cedh-six-v1" / p.name


def load_scenarios(deck: str, only: str | None = None, folder: str | None = None) -> list[dict]:
    """The deck's scenarios (``scenarios/<deck>``), or those of ``folder`` (the combo audit's positions, one file prefix
    per deck: select them with ``only``)."""
    out = []
    for path in sorted((ROOT / folder if folder else ROOT / "scenarios" / deck).glob("*.toml")):
        with path.open("rb") as f:
            sc = tomllib.load(f)
        sc.setdefault("id", path.stem)
        sc["path"] = str(path.relative_to(ROOT))
        if only and not any(o in sc["id"] or o == str(sc.get("line")) for o in only.split(",")):
            continue
        assert sc.get("expect") in ("win", "lose_not", "setup", "happened"), f"{path}: expect must be win, lose_not, setup or happened"
        assert "position" in sc, f"{path}: no [position.<seat>]"
        out.append(sc)
    ids = [s["id"] for s in out]
    assert len(ids) == len(set(ids)), "scenario ids must be unique"
    return out


# A position may name a card its owner's deck does not hold ("a creature that can block", an opponent's Deafening Silence),
# but the engine places only cards of the seat's own deck, and starts no game otherwise. For an inert seat the bench plays a
# copy of its deck in which cards no position uses make room for those cards; the decks under decks/ are never changed. The
# blocker stand-in becomes a creature a deck may hold any number of.
STAND_IN = "Memnite"
BODY = "Persistent Petitioners"         # 1/3, its ability needs mana an inert seat never spends


def _foreign(names: list, seat: str) -> set:
    """Cards outside the colours of the seat's deck (a clone's copy of another player's legend): no deck of
    that seat may hold them, so a creature body stands in."""
    from commander_lab.catalogue import Catalogue
    cat = Catalogue.load(ROOT / "data" / "catalogue" / "lab-decks-v1.json")

    def colours(n: str) -> set:
        return set((cat.get(n) or {}).get("color_identity") or [])
    deck = next(d for d, s in PILOT.items() if s == seat)
    lines = deck_file(deck).read_text(encoding="utf-8").splitlines()
    own = set().union(*(colours(re.sub(r"^\d+ ", "", ln).split(" (")[0].strip()) for ln in lines if ln[:1].isdigit()))
    return {n for n in set(names) if own and not colours(n) <= own}


def _bodies(pos: dict, seat: str) -> dict:
    off = _foreign(pos.get("battlefield") or [], seat)
    if off:
        print(f"note: {seat}: {', '.join(sorted(off))} outside its colours, a creature stands in", flush=True)
        pos = dict(pos, **{z: [STAND_IN if n in off else n for n in pos.get(z) or []] for z in ("battlefield", "tapped") if z in pos})
    if STAND_IN not in (pos.get("battlefield") or []):
        return pos
    names = [BODY if n == STAND_IN else n for n in pos["battlefield"]]
    room = 60                           # of 98 cards; the scenario's own number is noted when it is larger
    if names.count(BODY) > room:
        print(f"note: {seat}: {names.count(BODY)} blockers asked, {room} placed (a deck holds no more)", flush=True)
        names = [n for n in names if n != BODY] + [BODY] * room
    tapped = [BODY if n == STAND_IN else n for n in pos.get("tapped") or []]
    tapped = [n for n in tapped if n != BODY] + [BODY] * min(tapped.count(BODY), names.count(BODY))
    return dict(pos, battlefield=names, tapped=tapped)


def seat_decks(scenarios: list[dict], pilot: str, out_dir: Path) -> dict[str, str]:
    """{seat: path} of the inert seats' bench decks that had to make room for a position's cards."""
    out = {}
    for deck, seat in PILOT.items():
        if seat == pilot:
            continue
        used, want = set(), {}
        lines = deck_file(deck).read_text(encoding="utf-8").splitlines()
        name = {i: re.sub(r"^\d+ ", "", ln).split(" (")[0].strip() for i, ln in enumerate(lines) if ln[:1].isdigit()}
        for sc in scenarios:
            pos = _bodies(sc["position"].get(seat) or {}, seat)
            cards = [n for z in ("battlefield", "hand", "graveyard", "exile", "library_top") for n in pos.get(z) or []]
            used |= set(cards)
            for n in set(cards) - set(name.values()):
                want[n] = max(want.get(n, 0), cards.count(n))
        if not want:
            continue
        start = next(i for i, ln in enumerate(lines) if ln.strip() == "Deck")
        free = [i for i in name if i > start and name[i] not in used and lines[i].startswith("1 ")]
        need = sum(want.values())
        assert len(free) >= need, f"{seat}: no room for {need} cards"
        gone = set(free[-need:])
        text = [ln for i, ln in enumerate(lines) if i not in gone] + [f"{k} {n}" for n, k in sorted(want.items())]
        p = out_dir / f"{deck}-bench.txt"
        p.write_text("\n".join(text) + "\n", encoding="utf-8")
        out[seat] = str(p).replace("\\", "/")
    return out


def _count(lines: list[str]) -> int:
    return sum(1 for ln in lines if ln[:1].isdigit())


def _names(deck: str) -> list[str]:
    lines = deck_file(deck).read_text(encoding="utf-8").splitlines()
    return [re.sub(r"^\d+ ", "", ln).split(" (")[0].strip() for ln in lines if ln[:1].isdigit()]


def playable(scenarios: list[dict], deck: str) -> list[dict]:
    """The scenarios whose pilot position holds only cards of the pilot's deck: the engine places nothing else (no
    tokens) and starts no game, which the bench would wait out for an hour. The others are named, never dropped silently."""
    own, out = set(_names(deck)), []
    for sc in scenarios:
        pos = sc["position"].get(PILOT[deck]) or {}
        off = sorted({n for z in ("battlefield", "hand", "graveyard", "exile", "library_top") for n in pos.get(z) or []} - own)
        if off:
            print(f"NOT RUN: {sc['id']}: {', '.join(off)} not in {PILOT[deck]}'s deck", flush=True)
        else:
            out.append(sc)
    return out


def _small_library(pos: dict, deck: str) -> dict:
    """A library of ten cards or fewer: the deck's other cards go to exile, in the decklist's order."""
    size = pos.get("library_size")
    if not size or size > 10:
        return pos
    used = {n for z in ("battlefield", "hand", "graveyard", "exile", "library_top") for n in pos.get(z) or []}
    lines = deck_file(deck).read_text(encoding="utf-8").splitlines()
    command = _count(lines[:next(i for i, ln in enumerate(lines) if ln.strip() == "Deck")])
    free = [n for n in _names(deck)[command:] if n not in used]       # the commanders stay in the command zone
    return dict(pos, exile=(pos.get("exile") or []) + free[:max(0, len(free) - (size - len(pos.get("library_top") or [])))])


def position_text(sc: dict, pilot: str) -> str:
    lines = [f"# {sc['id']}: {sc.get('note', '')}"]
    for seat, pos in sc["position"].items():
        pos = _bodies(pos, seat) if seat != pilot else _small_library(pos, next(d for d, n in PILOT.items() if n == seat))
        lines.append(f"[{seat}]")
        if seat == sc.get("first", pilot):
            lines.append("start = yes")
        if seat == pilot:
            lines.append("skip_draw = " + ("no" if pos.get("draw_first") else "yes"))
        for key in ("life", "hand", "battlefield", "tapped", "graveyard", "exile", "library_top"):
            if key not in pos:
                continue
            v = pos[key]
            if isinstance(v, list):
                for name in v:
                    assert "|" not in name, name
                v = " | ".join(v)
            lines.append(f"{key} = {v}")
    return "\n".join(lines) + "\n"


def seat_table(text: str, deck: str, scenarios: list[dict], pilots: tuple[str, ...]) -> str:
    """The config's seats, with a place for every seat a position names (a goldfish config has only three of the other five
    decks) and the rounds' interactive pilots at the places in ``pilots``. Unchanged when neither is asked for."""
    head, *seats = re.split(r"^(?=\[\[seats\]\])", text, flags=re.M)
    have = [re.search(r'^name = "(\w+)"', s, flags=re.M)[1] for s in seats]
    named = list(dict.fromkeys([*pilots, *(s for sc in scenarios for s in sc["position"])]))
    if not pilots and set(named) <= set(have):
        return text
    others = [n for n in named if n != PILOT[deck]]
    assert len(others) <= 3 and set(others) <= set(PILOT.values()), f"no table for {others}"
    others += [n for n in have if n != PILOT[deck] and n not in others][:3 - len(others)]
    deck_of = {n: d for d, n in PILOT.items()}
    out = []
    for n in others:
        kind = f'type = "competitive"\nagent_config = "{agent_of(deck_of[n], True)}"' if n in pilots else 'type = "inert"'
        out.append(f'[[seats]]\nname = "{n}"\n{kind}\ndeck = "{deck_file(deck_of[n]).relative_to(ROOT).as_posix()}"\n\n')
    return head + "".join(out) + seats[have.index(PILOT[deck])]


def bench_config(deck: str, scenarios: list[dict], out_dir: Path, agent: str, recording: str,
                 interactions: int = 750, max_decisions: int = 1500, pilots: tuple[str, ...] = (), turns: int = 0) -> Path:
    text = (ROOT / "configs" / "cedh" / f"goldfish-{deck}.toml").read_text(encoding="utf-8")
    if "lazy_card_copy" not in text:       # Blue Farm's file is frozen (tests/test_reference_freeze.py): only this copy gets them
        text = re.sub(r"^(shared_view_copy_playable = true.*)$", r"\1\nprompt_only_views = true\nlazy_card_copy = true\n"
                      r"turn_snapshots = true\ndata_only_spectator = true\nmana_effects_once = true", text, count=1, flags=re.M)
    text = re.sub(r'^agent_config = "configs/agents/[\w-]+\.toml"', f'agent_config = "{agent}"', text, count=1,
                  flags=re.M)
    assert agent in text
    text = seat_table(text, deck, scenarios, tuple(pilots))
    text = text.replace('recording = "benchmark"', f'recording = "{recording}"')
    text = text.replace("rotate_seats = true", "rotate_seats = false")
    assert "rotate_seats = false" in text
    pos_dir = out_dir / "positions"
    pos_dir.mkdir(parents=True, exist_ok=True)
    files = []
    pilot = PILOT[deck]
    for sc in scenarios:
        p = pos_dir / f"{sc['id']}.txt"
        p.write_text(position_text(sc, pilot), encoding="utf-8")
        files.append(str(p).replace("\\", "/"))
    for seat, path in seat_decks(scenarios, pilot, out_dir).items():
        old = next(d for d, n in PILOT.items() if n == seat)
        text = text.replace(f'"{deck_file(old).relative_to(ROOT).as_posix()}"', json.dumps(path))
    limit = max(1, *(int(sc.get("own_turns", 1)) for sc in scenarios))
    head = ("[game]\n"
            f"max_turns = {turns or 4 * limit}\n"
            f"max_decisions_per_seat = {max_decisions}\n"
            f"bridge_max_interactions_per_turn = {interactions}\n"
            "stall_minutes = 10\n"
            "scenario_files = [" + ", ".join(json.dumps(f) for f in files) + "]\n")
    text = re.sub(r"^stall_minutes = .*$", "", text, flags=re.M)
    text = re.sub(r"^\[game\]\n", head, text, count=1, flags=re.M)
    text = re.sub(r"^games = \d+", f"games = {len(scenarios)}", text, count=1, flags=re.M)
    text = re.sub(r"^concurrency = \d+", "concurrency = 1", text, count=1, flags=re.M)
    cfg = out_dir / "bench.toml"
    cfg.write_text(text, encoding="utf-8")
    (out_dir / "scenarios.json").write_text(json.dumps(scenarios, indent=1), encoding="utf-8")
    return cfg


def run(deck: str, label: str, scenarios: list[dict], shards: int, agent: str, recording: str,
        port_base: int = PORT_BASE, interactions: int = 750, max_decisions: int = 1500, seed: int = 4242,
        pilots: tuple[str, ...] = (), turns: int = 0) -> None:
    out_dir = ROOT / "runs" / f"bench-{label}-configs"
    cfg = bench_config(deck, scenarios, out_dir, agent, recording, interactions, max_decisions, pilots, turns)
    from commander_lab.pool import workers_that_fit

    shards = workers_that_fit(max(1, min(shards, MAX_SHARDS, len(scenarios))))      # each is a server and its clients
    procs = []
    for k in range(shards):
        base = port_base + 100 * k
        env = dict(os.environ, COMMANDER_LAB_PORT_BASE=str(base))
        if shards > 1:
            env["COMMANDER_LAB_SHARD"] = f"{k}/{shards}"
        log = open(ROOT / "runs" / f"bench-{label}-{k}.log", "w", encoding="utf-8")
        cmd = [PY, "-m", "commander_lab", "sim", "--config", str(cfg), "--games", str(len(scenarios)),
               "--run-id", f"bench-{label}", "--seed", str(seed)]
        procs.append((k, subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT), log))
        print(f"{time.strftime('%H:%M:%S')} started shard {k + 1}/{shards} ({len(scenarios)} scenarios)", flush=True)
        time.sleep(4)
    for k, p, log in procs:
        p.wait()
        log.close()
        print(f"{time.strftime('%H:%M:%S')} shard {k + 1} finished (exit {p.returncode})", flush=True)


def _rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return out


def plan_events(rows: list[dict]) -> dict:
    made, dropped, refused, errors = 0, [], [], []
    for r in rows:
        plan = r.get("plan") or {}
        if isinstance(plan, str):
            try:
                plan = json.loads(plan)
            except json.JSONDecodeError:
                plan = {}
        tp = plan.get("turn_plan") if isinstance(plan, dict) else None
        if isinstance(tp, dict):
            ev = str(tp.get("event") or "")
            if ev.startswith("planned"):
                made += 1
            if "abandon" in ev:
                dropped.append(f"T{r.get('turn')}: {ev}"[:160])
        if r.get("accepted") is False or r.get("engine_error"):
            refused.append(f"T{r.get('turn')} {r.get('decision_type')}: {str(r.get('engine_error') or 'refused')[:100]}")
        if r.get("invalid_attempts"):
            errors.append(f"T{r.get('turn')} invalid x{r.get('invalid_attempts')}")
    return {"plans": made, "dropped": dropped, "refused": refused, "invalid": errors}


def summarise(deck: str, label: str) -> list[dict]:
    out_dir = ROOT / "runs" / f"bench-{label}-configs"
    scenarios = json.loads((out_dir / "scenarios.json").read_text(encoding="utf-8"))
    pilot = PILOT[deck]
    run_dir = ROOT / "runs" / f"bench-{label}"
    games = {}
    for g in run_dir.glob("20[0-9]*") if run_dir.exists() else []:
        m = re.search(r"-g(\d+)-", g.name)
        if m:
            games[int(m.group(1)) - 1] = g
    res = []
    for i, sc in enumerate(scenarios):
        row = {"id": sc["id"], "line": sc.get("line"), "level": sc.get("level"), "expect": sc["expect"],
               "limit": int(sc.get("own_turns", 1))}
        g = games.get(i)
        if g is None or not (g / "game.json").exists():
            row.update(result="ERROR", why="no game record")
            res.append(row)
            continue
        meta = json.loads((g / "game.json").read_text(encoding="utf-8"))
        seat = next((s.get("seat") for s in meta.get("seats") or [] if isinstance(s, dict) and s.get("name") == pilot), 0)
        rows = _rows(g / "decisions" / f"seat{seat}.jsonl")
        n = own_turns(g, pilot, seat)
        winner = meta.get("winner")
        lat = [r["latency_ms"] for r in rows if isinstance(r.get("latency_ms"), (int, float))]
        ev = plan_events(rows)
        row.update(game=g.name, own_turn=n, winner=winner, status=meta.get("status"),
                   reason=meta.get("termination_reason"), decisions=len(rows),
                   latency_mean=round(statistics.mean(lat), 1) if lat else None,
                   latency_max=round(max(lat), 1) if lat else None, **ev,
                   seconds=round(float(meta.get("duration_s") or 0), 1))
        lost = pilot in (meta.get("elimination_order") or []) or (winner and winner != pilot)
        if sc["expect"] == "win":
            ok = winner == pilot and int(sc.get("not_before", 1)) <= n <= row["limit"]
            why = (f"won on own turn {n}" if winner == pilot else
                   f"lost ({_loss(g, pilot)})" if lost else f"no win by own turn {row['limit']} ({meta.get('termination_reason')})")
        elif sc["expect"] == "lose_not":
            ok = not lost
            why = "did not lose" if ok else f"lost ({_loss(g, pilot)})"
        elif sc["expect"] == "happened":
            from scenario_facts import verdict
            got, why = verdict(g, sc)
            if got == "NOT RUN":
                row.update(result="ERROR", why=why)
                res.append(row)
                continue
            ok = got == "PASS"
        else:
            ok, why = check_setup(sc, rows, winner == pilot, row)
        if not rows:                        # nobody played: "did not lose" would be true of a game that never ran
            row.update(result="ERROR", why=f"not played ({meta.get('termination_reason')})")
            res.append(row)
            continue
        broke = pilot_errors(g, seat)
        if broke:                           # the pilot plays on without the layer that broke: never a clean result
            ok, why = False, f"{why}; PILOT ERROR {broke}"
        row.update(result="PASS" if ok else "FAIL", why=why)
        res.append(row)
    return res


def pilot_errors(g: Path, seat: int) -> str:
    """Errors a pilot layer raised in this game (the agent swallows them and counts them in agents.json, by seat)."""
    p = g / "agents.json"
    own = (json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}).get(str(seat)) or {}
    return ", ".join(f"{k} x{v}" for k, v in (own.get("unsupported") or {}).items() if "_error:" in k)


def check_setup(sc: dict, rows: list[dict], won: bool, row: dict | None = None) -> tuple[bool, str]:
    if won:
        return True, "won (setup exceeded)"
    chk = sc.get("check") or {}
    last = rows[-1] if rows else {}
    obs = (last.get("next_observation") or last.get("observation") or {})
    me = next((p for p in obs.get("board") or [] if p.get("is_you")), {})
    hand = me.get("hand") or []
    hand_n = me.get("hand_size", len(hand))
    life = me.get("life")
    bf = [c.get("name") for c in me.get("battlefield") or []]
    fails = []
    if "hand_min" in chk and hand_n < chk["hand_min"]:
        fails.append(f"hand {hand_n} < {chk['hand_min']}")
    if "life_min" in chk and (life is None or life < chk["life_min"]):
        fails.append(f"life {life} < {chk['life_min']}")
    if "refused_max" in chk and len((row or {}).get("refused") or []) > chk["refused_max"]:
        fails.append(f"{len(row['refused'])} refused payments or engine errors")
    for name in chk.get("battlefield_has", []):
        if name not in bf:
            fails.append(f"{name} not on the battlefield")
    names = [c.get("name") if isinstance(c, dict) else c for c in obs.get("your_hand") or hand]
    fails += [f"{name} not in hand" for name in chk.get("hand_has", []) if name not in names]
    return (not fails), ("; ".join(fails) or f"set up: hand {hand_n}, life {life}")


def table(res: list[dict]) -> str:
    n_pass = sum(r["result"] == "PASS" for r in res)
    lines = [f"**{n_pass} / {len(res)} passed**", "",
             "| Scenario | Line | Level | Result | Why | Plans / dropped | Refused | Decisions | Latency mean / max | s |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in res:
        lines.append(f"| {r['id']} | {r.get('line')} | {r.get('level')} | {r['result']} | {r.get('why')} | "
                     f"{r.get('plans', '-')} / {len(r.get('dropped') or [])} | {len(r.get('refused') or [])} | "
                     f"{r.get('decisions', '-')} | {r.get('latency_mean', '-')} / {r.get('latency_max', '-')} | "
                     f"{r.get('seconds', '-')} |")
    detail = [r for r in res if r["result"] != "PASS" or r.get("dropped") or r.get("refused")]
    if detail:
        lines += ["", "Details:"]
        for r in detail:
            lines.append(f"- {r['id']} ({r.get('game', '-')}): {r.get('why')}; dropped {r.get('dropped')}; "
                         f"refused {r.get('refused')[:3] if r.get('refused') else []}")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--deck", default="bluefarm", choices=SEAT_ORDER)
    ap.add_argument("--label", required=True)
    ap.add_argument("--only", help="comma-separated scenario id substrings or line ids")
    ap.add_argument("--dir", help="folder of scenario files relative to the repository (default scenarios/<deck>)")
    ap.add_argument("--shards", type=int, default=4)
    ap.add_argument("--agent-config", help="the pilot's agent config (default: the one the training rounds use)")
    ap.add_argument("--interactive", action="store_true", help="the rounds' interactive config of the deck instead of the goldfish one")
    ap.add_argument("--pace", choices=("fast", "shielded", "patient"), help="play the scenarios written for this pace, and hold the pilot to it")
    ap.add_argument("--recording", default="full", choices=("full", "training", "benchmark", "minimal"))
    ap.add_argument("--summary-only", action="store_true")
    ap.add_argument("--port-base", type=int, default=PORT_BASE,
                    help=f"first COMMANDER_LAB_PORT_BASE (default {PORT_BASE}); shards use +100 each")
    ap.add_argument("--interactions", type=int, default=750,
                    help="bridge_max_interactions_per_turn (3000 in the training configs)")
    ap.add_argument("--max-decisions", type=int, default=1500, help="max_decisions_per_seat")
    ap.add_argument("--seed", type=int, default=4242, help="the libraries' order and the engine's random numbers")
    args = ap.parse_args()
    globals()["PORT_BASE"] = args.port_base
    if not args.summary_only:
        scenarios = load_scenarios(args.deck, args.only, args.dir)
        scenarios = [s for s in playable(scenarios, args.deck) if s.get("pace") == args.pace]
        if args.pace:
            args.interactive = True                 # against opponents who do nothing no win is held
            os.environ["COMMANDER_LAB_PACE"] = args.pace
        assert scenarios, "no scenarios selected"
        run(args.deck, args.label, scenarios, args.shards, args.agent_config or agent_of(args.deck, args.interactive),
            args.recording, args.port_base, args.interactions, args.max_decisions, args.seed)
    res = summarise(args.deck, args.label)
    text = table(res)
    (ROOT / "runs" / f"bench-{args.label}.md").write_text(text + "\n", encoding="utf-8")
    (ROOT / "runs" / f"bench-{args.label}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
