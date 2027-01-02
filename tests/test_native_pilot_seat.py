"""The pilot that lives in the engine is seated by the server's own list of player types."""
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest

from commander_lab import engine as lab


def seats(tmp_path, monkeypatch, pilot):
    stock = tmp_path / "Mage.Server" / "config" / "config.xml"
    stock.parent.mkdir(parents=True)
    stock.write_text('<config><server serverAddress="0.0.0.0" port="1" secondaryBindPort="2"/><playerTypes>'
                     '<playerType name="Human" className="H"/><playerType name="Computer - monte carlo" className="M"/></playerTypes></config>')
    if pilot is None:
        monkeypatch.delenv("COMMANDER_LAB_NATIVE_PILOT", raising=False)
    else:
        monkeypatch.setenv("COMMANDER_LAB_NATIVE_PILOT", pilot)
    out = lab.write_server_config(SimpleNamespace(root=tmp_path), tmp_path / "out" / "c.xml", 17171)
    return {k.get("name"): k.get("className") for k in ET.parse(out).getroot().iter("playerType")}


@pytest.mark.parametrize("pilot,expected", [(None, "M"), ("commanderlab.pilot.NativePilot", "commanderlab.pilot.NativePilot")])
def test_only_the_monte_carlo_seat_is_replaced(tmp_path, monkeypatch, pilot, expected):
    assert seats(tmp_path, monkeypatch, pilot) == {"Human": "H", "Computer - monte carlo": expected}


def test_the_seat_inside_the_engine_sends_no_client_to_the_table(tmp_path):
    from commander_lab.session import WorkerSession
    joined = []

    class Client:
        def __init__(self, name):
            self.name = name

        def reset_stats(self):
            pass

        def call(self, tool, args, timeout=None):
            joined.append(self.name)
            return {"joined": True}

    s = object.__new__(WorkerSession)
    s.cfg = SimpleNamespace(perf=SimpleNamespace(reuse_seats=False, one_process=False))
    s.clients = {n: Client(n) for n in "ABCD"}
    s.games = 0
    s._create_table = lambda *a: {"ready": True, "tableId": "t"}
    seats = [SimpleNamespace(name=n, type="native" if n == "A" else "competitive", deck="d") for n in "ABCD"]
    table, clients = s.begin_game(tmp_path, seats, {})
    assert sorted(joined) == ["B", "C", "D"] and sorted(clients) == [1, 2, 3]
