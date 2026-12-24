"""Chat and live session, from the review (2026-12-17): handing the figure to the chat's
window stopped the MCP server PyFigures had started; the Replay dialog kept the closed
window and never asked; the no-AI build showed the chat replay entries; the session kept
10000 full answers then refused everything; a timed-out request could be done twice; the
whole figure was serialized every 1.5 s even idle.

No model, no network beyond 127.0.0.1. Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import json
import os
import urllib.request

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from qtpy.QtWidgets import QMessageBox  # noqa: E402

from test_assistant_live import runtime, gui, _figure  # noqa: E402,F401


@pytest.fixture
def session(gui):
    from pyfigures.assistant import launch
    s = launch.start_live_session(gui(shareable=True))
    s.timer.stop()                    # requests run only when a test drains them
    s.recovery_timer.stop()
    return s


def _post(session, request_id="r1", operation="inspect"):
    connection = json.loads(session.window._live_descriptor.read_text(encoding="utf-8"))
    req = urllib.request.Request(
        connection["url"], headers={"Authorization": "Bearer " + connection["token"]},
        data=json.dumps({"operation": operation, "session_id": session.id, "expected_revision": None,
                         "arguments": {}, "request_id": request_id}).encode())
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def test_the_mcp_server_goes_on_with_the_new_window(gui, monkeypatch):
    import pyfigures.gui.mcp_server_dialog as D
    from pyfigures.assistant import launch
    stopped = []
    monkeypatch.setattr(D, "stop_autostarted_http_server", lambda: stopped.append(1))
    plain = gui()
    plain._started_mcp_http = True
    new = launch.shareable_window(plain)
    assert new is not plain and stopped == [] and new._started_mcp_http is True
    new._dirty = False
    new.close()
    assert stopped == [1]                         # stopped once, with the window that has it


def test_the_replay_dialog_follows_the_figure(gui, monkeypatch, tmp_path):
    from pyfigures.gui.replay_dialog import ReplayDialog
    plain = gui()
    plain.reload_state(_figure(tmp_path), append=False)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    dialog = ReplayDialog(plain)
    dialog.show()
    dialog._ready()
    assert dialog.window is not plain and dialog.parent() is dialog.window and dialog.isVisible()
    assert os.path.getsize(dialog.snapshot) > 0


def test_no_to_sharing_runs_nothing(gui, monkeypatch):
    from pyfigures.gui import replay_dialog as RD
    from pyfigures.assistant import launch
    plain = gui()
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Cancel))
    assert RD.ensure_shared(plain) is None and not launch.is_sharing(plain)
    monkeypatch.setattr(RD.R, "load_procedure", lambda p: ["a step", "another"])
    assert RD.run_procedure_on_window(plain, "p.json") == (0, 2, [])


def test_no_ai_build_hides_the_chat_replay_entries(gui, monkeypatch):
    from qtpy.QtWidgets import QAction

    def shown(window):
        return [a.text() for a in window.findChildren(QAction) if a.isVisible()]
    words = ("Replay a chat", "Save the last chat", "Run a procedure")
    assert all(any(w in t for t in shown(gui())) for w in words)
    monkeypatch.setenv("PYFIGURES_NO_AI", "1")
    assert not [t for t in shown(gui()) if any(w in t for w in words)]


def test_answers_are_forgotten_ids_are_not(session, monkeypatch):
    from pyfigures.assistant import session as S
    monkeypatch.setattr(S, "KEPT_ANSWERS", 3)
    reqs = [{"operation": "inspect", "session_id": session.id, "expected_revision": None,
             "arguments": {}, "request_id": f"r{i}"} for i in range(5)]
    for r in reqs:
        session.execute(r)
    assert len(session.results) == 5
    assert sum(result is not S._FORGOTTEN for _sig, result in session.results.values()) == 3
    assert session.execute(reqs[4])["session_id"] == session.id       # a repeat: the kept answer
    with pytest.raises(ValueError, match="already done"):
        session.execute(reqs[0])
    with pytest.raises(ValueError, match="different content"):
        session.execute(dict(reqs[4], arguments={"x": 1}))


def test_a_request_given_up_is_never_run(session, monkeypatch):
    from pyfigures.assistant import session as S
    ran = []
    monkeypatch.setattr(session, "execute", lambda req: ran.append(req["request_id"]) or {})
    late, on_time = S._Reply(), S._Reply()
    session.requests.put(({"request_id": "late", "operation": "add_label"}, late))
    session.requests.put(({"request_id": "ok", "operation": "add_label"}, on_time))
    assert late.give_up()
    session.drain()
    assert ran == ["ok"] and not on_time.give_up()       # started: its client must inspect


def test_a_busy_window_is_said(session, monkeypatch):
    from pyfigures.assistant import session as S
    real = S._Reply.get
    monkeypatch.setattr(S._Reply, "get", lambda self, timeout=None: real(self, timeout=0.05))
    out = _post(session)                                    # nobody drains: times out unstarted
    assert out["error_code"] == "BUSY" and "nothing was done" in out["error"]
    while True:
        try:
            session.requests.put_nowait(({"request_id": "x"}, S._Reply()))
        except S.queue.Full:
            break
    out = _post(session, "r2")
    assert out["error_code"] == "BUSY" and "nothing was done" in out["error"]


def test_an_idle_figure_is_not_serialized_again(session, monkeypatch):
    synced = []
    monkeypatch.setattr(session, "sync", lambda: synced.append(1))
    for _ in range(10):
        session._recover_if_changed()
    assert len(synced) == 1
    session.window.current_index += 1                          # an edit was checkpointed
    session._recover_if_changed()
    assert len(synced) == 2
    for _ in range(20):
        session._recover_if_changed()
    assert len(synced) == 3                                    # and once in a while anyway


def test_the_chat_settings_of_the_tests_are_not_the_users():
    import conftest
    from pyfigures.assistant.chat_replay import chats_folder
    assert str(chats_folder()).startswith(conftest._SIDECAR_FOLDER)
    assert not [k for k in os.environ if k.upper().endswith("_API_KEY")]
