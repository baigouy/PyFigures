"""One script question for every way of opening a figure, and fewer questions
(review 2026-12-17; user 2026-12-18: "security should be there but should not
make it too painful"):
- reload_state(path) (figure library, procedures, reloads) built the objects, and so
  ran the panels' scripts, without asking;
- every figure with a data plot asked, since a plot is a script: PyFigures' own
  plot / table scripts are now recognised and never ask, unless their row filter
  was turned into code;
- a script accepted once, or already running in the window, is not asked again.

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import csv
import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from qtpy.QtWidgets import QMessageBox  # noqa: E402

from pyfigures import mcp_server as M  # noqa: E402
from pyfigures import script_trust  # noqa: E402
from test_dnd_main_editor import ui, files, canvas_fig, _all_images, _wait  # noqa: E402,F401


@pytest.fixture
def asked(monkeypatch):
    """Answer the script question with st['answer']; count the questions."""
    st = {"answer": QMessageBox.No, "n": 0}

    def warning(*a, **k):
        if len(a) > 1 and a[1] == "Security Warning":
            st["n"] += 1
            return st["answer"]
        return QMessageBox.Yes
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(warning))
    return st


def _scripted(tmp_path, marker):
    pyf = str(tmp_path / "scripted.pyf")
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X")
    code = (f"open({str(marker)!r}, 'w').close()\n"
            "import numpy as np\nself.img = np.zeros((20, 30), np.uint8)\n")
    assert "ERROR" not in M.add_scripted_image(pyf, [0], code)
    if marker.exists():
        marker.unlink()                  # add_scripted_image itself runs the script once
    return pyf


def _plotted(tmp_path, where=None):
    pytest.importorskip("staplot")
    table = str(tmp_path / "t.csv")
    rng = np.random.default_rng(3)
    with open(table, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["WT", "KO"])
        w.writerows(zip(rng.normal(10, 1, 8).round(3), rng.normal(14, 1, 8).round(3)))
    pyf = str(tmp_path / "plot.pyf")
    M.create_figure(pyf, mode="canvas")
    assert "ERROR" not in M.add_data_plot(pyf, [], table, kind="bar")
    return pyf


def test_reload_state_asks_before_running_a_script(canvas_fig, asked, tmp_path):
    g, _e = canvas_fig
    marker = tmp_path / "ran.txt"
    pyf = _scripted(tmp_path, marker)
    before = len(_all_images(g))
    assert g.reload_state(pyf, append=False) is False          # No: nothing built, nothing run
    assert asked["n"] == 1 and not marker.exists() and len(_all_images(g)) == before
    asked["answer"] = QMessageBox.Yes
    g.reload_state(pyf, append=False)
    assert asked["n"] == 2 and marker.exists()
    marker.unlink()
    g.reload_state(pyf, append=False)                          # accepted: not asked again
    assert asked["n"] == 2 and marker.exists()


def test_pyfigures_own_plots_never_ask(canvas_fig, asked, tmp_path):
    g, _e = canvas_fig
    pyf = _plotted(tmp_path)
    assert script_trust.untrusted(open(pyf, encoding="utf-8").read()) == []
    g.reload_state(pyf, append=False)
    assert asked["n"] == 0


def test_a_plot_whose_filter_became_code_asks(tmp_path):
    pyf = _plotted(tmp_path)
    xml = open(pyf, encoding="utf-8").read()
    [script] = script_trust.scripts_of(xml)
    assert script_trust.is_generated(script)
    import json
    from pyfigures.assistant.plot_info import parse_data_plot
    from pyfigures.script_trust import _regenerated_data_plot
    spec = parse_data_plot(script)
    assert spec and _regenerated_data_plot(script)
    tampered = script.replace("_api.table_from_csv(_csv", "_api.table_from_csv(_csv, where=" +
                              json.dumps("__import__('os').getcwd() == ''"), 1)
    assert tampered != script and not script_trust.is_generated(tampered)


def test_table_and_seaborn_panels_are_recognised(tmp_path):
    """Their settings are written twice (sorted header, body in its own order)."""
    pytest.importorskip("staplot")
    table = tmp_path / "t.csv"
    table.write_text("genotype,area_um2,day\nWT,1,1\nWT,2,1\nKO,3,7\nKO,4,7\n", encoding="utf-8")
    pyf = str(tmp_path / "f.pyf")
    M.create_figure(pyf, mode="canvas")
    assert "ERROR" not in M.add_table_panel(pyf, [], str(table), by=["genotype"], value="area_um2",
                                            where="day == 7")
    assert "ERROR" not in M.add_seaborn_plot(pyf, [], str(table), "catplot", kind="box",
                                             x="genotype", y="area_um2")
    scripts = script_trust.scripts_of(open(pyf, encoding="utf-8").read())
    assert len(scripts) == 2 and all(script_trust.is_generated(s) for s in scripts)
    tampered = scripts[0].replace("'day == 7'", "'__import__(\"os\").getcwd() == \"\"'")
    assert tampered != scripts[0] and not script_trust.is_generated(tampered)


def test_an_edited_generated_script_asks(tmp_path):
    pyf = _plotted(tmp_path)
    [script] = script_trust.scripts_of(open(pyf, encoding="utf-8").read())
    assert not script_trust.is_generated(script + "\nimport os\n")


def test_scripts_running_in_the_window_are_not_asked_again(canvas_fig, asked, tmp_path):
    g, _e = canvas_fig
    marker = tmp_path / "ran.txt"
    pyf = _scripted(tmp_path, marker)
    asked["answer"] = QMessageBox.Yes
    g.reload_state(pyf, append=False)
    script_trust.forget_all()                                   # e.g. a new session...
    state = str(tmp_path / "state.pyf")
    g._save_state_to_file(state)                                # ...the window saves its state
    g.reload_state(state, append=False)                         # (undo, recovery copy)
    assert asked["n"] == 1
