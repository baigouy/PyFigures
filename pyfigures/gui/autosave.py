"""Recovery copies of unsaved work, for every figure window (the chat keeps its own:
assistant/recovery.py).

While a figure has unsaved changes, a copy of it is written at most every 2 minutes, and
only when it changed, in a folder of its own: never over the user's file. It is the last
undo state, already on disk, copied by a thread: editing never waits for it.

One folder per window, <root>/<time>_<random>/, locked (QLockFile) while its window lives:
a folder whose lock can be taken belongs to a window that crashed, so two windows or two
processes never offer or delete each other's copies.
    copy_000007.pyf + its caption / statistics / alt text, then copy_000007.json, written
    last: a copy without it, or whose content does not match it, was cut by the crash and
    the one before is used.
The folder goes once the figure is saved, replaced or closed: whatever the person chose.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
import uuid
import weakref
from datetime import datetime
from pathlib import Path

from qtpy.QtCore import QLockFile, QTimer
from qtpy.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem,
                            QMessageBox, QVBoxLayout)

from batoolset.tools.logger import TA_logger
from pyfigures.atomic_io import write_atomic
from pyfigures.temp_folders import RECOVERY_DAYS

logger = TA_logger()

EVERY_S = 120
TICK_MS = 10_000
KEEP = 3
OFFSCREEN_TOO = False            # the tests of this module
_LOCK, _OFFERED = 'in_use.lock', 'offered'
_offered_this_run = [False]


def root() -> Path:
    """Beside the live session's folder, not in it: that one can be redirected (an MCP
    client's settings), and on Windows it is out of AppData for a reason
    (assistant.default_runtime_dir)."""
    from pyfigures.assistant import default_runtime_dir
    override = os.environ.get('PYFIGURES_AUTOSAVE_DIR')
    return Path(override) if override else default_runtime_dir().parent / 'autosave'


def for_a_person(window) -> bool:
    """A window somebody works in: not an export's, a procedure's or a test's."""
    return not getattr(window, '_headless', False) and window.isVisible() and \
        (OFFSCREEN_TOO or QApplication.platformName() != 'offscreen')


# ---- folders and their locks

def _take(folder: Path):
    """The lock of *folder*, or None when a living window has it."""
    lock = QLockFile(str(folder / _LOCK))
    lock.setStaleLockTime(0)          # never too old: only a dead process loses it
    return lock if lock.tryLock(0) else None


def _remove(folder: Path, lock) -> None:
    """Delete a folder whose lock is held (the lock last, so nobody takes it half deleted)."""
    for child in list(folder.iterdir()) if folder.is_dir() else []:
        if child.is_dir():
            shutil.rmtree(child, ignore_errors=True)
        elif child.name != _LOCK:
            try:
                child.unlink()
            except OSError:
                logger.debug('ignored', exc_info=True)
    lock.unlock()
    try:
        folder.rmdir()
    except OSError:
        pass                          # something is still being written: swept at a next start


def _newest(folder: Path):
    """What the newest complete copy of *folder* says of itself, with its 'path', or None."""
    for note in sorted(folder.glob('copy_*.json'), reverse=True):
        if note.name.count('.') > 1:
            continue                  # copy_000001.caption.json
        try:
            about = json.loads(note.read_text(encoding='utf-8'))
            pyf = note.with_suffix('.pyf')
            if hashlib.sha256(pyf.read_bytes()).hexdigest() == about['sha256']:
                return dict(about, path=str(pyf))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def left_behind(new_only=False) -> list:
    """[{'folder', 'lock', 'about'}], newest first: copies no living window owns, locked
    for the caller. *new_only*: not those the person already answered "Not now" to."""
    found = []
    try:
        folders = [p for p in root().iterdir() if p.is_dir()]
    except OSError:
        return found
    for folder in folders:
        lock = _take(folder)
        if lock is None:
            continue
        seen = folder / _OFFERED
        about = _newest(folder)
        try:
            old = seen.is_file() and time.time() - seen.stat().st_mtime > RECOVERY_DAYS * 86400
            if old or not any(folder.glob('copy_*.json')):
                _remove(folder, lock)
                continue
        except OSError:
            about = None
        if about is None or (new_only and seen.is_file()):
            lock.unlock()
            continue
        found.append({'folder': folder, 'lock': lock, 'about': about})
    return sorted(found, key=lambda c: c['about'].get('saved_at', 0), reverse=True)


# ---- writing

def _stamps(base) -> tuple:
    """What tells that a caption, statistics... beside *base* changed."""
    out = []
    for ext in ('.caption.json', '.stats.json', '.alttext.json', '.target.json'):
        try:
            st = os.stat(base + ext)
            out.append((st.st_mtime_ns, st.st_size))
        except OSError:
            out.append(None)
    return tuple(out)


class Autosave:
    def __init__(self, window):
        self._window = weakref.ref(window)
        self.folder = self.lock = None
        self.number = 0
        self._last = float('-inf')
        self._written = None              # what the last copy holds (_mark)
        self._round = 0                   # changes when the copies are dropped
        self._guard = threading.Lock()
        self._job = None
        self.timer = QTimer(window)
        self.timer.timeout.connect(self.tick)
        self.timer.start(TICK_MS)
        first = QTimer(window)            # the window's own: gone with it
        first.setSingleShot(True)
        first.timeout.connect(self._offer)
        first.start(1500)

    def _offer(self):
        """The first window of this run, once it is on screen and asks nothing else."""
        w = self._window()
        if w is None or _offered_this_run[0] or not self.timer.isActive() or not for_a_person(w) \
                or QApplication.activeModalWidget() is not None:
            return
        _offered_this_run[0] = True
        offer(w, new_only=True)

    def tick(self, now=None):
        """Every 10 s. True when a copy was started."""
        w = self._window()
        try:
            if w is None or not for_a_person(w):
                return False
            self._offer()
            if not w._dirty:
                self.drop()
                return False
            return self._copy(w, time.monotonic() if now is None else now)
        except Exception:
            logger.error('recovery copy: ', exc_info=True)      # never stops the person's work
            return False

    @staticmethod
    def _sidecar_bases(w) -> list:
        """Where the caption, statistics... are, the ones that win last."""
        stash = getattr(w, '_sidecar_stash_dir', None)
        bases = [os.path.splitext(w.current_file)[0]] if w.current_file else \
            [os.path.join(stash, 'unsaved')] if stash else []
        chat = getattr(w, '_chat_sidecars', None)
        if chat is not None and chat._sidecars_seen is not None:
            chat.refresh_sidecars(bases[0] if bases else None)
            bases.append(chat._staged_base())
        return bases

    def _mark(self, w, bases):
        return (w.last_called_state, w.current_file, tuple(_stamps(b) for b in bases))

    def _copy(self, w, now):
        if now - self._last < EVERY_S or (self._job is not None and self._job.is_alive()):
            return False
        state = w.last_called_state
        if not w.paint.EZFIG_panel.shapes_to_draw or not state or not os.path.isfile(state):
            return False                  # an emptied figure never replaces the copy of a full one
        bases = self._sidecar_bases(w)
        mark = self._mark(w, bases)
        if mark == self._written or not self._own_folder():
            return False
        self._last = now
        self.number += 1
        about = {'original': w.current_file or getattr(w, '_recovered_from', None) or None,
                 'saved_at': time.time()}
        self._job = threading.Thread(
            target=self._write, daemon=True, name='pyfigures-autosave',
            args=(self._round, self.folder, self.number, state, bases, about, mark, w._copy_sidecars,
                  w._SIDECAR_EXTS_BACK))
        self._job.start()
        return True

    def _own_folder(self):
        if self.folder is not None:
            return True
        for _ in range(3):                # another PyFigures starting may sweep an empty folder
            folder = root() / f'{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}'
            folder.mkdir(parents=True)
            lock = _take(folder)
            if lock is not None:
                self.folder, self.lock = folder, lock
                return True
        return False

    def _write(self, round_, folder, number, state, bases, about, mark, copy_sidecars, exts):
        """In a thread: files only, nothing of Qt."""
        base = folder / f'copy_{number:06d}'
        try:
            data = Path(state).read_bytes()
            write_atomic(str(base) + '.pyf', data, fsync=True)
            copy_sidecars(os.path.splitext(state)[0], str(base))       # its typeset label maths
            for b in bases:
                copy_sidecars(b, str(base), exts)
            about['sha256'] = hashlib.sha256(data).hexdigest()
            with self._guard:
                if round_ == self._round:
                    write_atomic(str(base) + '.json', json.dumps(about, indent=2), fsync=True)
                    self._written = mark
            if round_ == self._round:
                for note in sorted(p for p in folder.glob('copy_*.json') if p.name.count('.') == 1)[:-KEEP]:
                    for old in [note, *folder.glob(note.stem + '.*')]:       # the note first
                        old.unlink(missing_ok=True)
        except Exception:
            if round_ == self._round:     # else the figure was saved meanwhile
                logger.error('could not write a recovery copy in ' + str(folder), exc_info=True)
        if round_ != self._round:
            shutil.rmtree(folder, ignore_errors=True)

    # ---- the end of the unsaved work

    def drop(self):
        """Saved, or given up on purpose: nothing to recover any more."""
        with self._guard:
            self._round += 1
            folder, lock = self.folder, self.lock
            self.folder = self.lock = self._written = None
        if folder is not None:
            _remove(folder, lock)

    def drop_if_clean(self):
        w = self._window()
        if w is not None and not w._dirty:
            self.drop()

    def close(self):
        self.timer.stop()
        self.drop()
        if self._job is not None:
            self._job.join(2)             # it removes what it was writing

    def adopt(self, copy, w):
        """The copy opened in *w* is this window's from now on: a second crash finds it
        again, a save removes it."""
        self.drop()
        self.folder, self.lock = copy['folder'], copy['lock']
        (self.folder / _OFFERED).unlink(missing_ok=True)
        self.number = int(Path(copy['about']['path']).stem.split('_')[1])
        self._written = self._mark(w, self._sidecar_bases(w))


def install(window) -> None:
    if not getattr(window, '_headless', False) and (OFFSCREEN_TOO or QApplication.platformName() != 'offscreen'):
        window._autosave = Autosave(window)


def figure_clean(window) -> None:
    """The figure is what its file holds (saved, opened, undone back to it), or empty."""
    autosave = getattr(window, '_autosave', None)
    if autosave is None:
        return
    # after the current action: some mark the figure clean, then unsaved again
    QTimer.singleShot(0, autosave.drop_if_clean)
    if not window.current_file:
        return
    if getattr(window, '_recovered_from', None) is not None:
        window._recovered_from = None
        try:                              # its label maths was read from the recovery folder
            from batoolset.latex_tools import bind_figure
            bind_figure(window.current_file, reset=False)
        except Exception:
            logger.debug('ignored', exc_info=True)
        window._update_window_title()
    if for_a_person(window):
        from pyfigures.gui import recent_figures
        recent_figures.add(window.current_file)


def closed(window) -> None:
    autosave = getattr(window, '_autosave', None)
    if autosave is not None:
        autosave.close()


# ---- after a crash

def _describe(about) -> str:
    original, when = about.get('original'), about.get('saved_at', 0)
    text = f"{os.path.basename(original) if original else 'Figure never saved'}   " \
           f"({datetime.fromtimestamp(when):%d %b %Y, %H:%M})"
    try:
        if original and os.path.getmtime(original) > when:
            text += '   the file was saved again after this copy'
    except OSError:
        pass
    return text


class RecoverDialog(QDialog):
    def __init__(self, copies, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Recover unsaved figure')
        self.copies = list(copies)
        layout = QVBoxLayout(self)
        intro = QLabel('PyFigures stopped before this work was saved. A copy was kept.\n'
                       'Open it to go on: your own file is not changed until you save.')
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.list = QListWidget()
        for c in self.copies:
            item = QListWidgetItem(_describe(c['about']))
            item.setToolTip(c['about'].get('original') or 'This figure had no file yet')
            self.list.addItem(item)
        self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _item: self.accept())
        layout.addWidget(self.list)
        buttons = QDialogButtonBox()
        self.open_button = buttons.addButton('Open', QDialogButtonBox.ButtonRole.AcceptRole)
        self.open_button.setToolTip('Open this copy as an unsaved figure')
        self.open_button.setDefault(True)
        self.delete_button = buttons.addButton('Delete this copy', QDialogButtonBox.ButtonRole.DestructiveRole)
        self.delete_button.setToolTip('You do not need this work any more')
        self.later_button = buttons.addButton('Not now', QDialogButtonBox.ButtonRole.RejectRole)
        self.later_button.setToolTip(f'Kept for {RECOVERY_DAYS} days: File → Recover unsaved figure…')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.delete_button.clicked.connect(self._delete)
        layout.addWidget(buttons)
        self.resize(520, 260)

    def _delete(self):
        row = self.list.currentRow()
        if row < 0 or QMessageBox.question(
                self, 'Delete this copy', 'Delete this unsaved work for good?\n\n' + self.list.item(row).text(),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        copy = self.copies.pop(row)
        self.list.takeItem(row)
        _remove(copy['folder'], copy['lock'])
        if not self.copies:
            self.reject()

    def chosen(self):
        row = self.list.currentRow()
        return self.copies[row] if 0 <= row < len(self.copies) else None


def offer(window, new_only=False):
    """Show the copies left by a crash. True when one was opened in *window*."""
    copies = left_behind(new_only) if for_a_person(window) else []
    if not copies:
        if not new_only:
            window.statusBar().showMessage('No unsaved figure to recover.', 8000)
        return False
    opened, dialog = None, RecoverDialog(copies, window)
    try:
        if dialog.exec() == QDialog.DialogCode.Accepted:
            copy = dialog.chosen()
            if copy is not None and _open(window, copy):
                opened = copy
    finally:
        for c in dialog.copies:           # those deleted are no longer in it
            if c is not opened:
                try:
                    (c['folder'] / _OFFERED).touch()
                except OSError:
                    logger.debug('ignored', exc_info=True)
                c['lock'].unlock()
        dialog.deleteLater()
    return opened is not None


def _open(window, copy) -> bool:
    """The copy as an unsaved figure: Save asks where, the original's name filled in."""
    about = copy['about']
    if not window._maybe_save_before_discard('opening the recovered figure'):
        return False
    try:
        with window._missing_images_told_later():
            if window.reload_state(about['path'], append=False) is False:
                return False              # No to the script question
    except Exception as e:
        logger.error('could not open the recovery copy ' + about['path'], exc_info=True)
        QMessageBox.warning(window, 'Recover unsaved figure',
                            f"This copy could not be opened:\n{e}\n\nIt was kept in {copy['folder']}.")
        return False
    window._cancel_lazy_loading()         # images still loading for the previous figure
    window._discard_sidecar_stash()
    window.activate_or_reset_undo_redo()
    original = about.get('original')
    window._recovered_from = original or ''
    base, stash = os.path.splitext(about['path'])[0], window._sidecar_base()
    window._copy_sidecars(base, stash, window._SIDECAR_EXTS_BACK)
    for ext in window._SIDECAR_EXTS_BACK if original else ():
        # a caption is written beside a saved figure at once: a later one is the right one
        theirs = os.path.splitext(original)[0] + ext
        try:
            ours = os.path.getmtime(base + ext) if os.path.isfile(base + ext) else about.get('saved_at', 0)
            if os.path.getmtime(theirs) > ours:
                shutil.copy2(theirs, stash + ext)
        except OSError:
            pass
    window.save_state(show_popup=False)   # where Undo stops; marks the figure unsaved
    window._mark_dirty()
    window._update_window_title()
    autosave = getattr(window, '_autosave', None)
    if autosave is not None:
        autosave.adopt(copy, window)
    window.statusBar().showMessage('Recovered. Save it to keep it.', 15000)
    window._tell_missing_images_now()
    return True
