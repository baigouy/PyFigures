"""In the annotation editor only a left-button drag moves the selected annotations:
'event.buttons() and Qt.LeftButton' was true for any button, so a right- or
middle-button drag moved them too (review 2026-12-17).

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from qtpy.QtCore import QEvent, QPointF, Qt  # noqa: E402
from qtpy.QtGui import QMouseEvent  # noqa: E402


@pytest.fixture
def viewer(qapp, tmp_path):
    from batoolset.drawings.shapes.image2d import Image2D
    from batoolset.drawings.shapes.rect2d import Rect2D
    from batoolset.img import Img
    from pyfigures.gui.annotation_editor import VectorialDrawPane2
    p = str(tmp_path / "a.tif")
    Img((np.random.default_rng(0).random((200, 300)) * 255).astype(np.uint8), dimensions="hw").save(p)
    v = VectorialDrawPane2(background=Image2D(p))
    box = Rect2D(20, 20, 40, 30)
    v.shapes.append(box)
    v.selected_shape = [box]
    v.currently_drawn_shape = None
    return v, box


def _move(viewer, buttons, to=QPointF(80, 90)):
    viewer.lastPoint = viewer._image_point(QMouseEvent(
        QEvent.Type.MouseMove, QPointF(30, 30), QPointF(30, 30), Qt.MouseButton.NoButton,
        buttons, Qt.KeyboardModifier.NoModifier))
    viewer.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, to, to, Qt.MouseButton.NoButton,
                                      buttons, Qt.KeyboardModifier.NoModifier))


@pytest.mark.parametrize("button", [Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton])
def test_right_or_middle_drag_does_not_move_annotations(viewer, button):
    v, box = viewer
    before = (box.x(), box.y())
    _move(v, button)
    assert (box.x(), box.y()) == before


def test_left_drag_moves_them(viewer):
    v, box = viewer
    before = (box.x(), box.y())
    _move(v, Qt.MouseButton.LeftButton)
    assert (box.x(), box.y()) != before
