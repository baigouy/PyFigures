"""Effect sizes in the caption, the paired test for the same animals with several values each,
survival / volcano / ROC data plots (user's features of 2026-12-24): what the user gets in the
saved figure, its caption, its record, its script, a recipe and the dialogs. The numbers
themselves are checked against published examples in staplot's tests."""
import contextlib
import io
import json
import os

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("staplot.series")

from pyfigures import mcp_server as M
from pyfigures import stats_legend
from pyfigures.assistant import plot_info
from pyfigures.mcp_tools import content as C
from pyfigures.mcp_tools.core import _load, _read_stats
from pyfigures.script_trust import is_generated, scripts_of


def _save(tmp_path, df, name="t.csv"):
    df.to_csv(tmp_path / name, index=False)
    return str(tmp_path / name)


@pytest.fixture
def pyf(tmp_path):
    p = str(tmp_path / "f.pyf")
    M.create_figure(p, mode="groups", num_groups=1)
    return p


def _script(pyf, i=-1):
    with open(pyf, encoding="utf-8") as f:
        return scripts_of(f.read())[i]


def _spec(pyf, i=-1):
    return plot_info.parse_data_plot(_script(pyf, i))


def _drawn(pyf, i=-1):
    from batoolset.drawings.shapes.image2d import Image2D
    return Image2D(custom_loading_script=_script(pyf, i)).img


def _run_code(pyf, i=-1):
    code = plot_info.data_plot_code(_spec(pyf, i))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(code[code.index("# --- 2."):], "part2", "exec"), {})
    return out.getvalue()


def _cells(tmp_path, groups=("before", "after"), animals=6):
    rng = np.random.default_rng(1)
    base = rng.normal(20, 6, animals)
    return _save(tmp_path, pd.DataFrame([(g, f"m{a}", base[a] + 1.5 * i + rng.normal(0, 0.6)) for i, g in enumerate(groups)
                                         for a in range(animals) for _ in range(5)], columns=["g", "animal", "v"]), "cells.csv")


def _trial(tmp_path):
    """Freireich 1963: log-rank chi2 = 16.79, medians 23 and 8 weeks."""
    mp, lost = [6, 6, 6, 7, 10, 13, 16, 22, 23], [6, 9, 10, 11, 17, 19, 20, 25, 32, 32, 34, 35]
    placebo = [1, 1, 2, 2, 3, 4, 4, 5, 5, 8, 8, 8, 8, 11, 11, 12, 12, 15, 17, 22, 23]
    rows = [("6-MP", t, 1) for t in mp] + [("6-MP", t, 0) for t in lost] + [("placebo", t, 1) for t in placebo]
    return _save(tmp_path, pd.DataFrame(rows, columns=["arm", "weeks", "relapse"]), "trial.csv")


def _ct(tmp_path):
    """Hanley & McNeil 1982: AUC 0.893, DeLong 95 % CI 0.833 to 0.953 (Stata's manual)."""
    rows = [(d, r) for d, counts in (("normal", (33, 6, 6, 11, 2)), ("abnormal", (3, 2, 2, 11, 33)))
            for r, n in enumerate(counts, 1) for _ in range(n)]
    return _save(tmp_path, pd.DataFrame(rows, columns=["disease", "rating"]), "ct.csv")


def _genes(tmp_path):
    fc = [3.0, 2.0, -2.0, 0.5, 0.1, 4.0]
    return _save(tmp_path, pd.DataFrame({"gene": list("ABCDEF"), "log2FC": fc, "padj": [1e-8, 1e-3, 1e-5, 1e-9, 0.7, 0.2]}),
                 "genes.csv")


# ---- effect sizes ---------------------------------------------------------------------
def _groups(tmp_path):
    rng = np.random.default_rng(2)
    return _save(tmp_path, pd.DataFrame([(g, v) for g, m in (("WT", 10), ("mutA", 12), ("mutB", 14))
                                         for v in m + rng.normal(0, 1, 8)], columns=["genotype", "area"]))


def test_effect_sizes_are_recorded_and_said_only_when_asked(pyf, tmp_path):
    csv = _groups(tmp_path)
    M.add_data_plot(pyf, [0], csv, kind="box", stats_mode="parametric", control="WT")
    before = M.caption_statistics(pyf)
    assert "Hedges" not in before and "effect_size=" not in _script(pyf)
    entry = _read_stats(pyf)[0]
    e = entry["comparisons"][0]["effect"]
    assert entry["omnibus"]["omega2"] > 0 and "Dunnett" in entry["effect_ci"] and len(e["g_ci"]) == 2
    assert not M.edit_data_plot(pyf, [0], 0, effect_size=True).startswith("ERROR")
    text = M.caption_statistics(pyf)
    assert f"mutA minus WT {e['difference']:.3g} [{e['difference_ci'][0]:.3g}, {e['difference_ci'][1]:.3g}]" in text
    assert f"Hedges' g = {e['g']:.3g} [" in text and "ω² = " in text and "Dunnett-adjusted" in text
    assert f"g = {e['g']:.3f} [" in _run_code(pyf)
    M.edit_data_plot(pyf, [0], 0, effect_size=False)
    assert M.caption_statistics(pyf) == before


def test_effect_sizes_have_the_units_of_the_plot(pyf, tmp_path):
    """Values as % of WT: the difference is in % too, in the record, the caption and the script."""
    csv = _groups(tmp_path)
    M.add_data_plot(pyf, [0], csv, kind="bar", stats_mode="parametric", normalize="WT", effect_size=True, order=["WT", "mutA"])
    df = pd.read_csv(csv)
    means = df.groupby("genotype").area.mean()
    diff = 100 * (means["mutA"] / means["WT"] - 1)
    assert _read_stats(pyf)[0]["comparisons"][0]["effect"]["difference"] == pytest.approx(diff)
    assert f"mutA minus WT {diff:.3g} [" in M.caption_statistics(pyf) and f"mutA - WT: {diff:.4g} [" in _run_code(pyf)
    M.edit_data_plot(pyf, [0], 0, normalize="")
    assert _read_stats(pyf)[0]["comparisons"][0]["effect"]["difference"] == pytest.approx(means["mutA"] - means["WT"])


def test_effect_sizes_of_two_factor_plots_facets_and_scatter(pyf, tmp_path):
    rng = np.random.default_rng(3)
    csv = _save(tmp_path, pd.DataFrame([(g, s, v) for g in ("WT", "KO") for s in ("F", "M")
                                        for v in rng.normal(5 + 2 * (g == "KO"), 1, 6)], columns=["genotype", "sex", "area"]))
    M.add_data_plot(pyf, [0], csv, kind="grouped", effect_size=True)
    M.add_data_plot(pyf, [0], csv, kind="split_violin", effect_size=True)
    M.add_data_plot(pyf, [0], csv, kind="box", columns=["genotype", "area"], facet="sex", effect_size=True)
    x = rng.normal(0, 1, 20)
    M.add_data_plot(pyf, [0], _save(tmp_path, pd.DataFrame({"x": x, "y": x + rng.normal(0, 1, 20)}), "xy.csv"),
                    kind="scatter", effect_size=True)
    said = [stats_legend.panel_sentence("", _spec(pyf, i))[0] for i in range(4)]
    assert "partial ω² = " in said[0] and "F: KO minus WT " in said[0]
    assert "Hedges' g" in said[1] and "sex = F: KO minus WT " in said[2]
    assert "(95% CI [" in said[3]
    assert M.add_data_plot(pyf, [0], csv, kind="histogram", columns=["area", "area"], effect_size=True).startswith("ERROR")


# ---- the same animals in every group ----------------------------------------------------
def test_paired_test_of_animals_with_several_values(pyf, tmp_path):
    from staplot import api
    csv, kw = _cells(tmp_path), {"columns": ["g", "v"], "subject": "animal"}
    said = M.add_data_plot(pyf, [0], csv, kind="box", **kw)
    assert "paired=True" in said and _read_stats(pyf)[0]["test"] != "Paired t-test"       # told, never automatic
    assert not M.edit_data_plot(pyf, [0], 0, paired=True).startswith("ERROR")
    spec, script = _spec(pyf), _script(pyf)
    assert spec["paired"] is True and is_generated(script)                              # reopened without a question
    from scipy import stats
    means = pd.read_csv(csv).groupby(["animal", "g"]).v.mean().unstack()
    p = stats.ttest_rel(means.before, means.after).pvalue
    entry = _read_stats(pyf)[0]
    assert entry["test"] == "Paired t-test" and entry["comparisons"][0]["p"] == pytest.approx(p)
    assert plot_info.plot_statistics(spec)["comparisons"][0]["p"] == pytest.approx(p)
    text = M.caption_statistics(pyf)
    assert "n = 6 (animal)" in text and "paired t-test" in text and "60 values" in text
    assert "6 subjects" in _run_code(pyf) and f"{p:.6g}"[:7] in _run_code(pyf)
    assert sum(api.plot_part(a) == "pair_lines" for a in _drawn(pyf).findobj()) == 6
    # without its subjects there is nothing to pair
    assert "paired True -> None" in M.edit_data_plot(pyf, [0], 0, subject="")
    assert _read_stats(pyf)[0]["test"] != "Paired t-test"


def test_a_paired_test_that_cannot_be_made_is_refused(pyf, tmp_path):
    csv = _cells(tmp_path)
    df = pd.read_csv(csv)
    assert "needs subject" in M.add_data_plot(pyf, [0], csv, kind="box", columns=["g", "v"], paired=True)
    other = _save(tmp_path, df.assign(animal=df.g + df.animal), "other.csv")
    said = M.add_data_plot(pyf, [0], other, kind="box", columns=["g", "v"], subject="animal", paired=True)
    assert said.startswith("ERROR") and "nothing was added" in said and "3 subjects" in said
    assert M.add_data_plot(pyf, [0], csv, kind="scatter", paired=True).startswith("ERROR")
    _t, root = _load(pyf)
    assert not list(root.iter("Image2D"))


# ---- survival, volcano, ROC -------------------------------------------------------------
def test_a_survival_plot_from_the_table_to_the_exported_figure(pyf, tmp_path):
    csv = _trial(tmp_path)
    said = M.add_data_plot(pyf, [0], csv, kind="survival", risk_table=True, rename={"6-MP": "drug"},
                           colors={"placebo": "red"})
    assert not said.startswith("ERROR") and "Log-rank test, p=4.17e-05" in said, said
    assert is_generated(_script(pyf))
    ax = _drawn(pyf).axes[0]
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["drug", "placebo"]
    assert "At risk\ndrug\nplacebo" in [t.get_text() for t in ax.texts]
    text = M.caption_statistics(pyf)
    assert "drug: n = 21, 9 events, median 23; placebo: n = 21, 21 events, median 8" in text
    assert "χ² = 16.8, df = 1), p < 0.0001" in text and "*p" not in text                  # no stars on it
    assert "chi2(1) = 16.793" in _run_code(pyf)
    ledger = json.loads(M.export_adjustment_ledger(pyf))
    assert "Log-rank test" in ledger["statistics_methods_paragraph"]
    out = str(tmp_path / "f.png")
    M.export_figure(pyf, out, dpi=150)
    from PIL import Image
    pixels = np.asarray(Image.open(out).convert("RGB")).reshape(-1, 3).astype(int)
    assert ((pixels[:, 0] > 200) & (pixels[:, 1] < 90) & (pixels[:, 2] < 90)).sum() > 100      # the red curve


def test_volcano_and_roc_plots(pyf, tmp_path):
    said = M.add_data_plot(pyf, [0], _genes(tmp_path), kind="volcano")
    assert "2 up, 1 down of 6" in said, said
    assert sorted(t.get_text() for t in _drawn(pyf).axes[0].texts) == ["A", "B", "C"]
    assert "Up: 2, Down: 1 (|log2FC| ≥ 1 and padj ≤ 0.05" in M.caption_statistics(pyf)
    M.edit_data_plot(pyf, [0], 0, p_threshold=1e-4, point_labels=["D"])
    assert _read_stats(pyf)[0]["up"] == 1 and "Up: 1, Down: 1" in M.caption_statistics(pyf)
    assert "up: 1  down: 1" in _run_code(pyf)
    assert [t.get_text() for t in _drawn(pyf).axes[0].texts] == ["D"]
    assert "no feature named" in M.edit_data_plot(pyf, [0], 0, point_labels=["Z"])
    assert not M.edit_data_plot(pyf, [0], 0, point_labels="none").startswith("ERROR") and not _drawn(pyf).axes[0].texts

    csv = _ct(tmp_path)
    assert "control='normal'" in M.add_data_plot(pyf, [0], csv, kind="roc")             # which class is negative?
    assert "AUC 0.893" in M.add_data_plot(pyf, [0], csv, kind="roc", control="normal")
    text = stats_legend.panel_sentence("", _spec(pyf))[0]
    assert "AUC = 0.893 (95% CI 0.833 to 0.953, DeLong)" in text and "51 (disease: abnormal) and 58 (normal)" in text
    assert "AUC = 0.893, 95% CI 0.833 to 0.953" in _run_code(pyf)


def test_tables_that_do_not_fit_leave_the_figure_as_it_was(pyf, tmp_path):
    csv = _groups(tmp_path)
    M.add_data_plot(pyf, [0], csv, kind="box", control="WT", order=["WT", "mutA"])
    before = open(pyf, encoding="utf-8").read()
    for kind in ("survival", "volcano", "roc"):
        said = M.edit_data_plot(pyf, [0], 0, kind=kind)
        assert said.startswith("ERROR") and "Nothing was changed" in said, said
        assert M.add_data_plot(pyf, [0], csv, kind=kind).startswith("ERROR")
    for wrong in ({"risk_table": True}, {"fc_threshold": 2}, {"point_labels": 3}):
        assert M.edit_data_plot(pyf, [0], 0, **wrong).startswith("ERROR")
    assert open(pyf, encoding="utf-8").read() == before


def test_another_kind_leaves_the_former_groups_behind(pyf, tmp_path):
    csv = _trial(tmp_path)
    M.add_data_plot(pyf, [0], csv, kind="survival", rename={"6-MP": "drug"}, control="placebo", risk_table=True,
                    colors={"placebo": "red"}, order=["placebo", "6-MP"])
    said = M.edit_data_plot(pyf, [0], 0, kind="bar", columns=["arm", "weeks"])
    assert not said.startswith("ERROR"), said
    spec = _spec(pyf)
    assert not any(spec.get(k) for k in ("rename", "control", "risk_table", "order", "colors"))
    assert [t.get_text() for t in _drawn(pyf).axes[0].get_xticklabels()] == ["6-MP", "placebo"]


def test_facets_and_whole_figure_colours(pyf, tmp_path):
    csv = _trial(tmp_path)
    df = pd.read_csv(csv)
    df["sex"] = np.where(np.arange(len(df)) % 2, "M", "F")
    df.to_csv(csv, index=False)
    said = M.add_data_plot(pyf, [0], csv, kind="survival", columns=["arm", "weeks", "relapse"], facet="sex")
    assert "2 facets" in said, said
    text = M.caption_statistics(pyf)
    assert "sex = F: Kaplan-Meier" in text and "sex = M: Kaplan-Meier" in text
    assert len(_drawn(pyf).axes) == 2 and is_generated(_script(pyf))
    M.set_figure_colors(pyf, ["magenta", "green"])
    from matplotlib.colors import to_hex
    assert to_hex(_drawn(pyf).axes[0].lines[0].get_color()) == "#ff40ff"      # the figure's magenta


def test_the_kinds_are_listed_for_the_model():
    from staplot import api
    from staplot.ui import plot_editor
    assert tuple(C._DATA_PLOT_KINDS) == api.PLOT_KINDS == plot_editor.PLOT_KINDS
    assert set(plot_info.PLOT_KINDS) == set(api.PLOT_KINDS)
    told = M.list_data_plot_kinds()
    for word in ("survival", "volcano", "roc", "risk_table", "paired=True", "effect_size=True"):
        assert word in told


# ---- recipes ------------------------------------------------------------------------------
def test_recipes_take_the_same_options(tmp_path):
    from pyfigures import recipe as R
    _cells(tmp_path), _trial(tmp_path), _genes(tmp_path), _ct(tmp_path)
    path = tmp_path / "r.json"
    path.write_text(json.dumps({"output": "r.pyf", "rows": [[
        {"plot": "cells.csv", "kind": "bar", "columns": ["g", "v"], "subject": "animal", "paired": True, "effect_size": True},
        {"plot": "trial.csv", "kind": "survival", "risk_table": True}],
        [{"plot": "genes.csv", "kind": "volcano", "fc_threshold": 2.5, "p_threshold": 0.01, "point_labels": 1},
         {"plot": "ct.csv", "kind": "roc", "control": "normal"}]]}), encoding="utf-8")
    res = R.build_figure_from_recipe(str(path))
    assert res["plots"] == 4 and not [w for w in res["warnings"] if "ERROR" in w], res
    text = M.caption_statistics(res["output"])
    for word in ("paired t-test", "Hedges' g_z", "log-rank", "Up: 1, Down: 0", "AUC = 0.893"):
        assert word in text, text


# ---- the dialogs -----------------------------------------------------------------------------
@pytest.fixture
def gui(qapp, monkeypatch, tmp_path):
    from qtpy.QtWidgets import QMessageBox
    from pyfigures.gui import pfgui
    monkeypatch.setattr(pfgui.EZFIG_GUI, "show_tips", lambda self: None)
    said = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: said.append(a[2])))
    p = str(tmp_path / "g.pyf")
    M.create_figure(p, mode="canvas")
    g = pfgui.EZFIG_GUI()
    g.reload_state(p, append=False)
    g.said = said
    yield g
    g._dirty = False
    g.close()
    g.deleteLater()


def _answer(monkeypatch, fill):
    from qtpy.QtWidgets import QDialog
    from pyfigures.gui import pfgui

    class Dialog:
        def __init__(self, *a, main_widget=None, **k):
            fill(main_widget)

        def exec_(self):
            return QDialog.Accepted
    monkeypatch.setattr(pfgui, "CustomDialog", Dialog)


def _panels(gui):
    from batoolset.drawings.shapes.image2d import Image2D
    return [s for s in gui.paint.EZFIG_panel.shapes_to_draw if isinstance(s, Image2D)]


def _options(frame):
    from pyfigures.gui.plot_statistics_options import PlotStatisticsOptions
    return frame.findChild(PlotStatisticsOptions)


def test_the_dialog_finds_the_columns_of_a_survival_table(gui, monkeypatch, tmp_path):
    df = pd.read_csv(_trial(tmp_path))
    csv = _save(tmp_path, df.assign(cage=1)[["cage", "relapse", "arm", "weeks"]], "wide.csv")

    def fill(frame):
        o = _options(frame)
        o._kind_combo.setCurrentText("survival")
        assert [c.currentText() for c in o.roles[1:]] == ["weeks", "relapse"]
        o.roles[0].setCurrentText("arm")
        assert not o.risk_table.isHidden() and o.negative.isHidden() and o._animals.isHidden()
        o.risk_table.setChecked(True)
    _answer(monkeypatch, fill)
    gui.add_data_plot_action(path=csv)
    assert not gui.said, gui.said
    spec = plot_info.parse_data_plot(_panels(gui)[-1].custom_loading_script)
    assert (spec["kind"], spec["columns"], spec["risk_table"]) == ("survival", ["arm", "weeks", "relapse"], True)


@pytest.mark.parametrize("dropped", [False, True])
def test_the_dialog_asks_for_the_paired_test(gui, monkeypatch, tmp_path, dropped):
    csv = _cells(tmp_path)

    def fill(frame):
        from qtpy.QtWidgets import QComboBox
        combos = frame.findChildren(QComboBox)
        for first, text in (("x: whole table", "g"), ("value: -", "v")):
            next(c for c in combos if c.count() and c.itemText(0) == first).setCurrentText(text)
        o = _options(frame)
        o._kind_combo.setCurrentText("box")
        assert not o.same_subjects.isEnabled()
        o.subject.setCurrentText("animal")
        o.same_subjects.setChecked(True)
        o.effect_size.setChecked(True)
    _answer(monkeypatch, fill)
    panel = gui.add_data_plot_action(path=csv, as_panel=dropped)
    assert not gui.said, gui.said
    script = panel.custom_loading_script if dropped else _panels(gui)[-1].custom_loading_script
    spec = plot_info.parse_data_plot(script)
    assert spec["subject"] == "animal" and spec["paired"] and spec["effect_size"]
    if dropped:
        assert gui._pending_plot_stats[id(panel)][1]["test"] == "Paired t-test"


def test_plot_settings_change_them_and_undo_brings_them_back(gui, qapp, monkeypatch, tmp_path):
    import gui_e2e_harness as H
    from qtpy.QtWidgets import QCheckBox, QLineEdit
    p = str(tmp_path / "g.pyf")
    M.add_data_plot(p, [], _cells(tmp_path), kind="box", columns=["g", "v"])
    H.load(qapp, gui, p)

    def fill(frame):
        next(e for e in frame.findChildren(QLineEdit) if e.placeholderText() == "a column, e.g. animal").setText("animal")
        for c in frame.findChildren(QCheckBox):
            if c.text().startswith(("The same animals", "Effect sizes")):
                c.setChecked(True)
    _answer(monkeypatch, fill)
    before = _panels(gui)[-1].custom_loading_script
    assert gui.edit_data_plot_dialog(_panels(gui)[-1]) == {"subject": "animal", "paired": True, "effect_size": True}
    assert "paired=True" in _panels(gui)[-1].custom_loading_script
    gui.undo()
    assert _panels(gui)[-1].custom_loading_script == before


def test_columns_are_guessed_by_name():
    from pyfigures.gui.plot_statistics_options import guess_columns
    assert guess_columns("volcano", ["gene_name", "baseMean", "log2FoldChange", "pvalue", "padj"]) == \
        ["gene_name", "log2FoldChange", "padj"]
    assert guess_columns("survival", ["genotype", "days", "dead"]) == ["genotype", "days", "dead"]
    assert guess_columns("roc", ["x", "y"]) == [None, None]
