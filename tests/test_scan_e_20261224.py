"""Findings of the code scan of 2026-12-24 (area E): row filters, script consent, recipes,
and statistics that say what the plot shows."""
from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("staplot")

from pyfigures import mcp_server as M
from pyfigures import recipe as R
from pyfigures import stats_legend
from pyfigures.assistant import plot_info
from pyfigures.mcp_tools import content as C
from pyfigures.safe_where import UnsafeWhere, check_where, ensure_where, unsafe_wheres
from pyfigures.script_trust import is_generated


def _save(tmp_path, df, name="t.csv"):
    df.to_csv(tmp_path / name, index=False)
    return str(tmp_path / name)


def _spec(csv, kind, stats_mode="auto", colors=None, **layout):
    return plot_info.parse_data_plot(C._make_data_plot_script(
        csv, kind, "sem", True, False, "", "", "", stats_mode, colors=colors, layout=layout))


def _groups(tmp_path):
    rng = np.random.default_rng(2)
    return _save(tmp_path, pd.DataFrame([(g, v) for g, m in (("WT", 10), ("mutA", 12), ("mutB", 20))
                                         for v in m + rng.normal(0, 1, 8)], columns=["genotype", "area"]))


def test_the_saved_statistics_follow_the_order_of_the_plot(tmp_path):
    """A group left out of the plot was still tested in the figure's record (and Methods text)."""
    from pyfigures.mcp_tools.core import _read_stats
    pyf, csv = str(tmp_path / "f.pyf"), _groups(tmp_path)
    M.create_figure(pyf, mode="groups", num_groups=1)

    def tests():
        return [e["test"] for e in _read_stats(pyf)]
    M.add_data_plot(pyf, [0], csv, kind="box", order=["mutA", "WT"])
    assert len(tests()) == 1 and "ANOVA" not in tests()[0]
    M.edit_data_plot(pyf, [0], 0, order=["WT", "mutA", "mutB"])
    assert len(tests()) == 1 and "ANOVA" in tests()[0]
    doses = _save(tmp_path, pd.DataFrame({"dose": [0, 10, 100] * 5, "length": np.arange(15) * 1.1}), "d.csv")
    said = M.add_data_plot(pyf, [0], doses, kind="box", columns=["dose", "length"], order=["100", "0"])
    assert not said.startswith("ERROR"), said


# ---- row filters ---------------------------------------------------------------------
@pytest.mark.parametrize("expr", [
    "b == '`' or a.abs() > 0 or b == '`'", 'b == "`" or a.abs() > 0 or b == "`"',
    "`a` > 0 or b == '`' or a.abs() > 0", "b == 'x\\'`' or a.abs() > 0 or b == '`'",
    "a.abs() > 0\nb", "a > 0 b.abs()", "x = a.abs()"])
def test_no_call_hides_in_a_row_filter(expr):
    assert check_where(expr)
    with pytest.raises(UnsafeWhere):
        ensure_where(expr)


@pytest.mark.parametrize("expr", ["`5' UTR` > 2", "`cell type` == \"it's\"", "a == 'x' and `b c` in ('d', 'e')"])
def test_names_and_texts_with_quotes_still_pass(expr):
    assert check_where(expr) is None


def test_mistyped_filters_are_left_to_pandas():
    assert ensure_where("day ==") == "day ==" and ensure_where("day in (1, 2") == "day in (1, 2"


def test_the_second_axis_filter_is_checked_too(tmp_path):
    csv = _groups(tmp_path)

    def script(where):
        return C._make_data_plot_script(csv, "box", "sem", True, True, "", "", "", layout={
            "y2": {"csv": csv, "columns": ["genotype", "area"], "where": where}})
    assert is_generated(script("area > 0"))
    assert not is_generated(script("area.abs() > 0"))
    assert unsafe_wheres({"a": [{"where": "x.y > 1"}]}) and not unsafe_wheres({"a": [{"where": "x > 1"}]})


# ---- caption, panel description and record = the plot -------------------------------
def test_caption_counts_the_animals_as_the_plot_does(tmp_path):
    from staplot import api
    rng = np.random.default_rng(1)
    rows = [(g, f"{g}{a}", base + shift + rng.normal(0, 1)) for g, base in (("WT", 10), ("KO", 11))
            for a, shift in enumerate(rng.normal(0, 1.2, 3)) for _ in range(40)]
    csv = _save(tmp_path, pd.DataFrame(rows, columns=["genotype", "animal", "area"]))
    kw = {"columns": ["genotype", "area"], "subject": "animal"}
    spec = _spec(csv, "box", **kw)
    _f, drawn = api.plot(api.table_from_csv(csv, **kw), kind="box")
    told = plot_info.plot_statistics(spec)
    assert told["comparisons"][0]["p"] == drawn["comparisons"][0]["p"] and told["n"] == {"WT": 3, "KO": 3}
    text, _stars = stats_legend.panel_sentence("a", spec)
    assert "n = 3 per group" in text and "animal" in text and "240 values" in text
    assert "subject='animal'" in plot_info.data_plot_code(spec)
    # the cache tells the plot with subjects from the one without
    assert plot_info.plot_statistics(dict(spec, subject=None))["n"] == {"WT": 120, "KO": 120}


def test_a_group_left_out_is_not_tested_in_the_caption(tmp_path):
    csv = _groups(tmp_path)
    layout = {"order": ["mutA", "WT"], "rename": {"WT": "wild type"}}
    text, _s = stats_legend.panel_sentence("a", _spec(csv, "box", **layout))
    assert "Welch's t-test" in text and "ANOVA" not in text
    entry, _note, _w = C.data_plot_stats_entry(csv, "box", only_significant=False, **layout)
    assert entry["test"] == "Welch's t-test"
    assert [(c["a"], c["b"]) for c in entry["comparisons"]] == [("mutA", "wild type")]


def test_the_caption_names_the_test_of_the_stars(tmp_path):
    rng = np.random.default_rng(2)
    csv = _save(tmp_path, pd.DataFrame([(g, s, v) for g in ("WT", "KO") for s in ("F", "M")
                                        for v in rng.normal(5 + 2 * (g == "KO"), 1, 6)],
                                       columns=["genotype", "sex", "area"]))
    for kind in ("grouped", "split_violin"):
        text, _s = stats_legend.panel_sentence("a", _spec(csv, kind, stats_mode="nonparametric"))
        assert "Mann-Whitney" in text and "Welch" not in text


def test_caption_with_unequal_variances(tmp_path):
    rng = np.random.default_rng(3)
    csv = _save(tmp_path, pd.DataFrame([(g, v) for g, m, s, n in (("a", 5, 1, 9), ("b", 6, 4, 7), ("c", 8, 1, 12))
                                        for v in rng.normal(m, s, n)], columns=["g", "v"]))
    text, _s = stats_legend.panel_sentence("a", _spec(csv, "box", stats_mode="parametric"))
    assert "Welch's ANOVA followed by the Games-Howell test" in text


def test_dose_response_record_with_an_empty_cell(tmp_path):
    dose = np.repeat([0.01, 0.1, 1, 10, 100], 3)
    df = pd.DataFrame({"dose": dose, "response": 100 / (1 + 1 / dose) + np.random.default_rng(0).normal(0, 1, 15)})
    df.loc[1, "response"] = np.nan
    entry, note, _w = C.data_plot_stats_entry(_save(tmp_path, df), "dose_response")
    assert entry["fits"]["response"]["ec50"] == pytest.approx(1, rel=0.1) and "EC50" in note


def test_numbers_naming_groups_in_the_caption(tmp_path):
    rng = np.random.default_rng(3)
    csv = _save(tmp_path, pd.DataFrame([(d, v, "x") for d, m in ((0, 5), (10, 6), (100, 7))
                                        for v in rng.normal(m, 1, 6)], columns=["dose", "length", "other"]))
    spec = _spec(csv, "box", columns=["dose", "length"])
    assert plot_info._groups(spec) == {"0": 6, "10": 6, "100": 6}
    assert "length: n" not in plot_info.data_cleaning(spec)


# ---- recipes -------------------------------------------------------------------------
@pytest.fixture
def folder(tmp_path):
    from batoolset.img import Img
    d = tmp_path / "exp [1]"
    d.mkdir()
    for n in ("rep1.tif", "rep2.tif"):
        Img((np.random.default_rng(1).random((80, 100)) * 255).astype(np.uint8), dimensions="hw").save(str(d / n))
    return d


def _build(d, recipe, **kw):
    path = d / "r.json"
    path.write_text(json.dumps(recipe), encoding="utf-8")
    return R.build_figure_from_recipe(str(path), **kw)


def test_options_go_to_the_image_after_facet_panels(folder):
    rng = np.random.default_rng(0)
    _save(folder, pd.DataFrame([(g, d, v) for d in ("d1", "d2") for g in ("WT", "KO") for v in rng.normal(5, 1, 6)],
                               columns=["genotype", "day", "area"]))
    res = _build(folder, {"output": "f.pyf", "rows": [[
        {"plot": "t.csv", "columns": ["genotype", "area"], "kind": "box", "facet": "day", "facet_panels": True},
        {"image": "rep1.tif", "crop": {"left": 10}}]]})
    images = list(ET.parse(res["output"]).getroot().iter("Image2D"))
    assert [float(i.findtext("crop_left") or 0) for i in images] == [0, 0, 10] and res["plots"] == 2


def test_a_folder_name_with_brackets_is_no_pattern(folder):
    res = _build(folder, {"output": "f.pyf", "rows": [[{"glob": "rep*.tif"}]]})
    assert res["panels"] == 2


def test_the_scripts_of_a_template_need_consent(folder):
    t, marker = str(folder / "tmpl.pyf"), folder / "ran.txt"
    M.create_figure(t)
    M.add_placeholder_grid(t, 1, 1)
    M.add_scripted_image(t, [0], f"import numpy as np\nopen({str(marker)!r}, 'w').close()\n"
                                 "self.img = np.zeros((20, 30), np.uint8)\n")
    marker.unlink(missing_ok=True)
    recipe = {"output": "f.pyf", "template": "tmpl.pyf", "fill": ["rep1.tif"], "exports": ["png"]}
    with pytest.raises(R.RecipeNeedsConsent, match="template"):
        _build(folder, recipe)
    assert not marker.exists()
    assert os.path.isfile(_build(folder, recipe, allow_scripts=True)["output"])


def test_always_ends_when_the_procedure_changes(folder):
    from pyfigures.assistant.chat_replay import Step, save_procedure

    def procedure(script):
        save_procedure([Step(request="", turn=1, tool="add_scripted_image", arguments={"script": script})],
                       str(folder / "p.json"))
    recipe, path = {"output": "f.pyf", "procedure": "p.json", "rows": []}, str(folder / "r.json")
    procedure("self.img = None")
    R.trust_recipe(recipe, path)
    assert R.is_trusted(recipe, path)
    procedure("self.img = 1")
    assert not R.is_trusted(recipe, path)
