"""The MCP HTTP server listens on this computer only unless explicitly allowed (it has
no login and its tools read and write files), and stop_http kills only the server
it started: after a reboot or a reused PID it killed another program and every
process that program had started (review 2026-12-17). Nothing is started here:
the state file is a throw-away one."""
from __future__ import annotations

import json
import os

import pytest

from pyfigures import mcp_control as C


@pytest.fixture
def state(tmp_path, monkeypatch):
    path = str(tmp_path / "mcp_http.json")
    monkeypatch.setattr(C, "state_path", lambda: path)
    return path


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.20", "::"])
def test_a_host_other_computers_reach_is_refused(state, host, monkeypatch):
    started = []
    monkeypatch.setattr(C.subprocess, "Popen", lambda *a, **k: started.append(a) or None)
    out = C.start_http(8799, host)
    assert out.startswith("ERROR") and "allow_remote" in out
    assert not started and not os.path.exists(state)


def test_a_reused_pid_is_not_our_server_and_is_never_killed(state, monkeypatch):
    pytest.importorskip("psutil")
    # the record points at THIS test process: alive, but not the MCP server
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"pid": os.getpid(), "host": "127.0.0.1", "port": 8799,
                   "url": "http://127.0.0.1:8799/mcp", "create_time": 1.0}, f)
    killed = []
    monkeypatch.setattr(C, "kill_tree", lambda pid, timeout=10: killed.append(pid))
    assert C.http_status() == {"running": False}
    assert not os.path.exists(state)                    # the stale record is removed
    assert "not running" in C.stop_http() and killed == []


def test_an_old_record_without_start_time_is_checked_by_command_line(state, monkeypatch):
    pytest.importorskip("psutil")
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"pid": os.getpid(), "host": "127.0.0.1", "port": 8799}, f)
    assert C.http_status()["running"] is False


def test_the_real_server_is_recognised(monkeypatch):
    monkeypatch.setattr(C, "_process_identity",
                        lambda pid: {"create_time": 100.0,
                                     "cmdline": "python -m pyfigures.mcp_server --transport http"})
    assert C._is_our_server(4242, {"create_time": 100.2})
    assert not C._is_our_server(4242, {"create_time": 500.0})       # another process, same PID
