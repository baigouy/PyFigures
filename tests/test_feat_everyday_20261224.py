"""Everyday features: recovery copies without the chat, Open recent, pasted pictures, copy
as image. What the person gets: files, panels, undo, reopening."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from qtpy.QtCore import QMimeData, QUrl
from qtpy.QtGui import QColor, QImage
from qtpy.QtWidgets import QApplication, QMenu, QMessageBox

from pyfigures.gui import autosave, clipboard_pictures, pfgui, recent_figures, user_prefs

HERE = Path(__file__).parent


def _figure(folder, name="fig.pyf"):
    from batoolset.img import Img
    from pyfigures import mcp_server as M
    pyf = str(Path(folder) / name)
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X", spacing=3)
    for i, v in enumerate((60, 180)):
        png = str(Path(folder) / f"{Path(name).stem}_{i}.tif")
        Img(np.full((40, 60), v, np.uint8), dimensions="hw").save(png)
        M.add_image(pyf, [0], png, label="AB"[i])
    return pyf


def _panels(w):
    from batoolset.drawings.shapes.image2d import Image2D
    out, stack = [], list(w.paint.EZFIG_panel.shapes_to_draw)
    while stack:
        s = stack.pop(0)
        if isinstance(s, Image2D):
            out.append(s)
        stack.extend(getattr(s, "content", None) or [])
    return out


def _events(n=5):
    for _ in range(n):
        QApplication.processEvents()


def _edit(w):
    canvas = w.paint.EZFIG_panel
    canvas.set_current_selection(canvas.shapes_to_draw[0])
    canvas.duplicate()
    w._flush_pending_checkpoints()


def _copy_now(w, now=None):
    done = w._autosave.tick(now)
    if done:
        w._autosave._job.join(30)
    return done


def _folders(root):
    return [p for p in Path(root).iterdir() if p.is_dir()] if Path(root).is_dir() else []


@pytest.fixture
def store(tmp_path, monkeypatch):
    folder = tmp_path / "autosave"
    monkeypatch.setenv("PYFIGURES_AUTOSAVE_DIR", str(folder))
    monkeypatch.setattr(autosave, "OFFSCREEN_TOO", True)
    monkeypatch.setattr(autosave, "_offered_this_run", [True])
    monkeypatch.setattr(pfgui.EZFIG_GUI, "show_tips", lambda self: None)
    user_prefs.save_recent_figures([])
    yield folder
    user_prefs.save_recent_figures([])


@pytest.fixture
def make(qapp, store):
    made = []

    def new(path=None):
        w = pfgui.EZFIG_GUI()
        w.show()
        if path:
            assert w._open_as_current_figure(path)
        _events()
        made.append(w)
        return w
    yield new
    for w in made:
        w._dirty = False
        w.close()
    _events()


def _child(pyf, store, how):
    env = dict(os.environ, PYFIGURES_AUTOSAVE_DIR=str(store), PYTHONPATH=os.pathsep.join(sys.path))
    p = subprocess.Popen([sys.executable, str(HERE / "autosave_child_20261224.py"), pyf, how], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    lines = []
    for line in p.stdout:
        lines.append(line)
        if "READY" in line:
            return p
    p.wait()
    raise AssertionError("".join(lines)[-3000:])


def _answers(monkeypatch, choice):
    """The recovery dialog answered by *choice*(dialog) -> accepted or not."""
    seen = []

    def exec_(self):
        seen.append([self.list.item(i).text() for i in range(self.list.count())])
        return int(choice(self))
    monkeypatch.setattr(autosave.RecoverDialog, "exec", exec_)
    return seen


# ---- crash recovery

def test_work_lost_in_a_crash_comes_back_unsaved(make, store, tmp_path, monkeypatch):
    pyf = _figure(tmp_path)
    before = Path(pyf).read_bytes()
    child = _child(pyf, store, "crash")
    child.wait(30)
    assert Path(pyf).read_bytes() == before              # never over the user's file

    w = make()
    autosave._offered_this_run[0] = False
    seen = _answers(monkeypatch, lambda d: True)
    w._autosave.tick()
    assert len(seen) == 1 and "fig.pyf" in seen[0][0]
    assert len(_panels(w)) == 4 and all(p.img is not None for p in _panels(w))
    assert w._dirty and w.current_file is None and "fig.pyf (recovered)" in w.windowTitle()
    w._autosave.tick()
    assert len(seen) == 1                                # offered once
    assert w._nothing_to_undo()

    # Save asks, the original's name filled in; elsewhere is fine and leaves the original
    asked = []
    out = str(tmp_path / "rescued.pyf")
    monkeypatch.setattr(pfgui, "saveFileDialog", lambda **k: asked.append(k["path"]) or out)
    assert w.save_pyfigures()
    _events()
    assert [os.path.normcase(p) for p in asked] == [os.path.normcase(pyf)]
    assert Path(pyf).read_bytes() == before
    assert json.loads((tmp_path / "rescued.caption.json").read_text(encoding="utf-8"))["title"] == "Before the crash"
    assert _folders(store) == []
    assert "recovered" not in w.windowTitle()
    assert len(_panels(make(out))) == 4


def test_a_running_pyfigures_keeps_its_copies_to_itself(make, store, tmp_path):
    pyf = _figure(tmp_path)
    child = _child(pyf, store, "wait")
    try:
        assert len(_folders(store)) == 1
        assert autosave.left_behind() == []
        w = make()
        w._autosave.tick()
        assert len(_folders(store)) == 1
    finally:
        child.kill()
        child.wait(30)
    found = autosave.left_behind()
    assert len(found) == 1 and found[0]["about"]["original"]
    assert autosave.left_behind() == []                  # held while it is being offered
    found[0]["lock"].unlock()


def test_two_windows_of_one_run(make, store, tmp_path, monkeypatch):
    a, b = make(_figure(tmp_path, "a.pyf")), make(_figure(tmp_path, "b.pyf"))
    for w in (a, b):
        _edit(w)
        assert _copy_now(w)
    assert len(_folders(store)) == 2 and autosave.left_behind() == []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *x, **k: QMessageBox.Cancel))
    a.close()                                            # changed their mind: still there
    assert a._autosave.folder.is_dir() and a._autosave.timer.isActive()
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *x, **k: QMessageBox.Discard))
    a.close()
    assert _folders(store) == [b._autosave.folder]


def test_discard_then_new_or_open_forgets_the_copy(make, store, tmp_path, monkeypatch):
    w = make(_figure(tmp_path))
    _edit(w)
    assert _copy_now(w)
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *x, **k: QMessageBox.Discard))
    monkeypatch.setattr(pfgui, "openFileNameDialog", lambda **k: None)
    w.open_figure()                                      # Discard, then no file chosen: nothing lost yet
    _events()
    assert len(_folders(store)) == 1 and len(_panels(w)) == 4
    w.new_fig()
    _events()
    assert _folders(store) == []


def test_at_most_every_two_minutes_and_only_when_changed(make, store, tmp_path):
    w = make(_figure(tmp_path))
    assert not _copy_now(w, 0) and _folders(store) == []         # nothing unsaved
    _edit(w)
    assert _copy_now(w, 1000)
    _edit(w)
    assert not _copy_now(w, 1000 + autosave.EVERY_S - 1)
    assert _copy_now(w, 1000 + autosave.EVERY_S)
    assert not _copy_now(w, 5000)                                # as the last copy
    for i in range(4):
        w.main_space_spinner.setValue(5 + i)
        w._flush_pending_checkpoints()
        assert _copy_now(w, 6000 + 1000 * i)
    folder = w._autosave.folder
    assert sorted(p.name for p in folder.glob("*.pyf")) == ["copy_000004.pyf", "copy_000005.pyf", "copy_000006.pyf"]
    # an emptied figure does not replace the copy of the full one
    w.paint.EZFIG_panel.shapes_to_draw = []
    w.save_state(show_popup=False)
    assert not _copy_now(w, 90000)


def test_undo_back_to_the_saved_figure_leaves_nothing_to_recover(make, store, tmp_path):
    w = make(_figure(tmp_path))
    _edit(w)
    w.save_pyfigures()
    _edit(w)
    assert _copy_now(w)
    w.undo()
    _events()
    assert not w._dirty and _folders(store) == []


def test_copy_cut_by_the_crash_gives_the_one_before(make, store, tmp_path):
    w = make(_figure(tmp_path))
    _edit(w)
    assert _copy_now(w, 0)
    _edit(w)
    assert _copy_now(w, 1000)
    folder = w._autosave.folder
    assert autosave._newest(folder)["path"].endswith("copy_000002.pyf")
    (folder / "copy_000002.pyf").write_bytes(b"\0" * 500)
    assert autosave._newest(folder)["path"].endswith("copy_000001.pyf")
    (folder / "copy_000003.pyf").write_text("<list>")            # no note beside it
    assert autosave._newest(folder)["path"].endswith("copy_000001.pyf")


def test_saved_while_a_copy_is_being_written(make, store, tmp_path, monkeypatch):
    import threading
    w = make(_figure(tmp_path))
    _edit(w)
    go, real = threading.Event(), autosave.write_atomic

    def slow(*a, **k):
        go.wait(20)
        return real(*a, **k)
    monkeypatch.setattr(autosave, "write_atomic", slow)
    t0 = time.time()
    assert w._autosave.tick()
    assert time.time() - t0 < 5                          # the window did not wait for it
    assert w.save_pyfigures()
    _events()
    go.set()
    w._autosave._job.join(20)
    assert _folders(store) == [] and autosave.left_behind() == []


def test_unsaved_figure_keeps_its_caption_and_the_newest_text_wins(make, store, tmp_path, monkeypatch):
    pyf = _figure(tmp_path)
    caption = tmp_path / "fig.caption.json"
    child = _child(pyf, store, "crash")
    child.wait(30)
    caption.write_text(json.dumps({"title": "Typed after the copy", "caption": ""}), encoding="utf-8")
    os.utime(caption, (time.time() + 60, time.time() + 60))
    _answers(monkeypatch, lambda d: True)
    w = make()
    assert w.recover_unsaved_figure()
    assert json.loads(Path(w._sidecar_base() + ".caption.json").read_text(encoding="utf-8"))["title"] == \
        "Typed after the copy"
    # a second crash finds it again: the folder is this window's now
    folder = w._autosave.folder
    w._autosave.lock.unlock()
    found = autosave.left_behind()
    assert [c["folder"] for c in found] == [folder]
    found[0]["lock"].unlock()
    w._autosave.lock = autosave._take(folder)


def test_not_now_keeps_it_for_the_menu_and_delete_drops_it(make, store, tmp_path, monkeypatch):
    child = _child(_figure(tmp_path), store, "crash")
    child.wait(30)
    w = make()
    seen = _answers(monkeypatch, lambda d: False)
    assert not autosave.offer(w, new_only=True)
    assert len(seen) == 1 and len(_folders(store)) == 1
    assert not autosave.offer(w, new_only=True) and len(seen) == 1       # not asked again at start-up

    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    seen = _answers(monkeypatch, lambda d: d._delete() or False)
    assert not w.recover_unsaved_figure()
    assert len(seen) == 1 and _folders(store) == []


def test_never_in_headless_windows_or_tests(qapp, store, tmp_path, monkeypatch):
    monkeypatch.setattr(pfgui.EZFIG_GUI, "show_tips", lambda self: None)
    hidden = pfgui.EZFIG_GUI(headless=True)
    assert not hasattr(hidden, "_autosave")
    hidden.reload_state(_figure(tmp_path), append=False)
    hidden.current_file = str(tmp_path / "fig.pyf")
    hidden._mark_clean()
    monkeypatch.setattr(autosave, "OFFSCREEN_TOO", False)
    offscreen = pfgui.EZFIG_GUI()
    assert not hasattr(offscreen, "_autosave")
    offscreen.show()
    assert offscreen.recover_unsaved_figure() is False
    assert user_prefs.load_recent_figures() == [] and not store.exists()
    for w in (hidden, offscreen):
        w._dirty = False
        w.close()


# ---- Open recent

def test_open_recent(make, tmp_path, monkeypatch):
    a, b = _figure(tmp_path, "a.pyf"), _figure(tmp_path, "b & c.pyf")
    w = make(a)
    w._open_as_current_figure(b)
    w.save_pyfigures(file=str(tmp_path / "d.pyf"))
    names = [os.path.basename(p) for p in user_prefs.load_recent_figures()]
    assert names == ["d.pyf", "b & c.pyf", "a.pyf"]
    os.remove(b)
    file_menu = next(x for x in w.menuBar.actions() if x.text() == "File").menu()
    menu = next(x for x in file_menu.actions() if x.text() == "Open recent").menu()
    menu.aboutToShow.emit()
    acts = [x for x in menu.actions() if not x.isSeparator()]
    assert [x.text().split("   ")[0] for x in acts] == ["d.pyf", "b && c.pyf", "a.pyf", "Clear list"]
    assert [x.isEnabled() for x in acts] == [True, False, True, True]
    acts[2].trigger()
    assert w.wait_for_images(30)
    _events()
    assert os.path.normcase(w.current_file) == os.path.normcase(a) and not w._dirty
    menu.aboutToShow.emit()
    assert menu.actions()[0].text().startswith("a.pyf")
    menu.actions()[-1].trigger()
    menu.aboutToShow.emit()
    assert user_prefs.load_recent_figures() == [] and not menu.actions()[0].isEnabled()


def test_recent_keeps_ten_and_leaves_working_copies_out(store):
    for i in range(12):
        recent_figures.add(f"/figures/f{i}.pyf")
    recent_figures.add("/tmp/pyfigures_tutorial_abcd1234/demo.pyf")
    names = [os.path.basename(p) for p in user_prefs.load_recent_figures()]
    assert names == [f"f{i}.pyf" for i in range(11, 1, -1)]


# ---- paste a picture

def _shot(w=80, h=50):
    image = QImage(w, h, QImage.Format.Format_ARGB32)
    image.fill(QColor(200, 30, 60))
    image.setPixelColor(0, 0, QColor(0, 0, 255))
    return image


def _wait_panels(w, n):
    t0 = time.time()
    while len(_panels(w)) < n and time.time() - t0 < 30:
        _events()
        time.sleep(0.01)
    assert w.wait_for_images(30)
    _events()
    w._flush_pending_checkpoints()
    assert len(_panels(w)) == n


def test_paste_a_screenshot(make, tmp_path):
    pyf = _figure(tmp_path)
    w = make(pyf)
    QApplication.clipboard().setImage(_shot())
    w.paste()
    _wait_panels(w, 3)
    w.paint.EZFIG_panel.set_current_selection(None)
    w.paste()                                            # the same second: another file
    _wait_panels(w, 4)
    files = sorted(tmp_path.glob("pasted_*.png"))
    assert len(files) == 2
    saved = QImage(str(files[0]))
    assert (saved.width(), saved.height()) == (80, 50) and saved.pixelColor(0, 0) == QColor(0, 0, 255)
    assert saved.pixelColor(40, 25) == QColor(200, 30, 60)
    w.undo()
    assert len(_panels(w)) == 3
    w.redo()
    assert w.save_pyfigures()
    again = make(pyf)
    assert len(_panels(again)) == 4 and all(p.img is not None for p in _panels(again))


def test_paste_in_a_figure_without_a_file(make, tmp_path, monkeypatch):
    monkeypatch.setattr(clipboard_pictures, "pictures_folder", lambda: str(tmp_path / "Pictures" / "PyFigures"))
    w = make()
    clear = _shot()
    clear.fill(QColor(200, 30, 60, 0))                   # a program that forgot the transparency
    QApplication.clipboard().setImage(clear)
    w.paste()
    _wait_panels(w, 1)
    files = list((tmp_path / "Pictures" / "PyFigures").glob("*.png"))
    assert len(files) == 1 and _panels(w)[0].filename == str(files[0])
    assert w._dirty and w.current_file is None


def test_paste_still_takes_files_and_duplicates(make, tmp_path, monkeypatch):
    w = make(_figure(tmp_path))
    done = []
    monkeypatch.setattr(w, "dropEvent", lambda e: done.append("drop"))
    monkeypatch.setattr(w.paint.EZFIG_panel, "duplicate_sel", lambda: done.append("duplicate"))
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(tmp_path / "fig_0.tif"))])
    mime.setImageData(_shot())
    QApplication.clipboard().setMimeData(mime)
    w.paste()
    QApplication.clipboard().setText("words")
    w.paste()
    w.paint.EZFIG_panel.set_current_selection(_panels(w)[0])
    assert clipboard_pictures.copy_panel(w)
    w.paste()                                            # our own copy, a panel selected: as before
    assert done == ["drop", "duplicate", "duplicate"] and not list(tmp_path.glob("pasted_*"))


# ---- copy as image

def _array(image):
    from pyfigures.panel_source_preview import qimage_to_rgb
    return qimage_to_rgb(image).astype(int)


def test_copy_figure_and_panel_as_exported(make, tmp_path):
    w = make(_figure(tmp_path))
    w._render_png_without_prompt(str(tmp_path / "export.png"), dpi=300)
    exported = clipboard_pictures._on_white(QImage(str(tmp_path / "export.png")))
    assert clipboard_pictures.copy_figure(w)
    figure = QApplication.clipboard().image()
    assert figure.size() == exported.size() and abs(_array(figure) - _array(exported)).max() == 0
    assert round(figure.dotsPerMeterX() * 0.0254) == 300

    second = _panels(w)[1]
    w.paint.EZFIG_panel.set_current_selection(second)
    assert clipboard_pictures.copy_panel(w)
    panel = QApplication.clipboard().image()
    r = second.getRect(all=True)
    assert abs(panel.width() - r.width() * 300 / 72) <= 1 and abs(panel.height() - r.height() * 300 / 72) <= 1
    assert abs(_array(panel)[-20:, -20:] - 180).max() <= 1           # the second image, not the first
    assert not w._dirty


def test_copy_panel_without_one_selected_says_so(make, tmp_path, monkeypatch):
    w = make(_figure(tmp_path))
    said = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: said.append(a[2])))
    QApplication.clipboard().setText("kept")
    w.paint.EZFIG_panel.set_current_selection(None)
    assert not clipboard_pictures.copy_panel(w) and len(said) == 1
    assert not clipboard_pictures.copy_figure(make())
    assert QApplication.clipboard().text() == "kept"


def test_menu_entries_explain_themselves(make):
    w = make()
    for top, texts in (("File", ("Open recent", "Recover unsaved figure…")),
                       ("Edit", ("Copy figure as image", "Copy panel as image"))):
        menu = next(a for a in w.menuBar.actions() if a.text() == top).menu()
        assert isinstance(menu, QMenu) and menu.toolTipsVisible()
        for text in texts:
            act = next(a for a in menu.actions() if a.text() == text)
            assert (act.menu() or act).toolTip() not in ("", text)
