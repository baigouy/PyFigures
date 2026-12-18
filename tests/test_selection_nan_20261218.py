"""A selection whose rectangle is NaN or infinite (an emptied nested row, a
division by zero in a layout) raised "ValueError: cannot convert float NaN to
integer" in ezfig.draw_selection, on every repaint (user TODO, 2026-12).

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from qtpy.QtCore import QRectF  # noqa: E402
from qtpy.QtGui import QImage, QPainter  # noqa: E402

from test_dnd_main_editor import ui, files, canvas_fig, _all_images  # noqa: E402,F401


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_draw_selection_survives_a_non_finite_rect(canvas_fig, monkeypatch, bad):
    g, _e = canvas_fig
    panel = g.paint.EZFIG_panel
    panel.set_current_selection(_all_images(g)[0])
    monkeypatch.setattr(panel, "_get_rect", lambda shape: QRectF(bad, 10, bad, 20))
    image = QImage(200, 200, QImage.Format.Format_ARGB32)
    painter = QPainter(image)
    try:
        panel.draw_selection(painter)            # raised ValueError before the fix
    finally:
        painter.end()


def test_draw_selection_still_draws_a_normal_selection(canvas_fig):
    g, _e = canvas_fig
    panel = g.paint.EZFIG_panel
    panel.set_current_selection(_all_images(g)[0])
    image = QImage(800, 800, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    try:
        panel.draw_selection(painter)
    finally:
        painter.end()
    # something was painted: not every pixel is still transparent
    assert any(image.pixel(x, y) != 0 for x in range(0, 800, 4) for y in range(0, 800, 4))
