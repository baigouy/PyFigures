"""Findings of the code scan of 2026-12-26 (section 1), the data-plot, check and draft tools:
a reply says what the figure shows."""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd
import pytest
import tifffile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

pytest.importorskip("staplot")

from pyfigures import mcp_server as M  # noqa: E402
from pyfigures.assistant.plot_info import parse_data_plot  # noqa: E402
from pyfigures.mcp_tools import content as C  # noqa: E402
from pyfigures.mcp_tools.core import _decode, _load, _read_stats  # noqa: E402
from pyfigures.stats_legend import statistics_text  # noqa: E402


@pytest.fixture
def pyf(tmp_path):
    path = str(tmp_path / "f.pyf")
    M.create_figure(path, mode="canvas")
    return path


def _save(tmp_path, df, name="t.csv"):
    df.to_csv(tmp_path / name, index=False)
    return str(tmp_path / name)


@pytest.fixture
def tidy(tmp_path):
    rng = np.random.default_rng(0)
    rows = [(g, s, d, rng.normal({"WT": 1, "A": 2, "B": 3}[g], .3)) for g in ("WT", "A", "B") for s in "mf"
            for d in (7, 14) for _ in range(5) if (g, d) != ("B", 14)]
    return _save(tmp_path, pd.DataFrame(rows, columns=["geno", "sex", "day", "v"]))


def _spec(pyf, index=0):
    return parse_data_plot(_decode(list(_load(pyf)[1].iter("Image2D"))[index].findtext("custom_loading_script")))


# ---- 1.10 a plot that would no longer draw ------------------------------------------------
@pytest.mark.parametrize("first, change, word", [
    (dict(order=["WT", "A", "B"]), dict(where="day == 14"), "'B'"),
    (dict(order=["B", "WT", "A"]), dict(columns=["sex", "v"]), "'WT'"),
    (dict(normalize="WT"), dict(kind="grouped", columns=["geno", "sex", "v"]), "normalize"),
    (dict(control="WT"), dict(columns=["sex", "v"]), "'WT'"),
    (dict(layers=["mean_line"]), dict(kind="grouped", columns=["geno", "sex", "v"]), "layers"),
    (dict(colors={"WT": "black"}), dict(columns=["sex", "v"]), "'WT'"),
    (dict(rename={"B": "mutant B"}), dict(where="day == 14"), "'B'"),
    (dict(pairs=[["WT", "B"]]), dict(where="day == 14"), "'B'"),
])
def test_an_edit_that_would_leave_no_plot_is_refused(pyf, tidy, first, change, word):
    assert not C.add_data_plot(pyf, [], tidy, kind="box", columns=["geno", "v"], **first).startswith("ERROR")
    with open(pyf, encoding="utf-8") as f:
        before = f.read()
    said = C.edit_data_plot(pyf, [], 0, **change)
    assert said.startswith("ERROR: the plot cannot be drawn") and word in said and "Nothing was changed" in said
    with open(pyf, encoding="utf-8") as f:
        assert f.read() == before
    # the same edit with the setting that no longer fits cleared
    cleared = {k: {} if isinstance(v, dict) else [] if isinstance(v, list) else "" for k, v in first.items()}
    assert C.edit_data_plot(pyf, [], 0, **change, **cleared).startswith("Data plot changed")
    script = _decode(list(_load(pyf)[1].iter("Image2D"))[0].findtext("custom_loading_script"))
    assert C._plot_draw_error(script, tidy) == ("", {})


def test_a_plot_already_broken_can_still_be_edited(pyf, tidy):
    C.add_data_plot(pyf, [], tidy, kind="box", columns=["geno", "v"], order=["B", "WT"])
    df = pd.read_csv(tidy)
    df[df.geno != "B"].to_csv(tidy, index=False)                  # the table changed since
    said = C.edit_data_plot(pyf, [], 0, ylabel="length")
    assert said.startswith("Data plot changed") and "still cannot" in said and "'B'" in said
    assert "NOTE" not in C.edit_data_plot(pyf, [], 0, order=[])


def test_two_groups_renamed_alike_are_refused(pyf, tmp_path):
    csv = _save(tmp_path, pd.DataFrame({"WT": [1, 2, 3, 2.], "m1": [5, 6, 7, 6.], "m2": [1, 2, 2., 1]}))
    said = C.add_data_plot(pyf, [], csv, kind="bar", rename={"m1": "mutant", "m2": "mutant"})
    assert said.startswith("ERROR") and "'m1' and 'm2'" in said and "Nothing was added" in said
    assert not list(_load(pyf)[1].iter("Image2D"))


# ---- 1.11 ------------------------------------------------------------------------------------
def test_a_facet_without_a_group_of_the_order_is_drawn(pyf, tidy):
    said = C.add_data_plot(pyf, [], tidy, kind="box", columns=["geno", "v"], order=["WT", "A", "B"], facet="day")
    assert "facet(s) without a plot" not in said
    facets = _read_stats(pyf)[0]["facets"]
    assert facets["day = 14"]["test"] == "Welch's t-test" and "error" not in facets["day = 14"]


def test_the_facets_without_a_plot_are_named(pyf, tidy):
    said = C.add_data_plot(pyf, [], tidy, kind="box", columns=["geno", "v"], control="B", facet="day")
    assert "1 facet(s) without a plot: day = 14 (no group 'B' to compare with" in said


def test_groups_named_by_numbers_in_pairs(pyf, tmp_path):
    rng = np.random.default_rng(0)
    csv = _save(tmp_path, pd.DataFrame([(d, rng.normal(d / 20, .3)) for d in (0, 10, 100) for _ in range(6)],
                                       columns=["dose", "len"]))
    said = C.add_data_plot(pyf, [], csv, kind="box", columns=["dose", "len"], pairs=[[0, "100"]])
    assert not said.startswith("ERROR") and _spec(pyf)["pairs"] == [["0", "100"]]


def _tif(path, um_per_px, size=(100, 120)):
    tifffile.imwrite(path, np.full(size, 90, np.uint8), imagej=True, resolution=(1 / um_per_px,) * 2,
                     metadata={"unit": "um"})
    return str(path)


def test_the_scale_check_reads_the_pixel_size_of_the_files(pyf, tmp_path):
    for i, px in enumerate((0.2, 0.2, 0.5)):
        M.add_image(pyf, [], _tif(tmp_path / f"i{i}.tif", px))
    got = json.loads(M.check_scale_consistency(pyf))
    assert (got["panels_with_scale"], got["inconsistent_count"]) == (3, 1)
    assert [p["filename"] for p in got["panels"] if not p["consistent"]] == ["i2.tif"]


@pytest.mark.parametrize("images", [0, 1])
def test_the_scale_check_without_any_pixel_size_still_answers(pyf, tmp_path, images):
    if images:
        tifffile.imwrite(tmp_path / "n.tif", np.zeros((50, 60), np.uint8))
        M.add_image(pyf, [], str(tmp_path / "n.tif"))
    got = json.loads(M.check_scale_consistency(pyf))
    assert got["inconsistent_count"] == 0 and got["summary"]


def test_a_recipe_can_check_the_scale_of_uncalibrated_images(tmp_path):
    tifffile.imwrite(tmp_path / "n.tif", np.zeros((50, 60), np.uint8))
    recipe = {"output": "r.pyf", "rows": [[{"image": "n.tif"}]], "checks": ["scale"]}
    said = str(M.build_figure_from_recipe(str(tmp_path / "r.json"), recipe_text=json.dumps(recipe)))
    assert "KeyError" not in said and "cannot be checked" in said


def test_a_draft_has_no_scale_bar_longer_than_its_image(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    for name, size in (("small", (100, 120)), ("wide", (100, 2000))):
        tifffile.imwrite(folder / f"{name}.tif", np.zeros(size, np.uint8))
    got = json.loads(M.draft_figure(str(folder), str(tmp_path / "d.pyf"), px_to_unit=0.1, scale_bar_units=100))
    assert got["scale_bars"] == 1
    assert any(w.startswith("no scale bar on small.tif") for w in got["warnings"])
    images = {os.path.basename(_decode(i.findtext("filename"))): i for i in _load(got["output"])[1].iter("Image2D")}
    assert images["small.tif"].find(".//ScaleBar") is None and images["wide.tif"].find(".//ScaleBar") is not None
    assert float(images["small.tif"].findtext("px_to_unit_conversion_factor")) == pytest.approx(0.1)


# ---- 1.5 what is left out is said -----------------------------------------------------------------
def test_rows_without_a_group_are_told(pyf, tmp_path):
    rng = np.random.default_rng(0)
    rows = [(g, d, rng.normal()) for g in ("WT", "KO") for d in ("d1", "d2") for _ in range(5)]
    csv = _save(tmp_path, pd.DataFrame(rows + [(None, "d1", 9.), (None, "d2", 8.)], columns=["geno", "day", "v"]))
    said = C.add_data_plot(pyf, [], csv, kind="grouped")
    assert "DATA:" in said and said.count("left out") == 2 and "2 row(s) without a geno or a day left out" in said
    assert "2 value(s) without" in _read_stats(pyf)[0]["warnings"][0]
    clean = _save(tmp_path, pd.DataFrame(rows, columns=["geno", "day", "v"]), "clean.csv")
    assert "left out" not in C.edit_data_plot(pyf, [], 0, csv_path=clean)
    assert "2 row(s) without a geno" in C.edit_data_plot(pyf, [], 0, csv_path=csv)
    assert "DATA:" not in C.edit_data_plot(pyf, [], 0, ylabel="mm")               # the same data: said before


# ---- 1.12 ---------------------------------------------------------------------------------------------
def test_colours_are_counted_by_group_not_by_x_level(pyf, tmp_path):
    rng = np.random.default_rng(0)
    rows = [(g, d, rng.normal()) for g in ("WT", "KO") for d in ("d1", "d2", "d3") for _ in range(4)]
    two = _save(tmp_path, pd.DataFrame(rows, columns=["geno", "day", "v"]))
    dose = np.repeat([.1, .3, 1, 3, 10], 3)
    curves = _save(tmp_path, pd.DataFrame({"dose": dose, "A": 100 * dose / (1 + dose), "B": 100 * dose / (3 + dose)}),
                   "dose.csv")
    kinds = [("grouped", two), ("line", two), ("dose_response", curves)]
    for kind, csv in kinds:
        C.add_data_plot(pyf, [], csv, kind=kind)
    said = M.set_figure_colors(pyf, ["magenta", "green"])
    assert "Okabe" not in said
    assert [_spec(pyf, i)["colors"] for i in range(3)] == [C._plot_colours(["magenta", "green"])[0]] * 3
    three = [(g, d, rng.normal()) for g in ("WT", "KO", "R") for d in ("d1", "d2") for _ in range(4)]
    C.edit_data_plot(pyf, [], 0, csv_path=_save(tmp_path, pd.DataFrame(three, columns=["geno", "day", "v"]), "3.csv"))
    assert "3 groups" in M.set_figure_colors(pyf, ["magenta", "green"]) and len(_spec(pyf)["colors"]) == 3


def test_the_caption_names_the_control_once_and_as_shown(pyf, tmp_path):
    rng = np.random.default_rng(1)
    df = pd.DataFrame({k: rng.normal(m, 1, 8) for k, m in (("WT", 1), ("m1", 3), ("m2", 1.2))})
    kw = dict(kind="bar", control="WT", rename={"WT": "wild type"})
    C.add_data_plot(pyf, [], _save(tmp_path, df), **kw)
    text = statistics_text(pyf)
    assert "Dunnett's test (vs wild type)" in text and "compared with" not in text and "WT" not in text
    C.edit_data_plot(pyf, [], 0, csv_path=_save(tmp_path, df[["WT", "m1"]], "two.csv"))
    assert "Welch's t-test, p" in statistics_text(pyf) and "each group" not in statistics_text(pyf)


def test_the_caption_of_an_untested_plot_has_no_stars(pyf, tmp_path):
    csv = _save(tmp_path, pd.DataFrame({"a": [1, 2, 3.], "b": [5, 6, 7.], "c": [4., None, None]}))
    C.add_data_plot(pyf, [], csv, kind="bar")
    text = statistics_text(pyf)
    assert "not tested" in text and "none" not in text and "*p" not in text


def test_an_ec50_outside_the_doses_is_told(pyf, tmp_path):
    dose = np.repeat([.01, .03, .1, .3, 1.], 3)
    y = 100 * dose / (50 + dose) + np.random.default_rng(0).normal(0, .05, 15)
    said = C.add_data_plot(pyf, [], _save(tmp_path, pd.DataFrame({"dose": dose, "far": y})), kind="dose_response")
    assert "NOTE: far: the fitted EC50" in said and "outside the doses tested" in said


@pytest.mark.parametrize("kind", ["bar", "grouped"])
def test_facets_leave_nothing_out(pyf, tmp_path, kind):
    """The column of the facets was read as one more group: "20 values left out" of a complete table."""
    rows = [(g, s, v + day, day) for day in (1, 2) for g in ("WT", "KO") for s in ("f", "m") for v in (1.0, 1.5, 2.0, 2.2, 3.0)]
    csv = str(tmp_path / "facets.csv")
    table = pd.DataFrame(rows, columns=["group", "sex", "value", "day"])
    (table if kind == "grouped" else table.drop(columns="sex")).to_csv(csv, index=False)
    out = M.add_data_plot(pyf, [], csv, kind=kind, facet="day")
    assert "added" in out and "DATA:" not in out, out
    table.loc[3, "value"] = None                        # one really missing is still told
    (table if kind == "grouped" else table.drop(columns="sex")).to_csv(csv, index=False)
    out = M.add_data_plot(pyf, [], csv, kind=kind, facet="day")
    assert "DATA:" in out and "not a number" not in out, out
