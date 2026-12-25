"""`lab` command line: doctor, deck check, play (human vs three AI), sim, report, export, review."""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

from .engine import REPO_ROOT


def _print(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


NOT_LOGGED_IN = ("NOT LOGGED IN - run `claude` and use /login (or `claude auth login`) with your Claude "
                 "subscription before using Claude seats")


def _claude_preflight(cfg) -> bool:
    """Refuse to start a game with Claude seats when Claude Code is not logged in."""
    if not any((s.provider or cfg.llm.provider) == "claude-code" for s in cfg.llm_seats):
        return True
    from .llm.claude_code import login_status

    if login_status().get("loggedIn"):
        return True
    print(f"Claude Code: {NOT_LOGGED_IN}")
    return False


def cmd_doctor(args) -> int:
    import shutil
    import subprocess

    from .engine import DEFAULT_ENGINE_ROOT, Engine, EngineError

    ok = True
    try:
        eng = Engine()
        print(f"java      : {eng.java}")
        for m in ("Mage.Server", "Mage.Client", "Mage.Client.Bridge", "Mage.Client.Observer"):
            eng.classpath(m)
        print(f"engine    : built at {DEFAULT_ENGINE_ROOT} ({eng.version()['engine_commit'][:10]})")
    except EngineError as exc:
        ok = False
        print(f"engine    : NOT READY - {exc}")
    claude = shutil.which("claude")
    print(f"claude    : {claude or 'NOT FOUND (needed for LLM seats)'}")
    if claude:
        try:
            out = subprocess.run([claude, "--version"], capture_output=True, text=True, timeout=30).stdout.strip()
            print(f"            {out}")
            from .llm.claude_code import login_status

            info = login_status(claude)
            if info.get("loggedIn"):
                print(f"login     : logged in ({info.get('authMethod')}); LLM seats use this login")
            else:
                print(f"login     : {NOT_LOGGED_IN}")
        except (OSError, subprocess.TimeoutExpired, ValueError):
            pass
    import os
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        if os.environ.get(var):
            print(f"note      : {var} is set in this shell. LLM seats strip it from the claude process, so "
                  "calls still use your Claude Code subscription login, never billed API.")
    return 0 if ok else 1


def cmd_deck(args) -> int:
    from .decks import render_report, validate_deck_file
    from .engine import DEFAULT_ENGINE_ROOT

    worst = 0
    for f in args.files:
        report = validate_deck_file(Path(f), engine_root=None if args.no_engine else DEFAULT_ENGINE_ROOT)
        print(render_report(report))
        if not report.get("ok", False):
            worst = 1
    return worst


def cmd_sim(args) -> int:
    from .config import load_config
    from .report import collect, compute_stats, render_markdown
    from .sim import run_sim

    cfg = load_config(args.config)
    if args.games:
        cfg.sim.games = args.games
    if args.concurrency:
        cfg.sim.concurrency = max(1, args.concurrency)
    if getattr(args, "seed", None) is not None:
        cfg.sim.seed = args.seed
    if cfg.has_human:
        print("This config has a human seat; use `lab play` instead.")
        return 2
    if not _claude_preflight(cfg):
        return 2
    if cfg.llm_seats and not args.yes_llm:
        n = len(cfg.llm_seats) * cfg.sim.games
        print(f"This run has LLM seats ({len(cfg.llm_seats)} per game x {cfg.sim.games} games = {n} seat-games) "
              f"using provider {cfg.llm.provider!r}, model {cfg.llm.model!r}, "
              f"up to {cfg.llm.max_requests_per_seat} requests per seat per game.")
        print("Re-run with --yes-llm to confirm.")
        return 2
    summary = run_sim(cfg, run_id=args.run_id, log=_print)
    print(json.dumps(summary, indent=2))
    run_dir = Path(summary["run_dir"])
    stats = compute_stats(collect([run_dir]))
    (run_dir / "report.md").write_text(render_markdown(stats), encoding="utf-8")
    (run_dir / "report.json").write_text(json.dumps(stats, indent=2, default=str), encoding="utf-8")
    print(f"Report: {run_dir / 'report.md'}")
    return 0


# Decks the launcher and `lab play --deck/--opponents` know by short name. A deck marked False would need cards the
# pinned XMage does not implement (none today: engine patch 0007 added the five the cEDH lists were missing; see
# decks/benchmark/cedh-pod-v1/README.md).
KNOWN_DECKS = {
    "pantlaza": ("decks/benchmark/core-combat-pod-v1/pantlaza.txt", True),
    "lathril": ("decks/benchmark/core-combat-pod-v1/lathril.txt", True),
    "wilhelt": ("decks/benchmark/core-combat-pod-v1/wilhelt.txt", True),
    "eowyn": ("decks/benchmark/core-combat-pod-v1/eowyn.txt", True),
    "bluefarm": ("decks/benchmark/cedh-pod-v1/bluefarm.txt", True),
    "kinnan": ("decks/benchmark/cedh-pod-v1/kinnan.txt", True),
    "sisay": ("decks/benchmark/cedh-pod-v1/sisay.txt", True),
    "rogthras": ("decks/benchmark/cedh-pod-v1/rogthras.txt", True),
    "rogsi": ("decks/benchmark/cedh-six-v1/rogsi.txt", True),
    "hashaton": ("decks/benchmark/cedh-six-v1/hashaton.txt", True),
}

CEDH_DECKS = ("bluefarm", "kinnan", "sisay", "rogthras", "rogsi", "hashaton")
CSI_ONLY_DECKS = ("rogsi", "hashaton")   # unknown to the frozen CCA-001: always seated on CSI-001-basic


def _table_with_human(args):
    """You with --deck against the three --opponents decks. --opponent-agent picks the pilots: "auto" (default)
    seats CCA-001, the competitive agent, on the four cEDH decks and GCA-001, the Generalist, on the others."""
    from dataclasses import replace

    from .config import load_config, validate_config

    names = [args.deck.lower()] + [o.strip().lower() for o in args.opponents.split(",") if o.strip()]
    unknown = [n for n in names if n not in KNOWN_DECKS]
    if unknown or len(names) != 4 or len(set(names)) != 4:
        print(f"Choose your deck and three different opponents from: {', '.join(KNOWN_DECKS)}")
        return None
    blocked = [n for n in names if not KNOWN_DECKS[n][1]]
    if blocked:
        print(f"Not playable yet (cards missing from the pinned XMage): {', '.join(blocked)}. "
              "See decks/benchmark/cedh-pod-v1/README.md.")
        return None
    cfg = load_config(args.pod)
    template = cfg.seats[0]
    play_agent = REPO_ROOT / "configs" / "agents" / "generalist-v1-play.toml"  # GCA-001 with an all-decks catalogue
    cca_agent = REPO_ROOT / "configs" / "agents" / "cca-001.toml"                # CCA-001, the cEDH pilot
    choice = (getattr(args, "opponent_agent", None) or "auto").lower()
    seats = []
    for i, n in enumerate(names):
        human = i == 0
        seat_name = args.name if human else n.capitalize()
        competitive = choice == "competitive" or (choice == "auto" and n in CEDH_DECKS)
        kind = "human" if human else ("competitive" if competitive else "generalist")
        agent = None if human else (cca_agent if competitive else play_agent)
        if competitive and not human and n in CSI_ONLY_DECKS:
            agent = REPO_ROOT / "configs" / "agents" / "csi-001-basic.toml"
        seats.append(replace(template, name=seat_name, type=kind,
                             deck=(REPO_ROOT / KNOWN_DECKS[n][0]).resolve(), agent_config=agent))
    if args.name.lower() in names[1:]:
        seats[0] = replace(seats[0], name=args.name + "1")
    cfg.seats = seats
    cfg.game.max_runtime_minutes = max(cfg.game.max_runtime_minutes, 240)
    cfg.game.stall_minutes = max(getattr(cfg.game, "stall_minutes", 10) or 10, 60)
    cfg.sim.games = 1
    cfg.sim.concurrency = 1
    validate_config(cfg)
    return cfg


def _pod_with_human(args):
    """A pod config (four AI seats) with the seat whose deck or name matches --deck turned into the human seat."""
    from dataclasses import replace

    from .config import load_config, validate_config

    cfg = load_config(args.pod)
    want = args.deck.lower()
    idx = next((i for i, s in enumerate(cfg.seats) if s.deck.stem.lower() == want or s.name.lower() == want), None)
    if idx is None:
        choices = ", ".join(s.deck.stem for s in cfg.seats)
        print(f"No seat with deck '{args.deck}' in {args.pod}. Choose one of: {choices}")
        return None
    others = {s.name.lower() for i, s in enumerate(cfg.seats) if i != idx}
    name = args.name if args.name.lower() not in others else args.name + "1"
    cfg.seats[idx] = replace(cfg.seats[idx], name=name, type="human", agent_config=None)
    cfg.game.max_runtime_minutes = max(cfg.game.max_runtime_minutes, 240)
    cfg.game.stall_minutes = max(getattr(cfg.game, "stall_minutes", 10) or 10, 60)
    cfg.sim.games = 1
    cfg.sim.concurrency = 1
    validate_config(cfg)
    return cfg


def deck_to_pick(deck: Path, run_dir: Path) -> Path:
    """The person's deck alone in a folder, where the client's deck window opens: there is one file to pick, and the record names
    the deck that is really played."""
    import shutil
    folder = run_dir / "your-deck"
    folder.mkdir(parents=True, exist_ok=True)
    return Path(shutil.copyfile(deck, folder / deck.name.replace(".resolved.", ".")))


def cmd_play(args) -> int:
    from .config import load_config
    from .engine import Engine, ProcessGroup, start_gui_client
    from .factory import make_player
    from .runner import make_server, new_game_id, prepare_seats, run_game

    if getattr(args, "deck", None) and getattr(args, "opponents", None):
        cfg = _table_with_human(args)
        if cfg is None:
            return 2
    elif getattr(args, "deck", None):
        cfg = _pod_with_human(args)
        if cfg is None:
            return 2
    else:
        cfg = load_config(args.config)
    if not cfg.has_human:
        print("This config has no human seat; use `lab sim` for AI-only games.")
        return 2
    if not _claude_preflight(cfg):
        return 2
    # A human game should wait out a usage limit instead of ending (retry every pause_retry_minutes).
    if cfg.llm.max_pause_minutes <= 0:
        cfg.llm.max_pause_minutes = 300
    human = next(s for s in cfg.seats if s.type == "human")
    run_dir = Path(cfg.sim.output_dir) / time.strftime("play-%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    engine = Engine()
    cfg.seats = prepare_seats(cfg, run_dir, log=_print)
    human = next(s for s in cfg.seats if s.type == "human")
    your_deck = deck_to_pick(human.deck, run_dir)
    _print("Starting the XMage server (first start builds the card database: a few minutes)...")
    server = make_server(cfg, engine, run_dir).start()
    gui = ProcessGroup()
    stop = threading.Event()
    owner = None
    jvm_properties = None
    if not getattr(args, "no_owner_images", False):
        from .xmage_local import discover, prepare_client_profile

        owner = discover(getattr(args, "xmage_home", None))
        profile = prepare_client_profile(owner, run_dir, server.port, human.name, deck_folder=your_deck.parent)
        jvm_properties = profile["jvm_properties"]
        if owner is not None:
            _print(f"Using your XMage install's card images read-only: {owner.images_dir}")
            _print(f"  (client settings copied from your XMage preferences; your registry is not written)")
        else:
            _print("No XMage installation found: the client starts with its own (empty) image folder. "
                   "Set COMMANDER_LAB_XMAGE_HOME or pass --xmage-home to reuse your images.")
    try:
        _print(f"Server on localhost:{server.port}. Opening the XMage client as {human.name}...")
        start_gui_client(engine, gui, server.port, human.name, run_dir / "gui.log",
                         jvm_properties=jvm_properties, host=server.host)
        game_id = new_game_id(1)
        players = {}
        for i, s in enumerate(cfg.seats):
            p = make_player(cfg, s, i, run_dir / game_id, cfg.sim.seed)
            if p is not None:
                players[i] = p

        def tell_human(port, seat):
            print()
            print("=" * 72)
            print(f" Your table is ready. In the XMage client (connected as {seat.name}):")
            print("  1. In the lobby, find the table 'AI Puppeteer' (Commander Free For All, 4 seats).")
            print(f"  2. Click Join, then the '...' button beside Deck, and pick {your_deck.name}: the window opens at it.")
            print(f"     ({your_deck})")
            print("  3. The game starts as soon as you join (join within 10 minutes).")
            print(" Opponents: " + ", ".join(f"{s.name} ({s.type})" for s in cfg.seats if s is not seat))
            print(" Press Ctrl+C here to abandon the game.")
            print("=" * 72, flush=True)

        out = run_game(cfg, cfg.seats, players, run_dir, game_id, server, run_dir.name, cfg.sim.seed, stop=stop,
                       on_status=_print, human_launcher=tell_human)
        _print(f"Game over: {out.status} ({out.termination_reason}), winner={out.winner}, turns={out.turns}")
        _print(f"Recording: {out.game_dir}")
        return 0
    except KeyboardInterrupt:
        stop.set()
        _print("Interrupted.")
        return 130
    finally:
        gui.stop_all()
        server.stop()


def cmd_xmage(args) -> int:
    """Report the owner's XMage install and whether its images cover the given decks (read-only)."""
    from .decks import parse_decklist
    from .xmage_local import discover, find_card_image, image_coverage, report

    inst = discover(getattr(args, "xmage_home", None))
    print(report(inst))
    if inst is None or not inst.images_dir or not inst.images_dir.is_dir():
        return 1
    for f in args.decks or []:
        if str(f).lower().endswith(".dck"):
            found, total, missing = image_coverage(inst.images_dir, Path(f))
            print(f"{Path(f).name}: {found}/{total} cards have an image at the printing the engine uses"
                  + (f"; missing: {', '.join(missing[:12])}" if missing else ""))
            continue
        deck = parse_decklist(Path(f).read_text(encoding="utf-8", errors="replace"), name=Path(f).stem)
        names = list(dict.fromkeys(list(deck.commanders) + [n for _q, n in deck.cards]))
        missing = [n for n in names if find_card_image(inst.images_dir, n) is None]
        print(f"{Path(f).name}: {len(names) - len(missing)}/{len(names)} cards have an image in your collection"
              + (f"; missing: {', '.join(missing[:12])}{' ...' if len(missing) > 12 else ''}" if missing else ""))
    return 0


def cmd_report(args) -> int:
    from .report import collect, compute_stats, render_markdown

    stats = compute_stats(collect([Path(p) for p in args.paths]))
    text = render_markdown(stats)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        Path(args.out).with_suffix(".json").write_text(json.dumps(stats, indent=2, default=str), encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


def cmd_export(args) -> int:
    from .export import export_dataset

    manifest = export_dataset([Path(p) for p in args.paths], Path(args.out),
                              include_restricted=args.include_restricted,
                              include_deterministic=args.include_deterministic,
                              include_incomplete=args.include_incomplete)
    print(json.dumps(manifest, indent=2, default=str))
    return 0


def cmd_audit(args) -> int:
    from .audit import audit_hidden_info
    from .report import find_game_dirs

    bad = 0
    for g in find_game_dirs([Path(p) for p in args.paths]):
        r = audit_hidden_info(g)
        bad += 0 if r["ok"] else 1
        print(f"{'OK  ' if r['ok'] else 'LEAK'} {g.name}: {r['llm_prompts_checked']} prompts, "
              f"{r['observations_checked']} observations, {r['snapshots']} engine snapshots, "
              f"{len(r['violations']) + len(r['structural_violations'])} violations")
        for v in (r["violations"] + r["structural_violations"])[:10]:
            print("     ", v)
    return 1 if bad else 0


def cmd_review(args) -> int:
    from .report import game_summary

    print(game_summary(Path(args.game_dir)))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lab", description="Commander AI Laboratory")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="check Java, engine build and Claude Code").set_defaults(fn=cmd_doctor)

    d = sub.add_parser("deck", help="validate Commander decklists")
    d.add_argument("action", choices=["check"])
    d.add_argument("files", nargs="+")
    d.add_argument("--no-engine", action="store_true", help="skip XMage's own validator (local checks only)")
    d.set_defaults(fn=cmd_deck)

    p = sub.add_parser("play", help="play a game in the XMage client against AI seats")
    p.add_argument("--config", default=str(REPO_ROOT / "configs" / "human-vs-3-claude.toml"))
    p.add_argument("--deck", help="play this deck from --pod yourself (e.g. eowyn); the other seats keep their AI pilots")
    p.add_argument("--pod", default=str(REPO_ROOT / "configs" / "core-combat-pod-v1.toml"),
                   help="four-seat AI config used with --deck")
    p.add_argument("--name", default="Joe", help="your player name with --deck")
    p.add_argument("--opponents", help="with --deck: three opponent decks by short name, e.g. kinnan,pantlaza,eowyn "
                   "(any of: " + ", ".join(KNOWN_DECKS) + ")")
    p.add_argument("--opponent-agent", choices=("auto", "competitive", "generalist"), default="auto",
                   help="with --opponents: who pilots them. auto (default) = CCA-001 on the cEDH decks "
                   "(bluefarm, kinnan, sisay, rogthras), GCA-001 on the others")
    p.add_argument("--xmage-home", help="your own XMage install folder (default: found from its preferences/shortcuts)")
    p.add_argument("--no-owner-images", action="store_true",
                   help="do not reuse your XMage install's card images and settings")
    p.set_defaults(fn=cmd_play)

    x = sub.add_parser("xmage", help="report your own XMage install and its card-image coverage (read-only)")
    x.add_argument("decks", nargs="*", help="decklists to check image coverage for")
    x.add_argument("--xmage-home")
    x.set_defaults(fn=cmd_xmage)

    s = sub.add_parser("sim", help="run headless games")
    s.add_argument("--config", required=True)
    s.add_argument("--games", type=int)
    s.add_argument("--concurrency", type=int, help="games at once, one XMage server each")
    s.add_argument("--run-id")
    s.add_argument("--seed", type=int, help="override [sim].seed (seat rotation and per-game seeds derive from it)")
    s.add_argument("--yes-llm", action="store_true", help="confirm a run that uses LLM seats")
    s.set_defaults(fn=cmd_sim)

    r = sub.add_parser("report", help="statistics across saved games")
    r.add_argument("paths", nargs="+")
    r.add_argument("--out")
    r.set_defaults(fn=cmd_report)

    e = sub.add_parser("export", help="training dataset export")
    e.add_argument("paths", nargs="+")
    e.add_argument("--out", required=True)
    e.add_argument("--include-restricted", action="store_true", help="include Claude-made decisions (see docs)")
    e.add_argument("--include-deterministic", action="store_true")
    e.add_argument("--include-incomplete", action="store_true")
    e.set_defaults(fn=cmd_export)

    v = sub.add_parser("review", help="print a saved game's summary")
    v.add_argument("game_dir")

    a = sub.add_parser("audit", help="check recorded games for hidden-information leaks")
    a.add_argument("paths", nargs="+")
    a.set_defaults(fn=cmd_audit)
    v.set_defaults(fn=cmd_review)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
