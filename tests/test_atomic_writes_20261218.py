"""Writers of user files go through atomic_io.write_atomic: a failure mid-write
(the file open in PowerPoint, a OneDrive lock, a full disk) left a truncated
file over the previous one. And write_atomic kept mkstemp's 0600, so on Linux /
macOS every saved figure became unreadable to the lab sharing its folder
(review 2026-12-17)."""
from __future__ import annotations

import os
import stat

import pytest

import pyfigures.atomic_io as A


@pytest.fixture
def failing_rename(monkeypatch):
    """The final rename fails, as when another program holds the target."""
    def refuse(tmp, path, delays=None):
        raise PermissionError(13, "in use", path)
    monkeypatch.setattr(A, "replace_with_retry", refuse)


def _no_temp_left(folder):
    return not [n for n in os.listdir(folder) if n.startswith(".~")]


def test_write_atomic_keeps_the_previous_file_when_it_fails(tmp_path, failing_rename):
    target = tmp_path / "fig.pyf"
    target.write_text("previous", encoding="utf-8")
    with pytest.raises(PermissionError):
        A.write_atomic(str(target), "new content")
    assert target.read_text(encoding="utf-8") == "previous"
    assert _no_temp_left(tmp_path)


def test_write_atomic_text_has_no_newline_translation(tmp_path):
    target = tmp_path / "a.txt"
    A.write_atomic(str(target), "a\nb\r\nc", encoding="utf-8-sig")
    assert target.read_bytes() == "a\nb\r\nc".encode("utf-8-sig")


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_write_atomic_keeps_the_permissions(tmp_path):
    target = tmp_path / "shared.pyf"
    target.write_text("x", encoding="utf-8")
    os.chmod(target, 0o664)
    A.write_atomic(str(target), "y")
    assert stat.S_IMODE(os.stat(target).st_mode) == 0o664
    new = tmp_path / "new.pyf"
    A.write_atomic(str(new), "z")
    assert stat.S_IMODE(os.stat(new).st_mode) == 0o666 & ~A._UMASK


def test_a_failed_recipe_save_keeps_the_previous_recipe(tmp_path, failing_rename):
    from pyfigures.recipe import save_recipe_text
    target = tmp_path / "fig.yaml"
    target.write_text("figure: old.pyf\n", encoding="utf-8")
    with pytest.raises(PermissionError):
        save_recipe_text("figure: new.pyf\n", str(target))
    assert target.read_text(encoding="utf-8") == "figure: old.pyf\n"


@pytest.mark.parametrize("kind", ["pptx", "jsx", "vectorcraft"])
def test_a_failed_editable_export_keeps_the_previous_export(tmp_path, failing_rename, kind):
    if kind == "pptx":
        pytest.importorskip("pptx")
    from pyfigures.gui import editable_export as E
    from test_editable_export import _scene
    target = tmp_path / {"pptx": "f.pptx", "jsx": "f.jsx", "vectorcraft": "f.vcraft"}[kind]
    target.write_bytes(b"previous export")
    with pytest.raises(PermissionError):
        {"pptx": E.write_pptx, "jsx": E.write_jsx, "vectorcraft": E.write_vectorcraft}[kind](
            _scene(), str(target))
    assert target.read_bytes() == b"previous export"
    assert _no_temp_left(tmp_path)


def test_editable_exports_still_write(tmp_path):
    pytest.importorskip("pptx")
    from pptx import Presentation
    from pyfigures.gui import editable_export as E
    from test_editable_export import _scene
    out = str(tmp_path / "f.pptx")
    E.write_pptx(_scene(), out)
    assert len(Presentation(out).slides) == 1
    jsx, _assets = E.write_jsx(_scene(), str(tmp_path / "f.jsx"))
    assert open(jsx, "rb").read().startswith("\ufeff".encode("utf-8"))      # the BOM ExtendScript needs
