"""An export that writes nothing (a missing or read-only folder, a file open in
another program, an image too large for this dpi) must say so: QImage.save()'s
False and an inactive PDF painter were ignored, the user saw nothing and the
export was counted; a headless render reported an old file as the new one
(review 2026-12-17).

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from qtpy.QtWidgets import QMessageBox  # noqa: E402

from test_dnd_main_editor import ui, files, canvas_fig  # noqa: E402,F401


@pytest.fixture
def panel(canvas_fig):
    g, _e = canvas_fig
    p = g.paint.EZFIG_panel
    p.get_dpi = lambda: 72                       # no dpi question
    return g, p


@pytest.mark.parametrize("ext", [".png", ".jpg", ".pdf"])
def test_an_unwritable_path_raises(panel, tmp_path, ext):
    _g, p = panel
    path = str(tmp_path / "no_such_folder" / ("fig" + ext))
    with pytest.raises(OSError, match="could not write"):
        p.save(path)
    assert not os.path.exists(path)


def test_an_image_too_large_for_the_dpi_raises(panel, tmp_path):
    _g, p = panel
    p.get_dpi = lambda: 2_000_000
    with pytest.raises(OSError, match="lower dpi"):
        p.save(str(tmp_path / "huge.png"))


def test_the_menu_export_reports_the_failure_and_does_not_count_it(panel, tmp_path, monkeypatch):
    g, _p = panel
    shown = []
    monkeypatch.setattr(QMessageBox, "critical",
                        staticmethod(lambda *a, **k: shown.append(a[1]) or QMessageBox.Ok))
    before = getattr(g, "_exports_done", 0)
    assert g._save(str(tmp_path / "missing" / "fig.png")) is False
    assert shown == ["Export failed"]
    assert getattr(g, "_exports_done", 0) == before


@pytest.mark.parametrize("ext", [".png", ".jpg", ".tif", ".pdf", ".svg"])
def test_a_normal_export_still_works_and_counts(panel, tmp_path, ext):
    g, _p = panel
    before = getattr(g, "_exports_done", 0)
    path = str(tmp_path / ("fig" + ext))
    assert g._save(path) is True
    assert os.path.getsize(path) > 0
    assert g._exports_done == before + 1
