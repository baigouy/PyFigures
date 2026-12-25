"""Posters: landscape and custom page sizes, and text boxes that wrap with true point sizes
(asked 2026-12-24). Texts of files saved before keep their look: they scale with their box.

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import io
import json
import math
import os
import re
from contextlib import redirect_stderr, redirect_stdout

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from qtpy.QtCore import QEvent, QPointF, Qt
from qtpy.QtGui import QMouseEvent
from qtpy.QtWidgets import QMessageBox

from pyfigures import mcp_server as M
from pyfigures.mcp_tools import poster as poster_tools

LONG = ("Cells were imaged every five minutes for two hours at 37 degrees, then fixed, stained and "
        "counted by hand by two people who did not know the treatment. ") * 2

# as PyFigures wrote it before 2026-12-24
OLD_POSTER = """<?xml version='1.0' encoding='utf-8'?>
<PosterDocument version="1" page_width_mm="210.0" page_height_mm="297.0">
  <Text x_mm="20.0" y_mm="15.0" width_mm="90.0" height_mm="14.85" theta="0.0" style="h1">&lt;b&gt;Old title&lt;/b&gt;</Text>
</PosterDocument>
"""


def _run_inproc(op_args, timeout=120):
    from pyfigures.poster import poster_headless
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = poster_headless._main(list(op_args))
        except SystemExit as exc:
            code = exc.code or 2
    return (True, json.loads(out.getvalue())) if code == 0 else (False, err.getvalue().strip())


@pytest.fixture
def mcp(qapp, monkeypatch):
    monkeypatch.setattr(poster_tools, "_run_poster_op", _run_inproc)
    return M


@pytest.fixture
def canvas(qapp):
    from pyfigures.poster.poster_canvas import PosterCanvas
    return PosterCanvas()


@pytest.fixture
def win(qapp, monkeypatch):
    from pyfigures.poster.poster_window import PosterWindow
    asked = []
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: asked.append(a[2]) or QMessageBox.Yes))
    w = PosterWindow()
    w.asked = asked
    yield w
    w.canvas.mark_saved()
    w.close()
    w.deleteLater()


@pytest.fixture
def photo(tmp_path):
    from PIL import Image
    p = tmp_path / "p.png"
    Image.new("RGB", (200, 100), (200, 30, 30)).save(p)
    return str(p)


def ok(result):
    assert not result.startswith("ERROR"), result
    return json.loads(result)


def _drag(canvas, start_mm, end_mm):
    for kind, (x, y), button in ((QEvent.Type.MouseButtonPress, start_mm, Qt.MouseButton.LeftButton),
                                 (QEvent.Type.MouseMove, end_mm, Qt.MouseButton.NoButton),
                                 (QEvent.Type.MouseButtonRelease, end_mm, Qt.MouseButton.LeftButton)):
        pos = QPointF(*canvas._mm_to_px(x, y))
        ev = QMouseEvent(kind, pos, canvas.mapToGlobal(pos), button, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier)
        {QEvent.Type.MouseButtonPress: canvas.mousePressEvent, QEvent.Type.MouseMove: canvas.mouseMoveEvent,
         QEvent.Type.MouseButtonRelease: canvas.mouseReleaseEvent}[kind](ev)


def _spans(pdf):
    import fitz
    with fitz.open(pdf) as doc:
        size = tuple(round(v / 72 * 25.4) for v in doc[0].rect[2:])
        return size, [(s["text"], s["size"], [v / 72 * 25.4 for v in s["bbox"]])
                      for b in doc[0].get_text("dict")["blocks"] for ln in b.get("lines", ()) for s in ln["spans"]]


# ---- text

def test_a_text_wraps_at_its_width_and_prints_at_its_point_size(canvas, tmp_path):
    t = canvas.add_text(LONG, x_mm=20, y_mm=30, width_mm=70, font_size_pt=11)
    assert t.width_mm == 70 and t.font_size_pt == 11
    out = str(tmp_path / "o.pdf")
    canvas.save(out, dpi=300)
    page, spans = _spans(out)
    assert page == (210, 297)
    lines = {round(b[1], 1) for _t, _s, b in spans}
    assert len(lines) > 4
    assert all(size == pytest.approx(11, abs=0.1) for _t, size, _b in spans)
    assert min(b[0] for *_x, b in spans) == pytest.approx(20, abs=0.5)
    assert max(b[2] for *_x, b in spans) <= 90.5
    assert max(b[3] for *_x, b in spans) == pytest.approx(30 + t.height_mm, abs=1.0)


@pytest.mark.parametrize("dpi", [100, 300])
def test_svg_text_has_the_same_size_and_lines(canvas, tmp_path, dpi):
    canvas.add_text(LONG, x_mm=20, y_mm=30, width_mm=70, font_size_pt=11)
    out = str(tmp_path / "o.svg")
    canvas.save(out, dpi=dpi)
    svg = open(out, encoding="utf-8").read()
    found = []
    for scale, group in re.findall(r'<g [^>]*transform="matrix\(([\d.]+),0,0,[^>]*>(.*?)</g>', svg, re.S):
        found += [float(scale) * float(size) for size in re.findall(r'<text [^>]*font-size="([\d.]+)"', group)]
    assert len(found) > 4                                  # one element per line
    assert all(px / 96 * 72 == pytest.approx(11, abs=0.01) for px in found)    # an SVG pixel is 1/96 inch
    assert '<svg width="210mm" height="297mm"' in svg


def test_an_old_text_has_the_same_size_in_an_svg_of_any_dpi(canvas, tmp_path):
    """At 300 dpi it was written 3 times too big: Qt sizes the letters with the dpi."""
    from pyfigures.poster.poster_shapes import PosterText
    canvas.shapes_to_draw.append(PosterText('<span style="font-size:24pt">Title</span>', 40, 60, height_mm=15))
    written = []
    for dpi in (96, 300):
        canvas.save(str(tmp_path / "o.svg"), dpi=dpi)
        written.append((tmp_path / "o.svg").read_text(encoding="utf-8"))
    assert written[0] == written[1] and "Title" in written[0]


def test_the_same_lines_on_screen_and_in_a_picture(canvas, tmp_path):
    import numpy as np
    from PIL import Image
    t = canvas.add_text(LONG, x_mm=20, y_mm=30, width_mm=70, font_size_pt=11)
    out = str(tmp_path / "o.png")
    canvas.save(out, dpi=100)
    ink = np.asarray(Image.open(out).convert("L")) < 128
    rows, cols = np.nonzero(ink.any(axis=1))[0] / 100 * 25.4, np.nonzero(ink.any(axis=0))[0] / 100 * 25.4
    assert 19.5 < cols.min() and cols.max() < 90.5
    assert 30 < rows.min() and rows.max() < 30 + t.height_mm


@pytest.mark.parametrize("theta", [0, 35])
@pytest.mark.parametrize("side", ["r", "l"])
def test_dragging_a_side_changes_the_width_not_the_font(canvas, theta, side):
    t = canvas.add_text(LONG, x_mm=60, y_mm=100, width_mm=80, font_size_pt=11, theta=theta)
    height, undo = t.height_mm, len(canvas._undo_stack)
    assert set(t.resize_handles_mm()) == {"l", "r"}
    kept = "tl" if side == "r" else "tr"
    before, p = t.corner_handles_mm()[kept], t.resize_handles_mm()[side]
    inward = -30 if side == "r" else 30
    a = math.radians(theta)
    _drag(canvas, (p.x(), p.y()), (p.x() + inward * math.cos(a), p.y() + inward * math.sin(a)))
    after = t.corner_handles_mm()[kept]
    assert t.width_mm == pytest.approx(50, abs=0.1) and t.height_mm > height * 1.3
    assert t.font_size_pt == 11
    assert (after.x(), after.y()) == pytest.approx((before.x(), before.y()), abs=0.01)
    assert len(canvas._undo_stack) == undo + 1
    canvas.undo()
    t = canvas.shapes_to_draw[0]
    assert (t.width_mm, t.height_mm, t.font_size_pt) == (80, height, 11)


def test_a_text_is_the_same_once_saved_and_reopened(canvas, tmp_path):
    from pyfigures.poster.poster_canvas import PosterCanvas
    t = canvas.add_text('Mean <span style="font-size:22pt">big</span> $E = mc^2$ ' + LONG,
                        x_mm=20, y_mm=30, width_mm=70, font_size_pt=10.5, theta=12)
    canvas.duplicate_page(0)
    path = str(tmp_path / "a.pyfalbum")
    canvas.save(path)
    c = PosterCanvas()
    c.load(path)
    for page in c.pages:
        r = page.shapes_to_draw[0]
        assert r.wraps and r.font_size_pt == 10.5
        assert (r.x_mm, r.y_mm, r.width_mm, r.height_mm) == pytest.approx((t.x_mm, t.y_mm, 70, t.height_mm))
    for i, cv in enumerate((canvas, c)):
        cv.goto_page(0)
        cv.save(str(tmp_path / f"{i}.png"), dpi=80)
    assert (tmp_path / "0.png").read_bytes() == (tmp_path / "1.png").read_bytes()


def test_a_text_of_an_old_file_still_scales_with_its_box(canvas, tmp_path):
    path = tmp_path / "old.pyfposter"
    path.write_text(OLD_POSTER, encoding="utf-8")
    canvas.load(str(path))
    t, = canvas.shapes_to_draw
    assert not t.wraps and t.font_size_pt is None
    assert (t.x_mm, t.y_mm, t.width_mm, t.height_mm) == (20, 15, 90, 14.85)
    assert set(t.resize_handles_mm()) == {"tl", "tr", "bl", "br"}
    canvas.selected = t
    p = t.corner_handles_mm()["br"]
    _drag(canvas, (p.x(), p.y()), (p.x() + 45, p.y() + 7.4))
    assert t.width_mm / t.height_mm == pytest.approx(90 / 14.85) and t.width_mm > 130
    canvas.save(str(path))
    text = path.read_text(encoding="utf-8")
    assert 'version="1"' in text and "font_size_pt" not in text      # an older PyFigures still opens it
    canvas.add_text("new")
    canvas.save(str(path))
    assert 'version="2"' in path.read_text(encoding="utf-8")         # and refuses what it cannot keep


def test_the_dialog_sets_width_and_size_and_is_one_undo_step(canvas, monkeypatch):
    from pyfigures.poster import poster_text_dialog as D
    t = canvas.add_text(LONG, x_mm=20, y_mm=30, width_mm=100, style="body")
    n = len(canvas._undo_stack)
    seen = {}

    def use(self):
        size = self.editor.fontSizeSpinner
        seen["size"] = size.value()
        self.width_spin.setValue(60)
        size.setValue(140)                                  # above the figure editor's 100
        seen["set"] = t.font_size_pt
        self.style_combo.setCurrentIndex(self.style_combo.findData("h3"))
        seen["h3"] = size.value()
    monkeypatch.setattr(D.PosterTextDialog, "exec", use)
    canvas.edit_text(t)
    assert seen == {"size": 9.0, "set": 140, "h3": canvas.style_font_size_pt("h3")}
    assert (t.x_mm, t.y_mm, t.width_mm, t.style) == (20, 30, 60, "h3")
    assert t.font_size_pt == seen["h3"]
    assert len(canvas._undo_stack) == n + 1
    canvas.undo()
    assert canvas.shapes_to_draw[0].font_size_pt == 9 and canvas.shapes_to_draw[0].width_mm == 100


def test_opening_the_dialog_changes_nothing(canvas, qapp, monkeypatch):
    from pyfigures.poster import poster_text_dialog as D
    t = canvas.add_text("a<br><br>b " + LONG, width_mm=100, font_size_pt=30)
    before, n = (t.html, t.height_mm, t.font_size_pt), len(canvas._undo_stack)

    def show(self):
        self.setStyleSheet("* { font-size: 8pt; }")         # what a theme does
        self.show()
        qapp.processEvents()
        canvas.grab()
        self.close()
    monkeypatch.setattr(D.PosterTextDialog, "exec", show)
    canvas.edit_text(t)
    assert (t.html, t.height_mm, t.font_size_pt) == before and len(canvas._undo_stack) == n


def test_sizes_stated_in_the_html_are_kept(canvas, tmp_path):
    canvas.add_text("base <span style='font-size:32px'>pixels</span> <span style='font-size:18pt'>points</span>",
                    x_mm=20, y_mm=20, font_size_pt=10)
    out = str(tmp_path / "o.pdf")
    canvas.save(out, dpi=300)
    sizes = {t.strip(): s for t, s, _b in _spans(out)[1] if t.strip()}
    assert sizes == {"base": pytest.approx(10, abs=0.1), "pixels": pytest.approx(24, abs=0.1),
                     "points": pytest.approx(18, abs=0.1)}


def test_a_short_selected_text_can_still_be_edited_and_moved(canvas):
    t = canvas.add_text("n = 3", x_mm=50, y_mm=50, font_size_pt=9)
    c = t.center_mm()
    assert canvas._hit_test(QPointF(*canvas._mm_to_px(c.x(), c.y()))) == ("move", t)


def test_nothing_is_bold_unless_asked(canvas):
    for style in ("h1", "h2", "h3", "body", "caption"):
        assert "font-weight:700" not in canvas.add_text(style=style).html
    assert "font-weight:700" in canvas.add_text("<b>x</b>").html


def test_mcp_text_width_size_and_height(mcp, tmp_path):
    p = str(tmp_path / "p.pyfposter")
    ok(M.create_poster(p, page_preset="A0 landscape"))
    t = ok(M.add_poster_text(p, LONG, x_mm=50, y_mm=100, width_mm=300, font_size_pt=28))
    assert (t["width_mm"], t["font_size_pt"], t["style"]) == (300, 28, None) and t["height_mm"] > 40
    fit = ok(M.add_poster_text(p, LONG, x_mm=50, y_mm=300, width_mm=300, height_mm=60))
    # the largest size that fits, whatever the computer's font: half a point more does not
    bigger = ok(M.add_poster_text(p, LONG, x_mm=50, y_mm=300, width_mm=300, font_size_pt=fit["font_size_pt"] + 0.5))
    assert fit["height_mm"] <= 60 < bigger["height_mm"]
    # no width: on one line when it fits, else the page less its margins
    assert ok(M.add_poster_text(p, "Short title", style="h1"))["width_mm"] < 600
    assert ok(M.add_poster_text(p, LONG, style="h1"))["width_mm"] == pytest.approx(1189 - 30)
    low = ok(M.add_poster_text(p, LONG, x_mm=50, y_mm=830, width_mm=300, font_size_pt=28))
    assert low["off_page"][0]["index"] == low["index"] and low["warning"]
    before = open(p, "rb").read()
    for bad, word in ((dict(font_size_pt=20, height_mm=50), "not both"), (dict(font_size_pt=0), "between 1"),
                      (dict(width_mm=-1), "positive"), (dict(width_mm=5, height_mm=0.5), "does not fit")):
        r = M.add_poster_text(p, LONG, **bad)
        assert r.startswith("ERROR") and word in r, r
    assert open(p, "rb").read() == before


# ---- page size

def test_landscape_poster_in_every_export(mcp, tmp_path, photo):
    from PIL import Image
    p = str(tmp_path / "p.pyfposter")
    d = ok(M.create_poster(p, page_preset="a4 Landscape"))
    assert (d["page_width_mm"], d["page_height_mm"]) == (297, 210)
    ok(M.add_poster_image(p, photo, x_mm=217, y_mm=160, width_mm=80, height_mm=50))     # bottom right corner
    ok(M.add_poster_text(p, "Wide", x_mm=20, y_mm=10, font_size_pt=40))
    ok(M.render_poster(p, str(tmp_path / "o.png"), dpi=100))
    im = Image.open(tmp_path / "o.png").convert("RGB")
    assert im.size == (1169, 827) and im.getpixel((1160, 820)) == (200, 30, 30)
    ok(M.render_poster(p, str(tmp_path / "o.pdf")))
    size, spans = _spans(str(tmp_path / "o.pdf"))
    assert size == (297, 210) and spans[0][1] == pytest.approx(40, abs=0.2)
    import fitz
    with fitz.open(tmp_path / "o.pdf") as doc:
        pm = doc[0].get_pixmap(dpi=100)
        assert abs(pm.pixel(1160, 820)[0] - 200) < 6
    ok(M.render_poster(p, str(tmp_path / "o.svg")))
    head = open(tmp_path / "o.svg", encoding="utf-8").read()[:600]
    w, h = (float(re.search(rf'{k}="([\d.]+)mm"', head).group(1)) for k in ("width", "height"))
    assert (w, h) == pytest.approx((297, 210), abs=0.2)
    ok(M.export_poster_print_ready(p, str(tmp_path / "o.tif"), dpi=100))
    assert Image.open(tmp_path / "o.tif").size == (1169, 827)


def test_mcp_page_size_says_what_goes_off_the_page(mcp, tmp_path, photo):
    p = str(tmp_path / "p.pyfposter")
    ok(M.create_poster(p))
    ok(M.add_poster_image(p, photo, x_mm=20, y_mm=240, width_mm=60))       # 240..270 mm down
    ok(M.add_poster_image(p, photo, x_mm=20, y_mm=20, width_mm=60))
    r = ok(M.set_poster_page_size(p, "A4 landscape"))
    assert (r["pages"][0]["width_mm"], r["pages"][0]["height_mm"]) == (297, 210)
    assert r["off_page"] == [{"page": 0, "index": 0, "past_edge_mm": 60.0}] and r["warning"]
    assert [i["y_mm"] for i in ok(M.list_poster_images(p))["images"]] == [240, 20]
    r = ok(M.set_poster_page_size(p, "A4 landscape", bring_inside=True))   # asked for after reading that
    assert "off_page" not in r
    assert [i["y_mm"] for i in ok(M.list_poster_images(p))["images"]] == [180, 20]
    r = ok(M.set_poster_page_size(p, page_width_mm=900, page_height_mm=1200))
    assert r["pages"][0]["width_mm"] == 900
    for kw, word in ((dict(), "page preset"), (dict(page_width_mm=100), "both"), (dict(page_preset="A9"), "unknown"),
                     (dict(page_width_mm=0, page_height_mm=5), "positive"),
                     (dict(page_preset="A4", page_width_mm=5, page_height_mm=5), "not both")):
        res = M.set_poster_page_size(p, **kw)
        assert res.startswith("ERROR") and word in res, res


def test_album_landscape_every_page_and_reopened(mcp, tmp_path):
    p = str(tmp_path / "a.pyfalbum")
    ok(M.create_album(p, page_preset="A5"))
    r = ok(M.set_poster_page_size(p, "A5 landscape"))
    assert [(q["width_mm"], q["height_mm"]) for q in r["pages"]] == [(210, 148), (420, 148), (210, 148)]
    ok(M.add_poster_page(p))
    assert ok(M.list_poster_pages(p))["pages"][2]["width_mm"] == 420
    ok(M.render_poster_album(p, str(tmp_path / "a.pdf")))
    import fitz
    with fitz.open(tmp_path / "a.pdf") as doc:
        assert [tuple(round(v / 72 * 25.4) for v in pg.rect[2:]) for pg in doc] == \
            [(210, 148), (420, 148), (420, 148), (210, 148)]


def test_window_landscape_button(win, photo):
    c = win.canvas
    s = c.add_image(photo, x_mm=20, y_mm=20, width_mm=60)
    win.landscape_button.click()
    assert (c.page_width_mm, c.page_height_mm) == (297, 210) and win.landscape_button.isChecked()
    assert win.page_combo.currentText() == "A4" and not win.asked and (s.x_mm, s.y_mm) == (20, 20)
    win.page_combo.setCurrentText("A3")                                   # stays landscape
    assert (c.page_width_mm, c.page_height_mm) == (420, 297)
    win.undo_action.trigger()
    win.undo_action.trigger()
    assert (c.page_width_mm, c.page_height_mm) == (210, 297) and not win.landscape_button.isChecked()


def test_window_offers_to_move_what_falls_off(win, photo, monkeypatch):
    c = win.canvas
    s = c.add_image(photo, x_mm=20, y_mm=240, width_mm=60)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.No))
    win.landscape_button.click()
    assert s.y_mm == 240                                                  # No: left where it is
    win.landscape_button.click()
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: win.asked.append(a[2]) or QMessageBox.Yes))
    win.landscape_button.click()
    assert "1 item goes past" in win.asked[0] and (s.x_mm, s.y_mm) == pytest.approx((20, 180))
    win.undo_action.trigger()
    assert c.shapes_to_draw[0].y_mm == 240


def test_window_custom_size(win, monkeypatch, tmp_path):
    from pyfigures.poster import page_size_dialog as P

    def give(w, h):
        def use(self):
            self.width_spin.setValue(w)
            self.height_spin.setValue(h)
            return 1
        monkeypatch.setattr(P.PageSizeDialog, "exec", use)
    c = win.canvas
    for size in ((900, 1200), (1500, 500)):                               # the second from a custom page
        give(*size)
        win.page_combo.setCurrentText(win.page_combo.itemText(win.page_combo.count() - 1))
        win.page_combo.textActivated.emit(win.page_combo.currentText())
        assert (c.page_width_mm, c.page_height_mm) == size
        assert win.page_combo.currentText().startswith("Custom")
        assert win.landscape_button.isChecked() == (size[0] > size[1])
    path = str(tmp_path / "c.pyfposter")
    c.save(path)
    from pyfigures.poster.poster_canvas import PosterCanvas
    r = PosterCanvas()
    r.load(path)
    assert (r.page_width_mm, r.page_height_mm) == (1500, 500)
    c.set_document_page_size_mm(210, 297)
    monkeypatch.setattr(P.PageSizeDialog, "exec", lambda self: 0)         # Cancel
    win.page_combo.setCurrentText(win.page_combo.itemText(win.page_combo.count() - 1))
    win.page_combo.textActivated.emit(win.page_combo.currentText())
    assert win.page_combo.currentText() == "A4" and c.page_width_mm == 210


def test_recipe_landscape_and_wrapped_text(mcp, tmp_path):
    from pyfigures.poster.poster_recipe import PosterRecipeError, build_poster_from_recipe
    r = tmp_path / "r.yaml"
    r.write_text(f"""
output: p.pyfposter
page: A3 landscape
text:
  - {{html: "{LONG}", x_mm: 20, y_mm: 60, width_mm: 120, font_size_pt: 14}}
  - {{html: "{LONG}", x_mm: 200, y_mm: 280, width_mm: 120, font_size_pt: 14}}
""", encoding="utf-8")
    res = ok(M.build_poster_from_recipe(str(r)))
    assert len(res["warnings"]) == 1 and 'the text "Cells were' in res["warnings"][0]
    d = ok(M.list_poster_images(str(tmp_path / "p.pyfposter")))
    assert (d["page_width_mm"], d["page_height_mm"]) == (420, 297)
    assert d["images"][0]["width_mm"] == 120 and d["images"][0]["font_size_pt"] == 14
    r.write_text("output: q.pyfposter\ntext: [{html: x, font_size_pt: 0}]\n", encoding="utf-8")
    with pytest.raises(PosterRecipeError, match="font_size_pt"):
        build_poster_from_recipe(str(r))
