"""Scan of 2026-12-24, area B: canvas, image and text editors, editable and LaTeX exports,
integrity check. Run with PYTEST_QT_API=pyqt6."""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")


def _png(folder, name, w=60, h=40, seed=0):
    path = str(folder / name)
    Image.fromarray((np.random.default_rng(seed).random((h, w, 3)) * 255).astype("uint8")).save(path)
    return path


def _canvas(*rows):
    from batoolset.drawings.shapes.group import Group
    from pyfigures.gui.ezfig import MyWidget
    panel = MyWidget()
    panel.shapes_to_draw = [Group(*r, orientation="X") for r in rows]
    for g in panel.shapes_to_draw:
        g.set_to_size(300)
    return panel


def _images(folder, n):
    from batoolset.drawings.shapes.image2d import Image2D
    return [Image2D(_png(folder, f"p{i}.png", seed=i)) for i in range(n)]


# ---- canvas

def test_to_row_with_several_rows_selected_moves_every_panel_once(qapp, tmp_path):
    """C and D stayed in their old row and were in the new one too."""
    a, b, c, d, e, f = _images(tmp_path, 6)
    panel = _canvas([a, b], [c, d], [e, f])
    panel._add_as_new_group([a, b, c, d], orientation="X", remove_from_parents=True)
    rows = [[id(x) for x in g.content] for g in panel.shapes_to_draw]
    assert rows == [[id(x) for x in (a, b, c, d)], [id(x) for x in (e, f)]]


def test_a_cropped_figure_is_recorded_for_the_poster_pdf(qapp, tmp_path):
    """UnboundLocalError, and the wait cursor stayed: the poster fell back to a bitmap."""
    panel = _canvas(_images(tmp_path, 2))
    out = tmp_path / "f.qpic"
    panel.save(str(out), crop=(0.1, 0.1, 0.1, 0.1))
    assert out.stat().st_size > 0
    assert qapp.overrideCursor() is None


# ---- PDF + LaTeX

def _label(html, orientation="X", where="top-left"):
    from batoolset.drawings.shapes.Position import Position
    from batoolset.drawings.shapes.txt2d import TAText2D
    return TAText2D(html, placement=Position(where), text_orientation=orientation)


@pytest.mark.parametrize("html, latex", [
    ("line1<br>line2", r"\shortstack[l]{line1 \\ line2}"),
    ("<b>line1<br>line2</b>", r"\shortstack[l]{\textbf{line1} \\ \textbf{line2}}"),
    ("costs $5 and $6", r"costs \$5 and \$6"),
    (r"dose $\alpha_1$ & 5%", r"dose $\alpha_1$ \& 5\%"),
])
def test_label_text_in_latex(qapp, html, latex):
    """A line break printed as '\\textbackslash{}\\textbackslash{}'."""
    from pyfigures.gui.ezfig import MyWidget
    assert MyWidget._annotation_to_latex(_label(html)) == latex


@pytest.mark.parametrize("orientation, angle", [("Y", -90), ("-Y", 90), ("X", None)])
def test_vertical_labels_stay_vertical_in_latex(qapp, tmp_path, orientation, angle):
    a, = _images(tmp_path, 1)
    label = _label("A long side label", orientation, "center-left")
    a.annotations = [label]
    panel = _canvas([a])
    _, tex = panel.save_latex(str(tmp_path / "f.pdf"))
    line = next(ln for ln in open(tex, encoding="utf-8") if "A long side label" in ln)
    if angle is None:
        assert "rotatebox" not in line
        return
    assert r"\rotatebox{%d}{A long side label}" % angle in line
    # centred where the canvas draws it
    x, y = (float(v) for v in re.search(r"\\put\(([-\d.]+),([-\d.]+)\)", line).groups())
    bounds = panel.updateBounds()
    box = label.getRect(all=True)
    assert x * bounds.width() == pytest.approx(box.center().x() - bounds.x(), abs=0.1)
    assert bounds.height() - y * bounds.width() == pytest.approx(box.center().y() - bounds.y(), abs=0.1)


# ---- image editor

STYLES = [
    {"publication_style": True, "publication_font_size": 7, "publication_font_size_from_labels": True,
     "publication_line_width": 1.0, "publication_font": "figure", "publication_svg_stroke_width": None},
    {"publication_style": False, "publication_font_size": 6.25, "publication_font_size_from_labels": False,
     "publication_line_width": 0.3, "publication_font": None, "publication_svg_stroke_width": 0.25},
    {"publication_font": "Times New Roman", "publication_text_parts": '{"title": {"pt": 9.0}}'},
]


def _editor(background):
    from pyfigures.gui.annotation_editor import MainWindow, VectorialDrawPane2
    return MainWindow(qt_viewer=VectorialDrawPane2(background=background))


@pytest.mark.parametrize("style", STYLES)
def test_opening_the_image_editor_keeps_the_export_style(qapp, tmp_path, style):
    """7 pt became 12 pt, the label font Arial... on Ok, with nothing changed."""
    bg, = _images(tmp_path, 1)
    for k, v in style.items():
        setattr(bg, k, v)
    ed = _editor(bg)
    assert {k: getattr(ed.qt_viewer.background, k) for k in style} == style
    ed.publication_line_width_spinbox.setValue(2)              # and a real change is still taken
    assert ed.qt_viewer.background.publication_line_width == 2
    assert getattr(ed.qt_viewer.background, "publication_font") == style["publication_font"]


def test_opening_the_image_editor_keeps_the_size_of_labels(qapp, tmp_path):
    bg, = _images(tmp_path, 1)
    label = _label("GFP")
    size, width = label.doc.defaultFont().pointSizeF(), label.boundingRect().width()
    bg.annotations = [label]
    _editor(bg)
    assert (label.doc.defaultFont().pointSizeF(), label.boundingRect().width()) == (size, width)


def test_cancel_in_edit_text_puts_everything_back(qapp, tmp_path, monkeypatch):
    from pyfigures.gui import annotation_editor as ae
    bg, = _images(tmp_path, 1)
    label = _label("GFP")
    label.fill_color = 0x112233
    pane = ae.VectorialDrawPane2(background=bg)
    pane.selected_shape = [label]

    class Dialog:
        def __init__(self, *a, main_widget=None, **k):
            self.editor = main_widget

        def exec_(self):
            self.editor.text_orientation_combo.setCurrentText("-Y")
            self.editor.vertical_combo.setCurrentText("bottom")
            self.editor.associated_text.fill_color = 0xFFFFFF
            self.editor.fontSizeSpinner.setValue(30)
            assert label.text_orientation == "-Y"
            return False
    monkeypatch.setattr(ae, "CustomDialog", Dialog)
    before = (label.placement.position_to_string(), label.doc.toPlainText(), label.boundingRect().width())
    pane.mouseDoubleClickEvent(None)
    assert (label.placement.position_to_string(), label.doc.toPlainText(), label.boundingRect().width()) == before
    assert (label.text_orientation, label.fill_color) == ("X", 0x112233)


# ---- text editor

def _sizes(label):
    out, it = [], label.doc.begin().begin()
    while not it.atEnd():
        out.append(it.fragment().charFormat().fontPointSize())
        it += 1
    return out


def test_the_size_box_starts_at_the_size_of_the_label(qapp):
    """It always started at 12: one step up took a 7 pt label to 13."""
    from pyfigures.gui.simple_text_editor import TextEditor
    label = _label('<span style="font-size:7.5pt">GFP</span>')
    ed = TextEditor(label, select_all=True)
    assert ed.fontSizeSpinner.value() == 7.5
    assert _sizes(label) == [7.5]
    ed.fontSizeSpinner.stepBy(1)
    assert _sizes(label) == [8.5]


def test_a_size_can_be_typed(qapp):
    from qtpy.QtTest import QTest
    from pyfigures.gui.simple_text_editor import TextEditor
    label = _label('<span style="font-size:7pt">small</span><span style="font-size:20pt">big</span>')
    ed = TextEditor(label, select_all=True)
    ed.fontSizeSpinner.selectAll()
    QTest.keyClicks(ed.fontSizeSpinner, ed.fontSizeSpinner.locale().toString(12.5, "f", 1))    # 12,5 in French
    assert set(_sizes(label)) == {12.5}


def test_the_size_box_follows_the_cursor(qapp):
    from qtpy.QtGui import QTextCursor
    from pyfigures.gui.simple_text_editor import TextEditor
    label = _label('<span style="font-size:7pt">small</span><span style="font-size:20pt">big</span>')
    ed = TextEditor(label, select_all=True)
    ed.textEdit.moveCursor(QTextCursor.MoveOperation.End)
    assert ed.fontSizeSpinner.value() == 20
    assert _sizes(label) == [7, 20]


def test_the_font_dialog_keeps_half_points(qapp, monkeypatch):
    from qtpy.QtGui import QFont
    from pyfigures.gui import simple_text_editor as ste
    font = QFont("Arial")
    font.setPointSizeF(7.5)
    monkeypatch.setattr(ste.QFontDialog, "getFont", staticmethod(lambda *a, **k: (font, True)))
    label = _label('<span style="font-size:12pt">GFP</span>')
    ste.TextEditor(label, select_all=True).setFont()
    assert _sizes(label) == [7.5]


def test_a_new_label_still_starts_in_the_default_font(qapp):
    from pyfigures.gui.simple_text_editor import TextEditor
    label = _label("Your text here")
    TextEditor(label, select_all=True)
    assert label.doc.defaultFont().pointSizeF() == 12


# ---- PowerPoint and the other editable exports

def test_opacity_reaches_the_editable_exports(qapp, tmp_path):
    from batoolset.drawings.shapes.Position import Position
    from pyfigures.gui import editable_export as ee
    a, inset = _images(tmp_path, 2)
    inset.placement = Position("top-right")
    inset.set_opacity(0.4)
    label = _label("Faded", where="bottom-left")
    label.set_opacity(0.3)
    a.annotations = [inset, label]
    scene = ee.capture_scene(_canvas([a]))
    assert next(it for it in scene["items"] if it.get("text") == "Faded")["opacity"] == pytest.approx(0.3, abs=0.01)
    out = str(tmp_path / "f.pptx")
    ee.write_pptx(scene, out)
    slide = zipfile.ZipFile(out).read("ppt/slides/slide1.xml").decode()
    assert re.findall(r'<a:alphaModFix amt="(\d+)"', slide) == ["40000"]
    alpha = [int(v) for v in re.findall(r'<a:alpha val="(\d+)"', slide)]
    assert len(alpha) == 1 and alpha[0] == pytest.approx(30000, abs=1000)
    jsx, _ = ee.write_jsx(scene, str(tmp_path / "f.jsx"))
    assert re.search(r'txt\([^\n]*"Faded"[^\n]*, 0\.3\d*\);', open(jsx, encoding="utf-8-sig").read())
    assert '"opacity": 0.3' in __import__("json").dumps(ee.vectorcraft_document(scene))


# ---- integrity check

def _analyze(folder, images):
    from pyfigures.gui import integrity_ops
    root = ET.Element("list")
    for i, im in enumerate(images):
        path = str(folder / f"i{i}.png")
        Image.fromarray(im).save(path)
        ET.SubElement(ET.SubElement(root, "Image2D"), "filename").text = path
    pyf = str(folder / "f.pyf")
    ET.ElementTree(root).write(pyf, encoding="unicode")
    return integrity_ops.analyze(pyf)


def _blank_field(seed, shift):
    y, x = np.mgrid[:400, :400]
    light = 20 + 30 * np.exp(-((x - 200 - shift) ** 2 + (y - 200) ** 2) / 4e4)
    return np.clip(light + np.random.default_rng(seed).normal(0, 3, x.shape), 0, 255).astype("uint8")


def _cells(seed, n, noise=2.0):
    from scipy.ndimage import gaussian_filter
    rng = np.random.default_rng(seed)
    g = np.zeros((400, 400))
    g[rng.integers(20, 380, n), rng.integers(20, 380, n)] = 1
    g = gaussian_filter(g, 6)
    return np.clip(g / g.max() * 150 + 20 + rng.normal(0, noise, g.shape), 0, 255).astype("uint8")


def test_different_negative_controls_are_not_duplicates(qapp, tmp_path):
    images = [_blank_field(0, 0), _blank_field(1, 5), _blank_field(2, 12)]
    images += [np.zeros((300, 300), "uint8"), np.full((200, 300), 255, "uint8")]
    images += [_cells(s, 3, noise=0) for s in range(8)]
    rep = _analyze(tmp_path, images)
    assert rep["cross_panel_duplicates"] == []
    assert rep["blank_panels"] == [3, 4]
    assert "too little structure" in rep["summary"]


@pytest.mark.parametrize("n", [3, 40])
def test_a_reprocessed_copy_is_still_reported(qapp, tmp_path, n):
    """Brighter, more contrast, gamma, mirrored, other size, noise and JPEG: still the same picture."""
    import io
    src = _cells(5, n).astype(float)
    rng = np.random.default_rng(9)
    jpeg = io.BytesIO()
    Image.fromarray(src.astype("uint8")).save(jpeg, "JPEG", quality=40)
    copies = [np.clip(src * 0.5 + 60, 0, 255), np.clip(src * 1.4 - 10, 0, 255), 255 * (src / 255) ** 0.6,
              np.fliplr(src) * 0.8, np.asarray(Image.fromarray(src.astype("uint8")).resize((230, 230))),
              255 - src]
    if n > 3:       # (the hash itself never saw a noisier copy of a nearly empty image)
        copies += [np.clip(src + rng.normal(0, 4, src.shape), 0, 255), np.asarray(Image.open(jpeg))]
    rep = _analyze(tmp_path, [src.astype("uint8")] + [np.asarray(c).astype("uint8") for c in copies])
    found = {x["b"] for x in rep["cross_panel_duplicates"] + rep["exact_file_duplicates"] if x["a"] == 0}
    assert found == set(range(1, len(copies) + 1))
