"""File > Open of a .pyf the user refuses at the script security prompt, or
that cannot be read, must leave the window as it was: before the fix the
window took that file's name and was marked clean, so the next Ctrl+S wrote
the old figure over the refused file (review 2026-12-17).

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from qtpy.QtWidgets import QMessageBox  # noqa: E402

from test_dnd_main_editor import ui, files, canvas_fig, _all_images, _wait  # noqa: E402,F401

_SCRIPT = (
    "import matplotlib.pyplot as plt\n"
    "fig, ax = plt.subplots()\n"
    "ax.plot([1, 2, 3], [4, 5, 6])\n"
    "self.img = fig"
)


@pytest.fixture
def opened(canvas_fig, qapp, tmp_path):
    """The window, bound to its own saved figure, clean."""
    g, _e = canvas_fig
    own = str(tmp_path / "own.pyf")
    g._save_state_to_file(own)
    g.current_file = own
    g._mark_clean()
    return g, own


def _open(qapp, g, path):
    g._start_pyf_loader([path], append=False, reset_undo=True)
    _wait(qapp, g, lambda: getattr(g, "_pyf_loads_pending", 0) == 0)


def _scripted_pyf(tmp_path):
    from pyfigures import mcp_server as M
    pyf = str(tmp_path / "scripted.pyf")
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X")
    assert "ERROR" not in M.add_scripted_image(pyf, [0], _SCRIPT)
    return pyf


def test_a_refused_scripted_figure_does_not_take_the_window(opened, qapp, tmp_path, monkeypatch):
    g, own = opened
    scripted = _scripted_pyf(tmp_path)
    with open(scripted, "rb") as f:
        scripted_bytes = f.read()
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.No))
    _open(qapp, g, scripted)
    assert g.current_file == own
    assert len(_all_images(g)) == 4                  # the figure that was open stays
    assert not g._dirty
    g.save_pyfigures()                               # Ctrl+S: writes to the window's own file
    with open(scripted, "rb") as f:
        assert f.read() == scripted_bytes, "the refused file was overwritten"


def test_an_accepted_scripted_figure_is_opened(opened, qapp, tmp_path, monkeypatch):
    g, own = opened
    scripted = _scripted_pyf(tmp_path)
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Yes))
    _open(qapp, g, scripted)
    assert g.current_file == scripted
    assert not g._dirty


def test_an_unreadable_figure_does_not_take_the_window(opened, qapp, tmp_path):
    g, own = opened
    bad = str(tmp_path / "broken.pyf")
    with open(bad, "w", encoding="utf-8") as f:
        f.write("<list><not closed")
    _open(qapp, g, bad)
    assert g.current_file == own
    assert len(_all_images(g)) == 4
    with open(bad, encoding="utf-8") as f:
        assert f.read() == "<list><not closed"
