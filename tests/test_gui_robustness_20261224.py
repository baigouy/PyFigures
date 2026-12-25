"""GUI robustness and speed, from the review (2026-12-17): network and disk work froze the
window; a failed image load blocked every later export for 10 minutes; two .pyf opened at
once mixed their file and mode; undoing back to the saved figure still asked to save;
every click laid the whole figure out again; the panel editor drew its panel twice per
repaint; the tutorial's timer never stopped.

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os
import threading
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from qtpy.QtCore import QEvent, QMimeData, QPointF, Qt, QUrl  # noqa: E402
from qtpy.QtGui import QImage, QKeySequence, QMouseEvent, QPainter, QWheelEvent  # noqa: E402
from qtpy.QtWidgets import QApplication, QShortcut  # noqa: E402

from pyfigures import mcp_server as M  # noqa: E402
from test_assistant_live import runtime, gui, _figure  # noqa: E402,F401


def _wait(qapp, cond, timeout=20):
    t0 = time.time()
    while not cond() and time.time() - t0 < timeout:
        qapp.processEvents()
        time.sleep(0.005)
    assert cond()


@pytest.fixture
def window(qapp, gui, tmp_path):
    g = gui()
    g.resize(1000, 800)
    g.show()
    pyf = _figure(tmp_path)
    g._start_pyf_loader([pyf], append=False, reset_undo=True)
    assert g.wait_for_images(30)
    _wait(qapp, lambda: g.current_file == pyf)
    return g


# ---- work off the GUI thread

def test_off_gui_thread_keeps_the_window_alive(qapp):
    from qtpy.QtCore import QTimer
    from pyfigures.gui.pfgui import _off_gui_thread
    ticks, where = [], []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(5)

    def slow():
        where.append(threading.current_thread())
        end = time.time() + 20           # until the window has lived on: a busy Mac needs longer
        while len(ticks) <= 3 and time.time() < end:
            time.sleep(0.01)
        return 7
    assert _off_gui_thread(slow) == 7
    timer.stop()
    assert where[0] is not threading.main_thread() and len(ticks) > 3
    with pytest.raises(KeyError):
        _off_gui_thread(lambda: {}["x"])


def test_an_omero_server_is_asked_off_the_gui_thread(gui, tmp_path, monkeypatch):
    from batoolset import omero_web as O
    where = []
    monkeypatch.setattr(O, "parse_omero_url", lambda url: ("https://omero.example", 1))
    monkeypatch.setattr(O, "image_data", lambda url: where.append(threading.current_thread()))
    f = tmp_path / "x.pyf"
    f.write_text('<filename>"https://omero.example/webclient/?show=image-1"</filename>', encoding="utf-8")
    gui()._login_to_omero_servers_of([str(f)])
    assert where and where[0] is not threading.main_thread()


# ---- loading

def test_a_failed_drop_does_not_block_exports(qapp, gui, tmp_path, monkeypatch):
    import sys
    g = gui()
    _figure(tmp_path)
    monkeypatch.setattr(sys, "excepthook", lambda *a: None)
    called = []

    def broken(images):
        called.append(images)
        raise RuntimeError("the row could not be made")
    g._load_images_then_callback([str(tmp_path / "a.tif")], broken)
    try:
        _wait(qapp, lambda: called)
    except RuntimeError:
        pass
    _wait(qapp, lambda: not g._active_img_loaders, timeout=5)


def test_two_files_opened_at_once_are_taken_in_turn(qapp, gui, tmp_path):
    g = gui()
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    first, second = _figure(tmp_path / "one"), _figure(tmp_path / "two")
    g._start_pyf_loader([first], append=False, reset_undo=True)
    g._start_pyf_loader([second], append=True)                 # a merge, before the first ended
    assert g.wait_for_images(30)
    _wait(qapp, lambda: not g._images_loading())
    assert len(g.paint.EZFIG_panel.shapes_to_draw) == 2
    assert g.current_file is None and g._dirty                 # the merge is a new composition
    g._start_pyf_loader([first], append=False, reset_undo=True)
    g._start_pyf_loader([second], append=False, reset_undo=True)
    assert g.wait_for_images(30)
    _wait(qapp, lambda: not g._images_loading())
    assert g.current_file == second and not g._dirty
    assert len(g.paint.EZFIG_panel.shapes_to_draw) == 1


# ---- undo and the unsaved mark

def test_undo_back_to_the_saved_figure_is_clean(qapp, window, tmp_path):
    g = window

    def edit(space):
        g.main_space_spinner.setValue(space)
        g._flush_pending_checkpoints()
    edit(8)
    assert g.save_pyfigures(file=str(tmp_path / "saved.pyf")) and not g._dirty
    edit(14)
    assert g._dirty
    g.undo()
    assert g.main_space_spinner.value() == 8 and not g._dirty
    g.redo()
    assert g.main_space_spinner.value() == 14 and g._dirty
    g.undo()
    assert not g._dirty
    # the file changed meanwhile (another program): not the same figure any more
    g.redo()
    with open(g.current_file, "a", encoding="utf-8") as f:
        f.write("<!-- changed -->")
    g.undo()
    assert g._dirty


# ---- clicks and zoom

def _click(panel, point, button=Qt.MouseButton.LeftButton):
    p = QPointF(point) * panel.scale
    for t in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        QApplication.sendEvent(panel, QMouseEvent(t, p, panel.mapToGlobal(p), button, button,
                                                  Qt.KeyboardModifier.NoModifier))


def test_a_click_does_not_lay_the_figure_out_again(qapp, window, monkeypatch):
    panel = window.paint.EZFIG_panel
    row = panel.shapes_to_draw[0]
    panel.grab()
    qapp.processEvents()
    packed = []
    real = panel.repack_all
    monkeypatch.setattr(panel, "repack_all", lambda: packed.append(1) or real())
    where = [(s.x(), s.y()) for s in row.content]
    _click(panel, row.content[0].getRect(all=True).center())
    assert panel.selected_shape is not None
    panel.grab()
    _click(panel, QPointF(5000, 5000))
    assert panel.selected_shape is None
    panel.grab()
    assert packed == [] and [(s.x(), s.y()) for s in row.content] == where
    panel.update()                                             # a real change still does
    panel.grab()
    assert packed


def test_zoom_limits_are_the_canvas_ones(window):
    bar = next(w for w in window.findChildren(object) if type(w).__name__ == "ZoomBar")
    for asked, got in ((0.02, 0.02), (30, 30), (1e-6, 0.01), (1e6, 50)):
        bar.set_scale(asked)
        assert bar.scale() == pytest.approx(got)
    bar.set_scale(1)


def test_ctrl_wheel_zooms_around_the_mouse(qapp, window):
    bar = next(w for w in window.findChildren(object) if type(w).__name__ == "ZoomBar")
    area, canvas = window.paint.scrollArea, window.paint.EZFIG_panel
    bar.set_scale(6)
    qapp.processEvents()
    pos = QPointF(area.viewport().rect().center())

    def under():
        p = canvas.mapFrom(area.viewport(), pos.toPoint())
        return p.x() / canvas.scale, p.y() / canvas.scale
    area.horizontalScrollBar().setValue(area.horizontalScrollBar().maximum() // 2)
    area.verticalScrollBar().setValue(area.verticalScrollBar().maximum() // 2)
    before = under()
    from qtpy.QtCore import QPoint
    QApplication.sendEvent(area.viewport(), QWheelEvent(
        pos, area.viewport().mapToGlobal(pos), QPoint(0, 0), QPoint(0, 120), Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.ControlModifier, Qt.ScrollPhase.NoScrollPhase, False))
    assert bar.scale() == pytest.approx(6.6)
    assert under() == pytest.approx(before, abs=1)


# ---- shortcuts and messages

def test_paste_adds_copied_files_else_duplicates(window, tmp_path, monkeypatch):
    done = []
    monkeypatch.setattr(window.paint.EZFIG_panel, "duplicate_sel", lambda: done.append("duplicate"))
    monkeypatch.setattr(window, "dropEvent", lambda e: done.append([u.toLocalFile() for u in e.mimeData().urls()]))
    held = QMimeData()

    class Clipboard:
        @staticmethod
        def mimeData():
            return held
    monkeypatch.setattr(QApplication, "clipboard", staticmethod(lambda: Clipboard))
    held.setText("some text")
    window.paste()
    held.setUrls([QUrl.fromLocalFile(str(tmp_path / "a.tif"))])
    window.paste()
    assert done[0] == "duplicate"
    assert [os.path.normcase(os.path.normpath(p)) for p in done[1]] == [os.path.normcase(str(tmp_path / "a.tif"))]


def test_no_debug_shortcut(window):
    keys = [s.key().toString(QKeySequence.SequenceFormat.PortableText) for s in window.findChildren(QShortcut)]
    assert "Ctrl+V" in keys and "Ctrl+T" not in keys


# ---- tutorial

def test_the_tutorial_timer_runs_only_while_shown(qapp, gui):
    from pyfigures.gui.tutorial import TutorialController, TutorialStep
    g = gui()
    g.show()
    ctrl = TutorialController(g)
    assert not ctrl._overlay._timer.isActive()
    ctrl.start([TutorialStep("t", "m", lambda w: None)])
    qapp.processEvents()
    assert ctrl._overlay._timer.isActive()
    ctrl.stop()
    assert not ctrl._overlay._timer.isActive()


# ---- the panel editor's painting

@pytest.fixture
def pane(qapp, tmp_path):
    from batoolset.drawings.shapes.Position import Position
    from batoolset.drawings.shapes.image2d import Image2D
    from batoolset.drawings.shapes.rect2d import Rect2D
    from batoolset.drawings.shapes.scalebar import ScaleBar
    from batoolset.drawings.shapes.txt2d import TAText2D
    from pyfigures.gui.annotation_editor import VectorialDrawPane2
    _figure(tmp_path)
    img = Image2D(str(tmp_path / "a.tif"))
    img.annotations = [TAText2D("A", placement=Position("top-left")), TAText2D("B", placement=Position("top-left")),
                       ScaleBar(10, "10 µm"), Rect2D(5, 5, 12, 9), Image2D(str(tmp_path / "b.tif"))]
    return VectorialDrawPane2(background=img)


def test_the_panel_is_drawn_once_and_looks_the_same(pane, monkeypatch):
    drawn = []
    real = pane.background.draw_bg
    monkeypatch.setattr(pane.background, "draw_bg", lambda *a, **k: drawn.append(1) or real(*a, **k))
    now = pane.grab().toImage()
    assert len(drawn) == 1
    # as it was painted before: the whole panel drawn first on a throw-away image

    def whole_panel_first():
        image = QImage(100, 100, QImage.Format.Format_RGB32)
        painter = QPainter(image)
        pane.background.draw(painter)
        painter.end()
    monkeypatch.setattr(pane, "_settle_annotations", whole_panel_first)
    assert pane.grab().toImage() == now


def test_an_error_while_painting_ends_the_painter(pane, monkeypatch):
    def broken(*a, **k):
        raise ZeroDivisionError("bad annotation")
    monkeypatch.setattr(pane.background, "draw_bg", broken)
    painters = []
    real = pane._paint

    def watched(painter):
        painters.append(painter)
        real(painter)
    monkeypatch.setattr(pane, "_paint", watched)
    image = QImage(50, 50, QImage.Format.Format_RGB32)
    with pytest.raises(ZeroDivisionError):
        import pyfigures.gui.annotation_editor as AE
        monkeypatch.setattr(AE, "QPainter", lambda _target: QPainter(image))
        pane.paintEvent(None)
    assert painters and not painters[0].isActive()
