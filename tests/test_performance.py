"""Unit tests for the xmage-performance work: perf options, recording modes, outcome tracking, local XMage reuse."""

from __future__ import annotations

import gzip
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from commander_lab.config import REPO_ROOT

from commander_lab.bridge import BridgeClient
from commander_lab.config import ConfigError, PerfConfig, parse_config
from commander_lab.decisions import Decision, DecisionRequest, LegalSpec
from commander_lab.recorder import GameRecorder
from commander_lab.runner import OutcomeTracker, apply_retention, parse_privileged_outcome, perf_jvm_flags
from commander_lab.xmage_local import XMageInstall, _prop_escape, decode_java_pref, prepare_client_profile, snapshot_tree

DECK = Path(__file__).resolve().parents[1] / "decks" / "benchmark" / "core-combat-pod-v1"


def _cfg(extra: dict | None = None):
    data = {"seats": [{"name": n, "type": "generalist", "deck": str(DECK / f"{n.lower()}.txt")}
                      for n in ("Pantlaza", "Lathril", "Wilhelt", "Eowyn")]}
    data.update(extra or {})
    return parse_config(data)


# ---------------------------------------------------------------- [perf] options
def test_perf_defaults_are_the_original_behaviour():
    p = _cfg().perf
    assert p == PerfConfig()
    assert (p.loopback, p.tcp_no_delay, p.persistent_session, p.incremental_outcome) == (False, False, False, False)
    assert (p.monitor_interval_s, p.game_over_grace_s, p.recording) == (1.0, 2.0, "full")
    assert perf_jvm_flags(p) == []


def test_perf_section_parses_and_validates():
    p = _cfg({"perf": {"loopback": True, "tcp_no_delay": True, "recording": "training"}}).perf
    assert p.loopback and p.recording == "training"
    assert "-Dxmage.remoting.tcpNoDelay=true" in perf_jvm_flags(p)
    with pytest.raises(ConfigError):
        _cfg({"perf": {"recording": "everything"}})
    with pytest.raises(ConfigError):
        _cfg({"perf": {"no_such_option": 1}})
    assert "-Dxmage.network.nocompress=true" in perf_jvm_flags(_cfg({"perf": {"no_compress": True}}).perf)


def test_stop_on_seat_limit_is_off_by_default_and_on_in_simulation_mode():
    from commander_lab.config import load_config
    assert _cfg().perf.stop_on_seat_limit is False
    sim = load_config(REPO_ROOT / "configs" / "simulation.toml")
    assert sim.perf.stop_on_seat_limit and sim.perf.recording == "benchmark" and sim.perf.persistent_session
    assert all(s.type not in ("claude", "llm") for s in sim.seats)


def test_engine_seed_adds_deterministic_hash_flags_once():
    p = _cfg({"game": {"engine_seed": True}, "perf": {"jvm_flags": ["-XX:hashCode=3"]}}).perf
    assert p.jvm_flags.count("-XX:hashCode=3") == 1 and "-XX:+UnlockExperimentalVMOptions" in p.jvm_flags
    assert perf_jvm_flags(_cfg().perf) == []


# ---------------------------------------------------------------- persistent bridge connection (P6)
class _CountingMcp(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # keep-alive, like the bridge's JDK HttpServer
    connections: set = set()

    def do_POST(self):
        _CountingMcp.connections.add(self.client_address)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if body.get("id") is None:
            self.send_response(202)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        out = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": {"echo": body["method"]}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


@pytest.mark.parametrize("keepalive, expected_connections", [(False, 5), (True, 1)])
def test_bridge_client_keepalive_reuses_one_connection(keepalive, expected_connections):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _CountingMcp)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    _CountingMcp.connections = set()
    try:
        client = BridgeClient(server.server_address[1], keepalive=keepalive, timeout=10)
        results = [client._rpc(f"m{i}") for i in range(4)]
        client._rpc("m4")
        assert results == [{"echo": f"m{i}"} for i in range(4)]
        assert client.requests == 5
        client.close()
    finally:
        server.shutdown()
        server.server_close()
    assert len(_CountingMcp.connections) == expected_connections


# ---------------------------------------------------------------- recording modes
def _req(seat: int = 0) -> DecisionRequest:
    return DecisionRequest(game_id="g1", seat=seat, player_name="Pantlaza", seq=1, action_type="GAME_SELECT",
                           message="m", context="T1", turn=1, step=None, active_player=None,
                           observation={"board": []}, legal=LegalSpec(response_type="select"))


def _write(tmp_path: Path, mode: str, buffered: bool = False) -> GameRecorder:
    rec = GameRecorder(tmp_path / mode, {"game_id": "g1"}, mode=mode, buffered=buffered)
    for _ in range(3):
        rec.decision(_req(), Decision(params={"choice": "no"}, source="generalist", rationale="r", plan="p"),
                     seat_info={"type": "generalist"}, engine_result={"action_pending": True}, accepted=True)
    rec.finish(status="completed")
    return rec


def test_full_and_training_rows(tmp_path):
    full = [json.loads(x) for x in (_write(tmp_path, "full").dir / "decisions" / "seat0.jsonl").open()]
    train = [json.loads(x) for x in (_write(tmp_path, "training").dir / "decisions" / "seat0.jsonl").open()]
    assert len(full) == len(train) == 3
    assert {"next_observation", "rationale", "plan"} <= set(full[0])
    assert not {"next_observation", "rationale", "plan"} & set(train[0])
    assert train[0]["observation"] == full[0]["observation"] and train[0]["decision"] == full[0]["decision"]
    assert [r["decision_id"] for r in train] == [r["decision_id"] for r in full]


def test_benchmark_and_minimal_write_no_rows_but_keep_meta(tmp_path):
    for mode in ("benchmark", "minimal"):
        rec = _write(tmp_path, mode)
        assert not (rec.dir / "decisions").exists()
        meta = json.loads((rec.dir / "game.json").read_text())
        assert meta["status"] == "completed" and meta["recording"] == mode


def test_buffered_recording_is_identical_after_finish(tmp_path):
    a = (_write(tmp_path / "a", "full").dir / "decisions" / "seat0.jsonl").read_text().splitlines()
    b = (_write(tmp_path / "b", "full", buffered=True).dir / "decisions" / "seat0.jsonl").read_text().splitlines()
    strip = lambda rows: [{k: v for k, v in json.loads(r).items() if k != "ts"} for r in rows]  # noqa: E731
    assert strip(a) == strip(b)


# ---------------------------------------------------------------- outcome tracking and retention
EVENTS = [
    {"seq": 0, "type": "game_start"},
    {"seq": 1, "type": "turn_change", "turn": 1},
    {"seq": 2, "type": "game_action", "message": "Lathril has lost the game."},
    {"seq": 3, "type": "turn_change", "turn": 2},
]


def _game(tmp_path: Path, events: list[dict], over: bool) -> Path:
    priv = tmp_path / "privileged"
    priv.mkdir(parents=True, exist_ok=True)
    (priv / "server_game_events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    (priv / "game_events.jsonl").write_text(
        json.dumps({"type": "game_over", "message": "Pantlaza has won the game"}) + "\n" if over else "")
    return tmp_path


def test_outcome_tracker_matches_full_parse_and_ignores_partial_lines(tmp_path):
    g = _game(tmp_path, EVENTS[:2], over=False)
    t = OutcomeTracker(g, ["Pantlaza", "Lathril"])
    assert t.update() == {"turns": 1, "game_over": False}
    with open(g / "privileged" / "server_game_events.jsonl", "a") as f:
        f.write(json.dumps(EVENTS[2]) + "\n" + json.dumps(EVENTS[3])[:10])  # second line incomplete
    assert t.update()["turns"] == 1
    with open(g / "privileged" / "server_game_events.jsonl", "a") as f:
        f.write(json.dumps(EVENTS[3])[10:] + "\n")
    (g / "privileged" / "game_events.jsonl").write_text(json.dumps({"type": "game_over", "message": "x"}) + "\n")
    now = t.update()
    full = parse_privileged_outcome(g, ["Pantlaza", "Lathril"])
    assert now == {"turns": full["turns"], "game_over": full["game_over"]} == {"turns": 2, "game_over": True}


def test_retention_per_mode(tmp_path):
    for mode in ("full", "training", "benchmark", "minimal"):
        g = _game(tmp_path / mode, EVENTS, over=True)
        (g / "privileged" / "spectator.log").write_text("log")
        (g / "privileged" / "seat0").mkdir()
        (g / "privileged" / "seat0" / "bridge_errors.log").write_text("an error")
        (g / "agents.json").write_text("{}")
        apply_retention(g, mode, "completed")
        names = {p.name for p in g.rglob("*") if p.is_file()}
        assert "bridge_errors.log" in names  # errors are never dropped
        if mode == "full":
            assert {"server_game_events.jsonl", "game_events.jsonl", "spectator.log"} <= names
        elif mode == "training":
            assert "server_game_events.jsonl.gz" in names and "server_game_events.jsonl" not in names
            with gzip.open(g / "privileged" / "server_game_events.jsonl.gz", "rt") as f:
                assert [json.loads(x) for x in f] == EVENTS
        else:
            assert not {"server_game_events.jsonl", "game_events.jsonl", "spectator.log"} & names
            assert ("agents.json" in names) == (mode == "benchmark")


def test_retention_keeps_everything_for_failed_games(tmp_path):
    g = _game(tmp_path, EVENTS, over=False)
    apply_retention(g, "minimal", "failed")
    assert (g / "privileged" / "server_game_events.jsonl").exists()


# ---------------------------------------------------------------- local XMage reuse
@pytest.mark.parametrize("raw,decoded", [
    ("card/Images/Use/Default", "cardImagesUseDefault"),
    ("/C:///Users//player///Documents///Decks", "C:\\Users\\player\\Documents\\Decks"),
    ("/Commander /Free /For /All", "Commander Free For All"),
    ("a\\b", "a/b"),
])
def test_decode_java_pref(raw, decoded):
    assert decode_java_pref(raw) == decoded


def test_prop_escape_round_trips_through_java_properties_rules():
    assert _prop_escape("mage/client|cardImagesPath") == "mage/client|cardImagesPath"
    assert _prop_escape("C:\\x y", value=True) == "C:\\\\x y"
    assert _prop_escape("a=b") == "a\\=b"


def test_client_profile_reads_owner_images_without_touching_them(tmp_path, monkeypatch):
    owner = tmp_path / "owner" / "plugins" / "images"
    for sub, files in {"symbols": ["W.svg"], "default": ["cardback.jpg"], "C21": ["Sol Ring.full.jpg"]}.items():
        (owner / sub).mkdir(parents=True)
        for f in files:
            (owner / sub / f).write_bytes(b"x")
    (owner / "C21" / "broken.full.jpg").write_bytes(b"")  # XMage's clean-up would delete this one
    before = snapshot_tree(owner)
    monkeypatch.setattr("commander_lab.xmage_local.read_registry_prefs",
                        lambda node=None: {"cardImagesUseDefault": "true", "guiCardHandSize": "18",
                                           "localhost\\password": "secret", "newTablePassword": "x",
                                           "newsPageCookiesV2": "c"})
    inst = XMageInstall(root=tmp_path / "owner", client_dir=tmp_path / "owner", found_by="test", images_dir=owner)
    prof = prepare_client_profile(inst, tmp_path / "run", 17171, "Joe", private_dir=tmp_path / "private")
    seed = (tmp_path / "run" / "client-prefs.properties").read_text(encoding="latin-1")
    assert "secret" not in seed and "Password" not in seed and "Cookies" not in seed
    assert "guiCardHandSize=18" in seed and "cardImagesUseDefault=false" in seed
    assert prof["jvm_properties"]["xmage.images.readOnlyFallbackDir"] == str(owner)
    assert prof["jvm_properties"]["java.util.prefs.PreferencesFactory"] == "commanderlab.SeededPreferencesFactory"
    assert (tmp_path / "private" / "images" / "symbols" / "W.svg").exists()
    assert snapshot_tree(owner) == before
