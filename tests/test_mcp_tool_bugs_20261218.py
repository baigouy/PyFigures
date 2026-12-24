"""MCP tool bugs from the review (2026-12-17), one test each.
No model is called; renders run in PyFigures' own headless subprocess."""
from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyfigures import mcp_server as M  # noqa: E402
from pyfigures.mcp_tools.core import _load  # noqa: E402


@pytest.fixture
def fig(tmp_path):
    """A row of two 200x100 images, the first calibrated at 10 µm per pixel."""
    from batoolset.img import Img
    pyf = str(tmp_path / "fig.pyf")
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X")
    for name in "ab":
        p = str(tmp_path / f"{name}.tif")
        Img((np.random.default_rng(ord(name)).random((100, 200)) * 255).astype(np.uint8),
            dimensions="hw").save(p)
        assert "ERROR" not in M.add_image(pyf, [0], p)
    assert "ERROR" not in M.set_image_property(pyf, [0], 0, "px_to_unit_conversion_factor", 10.0)
    return pyf


def test_a_connector_from_a_polygon(fig):
    assert "ERROR" not in M.add_roi_polygon(fig, [0], 0, [10, 10, 60, 10, 35, 50])
    assert "ERROR" not in M.add_roi_rect(fig, [0], 0, 120, 20, 30, 30)
    out = M.add_connector(fig, [0], 0, 0, 1)
    assert not out.startswith("ERROR"), out


def test_the_polygon_box_is_read_from_its_points():
    from pyfigures.mcp_tools.core import _new_roi_polygon
    from pyfigures.mcp_tools.overlays import _xml_box
    el = _new_roi_polygon([10, 20, 60, 20, 35, 80], "Polygon2D", 0xFFFF00, None, 1, 1)
    assert _xml_box(None, el) == (10.0, 20.0, 50.0, 60.0)


def test_colour_blind_preview_saves_a_jpeg(fig, tmp_path):
    from PIL import Image
    out = str(tmp_path / "cvd.jpg")
    M.simulate_color_blindness(fig, "deuteranopia", out_path=out, dpi=40)
    with Image.open(out) as im:
        assert im.mode == "RGB"


def test_calibration_bar_takes_the_panels_lut(fig):
    assert "ERROR" not in M.set_lut(fig, [0], 0, ["MATPLOTLIB_magma"])
    out = M.add_lut_calibration_bar(fig, [0], image_index=0)
    assert "ERROR" not in out, out
    _, root = _load(fig)
    scripts = " ".join(el.text or "" for el in root.iter("custom_loading_script"))
    assert "magma" in scripts and "'GRAY'" not in scripts


def test_default_scale_bar_in_mm_is_a_real_length(fig):
    """2000 µm = 2 mm shown: the default bar is 0.2-0.5 mm-ish, never metres."""
    out = M.set_scale_bar(fig, [0], 0, unit="mm")
    assert not out.startswith("ERROR"), out
    m = re.search(r"No length was given: ([\d.]+) (\w+)", out)
    assert m, out
    value, unit = float(m.group(1)), m.group(2)
    length_mm = value / 1000 if unit in ("µm", "um") else value
    assert 0.1 * 2 <= length_mm <= 0.25 * 2 + 1e-9, out


def test_get_image_property_knows_the_same_names_as_set(fig):
    assert "ERROR" not in M.set_lut(fig, [0], 0, ["GREEN"])
    for name in ("lut", "LUTS", "luts", "pixel_size", "rotation"):
        assert not M.get_image_property(fig, [0], 0, name).startswith(("ERROR", "Property")), name
    assert M.get_image_property(fig, [0], 0, "no_such_thing").startswith("ERROR")


def test_move_image_never_into_a_label_row(fig):
    assert "ERROR" not in M.add_label_row(fig, [0], ["WT", "KO"], position="above")
    _, root = _load(fig)
    before = ET.tostring(root)
    groups = [i for i, c in enumerate(root) if c.tag == "Group"]
    label_row = [g for g in groups if g != groups[-1]] or groups
    outs = [M.move_image(fig, [g], 0, [h]) for g in groups for h in groups if g != h]
    refused = [o for o in outs if o.startswith("ERROR (destination)")]
    assert refused, outs
    _, root2 = _load(fig)
    assert len(list(root2.iter("Image2D"))) == len(list(ET.fromstring(before).iter("Image2D")))


def test_move_image_index_counts_images(fig, tmp_path):
    from batoolset.img import Img
    p = str(tmp_path / "c.tif")
    Img(np.zeros((100, 200), np.uint8), dimensions="hw").save(p)
    assert "ERROR" not in M.add_group(fig, orientation="X")
    assert "ERROR" not in M.add_image(fig, [1], p)           # c alone in a second row
    out = M.move_image(fig, [1], 0, [0], 1)                  # between a and b
    assert out.startswith("Moved"), out
    _, root = _load(fig)
    row = next(c for c in root if c.tag == "Group")
    names = [os.path.basename(str(i.findtext("filename"))).strip('"') for i in row.iter("Image2D")]
    assert names[:3] == ["a.tif", "c.tif", "b.tif"], names


def test_generic_font_names_are_one_set():
    from pyfigures.mcp_tools import core
    assert {"ms shell dlg", "serif", "monospace", ""} <= core._GENERIC_FAMILIES
    assert core._html_font_family('<span style="font-family:MS Shell Dlg">x</span>') is None


def test_colours_as_people_write_them():
    from pyfigures.mcp_tools.core import _color_to_int
    assert _color_to_int("#ff000080") == 0xFF0000          # CSS #RRGGBBAA, not Qt's #AARRGGBB
    assert _color_to_int("#ff0000") == 0xFF0000
    assert _color_to_int("cornflowerblue") == 0x6495ED
    assert _color_to_int("Dark Orange") == 0xFF8C00


def test_a_nested_tool_keeps_its_warnings(monkeypatch):
    from pyfigures.mcp_tools import app
    monkeypatch.setattr(app, "_fastmcp_tool", lambda *a, **k: (lambda fn: fn))

    @app._tool_with_warnings()
    def inner_tool() -> str:
        app._warn("the layout could not be recomputed")
        return "inner done"

    @app._tool_with_warnings()
    def outer_tool() -> str:
        app._warn("outer warning")
        inner_tool()
        return "outer done"
    out = outer_tool()
    assert "WARNING: outer warning" in out and "WARNING: the layout could not be recomputed" in out


def test_source_data_never_reports_a_stale_figure(fig, tmp_path, monkeypatch):
    from pyfigures.mcp_tools import export as E
    out_dir = tmp_path / "pkg"
    out_dir.mkdir()
    (out_dir / "figure.png").write_bytes(b"old render")
    (out_dir / "MANIFEST.txt").write_text("Source data for: fig.pyf", encoding="utf-8")   # an earlier bundle
    monkeypatch.setattr(E, "export_figure", lambda *a, **k: "ERROR: the render failed")
    res = json.loads(E.export_source_data(fig, str(out_dir)))
    assert res["figure"] is None and not (out_dir / "figure.png").exists()
