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
    save_theme(theme_name)   # from user_prefs
    return resolved


def load_saved_theme():
    """Return the last saved theme name, defaulting to 'system'."""
    name = load_theme()
    return name if name in THEMES else 'system'
