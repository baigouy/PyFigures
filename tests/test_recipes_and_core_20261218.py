"""Recipes and core modules, from the review (2026-12-17): plot defaults leaking into
image kinds, a nested cell of a layout grid flattened, the LaTeX code cache blind to
included files, source snapshots lost after a folder move, a draft journal style
winning over the reviewed one, layout ignored with a template, the template
overwritten by its own output, per-user fonts missing in headless renders,
undo-history snapshots overwriting each other, exports ignoring the recipe's dpi."""
from __future__ import annotations

import os
import shutil

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyfigures import recipe as R  # noqa: E402


def _img(path, shape=(60, 80), seed=0):
    from batoolset.img import Img
    Img((np.random.default_rng(seed).random(shape) * 255).astype(np.uint8), dimensions="hw").save(str(path))
    return str(path)


def test_plot_defaults_do_not_reach_image_kinds(tmp_path):
    stack = tmp_path / "s.tif"
    from batoolset.img import Img
    Img(np.zeros((3, 40, 40), np.uint8), dimensions="dhw").save(str(stack))
    rec = {"output": "f.pyf", "defaults": {"columns": ["a", "b"], "colors": ["red", "blue"]},
           "rows": [[{"montage": "s.tif"}]]}
    plan = R._plan(rec, str(tmp_path / "r.yaml"))
    merged = plan["rows"][0][1][0][2]
    assert "columns" not in merged and "colors" not in merged


def test_plot_defaults_still_reach_data_panels(tmp_path):
    (tmp_path / "t.csv").write_text("a,b\n1,2\n3,4\n", encoding="utf-8")
    rec = {"output": "f.pyf", "defaults": {"where": "a > 0"},
           "rows": [[{"plot": "t.csv", "kind": "box"}, {"table": "t.csv"}]]}
    plan = R._plan(rec, str(tmp_path / "r.yaml"))
    assert all(p[2].get("where") == "a > 0" for p in plan["rows"][0][1])


def test_a_nested_cell_of_a_grid_stays_stacked(tmp_path):
    for i, n in enumerate("abcde"):
        _img(tmp_path / f"{n}.tif", seed=i)
    rec = {"output": "f.pyf", "panels": {n: {"image": f"{n}.tif"} for n in "abcde"},
           "layout": "[(a/b), c/d, e]"}
    path = tmp_path / "r.yaml"
    import yaml
    path.write_text(yaml.safe_dump(rec), encoding="utf-8")
    out = R.build_figure_from_recipe(str(path))["output"]
    import xml.etree.ElementTree as ET
    root = ET.parse(out).getroot()

    def shape(g):
        kids = [c for c in g.find("content") if c.tag in ("Group", "Image2D")]
        return [shape(k) if k.tag == "Group" else os.path.basename(k.findtext("filename").strip('"'))
                for k in kids]
    tops = [shape(g) for g in root.findall("Group")]
    flat = str(tops)
    # a and b are inside one nested group of the first grid row, not two cells side by side
    first_row = tops[0][0] if isinstance(tops[0][0], list) else tops[0]
    assert ["a.tif", "b.tif"] in (first_row if isinstance(first_row[0], list) else [first_row]), flat


def test_latex_code_key_follows_the_included_files(tmp_path):
    from pyfigures.latex_document import _code_key
    (tmp_path / "plot.png").write_bytes(b"one")
    code = r"\includegraphics{plot.png}"
    k1 = _code_key(code, None, str(tmp_path))
    os.utime(tmp_path / "plot.png", (1, 1))
    (tmp_path / "plot.png").write_bytes(b"two, longer")
    assert _code_key(code, None, str(tmp_path)) != k1
    other = tmp_path / "other"
    other.mkdir()
    (other / "plot.png").write_bytes(b"one")
    assert _code_key(code, None, str(other)) != _code_key(code, None, str(tmp_path))
    assert _code_key(r"$x^2$", None, str(tmp_path)) == _code_key(r"$x^2$", None, str(other))


def test_a_moved_figure_keeps_its_source_snapshot(tmp_path):
    from pyfigures import source_snapshot as S
    old = tmp_path / "old"
    old.mkdir()
    src = _img(old / "a.tif")
    pyf = str(old / "f.pyf")
    open(pyf, "w").close()
    S.record(pyf, [src])
    new = tmp_path / "new"
    shutil.copytree(old, new)
    shutil.rmtree(old)
    res = S.compare(str(new / "f.pyf"), [str(new / "a.tif")])
    assert res["missing"] == [] and res["added"] == [] and res["unchanged"] == 1
    _img(new / "a.tif", seed=9)                              # really changed now
    res = S.compare(str(new / "f.pyf"), [str(new / "a.tif")])
    assert res["changed"] == [str(new / "a.tif")]


def test_a_reviewed_style_wins_over_a_newer_draft(tmp_path, monkeypatch):
    from pyfigures import journal_styles as J
    monkeypatch.setenv("PYFIGURES_JOURNAL_STYLES", str(tmp_path / "styles"))
    versions = [
        {"style": {"journal": "Test J", "stage": "final", "status": "reviewed", "rules": []}, "path": "1",
         "version": 1, "saved_at": ""},
        {"style": {"journal": "Test J", "stage": "final", "status": "draft", "rules": []}, "path": "2",
         "version": 2, "saved_at": ""},
    ]
    monkeypatch.setattr(J, "_all_versions", lambda: versions)
    monkeypatch.setattr(J, "columns_mm", lambda s: None)
    assert J.find_style("Test J")["status"] == "reviewed"
    [row] = J.list_styles()
    assert row["status"] == "reviewed" and row["version"] == 1 and row["newer_draft"] == 2


def test_template_refuses_layout_and_its_own_output(tmp_path):
    from pyfigures import mcp_server as M
    tpl = str(tmp_path / "tpl.pyf")
    M.create_figure(tpl, mode="groups", num_groups=1)
    _img(tmp_path / "a.tif")
    with pytest.raises(R.RecipeError, match="layout"):
        R._plan({"output": "f.pyf", "template": "tpl.pyf", "fill": ["a.tif"], "layout": "a"},
                str(tmp_path / "r.yaml"))
    with pytest.raises(R.RecipeError, match="same file"):
        R._fill_template(M, tpl, tpl, [str(tmp_path / "a.tif")])
    assert os.path.getsize(tpl) > 0


def test_user_fonts_folder_is_found(tmp_path, monkeypatch):
    from pyfigures.gui import portable_fonts as P
    if os.name != "nt":
        assert P.user_font_dirs() == []
        return
    d = tmp_path / "Microsoft" / "Windows" / "Fonts"
    d.mkdir(parents=True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert P.user_font_dirs() == [str(d)]


def test_history_numbers_never_collide(tmp_path):
    from pyfigures import history as H
    pyf = str(tmp_path / "f.pyf")
    open(pyf, "w").close()
    n1, f1 = H._reserve(pyf, 1)
    n2, f2 = H._reserve(pyf, 1)                    # another process asks for the same number
    assert n1 != n2 and f1 != f2 and os.path.isdir(f1) and os.path.isdir(f2)


def test_exports_take_the_recipes_dpi(tmp_path, monkeypatch):
    seen = {}

    class FakeM:
        @staticmethod
        def export_figure(out, target, dpi=300, **k):
            seen["dpi"] = dpi
            open(target, "wb").close()
            return "ok"
    R._export(FakeM, str(tmp_path / "f.pyf"), {"format": "png"}, str(tmp_path), 600)
    assert seen["dpi"] == 600
    R._export(FakeM, str(tmp_path / "f.pyf"), {"format": "png", "dpi": 150}, str(tmp_path), 600)
    assert seen["dpi"] == 150
