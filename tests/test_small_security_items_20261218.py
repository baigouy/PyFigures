"""Smaller items of the security review (2026-12-17):
- the model cannot see or drive the web-chat dock or a widget marked private;
- data_plot_code never overwrites an existing .py;
- LaTeX runs with -no-shell-escape, and a LaTeX timeout is the documented ValueError;
- the no-AI build never autostarts the MCP HTTP server.
No LaTeX, server or model is run."""
from __future__ import annotations

import os
import subprocess

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")


def test_private_widgets_are_out_of_the_models_reach(qapp):
    from qtpy.QtWidgets import QDockWidget, QLineEdit, QWidget
    from pyfigures.assistant.native_gui import NativeGUI
    gui = NativeGUI(session=None)
    dock = QDockWidget()
    dock.setObjectName("web_chat_dock")
    inside = QLineEdit(dock)
    private = QWidget()
    private.setProperty("pyfigures_private", True)
    field = QLineEdit(private)
    ordinary = QLineEdit()
    assert gui.excluded(inside) and gui.excluded(field)
    assert not gui.excluded(ordinary)


def test_data_plot_code_never_overwrites_a_py(tmp_path, monkeypatch):
    from pyfigures.mcp_tools import content as C
    mine = tmp_path / "analysis.py"
    mine.write_text("# my analysis\n", encoding="utf-8")
    # a stand-in figure holding one plot panel: only the writing is under test
    monkeypatch.setattr(C, "_load", lambda p: (None, None))
    import xml.etree.ElementTree as ET
    img = ET.Element("Image2D")
    monkeypatch.setattr(C, "_get_container", lambda root, gp, **k: ([img], None))
    monkeypatch.setattr(C, "plot_panel_code", lambda script: "print('plot')\n")
    monkeypatch.setattr(C, "_decode_text", lambda v: "script")
    out = C.data_plot_code("f.pyf", [], 0, out_path=str(mine))
    assert out.startswith("ERROR") and mine.read_text(encoding="utf-8") == "# my analysis\n"
    new = tmp_path / "plot.py"
    assert C.data_plot_code("f.pyf", [], 0, out_path=str(new)).startswith("Saved to")
    assert new.read_text(encoding="utf-8") == "print('plot')\n"


def test_latex_runs_without_shell_escape_and_a_timeout_is_a_value_error(tmp_path, monkeypatch):
    from pyfigures import equations, latex_document as LD
    monkeypatch.setattr(equations, "find_tex_tool", lambda name: "pdflatex")
    seen = []

    def run(cmd, **kw):
        seen.append(cmd)
        raise subprocess.TimeoutExpired(cmd, 600)
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(ValueError, match="10 minutes"):
        LD.compile_text(r"\documentclass{article}\begin{document}x\end{document}",
                        str(tmp_path / "out.pdf"), str(tmp_path))
    assert seen and "-no-shell-escape" in seen[0]


def test_the_no_ai_build_never_autostarts_the_mcp_server(qapp, monkeypatch):
    import pyfigures.gui.mcp_server_dialog as D
    started = []
    monkeypatch.setattr(D, "autostart_http_server", lambda: started.append(1) or True)
    monkeypatch.setenv("PYFIGURES_NO_AI", "1")
    from pyfigures.gui.pfgui import EZFIG_GUI
    EZFIG_GUI.show_tips = lambda self: None
    g = EZFIG_GUI()
    try:
        assert started == [] and g._started_mcp_http is False
    finally:
        g._dirty = False
        g.close()
        g.deleteLater()
