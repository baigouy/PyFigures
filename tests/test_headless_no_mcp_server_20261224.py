"""An export runs in a hidden window of its own process. With "start the MCP server with
PyFigures" ticked, that window started the server too, and left it running (2026-12-24)."""
import numpy as np
import pytest


@pytest.fixture
def started(monkeypatch):
    import pyfigures.gui.mcp_server_dialog as D
    from pyfigures.gui.pfgui import EZFIG_GUI
    calls = []
    monkeypatch.setattr(D, "autostart_http_server", lambda: calls.append(1) and False)
    monkeypatch.setattr(EZFIG_GUI, "show_tips", lambda self: None)
    monkeypatch.delenv("PYFIGURES_NO_AI", raising=False)
    return calls


@pytest.fixture
def pyf(tmp_path):
    from batoolset.img import Img
    from pyfigures import mcp_server as M
    path = str(tmp_path / "f.pyf")
    M.create_figure(path, mode="groups", num_groups=1)
    tif = str(tmp_path / "a.tif")
    Img(np.full((60, 90), 90, np.uint8), dimensions="hw").save(tif)
    M.add_image(path, [0], tif)
    return path


def test_an_export_starts_no_server(qapp, started, pyf, tmp_path):
    from pyfigures.gui.render_headless import render_pyf
    out = tmp_path / "o.png"
    render_pyf(pyf, str(out), dpi=72)
    assert out.stat().st_size > 0
    assert started == []


def test_a_headless_edit_starts_no_server(qapp, started, pyf):
    from pyfigures.gui import headless_ops
    _app, gui = headless_ops._build_gui(pyf)
    try:
        assert started == []
    finally:
        headless_ops._release(gui)


def test_the_user_s_own_window_still_does(qapp, started):
    from pyfigures.gui.pfgui import EZFIG_GUI
    g = EZFIG_GUI()
    try:
        assert started == [1]
    finally:
        g._dirty = False
        g.close()
        g.deleteLater()
