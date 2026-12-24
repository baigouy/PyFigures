"""Code scan 2026-12-24, area D: export / overlay / quality-check / workflow / stack tools.
Each test holds the case that gave a wrong result before its fix.

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import json
import os
import shutil

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

import tifffile                                               # noqa: E402
from PIL import Image                                         # noqa: E402

from pyfigures import mcp_server as M                         # noqa: E402
from pyfigures.mcp_tools import qc                            # noqa: E402
from pyfigures.mcp_tools.core import _child_text, _file_pixel_size, _find_scale_bar, _load, _pixel_size  # noqa: E402


@pytest.fixture(autouse=True)
def _own_styles(tmp_path, monkeypatch):
    monkeypatch.setenv("PYFIGURES_JOURNAL_STYLES", str(tmp_path / "styles"))


def _tif(path, shape=(200, 300), value=90, **kw):
    data = np.full(shape, value, np.uint8) if value is not None else \
        np.random.default_rng(0).integers(0, 255, shape, np.uint8)
    tifffile.imwrite(str(path), data, **kw)
    return str(path)


def _fig(tmp_path, *files, name="f"):
    pyf = str(tmp_path / f"{name}.pyf")
    M.create_figure(pyf, mode="groups", num_groups=1)
    for f in files:
        assert not M.add_image(pyf, [0], f).startswith("ERROR")
    return pyf


def _imgs(pyf):
    return [i for i in _load(pyf)[1].iter("Image2D")]


def _nm_tif(path):
    """300 px at 65 nm/px: 19.5 µm wide."""
    return _tif(path, value=None, imagej=True, resolution=(1 / 65., 1 / 65.), metadata={"unit": "nm"})


# ── source-data bundle ────────────────────────────────────────────────────────
def test_the_bundle_never_deletes_a_source_image(tmp_path):
    src = tmp_path / "figure.png"
    Image.fromarray(np.full((50, 60, 3), 90, np.uint8)).save(src)
    before = src.read_bytes()
    pyf = _fig(tmp_path, str(src))
    out = M.export_source_data(pyf, str(tmp_path))
    assert out.startswith("ERROR") and "out_dir" in out
    assert src.read_bytes() == before and not (tmp_path / "sources").exists()


def test_a_figure_file_that_is_no_bundle_s_is_kept(tmp_path):
    pyf = _fig(tmp_path, _tif(tmp_path / "a.tif"))
    out = tmp_path / "bundle"
    out.mkdir()
    (out / "figure.png").write_bytes(b"something else")
    res = M.export_source_data(pyf, str(out))
    assert res.startswith("ERROR") and "bundle_2" in res
    assert [p.name for p in out.iterdir()] == ["figure.png"]
    assert (out / "figure.png").read_bytes() == b"something else"


def test_a_bundle_can_be_made_again_in_its_folder(tmp_path):
    pyf = _fig(tmp_path, _tif(tmp_path / "a.tif"))
    out = tmp_path / "bundle"
    for _ in range(2):
        assert json.loads(M.export_source_data(pyf, str(out)))["figure"]
    assert [p.name for p in out.glob("figure*")] == ["figure.png"]


def test_two_scripts_of_one_lettered_row_are_both_saved(tmp_path, monkeypatch):
    from pyfigures.mcp_tools import export
    monkeypatch.setattr(export, "export_figure", lambda *a, **k: "ERROR: not needed here")
    pyf = _fig(tmp_path, _tif(tmp_path / "a.tif"))
    for v in (100, 200):
        M.add_lut_calibration_bar(pyf, [0], lut="GREEN", vmax=v)
    M.set_panel_letter_layout(pyf, "row")
    M.export_source_data(pyf, str(tmp_path / "b"))
    scripts = [p.read_text(encoding="utf-8") for p in (tmp_path / "b" / "sources").glob("*script*.py")]
    assert len(scripts) == 2 and scripts[0] != scripts[1]


def test_the_files_of_a_multi_file_panel_are_listed_one_by_one():
    from pyfigures.mcp_tools.export import _panel_source_files
    assert _panel_source_files("['C:/x/a.tif', 'C:/x/b.tif']", None) == ["C:/x/a.tif", "C:/x/b.tif"]
    assert _panel_source_files("C:/x/a.tif", None) == ["C:/x/a.tif"]


# ── figure comparison ─────────────────────────────────────────────────────────
def test_a_display_range_change_and_an_arrow_are_differences(tmp_path):
    old = _fig(tmp_path, _tif(tmp_path / "a.tif"), name="old")
    rng = '{"range":"custom","min_value":0,"max_value":%d}'
    M.set_image_property(old, [0], 0, "normalization", rng % 255)
    new = str(tmp_path / "new.pyf")
    shutil.copy(old, new)
    assert json.loads(M.diff_figures(old, new))["n_changes"] == 0
    M.set_image_property(new, [0], 0, "normalization", rng % 100)
    M.add_arrow(new, [0], 0, tip_x=100, tip_y=100)
    changes = {c["type"]: c["detail"] for c in json.loads(M.diff_figures(old, new))["changes"]}
    assert "255" in changes["adjustment_changed"] and "100" in changes["adjustment_changed"]
    assert "added" in changes["drawing_changed"]


# ── resolution and scale follow the part shown ────────────────────────────────
def test_resolution_and_scale_take_the_crop_into_account(tmp_path):
    t = _tif(tmp_path / "big.tif", (1000, 1000))
    one = _fig(tmp_path, t, name="one")
    for s in ("left", "right", "top", "bottom"):
        M.set_image_property(one, [0], 0, "crop_" + s, "400")
    M.recompute_layout(one)
    assert qc._panel_resolutions(one, 89)[0]["dpi"] == round(200 / (89 / 25.4))       # 57, not 285
    assert "200x200 px shown" in M.check_resolution(one, width_mm=89)

    two = _fig(tmp_path, t, t, name="two")
    for i in (0, 1):
        M.set_image_property(two, [0], i, "px_to_unit_conversion_factor", "0.1")
    for s in ("left", "right", "top", "bottom"):
        M.set_image_property(two, [0], 1, "crop_" + s, "400")
    M.recompute_layout(two)
    res = json.loads(M.check_scale_consistency(two))
    a, b = (p["displayed_scale"] for p in res["panels"])
    assert a / b == pytest.approx(5, rel=0.02) and res["inconsistent_count"]


def test_a_turned_panel_is_measured_on_its_turned_width(tmp_path):
    pyf = _fig(tmp_path, _tif(tmp_path / "wide.tif", (200, 800)))
    M.set_image_property(pyf, [0], 0, "theta", "90")
    M.recompute_layout(pyf)
    panel = qc._panel_resolutions(pyf, 50)[0]
    assert (panel["shown_w"], panel["shown_h"]) == (200, 800)
    # the automatic bar is a part of the 200 px shown, not of the 800 px
    M.set_scale_bar_all(pyf)
    assert 20 <= _child_text(_find_scale_bar(_imgs(pyf)[0]), "bar_width_in_units") <= 50


# ── pixel sizes ───────────────────────────────────────────────────────────────
def test_a_pixel_size_in_nm_is_read_as_nm(tmp_path):
    t = _nm_tif(tmp_path / "n.tif")
    assert _file_pixel_size(t) == pytest.approx(0.065, rel=1e-3)
    pyf = _fig(tmp_path, t)
    out = M.set_scale_bar_all(pyf)
    assert "3 µm" in out and "mm" not in out
    other = _fig(tmp_path, t, name="auto")
    M.auto_configure_images(other, scale_bar_width=5)
    img = _imgs(other)[0]
    bar = _find_scale_bar(img)
    assert _child_text(img, "px_to_unit_conversion_factor") == pytest.approx(0.065, rel=1e-3)
    assert _child_text(bar, "bar_width_in_units") == 5 and "5 µm" in bar.findtext("legend")


def test_a_unit_that_is_no_length_is_no_calibration(tmp_path):
    t = _tif(tmp_path / "p.tif", imagej=True, resolution=(1.0, 1.0), metadata={"unit": "pixel"})
    assert _file_pixel_size(t) is None


def test_a_draft_in_nm_is_stored_in_um(tmp_path):
    folder = tmp_path / "d"
    folder.mkdir()
    _tif(folder / "a.tif")
    out = json.loads(M.draft_figure(str(folder), str(tmp_path / "d.pyf"), px_to_unit=65,
                                    scale_bar_units=500, scale_bar_unit="nm"))["output"]
    img = _imgs(out)[0]
    assert _child_text(img, "px_to_unit_conversion_factor") == pytest.approx(0.065)
    assert _child_text(_find_scale_bar(img), "bar_width_in_units") == pytest.approx(0.5)


def test_a_kymograph_has_the_pixel_size_of_its_source_panel(tmp_path):
    t = _tif(tmp_path / "t.tif", (6, 80, 100), None, imagej=True, metadata={"axes": "TYX"})
    pyf = _fig(tmp_path, t)
    # not calibrated: nothing is stored, and a bar on it says so
    M.add_kymograph(pyf, [0], 0, 10, 40, 90, 40)
    assert _pixel_size(_imgs(pyf)[1])[0] is None
    assert "NOT CALIBRATED" in M.set_scale_bar(pyf, [0], 1, 5)
    M.set_scale_bar(pyf, [0], 0, 5, px_to_unit=0.2)
    M.add_kymograph(pyf, [0], 0, 10, 40, 90, 40)
    assert _pixel_size(_imgs(pyf)[2])[0] == pytest.approx(0.2)


def test_orthogonal_views_have_the_pixel_size_of_their_source_panel(tmp_path):
    t = _tif(tmp_path / "z.tif", (5, 40, 50), None, imagej=True, metadata={"axes": "ZYX"})
    pyf = _fig(tmp_path, t)
    M.set_scale_bar(pyf, [0], 0, 2, px_to_unit=0.2)
    assert not M.add_orthogonal_views(pyf, [0], 0, 20, 20, z_scale=2).startswith("ERROR")
    assert _pixel_size(_imgs(pyf)[1])[0] == pytest.approx(0.2)


def test_the_legend_colours_skip_an_empty_channel():
    from pyfigures.mcp_tools.stacks import split_colour_updates
    label = '<font color=#40ff40>{}</font>'
    siblings = [("[series 1/3] channel split of a.png: G", "[None, 'GRAY', None]", [label.format("G")]),
                ("[series 2/3] channel split of a.png: B", "[None, None, 'GRAY']", [label.format("B")])]
    got = split_colour_updates("[series 3/3] channel split of a.png: merge", ["RED", "MAGENTA", "CYAN"], siblings)
    assert [g[3] for g in got] == ["G label magenta", "B label cyan"]


# ── scale bars already there ──────────────────────────────────────────────────
def test_a_new_length_keeps_the_corner_and_the_colours(tmp_path):
    pyf = _fig(tmp_path, _tif(tmp_path / "a.tif", value=240))
    M.set_scale_bar_all(pyf, 50, px_to_unit=1.0, placement="bottom left", bar_color="black", label_color="black")
    M.set_scale_bar_all(pyf, 30)
    bar = _find_scale_bar(_imgs(pyf)[0])
    assert (_child_text(bar, "bar_width_in_units"), _child_text(bar, "placement"),
            _child_text(bar, "bar_color")) == (30, "bottom left", 0)
    assert "30 µm" in bar.findtext("legend")
    from pyfigures.mcp_tools.overlays import _legend_colour
    assert _legend_colour(bar) == 0


def test_the_pixel_sizes_listed_are_in_um(tmp_path):
    pyf = _fig(tmp_path, _tif(tmp_path / "a.tif"))
    M.set_scale_bar_all(pyf, 5, px_to_unit=0.1)
    assert "(µm/px): a.tif 0.1" in M.set_scale_bar_all(pyf, 900, unit="nm")


# ── zoom callouts ─────────────────────────────────────────────────────────────
def test_a_callout_that_cannot_work_changes_nothing(tmp_path):
    files = [_tif(tmp_path / f"{n}.tif", (100, 100), None) for n in "ab"]
    pyf = str(tmp_path / "m.pyf")
    M.create_figure(pyf)
    M.add_channel_split(pyf, channel_files=files, names=["x", "y"])
    before = open(pyf, encoding="utf-8").read()
    assert "inset_filename" in M.add_zoom_callout(pyf, [0], 2, 10, 60, 20, 20, 100, 100)
    out = M.add_zoom_callout(pyf, [0], 0, 300, 220, 120, 120, 1024, 1024)
    assert out.startswith("ERROR") and "100 x 100 px" in out
    assert open(pyf, encoding="utf-8").read() == before


# ── folders and drafts ────────────────────────────────────────────────────────
def test_a_grid_too_small_is_refused(tmp_path):
    folder = tmp_path / "g"
    folder.mkdir()
    for i in range(5):
        _tif(folder / f"{i}.tif", (20, 30))
    pyf = tmp_path / "g.pyf"
    out = M.create_figure_from_folder(str(pyf), str(folder), layout="grid", num_cols=2, num_rows=2)
    assert out.startswith("ERROR") and "5" in out and not pyf.exists()


def test_a_draft_keeps_the_earlier_one_and_names_an_unknown_journal(tmp_path):
    folder = tmp_path / "d"
    folder.mkdir()
    _tif(folder / "a.tif")
    pyf = tmp_path / "Draft.pyf"
    pyf.write_text("earlier work", encoding="utf-8")
    res = json.loads(M.draft_figure(str(folder), str(pyf), journal="elife"))
    assert pyf.read_text(encoding="utf-8") == "earlier work"
    assert os.path.basename(res["output"]) == "Draft_2.pyf" and os.path.isfile(res["output"])
    assert res["journal"] is None and any("elife" in w for w in res["warnings"])


# ── journal checks ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("target", [{"width_mm": 89}, {"journal": "science", "column": "double"}])
def test_a_narrow_figure_without_a_maximum_height_is_checked(tmp_path, target):
    pyf = _fig(tmp_path, _tif(tmp_path / "a.tif"))
    M.resize_figure(pyf, width_mm=50)
    assert "[FAIL] width" in M.check_journal_compliance(pyf, **target)


def _line(report, what):
    return next(ln.strip() for ln in report.splitlines() if f"] {what}:" in ln)


def _lettered(tmp_path, text="A", size=6):
    pyf = _fig(tmp_path, _tif(tmp_path / "a.tif"))
    M.add_corner_labels(pyf, [0], 0, top_left=[f'<span style="font-family:Arial;font-size:{size}pt">{text}</span>'])
    return pyf


def test_small_letters_are_raised_when_the_journal_names_no_size(tmp_path):
    pyf = _lettered(tmp_path)
    out = M.apply_journal_guidelines(pyf, journal="plos")
    assert _line(out, "font size").startswith("[ok]"), out
    letter = [t for t in qc._figure_texts(_load(pyf)[1]) if t["role"] == "panel letters"][0]
    assert letter["sizes"] == [8.0] and not letter["bold"]            # raised, never bold


def test_a_one_letter_label_is_not_a_panel_letter(tmp_path):
    from pyfigures.mcp_tools.core import _new_tatext2d, _save
    pyf = _lettered(tmp_path, size=12)
    tree, root = _load(pyf)
    next(root.iter("Image2D")).find("annotations").append(_new_tatext2d("β", "top right", is_letter=False))
    _save(tree, pyf)
    out = M.apply_journal_guidelines(pyf, journal="nature")
    assert _line(out, "panel letters").startswith("[ok]") and _line(out, "largest text").startswith("[ok]"), out


def test_the_letters_of_the_rows_are_checked_and_fixed(tmp_path):
    pyf = _fig(tmp_path, _tif(tmp_path / "a.tif"))
    M.set_panel_letter_layout(pyf, "row")
    assert _line(M.check_journal_compliance(pyf, journal="nature"), "panel letters").startswith("[FAIL]")
    out = M.apply_journal_guidelines(pyf, journal="nature")
    assert _line(out, "panel letters").startswith("[ok]"), out


def test_an_imported_journal_s_own_minimum_is_applied(tmp_path):
    text = "Single column figures are 85 mm wide. All text must be at least 8 pt."
    rules = [{"kind": "width", "label": "single column", "relation": "target", "value": 85, "unit": "mm",
              "applies_to": "single column", "evidence_quote": "Single column figures are 85 mm wide."},
             {"kind": "font_size", "label": "text", "relation": "min", "value": 8, "unit": "pt",
              "applies_to": "all text", "evidence_quote": "All text must be at least 8 pt."}]
    M.save_journal_style(json.dumps({"rules": rules}), text, "My J", "final")
    pyf = _fig(tmp_path, _tif(tmp_path / "a.tif"))
    M.add_annotation(pyf, [0], 0, '<span style="font-size:7pt">Label</span>', placement="top right")
    out = M.apply_journal_guidelines(pyf, journal="My J")
    assert "smallest font 8pt vs min 8pt" in out, out


def test_every_size_of_a_mixed_text_counts(tmp_path):
    pyf = _fig(tmp_path, _tif(tmp_path / "a.tif"))
    M.add_annotation(pyf, [0], 0, '<span style="font-size:7pt">ab</span> <span style="font-size:20pt">HUGE</span>',
                     placement="top right")
    line = _line(M.check_journal_compliance(pyf, journal="nature"), "largest text")
    assert line.startswith("[FAIL]") and "20pt" in line
    out = M.apply_journal_guidelines(pyf, journal="nature")
    assert _line(out, "largest text").startswith("[ok]"), out


@pytest.mark.parametrize("html", ["A &amp; B", "a&nbsp;", "A&prime;", "&eacute;", "ß", "(a)", "<b>a</b>'"])
@pytest.mark.parametrize("journal", ["science", "nature"])
def test_a_letter_with_a_special_character_can_pass(html, journal):
    import xml.etree.ElementTree as ET
    from pyfigures.mcp_tools.core import _journal_text_rules, _new_tatext2d
    root = ET.Element("list")
    ET.SubElement(ET.SubElement(root, "Image2D"), "annotations").append(_new_tatext2d(html, "top left", is_letter=True))
    rules = {"letters": {"case": _journal_text_rules(journal)["letters"]["case"]}}
    qc._set_letter_case(root, rules["letters"]["case"])
    assert qc._journal_text_results(root, rules) == [("panel letters", True, "as the journal asks")]
    assert ("&amp;" in html) == ("&amp;" in _child_text(next(root.iter("TAText2D")), "text"))


def test_text_that_could_not_be_fitted_is_said(tmp_path, monkeypatch):
    monkeypatch.setattr(qc, "_fit_text_to_journal", lambda *a: "ERROR: styling failed")
    out = M.apply_journal_guidelines(_lettered(tmp_path), journal="nature")
    assert out.startswith("PARTLY applied") and "NOT FITTED" in out


def test_letters_after_z_and_a_minimum_with_a_half_point(tmp_path):
    assert [qc._increment_label_letter(x) for x in ("Z", "z", "AZ", "az", "ZZ", "B")] == \
        ["AA", "aa", "BA", "ba", "AAA", "C"]
    pyf = _fig(tmp_path, _tif(tmp_path / "a.tif"))
    M.set_figure_properties(pyf, font_size=5)
    M.enforce_min_font_size(pyf, min_pt=6.5)
    assert M.enforce_min_font_size(pyf, min_pt=6.5).startswith("All fonts already")
    assert "[ok] font size" in M.check_journal_compliance(pyf, width_mm=89, min_font_pt=6.5)


def test_a_colour_map_name_keeps_its_last_letter():
    from pyfigures.mcp_tools.upkeep import _lut_word
    assert _lut_word("MATPLOTLIB_summer") == "summer colour map"
    assert _lut_word("MATPLOTLIB_winter_r") == "winter colour map"
