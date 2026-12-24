"""Clean-up, from the review (2026-12-17): temporary folders never removed, development
fixtures and dead code loaded by the app, errors ignored without a trace, the MCP server
waiting for the whole figure editor to be imported."""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from pyfigures import temp_folders as T

PKG = Path(T.__file__).parent


def _old(path, days):
    t = time.time() - days * 86400
    if path.is_dir():
        for child in path.iterdir():
            os.utime(child, (t, t))
    os.utime(path, (t, t))


def _folder(parent, name, days):
    d = parent / name
    d.mkdir(parents=True)
    (d / "x.png").write_bytes(b"x")
    _old(d, days)
    return d


def test_folders_made_here_go_at_exit():
    d = T.make("pyf_preview_")
    assert os.path.isdir(d)
    T.remove_made()
    assert not os.path.exists(d)
    with pytest.raises(ValueError):
        T.make("something_else_")


def test_only_old_folders_pyfigures_made_are_removed(tmp_path):
    temp, live = tmp_path / "temp", tmp_path / "live"
    gone = [_folder(temp, "pyf_style_ab12cd34", 8), _folder(live, "transaction_0123", 15),
            _folder(live, "original_0123", 15), _folder(live / "recovery", "session-old", 61),
            _folder(live, "annotation_0123", 15), _folder(live / "assistant_actions", "0123", 15)]
    kept = [_folder(temp, "pyf_style_zz12cd34", 2),            # recent
            _folder(temp, "pyf_style_my_results", 400),        # not a name mkdtemp makes
            _folder(temp, "pyf_mine_ab12cd34", 400), _folder(temp, "photos", 400),
            _folder(live, "transaction_4567", 3), _folder(live / "recovery", "session-new", 30),
            _folder(live, "saved_figures", 400)]               # the person's own figures
    in_use = _folder(temp, "pyf_qc_ab12cd34", 30)
    (in_use / "new.pyf").write_text("just written")            # an old folder still written to
    backup = live / "restore_before_ab.pyf"
    backup.write_text("x")
    _old(backup, 61)
    assert T.clean_old(temp, live) == 7
    assert not any(p.exists() for p in gone + [backup])
    assert all(p.exists() for p in kept + [in_use])


def test_the_test_suite_never_cleans_the_users_folders(monkeypatch):
    assert os.environ["PYFIGURES_NO_CLEANUP"] == "1"
    called = []
    monkeypatch.setattr(T, "clean_old", lambda *a: called.append(1))
    T.clean_old_in_background().join(5)
    assert called == []
    monkeypatch.setenv("PYFIGURES_NO_CLEANUP", "0")
    T.clean_old_in_background().join(5)
    assert called == [1]


def test_every_temporary_folder_of_the_code_is_known():
    """A new mkdtemp(prefix=...) must be in PREFIXES, or it is left behind for ever."""
    unknown = []
    for p in PKG.rglob("*.py"):
        for prefix in re.findall(r"(?:mkdtemp\(prefix=|_temp_folders\.make\()['\"](\w+)['\"]",
                                 p.read_text(encoding="utf-8")):
            if prefix not in T.PREFIXES and prefix != "pyfigures_chat_video_":    # its result: kept
                unknown.append(f"{p.name}: {prefix}")
    assert not unknown


def test_the_editor_does_not_load_the_development_fixtures():
    code = ("import sys, pyfigures.gui.pfgui; "
            "print('pyfigures.gui.keep_tst_images_for_pzf' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                         cwd=PKG.parent, env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
    assert out.stdout.strip().endswith("False"), out.stderr[-500:]


def test_mcp_servers_start_before_the_editor_is_imported():
    tree = ast.parse((PKG / "__main__.py").read_text(encoding="utf-8"))
    order = [ast.unparse(n) for n in tree.body]
    servers = next(i for i, s in enumerate(order) if s.startswith("if __name__") and "--mcp-server" in s)
    editor = next(i for i, s in enumerate(order) if "pyfigures.gui.pfgui" in s and s.startswith("from"))
    assert servers < editor and "--live-mcp" in order[servers]


def test_main_window_errors_leave_a_trace():
    silent = []
    for name in ("pfgui.py", "ezfig.py", "annotation_editor.py"):
        for n in ast.walk(ast.parse((PKG / "gui" / name).read_text(encoding="utf-8"))):
            if isinstance(n, ast.ExceptHandler) and len(n.body) == 1 and isinstance(n.body[0], ast.Pass) \
                    and (n.type is None or getattr(n.type, "id", "") in ("Exception", "BaseException")):
                silent.append(f"{name}:{n.lineno}")
    assert not silent, "say it: logger.debug('ignored', exc_info=True)"


def test_setup_reads_the_readme_as_utf8():
    assert "open('README.md', encoding='utf-8')" in (PKG.parent / "setup.py").read_text(encoding="utf-8")


def test_a_tests_mcp_server_is_not_recorded_as_the_users():
    from pyfigures import mcp_control
    assert ".pyfigures" not in mcp_control.state_path()
