"""A save that fails (file locked by OneDrive or an antivirus, read-only folder,
full disk) must tell the user and keep the figure: before the fix Ctrl+S only
printed a traceback, and on quit the window closed with the figure unsaved
(review 2026-12-17).

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from qtpy.QtGui import QCloseEvent  # noqa: E402
from qtpy.QtWidgets import QMessageBox  # noqa: E402

from test_dnd_main_editor import ui, files, canvas_fig  # noqa: E402,F401


@pytest.fixture
def locked(canvas_fig, tmp_path, monkeypatch):
    """The window bound to its file, with unsaved changes; every write fails."""
    g, _e = canvas_fig
    own = str(tmp_path / "own.pyf")
    g._save_state_to_file(own)
    g.current_file = own
    g._mark_dirty()
    import pyfigures.atomic_io as A

    def refuse(*a, **k):
        raise PermissionError(13, "The process cannot access the file", own)
    monkeypatch.setattr(A, "write_atomic", refuse)
    shown = []
    monkeypatch.setattr(QMessageBox, "critical",
                        staticmethod(lambda *a, **k: shown.append(a[1:3]) or QMessageBox.Ok))
    return g, own, shown


def test_a_failed_save_is_reported_and_the_figure_stays_unsaved(locked):
    g, own, shown = locked
    assert g.save_pyfigures() is False
    assert shown and shown[0][0] == "Could not save" and own in shown[0][1]
    assert g._dirty and g.current_file == own


def test_a_failed_save_as_keeps_the_previous_file(locked, tmp_path):
    g, own, shown = locked
    assert g.save_pyfigures(file=str(tmp_path / "elsewhere.pyf")) is False
    assert g.current_file == own and shown


def test_quitting_with_a_failed_save_keeps_the_window_open(locked, monkeypatch):
    g, own, shown = locked
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Save))
    event = QCloseEvent()
    g.closeEvent(event)
    assert not event.isAccepted(), "the window closed with the figure unsaved"
    assert shown and g._dirty
