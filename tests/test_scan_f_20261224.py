"""Findings of the scan of 2026-12-24, area F: what the chat writes beside a figure, the bug
recorder, review comments, posters and albums. No model, no real settings.

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import json
import math
import os
import threading

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from PIL import Image  # noqa: E402
from qtpy.QtCore import QPointF, Qt  # noqa: E402
from qtpy.QtWidgets import QDialog, QFileDialog, QLineEdit, QMessageBox  # noqa: E402

from pyfigures.assistant import chat_replay as R  # noqa: E402


def _png(path, size=(400, 300), color=(200, 30, 30), **kw):
    Image.new("RGB", size, color).save(path, **kw)
    return str(path)


# -- caption, statistics, alt text written by the chat ----------------------------------------
def _figure(folder, name):
    from pyfigures import mcp_server as M
    pyf = str(folder / name)
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X")
    M.add_image(pyf, [0], _png(folder / f"{name}.png"))
    return pyf


def _caption(pyf):
    path = os.path.splitext(pyf)[0] + ".caption.json"
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)["caption"]


def _type_caption(pyf, text):
    with open(os.path.splitext(pyf)[0] + ".caption.json", "w", encoding="utf-8") as f:
        json.dump({"title": None, "caption": text}, f)


@pytest.fixture
def live(qapp, tmp_path, monkeypatch):
    """(window on fig.pyf, chat(tool, **arguments)): the chat's own path, without a model."""
    from pyfigures.assistant import launch, session
    from pyfigures.assistant.partner_gui import PartnerGUI
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setenv("PYFIGURES_LIVE_RUNTIME", str(runtime))
    monkeypatch.setattr(session, "STATE", runtime)
    monkeypatch.setattr(PartnerGUI, "show_tips", lambda self: None)
    w = PartnerGUI()
    _open(w, _figure(tmp_path, "fig.pyf"))
    launch.start_live_session(w)

    def chat(tool, **arguments):
        box = {}

        def work():
            try:
                box["out"] = R.Runner((str(tmp_path), "fig")).run(R.Step("", 1, tool, arguments))
            except Exception as e:
                box["error"] = e
        t = threading.Thread(target=work)
        t.start()
        while t.is_alive():
            qapp.processEvents()
            t.join(0.02)
        if "error" in box:
            raise box["error"]
        return box["out"]
    yield w, chat
    launch.stop_live_session(w)
    w._dirty = False
    w.close()
    w.deleteLater()


def _open(w, pyf):
    w.reload_state(pyf, append=False)
    w.current_file = pyf
    w._mark_clean()


def test_save_writes_the_caption_of_the_chat(live, tmp_path):
    w, chat = live
    fig = w.current_file
    chat("set_figure_caption", caption="FROM CHAT")
    assert _caption(fig) is None and w._dirty          # nothing beside the file before a save
    assert w.save_pyfigures() and _caption(fig) == "FROM CHAT"
    copy = str(tmp_path / "copy.pyf")
    chat("set_figure_caption", caption="SECOND")
    assert w.save_pyfigures(copy) and _caption(copy) == "SECOND"
    assert _caption(fig) == "FROM CHAT"


def test_consolidating_keeps_the_unsaved_caption_of_the_chat(live, tmp_path, monkeypatch):
    from pyfigures.gui import pfgui
    w, chat = live
    chat("set_figure_caption", caption="FROM CHAT")
    out = tmp_path / "bundle" / "g.pyf"
    out.parent.mkdir()

    class Yes:
        def __init__(self, *a, **k):
            pass

        def exec_(self):
            return 1
    monkeypatch.setattr(pfgui, "CustomDialog", Yes)
    monkeypatch.setattr(pfgui, "saveFileDialog", lambda *a, **k: str(out))
    w.save_and_consolidate()
    assert w.current_file == str(out) and _caption(str(out)) == "FROM CHAT"


def test_save_after_sharing_stopped_keeps_the_caption_of_the_chat(live):
    from pyfigures.assistant import launch
    w, chat = live
    chat("set_figure_caption", caption="FROM CHAT")
    launch.stop_live_session(w)
    assert w.save_pyfigures() and _caption(w.current_file) == "FROM CHAT"


def test_sharing_again_keeps_the_unsaved_caption(live):
    from pyfigures.assistant import launch
    w, chat = live
    chat("set_figure_caption", caption="FROM CHAT")
    launch.stop_live_session(w)
    launch.start_live_session(w)
    assert "FROM CHAT" in str(chat("get_figure_caption"))
    assert w.save_pyfigures() and _caption(w.current_file) == "FROM CHAT"


def test_a_caption_typed_later_wins_over_the_chats(live):
    w, chat = live
    fig = w.current_file
    chat("set_figure_caption", caption="FROM CHAT")
    w.save_pyfigures()
    _type_caption(fig, "TYPED")
    assert "TYPED" in str(chat("get_figure_caption"))
    chat("save_live_figure", path=fig, overwrite=True)
    assert _caption(fig) == "TYPED"


def test_the_chats_caption_does_not_go_to_another_figure(live, tmp_path):
    w, chat = live
    chat("set_figure_caption", caption="FROM CHAT")
    w.save_pyfigures()
    second = _figure(tmp_path, "second.pyf")
    _open(w, second)
    assert "FROM CHAT" not in str(chat("get_figure_caption"))
    chat("save_live_figure", path=second, overwrite=True)
    assert _caption(second) is None


def test_a_procedure_saves_its_caption_step(qapp, tmp_path):
    fig = _figure(tmp_path, "fig.pyf")
    steps = [R.Step("", 1, "set_figure_caption", {"caption": "BY PROCEDURE"})]
    result = R.run_procedure_on_file(steps, fig)
    assert result["done"] == 1 and _caption(fig) == "BY PROCEDURE"
    # another output: the caption of the source goes with it, even with no caption step
    out = str(tmp_path / "out.pyf")
    R.run_procedure_on_file([], fig, out)
    assert _caption(out) == "BY PROCEDURE"


def test_a_refused_figure_leaves_the_open_panels_alone(live, tmp_path, monkeypatch):
    import xml.etree.ElementTree as ET
    w, _chat = live
    refused = str(tmp_path / "refused.pyf")
    w._save_state_to_file(refused)
    tree = ET.parse(refused)
    for img in tree.getroot().iter("Image2D"):
        for tag, value in (("opacity", "0.25"), ("custom_loading_script", "print(1)")):
            node = img.find(tag)
            (ET.SubElement(img, tag) if node is None else node).text = value
    tree.write(refused, encoding="utf-8")
    asked = []
    monkeypatch.setattr(type(w), "_scripts_allowed", lambda self, *a, **k: asked.append(1))    # No
    image = w.paint.EZFIG_panel.shapes_to_draw[0].content[0]
    before = image.opacity
    assert w.reload_state(refused, append=False) is False and asked
    assert w.paint.EZFIG_panel.shapes_to_draw[0].content[0] is image and image.opacity == before


# -- bug recorder, review -------------------------------------------------------------------------
def test_the_bug_recorder_hides_passwords(qapp):
    from qtpy.QtWidgets import QVBoxLayout
    from pyfigures.gui.bug_recorder import dialog_values
    d = QDialog()
    lay = QVBoxLayout(d)
    for text, mode in (("name", QLineEdit.EchoMode.Normal), ("FAKE-SECRET", QLineEdit.EchoMode.Password)):
        e = QLineEdit(text)
        e.setEchoMode(mode)
        lay.addWidget(e)
    d.show()
    assert [v["value"] for v in dialog_values(d)] == ["name", "(hidden)"]
    d.close()


def test_two_reviewers_with_the_same_words_are_both_kept():
    from pyfigures.gui.review.html_export import merge_comments
    a = {"x": None, "y": None, "general": True, "text": "OK for me", "author": "A", "ts": ""}
    b = dict(a, author="B")
    assert merge_comments([a], [b]) == [a, b]
    assert merge_comments([a, b], [b]) == [a, b]             # the same file imported twice


def test_a_damaged_review_file_is_kept(tmp_path):
    from pyfigures.gui.review.html_export import load_sidecar_comments, save_sidecar_comments, sidecar_path
    pyf = str(tmp_path / "fig.pyf")
    with open(sidecar_path(pyf), "w", encoding="utf-8") as f:
        f.write('{"comments": [{"text": "important"')
    save_sidecar_comments(pyf, load_sidecar_comments(pyf) + [{"text": "new"}])
    assert load_sidecar_comments(pyf) == [{"text": "new"}]
    with open(sidecar_path(pyf) + ".damaged", encoding="utf-8") as f:
        assert "important" in f.read()


# -- posters ----------------------------------------------------------------------------------------
@pytest.fixture
def canvas(qapp):
    from pyfigures.poster.poster_canvas import PosterCanvas
    return PosterCanvas()


@pytest.fixture
def boxes(monkeypatch):
    """Message boxes recorded; every question answered boxes.answer."""
    class Boxes(list):
        answer = QMessageBox.No
    seen = Boxes()
    for kind in ("warning", "critical", "information", "question"):
        monkeypatch.setattr(QMessageBox, kind, staticmethod(
            lambda *a, _k=kind, **k: (seen.append((_k, a[1], a[2])), seen.answer)[1]))
    return seen


@pytest.fixture
def win(qapp, boxes):
    from pyfigures.poster.poster_window import PosterWindow
    w = PosterWindow()
    yield w
    w.canvas.mark_saved()
    w.close()
    w.deleteLater()


def test_a_damaged_poster_leaves_the_open_one_alone(canvas, tmp_path):
    good, bad = str(tmp_path / "good.pyfposter"), tmp_path / "bad.pyfposter"
    canvas.add_image(_png(tmp_path / "a.png"))
    canvas.save(good, filetype="pyfposter")
    for text in ("<PosterDocument><broken", '<PosterDocument version="99"/>',
                 '<PosterDocument page_width_mm="50"><Image path="a" x_mm="?"/></PosterDocument>'):
        bad.write_text(text, encoding="utf-8")
        with pytest.raises(Exception):
            canvas.load(str(bad))
        assert len(canvas.shapes_to_draw) == 1 and canvas.page_width_mm == 210.0
        assert canvas.file_path == good


def test_a_poster_that_gained_a_page_asks_before_taking_an_albums_name(win, boxes, tmp_path, monkeypatch):
    from pyfigures.poster.poster_canvas import PosterCanvas
    album = tmp_path / "trip.pyfalbum"
    other = PosterCanvas()
    other.add_page(kind="spread")
    other.save(str(album), filetype="pyfalbum")
    before = album.read_bytes()
    win.canvas.save(str(tmp_path / "trip.pyfposter"), filetype="pyfposter")
    win.canvas.add_page(kind="single")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    assert win.save_poster() is False and album.read_bytes() == before
    new = str(tmp_path / "new.pyfalbum")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (new, "")))
    assert win.save_poster() is True and os.path.isfile(new) and album.read_bytes() == before
    # a name typed without its extension: asked too
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(tmp_path / "trip"), "")))
    assert win.save_poster_as() is False and album.read_bytes() == before


def test_a_source_data_bundle_never_replaces_the_poster(canvas, tmp_path):
    from pyfigures.poster.poster_source_data import export_poster_source_data
    folder = tmp_path / "proj"
    folder.mkdir()
    poster = folder / "poster.pyfposter"
    canvas.add_image(_png(tmp_path / "a.png"))
    canvas.save(str(poster), filetype="pyfposter")
    before = poster.read_bytes()
    out = export_poster_source_data(canvas, str(poster), str(folder))
    assert poster.read_bytes() == before
    assert os.path.dirname(out["document"]) == out["output_dir"] == str(folder / "poster_source_data")
    assert os.path.isfile(out["document"])


def test_a_pdf_that_cannot_be_written_is_an_error(canvas, tmp_path):
    folder = tmp_path / "taken.pdf"
    folder.mkdir()                        # as unwritable as a file open in a viewer, on every system
    for export in (lambda: canvas.save(str(folder), filetype="pdf", dpi=72),
                   lambda: canvas.export_album_pdf(str(folder), dpi=72)):
        with pytest.raises(OSError, match="could not write"):
            export()


def test_phone_photos_are_upright_and_old_posters_unchanged(canvas, tmp_path):
    from pyfigures.poster.poster_canvas import PosterCanvas
    exif = Image.Exif()
    exif[274] = 6                         # turned a quarter: 400 x 300 stored, 300 x 400 seen
    photo = _png(tmp_path / "phone.jpg", exif=exif)
    s = canvas.add_image(photo)
    assert (s.pixmap().width(), s.pixmap().height()) == (300, 400) and s.height_mm > s.width_mm
    canvas.set_background(photo)
    canvas.duplicate_page()
    path = tmp_path / "p.pyfalbum"
    canvas.save(str(path), filetype="pyfalbum")
    again = PosterCanvas()
    again.load(str(path))
    for page in again.pages:
        assert page.background.pixmap().width() == page.shapes_to_draw[0].pixmap().width() == 300
    # saved before the camera's turn was read: its box was made for the raw image
    path.write_text(path.read_text(encoding="utf-8").replace(' upright="1"', ""), encoding="utf-8")
    again.load(str(path))
    assert again.shapes_to_draw[0].pixmap().width() == again.background.pixmap().width() == 400


def test_an_image_above_qts_memory_limit_is_read(tmp_path, qapp):
    from qtpy.QtGui import QImageReader
    from pyfigures.poster.poster_shapes import load_pixmap
    if not hasattr(QImageReader, "allocationLimit"):
        pytest.skip("Qt 5 has no limit")
    path = _png(tmp_path / "a.png", (1000, 800))             # 3 MB
    before = QImageReader.allocationLimit()
    QImageReader.setAllocationLimit(1)
    try:
        assert load_pixmap(path).width() == 1000
        assert QImageReader.allocationLimit() == 1           # put back
    finally:
        QImageReader.setAllocationLimit(before)


def _drag(canvas, shape, corner, dx, dy):
    """Drag a corner handle as the mouse does, by dx, dy mm; the page position of the
    opposite corner before and after."""
    from pyfigures.poster.poster_canvas import _OPPOSITE_CORNER

    class Event:
        def __init__(self, x, y):
            self._p = QPointF(*canvas._mm_to_px(x, y))

        def position(self):
            return self._p

        def modifiers(self):
            return Qt.KeyboardModifier.NoModifier
    canvas.selected = shape
    fixed = _OPPOSITE_CORNER[corner]
    before = shape.corner_handles_mm()[fixed]
    p = shape.corner_handles_mm()[corner]
    canvas.mousePressEvent(Event(p.x(), p.y()))
    canvas.mouseMoveEvent(Event(p.x() + dx, p.y() + dy))
    canvas.mouseReleaseEvent(Event(p.x() + dx, p.y() + dy))
    return before, shape.corner_handles_mm()[fixed]


def test_a_small_text_does_not_jump_when_resized(canvas):
    t = canvas.add_text("some body text", x_mm=50, y_mm=50)
    w, h = t.width_mm, t.height_mm
    _drag(canvas, t, "br", 0.1, 0.1)
    assert abs(t.height_mm - h) < 0.3 and abs(t.width_mm - w) < 1.0


@pytest.mark.parametrize("theta", [0, 30, 90, 200])
@pytest.mark.parametrize("corner", ["br", "tl"])
@pytest.mark.parametrize("frame", ["none", "polaroid"])
def test_the_opposite_corner_stays_when_a_turned_photo_is_resized(canvas, tmp_path, theta, corner, frame):
    s = canvas.add_image(_png(tmp_path / "a.png"), x_mm=70, y_mm=90, width_mm=60, theta=theta)
    s.frame = frame
    width = s.width_mm
    a = math.radians(theta)
    sign = 1 if corner == "br" else -1
    dx, dy = sign * 20, sign * 15
    before, after = _drag(canvas, s, corner, dx * math.cos(a) - dy * math.sin(a),
                          dx * math.sin(a) + dy * math.cos(a))
    assert s.width_mm > width + 5
    assert abs(before.x() - after.x()) < 0.05 and abs(before.y() - after.y()) < 0.05


def test_the_page_size_of_an_album_changes_every_page(win):
    win.canvas.new_document(album=True)
    win.canvas.goto_page(1)
    win._on_page_preset_changed("A5")
    assert [(p.width_mm, p.height_mm) for p in win.canvas.pages] == [(148, 210), (296, 210), (148, 210)]
    assert win.page_combo.currentText() == "A5"              # shown for a spread too
    win.canvas.undo()
    assert [p.width_mm for p in win.canvas.pages] == [210, 420, 210]


@pytest.mark.parametrize("ext", ["png", "jpg", "tif"])
def test_exported_pictures_say_their_dpi(canvas, tmp_path, ext):
    out = str(tmp_path / f"o.{ext}")
    canvas.save(out, dpi=150)
    with Image.open(out) as im:
        assert [round(float(v)) for v in im.info["dpi"]] == [150, 150]


def test_a_dropped_figure_with_a_foreign_script_is_asked_about(canvas, boxes, tmp_path, monkeypatch):
    from pyfigures import script_trust
    from pyfigures.poster import poster_canvas as C
    script_trust.forget_all()
    foreign, plain = tmp_path / "foreign.pyf", tmp_path / "plain.pyf"
    foreign.write_text("<list><Image2D><custom_loading_script>print(1)</custom_loading_script>"
                       "</Image2D></list>", encoding="utf-8")
    plain.write_text("<list/>", encoding="utf-8")
    ran = []
    monkeypatch.setattr(C, "_render_pyf_to_png", lambda path, parent=None: ran.append(path) or path + ".png")
    canvas._resolve_pyf_paths([str(foreign), str(plain)])
    assert ran == [str(plain)] and [b[1] for b in boxes] == ["Security Warning"]
    boxes.answer = QMessageBox.Yes
    canvas._resolve_pyf_paths([str(foreign)])
    canvas._resolve_pyf_paths([str(foreign)])
    assert ran == [str(plain), str(foreign), str(foreign)] and len(boxes) == 2      # asked once
    script_trust.forget_all()


def test_exporting_a_poster_someone_sent_asks_before_its_scripts_run(win, boxes, tmp_path, monkeypatch):
    from pyfigures import script_trust
    from pyfigures.poster import poster_canvas as C
    script_trust.forget_all()
    pyf = tmp_path / "foreign.pyf"
    pyf.write_text("<list><Image2D><custom_loading_script>print(1)</custom_loading_script></Image2D></list>",
                   encoding="utf-8")
    for x in (50, 120):                                   # twice on the page: one question
        win.canvas.add_image(_png(tmp_path / f"flat{x}.png"), source_pyf=str(pyf), x_mm=x, y_mm=40)
    ran = []
    monkeypatch.setattr(C.subprocess, "run", lambda *a, **k: ran.append(a) or C.sys.exit("the figure was rendered"))
    monkeypatch.setattr(type(win.canvas), "get_dpi", lambda self: 72)
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(tmp_path / "o.pdf"), "PDF (*.pdf)")))
    win.export_poster()                                   # No
    assert not ran and [b[1] for b in boxes] == ["Security Warning", "Exported with pictures"]
    assert (tmp_path / "o.pdf").stat().st_size > 500
    win.canvas.file_path = str(tmp_path / "p.pyfposter")
    monkeypatch.setattr(win, "save_poster", lambda: True)
    win.export_source_data_bundle()                       # it draws the figures too: No = no bundle
    assert not ran and boxes[-1][1] == "Security Warning"
    assert C._may_render is None                          # the command line and MCP never ask
    script_trust.forget_all()


def test_a_figure_exported_as_a_picture_is_said(win, boxes, tmp_path, monkeypatch):
    from pyfigures.poster import poster_canvas as C
    from pyfigures.poster.poster_headless import _missing_warning
    pyf = tmp_path / "fig.pyf"
    pyf.write_text("<list/>", encoding="utf-8")
    win.canvas.add_image(_png(tmp_path / "flat.png"), source_pyf=str(pyf))

    def boom(*a, **k):
        raise RuntimeError("no vector")
    monkeypatch.setattr(C, "_render_pyf_subprocess", boom)
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(tmp_path / "o.pdf"), "PDF (*.pdf)")))
    monkeypatch.setattr(type(win.canvas), "get_dpi", lambda self: 72)
    win.export_poster()
    assert "fig.pyf" in boxes[-1][2] and "no vector" in boxes[-1][2]
    win.canvas.save(str(tmp_path / "o2.pdf"), dpi=72)
    assert "fig.pyf" in _missing_warning(win.canvas)["warnings"][0]      # the command line / MCP answer
    assert _missing_warning(win.canvas) == {}


def test_a_margin_wider_than_the_page_is_refused(tmp_path):
    from pyfigures.mcp_tools import poster as M
    p = str(tmp_path / "p.pyfposter")
    M.create_poster(p)
    out = M.sketch_poster_layout(p, "diptych", margin_mm=200)
    assert out.startswith("ERROR") and "no room" in out
