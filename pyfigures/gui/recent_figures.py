"""File > Open recent: the last figures opened or saved in a window (never by an export or
an MCP call: autosave.figure_clean adds them)."""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from qtpy.QtWidgets import QAction

from pyfigures import temp_folders
from pyfigures.gui import user_prefs

MOST = 10


def in_own_temp_folder(path) -> bool:
    """A tutorial's figure, a working copy: gone at the end of the run."""
    return any(temp_folders._NAME.match(part) for part in Path(path).parts)


def _key(path):
    return os.path.normcase(os.path.abspath(path))


def add(path) -> None:
    path = os.path.abspath(path)
    if in_own_temp_folder(path):
        return
    known = user_prefs.load_recent_figures()
    new = ([path] + [p for p in known if _key(p) != _key(path)])[:MOST]
    if new != known:
        user_prefs.save_recent_figures(new)


def _missing(paths, wait=0.4) -> set:
    """Those not on disk. A network folder that does not answer must not freeze the menu:
    after *wait* seconds its figures count as there (opening one says if it is not)."""
    gone = set()

    def look(p):
        if not os.path.isfile(p):
            gone.add(p)
    threads = [threading.Thread(target=look, args=(p,), daemon=True) for p in paths]
    for t in threads:
        t.start()
    end = time.monotonic() + wait
    for t in threads:
        t.join(max(0, end - time.monotonic()))
    return set(gone)


def fill(menu, open_figure) -> None:
    """The entries of the menu, made each time it opens."""
    menu.clear()
    paths = user_prefs.load_recent_figures()
    if not paths:
        menu.addAction(QAction('— No recent figure —', menu, enabled=False))
        return
    gone = _missing(paths)
    for p in paths:
        folder, name = os.path.split(p)
        act = QAction(f'{name}   ({os.path.basename(folder) or folder})'.replace('&', '&&'), menu)
        act.setToolTip(p + ('\nNot found: moved, renamed or deleted' if p in gone else ''))
        act.setEnabled(p not in gone)
        act.triggered.connect(lambda _checked=False, path=p: open_figure(path))
        menu.addAction(act)
    menu.addSeparator()
    clear = QAction('Clear list', menu)
    clear.setToolTip('Forget these figures; the files are not touched')
    clear.triggered.connect(lambda _checked=False: user_prefs.save_recent_figures([]))
    menu.addAction(clear)
