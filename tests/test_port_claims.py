"""Labs run by separate processes never hand out the same port, even before a JVM has bound it."""
import subprocess
import sys

from commander_lab.config import LabConfig
from commander_lab.engine import REPO_ROOT, free_port, release_ports
from commander_lab.session import WorkerSession

ASK = "import sys; from commander_lab.engine import free_port; print(free_port(int(sys.argv[1]), span=int(sys.argv[2])))"


def _other_process(start: int, span: int) -> int:
    out = subprocess.run([sys.executable, "-c", ASK, str(start), str(span)], cwd=REPO_ROOT, capture_output=True,
                         text=True, timeout=60, check=True)
    return int(out.stdout)


def test_another_process_skips_a_claimed_port():
    mine = free_port(28400)
    assert _other_process(mine, 1) > mine


def test_a_claimed_port_inside_a_block_moves_the_block_and_leaves_no_claims_behind():
    first = free_port(28600)
    blocker = free_port(first + 4)
    assert _other_process(first + 1, 9) > blocker
    assert free_port(first + 1) == first + 1        # the ports before the blocker were given back


def test_claims_end_with_their_process():
    port = _other_process(28800, 1)
    assert free_port(port) == port


def test_a_stopped_server_gives_its_ports_back():
    first = free_port(28900, span=9)
    assert free_port(28900, span=9) >= first + 9
    release_ports(first, 9)
    assert free_port(28900, span=9) == first
    release_ports(29500)                    # never claimed: nothing to do


def test_a_stopped_session_gives_its_ports_back(tmp_path):
    """Round tr-w02n: a worker that started an engine for every game had claimed all 500 seat ports after 125 games."""
    for _ in range(3):
        session = WorkerSession(LabConfig(seats=[]), None, tmp_path, 0)
        assert [session._claim_port(29600) for _ in range(5)] == list(range(29600, 29605))
        session.stop()
