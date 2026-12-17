"""Blind human-versus-CSI-001 goldfish benchmark for Blue Farm (owner brief, 17 Dec 2026).

The owner replays up to 30 recorded CSI-001 goldfish games in the XMage client, with the same engine seed, seating,
decklists and inert opponents, only the Blue Farm pilot replaced by the human seat. Afterwards each human game is
compared with its AI game.

    human-bench prepare      choose the games, shuffle them, write the plan (once)
    human-bench next         play the next unplayed game (asks before each further game; Ctrl+C abandons one)
    human-bench status       how many games are done (reveals nothing about the AI games)
    human-bench verify       check, without a human, that the seeds and seating reproduce the AI games' opening hands
    human-bench replay H07   play one game again (an abandoned or broken one)

Blindness: everything that says which category a game is in, how the AI did, or where its record lives is kept in
`runs/human-bench/key.json`, which nothing here prints. `runs/` is not committed (the repo is public). The plan the
owner sees holds only neutral ids (H01..H30), engine seeds and seat names.

The game set:
- the 10 fastest and 10 slowest CSI-001 wins of the latest completed held-out goldfish batch (ties broken by a
  recorded random draw);
- up to 10 self-inflicted CSI-001 losses (the pilot lost by its own decisions: decking itself, a fatal payment, a
  failed Final Fortune), from recent batches first, one game per distinct deal.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RUNS = REPO / "runs"
BENCH = RUNS / "human-bench"
PLAN = BENCH / "plan.json"          # what the owner may see
KEY = BENCH / "key.json"            # never printed before the benchmark is complete
PROGRESS = BENCH / "progress.json"
CONFIGS = BENCH / "configs"
DECKS = REPO / "decks" / "benchmark" / "cedh-pod-v1"
PILOT = "BlueFarm"

# latest completed held-out batch (wins) and the CSI-001 batches with self-inflicted losses, most recent build first
WIN_BATCH = "gate-lel-held9"
LOSS_BATCHES = ["gate-lel-held8", "gate-bf-held7-csi", "gate-lel-dev40h", "gate-csi-dev40i", "gate-csi-dev40g",
                "gate-csi-dev40f", "gate-csi-fresh100", "gate-csi-clean5", "gate-csi-clean4", "gate-csi-dev10c"]
N_FAST, N_SLOW, N_LOSS = 10, 10, 10
PORT_BASE = "27171"                 # away from the gate shards' default port ranges
# the adversarial inert Gifts/Intuition choice (LEL-001 step 0) went in at 04fc1e4, 17 Dec 07:54
ADVERSARIAL_SINCE = "2026-12-17T07:54"

GATE_GAME = {                       # the goldfish gate's [game] settings, kept for parity
    "max_turns": 40, "max_decisions_per_seat": 6000, "bridge_max_interactions_per_turn": 3000, "engine_seed": True,
}


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _save(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1), encoding="utf-8")
    tmp.replace(p)


def _events(game_dir: Path):
    f = game_dir / "privileged" / "server_game_events.jsonl"
    if not f.exists():
        return
    with f.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def opening_hand(game_dir: Path) -> list[str] | None:
    """The pilot's first seven: its hand at its first mulligan question (before any mulligan is taken)."""
    for e in _events(game_dir):
        if e.get("type") == "decision" and e.get("player") == PILOT and "ulligan" in (e.get("message") or ""):
            for p in (e.get("state") or {}).get("players") or []:
                if p.get("name") == PILOT and p.get("hand"):
                    return sorted(c.get("name") for c in p["hand"])
            break
    # an AI seat's own decision record has the hand too (some server events carry no state)
    meta = game_dir / "game.json"
    if meta.exists():
        seats = [s["name"] for s in _load(meta).get("seats") or []]
        f = game_dir / "decisions" / f"seat{seats.index(PILOT)}.jsonl" if PILOT in seats else None
        if f and f.exists():
            with f.open(encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    r = json.loads(line)
                    if "ulligan" in (r.get("message") or ""):
                        hand = (r.get("observation") or {}).get("your_hand") or []
                        return sorted(c.get("name") for c in hand) or None
    return None


def first_board_hand(game_dir: Path) -> list[str] | None:
    """For `verify` (an inert seat keeps its seven): the pilot's hand at its first decision, while its library still
    holds the 91 undealt cards. Used when the engine's mulligan question never reached the seat."""
    meta = game_dir / "game.json"
    seats = [s["name"] for s in _load(meta).get("seats") or []] if meta.exists() else []
    f = game_dir / "decisions" / f"seat{seats.index(PILOT)}.jsonl" if PILOT in seats else None
    if not f or not f.exists():
        return None
    with f.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            for p in (json.loads(line).get("observation") or {}).get("board") or []:
                if p.get("is_you") and p.get("library_size") == 91 and len(p.get("hand") or []) == 7:
                    return sorted(c.get("name") for c in p["hand"])
            return None
    return None


def human_first_hand(game_dir: Path):
    """The human seat's seven as dealt. The server's mulligan prompt carries no state, so read the first later
    prompt that does: after a keep, the hand is the dealt seven while the library still holds 91 cards.
    Returns the sorted names, "mulligan" if the owner took a mulligan (the dealt seven is then not visible), or None."""
    for e in _events(game_dir):
        if e.get("type") != "decision" or e.get("player") != PILOT:
            continue
        if "ulligan" in (e.get("message") or ""):
            if (e.get("response") or {}).get("value") is True:
                return "mulligan"
            continue
        for p in (e.get("state") or {}).get("players") or []:
            if p.get("name") == PILOT:
                if p.get("library_size") == 91 and len(p.get("hand") or []) == 7:
                    return sorted(c.get("name") for c in p["hand"])
                return None
    return None


def _cast_pile_spell(game_dir: Path) -> bool:
    """Did the pilot resolve Gifts Ungiven or Intuition (the only place the inert seats' behaviour changed)?"""
    for e in _events(game_dir):
        msg = e.get("message") or ""
        if e.get("type") == "game_action" and msg.startswith(PILOT) and ("Gifts Ungiven" in msg or "Intuition" in msg) \
                and " casts " in msg:
            return True
    return False


def _game_record(batch: str, row: dict, category: str) -> dict:
    gdir = RUNS / f"{batch}-bluefarm" / row["game"]
    g = _load(gdir / "game.json")
    return {
        "category": category, "batch": batch, "game_dir": str(gdir.relative_to(REPO)).replace("\\", "/"),
        "engine_seed": g["engine_seed"], "run_seed": g.get("run_seed"), "seats": [s["name"] for s in g["seats"]],
        "pilot_seat": row["seat"], "agent_version": g.get("app_version"), "engine": g.get("engine"),
        "agent_type": g["seats"][row["seat"]].get("type"), "started_at": g.get("started_at"),
        "ai_own_turns": row.get("own_turns"), "ai_result": row.get("result"), "ai_why": row.get("why"),
        "ai_method": row.get("method"), "ai_opening_hand": opening_hand(gdir),
    }


def cmd_prepare(args) -> int:
    if PLAN.exists() and not args.force:
        print(f"A plan already exists ({PLAN}). Use `next` to carry on, or `prepare --force` to start over.")
        return 1
    tie_seed = secrets.randbelow(2**31)
    rng = random.Random(tie_seed)
    rows = [r for r in _load(RUNS / f"{WIN_BATCH}.json")["bluefarm"] if r["result"] == "PASS"]
    for r in rows:
        r["_tie"] = rng.random()
    fast = sorted(rows, key=lambda r: (r["own_turns"], r["_tie"]))[:N_FAST]
    rest = [r for r in rows if r not in fast]
    slow = sorted(rest, key=lambda r: (-r["own_turns"], r["_tie"]))[:N_SLOW]
    chosen = [_game_record(WIN_BATCH, r, "fastest_win") for r in fast] + \
             [_game_record(WIN_BATCH, r, "slowest_win") for r in slow]
    deals = {(c["engine_seed"], tuple(c["seats"])) for c in chosen}
    losses = []
    for batch in LOSS_BATCHES:                       # most recent build first; one game per distinct deal
        f = RUNS / f"{batch}.json"
        if not f.exists():
            continue
        for r in _load(f)["bluefarm"]:
            if not (r.get("why") or "").startswith("pilot lost"):
                continue
            if not (RUNS / f"{batch}-bluefarm" / r["game"]).is_dir():
                continue
            rec = _game_record(batch, r, "self_inflicted_loss")
            deal = (rec["engine_seed"], tuple(rec["seats"]))
            if deal in deals or len(losses) >= N_LOSS:
                continue
            gdir = REPO / rec["game_dir"]
            rec["inert_behaviour_same_as_now"] = rec["started_at"] >= ADVERSARIAL_SINCE or not _cast_pile_spell(gdir)
            deals.add(deal)
            losses.append(rec)
    chosen += losses
    order_seed = secrets.randbelow(2**31)
    random.Random(order_seed).shuffle(chosen)
    key, plan = {"tie_seed": tie_seed, "order_seed": order_seed, "games": {}}, {"games": []}
    for i, c in enumerate(chosen, 1):
        gid = f"H{i:02d}"
        key["games"][gid] = c
        plan["games"].append({"id": gid, "engine_seed": c["engine_seed"], "seats": c["seats"]})
    plan["created"] = time.strftime("%Y-%m-%d %H:%M")
    _save(KEY, key)
    _save(PLAN, plan)
    if not PROGRESS.exists() or args.force:
        _save(PROGRESS, {"games": {}})
    for g in plan["games"]:
        write_config(g)
    print(f"Prepared {len(plan['games'])} games in random order (H01..H{len(plan['games']):02d}).")
    print("Run `human-bench verify` once (no human needed), then `human-bench next` to play.")
    return 0


def _deck(name: str) -> str:
    return f"decks/benchmark/cedh-pod-v1/{name.lower()}.txt"


def write_config(g: dict, pilot_type: str = "human", path: Path | None = None) -> Path:
    lines = [f"# Human benchmark game {g['id']}: you play {PILOT} against three inert seats (generated by",
             "# scripts/human_bench.py; same engine seed and seating as a recorded CSI-001 game).", "",
             "[game]", "max_runtime_minutes = 240", "stall_minutes = 120"]
    for k, v in GATE_GAME.items():
        lines.append(f"{k} = {str(v).lower() if isinstance(v, bool) else v}")
    lines += ["", "[sim]", "games = 1", "concurrency = 1", f"seed = {g['engine_seed']}", "rotate_seats = false", "",
              "[perf]", 'recording = "full"', ""]
    for name in g["seats"]:
        typ = pilot_type if name == PILOT else "inert"
        lines += ["[[seats]]", f'name = "{name}"', f'type = "{typ}"', f'deck = "{_deck(name)}"', ""]
    path = path or CONFIGS / f"{g['id']}.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _newest_play_dir(after: float) -> Path | None:
    cands = [d for d in RUNS.glob("play-*") if d.is_dir() and d.stat().st_mtime >= after - 2]
    return max(cands, key=lambda d: d.stat().st_mtime) if cands else None


def _watch_deal(gid: str, started: float, stop: threading.Event, verdict: dict) -> None:
    """While the game runs: compare the owner's first seven with the AI game's, and warn at once if they differ."""
    expected = _load(KEY)["games"][gid]["ai_opening_hand"]
    while not stop.is_set():
        d = _newest_play_dir(started)
        games = [x for x in d.iterdir() if x.is_dir()] if d else []
        for gdir in games:
            hand = human_first_hand(gdir)
            if hand == "mulligan":
                verdict["ok"] = None
                print(f"\n[human-bench] {gid}: you took a mulligan, so the deal check is skipped (that's fine).",
                      flush=True)
                return
            if hand is not None:
                verdict["ok"] = (hand == expected) if expected else None
                if verdict["ok"] is False:
                    print("\n" + "!" * 72 + f"\n DEAL CHECK FAILED for {gid}: this is not the recorded deal, so the game"
                          " cannot be compared.\n Press Ctrl+C to abandon it, and tell Claude.\n" + "!" * 72, flush=True)
                elif verdict["ok"]:
                    print(f"\n[human-bench] deal check for {gid}: OK (same opening seven as the recorded game).",
                          flush=True)
                return
        stop.wait(2)


def _outcome(play_dir: Path | None) -> dict:
    if not play_dir:
        return {}
    for gdir in play_dir.iterdir():
        f = gdir / "game.json"
        if f.exists():
            g = _load(f)
            return {"game_dir": str(gdir.relative_to(REPO)).replace("\\", "/"), "status": g.get("status"),
                    "winner": g.get("winner"), "turns": g.get("turns"), "reason": g.get("termination_reason")}
    return {"game_dir": str(play_dir.relative_to(REPO)).replace("\\", "/")}


def stop_leftovers() -> int:
    """End processes left running by an earlier benchmark game (an XMage spectator or bridge of a game whose client
    disconnected or was abandoned). Left alive, they reconnect under the same seat names and keep knocking the next
    game's seats off ("Disconnecting another user instance"). Only processes whose command line names one of this
    benchmark's own play directories are touched."""
    import psutil
    prog = _load(PROGRESS) if PROGRESS.exists() else {"games": {}}
    dirs = {Path(a["game_dir"]).parts[1] for v in prog["games"].values() for a in v.get("attempts", [])
            if a.get("game_dir") and len(Path(a["game_dir"]).parts) > 1}
    n = 0
    for proc in psutil.process_iter(["name", "cmdline"]):
        try:
            cmd = " ".join(proc.info["cmdline"] or [])
            if (proc.info["name"] or "").lower().startswith("java") and any(d in cmd for d in dirs if d.startswith("play-")):
                proc.terminate()
                n += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if n:
        print(f"[human-bench] stopped {n} leftover process(es) from an earlier benchmark game.", flush=True)
    return n


def play(gid: str) -> str:
    """Play one game; returns 'completed', 'abandoned' or 'failed'."""
    cfg = CONFIGS / f"{gid}.toml"
    stop_leftovers()
    # each game on its own port range, so nothing from an earlier game can reconnect to it
    port = int(PORT_BASE) + 40 * int(gid[1:])
    env = dict(os.environ, COMMANDER_LAB_PORT_BASE=str(port))
    started = time.time()
    stop, verdict = threading.Event(), {}
    watcher = threading.Thread(target=_watch_deal, args=(gid, started, stop, verdict), daemon=True)
    watcher.start()
    print(f"\n=== Game {gid} === (Ctrl+C abandons this game; you can replay it later)\n", flush=True)
    try:
        rc = subprocess.call([sys.executable, "-m", "commander_lab", "play", "--config", str(cfg)], cwd=REPO, env=env)
    except KeyboardInterrupt:
        rc = 130
    stop.set()
    out = _outcome(_newest_play_dir(started))
    if out.get("status") == "completed" or out.get("reason") == "max_turns":
        state = "completed"     # a game cut off at the 10-own-turn limit is a finished benchmark game (not won)
    else:
        state = "abandoned" if rc == 130 else "failed"
    if verdict.get("ok") is False:
        state = "deal_mismatch"
    if out.get("reason") == "max_turns":
        print("\n[human-bench] The game reached the turn limit (your 10th turn), so the server ended it and the client"
              " disconnected. That's expected: it counts as a finished game, not won within 10 turns.", flush=True)
    prev = _load(PROGRESS)["games"].get(gid, {}).get("attempts") or []
    blind = not any(a.get("turns") for a in prev)   # a replay after playing the deal once is no longer blind
    prog = _load(PROGRESS)
    prog["games"].setdefault(gid, {"attempts": []})["attempts"].append(
        {"state": state, "at": time.strftime("%Y-%m-%d %H:%M"), "deal_check": verdict.get("ok"), "blind": blind, **out})
    if state == "completed" or prog["games"][gid].get("state") != "completed":
        prog["games"][gid]["state"] = state
    _save(PROGRESS, prog)
    print(f"\n[human-bench] {gid}: {state}.", flush=True)
    return state


def _remaining() -> list[str]:
    done = {g for g, v in _load(PROGRESS)["games"].items() if v.get("state") == "completed"}
    return [g["id"] for g in _load(PLAN)["games"] if g["id"] not in done]


def cmd_next(args) -> int:
    if not PLAN.exists():
        print("No plan yet: run `human-bench prepare` first.")
        return 1
    while True:
        left = _remaining()
        total = len(_load(PLAN)["games"])
        if not left:
            print(f"All {total} games are done. Tell Claude: the benchmark is complete and ready for analysis.")
            return 0
        gid = left[0]
        print(f"[human-bench] {total - len(left)} of {total} done. Next: {gid}.")
        state = play(gid)
        if state == "deal_mismatch":
            print("Stopping: a deal did not match. Tell Claude before playing on.")
            return 2
        try:
            ans = input("\nPlay the next game now? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans not in ("y", "yes"):
            print("Paused. Run `human-bench next` whenever you want to carry on.")
            return 0


def cmd_replay(args) -> int:
    gid = args.id.upper()
    if gid not in {g["id"] for g in _load(PLAN)["games"]}:
        print(f"No game {gid} in the plan.")
        return 1
    play(gid)
    return 0


def cmd_status(args) -> int:
    if not PLAN.exists():
        print("No plan yet.")
        return 1
    prog = _load(PROGRESS)["games"]
    games = _load(PLAN)["games"]
    done = sum(1 for g in games if prog.get(g["id"], {}).get("state") == "completed")
    print(f"{done} of {len(games)} games completed.")
    for g in games:
        st = prog.get(g["id"], {}).get("state", "not played")
        print(f"  {g['id']}: {st}")
    return 0


def cmd_verify(args) -> int:
    """Reproduce each selected deal with an inert seat in the pilot's chair (no human, a turn or two) and compare the
    opening seven with the AI game's. Checks seeds, seating, decklists and engine together. One server, in-process."""
    sys.path.insert(0, str(REPO))
    from commander_lab.config import load_config
    from commander_lab.engine import Engine
    from commander_lab.factory import make_player
    from commander_lab.runner import make_server, new_game_id, prepare_seats, run_game

    os.environ["COMMANDER_LAB_PORT_BASE"] = PORT_BASE
    key = _load(KEY)["games"]
    ids = [i.upper() for i in args.ids] if args.ids else list(key)
    run_dir = BENCH / "verify" / time.strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    engine, results = Engine(), {}
    for gid in ids:                                   # a fresh server per game: one stuck game can't hold the rest
        g = next(x for x in _load(PLAN)["games"] if x["id"] == gid)
        cfg = load_config(write_config(g, pilot_type="inert", path=run_dir / f"{gid}.toml"))
        cfg.game.max_turns = 1
        cfg.game.max_runtime_minutes = 2              # the hand is known within seconds; never let a game run on
        cfg.game.stall_minutes = 1
        cfg.seats = prepare_seats(cfg, run_dir, log=lambda *_: None)
        server = make_server(cfg, engine, run_dir).start()
        try:
            game_id = new_game_id(1) + f"-{gid}"
            players = {i: p for i, s in enumerate(cfg.seats)
                       if (p := make_player(cfg, s, i, run_dir / game_id, cfg.sim.seed)) is not None}
            out = run_game(cfg, cfg.seats, players, run_dir, game_id, server, run_dir.name, cfg.sim.seed)
        except Exception as exc:                      # a start failure (a bridge that never came up) is not a deal
            print(f"{gid}: START FAILED ({type(exc).__name__}); run verify {gid} again", flush=True)
            results[gid] = None
            continue
        finally:
            server.stop()
        hand = opening_hand(out.game_dir) or first_board_hand(out.game_dir)
        ok = hand is not None and hand == key[gid]["ai_opening_hand"]
        results[gid] = ok if hand is not None else None
        print(f"{gid}: {'OK' if ok else ('NO HAND SEEN' if hand is None else 'MISMATCH')}", flush=True)
    _save(run_dir / "verify.json", results)
    bad = [g for g, ok in results.items() if ok is not True]
    print(f"{len(results) - len(bad)} of {len(results)} deals reproduced." + (f" Mismatched: {', '.join(bad)}" if bad else ""))
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="human-bench", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare"); p.add_argument("--force", action="store_true"); p.set_defaults(fn=cmd_prepare)
    sub.add_parser("next").set_defaults(fn=cmd_next)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    p = sub.add_parser("replay"); p.add_argument("id"); p.set_defaults(fn=cmd_replay)
    p = sub.add_parser("verify"); p.add_argument("ids", nargs="*"); p.set_defaults(fn=cmd_verify)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
