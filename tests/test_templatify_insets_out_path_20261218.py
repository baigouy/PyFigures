"""templatify_figure (MCP) mirrors the GUI's Convert figure to template: insets
are removed (they were turned into template slots), and the template can be
written elsewhere (out_path) so the finished figure is kept; the reply says
when the figure itself was converted (review 2026-12-17)."""
from __future__ import annotations

import os

import numpy as np
import pytest

from pyfigures import mcp_server as M
from pyfigures.mcp_tools.core import _load, _decode


@pytest.fixture
def figure(tmp_path):
    from batoolset.img import Img
    pyf = str(tmp_path / "fig.pyf")
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X")
    for name in "ab":
        p = str(tmp_path / f"{name}.tif")
        Img((np.random.default_rng(ord(name)).random((60, 80)) * 255).astype(np.uint8),
            dimensions="hw").save(p)
        assert "ERROR" not in M.add_image(pyf, [0], p)
    out = M.add_zoom_callout(pyf, [0], 0, 10, 10, 20, 20, parent_width=80, parent_height=60)
    assert "ERROR" not in out, out
    return pyf


def _filenames(pyf):
    _, root = _load(pyf)
    return [_decode(i.findtext("filename")) for i in root.iter("Image2D")]


def _insets(pyf):
    _, root = _load(pyf)
    return sum(1 for a in root.iter("annotations") for c in a if c.tag == "Image2D")


def test_insets_are_removed_not_turned_into_slots(figure):
    assert _insets(figure) == 1
    msg = M.templatify_figure(figure)
    assert "Converted 2 panel(s)" in msg and "1 inset(s) removed" in msg
    assert "itself was converted" in msg
    assert _insets(figure) == 0
    assert _filenames(figure) == ["@template@", "@template@"]


def test_out_path_keeps_the_figure(figure, tmp_path):
    before = open(figure, encoding="utf-8").read()
    out = str(tmp_path / "template.pyf")
    msg = M.templatify_figure(figure, out_path=out)
    assert "is unchanged" in msg and "ERROR" not in msg
    assert open(figure, encoding="utf-8").read() == before
    assert _filenames(out) == ["@template@", "@template@"]


def test_out_path_must_be_a_pyf_and_not_the_figure(figure, tmp_path):
    assert M.templatify_figure(figure, out_path=str(tmp_path / "t.txt")).startswith("ERROR")
    assert M.templatify_figure(figure, out_path=figure).startswith("ERROR")
