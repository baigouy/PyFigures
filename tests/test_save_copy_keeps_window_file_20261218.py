"""save_live_figure without a path writes a backup copy into the hidden
saved_figures folder: the window must stay on its own file, unsaved. It was
rebound to the copy and marked clean, so the user's next Ctrl+S went to the
hidden copy (review 2026-12-17). With a path it is Save As, as in the GUI.
No model is called: the session operation is run directly.

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os
import uuid

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from test_assistant_live import runtime, gui, _figure  # noqa: E402,F401  (fixtures)


def _session(gui, tmp_path):
    from pyfigures.assistant import launch
    g = gui(shareable=True)
    own = _figure(tmp_path)
    g.reload_state(own, append=False)
    g.current_file = own
    session = launch.start_live_session(g)
    g._mark_dirty()                                  # the user's unsaved edits

    def save(**arguments):
        s = session.snapshot()
        return session.execute(dict(operation="save_copy", arguments=arguments,
                                    request_id=str(uuid.uuid4()), session_id=s["session_id"],
                                    expected_revision=s["revision"]))
    return g, own, save


def test_a_copy_without_path_leaves_the_window_on_its_file(gui, runtime, tmp_path):
    g, own, save = _session(gui, tmp_path)
    out = save()
    copy = out.get("saved_path") or out.get("result", {}).get("saved_path")
    assert copy and os.path.isfile(copy) and "saved_figures" in copy
    assert g.current_file == own, "Ctrl+S would now write to the hidden copy"
    assert g._dirty, "the user's edits are still unsaved in their own file"


def test_a_path_is_save_as(gui, runtime, tmp_path):
    g, own, save = _session(gui, tmp_path)
    target = str(tmp_path / "chosen.pyf")
    save(path=target)
    assert os.path.isfile(target)
    assert g.current_file == target and not g._dirty
