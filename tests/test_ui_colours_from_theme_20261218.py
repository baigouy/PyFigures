"""Interface colours come from batoolset.theme (user rule 2026-12-08): literal colours
in widgets stayed the same on every theme (a light hint box and a black zoom label on
the dark theme, review 2026-12-17), and System (auto) was read once instead of
following the OS.

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

GUI = Path(__file__).resolve().parent.parent / "pyfigures" / "gui"
# a colour written in a stylesheet: #rgb / #rrggbb, rgb(...)/rgba(...), or a colour name
_LITERAL = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|:\s*(?:red|blue|green|gray|grey|black|white|"
                      r"yellow|orange|lightgray)\b")
# content colours, not interface: a swatch showing the colour the user picked, the crop
# edges matching the lines drawn on the image
_CONTENT = re.compile(r"\.name\(\)|color_str|_CROP_COLORS|background-color: none")


def _stylesheet_literals():
    found = []
    for path in GUI.rglob("*.py"):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("#", 1)[0] if line.lstrip().startswith("#") else line
            if "setStyleSheet(" not in code or _CONTENT.search(code):
                continue
            if _LITERAL.search(code):
                found.append(f"{path.name}:{n}: {line.strip()}")
    return found


def test_no_literal_colour_in_interface_stylesheets():
    assert _stylesheet_literals() == []


def test_tutorial_styles_hold_no_literal_colour():
    from pyfigures.gui import tutorial
    for cls in (tutorial.HintBubble, tutorial._InDialogHint):
        assert not re.search(r"#[0-9a-fA-F]{6}\b|\bwhite\b", cls._STYLE), cls.__name__


def test_themed_fills_the_tokens(qapp):
    from pyfigures.gui.theme import themed, ui_colors
    t = ui_colors()
    out = themed("color: $text; border: 1px solid $accent; x: $not_a_token;")
    assert out == f"color: {t['text']}; border: 1px solid {t['accent']}; x: $not_a_token;"


def test_system_follows_the_os_and_a_named_theme_does_not(qapp, monkeypatch):
    from pyfigures.gui import theme as T
    started = []

    class Follower:
        def __init__(self):
            from qtpy.QtCore import QObject, Signal

            class S(QObject):
                changed = Signal(bool)
            self._s = S()
            self.changed = self._s.changed
            self.timer = None

        def deleteLater(self):
            pass
    monkeypatch.setattr(T._bt, "follow_system_theme",
                        lambda app, dark, light: started.append((dark, light)) or Follower())
    T.apply_theme("system")
    assert started == [("graphite", "default")] and T._follower is not None
    T.apply_theme("light")
    assert T._follower is None


def test_a_theme_change_redraws_the_toolbar_icons(qapp, monkeypatch):
    from pyfigures.gui import theme as T
    from pyfigures.gui.pfgui import EZFIG_GUI
    EZFIG_GUI.show_tips = lambda self: None
    g = EZFIG_GUI()
    try:
        seen = []
        monkeypatch.setattr(g, "_reload_toolbar_icons", lambda name: seen.append(name))
        T.notifier().changed.emit()                  # e.g. the OS switched while on System
        assert seen == [None]
    finally:
        g._dirty = False
        g.close()
        g.deleteLater()
