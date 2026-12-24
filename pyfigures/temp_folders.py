"""PyFigures' own temporary folders: removed at exit, and those left behind (a crash, a
killed MCP server) once they are old.

They were never removed: tens of thousands of pyf_* folders in %TEMP% on a computer where
PyFigures is used every day (review 2026-12-17). Saved figures are never touched here, nor
anything whose name PyFigures did not make itself.
"""
from __future__ import annotations

import atexit
import os
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

# every prefix PyFigures gives mkdtemp, which adds 8 random characters
PREFIXES = ("pyf_style_", "pyf_fonts_", "pyf_qc_", "pyf_integrity_", "pyf_sidecars_", "pyf_preview_",
            "pyf_diff_", "pyf_cvd_", "pyf_panel_", "pyf_review_", "pyf_print_", "pyf_image_search_",
            "pyf_eq_", "pyf_texdoc_", "pyf_code_", "pyf_movie_", "pyf_poster_vec_", "poster_preview_",
            "pyfigures_poster_undo_", "pyfigures_procedures_", "pyfigures_procedure_", "pyfigures_replay_",
            "pyfigures_tutorial_", "pyfigures_test_prefs_", "pyfigures_test_trust_", "pyfigures_test_sidecar_")
_NAME = re.compile("(?:" + "|".join(map(re.escape, PREFIXES)) + r")[A-Za-z0-9_]{8}\Z")
TEMP_DAYS = 7
# live session (chat, MCP): what an edit works on, and the copies kept to come back to
WORK_DAYS, RECOVERY_DAYS = 14, 60

_made: list[str] = []


def make(prefix: str) -> str:
    """A temporary folder, removed when this process ends. *prefix* is one of PREFIXES
    (so that one left by a crash is recognised later)."""
    if prefix not in PREFIXES:
        raise ValueError(f"add {prefix!r} to temp_folders.PREFIXES")
    folder = tempfile.mkdtemp(prefix=prefix)
    _made.append(folder)
    return folder


@atexit.register
def remove_made() -> None:
    while _made:
        shutil.rmtree(_made.pop(), ignore_errors=True)


def _age_days(path: Path) -> float:
    """Days since anything in *path* (or itself) changed."""
    newest = path.stat().st_mtime
    if path.is_dir():
        for child in path.iterdir():
            newest = max(newest, child.stat().st_mtime)
    return (time.time() - newest) / 86400


def _remove_old(paths, days) -> int:
    n = 0
    for p in paths:
        try:
            if p.is_symlink() or _age_days(p) < days:
                continue
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink()
            n += not p.exists()
        except OSError:
            continue
    return n


def clean_old(temp=None, live=None) -> int:
    """Remove what earlier runs left: temporary folders unused for 7 days; in the live
    session's folder, working copies unused for 14 days and recovery copies for 60. The
    figures saved there (saved_figures) are the person's: never removed."""
    temp = Path(temp or tempfile.gettempdir())
    n = 0
    try:
        n += _remove_old([p for p in temp.iterdir() if _NAME.match(p.name)], TEMP_DAYS)
    except OSError:
        pass
    if live is None:
        from pyfigures.assistant import runtime_dir
        live = runtime_dir()
    live = Path(live)
    if live.is_dir():
        n += _remove_old([p for p in live.iterdir() if re.match(r"(transaction|original|live_tools|annotation)_", p.name)],
                         WORK_DAYS)
        actions = live / "assistant_actions"
        if actions.is_dir():
            n += _remove_old([p for p in actions.iterdir() if p.is_dir()], WORK_DAYS)
        n += _remove_old(live.glob("restore_before_*.pyf"), RECOVERY_DAYS)
        recovery = live / "recovery"
        if recovery.is_dir():
            n += _remove_old([p for p in recovery.iterdir() if p.is_dir()], RECOVERY_DAYS)
    return n


def clean_old_in_background() -> threading.Thread:
    """At start-up: never slows it down, never raises. Off with PYFIGURES_NO_CLEANUP=1 (the
    test suite, which must not touch the folders of the person running it)."""
    def work():
        try:
            if os.environ.get("PYFIGURES_NO_CLEANUP") != "1":
                clean_old()
        except Exception:
            pass                      # housekeeping only: tried again at the next start
    t = threading.Thread(target=work, daemon=True, name="pyfigures-clean-temp")
    t.start()
    return t
