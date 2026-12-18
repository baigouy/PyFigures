"""The canvas repaints only the shapes in the exposed region: _paint read an
undefined 'event', the NameError was swallowed, and every repaint drew every
shape (review 2026-12-17).

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from qtpy.QtCore import QRect  # noqa: E402
from qtpy.QtGui import QImage, QPainter  # noqa: E402

from test_dnd_main_editor import ui, files, canvas_fig  # noqa: E402,F401


def _drawn(panel, monkeypatch, rect):
    drawn = []
    for shape in panel.shapes_to_draw:
        real = shape.draw
        monkeypatch.setattr(shape, "draw", lambda painter, *a, _s=shape, _r=real, **k:
                            drawn.append(_s) or _r(painter, *a, **k))
    image = QImage(400, 400, QImage.Format.Format_ARGB32)
    painter = QPainter(image)
    try:
        panel._paint(painter, rect)
    finally:
        painter.end()
    return drawn


def test_a_region_away_from_every_shape_draws_none(canvas_fig, monkeypatch):
    g, _e = canvas_fig
    panel = g.paint.EZFIG_panel
    assert len(panel.shapes_to_draw) >= 2
    assert _drawn(panel, monkeypatch, QRect(100000, 100000, 50, 50)) == []


def test_a_region_over_one_shape_draws_it(canvas_fig, monkeypatch):
    g, _e = canvas_fig
    panel = g.paint.EZFIG_panel
    first = panel.shapes_to_draw[0]
    r = first.getRect(all=True)
    s = panel.scale
    rect = QRect(int(r.x() * s), int(r.y() * s), max(1, int(r.width() * s)), max(1, int(r.height() * s)))
    assert first in _drawn(panel, monkeypatch, rect)


def test_no_region_draws_everything(canvas_fig, monkeypatch):
    g, _e = canvas_fig
    panel = g.paint.EZFIG_panel
    assert len(_drawn(panel, monkeypatch, None)) == len(panel.shapes_to_draw)
