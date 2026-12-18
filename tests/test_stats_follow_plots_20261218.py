"""The statistics record (<figure>.stats.json) and the Methods text follow the
data plots: only add_data_plot wrote it, so after edit_data_plot (another test
mode, stats off) or remove_image the Methods text still named the old test;
faceted plots were left out of it; and p = 0.0496 read "p = 0.05" beside a star
(review 2026-12-17)."""
from __future__ import annotations

import csv
import json
import os

import numpy as np
import pytest

pytest.importorskip("staplot")

from pyfigures import mcp_server as M  # noqa: E402


def _wide_csv(path, columns):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(list(columns))
        for row in zip(*columns.values()):
            w.writerow(row)
    return str(path)


@pytest.fixture
def plotted(tmp_path):
    rng = np.random.default_rng(4)
    table = _wide_csv(tmp_path / "counts.csv",
                      {"WT": rng.normal(10, 1, 12).round(3), "KO": rng.normal(15, 1, 12).round(3),
                       "HET": rng.normal(12, 1, 12).round(3)})
    pyf = str(tmp_path / "fig.pyf")
    M.create_figure(pyf, mode="canvas")
    out = M.add_data_plot(pyf, [], table, kind="bar", label="D", stats_mode="parametric")
    assert "ERROR" not in out, out
    return pyf


def _methods(pyf):
    return json.loads(M.export_adjustment_ledger(pyf))["statistics_methods_paragraph"]


def _record(pyf):
    with open(os.path.splitext(pyf)[0] + ".stats.json", encoding="utf-8") as f:
        return json.load(f)


def test_the_methods_text_follows_an_edit_of_the_test_mode(plotted):
    before = _methods(plotted)
    assert "ANOVA" in before, before
    out = M.edit_data_plot(plotted, [], 0, stats_mode="nonparametric")
    assert "ERROR" not in out, out
    after = _methods(plotted)
    assert "Kruskal" in after and "ANOVA" not in after, after
    assert len([e for e in _record(plotted) if e["source"] == "data_plot"]) == 1


def test_stats_off_leaves_the_methods_text(plotted):
    M.edit_data_plot(plotted, [], 0, annotate_stats=False)
    assert _methods(plotted) == ""
    assert not [e for e in _record(plotted) if e["source"] == "data_plot"]


def test_a_removed_plot_leaves_the_methods_text(plotted):
    assert M.remove_image(plotted, [], 0).startswith("Removed")
    assert _methods(plotted) == ""
    assert _record(plotted) == []


def test_a_plot_removed_elsewhere_is_left_out_when_reading(plotted):
    """Removed in the GUI (or the file edited): the record is filtered as it is read."""
    from pyfigures.mcp_tools.core import _current_stats, _load, _save
    tree, root = _load(plotted)
    for parent in root.iter():
        for child in [c for c in parent if c.tag == "Image2D"]:
            parent.remove(child)
    _save(tree, plotted)
    assert _current_stats(plotted) == [] and _methods(plotted) == ""


def test_a_faceted_plot_is_in_the_methods_text(tmp_path):
    rows = [("genotype", "area", "day")]
    rng = np.random.default_rng(7)
    for day in ("d1", "d2"):
        for g, mu in (("WT", 10), ("KO", 14)):
            rows += [(g, round(float(v), 3), day) for v in rng.normal(mu, 1, 8)]
    table = str(tmp_path / "tidy.csv")
    with open(table, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    pyf = str(tmp_path / "fig.pyf")
    M.create_figure(pyf, mode="canvas")
    out = M.add_data_plot(pyf, [], table, kind="box", columns=["genotype", "area"], facet="day")
    assert "ERROR" not in out, out
    text = _methods(pyf)
    assert "(day = d1)" in text and "(day = d2)" in text, text


@pytest.mark.parametrize("p,shown", [(0.0496, "p = 0.0496"), (0.051, "p = 0.05"), (0.00996, "p = 0.00996"),
                                     (0.03, "p = 0.03"), (0.2, "p = 0.2"), (0.004, "p = 0.004"),
                                     (0.00005, "p < 0.0001"), (None, "p = n/a")])
def test_p_values_are_never_rounded_onto_a_star_threshold(p, shown):
    from pyfigures.stats_legend import _p
    assert _p(p) == shown
