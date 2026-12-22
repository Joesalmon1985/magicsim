"""Clearing old logs never touches lessons, the owner's games, or a round in use."""
import os
import time

from scripts.prune_runs import prunable


def test_only_old_raw_logs_go(tmp_path):
    def put(rel, age_h=5):
        f = tmp_path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x", encoding="utf-8")
        os.utime(f, (time.time() - age_h * 3600,) * 2)
    for rel in ("tr-r01-gf-a/g/decisions/seat0.jsonl", "tr-r01-gf-a/g/game.json", "tr-r01-gf-a/g/losses.json", "tr-r01/verdicts/x.log",
                "tr-r01/report.md", "bench-x/g/server.log", "human-goldfish/g/seat0.jsonl", "scs-round1/a.jsonl",
                "tr-r11-gf24-a/g/seat0.jsonl", "tr-r11/logs/w.log", "tr-r1-a/seat0.jsonl"):
        put(rel)
    put("bench-now/g/seat0.jsonl", age_h=0)
    got = {f.relative_to(tmp_path).as_posix() for f in prunable(tmp_path, ("tr-r11",), 1)}
    assert got == {"tr-r01-gf-a/g/decisions/seat0.jsonl", "bench-x/g/server.log", "tr-r1-a/seat0.jsonl"}
