"""write_xml replaced any existing file that was not XML (a script, notes, a
table) and wrote any new path; get_xml returned any readable text file;
consolidate_figure(fig, out_pyf=fig) replaced the figure itself
(review 2026-12-17)."""
from __future__ import annotations

import os

import pytest

from pyfigures import mcp_server as M


@pytest.fixture
def pyf(tmp_path):
    p = str(tmp_path / "fig.pyf")
    M.create_figure(p, mode="groups", num_groups=1, orientation="X")
    return p


def test_write_xml_refuses_to_replace_a_file_that_is_not_xml(pyf, tmp_path):
    script = tmp_path / "analysis.py"
    script.write_text("print('my analysis')\n", encoding="utf-8")
    out = M.write_xml(str(script), "<list/>")
    assert out.startswith("ERROR") and "not written" in out.lower()
    assert script.read_text(encoding="utf-8") == "print('my analysis')\n"


def test_write_xml_refuses_a_new_file_that_is_not_a_pyf(tmp_path):
    out = M.write_xml(str(tmp_path / "notes.txt"), "<list/>")
    assert out.startswith("ERROR") and not (tmp_path / "notes.txt").exists()


def test_write_xml_still_writes_a_figure(pyf, tmp_path):
    xml = M.get_xml(pyf)
    assert not xml.startswith("ERROR")
    assert M.write_xml(pyf, xml).startswith("Written")
    assert M.write_xml(str(tmp_path / "new.pyf"), xml).startswith("Written")


def test_get_xml_refuses_a_file_that_is_not_xml(tmp_path):
    secret = tmp_path / "notes.txt"
    secret.write_text("not for the model", encoding="utf-8")
    out = M.get_xml(str(secret))
    assert out.startswith("ERROR") and "not for the model" not in out


def test_consolidating_in_place_is_still_allowed(pyf):
    """Consolidating into the figure itself is a feature (recipe consolidate: true,
    File > Save And Consolidate): the images are copied beside it and the figure
    points at them, nothing is lost. The review's guard for it was wrong."""
    out = M.consolidate_figure(pyf, pyf)
    assert not out.startswith("ERROR"), out
