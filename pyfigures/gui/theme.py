"""
Theme management for PyFigures — delegates to batoolset.theme.

The menu names (View > Theme) map onto batoolset's shared themes:
  system -> light or dark, following the OS (also on Qt 6.4, via batoolset)
  light  -> the platform's own look ('default')
  dark   -> 'graphite' (grey dark)
  warm   -> 'warm' (cream paper, brown ink)
The choice is persisted via QSettings (user_prefs).
"""

from batoolset.settings.global_settings import set_UI
set_UI()
from qtpy.QtCore import QObject, Signal
from qtpy.QtWidgets import QApplication
from batoolset import theme as _bt
from pyfigures.gui.user_prefs import load_theme, save_theme

THEMES = ('system', 'light', 'dark', 'warm')
LABELS = {'system': 'System (auto)', 'light': 'Light', 'dark': 'Dark', 'warm': 'Warm'}
_BATOOLSET = {'light': 'default', 'dark': 'graphite', 'warm': 'warm'}


def detect_system_theme():
    """Return 'dark' or 'light' based on the OS colour scheme."""
    return _bt.detect_system_theme()


def resolve_theme(theme_name):
    """Resolve 'system' to the detected theme; return other names unchanged."""
    if theme_name == 'system':
        return detect_system_theme()
    return theme_name if theme_name in THEMES else 'light'


def is_dark_theme(theme_name):
    """True when *theme_name* (any menu name) shows light text on a dark window."""
    return resolve_theme(theme_name) == 'dark'


def ui_colors() -> dict:
    """The interface's semantic colours now (batoolset.theme.tokens: window, base,
    text, muted, border, accent, on_accent, link, success, danger, warning...)."""
    return _bt.tokens()


def themed(qss: str) -> str:
    """*qss* with $text, $accent, $danger... (batoolset.theme.tokens) filled in for the
    active theme. Interface colours come from the theme, never literals: a light
    hint box, a black zoom label or a red error stayed as they were on the dark theme
    (review 2026-12-17; user rule: theming lives in batoolset.theme)."""
    from string import Template
    return Template(qss).safe_substitute({k: v for k, v in ui_colors().items() if isinstance(v, str)})


class _Notifier(QObject):
    """changed(): the theme in use changed (a menu choice, or the OS while on System)."""
    changed = Signal()


_notifier = None
_follower = None


def notifier() -> _Notifier:
    """Connect to notifier().changed to redraw what takes theme colours (toolbar icons)."""
    global _notifier
    if _notifier is None:
        _notifier = _Notifier(QApplication.instance())
    return _notifier


def _follow_system(app, on):
    """System (auto) follows the OS live (batoolset.theme.follow_system_theme): it was
    resolved once, when chosen or at start-up."""
    global _follower
    if _follower is not None:
        try:
            _follower.changed.disconnect()
        except (TypeError, RuntimeError):
            pass
        timer = getattr(_follower, 'timer', None)
        if timer is not None:
            timer.stop()
        try:
            _follower.deleteLater()
        except RuntimeError:
            pass
        _follower = None
    if on:
        _follower = _bt.follow_system_theme(app, dark=_BATOOLSET['dark'], light=_BATOOLSET['light'])
        _follower.changed.connect(lambda *_: notifier().changed.emit())


def apply_theme(theme_name):
    """Apply *theme_name* (one of THEMES) to the running QApplication.
    Returns the resolved theme name ('light', 'dark' or 'warm') so callers can update icons."""
    app = QApplication.instance()
    if app is None:
        return theme_name
    if theme_name not in THEMES:
        theme_name = 'system'
    resolved = resolve_theme(theme_name)
    _bt.apply_theme(app, _BATOOLSET[resolved])
    _follow_system(app, theme_name == 'system')
    save_theme(theme_name)   # from user_prefs
    notifier().changed.emit()
    return resolved


def load_saved_theme():
    """Return the last saved theme name, defaulting to 'system'."""
    name = load_theme()
    return name if name in THEMES else 'system'
