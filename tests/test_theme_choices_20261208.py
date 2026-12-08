"""View > Theme (user 2026-12-08: "pyfig should allow theming ... it needs be tested so that
everything is well visible and one should be able to change it from its menu").

Every choice comes from batoolset.theme; each must keep text, buttons, selections, tooltips
and the chat panel readable, and be remembered."""
import os

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from qtpy.QtGui import QPalette  # noqa: E402
from qtpy.QtWidgets import QApplication  # noqa: E402

from batoolset import theme as bt  # noqa: E402

CR = QPalette.ColorRole


@pytest.fixture
def app():
    a = QApplication.instance() or QApplication([])
    from pyfigures.gui import theme
    before = theme.load_saved_theme()
    yield a
    theme.apply_theme(before)


def test_the_menu_offers_system_light_dark_and_warm():
    from pyfigures.gui import theme
    assert theme.THEMES == ("system", "light", "dark", "warm")
    assert theme.THEMES[0] == "system"                     # the default
    assert set(theme.LABELS) == set(theme.THEMES)


@pytest.mark.parametrize("name", ["light", "dark", "warm", "system"])
def test_every_theme_is_readable_and_remembered(app, name):
    from pyfigures.gui import theme
    resolved = theme.apply_theme(name)
    assert theme.load_saved_theme() == name
    assert resolved in ("light", "dark", "warm")
    p = app.palette()
    for fg, bg, floor in ((CR.WindowText, CR.Window, 4.5), (CR.Text, CR.Base, 4.5),
                          (CR.ButtonText, CR.Button, 4.5), (CR.HighlightedText, CR.Highlight, 3),
                          (CR.ToolTipText, CR.ToolTipBase, 4.5)):
        assert bt.contrast(p.color(fg), p.color(bg)) >= floor, (name, fg, bg)
    assert bt.is_dark() == theme.is_dark_theme(name)


@pytest.mark.parametrize("name", ["light", "dark", "warm"])
def test_the_chat_panel_takes_each_theme(app, name):
    sidecar_theme = pytest.importorskip("qtpy_ai_sidecar.theme")
    from pyfigures.gui import theme
    theme.apply_theme(name)
    t = sidecar_theme.tokens()
    assert t["window"] == app.palette().color(CR.Window).name()
    assert bt.contrast(t["text"], t["base"]) >= 7 and bt.contrast(t["muted"], t["base"]) >= 3
    assert t["window"] in sidecar_theme.panel_qss(t)


def test_an_unknown_saved_name_falls_back_to_system(app, monkeypatch):
    from pyfigures.gui import theme
    monkeypatch.setattr(theme, "load_theme", lambda: "neon")
    assert theme.load_saved_theme() == "system"
