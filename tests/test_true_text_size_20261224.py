"""Text prints at the size it states, in the font it states, and stays text for Illustrator,
PowerPoint...; a journal's text rules are applied and checked; nothing is bold unless asked
(user, 2026-12-24). A 9 pt label printed at 12 pt, the PDF named its font "Arial-0-400"
(no such font), and plots were exported as outlines.

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os
import re
import struct
import zlib

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

FONT = "Arial"


def _has_font():
    from qtpy.QtGui import QFontDatabase
    return FONT in QFontDatabase.families()


@pytest.mark.parametrize("pt", [5, 7, 9, 12, 24])
def test_a_label_is_laid_out_at_72_units_per_inch(qapp, pt):
    from batoolset.drawings.shapes.txt2d import TAText2D
    label = TAText2D(f'<span style="font-family:{FONT};font-size:{pt}pt">Hxg</span>')
    fmt = label._layout_doc().begin().begin().fragment().charFormat()
    from qtpy.QtGui import QImage
    dpi = QImage(1, 1, QImage.Format.Format_ARGB32).logicalDpiY()
    assert fmt.fontPointSize() * dpi / 72 == pytest.approx(pt)      # units on the page = points
    assert f"font-size:{pt}pt" in label.doc.toHtml()                # what is saved and edited
    assert label.height() < 1.6 * pt


def test_a_text_without_a_size_and_a_formula_are_true_size_too(qapp):
    from batoolset.drawings.shapes.txt2d import TAText2D
    from qtpy.QtGui import QImage
    k = 72 / QImage(1, 1, QImage.Format.Format_ARGB32).logicalDpiY()
    plain = TAText2D("Hxg")
    assert plain._layout_doc().defaultFont().pointSizeF() == pytest.approx(plain.doc.defaultFont().pointSizeF() * k)
    small, big = (TAText2D(f'<span style="font-size:{s}pt">$x^2$</span>').height() for s in (8, 16))
    assert big == pytest.approx(2 * small, rel=0.2)


def _figure(tmp_path, pt=9, letters=True):
    from batoolset.img import Img
    from pyfigures import mcp_server as M
    tif, csv, pyf = (str(tmp_path / n) for n in ("a.tif", "t.csv", "f.pyf"))
    Img(np.full((200, 300), 90, np.uint8), dimensions="hw").save(tif)
    rng = np.random.default_rng(0)
    with open(csv, "w") as f:
        f.write("grp,len\n" + "".join(f"{g},{v:.3f}\n" for g, m in (("ctl", 5), ("mut", 9)) for v in rng.normal(m, 1, 9)))
    M.create_figure(pyf, mode="groups", num_groups=1)
    M.add_image(pyf, [0], tif)
    M.add_data_plot(pyf, [0], csv)
    M.add_annotation(pyf, [0], 0, "Label Hxg", placement="top right")
    M.set_scale_bar(pyf, [0], 0, bar_width_in_units=50, label="50 um", px_to_unit=1.0)
    assert "ERROR" not in M.restyle_texts(pyf, target="all", font_family=FONT, font_size=pt)
    M.resize_figure(pyf, width_mm=183)
    return M, pyf


def _pdf_texts(pdf):
    fitz = pytest.importorskip("fitz")
    page = fitz.open(pdf)[0]
    return page, [s for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]]


def test_exports_hold_live_text_in_the_stated_font_and_size(qapp, tmp_path):
    if not _has_font():
        pytest.skip("Arial is not installed")
    M, pyf = _figure(tmp_path)
    pdf, svg, pptx = (str(tmp_path / f"o.{e}") for e in ("pdf", "svg", "pptx"))
    for out in (pdf, svg):
        assert "ERROR" not in str(M.export_figure(pyf, out))[:40]
    _, spans = _pdf_texts(pdf)
    texts = {s["text"].strip(): s for s in spans}
    assert {"Label Hxg", "50 um", "ctl", "mut", "len"} <= set(texts)          # the plot's too
    for s in spans:
        assert s["font"] == "ArialMT", s["text"]                             # never bold by default (the stars)
        assert s["size"] == pytest.approx(9, abs=0.1), s["text"]
    text = open(svg, encoding="utf-8").read()
    assert re.search(r'font-size="9"', text) and re.search(r"<text[^>]*>\s*(<tspan[^>]*>)?ctl", text)
    pytest.importorskip("pptx")
    from pptx import Presentation
    assert "ERROR" not in M.export_pptx(pyf, pptx)[:40]
    runs = []

    def walk(shapes):
        for s in shapes:
            if s.shape_type == 6:
                walk(s.shapes)
            elif s.has_text_frame:
                runs.extend(r for p in s.text_frame.paragraphs for r in p.runs)
    walk(Presentation(pptx).slides[0].shapes)
    assert len(runs) >= 8
    assert {(r.font.name, r.font.size.pt, bool(r.font.bold)) for r in runs} == {(FONT, 9.0, False)}


# ── the font names in the PDF ─────────────────────────────────────────────────

def _font(name="ArialMT"):
    raw = name.encode("utf-16-be")
    table = struct.pack(">HHH", 0, 1, 18) + struct.pack(">6H", 3, 1, 0x409, 6, len(raw), 0) + raw
    return struct.pack(">LHHHH", 0x10000, 1, 0, 0, 0) + struct.pack(">4sLLL", b"name", 0, 28, len(table)) + table


def _pdf(font):
    stream = zlib.compress(font)
    bodies = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
              b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 90 90] /Resources << /Font << /F9 4 0 R >> >> >>",
              b"<< /Type /Font\n/Subtype /Type0\n/BaseFont /Arial-0-400\n/Encoding /Identity-H\n/DescendantFonts [5 0 R] >>",
              b"<< /Type /Font\n/Subtype /CIDFontType2\n/BaseFont /Arial-0-400\n/FontDescriptor 6 0 R >>",
              b"<< /Type /FontDescriptor\n/FontName /QQAAAA+Arial-0-400\n/FontFile2 7 0 R >>",
              b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(stream) + stream + b"\nendstream"]
    out, at = b"%PDF-1.4\n", []
    for i, b in enumerate(bodies, 1):
        at.append(len(out))
        out += b"%d 0 obj\n" % i + b + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 8\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % a for a in at)
    return out + b"trailer\n<<\n/Size 8\n/Root 1 0 R\n>>\nstartxref\n%d\n%%%%EOF\n" % start


def test_the_pdf_names_the_font_it_embeds():
    from pyfigures.gui.pdf_fonts import named, postscript_name
    assert postscript_name(_font()) == "ArialMT"
    data = _pdf(_font())
    new = named(data)
    assert new.startswith(data)                       # only appended: the drawing is untouched
    fitz = pytest.importorskip("fitz")
    doc = fitz.open(stream=new, filetype="pdf")
    assert not doc.is_repaired
    objects = "".join(doc.xref_object(i) for i in (4, 5, 6))
    assert "Arial-0-400" not in objects and objects.count("ArialMT") == 3 and "QQAAAA+ArialMT" in objects


@pytest.mark.parametrize("font", [b"", b"garbage" * 9, _font("bad name (x)")])
def test_a_font_without_a_usable_name_is_left_alone(font):
    from pyfigures.gui.pdf_fonts import named
    data = _pdf(font)
    assert named(data) == data


def test_a_file_that_is_not_understood_is_left_as_it_was(tmp_path):
    from pyfigures.gui.pdf_fonts import name_fonts
    p = tmp_path / "x.pdf"
    p.write_bytes(b"not a pdf")
    name_fonts(str(p))
    assert p.read_bytes() == b"not a pdf"


def test_the_letters_of_a_label_are_one_string_in_the_same_place(qapp, tmp_path):
    """Illustrator opened "GFP" as three loose letters: Qt places each on its own."""
    fitz = pytest.importorskip("fitz")
    from qtpy.QtCore import QPointF
    from qtpy.QtGui import QFont, QPainter, QPdfWriter
    from pyfigures.gui.pdf_fonts import named
    path = str(tmp_path / "q.pdf")
    writer = QPdfWriter(path)
    writer.setResolution(72)
    painter = QPainter(writer)
    painter.setFont(QFont(FONT, 9))
    for k, s in enumerate(("AVATAR To. 100 um", "i", "treatment")):
        painter.drawText(QPointF(40, 40 + 30 * k), s)
    painter.rotate(30)
    painter.drawText(QPointF(90, 90), "len")
    painter.end()
    del painter, writer
    data = open(path, "rb").read()
    new = named(data)

    def letters(b):
        d = fitz.open(stream=b, filetype="pdf")
        assert not d.is_repaired
        return [(c["c"], *c["origin"]) for bl in d[0].get_text("rawdict")["blocks"] for ln in bl["lines"]
                for s in ln["spans"] for c in s["chars"]], d[0].read_contents()
    (was, _), (now, content) = letters(data), letters(new)
    assert [c[0] for c in was] == [c[0] for c in now] and len(now) > 25
    assert np.abs(np.array([c[1:] for c in was]) - np.array([c[1:] for c in now])).max() < 0.02
    assert content.count(b"TJ") == 3 and len(re.findall(rb"> Tj", content)) == 1      # "i" is one letter


@pytest.mark.parametrize("content,widths", [
    (b"/F9 9 Tf 1 0 0 -1 0 0 Tm\n0 -8 Td <0001> Tj\n5 0 Td <0002> Tj\nET", {}),
    (b"/F9 9 Tf 1 0 0 -1 0 0 Tm\n0 -8 Td <0001> Tj\n5 0 Td <0002> Tj\nET", {b"F9": {1: 500.0}}),
    (b"1 0 0 1 2 2 cm 5 5 re f", {b"F9": {1: 500.0}})])
def test_text_whose_widths_are_unknown_is_not_touched(content, widths):
    from pyfigures.gui.pdf_fonts import joined
    assert joined(content, widths) == content


def test_words_far_apart_or_on_another_line_stay_separate():
    from pyfigures.gui.pdf_fonts import joined
    w = {b"F9": {1: 500.0, 2: 500.0}}
    out = joined(b"/F9 10 Tf 1 0 0 -1 0 0 Tm\n0 -8 Td <0001> Tj\n5 0 Td <0002> Tj\n90 0 Td <0001> Tj\n0 -12 Td <0002> Tj\nET", w)
    assert out.count(b"TJ") == 3 and b"0 -8 Td [<00010002>] TJ" in out and b"95 0 Td [<0001>] TJ" in out
    assert b"0 -12 Td [<0002>] TJ" in out


# ── plots whose font is not installed keep their outlines ─────────────────────

def test_a_plot_in_a_missing_font_is_reported(qapp):
    from batoolset.drawings.svg_text_renderer import make_text_renderer
    svg = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 90 90">'
           b'<text x="5" y="50" style="font-size: 9px; font-family: \'No Such Font\'">a</text></svg>')
    assert make_text_renderer(svg).missing_fonts() == ["No Such Font"]


# ── journals ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("journal,size,letter", [("nature", 7, (8.0, True, "a")), ("science", 9, (10.0, True, "A")),
                                                 ("cell", 8, (None, False, "A"))])
def test_a_figure_is_put_to_the_journal_s_text_rules(qapp, tmp_path, journal, size, letter):
    M, pyf = _figure(tmp_path, pt=14)
    before = M.check_journal_compliance(pyf, journal=journal)
    assert "[FAIL] largest text" in before
    out = M.apply_journal_guidelines(pyf, journal=journal, column="single", add_panel_labels=True)
    assert "[ok] largest text" in out and "[ok] panel letters" in out and "[ok] journal font" in out, out
    from pyfigures.mcp_tools.core import _load
    from pyfigures.mcp_tools.qc import _figure_texts, _is_letter_text
    texts = _figure_texts(_load(pyf)[1])
    assert {t["size"] for t in texts if not _is_letter_text(t)} == {float(size)}
    got = [t for t in texts if _is_letter_text(t)]
    assert got and all(t["text"] == letter[2] and t["bold"] is letter[1] for t in got)
    if letter[0]:
        assert {t["size"] for t in got} == {letter[0]}


def test_a_small_text_is_raised_and_a_minimum_the_caller_gives_is_kept(qapp, tmp_path):
    M, pyf = _figure(tmp_path, pt=4)
    assert "4pt vs min 5pt" in M.check_journal_compliance(pyf, journal="nature")
    M.apply_journal_guidelines(pyf, journal="nature", min_font_pt=6)
    assert "smallest font 6pt vs min 6pt" in M.check_journal_compliance(pyf, journal="nature", min_font_pt=6)


def test_letters_already_there_take_the_journal_s_style(qapp, tmp_path):
    import json
    from pyfigures.mcp_tools.core import _encode_str, _load, _save, _set_child_text
    from pyfigures.mcp_tools.qc import _figure_texts
    M, pyf = _figure(tmp_path)
    tree, root = _load(pyf)
    label = next(root.iter("TAText2D"))
    _set_child_text(label, "text", _encode_str("C&amp;"))
    _set_child_text(label, "is_letter", "True")
    panel = next(i for i in root.iter("Image2D") if label in list(i.iter("TAText2D")))
    _set_child_text(panel, "live_letter_policy", _encode_str(json.dumps({"bold": False, "font_size": 12, "text": "C"})))
    _save(tree, pyf)
    from pyfigures.mcp_tools.core import _journal_text_rules
    from pyfigures.mcp_tools.qc import _fit_text_to_journal
    assert "ERROR" not in _fit_text_to_journal(pyf, _journal_text_rules("nature"), FONT)
    root = _load(pyf)[1]
    letter = next(t for t in _figure_texts(root) if t["role"] == "panel letters")
    assert letter["bold"] is True and letter["size"] == 8
    assert '"text": "c"' in next(root.iter("live_letter_policy")).text


def test_every_builtin_journal_with_text_rules_is_known():
    from pyfigures.mcp_tools.core import _JOURNAL_PRESETS, _JOURNAL_TEXT, _journal_text_rules
    assert set(_JOURNAL_TEXT) == set(_JOURNAL_PRESETS)
    assert all(r["url"].startswith("https://") for r in _JOURNAL_TEXT.values())
    assert _journal_text_rules("Current Biology")["text"] == (6, 8)
    assert _journal_text_rules(None) == _journal_text_rules("custom:x") == {}


def test_a_table_header_is_not_bold():
    from pathlib import Path
    from pyfigures import table_panel
    assert "fontweight='bold'" not in Path(table_panel.__file__).read_text(encoding="utf-8")
