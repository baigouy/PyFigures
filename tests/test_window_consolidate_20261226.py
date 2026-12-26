"""The window's Save & Consolidate: a missing image is told and keeps its path, the channels of a merge join the
folder, and nothing already in the folder is lost (evaluation of 2026-12-26: only the MCP tool did so)."""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET

from PIL import Image
from qtpy.QtWidgets import QMessageBox

from pyfigures import mcp_server as M
from test_window_fixes_20261226 import _load, window      # noqa: F401 (fixture)


def _files(pyf):
    return [(e.text or "").strip('"') for e in ET.parse(pyf).getroot().iter("filename")]


def test_missing_files_are_told_and_nothing_is_deleted(qapp, window, tmp_path, monkeypatch):   # noqa: F811
    from pyfigures.gui import pfgui
    src = tmp_path / "in"
    src.mkdir()
    for n, c in (("red", 200), ("green", 90), ("lost", 30)):
        Image.new("L", (60, 40), c).save(src / f"{n}.png")
    pyf = str(src / "fig.pyf")
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X")
    M.add_image(pyf, [0], str(src / "red.png"))
    M.add_image(pyf, [0], str(src / "lost.png"))
    out = str(tmp_path / "out" / "bundle.pyf")
    os.makedirs(os.path.join(tmp_path, "out", "bundle.files", "other"))
    kept = tmp_path / "out" / "bundle.files" / "other" / "someone.png"
    kept.write_bytes(b"another figure's")

    told = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: told.append(a[1:3]) or QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(pfgui, "saveFileDialog", lambda *a, **k: out)
    w = window()
    _load(qapp, w, pyf)
    os.remove(src / "lost.png")
    told.clear()
    for _ in range(2):                                  # again onto itself
        w.save_and_consolidate()
        names = _files(out)
        inside = [n for n in names if "bundle.files" in n.replace("\\", "/")]
        assert len(inside) == 1 and inside[0].endswith("red.png") and os.path.isfile(inside[0])
        assert any(n.endswith("lost.png") and n not in inside for n in names)
        assert kept.read_bytes() == b"another figure's"
        assert any("not in the folder" in title and "lost.png" in text for title, text in told)
    assert w.current_file == out
    assert len([f for _b, _d, fs in os.walk(tmp_path / "out" / "bundle.files") for f in fs if f == "red.png"]) == 1
