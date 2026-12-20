"""Run a benchmark config with all seats AI using the current checkout's code, the same path as dealcheck (seed = sim seed)."""
import os, sys
from pathlib import Path
ROOT = Path(r"C:\Users\joesa\Documents\Cursor\CommanderAILab")
sys.path.insert(0, str(ROOT))
os.environ["COMMANDER_LAB_PORT_BASE"] = sys.argv[2]
from commander_lab.config import load_config
from commander_lab.engine import Engine
from commander_lab.factory import make_player
from commander_lab.runner import make_server, new_game_id, prepare_seats, run_game
cfgp = Path(sys.argv[1]); run_dir = cfgp.parent / "run"
cfg = load_config(cfgp)
cfg.game.max_runtime_minutes = 60; cfg.game.stall_minutes = 15
cfg.seats = prepare_seats(cfg, run_dir, log=lambda *_: None)
engine = Engine(); server = make_server(cfg, engine, run_dir).start()
try:
    gid = new_game_id(1)
    players = {i: p for i, s in enumerate(cfg.seats) if (p := make_player(cfg, s, i, run_dir / gid, cfg.sim.seed)) is not None}
    out = run_game(cfg, cfg.seats, players, run_dir, gid, server, run_dir.name, cfg.sim.seed)
    print("GAME", out.game_dir)
finally:
    server.stop()
