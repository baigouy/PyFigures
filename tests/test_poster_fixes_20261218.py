"""Poster designer, from the review (2026-12-17): a file from a newer PyFigures opened
silently (what it did not know was dropped at the next save), an undo step that could
not be recorded was skipped without a word, and exporting a name without an extension
failed ("could not write").

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")


@pytest.fixture
def canvas(qapp):
    from pyfigures.poster.poster_canvas import PosterCanvas
    return PosterCanvas()


def test_a_file_from_a_newer_version_is_refused(canvas, tmp_path):
    from pyfigures.poster import serialization as S
    path = str(tmp_path / "p.pyfalbum")
    S.save_album(canvas, path)
    text = open(path, encoding="utf-8").read().replace(f'version="{S.FORMAT_VERSION}"', 'version="99"', 1)
    open(path, "w", encoding="utf-8").write(text)
    with pytest.raises(ValueError, match="newer PyFigures"):
        S.load_album(canvas, path)


def test_a_file_of_this_version_opens(canvas, tmp_path):
    from pyfigures.poster import serialization as S
    path = str(tmp_path / "p.pyfalbum")
    S.save_album(canvas, path)
    S.load_album(canvas, path)


def test_a_failed_undo_step_is_said(canvas, monkeypatch):
    from pyfigures.poster import serialization as S
    said = []
    canvas.undo_record_failed.connect(said.append)

    def broken(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(S, "save_album", broken)
    canvas._undo_suspended = False
    canvas._push_undo_checkpoint()
    assert said and "disk full" in said[0] and "Ctrl+Z" in said[0]


def test_an_export_name_without_extension_gets_one(canvas, tmp_path):
    out = str(tmp_path / "poster")
    canvas.save(out, dpi=50)            # without a dpi it asks in a dialog
    assert os.path.isfile(out + ".png")
