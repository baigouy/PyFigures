"""update_latex_panels(force=True) deleted a panel's compiled PDF before
recompiling it: when LaTeX then failed (a missing package, no LaTeX) the panel
lost its picture (review 2026-12-17). LaTeX is not run here: the compile step
is a stand-in."""
from __future__ import annotations

import json
import os

import numpy as np
import pytest

from pyfigures import latex_document as LD
from pyfigures import mcp_server as M


@pytest.fixture
def figure(tmp_path, monkeypatch):
    """A figure whose one panel stands for a compiled .tex document."""
    from batoolset.img import Img
    pyf = str(tmp_path / "fig.pyf")
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X")
    panel = str(tmp_path / "doc_part.png")
    Img((np.random.default_rng(1).random((30, 40)) * 255).astype(np.uint8), dimensions="hw").save(panel)
    assert "ERROR" not in M.add_image(pyf, [0], panel)
    tex = tmp_path / "doc.tex"
    tex.write_text("\\documentclass{article}\\begin{document}x\\end{document}", encoding="utf-8")
    monkeypatch.setattr(LD, "source_of", lambda fn: str(tex) if fn.endswith("doc_part.png") else None)
    monkeypatch.setattr(LD, "part_of", lambda fn: None)
    monkeypatch.setattr(LD, "document_pdf_path", lambda pyf_path, src, part=None: panel)
    return pyf, panel


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def test_a_failed_recompile_keeps_the_panel_picture(figure, monkeypatch):
    pyf, panel = figure
    before = _bytes(panel)

    def latex_fails(pyf_path, tex_path, part=None):
        raise ValueError("LaTeX Error: File `missing.sty' not found")
    monkeypatch.setattr(LD, "make_document_panel", latex_fails)
    out = json.loads(M.update_latex_panels(pyf, force=True))
    assert out["updated"] == [] and "missing.sty" in out["failed"][0]["error"]
    assert os.path.isfile(panel) and _bytes(panel) == before, "the panel lost its picture"
    assert not os.path.exists(panel + ".previous")


def test_a_timeout_is_reported_not_raised(figure, monkeypatch):
    import subprocess
    pyf, panel = figure

    def too_slow(pyf_path, tex_path, part=None):
        raise subprocess.TimeoutExpired("pdflatex", 600)
    monkeypatch.setattr(LD, "make_document_panel", too_slow)
    out = json.loads(M.update_latex_panels(pyf, force=True))
    assert out["failed"] and os.path.isfile(panel)


def test_a_successful_recompile_replaces_it(figure, monkeypatch, tmp_path):
    pyf, panel = figure

    def compiled(pyf_path, tex_path, part=None):
        assert not os.path.exists(panel)          # moved aside: really recompiled
        with open(panel, "wb") as f:
            f.write(_bytes(panel + ".previous"))
        return panel
    monkeypatch.setattr(LD, "make_document_panel", compiled)
    out = json.loads(M.update_latex_panels(pyf, force=True))
    assert len(out["updated"]) == 1 and not out["failed"]
    assert os.path.isfile(panel) and not os.path.exists(panel + ".previous")
