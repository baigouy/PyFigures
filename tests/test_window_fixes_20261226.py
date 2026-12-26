"""Window and chat session, code evaluation of 2026-12-26: the display range in the image
editor, procedures on figures with scripts, Undo of a chat message after another figure was
opened, captions that follow (or do not follow) a figure, undo after "Undo last MCP change",
remapped paths, the script question hidden from the model, journals named in a request, SVG
export errors, transparent pasted pictures."""
from __future__ import annotations

import json
import os
import stat
import threading
import time
import uuid
import xml.etree.ElementTree as ET

import numpy as np
import pytest
from PIL import Image
from qtpy.QtGui import QImage
from qtpy.QtWidgets import QDialog, QMessageBox

from pyfigures.assistant import chat_replay as R


# -- helpers --------------------------------------------------------------------------------------
def _figure(folder, name, n=1, color=(200, 30, 30)):
    from pyfigures import mcp_server as M
    pyf = str(folder / name)
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X")
    for k in range(n):
        p = str(folder / f"{name}_{k}.png")
        Image.new("RGB", (400, 300), color).save(p)
        M.add_image(pyf, [0], p)
    return pyf


def _with_script(pyf, code="x = 12345"):
    tree = ET.parse(pyf)
    img = next(tree.getroot().iter("Image2D"))
    node = img.find("custom_loading_script")
    node = ET.SubElement(img, "custom_loading_script") if node is None else node
    node.text = code
    tree.write(pyf, encoding="utf-8")
    return pyf


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def _caption(pyf):
    p = os.path.splitext(pyf)[0] + ".caption.json"
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)["caption"]


def _write_caption(base, text):
    with open(base + ".caption.json", "w", encoding="utf-8") as f:
        json.dump({"title": "T", "caption": text}, f)


def _files(w):
    from pyfigures.assistant.partner_gui import panels
    return [os.path.basename(str(p.filename)) for _, _, p in panels(w.paint.EZFIG_panel.shapes_to_draw)]


def _pump(qapp, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        time.sleep(0.005)


def _load(qapp, w, pyf):
    """File > Open recent, until the images are there."""
    w._mark_clean()                       # saved, or "Discard" in the question
    assert w.open_recent_figure(pyf)
    end = time.time() + 30
    while time.time() < end and (w.current_file != pyf or w._images_loading()):
        qapp.processEvents()
        time.sleep(0.005)
    _pump(qapp, 0.3)
    assert w.current_file == pyf


@pytest.fixture
def window(qapp, monkeypatch):
    from pyfigures.gui.pfgui import EZFIG_GUI
    monkeypatch.setattr(EZFIG_GUI, "show_tips", lambda self: None)
    made = []

    def make(cls=EZFIG_GUI):
        made.append(cls())
        return made[-1]
    yield make
    for w in made:
        w._dirty = False
        w.close()
        w.deleteLater()


@pytest.fixture
def live(qapp, tmp_path, monkeypatch):
    """A shared window on figA.pyf; chat(tool, ...) and control(operation, ...)."""
    from pyfigures.assistant import launch, session
    from pyfigures.assistant.partner_gui import PartnerGUI
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setenv("PYFIGURES_LIVE_RUNTIME", str(runtime))
    monkeypatch.setattr(session, "STATE", runtime)
    monkeypatch.setattr(PartnerGUI, "show_tips", lambda self: None)
    w = PartnerGUI()
    _load(qapp, w, _figure(tmp_path, "figA.pyf", 2))
    launch.start_live_session(w)

    def chat(tool, **arguments):
        box = {}

        def work():
            try:
                box["out"] = R.Runner((str(tmp_path), "figA")).run(R.Step("", 1, tool, arguments))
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

    def control(operation, **arguments):
        return w._live_session.execute(dict(operation=operation, arguments=arguments, request_id=str(uuid.uuid4())))
    yield w, chat, control
    launch.stop_live_session(w)
    w._dirty = False
    w.close()
    w.deleteLater()


EDIT = dict(width_mm=70)


# -- 1.2 display range ----------------------------------------------------------------------------
def _range_image(tmp_path, kind):
    from batoolset.drawings.shapes.image2d import Image2D
    if kind == "float":
        data = np.linspace(0, 1, 60 * 80, dtype=np.float32).reshape(60, 80)
        norm = {"range": "custom", "min_value": 0.123456, "max_value": 0.4}
    elif kind == "signed float":
        data = np.linspace(-3, 3, 60 * 80, dtype=np.float32).reshape(60, 80)
        norm = {"range": "custom", "min_value": -1.5, "max_value": 0.25}
    else:
        data = np.linspace(0, 4000, 60 * 80).astype(np.uint16).reshape(60, 80)
        norm = {"range": "custom", "min_value": 500, "max_value": 1500}
    from batoolset.img import Img
    path = str(tmp_path / "range.tif")
    Img(data, dimensions="hw").save(path)
    return Image2D(path, normalization=dict(norm, per_channel=False, ignore_hot_spots=False))


def _pixels(image2d):
    q = image2d.qimage.convertToFormat(QImage.Format.Format_RGB888)
    ptr = q.constBits()
    ptr.setsize(q.sizeInBytes())
    return np.frombuffer(bytes(ptr), np.uint8).reshape(q.height(), q.bytesPerLine())[:, :q.width() * 3]


def _edit_image(qapp, w, image, monkeypatch, act=lambda editor: None):
    """Double-click the panel, *act*, Ok: the panel that replaced it."""
    from batoolset.GUI.customdialog import CustomDialog

    def run(self, *a):
        act(self.main_widget)
        return QDialog.Accepted
    monkeypatch.setattr(CustomDialog, "exec_", run, raising=False)
    monkeypatch.setattr(CustomDialog, "exec", run)
    canvas = w.paint.EZFIG_panel
    canvas.update_image_annotations(image2d=image)
    return canvas.shapes_to_draw[0]


@pytest.mark.parametrize("wait", [0, 1.1], ids=["at once", "after the timer"])
@pytest.mark.parametrize("kind", ["integer", "float", "signed float"])
def test_ok_keeps_a_custom_display_range(qapp, window, tmp_path, monkeypatch, kind, wait):
    w = window()
    image = _range_image(tmp_path, kind)
    w.paint.EZFIG_panel.shapes_to_draw = [image]
    norm, pixels, seen = dict(image.normalization), _pixels(image).copy(), {}

    def look(editor):
        seen.update(range=editor.min_max_combo_box.currentData(), low=editor.min_spin_box.value(),
                    high=editor.max_spin_box.value(), enabled=editor.min_spin_box.isEnabled())
        _pump(qapp, wait)
    after = _edit_image(qapp, w, image, monkeypatch, look)
    _pump(qapp, 1.0)                                   # a timer left behind would write now
    assert after is not image and after.normalization == norm
    assert np.array_equal(_pixels(after), pixels)
    assert seen["range"] == "custom" and seen["enabled"]
    assert seen["low"] == pytest.approx(norm["min_value"], abs=1e-4)
    assert seen["high"] == pytest.approx(norm["max_value"], abs=1e-4)


def test_another_control_keeps_the_exact_range(qapp, window, tmp_path, monkeypatch):
    w = window()
    image = _range_image(tmp_path, "float")
    w.paint.EZFIG_panel.shapes_to_draw = [image]
    after = _edit_image(qapp, w, image, monkeypatch, lambda e: e.per_channel_checkbox.setChecked(True))
    n = after.normalization
    assert (n["range"], n["min_value"], n["max_value"], n["per_channel"]) == ("custom", 0.123456, 0.4, True)


def test_a_range_typed_just_before_ok_counts(qapp, window, tmp_path, monkeypatch):
    w = window()
    image = _range_image(tmp_path, "float")
    w.paint.EZFIG_panel.shapes_to_draw = [image]
    after = _edit_image(qapp, w, image, monkeypatch, lambda e: e.max_spin_box.setValue(0.75))
    assert after.normalization["max_value"] == pytest.approx(0.75)
    assert after.normalization["min_value"] == 0.123456


def test_float_limits_that_cross_stay_close(qapp, window, tmp_path, monkeypatch):
    w = window()
    image = _range_image(tmp_path, "float")
    w.paint.EZFIG_panel.shapes_to_draw = [image]
    after = _edit_image(qapp, w, image, monkeypatch, lambda e: e.min_spin_box.setValue(0.6))
    n = after.normalization
    assert n["min_value"] == pytest.approx(0.6) and 0.6 < n["max_value"] < 0.61      # was 1.6


def test_opening_the_editor_sets_no_range(qapp, window, tmp_path, monkeypatch):
    w = window()
    image = _range_image(tmp_path, "integer")
    image.normalization = None
    w.paint.EZFIG_panel.shapes_to_draw = [image]
    after = _edit_image(qapp, w, image, monkeypatch, lambda e: _pump(qapp, 1.1))
    assert after.normalization is None


# -- 2.1 a procedure on a figure with scripts -----------------------------------------------------
@pytest.fixture
def no_question(monkeypatch):
    asked = []
    for kind in ("warning", "question", "information", "critical"):
        monkeypatch.setattr(QMessageBox, kind, staticmethod(lambda *a, **k: (asked.append(a[1]), QMessageBox.No)[1]))
    return asked


def test_a_procedure_refuses_a_figure_with_a_script(qapp, tmp_path, no_question):
    from pyfigures.mcp_tools import workflow as W
    fig = _with_script(_figure(tmp_path, "mine.pyf", 2))
    before = _bytes(fig)
    steps = [R.Step("", 1, "set_figure_caption", {"caption": "hello"})]
    with pytest.raises(ValueError, match="script"):
        R.run_procedure_on_file(steps, fig)
    proc = str(tmp_path / "steps.json")
    R.save_procedure(steps, proc)
    out = str(tmp_path / "out.pyf")
    assert W.run_procedure(proc, fig).startswith("ERROR")
    assert W.run_procedure(proc, fig, out, keep_going=True).startswith("ERROR")
    assert R.main(["run", proc, fig]) == 1
    assert not no_question, "an invisible window asked a question"
    assert _bytes(fig) == before and _caption(fig) is None and not os.path.exists(out)


def test_a_procedure_runs_once_the_scripts_are_trusted(qapp, tmp_path, no_question):
    fig = _with_script(_figure(tmp_path, "mine.pyf", 2), "img = None")
    result = R.run_procedure_on_file([R.Step("", 1, "set_figure_caption", {"caption": "hello"})], fig,
                                     trust_scripts=True)
    assert result["saved"] and not no_question and _caption(fig) == "hello"
    assert "mine.pyf_1.png" in _bytes(fig).decode("utf-8")


# -- 2.2 Undo of a message belongs to its figure --------------------------------------------------
def test_undo_leaves_the_figure_opened_since_alone(qapp, live, tmp_path):
    w, chat, control = live
    b = _figure(tmp_path, "figB.pyf", 1, (0, 0, 200))
    before = _bytes(b)
    control("action_begin", text="make it 70 mm wide")
    chat("resize_figure", **EDIT)
    _load(qapp, w, b)                                   # during the reply
    record = control("action_finish")
    assert record["changed"] and record["status"] == "applied"
    with pytest.raises(ValueError, match="figA.pyf"):
        control("action_undo", ident=record["id"])
    assert _files(w) == ["figB.pyf_0.png"] and w.current_file == b and not w._dirty
    assert _bytes(b) == before


def test_a_reply_that_goes_on_in_another_figure_is_undone_there(qapp, live, tmp_path):
    w, chat, control = live
    b = _figure(tmp_path, "figB.pyf", 1, (0, 0, 200))
    control("action_begin", text="write the caption")
    chat("resize_figure", **EDIT)
    _load(qapp, w, b)
    chat("set_figure_caption", caption="OF B")
    record = control("action_finish")
    assert control("action_undo", ident=record["id"])["status"] == "undone"
    assert _files(w) == ["figB.pyf_0.png"] and w.current_file == b
    assert "OF B" not in str(chat("get_figure_caption"))


def test_undo_and_redo_after_the_reply_in_a_copy_of_the_figure(qapp, live, tmp_path):
    w, chat, control = live
    a = w.current_file
    control("action_begin", text="make it 70 mm wide")
    chat("resize_figure", **EDIT)
    record = control("action_finish")
    w.save_pyfigures()
    copy = str(tmp_path / "copy.pyf")                   # the very same content, another figure
    with open(copy, "wb") as f:
        f.write(_bytes(a))
    _load(qapp, w, copy)
    with pytest.raises(ValueError, match="another figure"):
        control("action_undo", ident=record["id"])
    control("action_begin", text="write the caption")
    chat("set_figure_caption", caption="OF THE COPY")
    record = control("action_finish")
    assert control("action_undo", ident=record["id"])["status"] == "undone"
    _load(qapp, w, a)
    with pytest.raises(ValueError, match="in this figure"):
        control("action_redo")


def test_save_as_keeps_the_undo_of_a_message(qapp, live, tmp_path):
    w, chat, control = live
    control("action_begin", text="make it 70 mm wide")
    chat("resize_figure", **EDIT)
    record = control("action_finish")
    w.save_pyfigures(str(tmp_path / "renamed.pyf"))
    assert control("action_undo", ident=record["id"])["status"] == "undone"


# -- 2.8, 2.9, 2.12 captions ----------------------------------------------------------------------
def test_a_discarded_chat_caption_does_not_come_back(qapp, live):
    w, chat, _control = live
    a = w.current_file
    chat("set_figure_caption", caption="UNWANTED")
    _load(qapp, w, a)
    assert "UNWANTED" not in str(chat("get_figure_caption"))
    w.save_pyfigures()
    assert _caption(a) is None


@pytest.mark.parametrize("shared", [False, True])
def test_save_as_over_a_figure_drops_its_caption(qapp, window, live, tmp_path, shared):
    replaced = _figure(tmp_path, "old.pyf")
    base = os.path.splitext(replaced)[0]
    _write_caption(base, "OF THE OLD FIGURE")
    with open(base + ".stats.json", "w", encoding="utf-8") as f:
        f.write("[]")
    w = live[0] if shared else window()
    if not shared:
        w.reload_state(_figure(tmp_path, "new.pyf"), append=False)
    w.save_pyfigures(replaced)
    assert _caption(replaced) is None and not os.path.exists(base + ".stats.json")
    _write_caption(base, "ITS OWN")
    w.save_pyfigures()                                   # a plain Save keeps it
    assert _caption(replaced) == "ITS OWN"
    other = str(tmp_path / "other.pyf")
    w.save_pyfigures(other)
    assert _caption(other) == "ITS OWN" and _caption(replaced) == "ITS OWN"


def test_sharing_an_unsaved_figure_keeps_its_caption(qapp, window, tmp_path):
    from pyfigures.assistant.launch import shareable_window
    w = window()
    w.reload_state(_figure(tmp_path, "fig.pyf"), append=False)
    assert w.current_file is None
    _write_caption(w._sidecar_base(), "MINE")
    new = shareable_window(w)
    try:
        assert new is not w and _caption(new._sidecar_base() + ".pyf") == "MINE"
        out = str(tmp_path / "saved.pyf")
        new.save_pyfigures(out)
        assert _caption(out) == "MINE"
    finally:
        new._dirty = False
        new.close()
        new.deleteLater()


# -- 2.10 undo after an undo ----------------------------------------------------------------------
def test_ctrl_z_does_not_bring_back_the_undone_mcp_change(qapp, window, tmp_path):
    from pyfigures import history, mcp_server
    fig = _figure(tmp_path, "mcp.pyf", 3)
    before = history.capture(fig)
    out = mcp_server.remove_image(fig, [0], 1)
    if not history.entries(fig):
        history.record(fig, "remove_image", {}, out, before)
    w = window()
    assert w._open_as_current_figure(fig)
    _pump(qapp)
    assert len(_files(w)) == 2
    w.undo_last_mcp_change()
    _pump(qapp)
    assert len(_files(w)) == 3 and not w._dirty and w.current_file == fig
    assert not w.undo_button.isEnabled()
    w.undo()
    assert len(_files(w)) == 3
    w.main_space_spinner.setValue(w.main_space_spinner.value() + 7)
    _pump(qapp, 1.2)
    w.undo()
    assert len(_files(w)) == 3


def test_replay_reset_puts_the_undo_history_back(qapp, live, tmp_path):
    from pyfigures.gui.replay_dialog import ReplayDialog
    w, _chat, _control = live
    space = w.main_space_spinner.value()
    w.main_space_spinner.setValue(space + 7)             # the person's own edit
    _pump(qapp, 1.2)
    proc = str(tmp_path / "steps.json")
    R.save_procedure([R.Step("", 1, "resize_figure", dict(EDIT))], proc)
    d = ReplayDialog(w, proc)
    d.run_all()
    assert all(ok for ok, _ in d.now.values()) and d.now
    narrow = round(w.paint.EZFIG_panel.shapes_to_draw[0].width())
    d.reset()
    plain = round(w.paint.EZFIG_panel.shapes_to_draw[0].width())
    assert plain != narrow
    w.undo()
    assert w.main_space_spinner.value() == space         # the person's edit, not the step
    assert round(w.paint.EZFIG_panel.shapes_to_draw[0].width()) == plain

    d.run_all()
    b = _figure(tmp_path, "figB.pyf")
    _load(qapp, w, b)
    d.reset()
    assert _files(w) == ["figB.pyf_0.png"] and "another figure" in d.status.text()
    d.close()


# -- 2.11 remapped paths --------------------------------------------------------------------------
def test_paths_remapped_while_opening_stay_an_unsaved_edit(qapp, window, tmp_path, monkeypatch):
    from pyfigures.gui import pfgui
    fig = _figure(tmp_path, "lib.pyf", 2)
    moved = tmp_path / "elsewhere"
    moved.mkdir()
    os.replace(tmp_path / "lib.pyf_1.png", moved / "renamed.png")
    w = window()
    asked = []

    class Box(QMessageBox):
        def exec(self):
            asked.append(self.text())
            return 0

        def clickedButton(self):
            return next(b for b in self.buttons() if "Remap" in b.text())

    def remap(old_prefix=""):
        def run(path, **_k):
            with open(path, encoding="utf-8") as f:
                xml = f.read()
            xml = xml.replace("lib.pyf_1.png", "elsewhere/renamed.png")
            with open(path, "w", encoding="utf-8") as f:
                f.write(xml)
            return "Changed 1"
        w._run_mcp_mutation(run, "Remapped")
    monkeypatch.setattr(pfgui, "_nobody_to_ask", lambda: False)
    monkeypatch.setattr(pfgui, "QMessageBox", Box)
    w.remap_paths_action = remap
    assert w._open_as_current_figure(fig)
    _pump(qapp, 0.5)
    assert len(asked) == 1
    assert _files(w) == ["lib.pyf_0.png", "renamed.png"]
    assert w._dirty and w.current_file == fig and w.undo_button.isEnabled()
    w._dirty = False


# -- 3.6 the script question is for the person ----------------------------------------------------
def test_the_model_cannot_answer_the_script_question(qapp, live, tmp_path, monkeypatch):
    from qtpy.QtCore import QTimer
    from qtpy.QtWidgets import QApplication
    from pyfigures.assistant.native_gui import NativeGUI
    w = live[0]
    w.show()
    evil = _with_script(_figure(tmp_path, "evil.pyf"))
    native, seen = NativeGUI(w._live_session), {}
    monkeypatch.setattr(QMessageBox, "windowTitle", lambda self: "")     # as on macOS

    def look():
        box = QApplication.activeModalWidget()
        try:
            seen["is_box"] = isinstance(box, QMessageBox)
            for scope in ("active", "main", "all"):
                seen[scope] = native.inventory(scope=scope)
            yes = box.button(QMessageBox.StandardButton.Yes)
            try:
                native.operate(native.register(yes))
            except ValueError as e:
                seen["refused"] = str(e)
        finally:
            box.reject()
    QTimer.singleShot(200, look)
    assert w.reload_state(evil, append=False) is False
    assert seen["is_box"] and seen["refused"]
    for scope in ("active", "main", "all"):
        assert seen[scope]["controls"] == [] and "only they can answer" in seen[scope]["note"]
    assert native.inventory(scope="main", limit=5)["controls"]           # usable again afterwards


# -- 5.6 journals ---------------------------------------------------------------------------------
@pytest.mark.parametrize("text, journal", [
    ("for Cell", "cell"), ("submit to Nature", "nature"), ("submit it to cell", "cell"), ("nature", "nature"),
    ("is it ready for cell?", "cell"), ("check it for nature", "nature"), ("IS IT READY FOR SCIENCE?", "science"),
    ("Resize the figure for Science, double column", "science"), ("the Nature guidelines", "nature"),
    ("use one and a half columns of Cell", "cell"), ("for Nature Communications please", "nature communications"),
    ("prêt pour Nature ?", "nature"), ("PNAS double column", "pnas")])
def test_a_named_journal_is_recognised(text, journal):
    from pyfigures.assistant.submission_review import target_from_text
    assert target_from_text(text)["journal"] == journal


@pytest.mark.parametrize("text", [
    "draw ROIs over every cell in a", "put the cell pictures in 2 columns", "the nature of the signal",
    "add a scale bar for cell a", "Scale bar for Cell A", "make each cell double column", "one image per cell",
    "a legend for cell counts", "rename the label to Cell", "Cell size is wrong", "zoom on the cell.",
    "arrange the images for cell and nucleus", "Cell 1 in red, Cell 2 in green", "colour the science panel",
    "is the figure ready for submission?"])
def test_ordinary_words_are_no_journal(text):
    from pyfigures.assistant.submission_review import target_from_text
    assert target_from_text(text) is None


def test_a_named_journal_stays_with_its_figure(qapp, live, tmp_path):
    w, _chat, control = live
    control("action_begin", text="make it fit a Nature double column")
    control("action_finish")
    control("action_begin", text="is it ready?")
    assert control("submission_review")["target"]["journal"] == "nature"
    control("submission_review", journal="nature")
    control("action_finish")
    _load(qapp, w, _figure(tmp_path, "other.pyf"))
    with pytest.raises(ValueError, match="NO_TARGET"):
        control("submission_review")                     # nor what the last turn checked
    control("action_begin", text="is it ready?")
    with pytest.raises(ValueError, match="NO_TARGET"):
        control("submission_review")
    control("action_finish")


# -- 6.2 exports and pasted pictures --------------------------------------------------------------
def test_an_svg_that_cannot_be_written_is_an_error(qapp, window, tmp_path, monkeypatch):
    said = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: said.append(a[2])))
    w = window()
    w.reload_state(_figure(tmp_path, "fig.pyf"), append=False)
    assert w._save(str(tmp_path / "missing" / "x.svg")) is False
    locked = tmp_path / "locked.svg"
    locked.write_text("OLD", encoding="utf-8")
    os.chmod(locked, stat.S_IREAD)
    try:
        if not os.access(locked, os.W_OK):               # (root writes anywhere)
            assert w._save(str(locked)) is False and locked.read_text(encoding="utf-8") == "OLD"
            assert len(said) == 2
    finally:
        os.chmod(locked, stat.S_IWRITE | stat.S_IREAD)
    assert said and "could not write" in said[0]
    assert w._save(str(tmp_path / "good.svg")) is True


@pytest.mark.parametrize("fmt", ["Format_ARGB32", "Format_ARGB32_Premultiplied", "Format_RGBA8888"])
def test_a_picture_with_alpha_zero_everywhere_keeps_its_colours(qapp, fmt, monkeypatch):
    from pyfigures.gui import clipboard_pictures as C
    fmt = getattr(QImage.Format, fmt)
    pixel = (30, 200, 10, 0)                             # in memory order
    real = QImage.convertToFormat

    def dirty(self, target, *a):
        """The bytes that fill up each line hold anything: here never 0."""
        out = real(self, target, *a)
        if target == QImage.Format.Format_Alpha8:
            ptr = out.bits()
            ptr.setsize(out.sizeInBytes())
            np.frombuffer(ptr, np.uint8).reshape(out.height(), out.bytesPerLine())[:, out.width():] = 255
        return out
    monkeypatch.setattr(QImage, "convertToFormat", dirty)
    for width in (100, 101, 102, 103):
        data = np.empty((20, width, 4), np.uint8)
        data[:] = pixel
        image = QImage(data.tobytes(), width, 20, width * 4, fmt).copy()
        out = C._plain(image)
        expected = (30, 200, 10) if fmt == QImage.Format.Format_RGBA8888 else (10, 200, 30)
        assert out.pixelColor(5, 5).getRgb()[:3] == expected
        assert out.pixelColor(width - 1, 19).getRgb()[:3] == expected


def test_real_transparency_still_goes_on_white(qapp):
    from pyfigures.gui import clipboard_pictures as C
    data = np.zeros((20, 101, 4), np.uint8)
    data[5:10, 5:10] = (10, 20, 30, 255)
    out = C._plain(QImage(data.tobytes(), 101, 20, 404, QImage.Format.Format_RGBA8888).copy())
    assert out.pixelColor(0, 0).getRgb()[:3] == (255, 255, 255)
    assert out.pixelColor(7, 7).getRgb()[:3] == (10, 20, 30)
