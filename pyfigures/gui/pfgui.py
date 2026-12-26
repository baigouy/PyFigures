# all good now really start to use and finalize this tool once for good, because it could be very useful to the community for handling scientific figures...
# add a lot of tests to be sure all is now working and see if there can be speed imporvments made to it especially with graphs...

from batoolset.settings.global_settings import set_UI  # set the UI to qtpy
set_UI()
from batoolset.images.centralstore import ImageCentralStore
import contextlib
import time
from batoolset.drawings.shapes.serializableguiparams import SerializableGUIparameters
# import filecmp # TODO use that to avoid duplicating a save in undo/redo --> future dev, not urgent
from pyfigures.gui.colorassistant import ColorAssistant
from pyfigures.gui.label_rows import fit_label_rows
from pyfigures.path_resolution import resolve_moved_paths
from pyfigures.gui.panelcreationwidget import PanelCreator
from batoolset.dims.tools import pixels_to_cm, pixels_to_inch
from pyfigures.gui.pagelimitswidget import PageLimitsWidget
from pyfigures.gui.tipdialog import TipDialog
from datetime import datetime
from pyfigures.gui.about_dialog_pzf import AboutDialog
from batoolset.icons.tools import get_icon
from batoolset.dicts.tools import dict_diff
from batoolset.files.tools import smart_name_parser
# import pzfconfig  # path to the consolidated file and variables shared throughout the software
from batoolset.xmls.tools import _replace_filename_tags, _update_filename_of_consolidated_files  # , _remove_insets
from pyfigures.gui.user_extra_translation import ExtraTranslationWidget
from batoolset.strings.tools import increment_letter
from pyfigures.gui.autolettering_widget import AutoLetteringOptions
from pyfigures.gui import row_letters as _row_letters
_row_letters.install_gui_params_fields()   # letter_layout survives reopen / undo
from pyfigures import connectors as _connectors
_connectors.install()      # sticky connectors, insets that follow their ROI
from pyfigures import annotation_hooks as _annotation_hooks
_annotation_hooks.install()      # turned texts stay turned, time stamps follow the frame shown
from batoolset.drawings.shapes.Position import Position
from batoolset.drawings.shapes.serializablefont import SerializableQFont
from batoolset.lists.tools import find_all_objects_of_type, find_first_index, find_first_object_of_type, \
    divide_list_into_sublists, compare_lists_sets
from batoolset.pyqts.tools import get_html_text_with_font, get_shape_after_rotation_and_crop
from pyfigures.gui.ctrl_key import getCtrlModifierAsString
import os
from batoolset.files.tools import write_string_to_file, read_string_from_file, consolidate_files, \
    smartly_consolidate_files_to_reduce_dupes, consolidate_files2
from batoolset.serializations.tools import deserialize_to_dict, has_custom_script, clone_object
from batoolset.serializations.tools import clone_object, object_to_xml, create_object
from pyfigures.gui.emptyimagedialog import EmptyImageParametersWidget
from batoolset.GUI.customdialog import CustomDialog
from batoolset.drawings.shapes.group import Group, set_to_size, set_to_width, set_to_height, set_to_width_im2d, \
    set_to_height_im2d, areIndicesOverlapping
from pyfigures.gui.group_builder_GUI import PanelOrRow
from batoolset.drawings.shapes.rectangle2d import Rectangle2D
from batoolset.img import Img, guess_dimensions, get_series_info, is_forbidden_image_file, list_image_files_in_folder, \
    is_image_file, IMAGE_FILE_EXTS
from pyfigures.plot_tables import is_plot_table as _is_plot_table
import traceback
from qtpy.QtGui import QColor, QTextCursor, QTextCharFormat, QKeySequence, QTransform, QDesktopServices, \
    QIcon, QPixmap
from qtpy.QtWidgets import QApplication, QStackedWidget, QWidget, QTabWidget, QScrollArea, QVBoxLayout, QPushButton, \
    QGridLayout, QTextBrowser, QFrame, QProgressBar, QGroupBox, QAction, QDialog, QDockWidget, QLabel, QMenu, QShortcut, \
    QCheckBox, QSpinBox, QMainWindow, QToolBar, QComboBox, QMenuBar, QMessageBox, QLineEdit, QInputDialog, \
    QDoubleSpinBox, QTextEdit, QToolButton, QColorDialog, QHBoxLayout, QSlider, QProgressDialog
from qtpy.QtCore import Signal, QEvent, Qt, QRect, QRectF, QTimer,QObject,QPoint, QPointF,QThread,Slot,QRunnable,QThreadPool, QUrl, QCoreApplication
import qtawesome as qta
import logging
import numpy as np
import matplotlib.pyplot as plt
from batoolset.dialogs.opensave import saveFileDialog, openFileNameDialog, openFileNamesDialog
from batoolset.drawings.shapes.circle2d import Circle2D
from batoolset.drawings.shapes.ellipse2d import Ellipse2D
from batoolset.drawings.shapes.freehand2d import Freehand2D
from batoolset.drawings.shapes.image2d import Image2D
from batoolset.drawings.shapes.line2d import Line2D
from batoolset.drawings.shapes.point2d import Point2D
from batoolset.drawings.shapes.polygon2d import Polygon2D
from batoolset.drawings.shapes.polyline2d import PolyLine2D
from batoolset.drawings.shapes.scalebar import ScaleBar
from batoolset.drawings.shapes.square2d import Square2D
from batoolset.drawings.shapes.txt2d import TAText2D
from pyfigures.gui.scrollableEZFIG import scrollable_EZFIG
from batoolset.uis.blinker import Blinker
from batoolset.GUI.overlay_hints import Overlay
import atexit
import tempfile
from batoolset.tools.logger import TA_logger  # logging
from pyfigures.version import __VERSION__,__EMAIL__,__AUTHOR__, __URL__, __DESCRIPTION__, __NAME__, __SHORT__NAME__
from pyfigures import temp_folders as _temp_folders

logger = TA_logger()

# class WorkerSignals(QObject):
#     finished = Signal()
#     result = Signal(object)
#
#
# class Worker(QRunnable):
#     finished = Signal()
#     result_ready = Signal(object)  # Signal to send the result back to the main thread
#
#     def __init__(self, func, *args, **kwargs):
#         super(Worker, self).__init__()
#         # super().__init__()
#         self.func = func
#         self.args = args
#         self.kwargs = kwargs
#         self.signals = WorkerSignals()
#
#     @Slot()
#     def run(self):
#
#         result=None
#         try:
#             if self.args and self.kwargs:
#                 result = self.func(*self.args, **self.kwargs)
#             elif self.args:
#                 print('self.args passed', self.args)
#                 result = self.func(*self.args)
#             else:
#                 result = self.func()
#             # self.result_ready.emit(result)
#         finally:
#             # self.finished.emit()
#             self.signals.result.emit(result)
#             self.signals.finished.emit()
#
#     # def on_task_finished(self, result):
#     #     self.label.setText(f"Status: {result}")
#     #     self.worker_thread.quit()
#     #     self.worker_thread.wait()

def cleanup_temp_dir(temp_dir):
    try:
        # print('cleaning up temp dir')
        temp_dir.cleanup()
    except Exception as e:
        print(f"Error cleaning up temporary directory: {e}")


class _PyfLoaderWorker(QObject):
    """Worker that reads and parses .pyf files off the main thread."""
    file_ready = Signal(str, object, bool)  # path, objects (or None if has_script), has_script
    file_error = Signal(str, str)           # path, error_message
    paths_relocated = Signal(str, int)      # path, number of source files found at a new location
    finished = Signal()

    def __init__(self, files, parent=None):
        super().__init__(parent)
        self.files = files
        self._cancelled = False

    def cancel(self):
        """Stop after the file being read (thread-safe flag)."""
        self._cancelled = True

    @Slot()
    def run(self):
        for path in self.files:
            if self._cancelled:
                break
            try:
                xml_string = read_string_from_file(path)
                if os.path.exists(smart_name_parser(path, 'full_no_ext') + '.files'):
                    xml_string = _update_filename_of_consolidated_files(path, xml_string)
                # figure moved to another folder / disk / OS: find its source files
                # relative to where the .pyf is now
                xml_string, moved = resolve_moved_paths(xml_string, path)
                if moved:
                    self.paths_relocated.emit(path, len(moved))
                from pyfigures import script_trust
                # PyFigures' own plot / table scripts and those accepted this session
                # do not ask (every figure with a plot asked); any other script does
                if script_trust.untrusted(xml_string):
                    # Ship the raw xml: building the objects executes the custom
                    # scripts, so for scripted files that must only happen after the
                    # user approved the security prompt (on the main thread).
                    # (Plain field values are parsed with safe_literal_eval, which
                    # never executes code.)
                    self.file_ready.emit(path, xml_string, True)
                else:
                    # Only deserialize to dict here; create_object() stays on the main
                    # thread because it builds Qt objects (and runs panel scripts).
                    # Pixel loading happens later on _ImgLoaderWorker threads; Fiji /
                    # Bio-Formats reads there are serialised by ij_reader.ij_lock.
                    properties = deserialize_to_dict(xml_string)
                    self.file_ready.emit(path, properties, False)
            except Exception as e:
                self.file_error.emit(path, str(e))
        # Back to the GUI thread before finishing, so deleteLater runs there.
        # Deleted on this thread, ~QObject holds Qt's connection lock while
        # PyQt waits for the GIL to drop the wrapper; the GUI thread, holding
        # the GIL and creating/connecting an object, waits for that lock:
        # a deadlock (seen as random test hangs after loading a .pyf).
        app = QCoreApplication.instance()
        if app is not None:
            self.moveToThread(app.thread())
        self.finished.emit()


def open_tips(window):
    """Help → Show Tips (and at start-up). Not modal: a file dragged onto the
    window while the tips were open was refused (nothing happened); a drag
    now closes them and drops normally."""
    old = getattr(window, '_tip_dialog', None)
    if old is not None and _qt_alive(old):
        old.close()
    dialog = TipDialog(window, window.tips)
    dialog.setModal(False)
    window._tip_dialog = dialog
    dialog.show()
    return dialog


# Annotations → Figure colours…: presets of the editable combo (channel order)
FIGURE_COLOUR_PRESETS = [
    "magenta, green",
    "colorblind",
    "green, magenta",
    "magenta, green, blue",
    "magenta, green, cyan",
    "red, green, blue",
    "cyan, magenta, yellow",
    "green, magenta, cyan, gray",
    "gray",
]


def _same_file_content(a, b):
    """True when files *a* and *b* hold the same bytes (undo checkpoints)."""
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, 'rb') as fa, open(b, 'rb') as fb:
            return fa.read() == fb.read()
    except OSError:
        return False


def _off_gui_thread(fn):
    """fn() on a worker thread while the window keeps repainting (clicks and keys wait).
    Its result, or raises its error. For network and disk work only, never Qt objects:
    an OMERO server that does not answer, or a large figure library, froze the window
    (review 2026-12-17)."""
    import threading
    from qtpy.QtCore import QEventLoop
    box = {}

    def work():
        try:
            box['out'] = fn()
        except BaseException as e:
            box['error'] = e
    t = threading.Thread(target=work, daemon=True)
    t.start()
    while t.is_alive():
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        t.join(0.01)
    if 'error' in box:
        raise box['error']
    return box.get('out')


def _nobody_to_ask():
    """Offscreen (headless tests, scripted runs): no dialog can be answered."""
    from pyfigures.gui.pdf_support import _nobody_to_ask as nobody
    return nobody()


def _has_empty_group(shapes):
    """A group without content anywhere in the figure (left by a drag)."""
    for s in shapes:
        if isinstance(s, Group) and (not s.content or _has_empty_group(s.content)):
            return True
    return False


def _pixels_pending(img2d, pending):
    """Mark a panel whose pixels are loading in the background (lazy open):
    batoolset-gui draws it as "Loading…" rather than a red "Error". The mark
    lives on the class, never on the panel, so it is not saved with it."""
    marks = Image2D.__dict__.get('pixels_pending')
    if marks is None:                    # batoolset-gui < 0.2.4: keeps showing "Error"
        marks = set()
        Image2D.pixels_pending = marks
    if pending:
        marks.add(id(img2d))
    else:
        marks.discard(id(img2d))


class _DroppedFile:
    """A dropped table or .py script, held at its place in the drop until its dialog
    has made it a panel (or the user cancelled)."""
    __slots__ = ('path', 'kind')

    def __init__(self, path, kind):
        self.path = path
        self.kind = kind            # 'table' | 'script'


def _folder_drop_items(folder):
    """What a dropped folder brings, in the file browser's order (sub-folders too):
    image paths and its tables (a _DroppedFile each, made a plot at its place),
    plus the names of the files it cannot place. A file with no extension is
    judged by its content (macOS; user, 2026-11-19: "files must have been in")."""
    from batoolset.img import sorted_like_file_browser
    paths = []
    for root, _dirs, names in os.walk(folder):
        paths.extend(os.path.join(root, n) for n in names
                     if not n.startswith(('.', '~$')) and n.lower() not in ('thumbs.db', 'desktop.ini'))
    items, left_out = [], []
    for path in sorted_like_file_browser(paths):
        if is_forbidden_image_file(path):
            continue
        if is_image_file(path):
            items.append(path)
        elif _is_plot_table(path):
            items.append(_DroppedFile(path, 'table'))
        else:
            left_out.append(os.path.basename(path))
    return items, left_out


import weakref as _weakref
_OPEN_WINDOWS = _weakref.WeakSet()


def _repack_after_plot_reshaped(panel):
    """A plot fitted to its text sizes on the page (on its first paint) changed size after
    its row was packed: the row's gaps were wrong until the user clicked it (images and
    tables dropped "To row", user 2026-11-23). Each window repacks its rows once, after
    the paint (repacking is a no-op for rows whose panels did not change)."""
    for win in list(_OPEN_WINDOWS):
        if not _qt_alive(win) or getattr(win, '_plot_repack_pending', False):
            continue
        win._plot_repack_pending = True

        def repack(w=win):
            w._plot_repack_pending = False
            if _qt_alive(w):
                w._lazy_size_drift = True
                w._reflow_after_lazy_load()
        QTimer.singleShot(0, repack)


def _qt_alive(obj):
    """False once the C++ side of a Qt wrapper has been destroyed — a queued
    loader callback arriving after its window was deleted must not touch it
    (that was an access violation, not a Python exception)."""
    try:
        try:
            from PyQt6 import sip
        except ImportError:
            import sip
        return not sip.isdeleted(obj)
    except Exception:
        try:
            obj.objectName()
            return True
        except RuntimeError:
            return False


class _HintBubble(QFrame):
    """A tip floating over the bottom-right corner of the editor: not a window
    and not modal, so the user keeps working; a click on it (or ✕) closes it,
    and it fades by itself after a while."""

    def __init__(self, parent, html, timeout_ms=25000):
        super().__init__(parent)
        self.setObjectName('hintBubble')
        from pyfigures.gui.theme import themed
        self.setStyleSheet(themed('#hintBubble { background: $accent_soft; border: 1px solid $accent; '
                                  'border-radius: 8px; } QLabel, QCheckBox { color: $text; }'))
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip('Click to close')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 8, 8)
        top = QHBoxLayout()
        self.label = QLabel(html, self)
        self.label.setWordWrap(True)
        top.addWidget(self.label, 1)
        close = QPushButton('✕', self)
        close.setFlat(True)
        close.setFixedSize(22, 22)
        close.setToolTip('Close this tip')
        close.clicked.connect(self.close)
        top.addWidget(close, 0, Qt.AlignTop)
        layout.addLayout(top)
        self.dont = QCheckBox("Don't show this again", self)
        layout.addWidget(self.dont)
        self.setFixedWidth(340)
        QTimer.singleShot(timeout_ms, lambda: _qt_alive(self) and self.close())
        # a double click anywhere (on a panel: the tip was followed) closes it
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseButtonDblClick:
            self.close()
        return False

    def closeEvent(self, event):
        QApplication.instance().removeEventFilter(self)
        super().closeEvent(event)

    def text(self):
        return self.label.text()

    def show_in(self, area):
        """Show it at the bottom-right of *area* (a widget of the window)."""
        self.adjustSize()
        corner = area.mapTo(self.parentWidget(), area.rect().bottomRight())
        self.move(max(0, corner.x() - self.width() - 16), max(0, corner.y() - self.height() - 16))
        self.show()
        self.raise_()

    def mousePressEvent(self, event):
        self.close()


class _LoadFailed:
    """What the loader keeps for a file none of the readers could open."""

    def __init__(self, error):
        self.error = error


class _ImgLoaderWorker(QObject):
    """Loads Img pixel data for a list of file paths in a background thread.
    Results are stored directly in *results* dict to avoid Qt signal serialization
    stripping the Img numpy-subclass back to a plain ndarray (which loses metadata
    and breaks get_width()/get_height()).

    Optional *series_map* maps path -> serie_to_open (int) for multi-series files."""
    img_ready = Signal(str)   # path only — Img already written to self._results
    finished = Signal()

    def __init__(self, paths, results, series_map=None, parent=None):
        super().__init__(parent)
        self._paths = paths
        self._results = results   # dict: path -> Img or None, owned by caller
        self._series_map = series_map or {}
        self._cancelled = False

    def cancel(self):
        """Stop after the image being read (thread-safe flag)."""
        self._cancelled = True

    @Slot()
    def run(self):
        for path in self._paths:
            if self._cancelled:
                break
            try:
                from batoolset.drawings.shapes.image2d import is_vector_file
                if is_vector_file(path):
                    img = None        # SVG / PDF panels: Image2D draws the file itself
                else:
                    serie = self._series_map.get(path)
                    img = Img(path, serie_to_open=serie)
            except Exception as e:
                img = _LoadFailed(e)      # not a panel: the GUI says the file could not be read
            self._results[path] = img   # write before signalling
            self.img_ready.emit(path)
        self.finished.emit()


class _ColourBarDialog(QFrame):
    """Small form to configure a LUT intensity calibration bar (colour bar).

    A QFrame (not a bare QWidget) is used as the container on purpose — a plain
    QWidget container can crash PyQt6 with 0xC0000409.
    """

    # A short, curated menu of common LUTs; the combo is editable so any LUT
    # name accepted by set_lut (all 227) can be typed in as well.
    _COMMON_LUTS = [
        "GRAY", "RED", "GREEN", "BLUE", "YELLOW", "CYAN", "MAGENTA", "ORANGE",
        "AFM_HOT", "RED_HOT", "GREEN_HOT", "BLUE_HOT", "RAINBOW_1",
        "MATPLOTLIB_viridis", "MATPLOTLIB_plasma", "MATPLOTLIB_inferno",
        "MATPLOTLIB_magma", "MATPLOTLIB_jet", "MATPLOTLIB_turbo",
        "GRAY_INVERTED", "MATPLOTLIB_viridis_r",
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        grid = QGridLayout(self)
        r = 0

        self.lut_combo = QComboBox(self)
        self.lut_combo.setEditable(True)
        self.lut_combo.addItems(self._COMMON_LUTS)
        grid.addWidget(QLabel("LUT:", self), r, 0)
        grid.addWidget(self.lut_combo, r, 1); r += 1

        self.vmin_edit = QLineEdit("0", self)
        grid.addWidget(QLabel("Min value:", self), r, 0)
        grid.addWidget(self.vmin_edit, r, 1); r += 1

        self.vmax_edit = QLineEdit("255", self)
        grid.addWidget(QLabel("Max value:", self), r, 0)
        grid.addWidget(self.vmax_edit, r, 1); r += 1

        self.label_edit = QLineEdit("", self)
        self.label_edit.setPlaceholderText("e.g. Intensity (a.u.)")
        grid.addWidget(QLabel("Axis label:", self), r, 0)
        grid.addWidget(self.label_edit, r, 1); r += 1

        self.orientation_combo = QComboBox(self)
        self.orientation_combo.addItems(["vertical", "horizontal"])
        grid.addWidget(QLabel("Orientation:", self), r, 0)
        grid.addWidget(self.orientation_combo, r, 1); r += 1

        self.ticks_edit = QLineEdit("", self)
        self.ticks_edit.setPlaceholderText("optional, e.g. 0, 128, 255")
        grid.addWidget(QLabel("Ticks:", self), r, 0)
        grid.addWidget(self.ticks_edit, r, 1); r += 1

        self.tick_labels_edit = QLineEdit("", self)
        self.tick_labels_edit.setPlaceholderText("optional, e.g. low, , high")
        grid.addWidget(QLabel("Tick labels:", self), r, 0)
        grid.addWidget(self.tick_labels_edit, r, 1); r += 1

    def values(self) -> dict:
        """Parse the form into build_calibration_bar_script() kwargs.

        Raises ValueError with a friendly message on bad input.
        """
        lut = self.lut_combo.currentText().strip()
        if not lut:
            raise ValueError("Please choose a LUT.")
        try:
            vmin = float(self.vmin_edit.text())
            vmax = float(self.vmax_edit.text())
        except ValueError:
            raise ValueError("Min and Max must be numbers.")

        def _split(text):
            return [p.strip() for p in text.split(",")] if text.strip() else None

        ticks_raw = _split(self.ticks_edit.text())
        ticks = None
        if ticks_raw is not None:
            try:
                ticks = [float(t) for t in ticks_raw]
            except ValueError:
                raise ValueError("Ticks must be a comma-separated list of numbers.")

        tick_labels = _split(self.tick_labels_edit.text())
        if tick_labels is not None and ticks is not None and \
                len(tick_labels) != len(ticks):
            raise ValueError("Tick labels must match the number of ticks.")

        return {
            "lut": lut, "vmin": vmin, "vmax": vmax,
            "label": self.label_edit.text().strip(),
            "orientation": self.orientation_combo.currentText(),
            "ticks": ticks, "tick_labels": tick_labels,
        }


class _JournalDialog(QFrame):
    """Pick a journal (or a custom column width) + options for the journal
    compliance / apply-guidelines / resolution tools."""

    @staticmethod
    def journal_names():
        """Built-in presets, then the journal styles imported from a journal's
        own guidelines (QC → Journal styles…)."""
        from pyfigures.mcp_tools.core import _JOURNAL_PRESETS
        names = list(_JOURNAL_PRESETS)
        try:
            from pyfigures.journal_styles import list_styles
            names += [s["use_as"] for s in list_styles() if s["use_as"] not in names]
        except Exception:
            logger.error('could not read the saved journal styles:\n' + traceback.format_exc())
        return names

    def __init__(self, parent=None, with_apply_options=False):
        super().__init__(parent)
        grid = QGridLayout(self)
        r = 0
        self._JOURNALS = self.journal_names()

        self.journal_combo = QComboBox(self)
        self.journal_combo.addItem("(custom width)")
        self.journal_combo.addItems(self._JOURNALS)
        self.journal_combo.setCurrentText("nature")
        grid.addWidget(QLabel("Journal:", self), r, 0)
        grid.addWidget(self.journal_combo, r, 1); r += 1

        import_btn = QPushButton("Import a journal from its web page…", self)
        import_btn.setToolTip("Paste the figure guidelines of a journal's web page: its sizes "
                              "and rules become a journal you can choose here")
        import_btn.clicked.connect(self._import_journal)
        grid.addWidget(import_btn, r, 1); r += 1

        self.column_combo = QComboBox(self)
        grid.addWidget(QLabel("Column:", self), r, 0)
        grid.addWidget(self.column_combo, r, 1); r += 1

        self.width_mm_edit = QLineEdit("", self)
        self.width_mm_edit.setPlaceholderText("only if journal = custom, e.g. 85")
        grid.addWidget(QLabel("Custom width (mm):", self), r, 0)
        grid.addWidget(self.width_mm_edit, r, 1); r += 1
        self._stored_column = None
        self._select_stored_target(getattr(parent, 'current_file', None))

        self.min_dpi_edit = QLineEdit("300", self)
        grid.addWidget(QLabel("Min DPI:", self), r, 0)
        grid.addWidget(self.min_dpi_edit, r, 1); r += 1

        self.min_font_edit = QLineEdit("7", self)
        grid.addWidget(QLabel("Min font (pt):", self), r, 0)
        grid.addWidget(self.min_font_edit, r, 1); r += 1

        # the journal's own maximum height is used when this is empty
        self.max_height_edit = QLineEdit("", self)
        self.max_height_edit.setToolTip("Maximum figure height in mm (caption excluded). Empty: the "
                                        "journal's own maximum, when its page gives one.")
        grid.addWidget(QLabel("Max height (mm):", self), r, 0)
        grid.addWidget(self.max_height_edit, r, 1); r += 1

        self.with_apply_options = with_apply_options
        if with_apply_options:
            self.panel_labels_check = QCheckBox("Add panel letters (a, b, c…)", self)
            grid.addWidget(self.panel_labels_check, r, 0, 1, 2); r += 1
            # a figure taller than the journal's maximum height: the user decides
            self.fit_height_combo = QComboBox(self)
            self.fit_height_combo.addItem("Narrow it until the height fits", "shrink")
            self.fit_height_combo.addItem("Use the widest journal column it fits in", "column")
            self.fit_height_combo.addItem("Keep the column width (too tall)", "off")
            self.fit_height_combo.setToolTip("Used only when the journal gives a maximum height "
                                             "and the figure is taller at the chosen width")
            grid.addWidget(QLabel("If too tall:", self), r, 0)
            grid.addWidget(self.fit_height_combo, r, 1); r += 1

        self.style_label = QLabel("", self)
        self.style_label.setWordWrap(True)
        grid.addWidget(self.style_label, r, 0, 1, 2); r += 1
        self.journal_combo.currentTextChanged.connect(self._journal_changed)
        self._journal_changed(self.journal_combo.currentText())
        self._select_column(self._stored_column)

    def column(self):
        """The chosen column ('single' / '1.5' / 'double' / 'triple' or a
        journal style's own width label)."""
        return self.column_combo.currentData() or self.column_combo.currentText()

    def _select_column(self, column):
        if not column:
            return
        for i in range(self.column_combo.count()):
            if self.column_combo.itemData(i) == column:
                self.column_combo.setCurrentIndex(i)
                return

    def _journal_changed(self, name):
        """Only the column sizes this journal's page gives (built-in preset or
        imported style), each with its width; a style also fills in its
        minimum DPI / font size."""
        from pyfigures.journal_styles import journal_info as journal_lookup
        from pyfigures.journal_styles import user_style_for, min_value
        current = self.column()
        self.column_combo.blockSignals(True)
        self.column_combo.clear()
        info = journal_lookup(name) if name != "(custom width)" else {"status": "custom"}
        for col, mm in (info.get("columns_mm") or {}).items():
            self.column_combo.addItem(f"{col} — {mm:g} mm", col)
        for col, mm in (info.get("estimated_mm") or {}).items():
            # a journal giving only a full width: half page, flagged as an estimate
            self.column_combo.addItem(f"{col} — {mm:g} mm (estimated, not on the journal's page)",
                                      col)
        self.column_combo.setEnabled(info["status"] != "custom")
        style = user_style_for(name) if info["status"] == "saved_style" else None
        if style is None:
            from pyfigures.mcp_tools.core import _journal_text_rules
            limits = _journal_text_rules(name).get("text")
            self.min_font_edit.setText(f"{limits[0]:g}" if limits else "7")
            src = (info.get("source") or {}).get("says", "")
            self.style_label.setText(f"<i>From the journal's page: {src}</i>" if src else "")
        else:
            cols = info.get("columns_mm") or {}
            for rule in style["rules"]:
                if rule["kind"] == "width" and rule["unit"] == "mm" \
                        and rule["label"] not in cols and rule["value"] not in cols.values():
                    self.column_combo.addItem(f"{rule['label']} — {rule['value']:g} mm",
                                              rule["label"])
            dpi = min_value(style, "resolution", r"photo|halftone|colou?r|gr[ae]y|image|raster|combination")
            font = min_value(style, "font_size")
            if dpi:
                self.min_dpi_edit.setText(f"{dpi[0]:g}")
            if font:
                self.min_font_edit.setText(f"{font[0]:g}")
            self.style_label.setText(
                f"<i>Journal style imported from its guidelines ({style['status']}, "
                f"{style['stage']} stage, {len(style['rules'])} rules).</i>")
        if info.get("max_height_mm"):
            self.style_label.setText(self.style_label.text()
                                     + f"<br><i>Maximum height {info['max_height_mm']:g} mm.</i>")
            self.max_height_edit.setPlaceholderText(f"journal's: {info['max_height_mm']:g}")
        else:
            self.max_height_edit.setPlaceholderText("none given by the journal, e.g. 230")
        self._select_column(current)
        self.column_combo.blockSignals(False)

    def _import_journal(self):
        """Open the journal-style editor; the journals list then includes
        what was saved."""
        from pyfigures.gui.journal_style_editor import JournalStyleEditor
        dialog = JournalStyleEditor(self)
        dialog.exec_() if hasattr(dialog, 'exec_') else dialog.exec()
        current = self.journal_combo.currentText()
        self._JOURNALS = self.journal_names()
        self.journal_combo.blockSignals(True)
        self.journal_combo.clear()
        self.journal_combo.addItem("(custom width)")
        self.journal_combo.addItems(self._JOURNALS)
        saved = getattr(dialog, "last_saved", None)
        self.journal_combo.setCurrentText(saved or current)
        self.journal_combo.blockSignals(False)
        self._journal_changed(self.journal_combo.currentText())

    def _select_stored_target(self, pyf_path):
        """Open on the target the figure was last sized for (journal + column,
        or a custom width), as the MCP checks do."""
        if not pyf_path:
            return
        from pyfigures.mcp_tools.core import _stored_target
        target = _stored_target(pyf_path)
        if not target:
            return
        if target.get("journal") in self._JOURNALS:
            self.journal_combo.setCurrentText(target["journal"])
            self._stored_column = str(target.get("column", "single"))
        else:
            self.journal_combo.setCurrentText("(custom width)")
            self.width_mm_edit.setText(f"{float(target['width_mm']):g}")

    def values(self) -> dict:
        journal = self.journal_combo.currentText()
        out = {"column": self.column()}
        if journal == "(custom width)":
            txt = self.width_mm_edit.text().strip()
            if not txt:
                raise ValueError("Enter a custom width in mm, or pick a journal.")
            try:
                out["width_mm"] = float(txt)
            except ValueError:
                raise ValueError("Custom width must be a number (mm).")
        else:
            out["journal"] = journal
        try:
            out["min_dpi"] = int(self.min_dpi_edit.text())
            out["min_font_pt"] = float(self.min_font_edit.text())
        except ValueError:
            raise ValueError("Min DPI must be an integer and min font a number.")
        height = self.max_height_edit.text().strip()
        if height:
            try:
                out["max_height_mm"] = float(height)
            except ValueError:
                raise ValueError("Max height must be a number (mm).")
        if self.with_apply_options:
            out["add_panel_labels"] = self.panel_labels_check.isChecked()
            out["fit_height"] = self.fit_height_combo.currentData()
        return out


class _ScaleBarAllDialog(QFrame):
    """Configure a scale bar to apply to every panel at once."""

    def __init__(self, parent=None):
        super().__init__(parent)
        grid = QGridLayout(self)
        r = 0
        self.width_edit = QLineEdit("10", self)
        grid.addWidget(QLabel("Bar length (in units):", self), r, 0)
        grid.addWidget(self.width_edit, r, 1); r += 1
        self.unit_edit = QLineEdit("µm", self)
        grid.addWidget(QLabel("Unit:", self), r, 0)
        grid.addWidget(self.unit_edit, r, 1); r += 1
        info = QLabel("Each image uses its own pixel size: the one in its file (TIFF, CZI, LIF…) or "
                      "the one set in its editor. An image without any gets a bar in pixels "
                      "('10 px'), not in µm.", self)
        info.setWordWrap(True)
        grid.addWidget(info, r, 0, 1, 2); r += 1
        # the value is units PER PIXEL (the field said "pixels per unit")
        self.px_edit = QLineEdit("", self)
        self.px_edit.setPlaceholderText("optional, e.g. 0.16 (µm per pixel)")
        grid.addWidget(QLabel("Pixel size (unit per pixel):", self), r, 0)
        grid.addWidget(self.px_edit, r, 1); r += 1
        self.px_scope_combo = QComboBox(self)
        self.px_scope_combo.addItem("only for images without a pixel size", "missing")
        self.px_scope_combo.addItem("for every image (replaces their own)", "all")
        self.px_scope_combo.setToolTip("What the pixel size typed above applies to. Replacing a "
                                       "pixel size read from the image file is rarely right.")
        grid.addWidget(QLabel("Use it:", self), r, 0)
        grid.addWidget(self.px_scope_combo, r, 1); r += 1
        self.placement_combo = QComboBox(self)
        self.placement_combo.addItems(["bottom right", "bottom left",
                                       "top right", "top left"])
        grid.addWidget(QLabel("Placement:", self), r, 0)
        grid.addWidget(self.placement_combo, r, 1); r += 1

    def values(self) -> dict:
        try:
            width = float(self.width_edit.text())
        except ValueError:
            raise ValueError("Bar length must be a number.")
        out = {"bar_width_in_units": width,
               "unit": self.unit_edit.text().strip() or "µm",
               "placement": self.placement_combo.currentText()}
        px = self.px_edit.text().strip()
        if px:
            try:
                out["px_to_unit"] = float(px)
            except ValueError:
                raise ValueError("The pixel size must be a number (unit per pixel).")
            out["px_to_unit_scope"] = self.px_scope_combo.currentData()
        return out


class _RemapPathsDialog(QFrame):
    """Rewrite a path prefix on every image filename in the figure."""

    def __init__(self, parent=None, old_prefix=""):
        super().__init__(parent)
        grid = QGridLayout(self)
        self.old_edit = QLineEdit(old_prefix, self)
        self.old_edit.setPlaceholderText(r"e.g. C:\old\data")
        self.new_edit = QLineEdit("", self)
        self.new_edit.setPlaceholderText(r"e.g. D:\new\data")
        grid.addWidget(QLabel("Old path prefix:", self), 0, 0)
        grid.addWidget(self.old_edit, 0, 1)
        grid.addWidget(QLabel("New path prefix:", self), 1, 0)
        grid.addWidget(self.new_edit, 1, 1)

    def values(self) -> dict:
        old = self.old_edit.text()
        new = self.new_edit.text()
        if not old:
            raise ValueError("Enter the old path prefix to replace.")
        return {"old_prefix": old, "new_prefix": new}


class EZFIG_GUI(QMainWindow):
    # stop_threads = False
    spinBoxEnterPressed = Signal()

    def __init__(self, parent=None, headless=False):
        """*headless*: a hidden window that only exports or edits a file
        (render_headless, headless_ops), not one the user opened."""
        super().__init__(parent)


        # self.threadpool = QThreadPool()

        # if sys.platform == "darwin":
        #     self.ctrl_key = "Meta"  # Command key on macOS
        # else:
        #     self.ctrl_key = "Ctrl" # Control key on other platforms
        self.ctrl_key = getCtrlModifierAsString()

        # file-state tracking (must exist before initUI sets the window title)
        self.current_file = None
        self._dirty = False
        self._headless = headless

        self.row_or_col_assembly_widget()  # the widget that contain the row or col panels
        self.initUI()
        from pyfigures.gui.theme import load_saved_theme, notifier as _theme_notifier
        self._reload_toolbar_icons(load_saved_theme())
        # the OS switching light / dark while on System (auto), or another window's menu
        _theme_notifier().changed.connect(self._on_theme_changed)
        self._active_img_loaders = []
        QApplication.instance().aboutToQuit.connect(self._stop_all_img_loaders)
        _OPEN_WINDOWS.add(self)
        Image2D.page_size_changed = _repack_after_plot_reshaped
        self.color_assistant = None  # Add this line

        self.activate_or_reset_undo_redo()
        self.save_state(show_popup=False)  # maybe not needed
        self._mark_clean()  # a freshly launched, empty figure has nothing to save yet
        self.setAcceptDrops(True)  # we accept DND but just to transfer it to the current list handlers!!!

        # TODO --> add a single tip with all at the beginning and then randomly change tip with a timer maybe add a check both for auto next or alike
        self.tips = [
            # key tips
            "Video demos available at https://www.youtube.com/playlist?list=PLCtF2DKlhKYd6oz6qZPgA_WrD025q5Bl7",
            "To load images, drag and drop them onto the software.",
            "Combine two images or groups by selecting one and dragging it onto the other.",
            "In this tool, clicking on an object selects the top parent, and each subsequent click selects a more nested element.",
            "Extrude an image/group from its parent by dragging and dropping it onto the background.",
            "View available actions by right-clicking on an image/group.",
            "Edit/annotate an image by double-clicking on it.",
            "Edit a text by double-clicking on it.",
            "You can link a Python script to an image, enabling you to import unsupported formats and/or plot matplotlib graphs. To do this, double-click on an image to edit it and go to the script tab to enter your script. Within the script, you can access `self.filename` to get the associated file(s). End your script with `self.img = your_script_generated_np_array_or_matplotlib_fig`.",
            "To revert an error, use " + self.ctrl_key + "+Z. To redo, use " + self.ctrl_key + "+Shift+Z or " + self.ctrl_key + "+Y.",
            "Use the keyboard arrows to rearrange/reorder elements within a figure or groups.",
            "Contact: benoit.aigouy@gmail.com",
            # less important tips
            "Edit a scale bar by double-clicking on it.",
            "Convert a figure to a template using the template menu or by right-clicking on a selection for partial conversion. This allows for easy recycling of a figure layout and mass production. Then, drag and drop image(s)/file(s) onto the template to assign them to the template.",
            "Did you know that files can be consolidated? This means that all the files associated with a figure will be saved in a .files folder. Please ensure that .pyf and .files are always kept together. Also, avoid mixing consolidated images and non-consolidated ones in a figure.",
            "It is possible to draw Regions of Interest (ROIs) on an image. You can add text at predefined and floating positions to an image. Just double click on an image to access its annotations.",
            "Shapes associated with an image can be reordered. Drag and drop items in the layers list.",
            "Pressing Delete can remove the selected annotation from an image.",
            "Pressing Delete can remove the selection from the current figure.",
            "Did you know that there is a list of shortcuts available in the help menu?",
            "To add labels above or below an image group, select it, right-click to open the menu, and then choose the appropriate entry in the context menu.",
            "To add text labels to your group, right click on it and select the appropriate entry.",
            "This tool automatically adjusts the layout for you.",
            "To adjust an element's width, select it and set the new size in the menu bar. To resize the entire figure, leave nothing selected and set the size in the menu bar.",
            "To disable automated lettering, uncheck the box in the menu bar.",
            "The .pyf file format is a type of XML/text format, making it suitable for serialization purposes.",
            "The .pyf file saves the path of associated files, but not the files themselves. To store associated files as well, use the consolidation feature.",
            "Always move the .pyf file and the .files folder together when working with a consolidated .pyf file, otherwise links will be lost!",
            "You can export files as vector formats (PDF, SVG) or as raster images (TIF, PNG, JPG) from the file menu.",
            "The default file format for saving in this tool is .pyf, which is a pure XML/text format.",
            "To begin automated lettering from a specific letter, change the letter in the menu bar.",
            "To use capital letters for automated lettering, enter 'A' in the menu bar.",
            "Select a group then press shift on another group, all the groups in between will be selected.",
            "Select a group then press " + self.ctrl_key + " to add (an)other group(s) to the current selection.",
        ]

        first_tip = "\n<br><br>-".join(self.tips[:12])
        first_tip = '-' + first_tip
        self.tips = [f'<b>Tip {iii}: </b>{tip}' for iii, tip in enumerate(self.tips, start=1)]
        self.tips.insert(0, first_tip)

        # dialog = TipDialog(self, self.tips)
        # dialog.exec_()
        # Show the TipDialog at launch (using a QTimer to avoid recursion)
        # QTimer.singleShot(0, lambda: self.show_tips())
        from pyfigures.gui.user_prefs import load_auto_show_tips
        if load_auto_show_tips():
            QTimer.singleShot(0, self.show_tips)

        # the MCP HTTP server, if the user asked for it to start with PyFigures
        # (Tools > MCP server…); one started here is stopped at close
        self._started_mcp_http = False
        try:
            from pyfigures.assistant import ai_features_enabled
            # not in the no-AI build: it hides the MCP dialog, the only way to turn the
            # autostart off, and promises to share nothing (review 2026-12-17); not in an
            # export's hidden window: it ends without a close, so the server stayed for good
            if ai_features_enabled() and not headless:
                from pyfigures.gui.mcp_server_dialog import autostart_http_server
                self._started_mcp_http = autostart_http_server()
        except Exception:
            traceback.print_exc()

        from pyfigures.gui.tutorial import TutorialController
        self._tutorial = TutorialController(self)
        # "Show me how" guides (Help menu); the mailbox that lets the MCP
        # server / command line ask for one is opened by the app launch only
        # (open_guide_mailbox), never by headless renders or tests
        from pyfigures.gui.show_me_how import GuideRunner
        self._guides = GuideRunner(self)
        self._guide_mailbox = None

        # We create an image store to spare resources
        if True: # this takes even more memory as of now but I should be able to improve that in the future
            ImageCentralStore.init() # force in mem store to speed up the process

        # recovery copies of unsaved work, offered after a crash (not in headless windows)
        from pyfigures.gui import autosave as _autosave
        _autosave.install(self)

        # Install the event filter on the central widget
        # self.event_filter = WheelEventFilter()
        # self.installEventFilter(self.event_filter)


    def _new_document(self):
        """The window now shows another figure (Save As keeps the same one): what the chat did
        to the previous one is not undone here."""
        import uuid
        self._document_id = uuid.uuid4().hex

    def activate_or_reset_undo_redo(self):
        self.undo_stack = []
        self.redo_stack = []
        self.current_index = 0
        self.counter = 0
        self.last_called_state = None
        self.current_file = None
        self._new_document()
        self._recovered_from = None      # the file a recovered figure comes from ('' if none)

        # remove the undo files of the previous session before dropping the reference
        if getattr(self, 'temp_dir', None) is not None:
            cleanup_temp_dir(self.temp_dir)

        # this is a trick to make sure that this will ultimately be cleaned even if soft crashes, exactly what I wanted to have!!!
        self.temp_dir = tempfile.TemporaryDirectory()
        atexit.register(cleanup_temp_dir, self.temp_dir)

        self.update_button_state()

    def initUI(self):
        try:
            screen = QApplication.desktop().screenNumber(QApplication.desktop().cursor().pos())
            centerPoint = QApplication.desktop().screenGeometry(screen).center()
        except Exception:
            from qtpy.QtGui import QGuiApplication
            centerPoint = QGuiApplication.primaryScreen().geometry().center()

        # should even fit on old computer screens (1024x768)
        window_width = 980
        window_height = 720
        self.setGeometry(
            QRect(centerPoint.x() - int(window_width / 2), centerPoint.y() - int(window_height / 2),
                  window_width,
                  window_height))

        from pyfigures.icons import app_icon
        self.setWindowIcon(app_icon('pyfigures'))

        # zoom parameters
        self._update_window_title()

        # this is the default paint window of TA
        self.paint = scrollable_EZFIG(add_status_bar=False)  # these two things eat up a lot of space and makes it not necessarily nice
        self.paint.EZFIG_panel.selectionChanged.connect(self.selectionUpdated)
        self.paint.EZFIG_panel.informative_message_required.connect(self.show_popup)
        self.paint.EZFIG_panel.undo_redo_save_required.connect(self.save_state)
        self.paint.EZFIG_panel.update_text_rows.connect(self.arrange_text_rows)
        self.paint.EZFIG_panel.focus_required.connect(
            self.paint.scroll_to_item)  # REALLY NO CLUE WHY THAT DOES NOT WORK UNLESS I PRESS CTRL T --> and REALLY NO CLUE HOW TO FIX THAT but low priority bug!!!
        self.paint.EZFIG_panel.update_letters_required.connect(self.update_letters)
        self.paint.EZFIG_panel.force_update_size_of_parent.connect(self.update_size_of_object)
        self.paint.EZFIG_panel.page_fit_required.connect(self.fit_new_layout_to_page)
        self.paint.EZFIG_panel.open_lettering_parameters.connect(self.change_lettering_parameters)
        self.paint.EZFIG_panel.force_update_store.connect(self.force_update_store)
        self.paint.EZFIG_panel.force_silent_spinner_update_in_parent.connect(self.force_silent_spinner_update_in_parent)
        # self.paint.EZFIG_panel.templatify_figure.connect(self.templatify_figure)

        # plain letters (no box): black or white, picked from the image under them
        self.serializable_font = SerializableQFont(background=None)
        # data plots that follow the labels read their font and size from this figure
        # (weakly: a strong reference kept every closed window alive, timers and all)
        import weakref
        from batoolset.drawings.shapes import image2d as _image2d
        _style = weakref.WeakMethod(self._label_text_style)
        _image2d.label_text_style_source = lambda: (_style() or (lambda: None))()

        self.list = []  # now this is the currently dragged object

        self.setCentralWidget(self.paint)
        statusBar = self.statusBar()  # sets an empty status bar --> then can add messages in it
        self.paint.statusBar = statusBar

        self.pbar = QProgressBar(self)
        self.pbar.setToolTip('Image loading progress')
        self.pbar.setMaximumWidth(200)
        self.pbar.setTextVisible(True)
        self.pbar.hide()
        statusBar.addPermanentWidget(self.pbar)
        # Fit / 100 % / − / zoom % / + floating over the bottom-left corner of the figure
        # area (the chat is on the right); Ctrl + wheel zooms (gui/zoom_bar.py)
        from pyfigures.gui.zoom_bar import ZoomBar
        self.zoom_bar = ZoomBar(self.paint, self.paint.scrollArea)
        m = self.paint.layout().contentsMargins()
        self.paint.layout().setContentsMargins(m.left(), m.top(), m.right(), 2)   # less empty grey at the bottom

        # NB: window shortcuts, not application ones: in the image editor (its
        # own dialog) Ctrl+Z / Delete / Ctrl +/- reached the figure, or clashed
        # with the editor's own keys and neither ran ('ambiguous shortcut')
        # the esc key removes the selection --> can be useful when the selection takes the whole screen
        escShortcut = QShortcut(QKeySequence(Qt.Key_Escape), self)
        escShortcut.activated.connect(self.paint.EZFIG_panel.remove_sel)
        escShortcut.setContext(Qt.WindowShortcut)  # make sure the shorctut always remain active

        delShortcut = QShortcut(QKeySequence(Qt.Key_Delete), self)
        delShortcut.activated.connect(self.paint.EZFIG_panel.delete_selection)
        delShortcut.setContext(Qt.WindowShortcut)  # make sure the shorctut always remain active

        del2Shortcut = QShortcut(QKeySequence(Qt.Key_Backspace),
                                 self)  # maybe use that to move left and the space bar to move right so that the arrows can be kept for moving elements verys slowly ???
        del2Shortcut.activated.connect(self.paint.EZFIG_panel.delete_selection)
        del2Shortcut.setContext(Qt.WindowShortcut)  # make sure the shorctut always remain active

        # spaceBarShortcut = QShortcut(QKeySequence(Qt.Key_Space), self) # use it or remove it TODO
        # spaceBarShortcut.activated.connect(self.paint.EZFIG_panel.space_bar_pressed)
        # spaceBarShortcut.setContext(Qt.WindowShortcut)

        self._up_shortcut = QShortcut(QKeySequence(Qt.Key_Up), self)  # use it or remove it TODO
        self._up_shortcut.activated.connect(self.paint.EZFIG_panel.up_pressed)
        self._up_shortcut.setContext(Qt.WindowShortcut)

        self._down_shortcut = QShortcut(QKeySequence(Qt.Key_Down), self)  # use it or remove it TODO
        self._down_shortcut.activated.connect(self.paint.EZFIG_panel.down_pressed)
        self._down_shortcut.setContext(Qt.WindowShortcut)

        self._left_shortcut = QShortcut(QKeySequence(Qt.Key_Left), self)  # use it or remove it TODO
        self._left_shortcut.activated.connect(self.paint.EZFIG_panel.left_pressed)
        self._left_shortcut.setContext(Qt.WindowShortcut)

        self._right_shortcut = QShortcut(QKeySequence(Qt.Key_Right), self)  # use it or remove it TODO
        self._right_shortcut.activated.connect(self.paint.EZFIG_panel.right_pressed)
        self._right_shortcut.setContext(Qt.WindowShortcut)

        # print('QKeySequence.Copy',QKeySequence.Copy)
        # duplicate_shortcut = QKeySequence.Copy  # Start with the Copy shortcut (Ctrl+C or Command+C)
        # duplicate_shortcut = QKeySequence(duplicate_shortcut[0].replace("C", "D"))
        # print(duplicate_shortcut)

        # Platform-specific key sequence
        ctrl_D_shortcut = QShortcut(QKeySequence(f"{self.ctrl_key}+D"), self)
        ctrl_D_shortcut.activated.connect(self.paint.EZFIG_panel.duplicate_sel)
        ctrl_D_shortcut.setContext(Qt.WindowShortcut)

        ctrl_V_shortcut = QShortcut(QKeySequence(f"{self.ctrl_key}+V"), self)
        ctrl_V_shortcut.activated.connect(self.paste)
        ctrl_V_shortcut.setContext(Qt.WindowShortcut)

        # Create a shortcut for Ctrl+S and connect it to the save_pzf method
        save_shortcut = QShortcut(QKeySequence(f"{self.ctrl_key}+S"), self)
        save_shortcut.activated.connect(self.save_pyfigures)
        save_shortcut.setContext(Qt.WindowShortcut)

        undo_shortcut = QShortcut(QKeySequence(f"{self.ctrl_key}+Z"), self)
        undo_shortcut.activated.connect(self.undo)
        undo_shortcut.setContext(Qt.WindowShortcut)

        redo_shortcut = QShortcut(QKeySequence(f"{self.ctrl_key}+Shift+Z"), self)
        redo_shortcut.activated.connect(self.redo)
        redo_shortcut.setContext(Qt.WindowShortcut)

        redo_shortcut2 = QShortcut(QKeySequence(f"{self.ctrl_key}+Y"), self)
        redo_shortcut2.activated.connect(self.redo)
        redo_shortcut2.setContext(Qt.WindowShortcut)

        select_all_shortcut = QShortcut(QKeySequence(f"{self.ctrl_key}+A"), self)
        select_all_shortcut.activated.connect(self.select_all)
        select_all_shortcut.setContext(Qt.WindowShortcut)

        self.blinker = Blinker()
        self.to_blink_after_worker_execution = None
        self.threading_enabled = True

        self.overlay = Overlay(self.centralWidget())  # maybe ok if draws please wait somewhere
        self.overlay.hide()

        self.mainToolBar = QToolBar(self)
        self.mainToolBar.setObjectName("mainToolBar")
        # its show/hide entry in the menu-bar right-click menu had no text
        self.mainToolBar.setWindowTitle("Toolbar")
        self.mainToolBar.toggleViewAction().setText("Show the toolbar")
        self.addToolBar(Qt.TopToolBarArea, self.mainToolBar)

        self.new_ico = QAction(get_icon('mdi.newspaper-plus', color_disabled='lightgray'), 'New figure', self)  # 'mdi.new-box'
        self.new_ico.triggered.connect(self.new_fig)

        self.open_ico = QAction(get_icon('fa.folder-open-o', color_disabled='lightgray'), 'Open', self)  # 'mdi.new-box'
        self.open_ico.setToolTip('Open a .pyf figure, replacing the current one')
        self.open_ico.triggered.connect(lambda: self.open_figure(append=False))

        self.save_in_bar = QAction(get_icon('fa.save', color_disabled='lightgray'), 'Save', self)
        self.save_in_bar.triggered.connect(self.save_pyfigures)

        self.export_as_tif_ico = QAction(get_icon('mdi.export', color_disabled='lightgray'), 'Export as raster image',
                                         self)
        self.export_as_tif_ico.triggered.connect(self.export_as_tif)

        # Create QComboBox for 'Fit to'
        fit_to_label = QLabel("Width:")
        self.fit_to_combo = QComboBox()
        self.fit_to_combo.addItems(["Width", "Height"])
        if False:
            fit_to_label = QLabel("Fit to:")
            size_label = QLabel("Size:")

        self.size_spinbox = QSpinBox()

        self.size_spinbox.installEventFilter(self)
        self.size_spinbox.setRange(32, 4096)
        self.size_spinbox.setValue(512)  # 21 cm is 595 px
        self.size_spinbox.valueChanged.connect(
            self.on_size_spinbox_value_changed)  # spinbox value finished is so much better

        # self.force_update_layout_button =QPushButton(self)
        # self.force_update_layout_button.setIcon(get_icon('fa.check', color_disabled='lightgray'))
        # self.force_update_layout_button.setText('Sel')
        # self.force_update_layout_button.setStyleSheet("""
        #     QPushButton {
        #         border: none;
        #         background-color: transparent;
        #     }
        #     QPushButton:pressed {
        #         background-color: lightgray;
        #     }
        # """)
        self.force_update_layout_button = QAction(get_icon('fa.check', color_disabled='lightgray'),
                                                  'Update selection size', self)
        # self.force_update_layout_button_associated = QAction('All', self)
        # short labels: the toolbar must fit (the tooltip says it in full)
        self.force_update_layout_button_associated = QLabel('→ all', self)
        self.force_update_layout_button_associated.setToolTip('The width applies to the whole figure')
        self.force_update_layout_button.triggered.connect(self.on_size_spinbox_value_changed_delayed)
        # self.force_update_layout_button_associated.triggered.connect(self.on_size_spinbox_value_changed_delayed)
        # self.force_update_layout_button.clicked.connect(self.on_size_spinbox_value_changed_delayed)


        self.main_space_spinner_changed_timer = QTimer(self)
        self.main_space_spinner_changed_timer.setSingleShot(True)
        self.main_space_spinner_changed_timer.setInterval(800)  # Delay in milliseconds (e.g., 500ms)
        self.main_space_spinner_changed_timer.timeout.connect(self.update_space_and_paint)

        space_label = QLabel('Gap:')
        self.main_space_spinner =  QSpinBox()
        self.main_space_spinner.setRange(0, 1024)
        self.main_space_spinner.setValue(3)  # 21 cm is 595 px
        # launch a timer and update
        self.main_space_spinner.valueChanged.connect(self.update_space_and_paint_delayed)

        # figure-wide background: fills the gaps between panels (none = transparent)
        self.page_background_button = QToolButton()
        self.page_background_button.setText('Bg')
        self.page_background_button.setPopupMode(QToolButton.InstantPopup)
        bg_menu = QMenu(self.page_background_button)
        for name, value in (('None (transparent)', None), ('White', 0xFFFFFF),
                            ('Black', 0x000000)):
            bg_menu.addAction(name).triggered.connect(
                lambda _checked=False, v=value: self._choose_page_background(v))
        bg_menu.addAction('Other colour…').triggered.connect(
            lambda _checked=False: self._choose_page_background('picker'))
        self.page_background_button.setMenu(bg_menu)
        self.page_background_button.setToolTip(
            'Figure background — the colour between panels and around them '
            '(transparent by default in PNG/TIFF)')


        # Set up a timer to delay the execution of the code in the valueChanged slot
        self.value_changed_timer = QTimer(self)
        self.value_changed_timer.setSingleShot(True)
        self.value_changed_timer.setInterval(800)  # Delay in milliseconds (e.g., 500ms)
        self.value_changed_timer.timeout.connect(self.on_size_spinbox_value_changed_delayed)

        # self.spinBoxEnterPressed.connect(self.on_spin_box_enter_pressed) # the pb of this is that if the value is changed it and also one presses enter then the button is called twice -−> so better put a button that would be simpler
        self.spinBoxEnterPressed.connect(
            self.on_size_spinbox_value_changed)  # use the same timer to avoid having issues with the size being executed twice to avoid  # the pb of this is that if the value is changed it and also one presses enter then the button is called twice -−> so better put a button that would be simpler
        # Create value label
        self.value_label = QLabel(f'px {chr(8776)}18.06')

        # Create combobox for units
        self.unit_combobox = QComboBox(self)
        self.unit_combobox.addItems(["mm", "Cm", "Inches"])      # mm by default, as journals
        self.unit_combobox.setToolTip("Unit of the printed size shown on the left (journals give "
                                      "widths in mm; QC → Apply journal guidelines sets them)")
        self.unit_combobox.currentIndexChanged.connect(self.update_size_in_unit)
        self.update_size_in_unit()

        # Create QCheckBox for 'Auto Positioning'
        if False:
            self.auto_positioning_checkbox = QCheckBox("Auto Positioning")
            self.auto_positioning_checkbox.setChecked(True)

        # Create undo and redo buttons

        self.undo_button = QAction(get_icon('fa5s.undo', color_disabled='lightgray'), 'Undo', self)
        self.redo_button = QAction(get_icon('fa5s.redo', color_disabled='lightgray'), 'Redo', self)
        self.undo_button.triggered.connect(self.undo)
        self.redo_button.triggered.connect(self.redo)

        self.auto_lettering_checkbox = QCheckBox('Letters', self)    # short: the toolbar must fit
        self.auto_lettering_checkbox.setChecked(True)
        # Connect the stateChanged signal to the on_state_changed method
        self.auto_lettering_checkbox.stateChanged.connect(self.paint.EZFIG_panel.update)

        # Create a line edit
        self.letter_line_edit = QLineEdit(self)
        self.letter_line_edit.setText('a')
        # Limit the size of the text to one letter
        self.letter_line_edit.setMaxLength(1)
        # Set the width of the line edit to a small size (e.g., 50 pixels)
        self.letter_line_edit.setFixedWidth(30)
        # Connect the returnPressed signal to a function
        self.letter_line_edit.returnPressed.connect(self.paint.EZFIG_panel.update)

        # Connect the textChanged signal to a function
        self.letter_line_edit.textChanged.connect(self.paint.EZFIG_panel.update)

        # Create "Current size in cm" label
        # current_size_label = QLabel("Correspondence px to unit:")

        self.page_bounds_checkbox = QCheckBox("Page")
        self.page_bounds_checkbox.setChecked(False)
        self.page_bounds_checkbox.stateChanged.connect(self.on_page_bounds_changed)

        # what each toolbar control does (several had no tooltip at all)
        self.size_spinbox.setToolTip(
            "Width in pixels (72 per inch) of the whole figure — or, while something is "
            "selected, of the selection only (see the label on the right). Enter or ✓ applies it.")
        self.value_label.setToolTip("The same width as printed size")
        self.force_update_layout_button.setToolTip("Apply the width now")
        self.main_space_spinner.setToolTip("Gap between panels, in pixels")
        self.auto_lettering_checkbox.setToolTip("Letter the panels automatically (A, B, C…); "
                                                "Annotations → Panel letters sets their style")
        self.letter_line_edit.setToolTip("First letter (type 'A' for capitals, 'a' for lower case)")
        self.page_bounds_checkbox.setToolTip("Show a page outline (A4, letter…) to see how the "
                                             "figure fits on a page")

        # the chat first, so it is always visible (at the right end it was
        # pushed off narrow windows); the MCP server set-up is in Tools
        self.chat_toolbar_action = QAction(get_icon('mdi.robot-outline', color_disabled='lightgray'),
                                           'Chat', self)
        self.chat_toolbar_action.setToolTip("Chat: ask a language model to build or edit this figure "
                                            "in plain words (Tools → MCP server… connects other MCP "
                                            "clients such as Claude or LM Studio)")
        self.chat_toolbar_action.triggered.connect(lambda _checked=False: self.open_chat_sidebar())
        self.mainToolBar.addAction(self.chat_toolbar_action)
        self.mainToolBar.addSeparator()

        # Add QWidgets directly to  the QToolBar
        self.mainToolBar.addAction(self.open_ico)
        self.mainToolBar.addAction(self.new_ico)
        self.mainToolBar.addSeparator()
        self.mainToolBar.addAction(self.save_in_bar)
        self.mainToolBar.addAction(self.export_as_tif_ico)
        self.mainToolBar.addSeparator()
        self.mainToolBar.addAction(self.undo_button)
        self.mainToolBar.addAction(self.redo_button)
        self.mainToolBar.addSeparator()
        self.mainToolBar.addWidget(fit_to_label)
        if False:
            self.mainToolBar.addWidget(self.fit_to_combo)
            self.mainToolBar.addWidget(size_label)
        self.mainToolBar.addWidget(self.size_spinbox)
        self.mainToolBar.addWidget(self.value_label)
        self.mainToolBar.addWidget(self.unit_combobox)
        self.mainToolBar.addAction(self.force_update_layout_button)
        # self.mainToolBar.addAction(self.force_update_layout_button_associated)
        # self.mainToolBar.addWidget(self.force_update_layout_button)
        self.mainToolBar.addWidget(self.force_update_layout_button_associated)
        self.mainToolBar.addSeparator()
        self.mainToolBar.addWidget(space_label)
        self.mainToolBar.addWidget(self.main_space_spinner)
        self.mainToolBar.addWidget(self.page_background_button)
        if False:
            self.mainToolBar.addWidget(self.auto_positioning_checkbox)
        self.mainToolBar.addSeparator()
        self.mainToolBar.addWidget(self.auto_lettering_checkbox)
        self.mainToolBar.addWidget(self.letter_line_edit)
        self.mainToolBar.addSeparator()
        self.mainToolBar.addWidget(self.page_bounds_checkbox)

        self.setStatusBar(statusBar)
        self.menuBar = QMenuBar(self)
        self.menuMenu = QMenu(self.menuBar)
        self.menuMenu.setObjectName("menuMenu")
        self.setMenuBar(self.menuBar)
        file_menu = self.menuBar.addMenu("File")

        open_action = QAction('Open…', self)
        open_action.setShortcut(QKeySequence(f"{self.ctrl_key}+O"))
        open_action.setToolTip('Open a .pyf figure, replacing the current one')
        file_menu.addAction(open_action)
        open_action.triggered.connect(lambda: self.open_figure(append=False))  # replace (same as toolbar)

        from pyfigures.gui import recent_figures as _recent_figures
        recent_menu = file_menu.addMenu('Open recent')
        recent_menu.setToolTip('The last 10 figures opened or saved')
        _recent_figures.fill(recent_menu, self.open_recent_figure)
        recent_menu.aboutToShow.connect(lambda: _recent_figures.fill(recent_menu, self.open_recent_figure))

        recover_action = QAction('Recover unsaved figure…', self)
        recover_action.setToolTip('Work that was not saved when PyFigures or the computer stopped: a copy '
                                  'of an unsaved figure is kept every 2 minutes')
        file_menu.addAction(recover_action)
        recover_action.triggered.connect(lambda _checked=False: self.recover_unsaved_figure())

        merge_action = QAction('Merge into current figure…', self)
        merge_action.setToolTip('Append the contents of another .pyf into the current figure')
        file_menu.addAction(merge_action)
        merge_action.triggered.connect(lambda: self.open_figure(append=True))  # merge/append

        new_action = QAction('New', self)
        new_action.setShortcut(QKeySequence(f"{self.ctrl_key}+N"))
        file_menu.addAction(new_action)
        new_action.triggered.connect(self.new_fig)

        # external files (images, OME-Zarr/OMERO, CSV) — where people look for
        # them; filled below with the same entries as Insert
        import_menu = file_menu.addMenu("Import")
        import_menu.setToolTip("Add images, OME-Zarr / OMERO images or CSV data to the figure "
                               "(the same entries as in the Insert menu)")

        url_action = QAction("Add image from URL / OME-Zarr / OMERO…", self)
        url_action.setToolTip("Add an image from an http(s) URL, an OME-Zarr image (a URL such as "
                              "https://…/image.zarr or a local .zarr folder, e.g. from the IDR) or an "
                              "image on your OMERO server (paste its OMERO.web link). For OME-Zarr "
                              "pick the pyramid level; for OMERO log in if asked.")
        url_action.triggered.connect(self.add_image_from_url_action)      # Insert menu

        equation_action = QAction("Add equation (LaTeX)…", self)
        equation_action.setToolTip("Type a LaTeX equation (e.g. \\Delta F/F_0); it is typeset as a "
                                   "vector panel, no TeX installation needed. Right-click it later to "
                                   "edit it.")
        equation_action.triggered.connect(self.add_equation_action)       # Insert menu

        latex_code_action = QAction("Add LaTeX code panel…", self)
        latex_code_action.setToolTip("Write LaTeX code (a TikZ / pgfplots picture, a table, a whole "
                                     "document): compiled into a vector panel that stays editable "
                                     "(right-click → Edit LaTeX code…). Needs LaTeX.")
        latex_code_action.triggered.connect(self.add_latex_code_action)   # Insert menu

        draft_action = QAction("Draft figure from folder…", self)
        draft_action.setToolTip("Auto-assemble a first-pass figure from a folder of "
                                "images and CSVs: grid layout, data plots, scale bars, "
                                "A/B/C letters, journal size and a caption stub.")
        file_menu.addAction(draft_action)
        draft_action.triggered.connect(self.draft_figure_action)

        recipe_action = QAction("Build figure from recipe…", self)
        recipe_action.setToolTip("Build a figure from a YAML/JSON recipe (rows of images, "
                                 "globs, stacks, merges and CSV plots; LUTs, crops, scale bars, "
                                 "text, shapes, arrows, insets, zooms, kymographs; journal size, "
                                 "fonts, caption, checks and exports; or a filled template) — "
                                 "reproducible and rebuildable "
                                 "when the data change. Reference: docs/RECIPES.md.")
        file_menu.addAction(recipe_action)
        recipe_action.triggered.connect(self.build_from_recipe_action)

        search_lib_action = QAction("Search figure library…", self)
        search_lib_action.setToolTip("Find an old figure: pick a folder (sub-folders included) and "
                                     "type words; every .pyf in it is searched by its image file "
                                     "names, texts / letters and caption. The matches are listed "
                                     "and the one you pick is opened.")
        file_menu.addAction(search_lib_action)
        search_lib_action.triggered.connect(self.search_library_action)

        # Add a separator
        file_menu.addSeparator()
        save_action = QAction("Save", self)
        file_menu.addAction(save_action)
        save_action.triggered.connect(self.save_pyfigures)

        save_as_action = QAction("Save As...", self)
        file_menu.addAction(save_as_action)
        save_as_action.triggered.connect(lambda: self.save_pyfigures(file=None))

        save_as_action.setToolTip("Save the figure under a new .pyf name")
        save_n_consolidate_action = QAction("Save And Consolidate...", self)
        save_n_consolidate_action.setToolTip(
            "Save a copy of the figure together with copies of all its source images and "
            "CSVs in one folder, so it can be moved to another computer or shared")
        file_menu.addAction(save_n_consolidate_action)
        save_n_consolidate_action.triggered.connect(lambda: self.save_and_consolidate())

        compare_action = QAction("Compare with another version…", self)
        compare_action.setToolTip("Visually diff the current figure against another "
                                  ".pyf — side-by-side renders, a pixel-difference "
                                  "overlay and a list of what changed.")
        file_menu.addAction(compare_action)
        compare_action.triggered.connect(self.compare_version_action)

        templatify_action = QAction("Convert figure to template", self)
        templatify_action.setToolTip("Turn the figure into an empty layout: drop new images onto "
                                     "its slots to reuse the same arrangement")
        file_menu.addAction(templatify_action)
        templatify_action.triggered.connect(self.templatify_figure)

        review_menu = file_menu.addMenu("Review comments")
        export_for_review_action = QAction("Export for review…", self)
        export_for_review_action.setToolTip("Save a copy that co-authors can comment on")
        review_menu.addAction(export_for_review_action)
        export_for_review_action.triggered.connect(self.export_for_review)
        import_review_action = QAction("Import review comments…", self)
        review_menu.addAction(import_review_action)
        import_review_action.triggered.connect(self.import_review_comments)
        view_review_action = QAction("View review comments", self)
        review_menu.addAction(view_review_action)
        view_review_action.triggered.connect(self.view_review_comments)

        file_menu.addSeparator()
        caption_action = QAction("Figure caption / legend…", self)
        caption_action.setToolTip("Write the figure's caption/legend (stored beside "
                                  "the .pyf, exportable for submission).")
        file_menu.addAction(caption_action)
        caption_action.triggered.connect(self.figure_caption_action)

        alt_text_action = QAction("Alt text (accessibility)…", self)
        alt_text_action.setToolTip("Draft and edit the figure's description for screen-reader "
                                   "users (stored beside the .pyf).")
        file_menu.addAction(alt_text_action)
        alt_text_action.triggered.connect(self.alt_text_action)

        copy_style_action = QAction("Copy style from another figure…", self)
        copy_style_action.setToolTip("Make this figure look like another .pyf (e.g. one the journal "
                                     "accepted): its figure font, panel-letter style, scale-bar "
                                     "style, spacing and chart styling — you choose which. Only the "
                                     "figure-wide settings are copied: a text styled by hand in "
                                     "the source keeps its own font and is not copied.")
        file_menu.addAction(copy_style_action)
        copy_style_action.triggered.connect(self.copy_style_action)

        # Add a separator
        file_menu.addSeparator()
        export_menu = file_menu.addMenu("Export As")

        _vector_title = QAction("— Vector —", self)
        _vector_title.setEnabled(False)
        export_menu.addAction(_vector_title)

        export_as_svg_action = QAction("SVG", self)
        export_menu.addAction(export_as_svg_action)
        export_as_svg_action.triggered.connect(self.export_as_svg)

        export_as_pdf_action = QAction("PDF", self)
        export_menu.addAction(export_as_pdf_action)
        export_as_pdf_action.triggered.connect(self.export_as_pdf)

        export_as_latex_action = QAction("PDF + LaTeX (text as LaTeX)…", self)
        export_as_latex_action.setToolTip(
            "Vector PDF with no text + a LaTeX overlay so labels use your document's "
            "fonts and real math ($\\alpha$, subscripts). \\input the .pdf_tex file.")
        export_menu.addAction(export_as_latex_action)
        export_as_latex_action.triggered.connect(self.export_as_latex)

        export_as_pptx_action = QAction("PowerPoint (editable)…", self)
        export_as_pptx_action.setToolTip(
            "One slide, one group per panel: pictures plus editable text boxes and shapes "
            "(letters, labels, scale bars, ROIs, arrows).")
        export_menu.addAction(export_as_pptx_action)
        export_as_pptx_action.triggered.connect(self.export_as_pptx)

        export_as_jsx_action = QAction("Adobe Illustrator script (.jsx)…", self)
        export_as_jsx_action.setToolTip(
            "A script that rebuilds the figure in Illustrator with live text and vector "
            "shapes (File > Scripts > Other Script…). Images go to a <name>_assets folder.")
        export_menu.addAction(export_as_jsx_action)
        export_as_jsx_action.triggered.connect(self.export_as_illustrator)

        export_as_vc_action = QAction("VectorCraft (editable)…", self)
        export_as_vc_action.setToolTip(
            "A native .vectorcraft document for VectorCraft, the open-source Illustrator "
            "replacement: one group per panel, live text, vector shapes, embedded images.")
        export_menu.addAction(export_as_vc_action)
        export_as_vc_action.triggered.connect(self.export_as_vectorcraft)

        export_as_dc_action = QAction("DeckCraft slide (editable)…", self)
        export_as_dc_action.setToolTip(
            "A native .deckcraft deck for DeckCraft, the open-source PowerPoint replacement: "
            "one slide the size of the figure, one group per panel, editable text and shapes. "
            "DeckCraft also opens the PowerPoint export.")
        export_menu.addAction(export_as_dc_action)
        export_as_dc_action.triggered.connect(self.export_as_deckcraft)

        export_menu.addSeparator()

        _raster_title = QAction("— Raster —", self)
        _raster_title.setEnabled(False)
        export_menu.addAction(_raster_title)

        export_as_png_action = QAction("PNG", self)
        export_menu.addAction(export_as_png_action)
        export_as_png_action.triggered.connect(self.export_as_png)

        export_as_tif_action = QAction("TIF", self)
        export_menu.addAction(export_as_tif_action)
        export_as_tif_action.triggered.connect(self.export_as_tif)

        export_as_jpg_action = QAction("JPEG", self)
        export_menu.addAction(export_as_jpg_action)
        export_as_jpg_action.triggered.connect(self.export_as_jpg)

        export_menu.addSeparator()
        _print_title = QAction("— Print —", self)
        _print_title.setEnabled(False)
        export_menu.addAction(_print_title)
        export_print_action = QAction("Print-ready TIFF (CMYK)…", self)
        export_print_action.setToolTip("High-DPI CMYK (or RGB) TIFF for print submission.")
        export_menu.addAction(export_print_action)
        export_print_action.triggered.connect(self.export_print_ready_action)

        export_menu.addSeparator()

        _video_title = QAction("— Video —", self)
        _video_title.setEnabled(False)
        export_menu.addAction(_video_title)

        export_as_video_action = QAction("Video (animate time-stacks)…", self)
        export_menu.addAction(export_as_video_action)
        export_as_video_action.triggered.connect(self.export_as_video)

        export_menu.addSeparator()
        _submission_title = QAction("— Submission —", self)
        _submission_title.setEnabled(False)
        export_menu.addAction(_submission_title)
        export_source_data_action = QAction("Source data bundle…", self)
        export_source_data_action.setToolTip(
            "For journals that ask for the 'source data' of each figure (Nature, Cell, eLife…): "
            "one folder with the rendered figure, a copy of every panel's original image / CSV "
            "(named by panel letter), the caption, the statistics and a Methods paragraph "
            "listing the adjustments.")
        export_menu.addAction(export_source_data_action)
        export_source_data_action.triggered.connect(self.export_source_data_action)

        # ── Edit ─────────────────────────────────────────────────────────
        edit_menu = self.menuBar.addMenu("Edit")
        for text, shortcut, slot in (("Undo", "Z", self.undo), ("Redo", "Y", self.redo),
                                     ("Select all", "A", self.select_all)):
            # the key after the tab is only shown: the window-wide QShortcuts
            # above do the work (a second binding would make them ambiguous)
            act = QAction(f"{text}\t{self.ctrl_key}+{shortcut}", self)
            edit_menu.addAction(act)
            act.triggered.connect(lambda _checked=False, f=slot: f())
        edit_menu.addSeparator()
        reset_selection = QAction("Reset Selection", self)
        reset_selection.setToolTip("Deselect everything (the toolbar's width then applies to "
                                   "the whole figure)")
        edit_menu.addAction(reset_selection)
        reset_selection.triggered.connect(lambda: (self.paint.EZFIG_panel.set_current_selection(None),
                                                   self.paint.EZFIG_panel.update()))
        duplicate_selection = QAction("Duplicate Selection", self)
        edit_menu.addAction(duplicate_selection)
        duplicate_selection.triggered.connect(self.paint.EZFIG_panel.duplicate)
        from pyfigures.gui import clipboard_pictures as _clipboard_pictures
        for text, tip, copy in (
                ('Copy figure as image', 'The whole figure at 300 dpi, as exported, to paste in an e-mail, a slide '
                                         'or a document', _clipboard_pictures.copy_figure),
                ('Copy panel as image', 'The selected panel (or row, or group) at 300 dpi, as exported, to paste '
                                        'in another program', _clipboard_pictures.copy_panel)):
            act = QAction(text, self)
            act.setToolTip(tip)
            edit_menu.addAction(act)
            act.triggered.connect(lambda _checked=False, f=copy: f(self))
        arrange_rows = QAction("Arrange all images in rows…", self)
        arrange_rows.setToolTip("Regroup every image into rows, in reading order (letters keep their order): "
                                "the same number per row (3) or one number per row (3-2-2-2)")
        edit_menu.addAction(arrange_rows)
        arrange_rows.triggered.connect(lambda: self.arrange_images_in_rows())

        # ── Insert: everything that adds a panel ─────────────────────────
        insert_menu = self.menuBar.addMenu("Insert")
        images_menu = insert_menu.addMenu("Images from files")
        images_menu.setToolTip("The same choices as when image files are dropped on the canvas")
        for text, tip, how in (
                ("To a new row…", "Pick image files: they become one new row", "row"),
                ("To a new column…", "Pick image files: they become one new column", "col"),
                ("To a grid panel…", "Pick image files and arrange them as a grid", "panel"),
                ("As single images…", "Pick image files: each one is added on its own", "single"),
                ("To a row with the selected panel…",
                 "Pick image files: they are put in a row with the selected panel or group",
                 "with_row"),
                ("To a column with the selected panel…",
                 "Pick image files: they are put in a column with the selected panel or group",
                 "with_col"),
                ("Stack as a montage of frames…",
                 "Pick one time or Z stack: several of its frames side by side, with time or "
                 "depth stamps", "montage")):
            act = QAction(text, self)
            act.setToolTip(tip)
            images_menu.addAction(act)
            act.triggered.connect(lambda _checked=False, h=how: self.add_images_from_files_action(h))
        insert_menu.addAction(url_action)
        placeholder_grid_action = QAction("Empty panel grid…", self)
        placeholder_grid_action.setToolTip("Rows of grey placeholder panels to lay the figure out before "
                                           "the images exist; drag an image onto a placeholder to fill it")
        insert_menu.addAction(placeholder_grid_action)
        placeholder_grid_action.triggered.connect(self.add_placeholder_grid_action)
        insert_menu.addSeparator()

        data_plot_action = QAction("Data plot from a table…", self)
        data_plot_action.setToolTip('A bar / box / violin / paired / line / scatter / grouped plot from a '
                                    'table (CSV, TSV, TXT, Excel, SQLite), with automatic significance '
                                    'brackets (needs the staplot package)')
        insert_menu.addAction(data_plot_action)
        data_plot_action.triggered.connect(self.add_data_plot_action)

        seaborn_action = QAction("Seaborn plot from a table…", self)
        seaborn_action.setToolTip('Any seaborn plot of a tidy table (CSV, Excel, SQLite), with facets '
                                  'like ggplot2 (one plot per value of a column)')
        insert_menu.addAction(seaborn_action)
        seaborn_action.triggered.connect(self.add_seaborn_plot_action)

        table_panel_action = QAction("Table panel…", self)
        table_panel_action.setToolTip('A data table (CSV, Excel, SQLite), or a summary of it (n, mean ± SD... '
                                      'per group), as a live panel')
        insert_menu.addAction(table_panel_action)
        table_panel_action.triggered.connect(self.add_table_panel_action)

        channel_merge_action = QAction("Multi-channel merge…", self)
        channel_merge_action.setToolTip('Overlay several single-channel images '
                                        '(e.g. DAPI + GFP + RFP) into one pseudo-coloured merge panel')
        insert_menu.addAction(channel_merge_action)
        channel_merge_action.triggered.connect(self.add_channel_merge_action)

        stack_menu = insert_menu.addMenu("Stack views")
        stack_menu.setToolTip("Work on the selected image panel")
        for text, tip, slot in (
                ("Montage of frames (time / Z)…",
                 "Opt-in: several frames of the selected stack in a new row, with "
                 "time or depth stamps (a stack otherwise shows one image: the max "
                 "projection of a Z stack, the first frame of a time series)",
                 self.add_stack_montage_action),
                ("Channel split (each channel + merge)…",
                 "New row: each channel of the selected image in gray with its name in "
                 "colour, then the merge",
                 self.add_channel_split_action),
                ("Channel split (Magenta/Green mode)…",
                 "New row: each channel of the selected image in its own colour "
                 "(magenta / green), then the merge",
                 lambda: self._channel_split_selected(gray=False)),
                ("Kymograph along a line…",
                 "Position along a line against time, from the selected time stack",
                 self.add_kymograph_action),
                ("Orthogonal views (XZ / YZ)…",
                 "XY + YZ + XZ cut through a point of the selected Z stack",
                 self.add_orthogonal_views_action)):
            act = QAction(text, self)
            act.setToolTip(tip)
            stack_menu.addAction(act)
            act.triggered.connect(lambda _checked=False, f=slot: f())

        add_colour_bar_action = QAction("LUT colour bar…", self)
        add_colour_bar_action.setToolTip('Insert an intensity calibration bar '
                                         '(colour bar) matching a LUT')
        insert_menu.addAction(add_colour_bar_action)
        add_colour_bar_action.triggered.connect(self.add_colour_bar)
        insert_menu.addSeparator()
        insert_menu.addAction(equation_action)
        insert_menu.addAction(latex_code_action)
        import_menu.addMenu(images_menu)
        import_menu.addAction(url_action)
        import_menu.addAction(data_plot_action)

        # ── Annotations: what is drawn on panels ─────────────────────────
        annots = self.menuBar.addMenu("Annotations")
        scale_bar_all_action = QAction("Add scale bar to all panels…", self)
        scale_bar_all_action.setToolTip("One calibrated scale bar on every image panel (to edit "
                                        "a single one, double-click it)")
        annots.addAction(scale_bar_all_action)
        scale_bar_all_action.triggered.connect(self.add_scale_bar_all)
        from pyfigures.gui import image_tools as _image_tools
        for text, tip, slot in (
                ("Same scale for panels…", "Show image panels at the same magnification (the same µm per mm on the "
                 "page) by cropping them; it says what each one loses", _image_tools.same_scale),
                ("Time stamps on time-lapse panels…", "Write the time of the frame shown in a corner of each "
                 "time-lapse panel: 0 min, 5 min, 10 min…", _image_tools.time_stamps),
                ("Blot / gel labels on selected panel…", "Lane names above the bands and size markers (kDa) with "
                 "ticks at the left of the selected blot or gel", _image_tools.blot_labels)):
            act = QAction(text, self)
            act.setToolTip(tip)
            annots.addAction(act)
            act.triggered.connect(lambda _checked=False, f=slot: f(self))

        zoom_callout_action = QAction("Add zoom callout to selected panel…", self)
        zoom_callout_action.setToolTip('Box a region of the selected image and show it magnified '
                                       'in a corner inset, joined by leader lines')
        annots.addAction(zoom_callout_action)
        zoom_callout_action.triggered.connect(self.add_zoom_callout_action)

        detect_action = QAction("Detect objects (ROIs) in selected panel…", self)
        detect_action.setToolTip('An ROI around every cell, nucleus or embryo of the selected image, '
                                 'found by an automatic threshold (clear objects on a plain background)')
        annots.addAction(detect_action)
        detect_action.triggered.connect(self.detect_objects_action)

        remove_rois_action = QAction("Remove ROIs…", self)
        remove_rois_action.setToolTip('Remove all the rectangles, ellipses, polygons (and, if asked, lines and '
                                      'arrows) of the selected panel or of every panel at once')
        annots.addAction(remove_rois_action)
        remove_rois_action.triggered.connect(self.remove_rois_action)

        arrow_action = QAction("Add arrow pointing at a feature…", self)
        arrow_action.setToolTip('Arrow whose point sits exactly on the chosen pixel of the '
                                'selected image, whatever the figure size')
        annots.addAction(arrow_action)
        arrow_action.triggered.connect(self.add_arrow_action)

        draw_hint_action = QAction("Draw ROIs, text, crop or rotate (double-click a panel)…", self)
        draw_hint_action.setToolTip("Opens the image editor of the selected panel — the same as "
                                    "double-clicking it")
        annots.addAction(draw_hint_action)
        draw_hint_action.triggered.connect(lambda _checked=False: self.edit_selected_image_action())
        annots.addSeparator()

        figure_colors_action = QAction("Figure colours…", self)
        figure_colors_action.setToolTip("Recolour the whole figure at once (e.g. magenta / green): "
                                        "every multi-channel image, merge, channel split and plot")
        annots.addAction(figure_colors_action)
        figure_colors_action.triggered.connect(self.figure_colors_action)

        lettering_parameters = QAction("Panel letters (A, B, C…)…", self)
        lettering_parameters.setToolTip("Font, size, case and position of the automatic panel "
                                        "letters")
        annots.addAction(lettering_parameters)
        lettering_parameters.triggered.connect(self.change_lettering_parameters)

        text_style_action = QAction("Text style (letters, labels, scale bars…)…", self)
        text_style_action.setToolTip("Font, size, colour, bold / italic of a whole family of texts: "
                                     "the panel letters, the labels on panels, the label rows or "
                                     "the scale-bar legends")
        annots.addAction(text_style_action)
        text_style_action.triggered.connect(lambda _checked=False: self.text_style_action())

        tidy_text_action = QAction("Tidy text typography (×, °, units, ranges…)", self)
        tidy_text_action.setToolTip('Apply safe typography fixes to every label: 2*3→2×3, '
                                    '37 degrees C→37 °C, 10µm→10 µm, 10-20→10–20, -5→−5')
        annots.addAction(tidy_text_action)
        tidy_text_action.triggered.connect(self.tidy_all_text)

        annots.addSeparator()
        rm_menu = annots.addMenu("Remove")
        # the scope changes with the selection: say it at the top of the menu
        # (users had to discover that deselecting removes from every panel)
        self.remove_scope_action = QAction("— Applies to every panel —", self)
        self.remove_scope_action.setEnabled(False)
        rm_menu.addAction(self.remove_scope_action)
        rm_menu.aboutToShow.connect(self._update_remove_scope)
        rm_all_annots = QAction("Remove all annotations (ROIs, scale bars, texts, ...)", self)
        rm_all_annots.setToolTip("Delete the ROIs, scale bars, texts and insets of the selected panel, or of every "
                                 "panel when nothing is selected (the images stay; Undo brings them back)")
        rm_menu.addAction(rm_all_annots)
        rm_all_annots.triggered.connect(self.paint.EZFIG_panel.remove_all_annotations)
        rm_all_scale = QAction("Remove all scale bars", self)
        rm_all_scale.setToolTip("Delete the scale bars of the selected panel, or of every panel when nothing is selected")
        rm_menu.addAction(rm_all_scale)
        rm_all_scale.triggered.connect(lambda:self.paint.EZFIG_panel.remove_stuff(type_of_stuff=ScaleBar))
        rm_all_texts = QAction("Remove all texts", self)
        rm_all_texts.setToolTip("Delete the texts of the selected panel, or of every panel when nothing is selected")
        rm_menu.addAction(rm_all_texts)
        rm_all_texts.triggered.connect(lambda:self.paint.EZFIG_panel.remove_stuff(type_of_stuff=TAText2D))
        rm_all_ROIs = QAction("Remove all ROIs", self)
        rm_all_ROIs.setToolTip("Delete the ROIs (rectangles, circles, lines, polygons…) of the selected panel, "
                               "or of every panel when nothing is selected")
        rm_menu.addAction(rm_all_ROIs)
        rm_all_ROIs.triggered.connect(lambda:self.paint.EZFIG_panel.remove_stuff(type_of_stuff=[Circle2D, Ellipse2D,Freehand2D,  Line2D,Point2D, Polygon2D, PolyLine2D, Rectangle2D,Square2D]))
        rm_all_insets = QAction("Remove all insets", self)
        rm_all_insets.setToolTip("Delete the insets of the selected panel, or of every panel when nothing is selected")
        rm_menu.addAction(rm_all_insets)
        rm_all_insets.triggered.connect(lambda:self.paint.EZFIG_panel.remove_stuff(type_of_stuff=Image2D))

        qc_menu = self.menuBar.addMenu("QC")
        audit_action = QAction("Audit figure (missing scale bars / labels)", self)
        qc_menu.addAction(audit_action)
        audit_action.triggered.connect(self.audit_figure_report)
        qc_menu.addSeparator()
        compliance_action = QAction("Check journal compliance…", self)
        qc_menu.addAction(compliance_action)
        compliance_action.triggered.connect(self.check_journal_compliance_report)
        resolution_action = QAction("Check print resolution…", self)
        qc_menu.addAction(resolution_action)
        resolution_action.triggered.connect(self.check_resolution_report)
        qc_menu.addSeparator()
        apply_journal_action = QAction("Apply journal guidelines…", self)
        qc_menu.addAction(apply_journal_action)
        apply_journal_action.triggered.connect(self.apply_journal_guidelines_action)
        journal_styles_action = QAction("Journal styles (from a journal's guidelines)…", self)
        journal_styles_action.setToolTip("Paste a journal's figure guidelines: a model extracts "
                                         "the rules, you review and save them as a journal style")
        qc_menu.addAction(journal_styles_action)
        journal_styles_action.triggered.connect(self.journal_styles_action)
        enforce_font_action = QAction("Enforce minimum font size…", self)
        qc_menu.addAction(enforce_font_action)
        enforce_font_action.triggered.connect(self.enforce_min_font_action)
        qc_menu.addSeparator()
        cvd_preview_action = QAction('Preview figure under colour-blindness…', self)
        cvd_preview_action.setToolTip('See the whole figure as a colour-blind '
                                      'reader would (deuteranopia / protanopia / '
                                      'tritanopia / achromatopsia)')
        cvd_preview_action.triggered.connect(self.preview_color_blindness)
        qc_menu.addAction(cvd_preview_action)
        show_color_blind_assistant = QAction('Show color-blind assistant', self)
        show_color_blind_assistant.setToolTip('Colour-blind-safe LUT / palette combinations')
        show_color_blind_assistant.triggered.connect(self.launch_color_assistant)
        qc_menu.addAction(show_color_blind_assistant)
        qc_menu.addSeparator()
        integrity_action = QAction("Check image integrity (duplicates / clones)…", self)
        integrity_action.setToolTip("Screen panels for reused, flipped/rotated or "
                                    "internally cloned images before submission.")
        qc_menu.addAction(integrity_action)
        integrity_action.triggered.connect(self.check_integrity_action)
        scale_consistency_action = QAction("Check scale-bar consistency…", self)
        scale_consistency_action.setToolTip("Flag panels whose displayed physical scale "
                                            "differs, so features can't be honestly "
                                            "compared by eye across panels.")
        qc_menu.addAction(scale_consistency_action)
        scale_consistency_action.triggered.connect(self.check_scale_consistency_action)
        text_consistency_action = QAction("Check text consistency…", self)
        text_consistency_action.setToolTip("Panel letters alike, scale-bar labels alike, the other "
                                           "texts alike; every text but the letters in one font.")
        qc_menu.addAction(text_consistency_action)
        text_consistency_action.triggered.connect(self.check_text_consistency_action)
        review_action = QAction("Pre-submission review (all checks)…", self)
        review_action.setToolTip("Run every mechanical QC check at once and list the "
                                 "reviewer questions to judge before submitting.")
        qc_menu.addAction(review_action)
        review_action.triggered.connect(self.figure_review_action)
        ledger_action = QAction("Adjustment provenance ledger (Methods)…", self)
        ledger_action.setToolTip("Per-panel record of brightness/contrast, LUT, crop, "
                                 "rotation, scripts + a ready-to-paste Methods paragraph.")
        qc_menu.addAction(ledger_action)
        ledger_action.triggered.connect(self.adjustment_ledger_action)
        fonts_action = QAction("Fonts (portable / Helvetica)…", self)
        fonts_action.setToolTip("What Helvetica/Arial resolve to, and which portable "
                                "fonts are bundled for cross-machine reproducibility.")
        qc_menu.addAction(fonts_action)
        fonts_action.triggered.connect(self.fonts_report_action)
        qc_menu.addSeparator()
        changed_action = QAction("Check for changed source files…", self)
        changed_action.setToolTip("List images / CSVs that changed since the figure was "
                                  "saved (the figure silently follows its sources).")
        qc_menu.addAction(changed_action)
        changed_action.triggered.connect(self.check_source_changes_action)
        remap_action = QAction("Remap image paths…", self)
        qc_menu.addAction(remap_action)
        remap_action.triggered.connect(self.remap_paths_action)

        tools_menu = self.menuBar.addMenu("Tools")
        poster_action = QAction("Poster / collage designer…", self)
        poster_action.setToolTip("Separate tool for posters and photo-collage pages: images can be "
                                  "freely rotated (without cropping) and positioned, with a full-page "
                                  "background image. Independent from this figure editor and its files.")
        tools_menu.addAction(poster_action)
        poster_action.triggered.connect(self.open_poster_designer)
        send_poster_action = QAction("Send this figure to the poster designer", self)
        send_poster_action.setToolTip("Place this figure on the poster (as when it is dropped there): "
                                      "shown from a 300 DPI render, drawn as vectors in the poster's "
                                      "PDF / SVG exports. The figure is saved first.")
        tools_menu.addAction(send_poster_action)
        send_poster_action.triggered.connect(lambda _checked=False: self.send_to_poster_designer())
        album_action = QAction("Photo album designer…", self)
        album_action.setToolTip("Separate tool for photo books: a front cover, two-page spreads and "
                                "a back cover, with freely placed and rotated photos on each page.")
        tools_menu.addAction(album_action)
        album_action.triggered.connect(self.open_album_designer)
        tools_menu.addSeparator()
        mcp_server_action = QAction("MCP server…", self)
        mcp_server_action.setToolTip("Register the PyFigures MCP server with Claude or LM Studio "
                                     "(they start it when they need it), or start / stop it over HTTP.")
        tools_menu.addAction(mcp_server_action)
        mcp_server_action.triggered.connect(self.open_mcp_server_dialog)
        mcp_history_action = QAction("MCP call history / undo…", self)
        mcp_history_action.setToolTip("What an MCP client did to this figure's file through the "
                                      "MCP server: every call it made, and undo of its last changes "
                                      "(MCP server… only sets up the connection)")
        tools_menu.addAction(mcp_history_action)
        mcp_history_action.triggered.connect(self.mcp_history_dialog)
        self.share_figure_action = QAction("Share the open figure with the MCP server", self)
        self.share_figure_action.setCheckable(True)
        self.share_figure_action.setToolTip("Let an MCP client edit THIS window's figure live (unsaved "
                                            "work included, one undo step per edit) through "
                                            "python -m pyfigures.assistant.live_mcp. Only on this "
                                            "computer (127.0.0.1).")
        tools_menu.addAction(self.share_figure_action)
        self.share_figure_action.triggered.connect(self.share_figure_toggled)
        chat_action = QAction("Chat sidebar (local model)…", self)
        chat_action.setToolTip("Dock a chat on the right that edits this figure through the MCP "
                               "server (optional package qtpy-ai-sidecar)")
        tools_menu.addAction(chat_action)
        chat_action.triggered.connect(lambda _checked=False: self.open_chat_sidebar())
        web_chat_action = QAction("Chat in a web page (experimental, not recommended)…", self)
        web_chat_action.setToolTip("Dock an online chat page (your own login, no API key): the model "
                                   "proposes operations, you click Apply, PyFigures runs them on this figure. "
                                   "Check the chat site's terms of service first; the chat sidebar works better")
        tools_menu.addAction(web_chat_action)
        web_chat_action.triggered.connect(lambda _checked=False: self.open_web_chat())
        replay_action = QAction("Replay a chat…", self)
        replay_action.setToolTip("Run the operations of a recorded chat again, one by one, on this figure "
                                 "(to debug them), and save them as a procedure")
        tools_menu.addAction(replay_action)
        replay_action.triggered.connect(lambda _checked=False: self.replay_chat_action())
        save_proc_action = QAction("Save the last chat as a procedure…", self)
        save_proc_action.setToolTip("The edits of the latest chat (not its reads, failed or undone steps) "
                                    "saved as a procedure, to repeat them on other figures")
        tools_menu.addAction(save_proc_action)
        save_proc_action.triggered.connect(lambda _checked=False: self.save_last_chat_procedure_action())
        procedure_action = QAction("Run a procedure…", self)
        procedure_action.setToolTip("Run every step of a saved procedure (made with Replay a chat…) on this "
                                    "figure: the same changes on each figure")
        tools_menu.addAction(procedure_action)
        procedure_action.triggered.connect(lambda _checked=False: self.run_procedure_action())
        chat_video_action = QAction("Make a demo video from a chat…", self)
        chat_video_action.setToolTip("An MP4 / GIF of part of a past chat (from a first to a last request), "
                                     "replayed off-screen without asking the model again")
        tools_menu.addAction(chat_video_action)
        chat_video_action.triggered.connect(lambda _checked=False: self.chat_video_action())
        self.pdf_vector_action = QAction("Vector PDF panels (PyMuPDF)…", self)
        tools_menu.addAction(self.pdf_vector_action)
        self.pdf_vector_action.triggered.connect(lambda *_: (self._offer_vector_pdf('menu'),
                                                             self._update_vector_pdf_action()))
        # says whether it is installed (clicking only said "already installed")
        tools_menu.aboutToShow.connect(self._update_vector_pdf_action)
        self._update_vector_pdf_action()

        view_menu = self.menuBar.addMenu('View')
        from pyfigures.gui.user_prefs import load_max_project_z_stacks, load_show_edit_hint
        self.edit_hint_action = QAction("Show the 'double-click to edit' hint", self)
        self.edit_hint_action.setCheckable(True)
        self.edit_hint_action.setChecked(load_show_edit_hint())
        self.edit_hint_action.setToolTip("After images are added, a bubble reminds that "
                                         "double-clicking a panel crops, rotates or annotates it")
        self.edit_hint_action.toggled.connect(self._set_show_edit_hint)
        view_menu.addAction(self.edit_hint_action)
        self.max_proj_action = QAction("Show new Z stacks as max projection", self)
        self.max_proj_action.setCheckable(True)
        self.max_proj_action.setChecked(load_max_project_z_stacks())
        self.max_proj_action.setToolTip("Unchecked: a new Z stack shows its first slice (the "
                                        "image editor changes the projection of one panel)")
        self.max_proj_action.toggled.connect(self._set_max_project_z)
        view_menu.addAction(self.max_proj_action)
        from pyfigures.gui.user_prefs import load_fit_to_page
        self.fit_page_action = QAction("Fit new layouts to the page", self)
        self.fit_page_action.setCheckable(True)
        self.fit_page_action.setChecked(load_fit_to_page())
        self.fit_page_action.setToolTip("Images added (here or by the chat) keep the figure within one "
                                        "printed page: images lying one below the other go into rows, "
                                        "then the figure is narrowed until its height fits. A width you "
                                        "set yourself is never changed.")
        self.fit_page_action.toggled.connect(self._set_fit_to_page)
        view_menu.addAction(self.fit_page_action)
        page_menu = view_menu.addMenu("Page for new layouts")
        from pyfigures.gui.user_prefs import load_page_size
        from pyfigures.gui.page_fit import PAGES_MM
        self.page_size_actions = {}
        for name, (pw, ph) in PAGES_MM.items():
            act = QAction(f"{name} ({pw:.0f} × {ph:.0f} mm printable)", self)
            act.setCheckable(True)
            act.setChecked(load_page_size() == name)
            act.triggered.connect(lambda _c=False, n=name: self._set_page_size(n))
            page_menu.addAction(act)
            self.page_size_actions[name] = act
        from pyfigures.gui.user_prefs import load_chat_at_start, save_chat_at_start
        self.chat_at_start_action = QAction("Open the chat at start-up", self)
        self.chat_at_start_action.setCheckable(True)
        self.chat_at_start_action.setChecked(load_chat_at_start())
        self.chat_at_start_action.setToolTip("Every time PyFigures starts, the chat sidebar (the robot "
                                             "of the toolbar) is open beside the figure")
        self.chat_at_start_action.toggled.connect(save_chat_at_start)
        view_menu.addAction(self.chat_at_start_action)
        from pyfigures.gui.user_prefs import load_share_at_start, save_share_at_start
        self.share_at_start_action = QAction("Share the open figure with AI apps at start-up", self)
        self.share_at_start_action.setCheckable(True)
        self.share_at_start_action.setChecked(load_share_at_start())
        self.share_at_start_action.setToolTip("Every time PyFigures starts, AI apps registered in Tools → "
                                              "MCP server… (Hermes, Claude, LM Studio…) can edit the figure "
                                              "open in the window (pyfigures-live), on this computer only")
        self.share_at_start_action.toggled.connect(save_share_at_start)
        view_menu.addAction(self.share_at_start_action)
        view_menu.addSeparator()
        theme_menu = view_menu.addMenu('Theme')
        self._theme_actions = {}
        from pyfigures.gui.theme import apply_theme, load_saved_theme
        _current_theme = load_saved_theme()
        from pyfigures.gui.theme import THEMES, LABELS
        for theme_name, label in ((t, LABELS[t]) for t in THEMES):
            act = QAction(label, self)
            act.setCheckable(True)
            act.setChecked(theme_name == _current_theme)
            act.triggered.connect(lambda checked, t=theme_name: self._apply_theme(t))
            theme_menu.addAction(act)
            self._theme_actions[theme_name] = act

        help_menu = self.menuBar.addMenu('Help')
        about_soft = QAction("About", self)  # ? shall I say it like that
        help_menu.addAction(about_soft)
        about_soft.triggered.connect(self.show_about_dialog)
        # Add an action to show tips
        show_tips_action = QAction("Show Tips", self)
        show_tips_action.triggered.connect(self.show_tips)
        help_menu.addAction(show_tips_action)
        # Add an action to show shortcuts
        show_shortcuts_action = QAction("List shortcuts", self)
        show_shortcuts_action.triggered.connect(self.show_shortcuts_dialog)
        help_menu.addAction(show_shortcuts_action)

        help_menu.addSeparator()
        user_guide_action = QAction('User Guide', self)
        user_guide_action.triggered.connect(self.show_user_guide)
        help_menu.addAction(user_guide_action)

        install_latex = QAction('Install LaTeX for PyFigures…', self)
        install_latex.setToolTip('Download TinyTeX (a small TeX Live) for full-LaTeX equations, '
                                 '.tex documents and LaTeX data plots')
        install_latex.triggered.connect(self.install_latex_action)
        help_menu.addAction(install_latex)

        debug_menu = help_menu.addMenu('Debug')
        debug_menu.setToolTip('Record what you do when something goes wrong: the steps become a '
                              'regression test')
        debug_menu.setToolTipsVisible(True)
        self.record_bug_action = QAction('Start recording a bug…', self)
        self.record_bug_action.setToolTip('Logs your next steps (menus, drops, dialogs, clicks) with the '
                                          'figure and a screenshot after each; on Stop you say what '
                                          'went wrong. Kept on this computer only.')
        self.record_bug_action.triggered.connect(self.start_bug_recording)
        debug_menu.addAction(self.record_bug_action)
        self.stop_record_action = QAction('Stop recording and describe the bug…', self)
        self.stop_record_action.setEnabled(False)
        self.stop_record_action.triggered.connect(self.stop_bug_recording)
        debug_menu.addAction(self.stop_record_action)
        open_records = QAction('Open the recordings folder', self)
        open_records.triggered.connect(self.open_bug_recordings_folder)
        debug_menu.addAction(open_records)

        help_menu.addSeparator()
        find_in_menus = QAction('Find in menus…', self)
        find_in_menus.setToolTip('Type a word (e.g. LUT, scale bar): every menu entry with it is outlined '
                                 'in orange; the outlines go once you used one')
        find_in_menus.triggered.connect(lambda: self.find_in_menus())
        help_menu.addAction(find_in_menus)
        from pyfigures.guides import GUIDES
        how_menu = help_menu.addMenu('Show me how…')
        how_menu.setToolTip('Short guides that highlight the menus to use; you do the clicks')
        for guide_id, guide in GUIDES.items():
            how_action = QAction(guide['title'], self)
            how_action.setToolTip(guide['summary'])
            how_action.triggered.connect(lambda checked=False, g=guide_id: self.show_me_how(g))
            how_menu.addAction(how_action)

        beginner_tuto_action = QAction('▶  Beginner Tutorial', self)
        beginner_tuto_action.triggered.connect(self.start_beginner_tutorial)
        help_menu.addAction(beginner_tuto_action)

        advanced_tuto_action = QAction('▶  Medium Tutorial', self)
        advanced_tuto_action.triggered.connect(self.start_advanced_tutorial)
        help_menu.addAction(advanced_tuto_action)

        expert_tuto_action = QAction('▶  Advanced Tutorial', self)
        expert_tuto_action.triggered.connect(self.start_expert_tutorial)
        help_menu.addAction(expert_tuto_action)

        # '&&': a single '&' is a keyboard accelerator in Qt and was not shown
        # ("Publication  QC Tutorial")
        publication_tuto_action = QAction('▶  Publication && QC Tutorial', self)
        publication_tuto_action.triggered.connect(self.start_publication_tutorial)
        help_menu.addAction(publication_tuto_action)

        sharing_tuto_action = QAction('▶  Sharing, Review && Accessibility Tutorial', self)
        sharing_tuto_action.triggered.connect(self.start_sharing_tutorial)
        help_menu.addAction(sharing_tuto_action)

        stacks_tuto_action = QAction('▶  Stacks, Channels && Movies Tutorial', self)
        stacks_tuto_action.setToolTip('Projections, channel split, montages, kymographs, '
                                      'orthogonal views, channel merges and movie export')
        stacks_tuto_action.triggered.connect(self.start_stacks_tutorial)
        help_menu.addAction(stacks_tuto_action)

        plots_tuto_action = QAction('▶  Plots && Tables Tutorial', self)
        plots_tuto_action.setToolTip('Data plots with statistics from a CSV, Excel or SQLite table, their '
                                     'settings and code, seaborn plots and table panels')
        plots_tuto_action.triggered.connect(self.start_plots_tutorial)
        help_menu.addAction(plots_tuto_action)

        automation_tuto_action = QAction('▶  Automate: Drafts, Recipes && Library Tutorial', self)
        automation_tuto_action.triggered.connect(self.start_automation_tutorial)
        help_menu.addAction(automation_tuto_action)

        chat_tuto_action = QAction('▶  Chat && MCP Tutorial', self)
        chat_tuto_action.setToolTip('Edit the figure in plain language: a model in the chat sidebar '
                                    'or any MCP client (Claude, LM Studio…)')
        chat_tuto_action.triggered.connect(lambda _checked=False: self.start_chat_tutorial())
        help_menu.addAction(chat_tuto_action)

        poster_tuto_action = QAction('▶  Poster Tutorial', self)
        poster_tuto_action.setToolTip('Opens the poster / collage designer and guides you through it')
        poster_tuto_action.triggered.connect(self.start_poster_tutorial)
        help_menu.addAction(poster_tuto_action)

        album_tuto_action = QAction('▶  Photo Album Tutorial', self)
        album_tuto_action.setToolTip('Opens the photo album designer and guides you through it')
        album_tuto_action.triggered.connect(self.start_album_tutorial)
        help_menu.addAction(album_tuto_action)

        # Qt hides the tooltips of menu entries unless asked: the explanations
        # written above were never shown
        def _show_tips(menu):
            menu.setToolTipsVisible(True)
            for act in menu.actions():
                if act.menu() is not None:
                    _show_tips(act.menu())
        for act in self.menuBar.actions():
            if act.menu() is not None:
                _show_tips(act.menu())

        # pip install pyfigures-noai: no chat, no MCP entries anywhere
        from pyfigures.assistant import ai_features_enabled
        if not ai_features_enabled():
            for act in (self.chat_toolbar_action, mcp_server_action, mcp_history_action,
                        self.share_figure_action, chat_action, web_chat_action,
                        self.chat_at_start_action, self.share_at_start_action, chat_tuto_action, chat_video_action,
                        replay_action, save_proc_action, procedure_action):
                act.setVisible(False)

    # Maps each persistent toolbar QAction to its qtawesome icon name.
    _TOOLBAR_ICON_MAP = [
        ('new_ico',                    'mdi.newspaper-plus'),
        ('open_ico',                   'fa.folder-open-o'),
        ('save_in_bar',                'fa.save'),
        ('export_as_tif_ico',          'mdi.export'),
        ('force_update_layout_button', 'fa.check'),
        ('undo_button',                'fa5s.undo'),
        ('redo_button',                'fa5s.redo'),
    ]

    def _apply_theme(self, theme_name):
        from pyfigures.gui.theme import apply_theme
        resolved = apply_theme(theme_name)  # returns 'light', 'dark' or 'warm'
        for name, act in self._theme_actions.items():
            act.setChecked(name == theme_name)
        self._reload_toolbar_icons(resolved)

    def _on_theme_changed(self):
        try:
            self._reload_toolbar_icons(None)
        except RuntimeError:
            pass                 # this window is being deleted

    def _reload_toolbar_icons(self, theme_name):
        # the colours of the theme in use (batoolset.theme.tokens): text for enabled
        # icons, its disabled shade otherwise. Literal greys were picked by theme name
        # (the Warm theme got the light theme's, review 2026-12-17). *theme_name* is
        # kept for the callers; the palette in use decides.
        from pyfigures.gui.theme import ui_colors
        t = ui_colors()
        color, color_disabled = t['text'], t['disabled_text']
        for attr, icon_name in self._TOOLBAR_ICON_MAP:
            action = getattr(self, attr, None)
            if action is not None:
                action.setIcon(get_icon(icon_name, color=color, color_disabled=color_disabled))

    def update_space_and_paint_delayed(self):
        self.main_space_spinner_changed_timer.start()

    # I need to store this value and also I need a timer to prevent changing this too often -−> TODO
    # I also need to get the stuff there
    def update_space_and_paint(self):
        try:
            # print('really updating space')
            self.paint.EZFIG_panel.space = self.main_space_spinner.value()
            self.paint.EZFIG_panel.update()
            self.paint.EZFIG_panel.undo_redo_save_required.emit()
        except Exception:
            logger.debug('ignored', exc_info=True)

    def _set_page_background(self, color):
        """Apply a figure background (0xRRGGBB or None) to the canvas and show
        it on the toolbar button."""
        color = None if color is None else int(color) & 0xFFFFFF
        self.paint.EZFIG_panel.page_background = color
        btn = getattr(self, 'page_background_button', None)
        if btn is not None:
            if color is None:
                btn.setIcon(QIcon())
            else:
                pix = QPixmap(14, 14)
                pix.fill(QColor(color))
                btn.setIcon(QIcon(pix))
            btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.paint.EZFIG_panel.update()

    def _choose_page_background(self, color):
        """Toolbar Background menu: None / a colour / 'picker'."""
        if color == 'picker':
            cur = self.paint.EZFIG_panel.page_background
            picked = QColorDialog.getColor(QColor(0xFFFFFF if cur is None else cur), self,
                                           'Figure background')
            if not picked.isValid():
                return
            color = picked.rgb() & 0xFFFFFF
        if color == self.paint.EZFIG_panel.page_background:
            return
        self._set_page_background(color)
        self.paint.EZFIG_panel.undo_redo_save_required.emit()   # was not undoable
        self._mark_dirty()

    def on_page_bounds_changed(self):
        if self.page_bounds_checkbox.isChecked():
            # print('page bounds changed ACTION REQUIRED!!!')
            main = PageLimitsWidget()
            custom_dialog = CustomDialog(title="Page Bounds",
                                         message=None,
                                         # main_widget=main, options=['Ok', 'Cancel'], parent=self)
                                         main_widget=main, options=['Done'], parent=self, auto_adjust=True)
            if custom_dialog.exec_() == QDialog.Accepted:
                w, h = main.get_values()
                self.paint.EZFIG_panel.bounds = QRectF(self.paint.EZFIG_panel._EXTRA_PADDING,
                                                       self.paint.EZFIG_panel._EXTRA_PADDING, w, h)
                self.paint.EZFIG_panel.update()
        else:
            # print('I need to reset the page bounds --> TODO')
            self.paint.EZFIG_panel.bounds = None
            self.paint.EZFIG_panel.update()

    def update_size_in_unit(self):
        if 'nch' in self.unit_combobox.currentText():
            value = pixels_to_inch(self.size_spinbox.value())
        elif self.unit_combobox.currentText() == 'mm':
            value = pixels_to_cm(self.size_spinbox.value()) * 10
        else:
            value = pixels_to_cm(self.size_spinbox.value())
        rounded_value_str = "px "+str(chr(8776))+"{:.1f}".format(round(value, 1))  #
        self.value_label.setText(rounded_value_str)
        # print('update size in cm or in inches to display ACTION REQUIRED', self.size_spinbox.value(),  self.unit_combobox.currentText(), self.value_label)

    def show_shortcuts_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('Shortcuts')

        layout = QVBoxLayout(dialog)

        # Generate HTML content dynamically
        html_content = """
                <html>
                <head>
                    <style>
                        table {
                            border-collapse: collapse;
                            width: 100%;
                        }
                        th, td {
                            text-align: left;
                            padding: 8px;
                            border-bottom: 1px solid #ddd;
                        }
                        th {
                            background-color: #f2f2f2;
                        }
                    </style>
                </head>
                <body>
                    <table>
                        <tr><th>Shortcut</th><th>Effect</th></tr>
                """

        shortcuts = [
            ("" + self.ctrl_key + "+D", "Duplicate selection"),
            ("" + self.ctrl_key + "+V", "Paste files copied in the file manager or a copied picture "
                                          "(screenshot), else duplicate selection"),
            ("" + self.ctrl_key + "+S", "Save"),
            # ("Ctrl+T", "Test function"),
            ("" + self.ctrl_key + "+Z", "Undo"),
            ("" + self.ctrl_key + "+Shift+Z or " + self.ctrl_key + "+Y", "Redo"),
            ("Delete", "Delete selection"),
            ("Backspace", "Delete selection"),
            ("Esc", "Deselect selection"),
            # ("Space", "Space bar pressed"),
            ("Up Arrow", "Move up/left the selected element within the figure or a group"),
            ("Left Arrow", "Move up/left the selected element within the figure or a group"),
            ("Down Arrow", "Move down/right the selected element within the figure or a group"),
            ("Right Arrow", "Move down/right the selected element within the figure or a group"),
        ]

        for shortcut, effect in shortcuts:
            html_content += f"<tr><td>{shortcut}</td><td>{effect}</td></tr>"

        html_content += """
                    </table>
                </body>
                </html>
                """

        browser = QTextBrowser()
        browser.setHtml(html_content)
        browser.setReadOnly(True)
        layout.addWidget(browser)

        # Create a close button
        close_button = QPushButton("Close")
        close_button.clicked.connect(dialog.accept)
        layout.addWidget(close_button)

        # dialog.adjustSize()
        # Set a minimum size for the dialog
        dialog.setMinimumSize(600, 400)

        # Set the size policy for the dialog
        # dialog.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        dialog.exec_()

    def show_tips(self):
        return open_tips(self)

    def _close_tips(self):
        dialog = getattr(self, '_tip_dialog', None)
        self._tip_dialog = None
        if dialog is not None and _qt_alive(dialog):
            dialog.close()

    def journal_styles_action(self):
        """QC → Journal styles…: make / review / correct a journal style from
        the journal's pasted guidelines (pyfigures.journal_styles)."""
        from pyfigures.gui.journal_style_editor import JournalStyleEditor
        dialog = JournalStyleEditor(self)
        dialog.exec_() if hasattr(dialog, 'exec_') else dialog.exec()
        return dialog

    def open_guide_mailbox(self, root=None):
        """Accept show-me-how requests from the MCP server and the command line
        (pyfigures.guides); called when the app is launched for a user."""
        if self._guide_mailbox is not None or os.environ.get('PYFIGURES_NO_GUIDE_MAILBOX') == '1':
            return self._guide_mailbox
        try:
            from pyfigures.gui.show_me_how import GuideMailbox
            self._guides.stop()
            self._guide_mailbox = GuideMailbox(self, root=root)
            self._guides = self._guide_mailbox.runner
        except Exception:
            logger.error('could not open the show-me-how mailbox:\n' + traceback.format_exc())
        return self._guide_mailbox

    def show_me_how(self, guide_id):
        """Help → Show me how…: highlight the real menus/controls for one
        operation (pyfigures.guides); the user does the clicks."""
        from pyfigures.guides import GUIDES
        try:
            return self._guides.start(guide_id)
        except LookupError as e:     # the guide's menu path is missing from this GUI
            logger.error(f'show-me-how guide {guide_id!r} unavailable: {e}')
            self.statusBar().showMessage(f'Guide unavailable: {GUIDES[guide_id]["title"]}')
            return None

    def start_beginner_tutorial(self):
        from pyfigures.gui.tutorial import beginner_steps
        self._tutorial.start(beginner_steps())

    def start_advanced_tutorial(self):
        from pyfigures.gui.tutorial import medium_steps
        self._tutorial.start(medium_steps())

    def start_expert_tutorial(self):
        from pyfigures.gui.tutorial import advanced_steps
        self._tutorial.start(advanced_steps())

    def start_publication_tutorial(self):
        from pyfigures.gui.tutorial import publication_steps
        self._tutorial.start(publication_steps())

    def start_sharing_tutorial(self):
        from pyfigures.gui.tutorial import sharing_steps
        self._tutorial.start(sharing_steps())

    def start_stacks_tutorial(self):
        from pyfigures.gui.tutorial import stacks_steps
        self._tutorial.start(stacks_steps())

    def start_plots_tutorial(self):
        from pyfigures.gui.tutorial import plots_steps
        self._tutorial.start(plots_steps())

    def start_automation_tutorial(self):
        from pyfigures.gui.tutorial import automation_steps
        self._tutorial.start(automation_steps())

    def start_chat_tutorial(self):
        """The chat tutorial runs in a window that can share its figure: a
        plain window first hands its figure over to one (as Tools → Chat
        sidebar would, which would otherwise end the tutorial halfway)."""
        from pyfigures.assistant.partner_gui import PartnerGUI
        from pyfigures.gui.tutorial import chat_steps
        win = self
        if not isinstance(self, PartnerGUI):
            answer = QMessageBox.question(
                self, 'Chat & MCP tutorial',
                "A model can only work on a figure that is shared with it, so PyFigures first "
                "reopens this figure in a new window (with your unsaved changes and undo "
                "history) and closes this one.\n\nContinue?",
                QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Ok)
            if answer != QMessageBox.StandardButton.Ok:
                return None
            from pyfigures.assistant.launch import shareable_window
            win = shareable_window(self)
        win._tutorial.start(chat_steps())
        return win

    def start_poster_tutorial(self):
        """The poster tutorial runs in the poster window, which it opens."""
        self.open_poster_designer()
        self._poster_window.start_tutorial()

    def start_album_tutorial(self):
        """The photo album tutorial runs in the photo album window, which it opens."""
        self.open_album_designer()
        self._album_window.start_tutorial()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_tutorial'):
            self._tutorial.handle_resize()

    def show_user_guide(self):
        import webbrowser
        doc = os.path.join(os.path.dirname(__file__), '..', '..', 'docs', 'pyfigures_user_guide.html')
        doc = os.path.normpath(doc)
        if os.path.exists(doc):
            webbrowser.open('file://' + doc)
        else:
            QMessageBox.information(self, 'User Guide',
                f'Documentation file not found at:\n{doc}\n\nRun docs/capture_screenshots.py to generate it.')

    def show_about_dialog(self):
        current_year = datetime.now().year
        if current_year > 2024:
            year_string = f"-{current_year}"
        else:
            year_string = ""
        about_dialog = AboutDialog(self, title=__NAME__, name=__SHORT__NAME__,
                                   version=f"Version {__VERSION__}",
                                   description=__DESCRIPTION__, copyright=f"© 2024{year_string} {__AUTHOR__}",
                                   email=__EMAIL__, ok_or_close="Ok")
        about_dialog.exec_()

    def show_popup(self, str):
        self.paint.show_popup(str)

    def launch_color_assistant(self):
        # print('I am called, ACTION REQUIRED!!!')
        if self.color_assistant is None or not self.color_assistant.isVisible():
            self.color_assistant = ColorAssistant(capture_width=256, capture_height=128)
        self.color_assistant.show()


    def _label_text_style(self):
        """{'family', 'size'} of this figure's labels (the texts other than the panel
        letters; with none, the letters' font): what a data plot that follows them uses."""
        from pyfigures.text_fonts import label_style
        try:
            canvas = self.paint.EZFIG_panel
            canvas.objectName()                    # a closed window's canvas: RuntimeError
        except (AttributeError, RuntimeError):
            return None
        font = getattr(self, 'serializable_font', None)
        try:
            family = font.family() if font is not None else None
        except Exception:
            family = None
        return label_style(canvas.shapes_to_draw, family)

    def update_size_of_object(self, cur_sel, value=None):

        # print('I am called', cur_sel, value)

        if cur_sel is None:
            return

        if value is None:
            value = self.size_spinbox.value()

        # print('I am called2', cur_sel, value)

        # print('this object must have its size updated ACTION REQUIRED SOON', cur_sel)
        # if several are selected --> I could really use that or also hach THIS TO
        # print('TODO NEEDS IMPROVEMENT AND NEED TO SUPPORT THE STUFF') # shall I remove the height version of it --> maybe simpler and simpler code
        if isinstance(cur_sel, Group):
            # print(self.paint.EZFIG_panel.selected_shape)
            # set_to_size(self.paint.EZFIG_panel.selected_shape, value)

            # get the element above or below it

            if 'idth' in self.fit_to_combo.currentText():
                try:
                    set_to_width(cur_sel, value)
                except Exception:
                    print('error occurred in setting width1')
                    traceback.print_exc()
                    # sys.exit(0)
            else:
                try:
                    set_to_height(cur_sel, value)
                except Exception:
                    print('error occurred in setting height1')
                    traceback.print_exc()
        elif isinstance(cur_sel, Image2D):
            if 'idth' in self.fit_to_combo.currentText():
                try:
                    set_to_width_im2d(cur_sel, value)
                except Exception:
                    print('error occurred in setting width2')
                    traceback.print_exc()
            else:
                try:
                    set_to_height_im2d(cur_sel, value)
                except Exception:
                    print('error occurred in setting height2')
                    traceback.print_exc()

    def selectionUpdated(self):
        # the alternative is to put all as right click --> maybe an idea

        # print('SELECTION WAS CHANGED --> MAKE USE OF THIS TO UPDATE THE INTERFACE OPTIONS ') # -−> TODO
        # print('CURRENT SELECTION', self.paint.EZFIG_panel.selected_shape)

        tmp = self.paint.EZFIG_panel.selected_shape
        if not isinstance(self.paint.EZFIG_panel.selected_shape, list):
            tmp = [tmp]

        if (compare_lists_sets(tmp, self.paint.EZFIG_panel.shapes_to_draw) and self.paint.EZFIG_panel.shapes_to_draw) or not self.paint.EZFIG_panel.selected_shape:
            self.force_update_layout_button_associated.setText('→ all')
            self.force_update_layout_button_associated.setToolTip(
                'The width applies to the whole figure')
        else:
            self.force_update_layout_button_associated.setText('→ sel.')
            self.force_update_layout_button_associated.setToolTip(
                'Something is selected: the width applies to it only. Click the empty canvas '
                '(or Edit → Reset Selection) to size the whole figure.')
            if self.paint.EZFIG_panel.shapes_to_draw:
                self.statusBar().showMessage(
                    'Double-click a panel to crop, rotate or annotate it · drag it onto another '
                    'panel to swap or group them · right-click for more', 8000)

        # Create a QWidget to hold the layout
        if False:
            dock_widget_contents = QWidget()

            # Create a QVBoxLayout to arrange widgets vertically
            dock_widget_layout = QVBoxLayout()
            dock_widget_layout.setAlignment(
                Qt.AlignTop)  # Set the alignment of the layout # FINALLY I CAN GET MY TEXT AT THE TOP  -−> TRY TO ALWAYS USE THAT

        # if isinstance(self.paint.EZFIG_panel.selected_shape, list):
        #     # label = QLabel("MULTI SELECTION DETECTED --> TODO")
        #     dock_widget_contents = self.row_or_col_assembly
        #     self.row_or_col_context_menu()
        # else:
        #
        #     print('debugging 23')
        #     if self.paint.EZFIG_panel.selected_shape is None:
        #         # label = QLabel(
        #         #     'SINGLE SELECTION DETECTED --> TODO ' + str(type(self.paint.EZFIG_panel.selected_shape)) + str(
        #         #         self.paint.EZFIG_panel.selected_shape))
        #         # if isinstance(self.paint.EZFIG_panel.selected_shape, Image2D):
        #         #     self.image_context_menu()
        #         # elif isinstance(self.paint.EZFIG_panel.selected_shape, Group):
        #         #     print('edit group stuff')
        #         #     self.group_context_menu(self.paint.EZFIG_panel.contextMenu)
        #     # else:
        #         # label = QLabel('SELECTION RESET DETECTED --> TODO')
        #         self.default_context_menu()

        if False:
            # Add the label to the layout
            dock_widget_layout.addWidget(label)

            # Set the layout to the dock widget contents
            dock_widget_contents.setLayout(dock_widget_layout)

    def dragEnterEvent(self, event):
        if not self.acceptDrops():
            logger.warning('Drag and drop not supported in "Preview" mode, please select another tab.')
            event.ignore()
            return
        if event.mimeData().hasUrls():
            self._close_tips()
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if not self.acceptDrops():
            logger.warning('Drag and drop not supported in "Preview" mode, please select another tab.')
            event.ignore()
            return
        if event.mimeData().hasUrls():
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:
            event.ignore()
        # handle DND on drop

    def dropEvent(self, event):
        if not self.acceptDrops():
            logger.warning('Drag and drop not supported in "Preview" mode, please select another tab.')
            event.ignore()
            return

        if event.mimeData().hasUrls():
            self.list = []
            event.setDropAction(Qt.CopyAction)

            rejected = []
            unsupported = []
            empty_folders = []
            replays = []
            for url in event.mimeData().urls():
                url = url.toLocalFile()
                if os.path.isdir(url):
                    # a dropped folder loads every image within it (recursively),
                    # then the usual drop menu (row/column/panel/single) is offered
                    found, left_out = _folder_drop_items(url)
                    unsupported.extend(left_out)
                    if found:
                        self.list.extend(found)
                    else:
                        empty_folders.append(url)
                elif os.path.isfile(url):
                    if is_forbidden_image_file(url):
                        rejected.append(url)
                        continue
                    if url.lower().endswith('.tex'):
                        # a LaTeX file becomes an equation panel (its document body)
                        eq = self._equation_from_tex(url)
                        if eq:
                            self.list.append(eq)
                        continue
                    if url.lower().endswith(('.json', '.jsonl', '.zip')) and self._replayable(url):
                        # a procedure, a chat log or a chat debug zip: replayed on this figure
                        replays.append(url)
                        continue
                    if not (url.lower().endswith('.pyf') or is_image_file(url)):
                        # a table (CSV, Excel...) is offered as a plot (user, 2026-11-18: an
                        # .xlsx dropped with images was left out, said only in the status bar)
                        if _is_plot_table(url):
                            # kept at its place in the drop: it joins the images' row
                            self.list.append(_DroppedFile(url, 'table'))
                            continue
                        if url.lower().endswith('.py'):
                            # a script for a panel: shown first, run only if the user says so
                            self.list.append(_DroppedFile(url, 'script'))
                            continue
                        # a .txt/.csv/.docx... used to be added as a broken panel
                        unsupported.append(url)
                        continue
                    self.list.append(url)

            event.accept()
            for path in replays:
                self.replay_drop(path)
            # tables and scripts: their dialog (Cancel leaves the file out); alone, each is
            # added as before; dropped with images, each becomes a panel at its place in
            # the drop, so they all go in the same row / column / grid (user, 2026-11-18)
            dropped = [f for f in self.list if isinstance(f, _DroppedFile)]
            others = [f for f in self.list if not isinstance(f, _DroppedFile)]
            if dropped and not others and len(dropped) == 1:
                self.list = []
                f = dropped[0]
                if f.kind == 'table':
                    self.add_data_plot_action(path=f.path)
                else:
                    self.add_script_file_panel(f.path)
            elif dropped:
                resolved = []
                for f in self.list:
                    if not isinstance(f, _DroppedFile):
                        resolved.append(f)
                        continue
                    panel = (self.add_data_plot_action(path=f.path, as_panel=True) if f.kind == 'table'
                             else self.add_script_file_panel(f.path, as_panel=True))
                    if isinstance(panel, Image2D):
                        resolved.append(panel)
                self.list = resolved

            if rejected:
                names = ', '.join(os.path.basename(r) for r in rejected)
                logger.warning('Ignored unsupported companion file(s): ' + names +
                               ' - open the .lif file itself, not its sidecar.')
            if unsupported:
                names = ', '.join(os.path.basename(r) for r in unsupported)
                logger.warning('Ignored file(s) that are not images or figures: ' + names)
                self.statusBar().showMessage('Ignored (not an image or .pyf figure): ' + names, 8000)
            if empty_folders and not self.list:
                names = ', '.join(os.path.basename(f) for f in empty_folders)
                logger.warning('No loadable images found in folder(s): ' + names)

            if self.list:
                n = len(self.list)
                self.statusBar().showMessage(
                    f'Dropped {n} file{"s" if n > 1 else ""}, please wait...')
                QApplication.processEvents()

                event_pos_in_current_widget = event.pos()
                event_pos_global = self.mapToGlobal(event_pos_in_current_widget)
                event_pos_in_target_widget = self.paint.EZFIG_panel.mapFromGlobal(event_pos_global)
                event_pos_in_target_widget_scaled = event_pos_in_target_widget / self.paint.EZFIG_panel.scale

                all_shapes_below, first_encounter_below, drop_target, \
                    all_encounters_in_shape_below_mouse, all_encounters_of_sel_shape_below_mouse, \
                    top_parent_of_sel, immediate_parentof_sel, top_parent_of_drop_target = \
                    self.paint.EZFIG_panel.get_all_shapes_involved_in_DND_process_by_mouse_position(
                        event, event_pos_in_target_widget_scaled)

                global_pos = self.mapToGlobal(event.pos())

                try:
                    # Build the menu ONCE
                    self.add_image_from_an_external_source_context_menu(
                        self.list,
                        all_encounters_in_shape_below_mouse if all_encounters_in_shape_below_mouse
                        else all_encounters_of_sel_shape_below_mouse
                    )
                    self.raise_()
                    self.activateWindow()
                    # Show deferred so Wayland assigns transient parent
                    QTimer.singleShot(0, lambda: self._show_dnd_menu(global_pos))
                except Exception:
                    traceback.print_exc()
                    event.ignore()
            else:
                event.ignore()
        else:
            event.ignore()

    def paste(self):
        """Ctrl+V: files copied in the file manager are added as if dropped in the middle
        of the figure (it always duplicated the selection), a copied picture (a screenshot)
        as a new panel; otherwise as Ctrl+D."""
        from qtpy.QtGui import QDropEvent
        mime = QApplication.clipboard().mimeData()
        if mime is None or not any(u.isLocalFile() and os.path.exists(u.toLocalFile()) for u in mime.urls()):
            from pyfigures.gui.clipboard_pictures import paste_picture
            if paste_picture(self, mime):
                return
            return self.paint.EZFIG_panel.duplicate_sel()
        view = self.paint.scrollArea.viewport()
        middle = view.mapTo(self, view.rect().center())
        event = QDropEvent(QPointF(middle), Qt.DropAction.CopyAction, mime,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        self.dropEvent(event)

    def _close_dnd_menu(self):
        """Remove the drop menu still on screen, if any."""
        old = getattr(self, '_dnd_menu', None)
        self._dnd_menu = None
        if old is not None and _qt_alive(old):
            old.hide()
            old.deleteLater()

    def _show_dnd_menu(self, global_pos):
        """Show DND menu as a positioned child widget — bypasses Wayland popup grab."""
        from qtpy.QtWidgets import QFrame, QVBoxLayout, QPushButton, QSizePolicy, QLabel

        menu = self.paint.EZFIG_panel.contextMenu
        if not menu or not menu.actions():
            return
        # it is not a real popup (it stays until a choice is made): a second
        # drop showed a second menu on top of the first, both clickable
        self._close_dnd_menu()

        fake_menu = QFrame(self)
        self._dnd_menu = fake_menu
        fake_menu.setFrameShape(QFrame.StyledPanel)
        fake_menu.setFrameShadow(QFrame.Raised)
        fake_menu.setStyleSheet("""
            QFrame {
                background-color: palette(window);
                border: 1px solid palette(mid);
            }
            QPushButton {
                text-align: left;
                padding: 4px 20px;
                border: none;
                background: transparent;
            }
            QPushButton:hover {
                background-color: palette(highlight);
                color: palette(highlighted-text);
            }
            QPushButton:disabled {
                color: palette(window-text);
                font-weight: bold;
                padding: 6px 8px 2px 8px;
                font-size: 10px;
                text-transform: uppercase;
            }
            QLabel#sep_label {
                color: palette(mid);
                font-size: 9px;
                padding: 0px 8px;
            }
        """)

        from qtpy.QtWidgets import QHBoxLayout
        from pyfigures.gui.drop_sketch import SketchPreviewPane
        outer = QHBoxLayout(fake_menu)
        outer.setContentsMargins(2, 2, 2, 2)
        outer.setSpacing(4)
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        outer.addLayout(layout)
        # the sketch of the hovered choice, large, on the right
        preview = SketchPreviewPane(fake_menu)
        fake_menu._sketch_preview = preview

        def close_menu():
            fake_menu.hide()
            fake_menu.deleteLater()
            if getattr(self, '_dnd_menu', None) is fake_menu:
                self._dnd_menu = None

        def make_action_handler(action):
            def handler():
                close_menu()
                action.trigger()
            return handler

        for action in menu.actions():
            if action.isSeparator():
                sep = QFrame()
                sep.setFrameShape(QFrame.HLine)
                sep.setFrameShadow(QFrame.Sunken)
                layout.addWidget(sep)
            elif not action.isEnabled():
                # Section header — rendered as a small bold uppercase label
                lbl = QPushButton(action.text())
                lbl.setEnabled(False)
                lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                layout.addWidget(lbl)
            elif action.text() == 'Ignore':
                btn = QPushButton('✕  Cancel')
                btn.clicked.connect(close_menu)
                layout.addWidget(btn)
            else:
                btn = QPushButton(action.text())
                btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                if action.toolTip() and action.toolTip() != action.text().replace('&', ''):
                    btn.setToolTip(action.toolTip())      # what the choice does
                if not action.icon().isNull():
                    btn.setIcon(action.icon())
                    btn.setIconSize(preview.icon_size())
                    preview.watch(btn, action)
                btn.clicked.connect(make_action_handler(action))
                layout.addWidget(btn)
        if preview.has_entries():
            outer.addWidget(preview)

        # Close button at the bottom so user can always dismiss
        # sep = QFrame()
        # sep.setFrameShape(QFrame.HLine)
        # sep.setFrameShadow(QFrame.Sunken)
        # layout.addWidget(sep)
        # close_btn = QPushButton('✕  Close')
        # close_btn.setStyleSheet('color: red;')
        # close_btn.clicked.connect(close_menu)
        # layout.addWidget(close_btn)

        fake_menu.adjustSize()

        # Position within the main window bounds
        local_pos = self.mapFromGlobal(global_pos)
        x = min(max(0, local_pos.x()), self.width() - fake_menu.width())
        y = min(max(0, local_pos.y()), self.height() - fake_menu.height())
        fake_menu.move(x, y)
        fake_menu.show()
        fake_menu.raise_()

    def add_image_from_an_external_source_context_menu(self, lst, all_encounters_in_shape_below_mouse):
        # print('MENU FOR WHAT TO DO WITH EXTERNAL IMAGES !!! −> MEGA ACTION REQUIRED!!!')

        self.paint.EZFIG_panel.contextMenu = QMenu(self)

        # if the image is actually a .pyf file I should just try to open it directly using the open menu and warn that there is an error!!!


        # and see how to fuse them if there are many pyfs and if there is a mix then warn


        # MEGA TODO -−> add a check to see if there are .pyf files in the dropped list and if this is a mix -> put a warning else concatenate the files in the same order without resetting the previous ones --> TODO --> implement the code and make sure a new save file name is created

        pyf_list = []
        if lst:
            pyf_list = [elm for elm in lst if (isinstance(elm, str) and elm.lower().endswith('.pyf'))]

            if pyf_list:
                lst_after_pyf = [elm for elm in lst if elm not in pyf_list]
                # ONE .pyf dropped onto an EMPTY canvas is opening it: Save writes back to it
                # (it asked where to save, as for a new figure, 2026-11-12); dropped onto a
                # figure it is merged in, and the result is a new, unsaved composition
                opens = (len(pyf_list) == 1 and not lst_after_pyf
                         and not self.paint.EZFIG_panel.shapes_to_draw and not self.current_file)
                self._start_pyf_loader(pyf_list, only_pyf_drop=not lst_after_pyf,
                                       drop_opens=pyf_list[0] if opens else None)

            lst = [elm for elm in lst if elm not in pyf_list] # we remove pyf files from the list
            # we clean the lst from pyf files and open the pyf content

        if not lst:
            return  # .pyf loading (if any) is handled asynchronously by _start_pyf_loader

        # Series resolution happens AFTER the user picks a layout action (see _with_series below).
        def _with_series(fn):
            """Return a slot that resolves series for *lst* then calls fn(resolved_lst)."""
            def _slot():
                self.statusBar().showMessage('Checking file(s), please wait...')
                QApplication.setOverrideCursor(Qt.WaitCursor)
                QApplication.processEvents()  # flush UI so the message is visible before blocking
                try:
                    resolved = self._resolve_series_for_files(lst)
                finally:
                    QApplication.restoreOverrideCursor()
                # Do NOT clear the status bar here — if loading follows, _load_images_then_callback
                # will immediately replace it with its own "Loading…" message; if nothing was
                # loaded we clear it below.
                if resolved:
                    fn(resolved)
                else:
                    self.statusBar().clearMessage()
            return _slot

        def add_header(text):
            """Add a non-clickable section header to the context menu."""
            act = self.paint.EZFIG_panel.contextMenu.addAction(text)
            act.setEnabled(False)
            return act

        # (action, op, files, target, montage): each gets a sketch of what it gives
        sketches = []

        # ── Group: arrange multiple images ───────────────────────────────
        if len(lst) > 1:
            add_header("Arrange as group")
            add_to_new_row = self.paint.EZFIG_panel.contextMenu.addAction("↔  To row")
            add_to_new_row.setToolTip(f"The {len(lst)} images side by side in a new row")
            add_to_new_row.triggered.connect(_with_series(self.add_images_to_new_row))
            add_to_new_col = self.paint.EZFIG_panel.contextMenu.addAction("↕  To column")
            add_to_new_col.setToolTip(f"The {len(lst)} images one above the other in a new column")
            add_to_new_col.triggered.connect(_with_series(self.add_images_to_new_col))
            add_as_panel = self.paint.EZFIG_panel.contextMenu.addAction("▦  To panel")
            add_as_panel.setToolTip("A grid of the images; rows and columns are chosen next "
                                    "(sketch: the dialog's default, 2 rows)")
            add_as_panel.triggered.connect(_with_series(self.create_panel))
            sketches += [(add_to_new_row, 'row', lst, None, None), (add_to_new_col, 'col', lst, None, None),
                         (add_as_panel, 'panel', lst, None, None)]
            self.paint.EZFIG_panel.contextMenu.addSeparator()

        # ── Group: combine with the image/group under the drop ───────────
        # When a file is dropped ONTO an existing image or group, offer to merge
        # the dropped image(s) with that shape into a new row or column. Uses the
        # top-level shape under the mouse (so dropping onto an image inside a row
        # combines with the whole row), excluding templates (handled below).
        combine_target = None
        if all_encounters_in_shape_below_mouse:
            enc = find_first_object_of_type(all_encounters_in_shape_below_mouse, (Image2D, Group))
            if enc is not None and not (isinstance(enc, Image2D) and enc.is_template()):
                combine_target = self.paint.EZFIG_panel.get_top_parent_of_shape(enc) or enc
                # don't combine with a pure text/label group
                if getattr(combine_target, 'isText', False):
                    combine_target = None
        if combine_target is not None:
            add_header("Combine with image below")
            combine_row = self.paint.EZFIG_panel.contextMenu.addAction("↔  To row (with image below)")
            combine_row.triggered.connect(_with_series(
                lambda resolved, t=combine_target: self.add_images_combined_with_target(resolved, t, 'X')))
            combine_col = self.paint.EZFIG_panel.contextMenu.addAction("↕  To column (with image below)")
            combine_col.triggered.connect(_with_series(
                lambda resolved, t=combine_target: self.add_images_combined_with_target(resolved, t, 'Y')))
            combine_row.setToolTip("The panel dropped on, then the new image(s), in one row")
            combine_col.setToolTip("The panel dropped on, then the new image(s) below it, in one column")
            sketches += [(combine_row, 'with_row', lst, combine_target, None),
                         (combine_col, 'with_col', lst, combine_target, None)]
            self.paint.EZFIG_panel.contextMenu.addSeparator()

        # ── Group: add individually ──────────────────────────────────────
        add_header("Add to canvas")
        menu = self.paint.EZFIG_panel.contextMenu
        stack_axes = self._stack_axes_of_file(lst[0]) if len(lst) == 1 and isinstance(lst[0], str) else []
        # the projection runs along the last extra axis (Z when there is one)
        k, n = next((a for a in stack_axes if a[0] == 'd'), stack_axes[-1]) if stack_axes else (None, 0)

        def add_montage():
            # one time / Z stack dropped alone: a montage of its frames is likely
            # wanted (several files dropped together rather want one image each)
            act = menu.addAction("🎞  Montage of frames (time / Z)…")
            act.setToolTip("Several frames side by side in a new row, with time or depth stamps")
            act.triggered.connect(_with_series(lambda resolved: self.montage_from_file(resolved[0])))
            from pyfigures.gui.drop_sketch import file_size
            sketches.append((act, 'montage', lst, None, (n, file_size(lst[0]) or (100, 100))))
        if k == 't':
            # a time series: a montage first (or one panel that plays as a movie
            # in a video export); its max projection is offered, never imposed
            add_montage()
        if stack_axes and not (k == 'd' and self.max_proj_action.isChecked()):
            # (a Z stack is already shown projected when the View setting is on)
            over = f"Z ({n} slices)" if k == 'd' else f"time ({n} frames)"
            projected = menu.addAction(f"▣  As max projection over {over}")
            projected.setToolTip("One panel showing the brightest value of each pixel over "
                                 + ("all Z slices" if k == 'd' else "all time points"))
            projected.triggered.connect(_with_series(self.add_images_as_max_projection))
            sketches.append((projected, 'single', lst, None, None))
        all_as_single_images = menu.addAction("➕  As single image(s)")
        if not k:
            all_as_single_images.setToolTip("Each image on its own, one below the other, at the full figure width")
        sketches.append((all_as_single_images, 'single', lst, None, None))
        if k == 't':
            all_as_single_images.setToolTip("One panel showing the first time point; it plays as a "
                                            "movie in File → Export As → Video (animate time-stacks)")
        elif k == 'd':
            all_as_single_images.setToolTip("One panel: the max projection (View → Show new Z stacks "
                                            "as max projection) or the first slice")
        all_as_single_images.triggered.connect(_with_series(self.all_images_directly))
        if k == 'd':
            add_montage()

        # ── Group: template assignment (only when dropping onto a template) ──
        if all_encounters_in_shape_below_mouse:
            potential_target = find_first_object_of_type(all_encounters_in_shape_below_mouse, Image2D)
            if potential_target is not None and potential_target.is_template():
                self.paint.EZFIG_panel.contextMenu.addSeparator()
                add_header("Template")
                set_image_in_template = self.paint.EZFIG_panel.contextMenu.addAction(
                    "⬜  Assign to template slot")
                set_image_in_template.triggered.connect(
                    lambda: self.assign_to_template(potential_target, self.list))
                set_image_in_template.setToolTip("The image takes the place of the empty template slot")
                sketches.append((set_image_in_template, 'template', lst, potential_target, None))

        # ── Cancel ───────────────────────────────────────────────────────
        self.paint.EZFIG_panel.contextMenu.addSeparator()
        self.paint.EZFIG_panel.contextMenu.addAction("Ignore")
        try:
            from pyfigures.gui.drop_sketch import finish_file_drop_menu
            finish_file_drop_menu(self.paint.EZFIG_panel, self.paint.EZFIG_panel.contextMenu, sketches)
        except Exception:
            traceback.print_exc()           # a sketch never blocks the drop

    def assign_to_template(self, template, filenames_to_assign):
        # get it and clone it and replace it

        # print('filenames_to_assign',filenames_to_assign)

        if any(isinstance(f, Image2D) for f in filenames_to_assign) and len(filenames_to_assign) > 1:
            # a plot or script panel dropped with other files: one item per slot, from the
            # one dropped on (together they cannot be one image)
            slots = [s for s in self._panels_in_order(self.paint.EZFIG_panel.shapes_to_draw)
                     if s is not template and s.is_template()]
            for slot, item in zip([template] + slots, filenames_to_assign):
                self.assign_to_template(slot, [item])
            left_out = len(filenames_to_assign) - 1 - len(slots)
            if left_out > 0:
                self.statusBar().showMessage(
                    f'{left_out} dropped item(s) not added: no empty template slot left.', 10000)
            return

        panel = filenames_to_assign[0] if isinstance(filenames_to_assign[0], Image2D) else None
        if panel is None:
            template.filename = str(filenames_to_assign) if len(filenames_to_assign) > 1 else filenames_to_assign[
                0]  # this will work both for single and multiple images
        # print('template.filename', template.filename)
        # reloaded_image = clone_object(template)

        # I need replace template by reloaded image TODO --> then
        # maybe I could reinitialize the image with the parameters --> it would kind of be the same as calling init again except that some variables may persist but that would have the advantage of keeping the object in place and therefore simplifying everything --> worth trying

        props = (template if panel is None else panel).to_dict()

        # print('props modified', props)

        # reloaded_image = clone_object(template) # weird --> clone also shows up as error --> see why
        # print('vs', reloaded_image.to_dict())
        # self.paint.EZFIG_panel.shapes_to_draw.append(reloaded_image)

        # props['filename']=
        # if 'template_rect' in props:
        #     props['template_rect']=None
        # template.__init__(*[str(filenames_to_assign)], **props) # we reinit in place the image -−> it is kinda the same as cloning but is simpler because I will not lose the position of the object
        template.__init__(
            **props)  # we reinit in place the image -−> it is kinda the same as cloning but is simpler because I will not lose the position of the object

        top_parent = self.paint.EZFIG_panel.get_top_parent_of_shape(template)

        if top_parent is not None:
            try:
                top_parent.update()
            except Exception:
                logger.debug('ignored', exc_info=True)
            self.update_size_of_object(top_parent)
            # set_to_width(top_parent, top_parent.size)

        # direct = Image2D(str(filenames_to_assign))

        # dict_diff(direct.to_dict(), template.to_dict(), verbose=True)

        self.paint.EZFIG_panel.update()
        self.paint.EZFIG_panel.update_size()

        # I probably need to update the parent --> TODO

        # TODO --> also need to arrange text and request focus

        # self.paint.EZFIG_panel.set_current_selection(template)
        # self.paint.EZFIG_panel.update_letters_required.emit()
        # self.paint.EZFIG_panel.focus_required.emit()
        self.paint.EZFIG_panel.update_text_rows.emit()
        self.paint.EZFIG_panel.undo_redo_save_required.emit()
        if panel is not None:
            self._record_dropped_plot_stats([panel])

    def _panels_in_order(self, shapes):
        """Every panel of *shapes*, inside rows and columns too, in reading order."""
        for s in shapes:
            if isinstance(s, Group):
                yield from self._panels_in_order(s.content)
            elif isinstance(s, Image2D):
                yield s

    def _record_dropped_plot_stats(self, panels):
        """The statistics of data plots that came with a drop go into the figure's stats
        record (the Methods text reads it), once they are really in the figure."""
        pending = getattr(self, '_pending_plot_stats', None)
        if not pending:
            return
        from pyfigures.mcp_tools.core import _append_stats_entry
        for p in panels or []:
            held = pending.pop(id(p), None)
            if held and held[0] is p:
                try:
                    _append_stats_entry(self._sidecar_base() + '.pyf', held[1])
                except OSError as e:
                    logger.warning('Statistics record not written: ' + str(e))

    def _load_images_then_callback(self, filenames, callback):
        """Load Img pixel data in a background thread, build Image2D on the main thread,
        then invoke callback(list_of_Image2D).  Non-string items are passed through unchanged.

        Items in *filenames* can be:
          - str: plain file path (no series preference)
          - (str, int): (file path, serie_to_open index) for multi-series files
          - any other object: passed through as-is
        """
        def _item_path_serie(item):
            """Return (path, serie_or_none) for a list item, or (None, None) if not a file."""
            if isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], str):
                return item[0], item[1]
            if isinstance(item, str):
                return item, None
            return None, None

        pending = [f for f in filenames if f is not None]
        str_paths = [_item_path_serie(f)[0] for f in pending if _item_path_serie(f)[0] is not None]
        # Build series map: path -> serie_to_open for items that specify a series
        series_map = {_item_path_serie(f)[0]: _item_path_serie(f)[1]
                      for f in pending
                      if _item_path_serie(f)[0] is not None and _item_path_serie(f)[1] is not None}

        if not str_paths:
            self.statusBar().clearMessage()
            ready = [f for f in pending if _item_path_serie(f)[0] is None]
            callback(ready)
            self._record_dropped_plot_stats(ready)
            return

        from batoolset.img import is_video_file
        if any(is_video_file(p) for p in str_paths):
            # no video reader at all: offer PyAV (bundles ffmpeg) before loading
            from pyfigures.gui.video_support import offer_video_support
            offer_video_support(self, 'read')
        if any(isinstance(p, str) and p.lower().endswith('.pdf') for p in str_paths):
            # without PyMuPDF the page would be a 600-dpi picture
            self._offer_vector_pdf('add')

        # New, or another figure opened meanwhile (_cancel_lazy_loading): the images were
        # for the figure that is gone
        gen = getattr(self, '_lazy_generation', 0)

        def _figure_replaced():
            return getattr(self, '_lazy_generation', 0) != gen

        n_total = len(str_paths)
        loaded_imgs = {}  # path -> Img or None; written by worker, read on main thread
        n_done = [0]

        self.pbar.setRange(0, n_total)
        self.pbar.setValue(0)
        self.pbar.show()
        self.statusBar().showMessage(f'Loading 0/{n_total} image(s)...')
        QApplication.setOverrideCursor(Qt.WaitCursor)

        def _on_img_ready(path):
            if not _qt_alive(self) or _figure_replaced():
                return  # the window or the figure went away while images were loading
            n_done[0] += 1
            self.pbar.setValue(n_done[0])
            self.statusBar().showMessage(f'Loading {n_done[0]}/{n_total} image(s)...')

        def _on_finished():
            if not _qt_alive(self):
                return
            # first: when adding the images failed below, this loader stayed listed and
            # every later export waited 10 minutes for it (review 2026-12-17)
            try:
                thread.quit()
            except RuntimeError:
                pass
            try:
                self._active_img_loaders.remove((thread, worker))
            except (ValueError, AttributeError):
                pass
            QApplication.restoreOverrideCursor()
            if _figure_replaced():
                return
            self.pbar.hide()
            self.statusBar().clearMessage()
            result = []
            unreadable = []
            for item in pending:
                path, serie = _item_path_serie(item)
                if path is not None:
                    img = loaded_imgs.get(path)
                    if isinstance(img, _LoadFailed):
                        unreadable.append(os.path.basename(path))
                        logger.warning('Could not read ' + path + ': ' + str(img.error))
                        continue
                    Image2D._lazy_mode = True
                    try:
                        img2d = Image2D(path, serie_to_open=serie)
                    finally:
                        Image2D._lazy_mode = False
                    if img is not None:
                        img2d.img = img
                        img2d.update_qimage()
                        self._max_project_new_z_stacks(img2d)
                else:
                    img2d = item
                result.append(img2d)
            if unreadable:
                self.statusBar().showMessage('Could not read (no reader opens this file): '
                                             + ', '.join(unreadable), 10000)
            if result:
                callback(result)
                self._record_dropped_plot_stats(result)
                QTimer.singleShot(0, self._maybe_show_edit_hint)

        worker = _ImgLoaderWorker(str_paths, loaded_imgs, series_map=series_map)
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.img_ready.connect(_on_img_ready, Qt.QueuedConnection)
        # end the thread from the worker itself: a queued quit needs the GUI event
        # loop, and a still-running QThread destroyed at exit crashes the process
        worker.finished.connect(thread.quit, Qt.DirectConnection)
        worker.finished.connect(_on_finished, Qt.QueuedConnection)
        thread.finished.connect(thread.deleteLater)
        # Keep Python references alive until the thread finishes (prevents GC)
        if not hasattr(self, '_active_img_loaders'):
            self._active_img_loaders = []
        self._active_img_loaders.append((thread, worker))
        thread.start()

    def _show_series_dialog(self, filename, series_names):
        """Show a dialog asking the user which series to open.

        Returns the selected series index (int) or None if the user cancels."""
        from qtpy.QtWidgets import QDialog, QVBoxLayout, QLabel, QListWidget, QPushButton, QHBoxLayout
        dlg = QDialog(self)
        dlg.setWindowTitle("Select Series")
        dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowStaysOnTopHint)
        layout = QVBoxLayout(dlg)

        basename = os.path.basename(filename)
        layout.addWidget(QLabel(
            f"<b>{basename}</b> contains <b>{len(series_names)}</b> series.<br>"
            f"Select the series to open:"
        ))

        list_widget = QListWidget()
        for i, name in enumerate(series_names):
            list_widget.addItem(f"[{i}] {name}")
        list_widget.setCurrentRow(0)
        layout.addWidget(list_widget)

        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("Open")
        skip_btn = QPushButton("Skip file")
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(skip_btn)
        layout.addLayout(btn_layout)

        result = [None]

        def on_ok():
            result[0] = list_widget.currentRow()
            dlg.accept()

        ok_btn.clicked.connect(on_ok)
        skip_btn.clicked.connect(dlg.reject)
        list_widget.itemDoubleClicked.connect(lambda _: on_ok())

        dlg.exec_()
        return result[0]

    def _resolve_series_for_files(self, filenames):
        """Check each file for multiple series and ask the user to pick one if needed.

        Returns a new list where multi-series files are replaced with
        (filename, serie_index) tuples.  Files skipped by the user are omitted."""
        result = []
        for f in filenames:
            if not isinstance(f, str):
                result.append(f)
                continue
            if is_forbidden_image_file(f):
                # sidecar/companion file (e.g. Leica .lifext) — not a real image
                logger.warning('Skipping unsupported companion file: ' + os.path.basename(f) +
                               ' - open the .lif file itself, not its sidecar.')
                continue
            try:
                n, names = get_series_info(f)
            except Exception:
                n, names = 1, None
            if n > 1:
                serie_idx = self._show_series_dialog(f, names)
                if serie_idx is None:
                    continue  # user chose to skip this file
                result.append((f, serie_idx))
            else:
                result.append(f)
        return result

    def all_images_directly(self, lst):
        if not lst:
            return
        self._load_images_then_callback(lst, self._finish_add_single_images)

    def add_images_as_max_projection(self, lst):
        """Drop menu 'As max projection': each stack shows the max over its
        last extra axis (Z, or time for a time series)."""
        if not lst:
            return

        def _project(img2d_list):
            for img2d in img2d_list:
                if isinstance(getattr(img2d, 'img', None), np.ndarray):
                    img2d.projection = 'max'
                    img2d.update_qimage()
            self._finish_add_single_images(img2d_list)
        self._load_images_then_callback(lst, _project)

    def _finish_add_single_images(self, img2d_list):
        for img2d in img2d_list:
            self.paint.EZFIG_panel.shapes_to_draw.append(img2d)
            self.paint.EZFIG_panel.force_update_size_of_parent.emit(img2d)
            self.paint.EZFIG_panel.force_update_size_of_parent.emit(img2d)
        self.paint.EZFIG_panel.update()
        self.paint.EZFIG_panel.update_size()
        if self.paint.EZFIG_panel.shapes_to_draw:
            self.paint.EZFIG_panel.set_current_selection(self.paint.EZFIG_panel.shapes_to_draw[-1])
        self.paint.EZFIG_panel.update_letters_required.emit()
        self.paint.EZFIG_panel.update_text_rows.emit()
        self.paint.EZFIG_panel.focus_required.emit()
        if self.paint.EZFIG_panel.shapes_to_draw:
            self.paint.EZFIG_panel.set_current_selection(self.paint.EZFIG_panel.shapes_to_draw[-1])
        self.fit_new_layout_to_page()            # before the undo step: one step for both
        self.paint.EZFIG_panel.undo_redo_save_required.emit()

    def fit_new_layout_to_page(self):
        """Images were added: a figure taller than one printed page gets rows
        (images lying one below the other), then a narrower width (gui/page_fit.py;
        View → Fit new layouts to the page). Returns what was done, or ''."""
        from pyfigures.gui.page_fit import fit_to_page
        try:
            note = fit_to_page(self)
        except Exception:
            traceback.print_exc()
            return ''
        if note:
            panel = self.paint.EZFIG_panel
            panel.set_current_selection(None)
            panel.update_letters_required.emit()
            panel.update_text_rows.emit()
            self.statusBar().showMessage(note, 20000)
        return note

    def create_panel(self, lst):
        # Pre-load Image2D objects one per event-loop tick; once all are ready,
        # show the panel-layout dialog with Image2D objects (not raw filenames) so
        # Group.__init__ won't re-load them.
        self._load_images_then_callback(lst,
            lambda imgs: self.paint.EZFIG_panel.defer_edit(300, lambda: self.paint.EZFIG_panel._create_panel_real(imgs)))

    def add_image_from_url_action(self):
        """Insert > Add image from URL / OME-Zarr / OMERO…: one image, added as a
        new row. For OME-Zarr the pyramid level is chosen from the image's own
        levels; an OMERO link may need a login and, for a big stack, a choice
        of planes."""
        url, ok = QInputDialog.getText(
            self, 'Add image from URL / OME-Zarr / OMERO',
            'Image URL, OME-Zarr URL (…/image.zarr), local .zarr folder,\n'
            'or the OMERO.web link of an image (…/webclient/img_detail/ID/):')
        url = (url or '').strip()
        if not ok or not url:
            return
        from pyfigures.path_resolution import source_exists
        if not source_exists(url):
            QMessageBox.warning(self, 'Not found', f'No image found at:\n{url}')
            return
        from batoolset import omero_web as O
        if O.is_omero_url(url):
            url = self._prepare_omero_url(url)
            if url:
                self.add_images_to_new_row([url])
            return
        if url.split('#', 1)[0].rstrip('/\\').lower().endswith('.zarr'):
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                from batoolset import ome_zarr as Z
                info = Z.describe(url)
                default_level = Z.level_size(url)[0]
            except Exception as e:
                QApplication.restoreOverrideCursor()
                QMessageBox.warning(self, 'Cannot read OME-Zarr', f'{url}\n\n{type(e).__name__}: {e}')
                return
            QApplication.restoreOverrideCursor()
            names = [str(n).lower() for n in info['axes']]
            items = []
            for lv in info['levels']:
                sh = lv['shape']
                w = sh[names.index('x')] if 'x' in names else sh[-1]
                h = sh[names.index('y')] if 'y' in names else sh[-2]
                px = ''
                if 'x' in names:
                    i = names.index('x')
                    unit = (info['units'][i] or 'micrometer').lower()
                    px = f", {lv['scale'][i] * Z._UNIT_TO_UM.get(unit, 1.0):.3g} µm/px"
                items.append(f"Level {lv['level']}: {w} × {h} px{px}")
            if len(items) > 1:
                item, ok = QInputDialog.getItem(self, 'Pyramid level',
                                                'Resolution to read (level 0 = full):',
                                                items, default_level, False)
                if not ok:
                    return
                level = items.index(item)
                base = url.split('#', 1)[0]
                url = base if level == default_level else f'{base}#level={level}'
        self.add_images_to_new_row([url])

    def omero_login(self, base):
        """Ask for an OMERO user name and password and log in (session kept in
        memory only). Returns True once logged in, False if cancelled."""
        from batoolset import omero_web as O
        for _ in range(3):
            user, ok = QInputDialog.getText(self, 'OMERO login', f'User name on {base}:')
            if not ok or not user.strip():
                return False
            password, ok = QInputDialog.getText(self, 'OMERO login', f'Password for {user.strip()}:',
                                                QLineEdit.EchoMode.Password)
            if not ok:
                return False
            try:
                O.login(base, user.strip(), password)
                return True
            except Exception as e:
                QMessageBox.warning(self, 'OMERO login failed', str(e))
        return False

    def _prepare_omero_url(self, url):
        """The OMERO link to add (canonical form + plane selection), after any
        login and, for a stack too big to read whole, the choice of planes.
        None if cancelled or unreadable."""
        from batoolset import omero_web as O
        fragment = url.split('#', 1)[1] if '#' in url else ''
        while True:
            base, image_id = O.parse_omero_url(url)
            url = O.canonical_url(base, image_id) + (f'#{fragment}' if fragment else '')
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                info = O.describe(url)
            except O.OmeroLoginRequired as e:
                QApplication.restoreOverrideCursor()
                if not self.omero_login(e.base):
                    return None
                continue
            except Exception as e:
                QApplication.restoreOverrideCursor()
                QMessageBox.warning(self, 'Cannot read the OMERO image', f'{url}\n\n{type(e).__name__}: {e}')
                return None
            QApplication.restoreOverrideCursor()
            size = info['size']
            n_bytes = size['width'] * size['height'] * info['rendered_planes'] * 2
            if info['rendered_planes'] <= O.MAX_PLANES and n_bytes <= O.DEFAULT_MAX_BYTES:
                return url
            default = f"z=0-{size['z'] - 1}&t=0" if size['z'] > 1 else 't=0'
            fragment, ok = QInputDialog.getText(
                self, 'Planes to read',
                f"{info['name'] or 'This image'} has {size['z']} Z × {size['t']} T × {size['c']} C "
                f"planes of {size['width']} × {size['height']} px: too many to read at once.\n"
                'Planes to read (z, t, c: e.g. z=0-9&t=0, or t=0,10,20&c=0,2):', text=default)
            fragment = (fragment or '').strip().lstrip('#')
            if not ok or not fragment:
                return None

    def _equation_dialog(self, **settings):
        """Run the equation dialog; return its values, or None if cancelled."""
        from pyfigures.gui.equation_dialog import EquationDialog
        dlg = EquationDialog(self, **settings)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None
        return dlg.values()

    def _write_equation(self, v):
        from pyfigures import equations as E
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            engine = v.get('engine', 'mathtext')
            return E.make_equation(self.current_file, v['latex'], v['font_size'], v['color'],
                                   v['fontset'], engine, v.get('preamble'),
                                   v.get('font') if engine == 'latex' else None)
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, 'Cannot typeset the equation', str(e))
            return None
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()

    def _equation_from_tex(self, tex_path):
        """A dropped .tex file -> the path of its panel (or None). A whole
        document (\\documentclass…: TikZ, a figure with \\includegraphics, a
        table) is compiled by LaTeX into a PDF panel (pyfigures.latex_document);
        a snippet is an equation, typeset with the LaTeX installation if there
        is one (full LaTeX), else its first formula with Matplotlib's mathtext."""
        from pyfigures import equations as E
        from pyfigures import latex_document as LD
        try:
            with open(tex_path, encoding='utf-8', errors='replace') as f:
                full = LD.is_full_document(f.read())
        except OSError as e:
            QMessageBox.warning(self, 'Cannot read the .tex file', str(e))
            return None
        if full:
            if E.find_tex_tool('pdflatex') is None:
                from pyfigures.gui.latex_support import offer_latex_install
                if not offer_latex_install(self, 'A .tex document is compiled by LaTeX'):
                    return None
            part = None
            try:
                parts = LD.parts_of(tex_path)
            except (OSError, ValueError):
                parts = []
            if len(parts) > 1:
                # several figures / tables / pictures: which one?
                names = [d for d, _ in parts]
                choice, ok = QInputDialog.getItem(
                    self, 'LaTeX document',
                    f'{os.path.basename(tex_path)} has {len(parts)} parts. Which one is the panel?',
                    names, 0, False)
                if not ok:
                    return None
                part = names.index(choice) + 1
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                return LD.make_document_panel(self.current_file, tex_path, part)
            except ValueError as e:
                QApplication.restoreOverrideCursor()
                QMessageBox.warning(self, 'Cannot compile the .tex document', str(e))
                return None
            finally:
                if QApplication.overrideCursor() is not None:
                    QApplication.restoreOverrideCursor()
        try:
            latex = E.read_tex_file(tex_path)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, 'Cannot read the .tex file', str(e))
            return None
        if E.latex_available():
            v = {'latex': latex, 'font_size': 12.0, 'color': 'black', 'fontset': 'cm',
                 'engine': 'latex', 'preamble': E.DEFAULT_PREAMBLE}
        else:
            v = {'latex': E.mathtext_formula(latex), 'font_size': 12.0, 'color': 'black',
                 'fontset': 'cm', 'engine': 'mathtext'}
        return self._write_equation(v)

    def add_equation_action(self):
        """Insert > Add equation (LaTeX)…: the equation is added as a new row."""
        v = self._equation_dialog()
        if not v:
            return
        path = self._write_equation(v)
        if path:
            self.add_images_to_new_row([path])

    def edit_equation(self, shape):
        """Right-click > Edit equation…: retypeset *shape*'s equation in place
        (same displayed height to start with), then reflow the figure so every
        row keeps its width."""
        from pyfigures import equations as E
        settings = E.read_settings(getattr(shape, 'filename', None) or '')
        if settings is None:
            return
        v = self._equation_dialog(**settings)
        if not v:
            return
        path = self._write_equation(v)
        if not path or os.path.abspath(path) == os.path.abspath(shape.filename):
            return
        shown_height = shape.height()
        shape.filename = path
        shape.setFigure(path)
        size = shape.renderer.defaultSize()
        shape.setWidth(size.width())
        shape.setHeight(size.height())
        if shown_height > 0:
            shape.setToHeight(shown_height)
        self._lazy_size_drift = True
        self._reflow_after_lazy_load()
        self.paint.EZFIG_panel.update_size()
        self.paint.EZFIG_panel.update()
        self.paint.EZFIG_panel.undo_redo_save_required.emit()   # was not undoable
        self._mark_dirty()

    def _latex_code_dialog(self, code=""):
        """Run the LaTeX code dialog until the code compiles (or it is
        cancelled); returns (code, pdf) or None."""
        from pyfigures.gui.latex_code_dialog import LatexCodeDialog
        from pyfigures.gui.latex_support import offer_latex_install
        if not offer_latex_install(self, 'A LaTeX code panel is compiled by LaTeX') and not code:
            return None
        dlg = LatexCodeDialog(self, code)
        while dlg.exec() == QDialog.DialogCode.Accepted:
            if not dlg.update_preview():
                continue                          # show the error, let the user fix it
            from pyfigures.latex_document import latex_code_pdf
            return dlg.code(), latex_code_pdf(dlg.code())
        return None

    def add_latex_code_action(self, *_):
        """Insert > Add LaTeX code panel…: a panel whose script is LaTeX code
        (MCP: add_latex_code), added as a new row."""
        res = self._latex_code_dialog()
        if not res:
            return None
        code, _ = res
        img2d = Image2D(custom_loading_script=code)
        if img2d.renderer is None:
            QMessageBox.warning(self, 'LaTeX code', img2d.script_log or 'The code could not be compiled.')
            return None
        panel = self.paint.EZFIG_panel
        panel._add_as_new_group([img2d], orientation='X', remove_from_parents=False)
        panel.update_size()
        panel.update()
        panel.set_current_selection(img2d)
        panel.update_letters_required.emit()
        panel.undo_redo_save_required.emit()
        self._mark_dirty()
        return img2d

    def edit_latex_code(self, shape):
        """Right-click > Edit LaTeX code…: change a LaTeX code panel's code and
        show the new result in place (same displayed height)."""
        res = self._latex_code_dialog(shape.custom_loading_script or '')
        if not res:
            return False
        code, pdf = res
        if code == shape.custom_loading_script:
            return False
        shown_height = shape.height()
        shape.custom_loading_script = code
        shape._show_script_file(pdf)
        if shown_height > 0:
            shape.setToHeight(shown_height)
        self._lazy_size_drift = True
        self._reflow_after_lazy_load()
        self.paint.EZFIG_panel.update_size()
        self.paint.EZFIG_panel.update()
        self.paint.EZFIG_panel.undo_redo_save_required.emit()   # was not undoable
        self._mark_dirty()
        return True

    def add_images_to_new_row(self, lst):
        self._load_images_then_callback(lst,
            lambda imgs: self.paint.EZFIG_panel._add_as_new_group(imgs, orientation='X', remove_from_parents=False))

    def add_images_to_new_col(self, lst):
        self._load_images_then_callback(lst,
            lambda imgs: self.paint.EZFIG_panel._add_as_new_group(imgs, orientation='Y', remove_from_parents=False))

    def add_images_combined_with_target(self, lst, target, orientation='X'):
        """Combine the dropped image(s) with an existing on-canvas *target* shape
        into a new row/column group, placing the target first then the dropped
        image(s). Used when a file is dropped ONTO an existing image/group."""
        def _combine(imgs):
            # target still on canvas? (it may have been removed meanwhile) — if not,
            # just add the dropped images as a new group on their own
            panel = self.paint.EZFIG_panel

            def holds(shapes):
                return any(s is target or (isinstance(s, Group) and holds(s.content)) for s in shapes)
            combined = ([target] + imgs) if target is not None and holds(panel.shapes_to_draw) else imgs
            panel._add_as_new_group(combined, orientation=orientation, remove_from_parents=True)
        self._load_images_then_callback(lst, _combine)

    # every format the drop accepts (the image formats Fiji opens)
    _IMAGE_FILTER = ("Images (" + " ".join("*" + e for e in IMAGE_FILE_EXTS) + ");;All Files (*)")

    def add_images_from_files_action(self, how):
        """Insert → Images from files: pick files, then do what the matching
        drag-and-drop choice does (row, column, grid panel, single images,
        combined with the selected panel, or a montage of one stack)."""
        target = None
        if how in ('with_row', 'with_col'):
            sel = self.paint.EZFIG_panel.selected_shape
            if isinstance(sel, list) and len(sel) == 1:
                sel = sel[0]
            if not isinstance(sel, (Image2D, Group)) or isinstance(sel, list):
                QMessageBox.information(self, 'Select a panel',
                                        'Click one panel or group first: the new images are '
                                        'placed next to it.')
                return False
            target = self.paint.EZFIG_panel.get_top_parent_of_shape(sel) or sel
        if how == 'montage':
            path = openFileNameDialog(parent_window=self, extensions=self._IMAGE_FILTER)
            if not path:
                return False
            return self.montage_from_file(path)
        files = openFileNamesDialog(parent_window=self, extensions=self._IMAGE_FILTER)
        if not files:
            return False
        resolved = self._resolve_series_for_files(list(files))
        if not resolved:
            return False
        if how == 'row':
            self.add_images_to_new_row(resolved)
        elif how == 'col':
            self.add_images_to_new_col(resolved)
        elif how == 'panel':
            self.create_panel(resolved)
        elif how == 'single':
            self.all_images_directly(resolved)
        else:
            self.add_images_combined_with_target(resolved, target,
                                                 'X' if how == 'with_row' else 'Y')
        return True

    @staticmethod
    def _stack_axes_of_file(path, serie=None):
        """[(axis letter, size)] of the time / Z axes of an image file with
        more than one frame ([] for a plain image or an unreadable file)."""
        from pyfigures.stack_info import stack_info
        if isinstance(path, str) and path.lower().endswith(('.svg', '.pdf')):
            # vector panels (equations, PDF pages) are never stacks — reading
            # them here, just to build the drop menu, started Fiji's JVM
            return []
        try:
            info = stack_info(path, serie)
        except Exception:
            return []
        lead = info['order'][:info['order'].index('h')] if 'h' in info['order'] else ''
        return [(k, info['sizes'][k]) for k in ('t', 'd') if k in lead and info['sizes'].get(k, 1) > 1]

    def montage_from_file(self, path, serie=None):
        """Montage of frames of a stack file that is not on the canvas yet
        (dropped alone, or picked in Insert → Images from files)."""
        from types import SimpleNamespace
        if isinstance(path, tuple):
            path, serie = path
        if not self._stack_axes_of_file(path, serie):
            QMessageBox.information(self, 'Not a stack',
                                    f'{os.path.basename(path)} has a single time point and Z '
                                    'slice: it is added as one image instead.')
            self.add_images_to_new_row([(path, serie) if serie is not None else path])
            return False
        return self._stack_montage_dialog(SimpleNamespace(filename=path, serie_to_open=serie),
                                          keep_crop_from=None)

    def _channel_split_selected(self, gray=True):
        """Insert → Stack views → Channel split (Magenta/Green mode): the
        right-click split of the selected multi-channel image."""
        sel = self.paint.EZFIG_panel.selected_shape
        if isinstance(sel, list) and len(sel) == 1:
            sel = sel[0]
        if isinstance(sel, Image2D) and getattr(sel, 'img', None) is None:
            sel.load_img()          # pixels not read yet (lazily loaded figure)
        img = getattr(sel, 'img', None)
        if not isinstance(sel, Image2D) or not isinstance(img, np.ndarray) \
                or 'c' not in (guess_dimensions(img) or '') or img.shape[-1] < 2:
            QMessageBox.information(self, 'Select a multi-channel image',
                                    'Click one image panel with several channels first.')
            return False
        self.paint.EZFIG_panel.selected_shape = sel
        self.paint.EZFIG_panel.split_channels(mode='gray' if gray else 'magenta')
        return True

    def edit_selected_image_action(self, tab='Annotations'):
        """Annotations → Draw ROIs, text, crop or rotate: the image editor of
        the selected panel (what double-clicking it opens), on its drawing
        tools tab (it opened on File infos)."""
        sel = self.paint.EZFIG_panel.selected_shape
        if isinstance(sel, list) and len(sel) == 1:
            sel = sel[0]
        if not isinstance(sel, Image2D) or sel.isText:
            QMessageBox.information(self, 'Select an image',
                                    'Click one image panel first (or simply double-click it).')
            return False
        self.paint.EZFIG_panel.update_image_annotations(image2d=sel, tab=tab or None)
        return True

    def _set_show_edit_hint(self, on):
        from pyfigures.gui.user_prefs import save_show_edit_hint
        save_show_edit_hint(on)

    def _set_fit_to_page(self, on):
        from pyfigures.gui.user_prefs import save_fit_to_page
        save_fit_to_page(on)

    def _set_page_size(self, name):
        from pyfigures.gui.user_prefs import save_page_size
        save_page_size(name)
        for n, act in self.page_size_actions.items():
            act.setChecked(n == name)

    def _set_max_project_z(self, on):
        from pyfigures.gui.user_prefs import save_max_project_z_stacks
        save_max_project_z_stacks(on)

    def _maybe_show_edit_hint(self):
        """Once per session, after images are first added: a bubble saying
        that double-clicking a panel crops, rotates or annotates it (only
        hinted at in the start-up tips before). Its "Don't show again" box
        and View → Show the 'double-click to edit' hint switch it off."""
        if getattr(self, '_edit_hint_shown', False) or not self.edit_hint_action.isChecked():
            return None
        if QApplication.activeModalWidget() is not None or getattr(self, '_dnd_menu', None) is not None:
            # never a second popup over a dialog or the drop menu: try later
            QTimer.singleShot(1500, lambda: _qt_alive(self) and self._maybe_show_edit_hint())
            return None
        self._edit_hint_shown = True
        box = _HintBubble(self, '<b>Tip: double-click an image</b> to crop, rotate, change its '
                                'colours or draw on it (ROIs, text, arrows, scale bar).<br>'
                                'Drag a panel onto another to swap or group them; right-click '
                                'for more.')
        self._edit_hint_check = box.dont
        box.dont.toggled.connect(lambda on: self.edit_hint_action.setChecked(not on))
        box.show_in(self.centralWidget() or self)
        self._edit_hint_box = box
        return box

    def _max_project_new_z_stacks(self, img2d):
        """A new Z stack shows its max projection instead of its first slice
        (View → Show new Z stacks as max projection). The projection acts on
        the last extra axis, so only stacks whose last one is Z are changed —
        a time series keeps its first frame."""
        if not self.max_proj_action.isChecked() or img2d.projection is not None \
                or not isinstance(getattr(img2d, 'img', None), np.ndarray):
            return
        try:
            dims = guess_dimensions(img2d.img) or ''
        except Exception:
            return
        extra = dims.replace('h', '').replace('w', '').replace('c', '')
        if extra and extra[-1] == 'd' and img2d.img.shape[dims.index('d')] > 1:
            img2d.projection = 'max'
            img2d.update_qimage()

    def eventFilter(self, obj, event):
        if obj == self.size_spinbox and event.type() == QEvent.KeyRelease:
            if event.key() == Qt.Key_Return or event.key() == Qt.Key_Enter:
                self.spinBoxEnterPressed.emit()
                return True
        return super().eventFilter(obj, event)

    def on_size_spinbox_value_changed(self, value=None):
        """
        This slot is called when the value of the size_spinbox changes.
        """
        self.update_size_in_unit()
        # what was selected when the width was typed: another panel clicked before the
        # timer ends must not take it
        selected = self.paint.EZFIG_panel.selected_shape
        self._width_edit = (self.size_spinbox.value(),
                            list(selected) if isinstance(selected, list) else selected)
        # Restart the timer every time the value changes
        self.value_changed_timer.start()

    # ── file-state helpers (dirty flag, title, save-before-discard) ──────────
    def _update_window_title(self):
        """Reflect the current file and unsaved-changes state in the title bar."""
        try:
            name = os.path.basename(self.current_file) if self.current_file else 'Untitled'
            recovered = getattr(self, '_recovered_from', None)
            if recovered is not None and not self.current_file:
                name = f'{os.path.basename(recovered) or name} (recovered)'
            marker = ' •' if getattr(self, '_dirty', False) else ''
            self.setWindowTitle(f'{name}{marker} — {__NAME__} v{__VERSION__}')
        except Exception:
            self.setWindowTitle(__NAME__ + ' v' + str(__VERSION__))

    def _mark_dirty(self):
        if not getattr(self, '_dirty', False):
            self._dirty = True
            self._dirty_since = time.monotonic()
            self._update_window_title()
            if getattr(self, '_save_reminder_timer', None) is None:
                self._save_reminder_timer = QTimer(self)
                self._save_reminder_timer.setInterval(60000)
                self._save_reminder_timer.timeout.connect(self._save_reminder_tick)
                self._save_reminder_timer.start()

    def _mark_clean(self):
        self._dirty = False
        # the undo state that is exactly the file on disk, if any: undoing or redoing back
        # to it is not a change (every undo asked to save, review 2026-12-17)
        state, file = getattr(self, 'last_called_state', None), getattr(self, 'current_file', None)
        self._saved_state = state if state and file and _same_file_content(state, file) else None
        self._update_window_title()
        from pyfigures.gui import autosave as _autosave
        _autosave.figure_clean(self)     # no recovery copy needed any more; File > Open recent

    def _mark_after_undo(self):
        state = self.last_called_state
        if state and state == getattr(self, '_saved_state', None) and self.current_file \
                and _same_file_content(state, self.current_file):
            self._mark_clean()
        else:
            self._mark_dirty()

    SAVE_REMINDER_S = 600

    def _recovery_folder(self):
        """Where the live session (chat / MCP sharing) keeps recovery copies of
        this figure, or None when the figure is not shared."""
        session = getattr(self, '_live_session', None)
        recovery = getattr(session, 'recovery', None)
        return str(recovery.folder) if recovery is not None else None

    def _save_reminder_tick(self, now=None):
        """Unsaved changes for 10 minutes: a small non-blocking reminder to save
        and, when the chat shares the figure, where its recovery copies are (a
        figure built in the chat was closed with no idea where it went,
        2026-11-03). Every 10 minutes at most; "Don't show this again" stops it
        for this session."""
        now = time.monotonic() if now is None else now
        if not getattr(self, '_dirty', False) or getattr(self, '_save_reminders_off', False) or _nobody_to_ask():
            return None
        if now - getattr(self, '_dirty_since', now) < self.SAVE_REMINDER_S or \
                now - getattr(self, '_last_save_reminder', -1e9) < self.SAVE_REMINDER_S:
            return None
        if QApplication.activeModalWidget() is not None or not self.isVisible():
            return None                                      # try again at the next tick
        self._last_save_reminder = now
        minutes = int((now - self._dirty_since) // 60)
        name = os.path.basename(self.current_file) if self.current_file else None
        html = (f'<b>Unsaved changes for {minutes} min.</b> Press <b>Ctrl+S</b> to save '
                + (f'<i>{name}</i>.' if name else 'this figure: it has never been saved.'))
        folder = self._recovery_folder()
        if folder:
            html += (f'<br>The chat keeps a recovery copy after each change in '
                     f'<i>{folder}</i>; it is not your file.')
        box = _HintBubble(self, html, timeout_ms=30000)
        box.dont.toggled.connect(lambda on: setattr(self, '_save_reminders_off', on))
        box.show_in(self.centralWidget() or self)
        self._save_reminder_box = box
        return box

    def _maybe_save_before_discard(self, action_label='continuing'):
        """If there are unsaved changes, ask the user. Returns True if the caller
        may proceed (saved or explicitly discarded), False to cancel the action."""
        self._flush_pending_checkpoints()      # an edit made just before counts too
        if not getattr(self, '_dirty', False):
            return True
        folder = self._recovery_folder()
        reply = QMessageBox.warning(
            self, 'Unsaved changes',
            f'This figure has unsaved changes. Save before {action_label}?'
            + (f'\n\nThe chat kept a recovery copy of it in {folder}.' if folder else ''),
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save)
        if reply == QMessageBox.Cancel:
            return False
        if reply == QMessageBox.Discard:
            return True
        # Save: proceed only if the save actually completed (user may cancel the
        # save dialog, or the write may fail)
        return bool(self.save_pyfigures())

    def open_figure(self, append=False):
        """User-initiated Open. Replacing the figure (append=False) prompts to
        save first; merging (append=True) does not discard anything."""
        if not append and not self._maybe_save_before_discard('opening another figure'):
            return
        self.reload_state(path_to_xml_file=None, append=append)

    def open_recent_figure(self, path):
        """File > Open recent: as File > Open, the file being known."""
        if not os.path.isfile(path):
            QMessageBox.information(self, 'Open recent', f'This figure is not there any more:\n{path}')
            return False
        if not self._maybe_save_before_discard('opening another figure'):
            return False
        self._start_pyf_loader([path], append=False, reset_undo=True)
        return True

    def recover_unsaved_figure(self):
        from pyfigures.gui import autosave
        return autosave.offer(self)

    def _become_figure(self, path):
        """The canvas now shows the file *path*: Save writes to it, and Undo starts here
        (it used to walk back into the previous figure, which Save then wrote over
        *path*)."""
        self.activate_or_reset_undo_redo()
        self.current_file = path
        self._mark_clean()
        # the state Undo comes back to after the first edit
        QTimer.singleShot(0, lambda: _qt_alive(self) and self._initial_undo_checkpoint())

    def _open_as_current_figure(self, path, action_label=None):
        """Replace the figure by the file *path* (figure library, recipe, draft); File >
        Open does the same in the background. *action_label*: ask to save unsaved work
        first (None when the caller already asked). False: not opened (cancelled, or No
        to the script question), and the window keeps its figure, file and history."""
        if action_label and not self._maybe_save_before_discard(action_label):
            return False
        with self._missing_images_told_later():
            if self.reload_state(path, append=False) is False:
                return False
        self._cancel_lazy_loading()            # images still loading for the previous figure
        self._discard_sidecar_stash()          # and its caption, if it was never saved
        self._become_figure(path)
        self._tell_missing_images_now()
        return True

    @contextlib.contextmanager
    def _missing_images_told_later(self):
        """The question about missing images waits until the window is on the opened figure:
        paths remapped from it before that were taken for the file's own, and lost."""
        self._missing_images_wait = True
        try:
            yield
        finally:
            self._missing_images_wait = False

    def _tell_missing_images_now(self):
        if self._missing_image_files() or self._missing_image_files(unreadable=True):
            self._initial_undo_checkpoint()    # before a remap, which is an edit Undo takes back
            self._warn_missing_images()

    def save_state(self, show_popup=True):
        if self.undo_stack and self.current_index < len(self.undo_stack):
            # User is undoing or redoing, do not save the state
            return

        # This is the debounced undo-checkpoint save (fired from a Qt timer/slot).
        # Guard it so a failure here (e.g. disk full, serialization error) degrades
        # to a status-bar warning instead of propagating out of the slot — an
        # unhandled exception in a slot makes PyQt6 abort the app with 0xC0000409.
        try:
            file_path = os.path.join(self.temp_dir.name, f"state_{self.counter}.xml")
            self.counter += 1
            self._save_state_to_file(file_path, popup='State Saved' if show_popup else None)

            # an action that asks for two checkpoints (Insert > LaTeX code panel)
            # recorded the same figure twice: the first Undo then seemed to do
            # nothing. A checkpoint identical to the current one is dropped.
            prev = self.undo_stack[self.current_index - 1] if 0 < self.current_index <= len(self.undo_stack) else None
            if prev is not None and prev == self.last_called_state and _same_file_content(prev, file_path):
                try:
                    os.remove(file_path)
                except OSError:
                    pass
                return prev     # (callers such as templatify read the state file returned)

            # print('checks before', self.current_index, self.last_called_state, file_path, self.undo_stack, self.redo_stack)

            self.undo_stack = self.undo_stack[:self.current_index]
            if not self.last_called_state in self.undo_stack and not self.last_called_state is None:  # very hacky but somehow seems required
                self.undo_stack.append(self.last_called_state)
            self.undo_stack.append(file_path)
            self.current_index = len(self.undo_stack)  # Update the current index
            self.redo_stack = []

            # print('checks after', self.current_index, self.last_called_state, file_path, self.undo_stack, self.redo_stack)

            self.last_called_state = file_path

            self.update_button_state()

            # a new checkpoint means the figure changed since it was last saved to
            # a real file (init/load paths call _mark_clean() right after to reset)
            self._mark_dirty()

            return self.last_called_state
        except Exception:
            logger.error('Could not save undo checkpoint:\n' + traceback.format_exc())
            try:
                self.statusBar().showMessage('Could not save undo checkpoint (see log).')
            except Exception:
                logger.debug('ignored', exc_info=True)
            return None

        # print('save state called', self.undo_stack)

    def _flush_pending_checkpoints(self):
        """An edit made less than 0.8 s ago (spacing spinner, a move) is still
        waiting for its debounced undo checkpoint. Record it now: otherwise the
        checkpoint landed AFTER the undo/redo, re-applied the edit and wiped
        the redo history. An edit still waiting to run (defer_edit) runs first
        for the same reason."""
        import time as _time
        t0 = _time.time()
        while getattr(self.paint.EZFIG_panel, 'pending_edits', 0) > 0 and _time.time() - t0 < 5:
            QApplication.processEvents()
            _time.sleep(0.01)
        spin_timer = getattr(self, 'main_space_spinner_changed_timer', None)
        if spin_timer is not None and spin_timer.isActive():
            spin_timer.stop()
            self.update_space_and_paint()
        width_timer = getattr(self, 'value_changed_timer', None)
        if width_timer is not None and width_timer.isActive():
            self.on_size_spinbox_value_changed_delayed()
        panel_timer = getattr(self.paint.EZFIG_panel, 'timer', None)
        if panel_timer is not None and panel_timer.isActive():
            panel_timer.stop()
            self.paint.EZFIG_panel.emit_undo_redo_save_required()

    @contextlib.contextmanager
    def _busy_status(self, doing, done):
        """A slow undo/redo gave no sign it was accepted: the status bar says
        what is happening (painted before the work starts) and the cursor
        waits until it is over."""
        self.statusBar().showMessage(doing)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().repaint()
        try:
            yield
        finally:
            QApplication.restoreOverrideCursor()
            self.statusBar().showMessage(done, 3000)

    def undo(self):
        self._flush_pending_checkpoints()
        recall_required = False
        if self._nothing_to_undo():
            self.update_button_state()
            return              # nothing to undo: not an edit, the figure stays clean
        if self.undo_stack and 0 < self.current_index <= len(self.undo_stack):
            file_path = self.undo_stack[self.current_index - 1]

            if file_path == self.last_called_state:
                # print('duplicate action need call undo one more time to make sense')
                recall_required = True

            # print('entering undo',file_path)
            self.last_called_state = file_path
            # with open(file_path, "r") as f:
            #     self.text_edit.setPlainText(f.read())
            if not recall_required and file_path:
                with self._busy_status('Undoing…', 'Undone.'):
                    self.reload_state(file_path, append=False)

            # self.redo_stack.append(self.undo_stack.pop())
            del self.undo_stack[self.current_index - 1]
            # self.redo_stack.insert(0, file_path)
            self.redo_stack.append(file_path)
            self.current_index -= 1
        self.update_button_state()
        self._mark_after_undo()

        if recall_required:
            self.undo()

    def select_all(self):
        if self.paint.EZFIG_panel.shapes_to_draw:
            self.paint.EZFIG_panel.selected_shape = list(self.paint.EZFIG_panel.shapes_to_draw)
            self.paint.EZFIG_panel.set_current_selection(self.paint.EZFIG_panel.selected_shape)
            self.paint.EZFIG_panel.update()
        else:
            self.paint.EZFIG_panel.selected_shape = None

    def redo(self):
        self._flush_pending_checkpoints()
        recall_required = False
        if not self.redo_stack:
            self.update_button_state()
            return              # nothing to redo
        if self.redo_stack:
            file_path = self.redo_stack.pop()  # why pop ???

            if file_path == self.last_called_state:
                recall_required = True

            self.last_called_state = file_path
            self.undo_stack.append(file_path)
            self.current_index += 1
            if not recall_required and file_path:
                with self._busy_status('Redoing…', 'Redone.'):
                    self.reload_state(file_path, append=False)
        self.update_button_state()
        self._mark_after_undo()
        if recall_required:
            self.redo()

    def reload_state(self, path_to_xml_file, append=True, skip_add_to_stack=False, warn_on_reload=False):
        if warn_on_reload:
            reply = QMessageBox.warning(self, 'Warning',
                                        'All unsaved changes will be lost. Are you sure you want to create a new file?',
                                        QMessageBox.Yes | QMessageBox.No)
            if reply != QMessageBox.Yes:
                return

        if not path_to_xml_file:
            # offer an opening of a file and warn
            path_to_xml_file = openFileNameDialog(parent_window=self,
                                                  extensions="Supported Files (*.pyf);;All Files (*)")

            if path_to_xml_file:
                # Load in the background with progressive image display (same fast path
                # as drag-and-drop): the layout appears immediately and images fill in
                # one by one. The security prompt for script files and the undo reset
                # happen in _on_pyf_file_ready.
                # (a merge keeps the history: it is one undoable step)
                self._start_pyf_loader([path_to_xml_file], append=append, reset_undo=not append)
            return

        if path_to_xml_file:
            xml_string = read_string_from_file(path_to_xml_file)

            if os.path.exists(smart_name_parser(path_to_xml_file, 'full_no_ext') + '.files'):
                # replace all names in files with consolidated ones
                # we fix all filenames at launch
                xml_string = _update_filename_of_consolidated_files(path_to_xml_file, xml_string)

                # print(xml_string)
            # figure moved to another folder / disk / OS: find its source files
            # relative to where the .pyf is now
            xml_string, _moved = resolve_moved_paths(xml_string, path_to_xml_file)
            if _moved:
                self._on_pyf_paths_relocated(path_to_xml_file, len(_moved))

            # building the objects runs the panels' scripts: this path never asked
            # (figure library, procedures, headless renders, review 2026-12-17).
            # A copy this window saved for one of its own menu actions (channel merge,
            # stack views, table panel...: saved, edited by the tool, reloaded) holds the
            # figure's scripts plus the one the person's action just made: not asked
            if self._is_own_temp_copy(path_to_xml_file):
                from pyfigures import script_trust
                script_trust.accept_xml(xml_string)
            if not self._scripts_allowed(xml_string, path_to_xml_file):
                return False

            properties = deserialize_to_dict(xml_string)
            # print(properties)
            objects = create_object(list.__name__, properties)

            gui_params = self._take_page_settings(
                objects, apply=not append or not self.paint.EZFIG_panel.shapes_to_draw)

            if append:
                self.paint.EZFIG_panel.shapes_to_draw.extend(objects)
            else:
                self.paint.EZFIG_panel.shapes_to_draw = objects
                self._restore_lettering(gui_params)
                self._bind_label_maths(path_to_xml_file)

            self.paint.EZFIG_panel.set_current_selection(
                None)  # need empty the selection because the chance that it works is limited
            self.arrange_text_rows()
            self.paint.EZFIG_panel.update_size()
            self.paint.EZFIG_panel.update()
            self._warn_missing_images()

            if not skip_add_to_stack:
                if not self.undo_stack:  # if there is no undo --> add one
                    self.save_state(show_popup=False)

    def _nothing_to_undo(self):
        """No checkpoint, or only the one of the figure as it is now (just opened, new)."""
        return not (self.undo_stack and 0 < self.current_index <= len(self.undo_stack)) or \
            (self.current_index == 1 and self.undo_stack[0] == self.last_called_state)

    def update_button_state(self):
        self.undo_button.setEnabled(not self._nothing_to_undo())
        self.redo_button.setEnabled(len(self.redo_stack) > 0)

    # ------------------------------------------------------------------
    # Help > Debug > Record a bug (pyfigures/gui/bug_recorder.py)
    # ------------------------------------------------------------------
    def start_bug_recording(self):
        from pyfigures.gui.bug_recorder import BugRecorder
        rec = getattr(self, '_bug_recorder', None)
        if rec is not None and rec.active:
            return rec.folder
        self._bug_recorder = BugRecorder(self)
        folder = self._bug_recorder.start()
        self.record_bug_action.setEnabled(False)
        self.stop_record_action.setEnabled(True)
        self.statusBar().showMessage('Recording: do what went wrong, then Help → Debug → Stop recording', 8000)
        return folder

    def stop_bug_recording(self, ask=True):
        rec = getattr(self, '_bug_recorder', None)
        if rec is None or not rec.active:
            return None
        folder = rec.stop(ask=ask and not _nobody_to_ask())
        self.record_bug_action.setEnabled(True)
        self.stop_record_action.setEnabled(False)
        if folder and ask and not _nobody_to_ask():
            QMessageBox.information(self, 'Bug report saved',
                                    f'Saved in:\n{folder}\n\nIt stays on this computer. To turn it into '
                                    'a test: python -m pyfigures.gui.bug_recorder make-test <folder> '
                                    '<tests/recordings/name>, or ask the MCP server (read_bug_recording).')
        return folder

    def open_bug_recordings_folder(self):
        from pyfigures.gui.bug_recorder import recordings_dir
        folder = recordings_dir()
        os.makedirs(folder, exist_ok=True)
        from qtpy.QtCore import QUrl
        from qtpy.QtGui import QDesktopServices
        if not _nobody_to_ask():
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        return folder

    def closeEvent(self, event):
        # quitting while recording a bug: describe it first (the recording ends here)
        if getattr(self, '_bug_recorder', None) is not None and self._bug_recorder.active:
            self.stop_bug_recording(ask=not _nobody_to_ask())
        # offer to save unsaved changes before quitting
        if not self._maybe_save_before_discard('quitting'):
            event.ignore()
            return
        from pyfigures.gui import autosave as _autosave
        _autosave.closed(self)           # saved or given up on purpose: its recovery copies go

        try:
            # Close the ColorAssistant if it exists
            if self.color_assistant is not None:
                self.color_assistant.close()
        except Exception:
            traceback.print_exc()

        # graceful shutdown: abandon progressive loads and join loader threads so
        # nothing is mid-flight when the process ends
        self._pyf_load_queue = []
        try:
            self._cancel_lazy_loading()
        except Exception:
            logger.debug('ignored', exc_info=True)
        try:
            self._stop_all_img_loaders()
        except Exception:
            logger.debug('ignored', exc_info=True)
        try:
            self.temp_dir.cleanup()
        except Exception:
            logger.debug('ignored', exc_info=True)
        if getattr(self, '_guide_mailbox', None) is not None:
            try:
                self._guide_mailbox.close()
            except Exception:
                traceback.print_exc()
        if getattr(self, '_live_server', None) is not None:
            try:
                from pyfigures.assistant.launch import stop_live_session
                stop_live_session(self)
            except Exception:
                traceback.print_exc()
        if getattr(self, '_started_mcp_http', False):
            try:
                from pyfigures.gui.mcp_server_dialog import stop_autostarted_http_server
                stop_autostarted_http_server()
            except Exception:
                traceback.print_exc()
        try:
            self._cleanup_qc_temp_dirs()
            self._discard_sidecar_stash()
        except Exception:
            logger.debug('ignored', exc_info=True)

        event.accept()
        # NB: do NOT os._exit here. Force-terminating on window close breaks
        # multi-window use and headless tests (which close throwaway GUIs). The
        # process is force-terminated once, after the Qt event loop returns, in
        # run_pyfigures() — that is where the ImageJ/JVM non-daemon threads (which
        # would otherwise hang the interpreter) are dealt with.

    def _login_to_omero_servers_of(self, pyf_list):
        """A figure with images on a private OMERO server: log in (once per
        server) before its images are read in the background."""
        import re as _re
        from batoolset import omero_web as O
        checked = set()
        for path in pyf_list:
            try:
                with open(path, encoding='utf-8', errors='replace') as f:
                    text = f.read()
            except OSError:
                continue
            for url in _re.findall(r'https?://[^"<>\s]+', text):
                parsed = O.parse_omero_url(url.replace('&amp;', '&'))
                if parsed is None or parsed[0] in checked:
                    continue
                checked.add(parsed[0])
                try:
                    _off_gui_thread(lambda u=url.replace('&amp;', '&'): O.image_data(u))
                except O.OmeroLoginRequired as e:
                    QApplication.restoreOverrideCursor()
                    self.omero_login(e.base)
                except Exception:
                    logger.debug('ignored', exc_info=True)                  # unreachable server etc.: reported when the image loads

    def _start_pyf_loader(self, pyf_list, only_pyf_drop=False, append=True, reset_undo=False,
                          drop_opens=None):
        """Start a background thread to load .pyf files without blocking the UI.

        append=False replaces the current figure with the first loaded file
        (File>Open toolbar behaviour); reset_undo resets the undo stack right
        before the objects are applied (interactive Open). *drop_opens*: the one .pyf
        dropped on an empty canvas, which is opening it (Save writes back to it).

        One load at a time: a second one asked meanwhile waits its turn. Both used the
        same flags, so the first took the second's file and mode (review 2026-12-17)."""
        if getattr(self, '_pyf_loads_pending', 0) > 0:
            self._pyf_load_queue = getattr(self, '_pyf_load_queue', []) + [
                (pyf_list, only_pyf_drop, append, reset_undo, drop_opens)]
            return
        if drop_opens and (self.paint.EZFIG_panel.shapes_to_draw or self.current_file):
            drop_opens = None            # it waited, and the canvas has a figure now: merged
        self._pyf_drop_opens = drop_opens
        self._missing_warned_for = None      # every opening says which images are missing
        self._login_to_omero_servers_of(pyf_list)
        # until _on_pyf_loading_done has run on this thread: the loader thread
        # can end before its queued results reach the window (wait_for_images)
        self._pyf_loads_pending = getattr(self, '_pyf_loads_pending', 0) + 1
        self._pyf_only_drop = only_pyf_drop
        self._pyf_append = append
        self._pyf_reset_undo_pending = reset_undo
        self._pyf_replace_pending = not append
        # when a single .pyf fully replaces the figure, remember it so Save writes
        # back to it (instead of prompting for a new filename)
        self._pyf_single_source = pyf_list[0] if (len(pyf_list) == 1 and not append) else None
        # what this load really did (read in _on_pyf_loading_done): a file refused at
        # the script prompt, or that failed to load, must not become the window's
        # file (Ctrl+S then wrote the old figure over it, marked clean)
        self._pyf_applied = 0
        self._pyf_canvas_cleared = False
        if not append:
            self._bind_label_maths(self._pyf_single_source)
        self.statusBar().showMessage('Loading .pyf file(s), please wait...')
        QApplication.setOverrideCursor(Qt.WaitCursor)
        thread = QThread(self)
        worker = _PyfLoaderWorker(pyf_list)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.file_ready.connect(self._on_pyf_file_ready)
        worker.file_error.connect(self._on_pyf_file_error)
        worker.paths_relocated.connect(self._on_pyf_paths_relocated)
        worker.finished.connect(self._on_pyf_loading_done)
        # direct: the thread ends even if the GUI event loop never runs again
        worker.finished.connect(thread.quit, Qt.DirectConnection)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        # Keep a reference so GC doesn't destroy thread/worker before they finish
        self._pyf_loader_thread = thread
        self._pyf_loader_worker = worker
        thread.start()

    @Slot(str, int)
    def _on_pyf_paths_relocated(self, path, n):
        # the figure in memory now points at the files' new location; saving
        # stores those paths (the resolver maps them back on the other OS)
        self._n_paths_relocated = n
        logger.info(f'{os.path.basename(path)}: found {n} moved source file(s) '
                    f'relative to the .pyf location')
        self.statusBar().showMessage(
            f'Found {n} source file(s) at a new location relative to the figure.', 8000)

    def _scripts_allowed(self, xml_string, path=None):
        """May this figure's panel scripts run? PyFigures' own plot / table scripts and
        those accepted this session never ask (pyfigures.script_trust); any other asks
        once, No being the default. The one place every way of opening a figure asks
        (File > Open, a drop, the figure library, reloads): some never asked."""
        from pyfigures import script_trust
        scripts = script_trust.untrusted(xml_string)
        if not scripts:
            return True
        answer = getattr(self, '_script_answer', None)
        if answer is not None:                 # an off-screen window: nobody would see the question
            if answer:
                script_trust.accept(scripts)
            return answer
        name = os.path.basename(str(path)) if path else 'This figure'
        self._script_question = True           # the chat's model must not answer it (native_gui)
        try:
            reply = QMessageBox.warning(
                self, 'Security Warning',
                f'{name} contains {len(scripts)} panel script(s) that PyFigures did not write. '
                'Opening it runs them on this computer, with your rights, now and each time '
                'it is opened.\n\nOnly open it if you trust where it comes from. Open it?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        finally:
            self._script_question = False
        if reply != QMessageBox.Yes:
            return False
        script_trust.accept(scripts)
        return True

    @Slot(str, object, bool)
    def _on_pyf_file_ready(self, path, properties, has_script):
        try:
            if has_script:
                if not self._scripts_allowed(properties, path):
                    QApplication.restoreOverrideCursor()
                    self.statusBar().clearMessage()
                    return
                # user approved: only now parse the xml and build the objects (which
                # runs the scripts). Scripted files then take the SAME progressive path as
                # plain files: scripts run during create_object below, but regular
                # images are loaded lazily with progress feedback instead of blocking.
                properties = deserialize_to_dict(properties)
            if True:
                # Build objects without loading pixel data (lazy mode) so the canvas
                # appears instantly with correct layout, then load images progressively.
                Image2D._lazy_mode = True
                try:
                    objects = create_object(list.__name__, properties)
                finally:
                    Image2D._lazy_mode = False
                # only now: a file that cannot be built left the open figure without its
                # undo history and file name
                if getattr(self, '_pyf_reset_undo_pending', False):
                    self._pyf_reset_undo_pending = False
                    self.activate_or_reset_undo_redo()
                if getattr(self, '_pyf_replace_pending', False):
                    # File>Open replaces the current figure (only for the first file)
                    self._pyf_replace_pending = False
                    self._cancel_lazy_loading()  # drop pending loads from the figure being replaced
                    self.paint.EZFIG_panel.shapes_to_draw = []
                    self.paint.EZFIG_panel.set_current_selection(None)
                    self._set_page_background(None)
                    self._pyf_canvas_cleared = True
                self._apply_pyf_objects(objects)
                self._pyf_applied = getattr(self, '_pyf_applied', 0) + 1
                # Collect all Image2D objects that still need pixel data — including
                # those nested in Groups (content) and insets stored in annotations —
                # and queue progressive loading.
                pending = []
                stack = list(objects)
                while stack:
                    obj = stack.pop()
                    if isinstance(obj, Image2D):
                        if obj.filename is not None and obj.img is None and obj.filename != '@template@':
                            # drawn as "Loading…", not as a red "Error", until
                            # its pixels arrive (or fail: _on_img_ready)
                            _pixels_pending(obj, True)
                            pending.append(obj)
                    if hasattr(obj, 'content') and obj.content:
                        stack.extend(obj.content)
                    annots = getattr(obj, 'annotations', None)
                    if annots:
                        stack.extend([a for a in annots if isinstance(a, Image2D)])
                if pending:
                    if not hasattr(self, '_lazy_img_queue'):
                        self._lazy_img_queue = []
                    queue_was_empty = not self._lazy_img_queue
                    self._lazy_img_queue.extend(pending)
                    if queue_was_empty:
                        self._lazy_img_done = 0
                        self._lazy_img_total = len(pending)
                        # reset the drift flag for this loading session (see
                        # _on_img_ready / _reflow_after_lazy_load)
                        self._lazy_size_drift = False
                    else:
                        self._lazy_img_total = getattr(self, '_lazy_img_total', 0) + len(pending)
                    self.pbar.setRange(0, self._lazy_img_total)
                    self.pbar.setValue(getattr(self, '_lazy_img_done', 0))
                    self.pbar.show()
                    self.statusBar().showMessage(f'Loading {getattr(self, "_lazy_img_done", 0)}/{self._lazy_img_total} image(s)...')
                    if queue_was_empty:
                        QTimer.singleShot(0, self._load_next_lazy_image)
                else:
                    # No images to lazy-load — clear the wait state now
                    QApplication.restoreOverrideCursor()
                    self.statusBar().clearMessage()
        except Exception:
            traceback.print_exc()
            logger.error('could not load ' + str(path))
            # clear the wait state and tell the user instead of spinning forever
            QApplication.restoreOverrideCursor()
            self.pbar.hide()
            self.statusBar().showMessage('Could not open ' + os.path.basename(str(path)))
            QMessageBox.warning(self, 'File could not be opened',
                                'The file could not be opened:\n' + str(path))

    def _load_next_lazy_image(self):
        """Load one pending Image2D's pixel data in a background thread, then continue."""
        if not getattr(self, '_lazy_img_queue', None):
            # Queue empty — nothing to load (or already exhausted); ensure cursor is restored.
            self._lazy_load_finished()
            QApplication.restoreOverrideCursor()
            self.pbar.hide()
            self.statusBar().clearMessage()
            return
        # token for the current loading session; _cancel_lazy_loading() bumps it so
        # background reads that finish after a New/replace become no-ops
        gen = getattr(self, '_lazy_generation', 0)

        img2d = self._lazy_img_queue.pop(0)
        if img2d.filename is None or img2d.img is not None:
            if self._lazy_img_queue:
                QTimer.singleShot(0, self._load_next_lazy_image)
            else:
                # Queue exhausted via skips — restore cursor now.
                self._flush_lazy_refresh()
                self._lazy_load_finished()
                QApplication.restoreOverrideCursor()
                self.pbar.hide()
                self.statusBar().clearMessage()
            return

        lazy_results = {}
        serie = getattr(img2d, 'serie_to_open', None)
        series_map = {img2d.filename: serie} if serie is not None else {}
        worker = _ImgLoaderWorker([img2d.filename], lazy_results, series_map=series_map)
        thread = QThread(self)
        worker.moveToThread(thread)

        def _on_img_ready(path):
            if not _qt_alive(self) or getattr(self, '_lazy_generation', 0) != gen:
                return  # window gone, or loading cancelled (New/replace) — discard
            img = lazy_results.get(path)
            _pixels_pending(img2d, False)          # loaded, or a real error from now on
            if isinstance(img, _LoadFailed):
                # the panel stays empty (its img None): set as the image, the
                # sentinel left the panel without a qimage and every repaint
                # raised; _warn_missing_images then says which files failed
                img = None
            if img is not None:
                # The fast layout was computed from the size stored in the .pyf
                # (get_raw_size() falls back to the serialized width/height while
                # img is None). If the real file on disk has since been resized or
                # replaced, its true size differs and the stored layout is stale —
                # remember that so _reflow_after_lazy_load() repacks it. Otherwise
                # the figure stays misaligned until the user nudges a size by hand.
                try:
                    old_w, old_h = img2d.get_raw_size()
                except Exception:
                    old_w, old_h = None, None
                img2d.img = img
                img2d.update_qimage()
                try:
                    new_w, new_h = img2d.get_raw_size()
                    if (old_w and old_h and
                            (abs(new_w - old_w) > 0.5 or abs(new_h - old_h) > 0.5)):
                        self._lazy_size_drift = True
                except Exception:
                    logger.debug('ignored', exc_info=True)
            self._schedule_lazy_refresh()

        def _on_finished():
            _pixels_pending(img2d, False)          # even if no result came back
            if not _qt_alive(self):
                return  # the window was destroyed while this image was loading
            try:
                thread.quit()
            except RuntimeError:
                pass
            try:
                self._active_img_loaders.remove((thread, worker))
            except (ValueError, AttributeError):
                pass
            if getattr(self, '_lazy_generation', 0) != gen:
                return  # cancelled — do not advance progress or chain to the next image
            self._lazy_img_done = getattr(self, '_lazy_img_done', 0) + 1
            self._schedule_lazy_refresh()
            if self._lazy_img_queue:
                QTimer.singleShot(0, self._load_next_lazy_image)
            else:
                self._flush_lazy_refresh()
                self._lazy_load_finished()
                QApplication.restoreOverrideCursor()
                self.pbar.hide()
                self.statusBar().clearMessage()

        worker.img_ready.connect(_on_img_ready, Qt.QueuedConnection)
        # direct: the thread ends even if the GUI event loop never runs again
        worker.finished.connect(thread.quit, Qt.DirectConnection)
        worker.finished.connect(_on_finished, Qt.QueuedConnection)
        thread.started.connect(worker.run)
        thread.finished.connect(thread.deleteLater)
        if not hasattr(self, '_active_img_loaders'):
            self._active_img_loaders = []
        self._active_img_loaders.append((thread, worker))
        thread.start()

    _LAZY_REFRESH_MS = 150

    def _schedule_lazy_refresh(self):
        """While images stream in, refresh the canvas and the progress display
        at most every _LAZY_REFRESH_MS. Refreshing per image redrew the WHOLE
        figure each time (QProgressBar.setValue repaints synchronously, flushing
        the pending canvas update too): 44 full repaints = 2.3 s of a 5.5 s open
        of a 61-panel figure."""
        timer = getattr(self, '_lazy_refresh_timer', None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(self._LAZY_REFRESH_MS)
            timer.timeout.connect(self._flush_lazy_refresh)
            self._lazy_refresh_timer = timer
        if not timer.isActive():
            timer.start()

    def _flush_lazy_refresh(self):
        timer = getattr(self, '_lazy_refresh_timer', None)
        if timer is not None:
            timer.stop()
        done = getattr(self, '_lazy_img_done', 0)
        n_total = getattr(self, '_lazy_img_total', 1)
        try:
            self.pbar.setValue(done)
            if done < n_total:
                self.statusBar().showMessage(f'Loading {done}/{n_total} image(s)...')
        except Exception:
            logger.debug('ignored', exc_info=True)
        self.paint.EZFIG_panel.update()

    def _reflow_after_lazy_load(self):
        """Repack the figure after progressive image loading finishes, but only if
        a loaded image's true pixel size differed from the size assumed during the
        fast (stored-size) layout.

        The fast open path lays the figure out from the sizes stored in the .pyf so
        the canvas appears instantly, then streams in the real pixels. If a file on
        disk was resized/replaced since the .pyf was saved, its stored size is stale
        and the row it sits in stays misaligned until the user nudges a size by hand.
        Repacking each top-level group to its intended width here (the same
        set_to_width the manual resize uses) makes the figure self-correct on open.
        Repacking is idempotent for rows whose sizes did not drift."""
        if not getattr(self, '_lazy_size_drift', False):
            return
        self._lazy_size_drift = False
        try:
            for shape in list(self.paint.EZFIG_panel.shapes_to_draw):
                if isinstance(shape, Group) and not getattr(shape, 'isText', False):
                    target = getattr(shape, 'size', None) or shape.getRect(all=True).width()
                    set_to_width(shape, target)
            # realign side-label text rows to the (possibly changed) group heights;
            # this also calls update_size() + update() on the panel
            self.arrange_text_rows()
        except Exception:
            traceback.print_exc()

    def _missing_image_files(self, unreadable=False):
        """Source files of the figure's panels and insets that are not on disk
        (moved / renamed / deleted since the figure was saved): those panels
        draw nothing. With *unreadable*: the files that ARE there but could
        not be loaded (an online-only cloud file, a damaged file). Templates,
        scripted panels and OMERO links never count."""
        from pyfigures.path_resolution import source_exists
        missing, stack = [], list(self.paint.EZFIG_panel.shapes_to_draw)
        while stack:
            obj = stack.pop(0)
            if isinstance(obj, Image2D) and not getattr(obj, 'isText', False):
                fn = obj.filename
                if (fn and fn != '@template@' and not getattr(obj, 'custom_loading_script', None)
                        and (obj.img is None or isinstance(obj.img, QRectF))
                        and getattr(obj, 'renderer', None) is None
                        and not str(fn).lower().startswith('omero:')
                        and source_exists(fn) == unreadable and fn not in missing):
                    missing.append(fn)
            if getattr(obj, 'content', None):
                stack.extend(obj.content)
            stack.extend(a for a in (getattr(obj, 'annotations', None) or []) if isinstance(a, Image2D))
        return missing

    def _warn_missing_images(self):
        """Opening a figure whose images moved left their panels silently
        empty: say which files are missing and offer Remap image paths, with
        the missing files' folder already filled in."""
        if getattr(self, '_missing_images_wait', False):
            return []
        missing = self._missing_image_files()
        unreadable = self._missing_image_files(unreadable=True)
        key = frozenset(missing + unreadable)
        warned = getattr(self, '_missing_warned_for', None) or frozenset()
        # fewer missing files than already reported = the user (or the chat) is
        # relinking them: no dialog after each one (9 replacements gave 9 dialogs,
        # 2026-11-05); the status bar still says what is left. Opening a figure resets it.
        if not key or key <= warned:
            if key:
                self.statusBar().showMessage(f'{len(key)} image file(s) still missing or unreadable'
                                             + (' (QC → Remap image paths…)' if missing else ''), 15000)
            return missing
        self._missing_warned_for = key
        n = len(missing)
        parts = []
        if missing:
            logger.warning(f'{n} image file(s) not found: ' + ', '.join(missing[:5]))
            parts.append(f'{n} image file(s) not found')
        if unreadable:
            logger.warning(f'{len(unreadable)} image file(s) could not be read: ' + ', '.join(unreadable[:5]))
            parts.append(f'{len(unreadable)} could not be read')
        self.statusBar().showMessage(' and '.join(parts) + ': their panels are empty'
                                     + (' (QC → Remap image paths…)' if missing else ''), 15000)
        if _nobody_to_ask():
            return missing

        def listed(files):
            return '\n'.join(files[:8]) + (f'\n… and {len(files) - 8} more' if len(files) > 8 else '')
        text = ''
        if missing:
            text += (f'{n} image file(s) of this figure could not be found, so their panels are '
                     f'empty:\n\n{listed(missing)}\n\nIf they moved, point the figure at their new '
                     f'folder with Remap image paths.')
        if unreadable:
            from pyfigures.mcp_tools.core import cloud_placeholder_note
            cloud = any(cloud_placeholder_note(f) for f in unreadable)
            text += (('\n\n' if text else '') + f'{len(unreadable)} image file(s) are there but could '
                     f'not be read:\n\n{listed(unreadable)}'
                     + ('\n\nSome are online-only cloud files (OneDrive / Dropbox) that could not be '
                        'downloaded: make them available offline (\'Always keep on this device\') '
                        'and open the figure again.' if cloud else ''))
        box = QMessageBox(QMessageBox.Warning, 'Images not found' if missing else 'Images not readable',
                          text, parent=self)
        remap = box.addButton('Remap image paths…', QMessageBox.AcceptRole) if missing else None
        box.addButton(QMessageBox.Close)
        box.exec()
        if remap is not None and box.clickedButton() is remap:
            try:
                folder = os.path.commonpath([os.path.dirname(str(m)) for m in missing])
            except ValueError:                    # different drives
                folder = os.path.dirname(str(missing[0]))
            self.remap_paths_action(old_prefix=folder)
        return missing

    def _lazy_load_finished(self):
        self._reflow_after_lazy_load()
        # after the loader's own clean-up, which clears the status bar
        QTimer.singleShot(0, lambda: _qt_alive(self) and self._warn_missing_images())

    def _cancel_lazy_loading(self):
        """Abandon any in-progress progressive image loading (e.g. when the user
        presses New or opens a replacement figure). The image queue is emptied and
        the loading generation is bumped, so a background read still in flight
        finishes and is discarded instead of flooding the UI thread with
        update_qimage()/repaint work for images no longer on the canvas."""
        self._lazy_generation = getattr(self, '_lazy_generation', 0) + 1
        for img2d in getattr(self, '_lazy_img_queue', None) or []:
            _pixels_pending(img2d, False)
        self._lazy_img_queue = []
        QApplication.restoreOverrideCursor()
        try:
            self.pbar.hide()
        except Exception:
            logger.debug('ignored', exc_info=True)
        try:
            self.statusBar().clearMessage()
        except Exception:
            logger.debug('ignored', exc_info=True)

    def _stop_all_img_loaders(self, timeout_ms=30000):
        """Stop every background loader thread (.pyf parsing and image reads) and
        wait for it — on close / application quit. A QThread destroyed while
        still running takes the whole process down, so the workers are told to
        stop after their current file and joined (one image read is bounded;
        the timeout only guards against a hung reader)."""
        pairs = list(getattr(self, '_active_img_loaders', []))
        pyf_thread = getattr(self, '_pyf_loader_thread', None)
        if pyf_thread is not None:
            pairs.append((pyf_thread, getattr(self, '_pyf_loader_worker', None)))
        for thread, worker in pairs:
            try:
                if worker is not None:
                    worker.cancel()
                    # drop callbacks already queued for this window: delivered
                    # after the window is gone they touched freed widgets
                    for sig_name in ('img_ready', 'finished'):
                        try:
                            getattr(worker, sig_name).disconnect()
                        except (TypeError, RuntimeError, AttributeError):
                            pass
                if thread.isRunning():
                    thread.quit()
                    if not thread.wait(timeout_ms):
                        logger.error('a background loader thread did not stop in time')
            except RuntimeError:
                pass        # the C++ thread was already deleted (deleteLater)
        self._active_img_loaders = []
        self._pyf_loader_thread = None
        self._pyf_loader_worker = None

    @Slot(str, str)
    def _on_pyf_file_error(self, path, error_msg):
        logger.error('could not read ' + str(path) + ': ' + error_msg)
        # never leave the wait cursor spinning silently on a failed load
        QApplication.restoreOverrideCursor()
        self.pbar.hide()
        self.statusBar().showMessage('Could not open ' + os.path.basename(str(path)))
        QMessageBox.warning(self, 'File could not be opened',
                            'The file could not be opened:\n' + str(path) +
                            '\n\nReason: ' + str(error_msg))

    @Slot()
    def _on_pyf_loading_done(self):
        try:
            self._finish_pyf_load()
        finally:
            waiting = getattr(self, '_pyf_load_queue', [])
            if waiting and not self._pyf_loads_pending:
                self._pyf_load_queue = waiting[1:]
                try:
                    self._pyf_loader_thread.wait(5000)   # its last lines, before it is let go
                except (RuntimeError, AttributeError):
                    pass
                self._start_pyf_loader(*waiting[0])

    def _finish_pyf_load(self):
        self._pyf_loads_pending = max(0, getattr(self, '_pyf_loads_pending', 0) - 1)
        source = getattr(self, '_pyf_single_source', None)
        opened_by_drop = getattr(self, '_pyf_drop_opens', None)
        self._pyf_drop_opens = None
        if not getattr(self, '_pyf_applied', 1):
            # nothing was opened (refused at the script prompt, unreadable): the
            # window keeps its own file; if the canvas was already emptied for the
            # replacement, the figure is unsaved and bound to no file
            if getattr(self, '_pyf_canvas_cleared', False):
                self.current_file = None
                self._mark_dirty()
            self._bind_label_maths(self.current_file)
            QApplication.restoreOverrideCursor()
            return
        if opened_by_drop:
            source = opened_by_drop
            self._new_document()
            self._bind_label_maths(source)
        if self._pyf_only_drop and not opened_by_drop:
            # a .pyf dropped onto the canvas becomes an unsaved new composition
            self.current_file = None
            self.save_state(show_popup=False)
            self._mark_dirty()
        elif source:
            # opened a single file as a replacement: Save should write back to it
            self.current_file = source
            if opened_by_drop:
                self.save_state(show_popup=False)      # undo goes back to the empty canvas, as before
            self._mark_clean()
            # after the loading returns to the event loop: report changed sources
            QTimer.singleShot(0, lambda p=source: self._warn_changed_sources(p))
        else:
            # merged / multi-file open: ambiguous target, treat as unsaved
            self.current_file = None
            if getattr(self, '_pyf_append', False):
                self.save_state(show_popup=False)      # File > Merge: one undo step
            self._mark_dirty()
        # safety net: if no progressive image loading is pending, make sure the
        # wait cursor set in _start_pyf_loader is cleared (e.g. after errors)
        if not getattr(self, '_lazy_img_queue', None) and not getattr(self, '_active_img_loaders', []):
            QApplication.restoreOverrideCursor()

    def _take_page_settings(self, objects, apply=True):
        """Remove the figure-wide settings (font, gap, background) from the *objects* of
        a .pyf and, with *apply*, give them to this figure. Returns the GUI parameters."""
        gui_params = None
        for elm in reversed(list(objects)):
            # if there is a font parameter in the xml --> we get it and remove it from the rest of the list
            if isinstance(elm, SerializableQFont):
                if apply:
                    self.serializable_font = elm
                objects.remove(elm)
            if isinstance(elm, SerializableGUIparameters):
                if apply:
                    self.main_space_spinner.blockSignals(True)
                    self.main_space_spinner.setValue(elm.space)
                    self.paint.EZFIG_panel.space = elm.space
                    self.main_space_spinner.blockSignals(False)
                    self._set_page_background(getattr(elm, 'background', None))
                gui_params = elm
                objects.remove(elm)
        return gui_params

    def _apply_pyf_objects(self, objects):
        """Apply pre-parsed .pyf objects to the canvas (runs on main thread)."""
        # merging into a figure keeps its lettering, gap, background and font
        fresh = not self.paint.EZFIG_panel.shapes_to_draw
        gui_params = self._take_page_settings(objects, apply=fresh)
        self.paint.EZFIG_panel.shapes_to_draw.extend(objects)
        if fresh:
            self._restore_lettering(gui_params)
        self.paint.EZFIG_panel.set_current_selection(None)
        self.arrange_text_rows()
        self.paint.EZFIG_panel.update_size()
        self.paint.EZFIG_panel.update()
        if not self.undo_stack:
            # The undo baseline serializes the whole figure (0.8 s for 61 panels):
            # take it once the figure is on screen instead of before.
            QTimer.singleShot(0, self._initial_undo_checkpoint)

    def _initial_undo_checkpoint(self):
        """Deferred undo baseline after opening a figure. Taking a checkpoint
        normally marks the figure as modified; this one must not (opening is
        not an edit), and it is skipped if an edit already made a checkpoint."""
        if self.undo_stack:
            return
        was_dirty = getattr(self, '_dirty', False)
        self.save_state(show_popup=False)
        if not was_dirty:
            self._mark_clean()

    def menu_routes_matching(self, query, limit=20):
        """Menu-bar routes (lists of titles) whose entry contains *query*."""
        import re
        from pyfigures.gui.show_me_where import action_title, clean
        want = clean(query)
        routes = []

        def walk(container, prefix):
            for action in container.actions():
                text = action_title(action.text())
                if action.isSeparator() or not text.strip():
                    continue
                if action.menu() is not None:
                    walk(action.menu(), prefix + [text])
                # from the start of a word: "LUT" is not in "resolution"
                elif want and re.search(r'(?<![\w])' + re.escape(want), clean(text)) and len(routes) < limit:
                    routes.append(prefix + [text])
        walk(self.menuBar, [])
        return routes

    def find_in_menus(self, query=None):
        """Help > Find in menus…: outline every menu entry containing a word,
        all at once (the same guide as the chat's show_me_where)."""
        from qtpy.QtWidgets import QInputDialog
        from pyfigures.gui.show_me_where import ClickGuide
        if query is None:
            query, ok = QInputDialog.getText(self, 'Find in menus',
                                             'Word to find in the menus (e.g. LUT, scale bar, export):')
            if not ok:
                return None
        routes = self.menu_routes_matching(query)
        if not routes:
            self.statusBar().showMessage(f'No menu entry contains "{query}".', 6000)
            return {'status': 'route_not_found', 'routes': []}
        if getattr(self, '_click_guide', None) is None:
            self._click_guide = ClickGuide(self)
        return self._click_guide.start(routes, where='menu',
                                       note=f'{len(routes)} menu entr{"y" if len(routes) == 1 else "ies"} with '
                                            f'"{query}" are outlined in orange: open the outlined menus.')

    def arrange_images_in_rows(self, per_row=None):
        """Edit > Arrange all images in rows…: every image regrouped into rows in
        reading order, `3` per row or `3-2-2-2` (one number per row), one undo
        step. Same code as the MCP tool arrange_live_images (columns/row_counts)."""
        import tempfile
        from qtpy.QtWidgets import QInputDialog, QMessageBox
        from pyfigures.assistant.existing_tools import arrange_rows, parse_row_counts
        if per_row is None:
            per_row, ok = QInputDialog.getText(
                self, "Arrange all images in rows",
                "Images per row: one number for equal rows (e.g. 3),\n"
                "or one number per row (e.g. 3-2-2-2 for 9 images in 4 rows):", text="3")
            if not ok or not str(per_row).strip():
                return None
        try:
            columns, row_counts = parse_row_counts(per_row)
            with tempfile.TemporaryDirectory(prefix="arrange_rows_") as directory:
                path = os.path.join(directory, "snapshot.pyf")
                self._save_state_to_file(path)
                # the gap inside the rows, when they all have the same one (3: a new row's;
                # the Gap box is the space between rows, kept with the figure)
                gaps = {s.space for s in self.paint.EZFIG_panel.shapes_to_draw
                        if isinstance(s, Group) and not s.isText and len(s.content) > 1 and s.space is not None}
                gap = int(gaps.pop()) if len(gaps) == 1 else 3
                result = arrange_rows(path, columns, int(self.size_spinbox.value()), gap, row_counts)
                self.save_state(show_popup=False)      # checkpoint: Undo returns here
                self.reload_state(path, append=False, skip_add_to_stack=True)
            self.paint.EZFIG_panel.update()
            self.save_state(show_popup=False)          # one undo step
            self._mark_dirty()
            return result
        except Exception as exc:
            QMessageBox.warning(self, "Arrange all images in rows", str(exc))
            return None

    def arrange_text_rows(self):
        # one implementation with the canvas repack (label_rows.py): this one
        # sized labels per range, the repack per panel, and stacked label rows
        # were fitted by neither — undo/redo and reopening gave other widths
        fit_label_rows(self.paint.EZFIG_panel.shapes_to_draw)
        self.paint.EZFIG_panel.update_size()
        self.paint.EZFIG_panel.update()

    def _arrange_text_rows_before_label_rows(self):  # previous version, kept for reference
        for iii, cur_sel in enumerate(self.paint.EZFIG_panel.shapes_to_draw):
            if cur_sel.isText:
                idx = self.paint.EZFIG_panel.shapes_to_draw.index(cur_sel)
                before = None
                after = None
                if idx != -1:
                    try:
                        before_idx = idx - 1
                        if before_idx >= 0:
                            before = self.paint.EZFIG_panel.shapes_to_draw[before_idx]
                    except Exception:
                        before = None
                    try:
                        after_idx = idx + 1
                        if after_idx >= 0:
                            after = self.paint.EZFIG_panel.shapes_to_draw[after_idx]
                    except Exception:
                        after = None

                # The direction (isText 'below': the row it labels comes after it)
                # comes first; the other neighbour only when that one is not an
                # image row (the user moved label rows, making it stale). Always
                # taking the row before resized a label row that belongs to the
                # row after it on every reload and undo (254 -> 512 px).
                group_to_fit_to = None
                preferred = (after, before) if cur_sel.isText == 'below' else (before, after)
                for candidate in preferred:
                    if candidate is not None and not getattr(candidate, 'isText', False):
                        group_to_fit_to = candidate
                        break

                if isinstance(cur_sel, Image2D):
                    cur_sel=[cur_sel]

                if group_to_fit_to:
                    try:
                        indices_of_all_shapes = [elm.annotations[0].range for elm in cur_sel]
                        # print(indices_of_all_shapes, group_to_fit_to)

                        if any(r is None for r in indices_of_all_shapes):
                            indices_of_all_shapes = [[i, i] for i in range(len(indices_of_all_shapes))]
                            for elm, rng in zip(cur_sel, indices_of_all_shapes):
                                elm.annotations[0].range = rng

                        overlap_detected = areIndicesOverlapping(indices_of_all_shapes)

                        if overlap_detected:
                            logger.info('Overlapping annotation ranges detected — resetting to default sequential ranges.')
                            indices_of_all_shapes = [[i, i] for i in range(len(indices_of_all_shapes))]
                            for elm, rng in zip(cur_sel, indices_of_all_shapes):
                                elm.annotations[0].range = rng

                        # I should get rect corresponding to this
                        if isinstance(group_to_fit_to, Group):
                            # Use only non-text content (side labels are isText and must be ignored)
                            # Ranges are stored as non-text-relative indices, so index into filtered list
                            non_text_content = [e for e in group_to_fit_to.content if not getattr(e, 'isText', False)]
                            def _bounds_at_non_text(begin, end, _ntc=non_text_content):
                                n = len(_ntc)
                                if n == 0:
                                    return None
                                begin = max(0, min(begin, n - 1))
                                end = max(0, min(end, n - 1))
                                if begin > end:
                                    begin, end = end, begin
                                rects = [_ntc[i].getRect(all=True) for i in range(begin, end + 1)]
                                left = min(r.x() for r in rects)
                                top = min(r.y() for r in rects)
                                right = max(r.x() + r.width() for r in rects)
                                bottom = max(r.y() + r.height() for r in rects)
                                return QRectF(left, top, right - left, bottom - top)
                            bounding_rects_corresponding_to_indices = [_bounds_at_non_text(rng[0], rng[1]) for rng in indices_of_all_shapes]
                        else:
                            # for single images
                            bounding_rects_corresponding_to_indices = [group_to_fit_to.getRect(all=True)]

                        for iii, elm_dest in enumerate(cur_sel):
                            try:
                                # elm_dest = cur_sel[iii]
                                elm_dest.setWidth(bounding_rects_corresponding_to_indices[iii].width())
                                # elm_dest.setHeight(elm_src.height(scale=True))
                                elm_dest.set_to_scale(1)
                            except Exception:
                                # traceback.print_exc()
                                # print('not same size error, in theory I should remove all the extra texts of not plot them maybe -−> think of that --> cna I set width and height to None ???')
                                logger.debug('ignored', exc_info=True)  # no big deal the guys can delete them if they don't need them anymore

                        if isinstance(cur_sel, Group):
                            try:
                                cur_sel.space=group_to_fit_to.space
                            except Exception:
                                cur_sel.space= 3

                            cur_sel.pack()
                            cur_sel.update_bounds()  # pack() repositions content but doesn't update the group's own QRectF


                        # finally I need to set it to parent width
                        # set_to_width(cur_sel, group_to_fit_to.width(scale=True))
                        if False:
                            for iii, elm in enumerate(cur_sel):
                                try:
                                    # elm.setHeight(max_h)
                                    print('final size', elm.getRect(), elm.getRect(all=True))
                                    elm_dest = group_to_fit_to[iii]
                                    print('final size src', elm_dest.getRect(), elm_dest.getRect(all=True))
                                except Exception:
                                    logger.debug('ignored', exc_info=True)  # no big deal if fails --> it is just because things are out of bounds
                    except Exception:
                        traceback.print_exc()
                        print('error in sizing the label text row')
                #     continue
                # else:
                #     print('use default packing because parent not found')
        self.paint.EZFIG_panel.update_size()
        self.paint.EZFIG_panel.update()
        # do I need to save state I am not sure there and anyway this can be done anytime...

    # def arrange_text_rows_old(self):
    #     for iii,cur_sel in enumerate(self.paint.EZFIG_panel.shapes_to_draw):
    #         # this should be done after any other formatting of the figure
    #         if cur_sel.isText:
    #             idx = self.paint.EZFIG_panel.shapes_to_draw.index(cur_sel)
    #             # print('I am called with', cur_sel.isText, iii, idx)
    #             before = None
    #             after = None
    #             if idx != -1:
    #                 try:
    #                     before_idx = idx - 1
    #                     if before_idx >= 0:
    #                         before = self.paint.EZFIG_panel.shapes_to_draw[before_idx]
    #                 except:
    #                     before = None
    #                 try:
    #                     after_idx = idx + 1
    #                     if after_idx >= 0:
    #                         after = self.paint.EZFIG_panel.shapes_to_draw[after_idx]
    #                 except:
    #                     after = None
    #                 # print('before and after', before, after)
    #
    #             group_to_fit_to = before
    #             # group_to_fit_to = self.paint.EZFIG_panel.shapes_to_draw[2]
    #             if cur_sel.isText == 'below':
    #                 # TODO --> apply the parameters of the below things
    #                 group_to_fit_to = after
    #
    #             if group_to_fit_to:
    #                 try:
    #                     indices_of_all_shapes = [[0, 0], [1, 1],
    #                                              [2, 2]]  # now I really need to take this into account --> TODO
    #
    #                     overlap_detected = areIndicesOverlapping(indices_of_all_shapes)
    #
    #                     for iii, elm_src in enumerate(group_to_fit_to):
    #                         try:
    #                             elm_dest = cur_sel[iii]
    #                             elm_dest.setWidth(elm_src.width(all=True))
    #                             # elm_dest.setHeight(elm_src.height(scale=True))
    #                             elm_dest.set_to_scale(1)
    #                         except:
    #                             # traceback.print_exc()
    #                             # print('not same size error, in theory I should remove all the extra texts of not plot them maybe -−> think of that --> cna I set width and height to None ???')
    #                             pass # no big deal the guys can delete them if they don't need them anymore
    #                         # then do the same
    #                     cur_sel.pack()
    #
    #                     # finally I need to set it to parent width
    #                     # set_to_width(cur_sel, group_to_fit_to.width(scale=True))
    #                     if False:
    #                         for iii, elm in enumerate(cur_sel):
    #                             try:
    #                                 # elm.setHeight(max_h)
    #                                 print('final size', elm.getRect(), elm.getRect(all=True))
    #                                 elm_dest = group_to_fit_to[iii]
    #                                 print('final size src', elm_dest.getRect(), elm_dest.getRect(all=True))
    #                             except:
    #                                 pass  # no big deal if fails --> it is just because things are out of bounds
    #                 except:
    #                     traceback.print_exc()
    #                     print('error in sizing the label text row')
    #             #     continue
    #             # else:
    #             #     print('use default packing because parent not found')
    #     self.paint.EZFIG_panel.update_size()
    #     self.paint.EZFIG_panel.update()
    #     # do I need to save state I am not sure there and anyway this can be done anytime...

    def on_size_spinbox_value_changed_delayed(self):
        # print('spin box size changed called',self.sender())

        """
        This slot is called when the timer times out, delaying the execution of the code.
        """
        self.value_changed_timer.stop()
        value, selected = getattr(self, '_width_edit', None) or (
            self.size_spinbox.value(), self.paint.EZFIG_panel.selected_shape)
        self._width_edit = None

        # print(f"Size spinbox value changed: {value}")

        # if there is a selection --> then set its size to the desired value!!

        if selected is None:
            # apply to all
            sel = self.paint.EZFIG_panel.shapes_to_draw
        else:
            if not isinstance(selected, list):
                sel = [selected]
            else:
                sel = selected
        if sel:
            # may need to be done several times if nested text label rows
            for iii, cur_sel in enumerate(sel):
                self.update_size_of_object(cur_sel, value)

                # print('final SQJDKHQSKDJH', cur_sel.getRect(), cur_sel.getRect(all=True), cur_sel.scale, cur_sel.getAR())

            # print('update called ACTION REQUIRED TO MATCH TEXT TO BELOW OR ABOVE CONTENT −−> TODO --> NEED A SMART MOVE')

            self.arrange_text_rows()
            self.paint.EZFIG_panel.update()
            self.save_state(show_popup=True)
            # I need save the current state so that it can be undone (ideally I should check that smthg was really changed that would be better or somehow check that the saved files ae not the same )

    def combine_in_new_group(self, orientation='X'):
        panel = self.paint.EZFIG_panel
        sel = panel.selected_shape
        if isinstance(sel, list) and len(sel) > 1:
            if any(elm not in panel.shapes_to_draw for elm in sel):
                # a panel inside a row/column: the right-click "To row / To
                # column" handles that (this used to raise ValueError in the slot)
                self.statusBar().showMessage(
                    'Combine works on whole top-level panels/rows; for panels inside a group '
                    'use right-click → To row / To column.', 8000)
                return
            new_group = Group(*sel, orientation=orientation)
            index = min(panel.shapes_to_draw.index(elm) for elm in sel)
            for elm in sel:
                panel.shapes_to_draw.remove(elm)
            # set_to_size(new_group, 512)
            panel.selected_shape = None  # reset selection
            self.selectionUpdated()
            panel.shapes_to_draw.insert(index, new_group)   # where the first one was, not at the end
            panel.update_size()
            panel.update()
            panel.undo_redo_save_required.emit()            # an edit: undoable, marks the figure modified

    def combine_in_new_row(self):
        self.combine_in_new_group(orientation='X')

    def combine_in_new_col(self):
        self.combine_in_new_group(orientation='Y')

    def add_image(self):
        # TODO --> there is a bug with AVG_Rat_Hippocampal_Neuron.png -> why is that
        if self.list:
            main = PanelOrRow()
            custom_dialog = CustomDialog(title="Row Or Column",
                                         message=None,
                                         # main_widget=main, options=['Ok', 'Cancel'], parent=self)
                                         main_widget=main, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
            if custom_dialog.exec_() == QDialog.Accepted:
                # print('add image --> TODO --> implement that --> ACTION REQUIRED')
                # if False:
                #     selected_files =  self.list.get_selection(mode='multi')
                # print('selection',selected_files)
                # remove sel -−> TODO
                # if selected_files is not None and selected_files:

                orientation, size, space = main.get_parameters()

                # self.list.removeSel()
                # I need ope the images or parse strings if they are there
                # group = Group(*selected_files,orientation='Y' if self.sender() == self.add_to_col else 'X')
                # group = Group(*self.list,orientation='Y' if self.sender() == self.add_to_col else 'X')
                # group = Group(*self.list, orientation=random.choice(['Y', 'X']))
                group = Group(*self.list, orientation=orientation, space=space, size=size)
                set_to_width(group, size)
                # print(group.getRect(scale=True))
                self.paint.EZFIG_panel.shapes_to_draw.append(group)
                self.paint.EZFIG_panel.update()  # this is required to show the update

    def row_or_col_context_menu(self, menu=None):
        if menu is None:
            self.paint.EZFIG_panel.contextMenu = QMenu(self)
        else:
            self.paint.EZFIG_panel.contextMenu = menu
        ignore = self.paint.EZFIG_panel.contextMenu.addAction("Ignore")

        duplicate = self.paint.EZFIG_panel.contextMenu.addAction("Duplicate Selection")
        duplicate.triggered.connect(self.paint.EZFIG_panel.duplicate)

        combine_as_row = self.paint.EZFIG_panel.contextMenu.addAction("Combine Horizontally (Row)")
        combine_as_row.triggered.connect(self.combine_in_new_row)
        combine_as_col = self.paint.EZFIG_panel.contextMenu.addAction("Combine Vertically (Col)")
        combine_as_col.triggered.connect(self.combine_in_new_col)

    def row_or_col_assembly_widget(self):
        self.row_or_col_assembly = QWidget()
        vbox = QVBoxLayout()
        vbox.setAlignment(Qt.AlignTop)

        # maybe also add it to the right click --> TODO
        self.add_to_row = QPushButton('row')
        self.add_to_row.setIcon(get_icon('ri.layout-row-line'))
        self.add_to_row.setToolTip("add selection as a row")
        # self.add_to_row.clicked.connect(self.add_image)
        self.add_to_row.clicked.connect(self.combine_in_new_row)

        self.add_to_col = QPushButton('column')
        self.add_to_col.setToolTip("add selection as a column")
        self.add_to_col.setIcon(get_icon('ri.layout-column-line'))
        # self.add_to_col.clicked.connect(self.add_image)
        self.add_to_col.clicked.connect(self.combine_in_new_col)

        vbox.addWidget(self.add_to_row)
        vbox.addWidget(self.add_to_col)

        self.row_or_col_assembly.setLayout(vbox)

    def _save_state_to_file(self, file, popup=None):
        ensure = getattr(self.paint.EZFIG_panel, 'ensure_layout', None)
        if ensure is not None:
            if _has_empty_group(self.paint.EZFIG_panel.shapes_to_draw):
                # left by a drag before any repaint: reopening drops it (and
                # its gap), so the canvas must too before saving (seed 119)
                self.paint.EZFIG_panel._layout_dirty = True
            ensure()             # save what the canvas shows, not the geometry before its repack
        neo_list = list(self.paint.EZFIG_panel.shapes_to_draw)
        neo_list.append(self.serializable_font)
        gui_params = SerializableGUIparameters(
            space=self.main_space_spinner.value(),
            background=self.paint.EZFIG_panel.page_background,
            first_letter=self.letter_line_edit.text() or None,
            auto_lettering=self.auto_lettering_checkbox.isChecked())  # add GUI parameters
        canvas = self.paint.EZFIG_panel
        if _row_letters.normalise_layout(getattr(canvas, 'letter_layout', None)) == 'row':
            # (only then: figures lettered per panel are saved as before)
            gui_params.letter_layout = 'row'
            gui_params.row_letter_align = _row_letters.normalise_align(
                getattr(canvas, 'row_letter_align', None))
        neo_list.append(gui_params)
        xml_string = object_to_xml(neo_list, is_list=True)
        # atomic: an interrupted save leaves the previous .pyf intact
        from pyfigures.atomic_io import write_atomic
        write_atomic(file, xml_string, make_dirs=True)
        # its scripts already run in this window: reloading this state (undo, a
        # recovery copy, the chat's transactions) must not ask about them again
        from pyfigures import script_trust
        script_trust.accept_xml(xml_string)
        # the LaTeX-typeset maths of its labels go with it (equations/labels)
        try:
            from batoolset.latex_tools import save_used
            save_used(file)
        except Exception:
            logger.error('could not save the typeset label maths:\n' + traceback.format_exc())
        if popup:
            self.show_popup(popup)

    def new_fig(self):
        if not self._maybe_save_before_discard('creating a new figure'):
            return
        self._cancel_lazy_loading()  # stop any progressive image loading still in flight
        self.activate_or_reset_undo_redo()
        self.paint.EZFIG_panel.shapes_to_draw = []
        self.paint.EZFIG_panel.set_current_selection(None)
        self._set_page_background(None)
        self._bind_label_maths(None)
        self.paint.EZFIG_panel.update_size()
        self.paint.EZFIG_panel.update()
        self.paint.EZFIG_panel.undo_redo_save_required.emit()
        self.paint.EZFIG_panel.force_update_store.emit()
        self.current_file = None
        self._discard_sidecar_stash()  # a new figure starts without caption/stats
        self._mark_clean()  # brand-new empty figure — nothing to save yet

    def tidy_all_text(self):
        """Apply the conservative typography fixes to every text label in the
        figure (captions, side labels, letters). Tags/formatting are preserved."""
        from batoolset.strings.typography import tidy_html
        panel = self.paint.EZFIG_panel
        _, all_images = panel.get_full_list_ofimages2D_for_consolidation(
            exclude_images_without_filename=False, include_insets=True)
        # collect every TAText2D once (image annotations cover captions, side
        # labels and auto-letters — all text lives on an image in this model)
        seen, texts = set(), []
        for im in all_images:
            for a in (getattr(im, 'annotations', None) or []):
                if isinstance(a, TAText2D) and id(a) not in seen:
                    seen.add(id(a))
                    texts.append(a)
        changed = 0
        for t in texts:
            try:
                html = t.getHtmlText()
                new = tidy_html(html)
                if new != html:
                    t.setText(new)
                    changed += 1
            except Exception:
                logger.error('tidy_text failed on a label:\n' + traceback.format_exc())
        if changed:
            panel.update_size()
            panel.update()
            panel.undo_redo_save_required.emit()
            self.statusBar().showMessage(f'Tidied typography in {changed} text label(s).')
        else:
            self.statusBar().showMessage('Typography already tidy — no changes needed.')

    def add_colour_bar(self):
        """Ask for LUT / range / label, then insert a matching intensity
        calibration bar (colour bar) as a scripted panel. With one panel
        selected, the dialog starts on that panel's LUT and the bar is placed
        right after it (MCP: add_lut_calibration_bar with the panel)."""
        from pyfigures.colorbar_script import panel_lut
        from batoolset.drawings.shapes.group import get_parent_of_obj
        panel = self.paint.EZFIG_panel
        sel = panel.selected_shape
        if isinstance(sel, list):
            sel = sel[0] if len(sel) == 1 else None
        sel = sel if isinstance(sel, Image2D) else None
        dlg = _ColourBarDialog(self)
        if sel is not None:
            lut = panel_lut(getattr(sel, 'LUTs', None), getattr(sel, 'custom_loading_script', None))
            if lut:
                dlg.lut_combo.setCurrentText(lut)
        cd = CustomDialog(
            title="Add colour bar",
            message="Configure the intensity calibration bar, then press Ok.",
            main_widget=dlg, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        try:
            params = dlg.values()
            from pyfigures.colorbar_script import build_calibration_bar_script
            script = build_calibration_bar_script(**params)
        except ValueError as e:
            QMessageBox.warning(self, 'Invalid colour bar', str(e))
            return

        try:
            img2d = Image2D(custom_loading_script=script)
        except Exception:
            logger.error('Could not build colour bar:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Colour bar failed',
                                'Could not build the colour bar (see log).')
            return

        top = panel.get_top_parent_of_shape(sel) if sel is not None else None
        row = get_parent_of_obj(sel, top) if top is not None else None
        if isinstance(row, Group):
            # right after the selected panel (on its right in a row)
            row.content.insert(row.content.index(sel) + 1, img2d)
            top.update()
            panel.force_update_size_of_parent.emit(top)
            where = "placed after the selected panel"
        else:
            # Insert like a single dropped panel (mirrors _finish_add_single_images).
            panel.shapes_to_draw.append(img2d)
            panel.force_update_size_of_parent.emit(img2d)
            where = "drag it into place"
        panel.update()
        panel.update_size()
        panel.set_current_selection(img2d)
        panel.update_letters_required.emit()
        panel.update_text_rows.emit()
        panel.focus_required.emit()
        panel.undo_redo_save_required.emit()
        self.statusBar().showMessage(
            f"Added a {params['lut']} colour bar — {where}.")

    def add_channel_merge_action(self):
        """Pick N single-channel images + a colour each, then add a merged
        composite panel (MCP: add_channel_merge — a scripted, re-rendering panel)."""
        files = openFileNamesDialog(
            parent_window=self,
            extensions=self._IMAGE_FILTER)
        if not files:
            return
        if len(files) < 2:
            QMessageBox.information(self, 'Need at least two channels',
                                   'Pick two or more single-channel images to merge.')
            return

        # colour-blind-safe defaults matching the MCP (1→gray, 2→green+magenta, 3→RGB)
        _defaults = {2: ['green', 'magenta'], 3: ['red', 'green', 'blue'],
                     4: ['red', 'green', 'blue', 'gray']}
        default_colors = _defaults.get(len(files),
                                       ['gray', 'green', 'magenta', 'red', 'blue',
                                        'cyan', 'yellow'][:len(files)])
        palette = ['gray', 'green', 'magenta', 'red', 'blue', 'cyan', 'yellow', 'white']

        frame = QFrame(self)
        grid = QGridLayout(frame)
        grid.addWidget(QLabel('<b>Channel</b>', frame), 0, 0)
        grid.addWidget(QLabel('<b>Colour</b>', frame), 0, 1)
        color_combos = []
        for i, f in enumerate(files):
            grid.addWidget(QLabel(os.path.basename(f), frame), i + 1, 0)
            cb = QComboBox(frame)
            cb.addItems(palette)
            cb.setCurrentText(default_colors[i] if i < len(default_colors) else palette[i % len(palette)])
            grid.addWidget(cb, i + 1, 1)
            color_combos.append(cb)
        row = len(files) + 1
        grid.addWidget(QLabel('Blend mode:', frame), row, 0)
        mode_combo = QComboBox(frame)
        mode_combo.addItems(['sum', 'max'])
        grid.addWidget(mode_combo, row, 1)
        grid.addWidget(QLabel('Intensity scaling:', frame), row + 1, 0)
        norm_combo = QComboBox(frame)
        norm_combo.addItem('Stretch each channel (min-max)', 'per_channel')
        norm_combo.addItem('Keep raw intensities', 'none')
        norm_combo.setToolTip('Stretching is a brightness/contrast adjustment and is '
                              'listed in the adjustment ledger. Keep raw intensities '
                              'to compare brightness between merges.')
        grid.addWidget(norm_combo, row + 1, 1)
        grid.addWidget(QLabel('Panel label:', frame), row + 2, 0)
        label_edit = QLineEdit('Merge', frame)
        grid.addWidget(label_edit, row + 2, 1)

        cd = CustomDialog(title="Add multi-channel merge",
                          message="Assign a colour to each channel, then press Ok.",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return

        from pyfigures.mcp_server import add_channel_merge
        self._run_mcp_mutation(
            add_channel_merge,
            f"Added a {len(files)}-channel merge — drag it into place.",
            group_path=[],
            channel_files=list(files),
            colors=[cb.currentText() for cb in color_combos],
            mode=mode_combo.currentText(),
            label=label_edit.text().strip() or None,
            normalization=norm_combo.currentData(),
        )

    def _locate_panel(self, target):
        """(group_path, image_index) of *target* in the figure as the MCP tools
        address it: groups counted among sibling Groups, images among sibling
        Image2D panels. None if not found (e.g. an inset)."""
        def search(items, path, top_level):
            imgs = [s for s in items if isinstance(s, Image2D)]
            if target in imgs:
                return path, imgs.index(target)
            groups = [s for s in items if isinstance(s, Group)]
            for gi, grp in enumerate(groups):
                found = search(list(grp.content), path + [gi], False)
                if found:
                    return found
            return None
        return search(list(self.paint.EZFIG_panel.shapes_to_draw), [], True)

    def _ask_placeholder_grid(self):
        """(rows, columns, aspect ratio text) from a small dialog, or None."""
        frame = QFrame(self)
        grid = QGridLayout(frame)
        rows, columns = QSpinBox(frame), QSpinBox(frame)
        for r, (text, spin) in enumerate((('Rows:', rows), ('Panels per row:', columns))):
            spin.setRange(1, 20)
            spin.setValue(2)
            grid.addWidget(QLabel(text, frame), r, 0)
            grid.addWidget(spin, r, 1)
        grid.addWidget(QLabel('Panel shape (width:height):', frame), 2, 0)
        aspect = QComboBox(frame)
        aspect.setEditable(True)
        aspect.addItems(['1:1', '4:3', '3:2', '16:9', '3:4'])
        grid.addWidget(aspect, 2, 1)
        cd = CustomDialog(title="Empty panel grid",
                          message="Grey placeholders: drag an image onto one to fill it.",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return None
        return rows.value(), columns.value(), aspect.currentText()

    def add_placeholder_grid_action(self):
        """Insert → Empty panel grid… (MCP: add_placeholder_grid; recipe key
        placeholder_grid): rows of empty template slots, filled later by dropping
        images onto them."""
        answer = self._ask_placeholder_grid()
        if not answer:
            return
        rows, columns, aspect = answer
        from pyfigures.mcp_server import add_placeholder_grid
        self._run_mcp_mutation(add_placeholder_grid, f"Added {rows} × {columns} empty panels.",
                               rows=rows, columns=columns, aspect_ratio=aspect)

    def add_zoom_callout_action(self):
        """Box a region of the selected image, magnify it in a corner inset and
        join them with leader lines (MCP: add_zoom_callout — exact geometry in the
        image's own pixel space, so the leaders land on the box corners)."""
        sel = self.paint.EZFIG_panel.selected_shape
        if isinstance(sel, list) and len(sel) == 1:
            sel = sel[0]
        if not isinstance(sel, Image2D) or sel.isText or sel.filename in (None, '@template@'):
            QMessageBox.information(self, 'Select an image',
                                    'Click one image panel first, then add the zoom callout.')
            return
        loc = self._locate_panel(sel)
        if loc is None:
            QMessageBox.information(self, 'Not supported',
                                    'Zoom callouts go on figure panels (not on insets).')
            return
        group_path, image_index = loc
        pw, ph = [int(round(v)) for v in sel.get_raw_size()]

        frame = QFrame(self)
        grid = QGridLayout(frame)
        spins = {}
        defaults = {'x': pw // 3, 'y': ph // 3, 'width': max(1, pw // 5),
                    'height': max(1, ph // 5)}
        for r, key in enumerate(('x', 'y', 'width', 'height')):
            grid.addWidget(QLabel(f'Region {key} (px):', frame), r, 0)
            sb = QSpinBox(frame)
            sb.setRange(0 if key in ('x', 'y') else 1, pw if key in ('x', 'width') else ph)
            sb.setValue(defaults[key])
            grid.addWidget(sb, r, 1)
            spins[key] = sb
        grid.addWidget(QLabel(f'Image is {pw} x {ph} px.', frame), 4, 0, 1, 2)
        grid.addWidget(QLabel('Inset corner:', frame), 5, 0)
        corner = QComboBox(frame)
        corner.addItems(['top right', 'top left', 'bottom right', 'bottom left'])
        grid.addWidget(corner, 5, 1)
        grid.addWidget(QLabel('Inset width (% of panel):', frame), 6, 0)
        frac = QSpinBox(frame)
        frac.setRange(10, 90)
        frac.setValue(40)
        grid.addWidget(frac, 6, 1)
        grid.addWidget(QLabel('Colour:', frame), 7, 0)
        colour = QComboBox(frame)
        colour.addItems(['yellow', 'white', 'cyan', 'magenta', 'red', 'green', 'black'])
        grid.addWidget(colour, 7, 1)
        grid.addWidget(QLabel('Leader lines:', frame), 8, 0)
        conn = QComboBox(frame)
        conn.addItems(['2', '1', '0'])
        conn.setToolTip("Lines joining the box to the inset; 0 when they would hide data")
        grid.addWidget(conn, 8, 1)
        # draw the region on the image instead of guessing four numbers
        from pyfigures.gui.region_picker import RegionPicker
        try:
            if getattr(sel, 'qimage', None) is None:
                sel.update_qimage()
            qimage = sel.qimage
        except Exception:
            qimage = None
        picker = RegionPicker(qimage, (pw, ph), frame)
        picker.set_region(*(spins[k].value() for k in ('x', 'y', 'width', 'height')))
        grid.addWidget(QLabel('Or drag on the image:', frame), 0, 2)
        grid.addWidget(picker, 1, 2, 8, 1)

        def _from_picker(x, y, w, h):
            for key, v in zip(('x', 'y', 'width', 'height'), (x, y, w, h)):
                spins[key].blockSignals(True)
                spins[key].setValue(v)
                spins[key].blockSignals(False)
        picker.regionChanged.connect(_from_picker)
        for sb in spins.values():
            sb.valueChanged.connect(lambda _v: picker.set_region(
                *(spins[k].value() for k in ('x', 'y', 'width', 'height'))))
        self._zoom_region_picker = picker      # (tests)

        cd = CustomDialog(title="Add zoom callout",
                          message="Region of interest in image pixels (x, y = top-left corner).",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        x, y = spins['x'].value(), spins['y'].value()
        w = min(spins['width'].value(), pw - x)
        h = min(spins['height'].value(), ph - y)
        if w < 1 or h < 1:
            QMessageBox.warning(self, 'Invalid region', 'The region lies outside the image.')
            return
        from pyfigures.mcp_server import add_zoom_callout
        self._run_mcp_mutation(
            add_zoom_callout, "Zoom callout added.",
            group_path=group_path, image_index=image_index,
            source_x=x, source_y=y, source_w=w, source_h=h,
            parent_width=pw, parent_height=ph,
            inset_corner=corner.currentText(), inset_fraction=frac.value() / 100.0,
            box_color=colour.currentText(), line_color=colour.currentText(),
            connectors=int(conn.currentText()))

    def remove_rois_action(self, _checked=False, answers=None):
        """Remove all the ROIs of the selected panel, or of every panel (MCP: remove_rois;
        the panel editor has a Remove all ROIs button). *answers* (tests): the dialog's
        values instead of showing it."""
        sel = self.paint.EZFIG_panel.selected_shape
        if isinstance(sel, list) and len(sel) == 1:
            sel = sel[0]
        loc = self._locate_panel(sel) if isinstance(sel, Image2D) and not sel.isText else None
        frame = QFrame(self)
        grid = QGridLayout(frame)
        scope = QComboBox(frame)
        if loc is not None:
            scope.addItem('the selected panel', 'one')
        scope.addItem('every panel', 'all')
        grid.addWidget(QLabel('Remove the ROIs of:', frame), 0, 0)
        grid.addWidget(scope, 0, 1)
        boxes = {}
        for row, (key, text, on) in enumerate((('rect', 'rectangles and squares', True),
                                              ('ellipse', 'ellipses, circles and points', True),
                                              ('polygon', 'polygons and freehand shapes', True),
                                              ('line', 'lines, arrows and brackets', False)), start=1):
            boxes[key] = QCheckBox(text, frame)
            boxes[key].setChecked(on)
            grid.addWidget(boxes[key], row, 0, 1, 2)
        keep = QCheckBox('Keep the ROI each inset shows', frame)
        keep.setChecked(True)
        grid.addWidget(keep, 5, 0, 1, 2)
        values = answers
        if values is None:
            cd = CustomDialog(title="Remove ROIs", message="Texts, letters, scale bars and insets are not removed.",
                              main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
            if cd.exec_() != QDialog.Accepted:
                return
            values = dict(shapes=[k for k, b in boxes.items() if b.isChecked()], all_panels=scope.currentData() == 'all',
                          keep_inset_rois=keep.isChecked())
        if not values.get('shapes'):
            QMessageBox.information(self, 'Remove ROIs', 'Tick at least one kind of ROI.')
            return
        if not values.get('all_panels'):
            if loc is None:
                QMessageBox.information(self, 'Select an image', 'Click one image panel first, or choose every panel.')
                return
            values = dict(values, group_path=loc[0], image_index=loc[1])
        from pyfigures.mcp_server import remove_rois
        said = {}

        def run(path, **kwargs):
            said['text'] = remove_rois(path, **kwargs)
            return said['text']
        self._run_mcp_mutation(run, 'Removing ROIs…', **values)
        if said.get('text') and not said['text'].startswith('ERROR'):
            self.statusBar().showMessage(said['text'])
        self._last_roi_removal = said.get('text')      # (tests)

    def detect_objects_action(self, _checked=False, answers=None):
        """ROIs around every object (cells, nuclei, embryos) of the selected image,
        found by thresholding (MCP: detect_objects; recipe: detect_objects). A simple
        tool for clear objects on a plain background; fix the odd ROI in the editor.
        *answers* (tests): the dialog's values instead of showing it."""
        picked = self._selected_image_panel('detect its objects')
        if picked is None:
            return
        _panel, group_path, image_index = picked
        frame = QFrame(self)
        grid = QGridLayout(frame)
        shape = QComboBox(frame)
        shape.addItems(['outlines (polygons)', 'rectangles', 'ellipses'])   # outlines first (2026-11-23)
        polarity = QComboBox(frame)
        polarity.addItems(['automatic', 'dark objects on a light background', 'bright objects on a dark background'])
        min_area = QSpinBox(frame)
        min_area.setRange(0, 10_000_000)
        min_area.setSpecialValueText('automatic')
        min_area.setSuffix(' px²')
        min_area.setToolTip('Smaller pieces are ignored (debris); automatic = 0.02 % of the image')
        channel = QComboBox(frame)
        channel.addItem('all channels', 'all')
        from pyfigures.panel_source_preview import panel_channels
        try:
            own = panel_channels(_panel)
        except Exception:
            own = []
        for i, colour in enumerate(own):      # the image's real channels, with their colours
            channel.addItem(f'channel {i + 1}' + (f' ({colour.lower()})' if colour else ''), str(i + 1))
        if not own:                           # a picture as shown: its red, green or blue
            for colour in ('red', 'green', 'blue'):
                channel.addItem(colour, colour)
        channel.setToolTip('The channel the objects are in: e.g. the blue (DAPI) channel for nuclei '
                           'inside green or red cells')
        split = QCheckBox('Split touching objects', frame)
        split.setChecked(True)
        colour = QComboBox(frame)
        colour.addItems(['yellow', 'white', 'cyan', 'magenta', 'red', 'green', 'black'])
        for row, (text, widget) in enumerate((('ROI shape:', shape), ('Objects are:', polarity),
                                              ('Objects are in:', channel),
                                              ('Smallest object:', min_area), ('Colour:', colour))):
            grid.addWidget(QLabel(text, frame), row, 0)
            grid.addWidget(widget, row, 1)
        grid.addWidget(split, 5, 0, 1, 2)
        grid.addWidget(QLabel('Finds clear objects on a plain background (automatic threshold). '
                              'Only the visible (cropped) part is searched; check the ROIs and '
                              'remove or move the odd ones in the panel editor.', frame), 6, 0, 1, 2)
        grid.itemAtPosition(6, 0).widget().setWordWrap(True)
        values = answers
        if values is None:
            cd = CustomDialog(title="Detect objects", message="An ROI around each object of the selected image.",
                              main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
            if cd.exec_() != QDialog.Accepted:
                return
            values = dict(shape=('polygon', 'rect', 'ellipse')[shape.currentIndex()],
                          polarity=('auto', 'dark', 'bright')[polarity.currentIndex()],
                          min_area=min_area.value() or None, split_touching=split.isChecked(),
                          channel=channel.currentData(),
                          color=colour.currentText())
        import json
        from pyfigures.mcp_server import detect_objects
        found = {}

        def run(path, **kwargs):
            raw = detect_objects(path, **kwargs)
            if raw.startswith('ERROR'):
                return raw
            found.update(json.loads(raw))
            return 'done'
        self._run_mcp_mutation(run, 'Detecting objects…', group_path=group_path, image_index=image_index, **values)
        if not found:
            return
        message = found['summary'] + (' ' + found['note'] if found.get('note') else '')
        self.statusBar().showMessage(message)
        if not found.get('added'):
            QMessageBox.information(self, 'Detect objects', message)
        self._last_detection = found        # (tests)

    # ------------------------------------------------------------------
    # Arrows and stack views (MCP: add_arrow, add_stack_montage,
    # add_channel_split, add_kymograph, add_orthogonal_views)
    # ------------------------------------------------------------------
    def _selected_image_panel(self, what):
        """(panel, group_path, image_index) of the single selected file-backed
        image panel, or None after telling the user what to select."""
        sel = self.paint.EZFIG_panel.selected_shape
        if isinstance(sel, list) and len(sel) == 1:
            sel = sel[0]
        if not isinstance(sel, Image2D) or sel.isText or not isinstance(sel.filename, str) \
                or sel.filename in ('', '@template@') or not os.path.isfile(sel.filename):
            QMessageBox.information(self, 'Select an image',
                                    f'Click one image panel first, then {what}.')
            return None
        loc = self._locate_panel(sel)
        if loc is None:
            QMessageBox.information(self, 'Not supported',
                                    'This works on figure panels (not on insets).')
            return None
        return sel, loc[0], loc[1]

    def _stack_info_or_warn(self, panel):
        from pyfigures.stack_info import stack_info, StackInfoError
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                return stack_info(panel.filename, getattr(panel, 'serie_to_open', None))
            finally:
                QApplication.restoreOverrideCursor()
        except StackInfoError as e:
            QMessageBox.warning(self, 'Cannot read the stack', str(e))
            return None

    @staticmethod
    def _spin(parent, lo, hi, value, double=False, decimals=3):
        sb = QDoubleSpinBox(parent) if double else QSpinBox(parent)
        if double:
            sb.setDecimals(decimals)
        sb.setRange(lo, hi)
        sb.setValue(value)
        return sb

    def add_arrow_action(self):
        """Arrow whose point lands exactly on a feature of the selected image."""
        found = self._selected_image_panel('add the arrow')
        if not found:
            return
        sel, group_path, image_index = found
        pw, ph = [int(round(v)) for v in sel.get_raw_size()]
        frame = QFrame(self)
        grid = QGridLayout(frame)
        tip_x = self._spin(frame, 0, pw, pw // 2)
        tip_y = self._spin(frame, 0, ph, ph // 2)
        grid.addWidget(QLabel('Tip x (px):', frame), 0, 0)
        grid.addWidget(tip_x, 0, 1)
        grid.addWidget(QLabel('Tip y (px):', frame), 1, 0)
        grid.addWidget(tip_y, 1, 1)
        grid.addWidget(QLabel(f'Image is {pw} x {ph} px; the arrow points AT this pixel.',
                              frame), 2, 0, 1, 2)
        direction = QComboBox(frame)
        direction.addItems(['top left', 'top', 'top right', 'right', 'bottom right',
                            'bottom', 'bottom left', 'left'])
        grid.addWidget(QLabel('Comes from:', frame), 3, 0)
        grid.addWidget(direction, 3, 1)
        length = self._spin(frame, 0, max(pw, ph), 0)
        length.setSpecialValueText('auto')
        grid.addWidget(QLabel('Length (px):', frame), 4, 0)
        grid.addWidget(length, 4, 1)
        colour = QComboBox(frame)
        colour.addItems(['white', 'yellow', 'cyan', 'magenta', 'red', 'green', 'black'])
        grid.addWidget(QLabel('Colour:', frame), 5, 0)
        grid.addWidget(colour, 5, 1)
        head = QComboBox(frame)
        head.addItems(['normal', 'small', 'large'])
        grid.addWidget(QLabel('Head:', frame), 6, 0)
        grid.addWidget(head, 6, 1)
        # the head alone, larger, as in papers (MCP: add_arrow style='arrowhead')
        style = QComboBox(frame)
        style.addItem('Arrow (line + head)', 'arrow')
        style.addItem('Arrowhead only (larger head, no line)', 'arrowhead')
        style.currentIndexChanged.connect(lambda _i: length.setEnabled(style.currentData() == 'arrow'))
        grid.addWidget(QLabel('Style:', frame), 10, 0)
        grid.addWidget(style, 10, 1)
        stroke = self._spin(frame, 0.1, 10, 1.0, double=True, decimals=2)
        grid.addWidget(QLabel('Line width (pt):', frame), 7, 0)
        grid.addWidget(stroke, 7, 1)
        label = QLineEdit('', frame)
        grid.addWidget(QLabel('Label at the tail:', frame), 8, 0)
        grid.addWidget(label, 8, 1)
        # drawing it with the mouse is often simpler than typing a pixel
        by_hand = QPushButton('Draw it with the mouse instead…', frame)
        by_hand.setToolTip("Opens the image editor on its drawing tools: pick the arrow and "
                           "drag it on the image")
        grid.addWidget(by_hand, 9, 0, 1, 2)
        cd = CustomDialog(title="Add arrow", message="Point an arrow at a feature.",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        chose_hand = []
        by_hand.clicked.connect(lambda: (chose_hand.append(True), cd.reject()))
        if cd.exec_() != QDialog.Accepted:
            if chose_hand:
                self.paint.EZFIG_panel.update_image_annotations(image2d=sel, tab='Annotations')
            return
        from pyfigures.mcp_server import add_arrow
        kw = dict(group_path=group_path, image_index=image_index,
                  tip_x=tip_x.value(), tip_y=tip_y.value(),
                  from_direction=direction.currentText(), color=colour.currentText(),
                  stroke=stroke.value(), head=head.currentText(),
                  label=label.text().strip() or None, style=style.currentData())
        if length.value() > 0 and style.currentData() == 'arrow':
            kw['length'] = float(length.value())
        self._run_mcp_mutation(add_arrow, "Arrowhead added." if style.currentData() == 'arrowhead'
                               else "Arrow added.", **kw)

    def add_stack_montage_action(self):
        """Opt-in: show several frames of the selected stack as a row with
        time / depth stamps."""
        found = self._selected_image_panel('make the montage')
        if not found:
            return
        return self._stack_montage_dialog(found[0], keep_crop_from=found[0])

    def _stack_montage_dialog(self, sel, keep_crop_from=None):
        """The montage dialog for *sel* (anything with filename and
        serie_to_open: a panel, or a dropped file not on the canvas)."""
        info = self._stack_info_or_warn(sel)
        if info is None:
            return
        lead = info['order'][:info['order'].index('h')]
        axes = [(k, n) for k, n in (('t', 'Time'), ('d', 'Z')) if k in lead
                and info['sizes'][k] > 1]
        if not axes:
            QMessageBox.information(self, 'Not a stack',
                                    f"{os.path.basename(sel.filename)} has a single time "
                                    f"point and Z slice (dimensions {info['order']}).")
            return
        frame = QFrame(self)
        grid = QGridLayout(frame)
        dims = ', '.join(f"{n} {info['sizes'][k]}" for k, n in (('t', 'time points'), ('d', 'Z slices'),
                                                              ('c', 'channels')) if k in info['order'])
        about = QLabel(f"<b>{os.path.basename(sel.filename)}</b>: {info['sizes']['w']} x "
                       f"{info['sizes']['h']} px, {dims}.<br>The montage puts several of its "
                       "frames side by side as a new row (one figure panel, one letter).", frame)
        about.setWordWrap(True)
        grid.addWidget(about, 0, 0, 1, 2)

        def add_row(label, widget, tip):
            lab = QLabel(label, frame)
            for w in (lab, widget):
                w.setToolTip(tip)
            r = grid.rowCount()
            grid.addWidget(lab, r, 0)
            grid.addWidget(widget, r, 1)
            return lab
        axis = QComboBox(frame)
        for k, n in axes:
            axis.addItem(f"{n} ({info['sizes'][k]} frames)", 't' if k == 't' else 'z')
        add_row('Frames along:', axis, 'Which axis the panels step through: one panel per time '
                'point, or one per Z slice.')
        frames = QLineEdit('all', frame)
        add_row('Which frames:', frames, '"all" (default); a number N = N evenly spaced frames '
                '(first and last included); "0:20:5" = from 0 to 20 every 5; or a list "0, 4, 9" '
                '(frame numbers start at 0).')
        columns = self._spin(frame, 0, 100, 0)
        columns.setSpecialValueText('auto (up to 6 per row)')
        add_row('Panels per row:', columns, 'Wrap the montage after this many panels. Auto: one '
                'row up to 6 frames, then rows of at most 6 (e.g. 10 frames = 2 rows of 5).')
        layout_note = QLabel(frame)
        from pyfigures.gui.theme import themed
        layout_note.setStyleSheet(themed('color: $muted;'))
        grid.addWidget(layout_note, grid.rowCount(), 1)
        proj = QComboBox(frame)
        proj.addItems(['max', 'avg', 'min', 'none'])
        proj_label = add_row('Z projection of each time point:', proj,
                             'For a time montage of a Z stack: how each time point\'s Z slices '
                             'are combined into one image (none = one Z slice, chosen below).')
        n_z = info['sizes'].get('d', 1) if 'd' in info['order'] else 1
        z_range = QFrame(frame)
        z_row = QHBoxLayout(z_range)
        z_row.setContentsMargins(0, 0, 0, 0)
        z_from = self._spin(z_range, 0, max(0, n_z - 1), 0)
        z_to = self._spin(z_range, 1, max(1, n_z), max(1, n_z))
        z_row.addWidget(z_from)
        z_row.addWidget(QLabel('to', z_range))
        z_row.addWidget(z_to)
        z_range_label = add_row('Z slices projected:', z_range,
                                'First Z slice (from 0) and last one (excluded) used by the '
                                f'projection; default all {n_z}. Same as in the panel editor.')

        def keep_order(changed):
            if z_from.value() >= z_to.value():
                if changed is z_from:
                    z_to.setValue(z_from.value() + 1)
                else:
                    z_from.setValue(z_to.value() - 1)
        z_from.valueChanged.connect(lambda _v: keep_order(z_from))
        z_to.valueChanged.connect(lambda _v: keep_order(z_to))
        z_slice = QSlider(Qt.Orientation.Horizontal, frame)
        z_slice.setRange(0, max(0, n_z - 1))
        z_slice_value = QLabel('0', frame)
        z_slice_box = QFrame(frame)
        z_slice_row = QHBoxLayout(z_slice_box)
        z_slice_row.setContentsMargins(0, 0, 0, 0)
        z_slice_row.addWidget(z_slice)
        z_slice_row.addWidget(z_slice_value)
        z_slice.valueChanged.connect(lambda v: z_slice_value.setText(str(v)))
        z_slice_label = add_row('Z slice shown:', z_slice_box,
                                'Without projection: which Z slice of each time point is shown '
                                '(from 0).')
        interval = self._spin(frame, 0, 1e6, float(info.get('interval') or 0), double=True)
        interval.setSpecialValueText('unknown: stamp frame numbers')
        interval_tip = ('Time elapsed between two consecutive time points of the movie (the '
                        'frame interval), e.g. 2 with unit "min" for one image every 2 minutes. '
                        'Used to stamp each panel with its time: 0 min, 2 min, 4 min… '
                        'Read from the file when it is stored there.')
        interval_label = add_row('Time between frames:', interval, interval_tip)
        interval_note = QLabel(frame)
        interval_note.setWordWrap(True)
        from pyfigures.gui.theme import themed
        interval_note.setStyleSheet(themed('color: $muted;'))
        interval_note.setToolTip(interval_tip)
        interval_note.setText(
            'Frame interval of the movie, used for the time stamps — '
            + (f"read from the file: {info['interval']:g} {info.get('time_unit') or ''}."
               if info.get('interval') else 'not stored in the file: left at 0, the stamps '
               'are frame numbers.'))
        grid.addWidget(interval_note, grid.rowCount(), 0, 1, 2)
        unit = QLineEdit(info.get('time_unit') or '', frame)
        unit_label = add_row('Time unit:', unit, 'Unit of the time between frames, e.g. s, min, h.')
        stamps = QCheckBox('Stamp each panel with its time or depth (0 min, 2 min… / z 0…)', frame)
        stamps.setToolTip('A small label on each panel saying which frame it shows.')
        stamps.setChecked(True)
        grid.addWidget(stamps, grid.rowCount(), 0, 1, 2)
        keep_crop = self._keep_crop_checkbox(frame, keep_crop_from) \
            if keep_crop_from is not None else None
        if keep_crop is not None:
            grid.addWidget(keep_crop, grid.rowCount(), 0, 1, 2)
        has_z = info['sizes'].get('d', 1) > 1 and 'd' in info['order']

        def frame_spec():
            spec = frames.text().strip() or None
            if spec and spec.isdigit():
                spec = int(spec)
            return spec

        def show_layout():
            """'12 frames: 2 rows of 6' under the panels-per-row box."""
            from pyfigures.stack_info import parse_frames
            from pyfigures.mcp_tools.stacks import auto_columns
            n_axis = info['sizes']['t' if axis.currentData() == 't' else 'd']
            try:
                n = len(parse_frames(frame_spec(), n_axis))
            except ValueError as e:
                layout_note.setText(str(e))
                return
            cols = min(columns.value() or auto_columns(n), n)
            rows = -(-n // cols)
            layout_note.setText(f'{n} frame(s): ' + (f'one row of {n}' if rows == 1 else
                                                     f'{rows} rows of {cols}'))

        def show_relevant():
            """Only the options that apply to the chosen axis / projection."""
            along_time = axis.currentData() == 't'
            projectable = along_time and has_z
            for w in (proj_label, proj):
                w.setVisible(projectable)
            for w in (z_range_label, z_range):
                w.setVisible(projectable and proj.currentText() != 'none')
            for w in (z_slice_label, z_slice_box):
                w.setVisible(projectable and proj.currentText() == 'none')
            for w in (interval_label, interval, interval_note, unit_label, unit):
                w.setVisible(along_time)
            show_layout()
        axis.currentIndexChanged.connect(show_relevant)
        proj.currentIndexChanged.connect(show_relevant)
        frames.textChanged.connect(show_layout)
        columns.valueChanged.connect(show_layout)
        show_relevant()
        cd = CustomDialog(title="Stack montage",
                          message="Hover over an option for help.",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return False
        ax = axis.currentData()
        spec = frame_spec()
        kw = dict(stack_path=sel.filename, axis=ax, frames=spec,
                  columns=columns.value() or None, projection=proj.currentText(),
                  stamps=stamps.isChecked(),
                  series=getattr(sel, 'serie_to_open', None))
        if ax == 't' and has_z:
            if proj.currentText() == 'none':
                kw['z_slice'] = z_slice.value()
            elif (z_from.value(), z_to.value()) != (0, n_z):
                kw['z_range'] = [z_from.value(), z_to.value()]
        if ax == 't' and interval.value() > 0:
            kw['interval'] = interval.value()
            kw['unit'] = unit.text().strip() or None
        if keep_crop is not None and keep_crop.isChecked():
            kw['crop'] = self._panel_crop(sel)
        from pyfigures.mcp_server import add_stack_montage
        self._run_mcp_mutation(add_stack_montage, "Montage added as a new row.", **kw)
        return True

    def add_channel_split_action(self):
        """Channel-split row (each channel + merge) from the selected
        multi-channel image, or from single-channel files picked now."""
        sel = self.paint.EZFIG_panel.selected_shape
        if isinstance(sel, list) and len(sel) == 1:
            sel = sel[0]
        stack_path, files, n = None, None, 0
        if isinstance(sel, Image2D) and isinstance(sel.filename, str) \
                and os.path.isfile(sel.filename):
            info = self._stack_info_or_warn(sel)
            if info is None:
                return
            n = info['sizes'].get('c', 1) if 'c' in info['order'] else 1
            if n > 1:
                stack_path = sel.filename
        if stack_path is None:
            picked = openFileNamesDialog(parent_window=self,
                                         extensions="Images (*.tif *.tiff *.png *.jpg);;All Files (*)")
            if not picked:
                return
            files = list(picked) if isinstance(picked, (list, tuple)) else [picked]
            n = len(files)
            if n < 2:
                QMessageBox.information(self, 'Channel split',
                                        'Select a multi-channel image, or pick one file per channel.')
                return
        defaults = {2: ['green', 'magenta'], 3: ['red', 'green', 'blue'],
                    4: ['red', 'green', 'blue', 'gray']}.get(n, ['gray'] * n)
        palette = ['gray', 'red', 'green', 'blue', 'cyan', 'magenta', 'yellow']
        frame = QFrame(self)
        grid = QGridLayout(frame)
        grid.addWidget(QLabel('<b>Name</b>', frame), 0, 0)
        grid.addWidget(QLabel('<b>Colour</b>', frame), 0, 1)
        names, colours = [], []
        for i in range(n):
            ne = QLineEdit(os.path.splitext(os.path.basename(files[i]))[0] if files
                           else f'Ch{i + 1}', frame)
            cb = QComboBox(frame)
            cb.addItems(palette)
            cb.setCurrentText(defaults[i])
            grid.addWidget(ne, i + 1, 0)
            grid.addWidget(cb, i + 1, 1)
            names.append(ne)
            colours.append(cb)
        gray = QCheckBox('Single channels in grayscale (names in colour)', frame)
        gray.setChecked(True)
        merge = QCheckBox('Add the merge', frame)
        merge.setChecked(True)
        grid.addWidget(gray, n + 1, 0, 1, 2)
        grid.addWidget(merge, n + 2, 0, 1, 2)
        keep_crop = self._keep_crop_checkbox(frame, sel) if stack_path else None
        if keep_crop is not None:
            grid.addWidget(keep_crop, n + 3, 0, 1, 2)
        cd = CustomDialog(title="Channel split", message="Adds a new row: each channel, then the merge.",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        from pyfigures.mcp_server import add_channel_split
        kw = dict(names=[e.text().strip() for e in names],
                  colors=[c.currentText() for c in colours],
                  gray=gray.isChecked(), include_merge=merge.isChecked())
        if stack_path:
            kw['stack_path'] = stack_path
            kw['series'] = getattr(sel, 'serie_to_open', None)
        else:
            kw['channel_files'] = files
        if keep_crop is not None and keep_crop.isChecked():
            kw['crop'] = self._panel_crop(sel)
        self._run_mcp_mutation(add_channel_split, "Channel split added as a new row.", **kw)

    @staticmethod
    def _panel_crop(panel):
        """The panel's crop as {side: pixels} (non-zero sides only)."""
        crop = {}
        for side in ('left', 'right', 'top', 'bottom'):
            v = int(round(float(getattr(panel, 'crop_' + side, 0) or 0)))
            if v > 0:
                crop[side] = v
        return crop

    def _keep_crop_checkbox(self, parent, panel):
        """'Keep this panel's crop' option of the split / montage dialogs (e.g.
        text burned into the image's bottom rows), or None if it is not cropped."""
        crop = self._panel_crop(panel)
        if not crop:
            return None
        box = QCheckBox('Crop every new panel like this one ('
                        + ', '.join(f'{k} {v} px' for k, v in crop.items()) + ')', parent)
        box.setChecked(True)
        return box

    def add_kymograph_action(self):
        found = self._selected_image_panel('add the kymograph')
        if not found:
            return
        sel, group_path, image_index = found
        info = self._stack_info_or_warn(sel)
        if info is None:
            return
        if info['sizes'].get('t', 1) < 2:
            QMessageBox.information(self, 'Not a time series',
                                    f"{os.path.basename(sel.filename)} has no time axis.")
            return
        W, H = info['sizes']['w'], info['sizes']['h']
        frame = QFrame(self)
        grid = QGridLayout(frame)
        spins = {}
        for r, (k, lim, v) in enumerate((('x1', W, W // 4), ('y1', H, H // 2),
                                         ('x2', W, 3 * W // 4), ('y2', H, H // 2))):
            spins[k] = self._spin(frame, 0, lim, v)
            grid.addWidget(QLabel(f'{k} (px):', frame), r, 0)
            grid.addWidget(spins[k], r, 1)
        width = self._spin(frame, 1, 51, 3)
        grid.addWidget(QLabel('Line width (px averaged):', frame), 4, 0)
        grid.addWidget(width, 4, 1)
        nch = info['sizes'].get('c', 1)
        channel = self._spin(frame, 1, max(1, nch), 1)       # counted from 1, as everywhere
        grid.addWidget(QLabel('Channel:', frame), 5, 0)
        grid.addWidget(channel, 5, 1)
        cd = CustomDialog(title="Kymograph",
                          message=f"Line on the image ({W} x {H} px); time runs downwards.",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        from pyfigures.mcp_server import add_kymograph
        self._run_mcp_mutation(
            add_kymograph, "Kymograph added next to the panel.",
            group_path=group_path, image_index=image_index,
            x1=spins['x1'].value(), y1=spins['y1'].value(),
            x2=spins['x2'].value(), y2=spins['y2'].value(),
            line_width=width.value(), channel=channel.value() if nch > 1 else None)

    def add_orthogonal_views_action(self):
        found = self._selected_image_panel('add orthogonal views')
        if not found:
            return
        sel, group_path, image_index = found
        info = self._stack_info_or_warn(sel)
        if info is None:
            return
        Z = info['sizes'].get('d', 1)
        if Z < 2:
            QMessageBox.information(self, 'Not a Z stack',
                                    f"{os.path.basename(sel.filename)} has no Z axis.")
            return
        W, H = info['sizes']['w'], info['sizes']['h']
        frame = QFrame(self)
        grid = QGridLayout(frame)
        x = self._spin(frame, 0, W - 1, W // 2)
        y = self._spin(frame, 0, H - 1, H // 2)
        z = self._spin(frame, -1, Z - 1, -1)
        z.setSpecialValueText('max projection')
        zs_default = (info['vz'] / info['vx']) if info.get('vz') and info.get('vx') else 1.0
        zs = self._spin(frame, 0.01, 100, zs_default, double=True)
        for r, (lab, w) in enumerate((('Cut at x (px):', x), ('Cut at y (px):', y),
                                      ('XY slice z:', z), ('Z step / pixel size:', zs))):
            grid.addWidget(QLabel(lab, frame), r, 0)
            grid.addWidget(w, r, 1)
        cd = CustomDialog(title="Orthogonal views",
                          message=f"{W} x {H} px, {Z} slices. XY + YZ (right) + XZ (below).",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        from pyfigures.mcp_server import add_orthogonal_views
        self._run_mcp_mutation(
            add_orthogonal_views, "Orthogonal views added next to the panel.",
            group_path=group_path, image_index=image_index, x=x.value(), y=y.value(),
            z=z.value() if z.value() >= 0 else None, z_scale=zs.value())

    # ------------------------------------------------------------------
    # Changed sources, copy style, alt text
    # ------------------------------------------------------------------
    def _warn_changed_sources(self, pyf_path):
        """After opening a saved figure: tell the user if source files changed
        since it was saved (the figure now shows the new versions)."""
        try:
            from pyfigures.source_snapshot import compare, describe
            res = compare(pyf_path)
            # missing files have their own warning, with Remap image paths
            # (_warn_missing_images): two dialogs about the same files otherwise
            res["missing"] = []
            text = describe(res)
        except Exception:
            logger.error('source check failed:\n' + traceback.format_exc())
            return
        if text:
            self.statusBar().showMessage('Some source files changed since the figure was saved.',
                                         10000)
            QMessageBox.information(
                self, 'Source files changed',
                text + '\n\nThe figure shows the current files. Saving accepts them as '
                       'the new reference (QC → Check for changed source files).')
        self._offer_to_recompile_latex_panels()

    def _stale_latex_panels(self):
        """Panels compiled from a .tex document that changed since."""
        from pyfigures.latex_document import is_stale
        try:
            _, images = self.paint.EZFIG_panel.get_full_list_ofimages2D_for_consolidation(
                exclude_images_without_filename=False, include_insets=True)
        except Exception:
            return []
        return [im for im in images if isinstance(getattr(im, 'filename', None), str)
                and is_stale(im.filename)]

    def _offer_to_recompile_latex_panels(self):
        stale = self._stale_latex_panels()
        if not stale:
            return
        answer = QMessageBox.question(
            self, 'LaTeX documents changed',
            f'{len(stale)} panel(s) come from .tex documents that changed since they were '
            'compiled. Recompile them now?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if answer == QMessageBox.StandardButton.Yes:
            for shape in stale:
                self.recompile_latex_panel(shape, quiet=True)

    def recompile_latex_panel(self, shape, quiet=False):
        """Right-click → Recompile from .tex: compile the panel's .tex document
        again (pyfigures.latex_document) and show the new version in place."""
        from pyfigures import latex_document as LD
        src = LD.source_of(getattr(shape, 'filename', '') or '')
        if not src or not os.path.isfile(src):
            if not quiet:
                QMessageBox.warning(self, 'Cannot recompile',
                                    f'The .tex document of this panel was not found:\n{src}')
            return False
        part = LD.part_of(shape.filename)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            path = LD.document_pdf_path(self.current_file, src, part)
            if os.path.isfile(path):
                os.remove(path)                       # compile again, whatever the reason
            path = LD.make_document_panel(self.current_file, src, part)
        except (OSError, ValueError) as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, 'Cannot compile the .tex document', str(e))
            return False
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()
        self._replace_panel_file(shape, path)
        return True

    def _replace_panel_file(self, shape, path):
        """Show *path* in the panel *shape* instead of its file, at the same
        displayed height, then reflow so every row keeps its width."""
        shown_height = shape.height()
        shape.filename = path
        shape.setFigure(path)
        size = shape.renderer.defaultSize() if getattr(shape, 'renderer', None) is not None else None
        if size is not None and size.width() > 0:
            shape.setWidth(size.width())
            shape.setHeight(size.height())
        if shown_height > 0:
            shape.setToHeight(shown_height)
        self._lazy_size_drift = True
        self._reflow_after_lazy_load()
        self.paint.EZFIG_panel.update_size()
        self.paint.EZFIG_panel.update()
        self._mark_dirty()

    def check_source_changes_action(self):
        """Report source files changed since the last save; offer to re-read
        them now (images are otherwise read when the figure is opened)."""
        from pyfigures.source_snapshot import compare, describe, figure_sources
        if not self.current_file:
            QMessageBox.information(self, 'Save the figure first',
                                    'Changes are tracked from the last save of the figure.')
            return
        try:
            p = self._save_current_to_temp_pyf()
            sources = figure_sources(p)
            res = compare(self.current_file, sources)
        except Exception:
            logger.error('source check failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Check failed', 'Could not check the sources (see log).')
            return
        if not res['recorded']:
            QMessageBox.information(self, 'Changed source files',
                                    'No snapshot yet: it is written the next time you save.')
            return
        text = describe(res)
        if not text:
            QMessageBox.information(self, 'Changed source files',
                                    f"All {res['unchanged']} source files are unchanged since "
                                    f"the figure was saved ({res['saved']}).")
            return
        reply = QMessageBox.question(
            self, 'Changed source files',
            text + '\n\nRe-read the source files now, so the figure shows their current '
                   'versions?', QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.reload_state(p, append=False)
            self.paint.EZFIG_panel.undo_redo_save_required.emit()
            self.statusBar().showMessage('Source files re-read. Save to accept them.')

    def copy_style_action(self):
        """Give the current figure the look of another one (MCP: copy_style)."""
        src = openFileNameDialog(parent_window=self,
                                 extensions="PyFigures (*.pyf);;All Files (*)")
        if not src:
            return
        frame = QFrame(self)
        lay = QVBoxLayout(frame)
        boxes = {}
        for key, text in (('fonts', 'Fonts (figure + letter font)'),
                          ('letters', 'Panel letters (size, weight, colour, corner, case)'),
                          ('scale_bars', 'Scale bars (colour, thickness, corner, label)'),
                          ('spacing', 'Spacing between panels'),
                          ('plots', 'Chart styling (font size, line widths)')):
            cb = QCheckBox(text, frame)
            cb.setChecked(True)
            lay.addWidget(cb)
            boxes[key] = cb
        cd = CustomDialog(title="Copy style",
                          message=f"Apply the style of {os.path.basename(src)} to this figure "
                                  f"(content is not changed):",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        aspects = [k for k, cb in boxes.items() if cb.isChecked()]
        if not aspects:
            return
        from pyfigures.mcp_server import copy_style

        def _apply(p, **kw):
            return copy_style(src, p, **kw)
        self._run_mcp_mutation(_apply, f"Style copied from {os.path.basename(src)}.",
                               aspects=aspects)

    def alt_text_action(self):
        """Draft / edit the figure's alt text (MCP: generate_alt_text, set_alt_text)."""
        import json
        from pyfigures.mcp_server import generate_alt_text, set_alt_text
        from pyfigures.mcp_tools.upkeep import read_alt_text
        if not self.current_file:
            QMessageBox.information(self, 'Save the figure first',
                                    'Save the figure to a .pyf first — the alt text is stored '
                                    'in a sidecar file beside it.')
            return
        stored = read_alt_text(self.current_file)
        try:
            draft = json.loads(generate_alt_text(self._save_current_to_temp_pyf()))
        except Exception:
            logger.error('alt text failed:\n' + traceback.format_exc())
            draft = {'short': '', 'long': ''}
        frame = QFrame(self)
        lay = QVBoxLayout(frame)
        lay.addWidget(QLabel('Short (one sentence):', frame))
        short = QLineEdit((stored or draft).get('short', ''), frame)
        lay.addWidget(short)
        lay.addWidget(QLabel('Full description (edit: it describes the structure, '
                             'add what the panels show):', frame))
        long_edit = QTextEdit(frame)
        long_edit.setPlainText((stored or draft).get('long', ''))
        long_edit.setMinimumSize(560, 240)
        lay.addWidget(long_edit)
        regen = QPushButton('Replace with a fresh draft', frame)
        regen.clicked.connect(lambda *_: (short.setText(draft.get('short', '')),
                                          long_edit.setPlainText(draft.get('long', ''))))
        lay.addWidget(regen)
        cd = CustomDialog(title="Alt text (accessibility)", message="",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        res = set_alt_text(self.current_file, long_edit.toPlainText(), short.text() or None)
        if res.startswith('ERROR'):
            QMessageBox.warning(self, 'Alt text', res)
            return
        self.statusBar().showMessage('Alt text saved beside the .pyf.')

    def install_latex_action(self, *_):
        """Help → Install LaTeX for PyFigures… (TinyTeX; MCP: install_latex)."""
        from pyfigures.gui.latex_support import install_latex_action
        return install_latex_action(self)

    def figure_colors_action(self):
        """Annotations → Figure colours… (MCP: set_figure_colors; recipe: colors:)."""
        text, ok = QInputDialog.getItem(
            self, "Figure colours",
            "Pick a preset or type colours in channel order (gray, red, green, blue, cyan,\n"
            "magenta, yellow). Single-channel panels become gray; plots take these colours\n"
            "when they have as many groups, else a colour-blind-safe palette:",
            FIGURE_COLOUR_PRESETS, 0, True)
        if not ok or not text.strip():
            return
        import re
        from pyfigures.mcp_server import set_figure_colors
        names = [c for c in re.split(r"[,\s]+", text.strip()) if c]
        self._run_mcp_mutation(set_figure_colors, f"Figure colours: {', '.join(names)}.",
                               colors=names)

    def edit_plot_in_staplot(self, panel):
        """Double-click a data plot (or right-click -> Edit in staplot…): its table beside
        it, a click on any part of the plot to change it (gui/staplot_editor.py). Its
        "Annotations & script…" button opens the usual panel editor instead."""
        from pyfigures.gui.staplot_editor import open_editor
        result = open_editor(self, panel)
        if result == 'annotations':
            from pyfigures.plot_tables import is_drawn_by_script
            self.paint.EZFIG_panel.update_image_annotations(
                image2d=panel, tab='Script' if is_drawn_by_script(panel) else None)
        return result

    def edit_data_plot_dialog(self, panel):
        """Right-click a data plot -> Plot settings…: its kind, error bars, labels, violins,
        points, statistics details, comparisons with a control, facets and rows, changed
        with edit_data_plot (what the chat changes)."""
        from pyfigures.assistant.plot_info import parse_data_plot
        from pyfigures.mcp_tools.content import _DATA_PLOT_KINDS
        spec = parse_data_plot(getattr(panel, 'custom_loading_script', None) or '')
        loc = self._locate_panel(panel)
        if spec is None or loc is None:
            QMessageBox.information(self, 'Plot settings', 'This panel is not a data plot.')
            return None
        frame = QFrame(self)
        grid = QGridLayout(frame)
        widgets = {}

        def combo(row, label, items, current):
            grid.addWidget(QLabel(label, frame), row, 0)
            w = QComboBox(frame)
            w.addItems(items)
            if current in items:
                w.setCurrentText(current)
            grid.addWidget(w, row, 1)
            return w

        def line(row, label, text, hint=''):
            grid.addWidget(QLabel(label, frame), row, 0)
            w = QLineEdit(text or '', frame)
            w.setPlaceholderText(hint)
            grid.addWidget(w, row, 1)
            return w

        def check(row, label, on):
            w = QCheckBox(label, frame)
            w.setChecked(bool(on))
            grid.addWidget(w, row, 0, 1, 2)
            return w
        widgets['kind'] = combo(0, 'Plot type:', list(_DATA_PLOT_KINDS), spec['kind'])
        widgets['error'] = combo(1, 'Error bars:', ['sd', 'sem', 'ci95', 'none'], spec.get('error') or 'sd')
        widgets['title'] = line(2, 'Title:', spec.get('title'))
        widgets['ylabel'] = line(3, 'Y-axis label:', spec.get('ylabel'), 'from the table')
        widgets['violin_side'] = combo(4, 'Violins:', ['both', 'left', 'right'], spec.get('violin_side') or 'both')
        widgets['violin_inner'] = combo(5, 'Inside the violins:', ['lines', 'box', 'none'],
                                        spec.get('violin_inner') or 'lines')
        widgets['point_style'] = combo(6, 'Points:', ['jitter', 'swarm', 'line'], spec.get('point_style') or 'jitter')
        widgets['show_points'] = check(7, 'Show the individual points', spec.get('show_points', True) is not False)
        widgets['show_n'] = check(8, 'n under each group', spec.get('show_n'))
        widgets['show_mean'] = check(9, 'Mark the means', spec.get('show_mean'))
        widgets['p_values'] = check(10, 'p-values on the brackets instead of stars', spec.get('p_format') == 'p')
        widgets['control'] = line(11, 'Compare with (control):', spec.get('control'), 'every pair')
        widgets['facet'] = line(12, 'One plot per value of:', spec.get('facet'), 'a column, e.g. day')
        widgets['where'] = line(13, 'Only the rows where:', spec.get('where'), "e.g. day == 14")
        widgets['columns'] = line(14, 'Columns used:', ', '.join(spec.get('columns') or []), 'the whole table')
        widgets['columns'].setToolTip('In this order. bar, box, violin: group, value; survival: group, time, event '
                                      '(1 = happened, 0 = censored); volcano: name, log2 fold change, p-value; '
                                      'roc: true class, score')
        widgets['subject'] = line(15, 'Several values per:', spec.get('subject'), 'a column, e.g. animal')
        widgets['subject'].setToolTip("The column naming the animal each value comes from: the test compares the "
                                      "animals' means, not the cells")
        widgets['paired'] = check(16, 'The same animals are in every group (paired test)', spec.get('paired'))
        widgets['effect_size'] = check(17, 'Effect sizes with 95% CI in the caption', spec.get('effect_size'))
        widgets['risk_table'] = check(18, 'Numbers at risk under the axis (survival)', spec.get('risk_table'))
        cd = CustomDialog(title="Plot settings", message="Change the data plot (empty = the default)",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return None
        new = {'kind': widgets['kind'].currentText(), 'error': widgets['error'].currentText(),
               'title': widgets['title'].text().strip(),
               'violin_side': widgets['violin_side'].currentText(),
               'violin_inner': widgets['violin_inner'].currentText(),
               'point_style': widgets['point_style'].currentText(),
               'show_points': widgets['show_points'].isChecked(),
               'show_n': widgets['show_n'].isChecked(), 'show_mean': widgets['show_mean'].isChecked(),
               'p_format': 'p' if widgets['p_values'].isChecked() else 'stars',
               'control': widgets['control'].text().strip(), 'facet': widgets['facet'].text().strip(),
               'where': widgets['where'].text().strip(), 'subject': widgets['subject'].text().strip(),
               **{k: widgets[k].isChecked() for k in ('paired', 'effect_size', 'risk_table')}}
        if widgets['columns'].text().strip() != ', '.join(spec.get('columns') or []):
            new['columns'] = [c.strip() for c in widgets['columns'].text().split(',') if c.strip()]
        ylabel = widgets['ylabel'].text().strip()
        if ylabel != (spec.get('ylabel') or ''):
            new['ylabel'] = ylabel or 'auto'
        old = {'violin_side': spec.get('violin_side') or 'both', 'violin_inner': spec.get('violin_inner') or 'lines',
               'point_style': spec.get('point_style') or 'jitter', 'show_points': spec.get('show_points', True) is not False,
               'show_n': bool(spec.get('show_n')), 'show_mean': bool(spec.get('show_mean')),
               'p_format': spec.get('p_format') or 'stars', 'control': spec.get('control') or '',
               'facet': spec.get('facet') or '', 'where': spec.get('where') or '', 'title': spec.get('title') or '',
               'kind': spec['kind'], 'error': spec.get('error') or 'sd', 'subject': spec.get('subject') or '',
               **{k: bool(spec.get(k)) for k in ('paired', 'effect_size', 'risk_table')}}
        changed = {k: v for k, v in new.items() if k in ('ylabel', 'columns') or v != old.get(k)}
        if not changed:
            return None
        from pyfigures.mcp_server import edit_data_plot
        self._run_mcp_mutation(edit_data_plot, 'Plot changed.', group_path=loc[0], image_index=loc[1], **changed)
        return changed

    def edit_table_panel_dialog(self, panel):
        """Right-click a table panel -> Table settings…: the summary (by, value, statistics),
        the rows kept, decimals and title, changed with edit_table_panel."""
        from pyfigures.table_panel import parse
        spec = parse(getattr(panel, 'custom_loading_script', None) or '')
        loc = self._locate_panel(panel)
        if spec is None or loc is None:
            QMessageBox.information(self, 'Table settings', 'This panel is not a table panel.')
            return None
        frame = QFrame(self)
        grid = QGridLayout(frame)

        def line(row, label, text, hint=''):
            grid.addWidget(QLabel(label, frame), row, 0)
            w = QLineEdit(text or '', frame)
            w.setPlaceholderText(hint)
            grid.addWidget(w, row, 1)
            return w

        def joined(v):
            return ', '.join(v) if isinstance(v, list) else (v or '')
        by = line(0, 'Summary by:', joined(spec.get('by')), 'columns, e.g. genotype, sex (empty: the rows)')
        value = line(1, 'Of:', joined(spec.get('value')), 'a number column (empty: all)')
        stats = line(2, 'Statistics:', joined(spec.get('stats')), 'n, mean±sd, median [iqr]...')
        columns = line(3, 'Columns shown:', joined(spec.get('columns')), 'all')
        where = line(4, 'Only the rows where:', spec.get('where'), 'e.g. day == 14')
        decimals = line(5, 'Decimals:', str(spec.get('decimals', 2)))
        title = line(6, 'Title:', spec.get('title'))
        cd = CustomDialog(title="Table settings", message="Change the table panel", main_widget=frame,
                          options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return None

        def split(text):
            return [x.strip() for x in text.split(',') if x.strip()]
        new = {'by': split(by.text()), 'value': split(value.text()), 'stats': split(stats.text()),
               'columns': split(columns.text()), 'where': where.text().strip(), 'title': title.text().strip()}
        try:
            new['decimals'] = int(decimals.text().strip() or 2)
        except ValueError:
            QMessageBox.warning(self, 'Table settings', 'Decimals must be a whole number.')
            return None
        old = {'by': spec.get('by') or [], 'value': spec.get('value') or [], 'stats': spec.get('stats') or [],
               'columns': spec.get('columns') or [], 'where': spec.get('where') or '', 'title': spec.get('title') or '',
               'decimals': spec.get('decimals', 2)}
        for k in ('by', 'value'):
            if isinstance(old[k], str):
                old[k] = [old[k]]
        changed = {k: v for k, v in new.items() if v != old[k]}
        if not changed:
            return None
        from pyfigures.mcp_server import edit_table_panel
        self._run_mcp_mutation(edit_table_panel, 'Table changed.', group_path=loc[0], image_index=loc[1], **changed)
        return changed

    def show_plot_code(self, panel):
        """Right-click → Show plot code…: the Python code of a data or seaborn plot (it
        redraws the plot, then reads the table and reruns the test with pandas / scipy
        alone), to copy or save as a .py file. Same code as MCP data_plot_code."""
        from pyfigures.mcp_tools.content import plot_panel_code
        code = plot_panel_code(getattr(panel, 'custom_loading_script', None) or '')
        if not code:
            QMessageBox.information(self, 'Plot code', 'This panel is not a data plot or a seaborn plot.')
            return None
        from qtpy.QtWidgets import QPlainTextEdit, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle('Plot code')
        layout = QVBoxLayout(dlg)
        view = QPlainTextEdit(dlg)
        view.setPlainText(code)
        view.setReadOnly(True)
        view.setMinimumSize(700, 500)
        layout.addWidget(view)
        buttons = QDialogButtonBox(dlg)
        copy_btn = buttons.addButton('Copy', QDialogButtonBox.ActionRole)
        save_btn = buttons.addButton('Save as .py…', QDialogButtonBox.ActionRole)
        buttons.addButton(QDialogButtonBox.Close)
        from pyfigures.gui.copy_feedback import copy_with_feedback
        copy_btn.clicked.connect(lambda *_: copy_with_feedback(code, button=copy_btn, flash=view))

        def _save(*_):
            out = saveFileDialog(parent_window=self, extensions="Python (*.py)", default_ext='.py')
            if out:
                with open(out, 'w', encoding='utf-8') as f:
                    f.write(code)
                self.statusBar().showMessage(f'Saved {out}', 6000)
        save_btn.clicked.connect(_save)
        buttons.rejected.connect(dlg.reject)
        layout.addWidget(buttons)
        dlg.show()
        self._plot_code_dialog = dlg        # kept alive while shown
        return dlg

    def add_script_file_panel(self, path, as_panel=False):
        """A dropped .py file as a script panel, safely: the file is only read, its code is
        shown with what it does beyond drawing, and it runs (as a panel) only if the user
        clicks "Run as a panel"; Cancel is the default (pyfigures.script_safety)."""
        from pyfigures import script_safety as S
        code, bad = S.read_script(path)
        if bad:
            QMessageBox.warning(self, 'Not added', bad + '.')
            return False
        info = S.review(code)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle('Run this script as a panel?')
        box.setText(S.warning_text(path, info))
        box.setDetailedText(code)                       # the whole code, before anything runs
        run = box.addButton('Run as a panel', QMessageBox.AcceptRole)
        cancel = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec_() if hasattr(box, 'exec_') else box.exec()
        if box.clickedButton() is not run:
            self.statusBar().showMessage(f'{os.path.basename(path)} was not run.', 6000)
            return False
        if as_panel:                                    # joins the other dropped files
            return Image2D(custom_loading_script=code)
        from pyfigures.mcp_server import add_scripted_image
        self._run_mcp_mutation(add_scripted_image, f'Added {os.path.basename(path)} as a script panel.',
                               group_path=[], script=code)
        return True

    def add_seaborn_plot_action(self, checked=False, path=None):
        """Insert -> Seaborn plot from CSV: a seaborn plot of a tidy table, its columns picked
        in combos (MCP: add_seaborn_plot)."""
        if not path:
            files = openFileNamesDialog(
                parent_window=self,
                extensions="Tables (*.csv *.tsv *.txt *.xlsx *.xlsm *.xls *.db *.sqlite *.sqlite3 *.db3);;"
                           "All Files (*)")
            if not files:
                return
            path = files[0] if isinstance(files, (list, tuple)) else files
        from pyfigures.seaborn_plot import FUNCTIONS, CATEGORY_KINDS
        try:
            from staplot.api import list_sheets, read_table
            sheets = list_sheets(path)
        except Exception as e:
            QMessageBox.warning(self, "Cannot read the table", str(e))
            return
        frame = QFrame(self)
        grid = QGridLayout(frame)
        row = 0
        sheet_combo = None
        if sheets:
            grid.addWidget(QLabel('Sheet / table:', frame), row, 0)
            sheet_combo = QComboBox(frame)
            sheet_combo.setEditable(True)
            sheet_combo.addItems(sheets)
            grid.addWidget(sheet_combo, row, 1)
            row += 1
        grid.addWidget(QLabel('Function:', frame), row, 0)
        fn_combo = QComboBox(frame)
        fn_combo.addItems(list(FUNCTIONS))
        fn_combo.setCurrentText('catplot')
        fn_combo.setToolTip('\n'.join(f'{k}: {v}' for k, v in FUNCTIONS.items()))
        grid.addWidget(fn_combo, row, 1)
        grid.addWidget(QLabel('Kind:', frame), row + 1, 0)
        kind_combo = QComboBox(frame)
        kind_combo.addItems(['(default)'] + list(CATEGORY_KINDS) + ['scatter', 'line', 'hist', 'kde', 'ecdf'])
        kind_combo.setCurrentText('box')
        grid.addWidget(kind_combo, row + 1, 1)
        combos = {}
        for i, key in enumerate(('x', 'y', 'hue', 'col', 'row')):
            grid.addWidget(QLabel(f'{key}:', frame), row + 2 + i, 0)
            combos[key] = QComboBox(frame)
            grid.addWidget(combos[key], row + 2 + i, 1)
        r = row + 7
        grid.addWidget(QLabel('Only the rows where:', frame), r, 0)
        where_edit = QLineEdit('', frame)
        where_edit.setPlaceholderText('all, or e.g. day == 14')
        grid.addWidget(where_edit, r, 1)
        split_cb = QCheckBox('Split violins by the hue (two levels)', frame)
        grid.addWidget(split_cb, r + 1, 0, 1, 2)
        grid.addWidget(QLabel('Title:', frame), r + 2, 0)
        title_edit = QLineEdit('', frame)
        grid.addWidget(title_edit, r + 2, 1)

        def _fill(*_):
            table = path + (('::' + sheet_combo.currentText()) if sheet_combo is not None else '')
            try:
                cols = [str(c) for c in read_table(table).columns]
            except Exception:
                cols = []
            for key, c in combos.items():
                c.clear()
                c.addItem('(none)')
                c.addItems(cols)
        _fill()
        if sheet_combo is not None:
            sheet_combo.currentIndexChanged.connect(_fill)
        cd = CustomDialog(title="Add a seaborn plot", message=os.path.basename(path), main_widget=frame,
                          options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        kwargs = {k: c.currentText() for k, c in combos.items() if c.currentIndex() > 0}
        if kind_combo.currentIndex() > 0 and fn_combo.currentText() in ('catplot', 'relplot', 'displot', 'jointplot'):
            kwargs['kind'] = kind_combo.currentText()
        if where_edit.text().strip():
            kwargs['where'] = where_edit.text().strip()
        if split_cb.isChecked():
            kwargs['options'] = {'split': True}
        from pyfigures.mcp_server import add_seaborn_plot
        self._run_mcp_mutation(add_seaborn_plot, "Added a seaborn plot — drag it into place.", group_path=[],
                               csv_path=path, function=fn_combo.currentText(),
                               sheet=sheet_combo.currentText() if sheet_combo is not None else None,
                               title=title_edit.text().strip(), **kwargs)

    def add_table_panel_action(self, checked=False, path=None):
        """Insert -> Table from CSV: the table's rows, or a summary per group, as a panel
        (MCP: add_table_panel)."""
        if not path:
            files = openFileNamesDialog(
                parent_window=self,
                extensions="Tables (*.csv *.tsv *.txt *.xlsx *.xlsm *.xls *.db *.sqlite *.sqlite3 *.db3);;"
                           "All Files (*)")
            if not files:
                return
            path = files[0] if isinstance(files, (list, tuple)) else files
        frame = QFrame(self)
        grid = QGridLayout(frame)
        sheet_combo = None
        try:
            from staplot.api import list_sheets, read_table
            sheets = list_sheets(path)
        except Exception as e:
            QMessageBox.warning(self, "Cannot read the table", str(e))
            return
        row = 0
        if sheets:
            grid.addWidget(QLabel('Sheet / table:', frame), row, 0)
            sheet_combo = QComboBox(frame)
            sheet_combo.setEditable(True)
            sheet_combo.addItems(sheets)
            grid.addWidget(sheet_combo, row, 1)
            row += 1
        grid.addWidget(QLabel('Summary by:', frame), row, 0)
        by_combo = QComboBox(frame)
        grid.addWidget(by_combo, row, 1)
        grid.addWidget(QLabel('Of:', frame), row + 1, 0)
        value_combo = QComboBox(frame)
        grid.addWidget(value_combo, row + 1, 1)
        grid.addWidget(QLabel('Statistics:', frame), row + 2, 0)
        stats_edit = QLineEdit('n, mean±sd', frame)
        stats_edit.setToolTip('n, mean, sd, sem, median, min, max, mean±sd, mean±sem, median [iqr]')
        grid.addWidget(stats_edit, row + 2, 1)
        grid.addWidget(QLabel('Rows:', frame), row + 3, 0)
        where_edit = QLineEdit('', frame)
        where_edit.setPlaceholderText('all, or e.g. day == 14')
        grid.addWidget(where_edit, row + 3, 1)
        grid.addWidget(QLabel('Title:', frame), row + 4, 0)
        title_edit = QLineEdit('', frame)
        grid.addWidget(title_edit, row + 4, 1)

        def _fill(*_):
            table = path + (('::' + sheet_combo.currentText()) if sheet_combo is not None else '')
            try:
                from pyfigures.mcp_tools.content import table_factors
                df = read_table(table)
                factors = [f['column'] for f in table_factors(df)]
                numbers = [str(c) for c in df.columns if str(c) not in factors and df[c].dtype.kind in 'if']
            except Exception:
                factors, numbers = [], []
            by_combo.clear()
            by_combo.addItem('(no summary: the rows)')
            by_combo.addItems(factors)
            value_combo.clear()
            value_combo.addItem('(every number column)')
            value_combo.addItems(numbers)
        _fill()
        if sheet_combo is not None:
            sheet_combo.currentIndexChanged.connect(_fill)
        cd = CustomDialog(title="Add a table panel", message=os.path.basename(path), main_widget=frame,
                          options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        kwargs = {}
        if by_combo.currentIndex() > 0:
            kwargs['by'] = [by_combo.currentText()]
            kwargs['stats'] = [x.strip() for x in stats_edit.text().split(',') if x.strip()] or None
            if value_combo.currentIndex() > 0:
                kwargs['value'] = value_combo.currentText()
        if where_edit.text().strip():
            kwargs['where'] = where_edit.text().strip()
        from pyfigures.mcp_server import add_table_panel
        self._run_mcp_mutation(add_table_panel, "Added a table panel — drag it into place.", group_path=[],
                               csv_path=path, sheet=sheet_combo.currentText() if sheet_combo is not None else None,
                               title=title_edit.text().strip(), **kwargs)

    def add_data_plot_action(self, checked=False, path=None, as_panel=False):
        """Pick a table + plot options, then add a live data-plot panel
        (MCP: add_data_plot — a scripted, re-rendering panel with auto-stats).
        *path*: a table already chosen (dropped on the window). *as_panel*: return
        the panel (an Image2D) instead of adding it, for a drop of several files.
        *checked*: the menu action's bool, never a path."""
        if path:
            csv_path = path
        else:
            files = openFileNamesDialog(
                parent_window=self,
                extensions="Tables (*.csv *.tsv *.txt *.xlsx *.xlsm *.xls *.db *.sqlite *.sqlite3 *.db3);;"
                           "All Files (*)")
            if not files:
                return
            csv_path = files[0] if isinstance(files, (list, tuple)) else files

        frame = QFrame(self)
        grid = QGridLayout(frame)
        grid.addWidget(QLabel('Plot type:', frame), 0, 0)
        kind_combo = QComboBox(frame)
        kind_combo.addItems(['auto', 'bar', 'box', 'violin', 'scatter', 'grouped', 'split_violin', 'paired', 'line',
                             'survival', 'volcano', 'roc'])
        kind_combo.setToolTip('auto: the plot that shows the data best: grouped for two factors, scatter for '
                              'an x / y series, else bar (under 5 points per group), box (5-19) or violin (20+).\n'
                              'split_violin: two conditions (e.g. sex) as the two halves of each violin '
                              '(a table factorA, factorB, value with a two-level factor)\n'
                              'survival: Kaplan-Meier curves and log-rank test (one row per animal: time, event)\n'
                              'volcano: fold change against p-value (one row per gene)\n'
                              'roc: how well a score tells two classes apart, with its AUC')
        grid.addWidget(kind_combo, 0, 1)

        grid.addWidget(QLabel('Error bars:', frame), 1, 0)
        error_combo = QComboBox(frame)
        error_combo.addItems(['sd', 'sem', 'ci95', 'none'])     # SD first: journals prefer it
        grid.addWidget(error_combo, 1, 1)

        grid.addWidget(QLabel('Statistics:', frame), 2, 0)
        stats_combo = QComboBox(frame)
        stats_combo.addItems(['auto', 'parametric', 'nonparametric'])
        stats_combo.setToolTip('auto = pick parametric vs non-parametric by a '
                               'normality check; or force one. Applies to '
                               'bar/box/violin comparisons.')
        grid.addWidget(stats_combo, 2, 1)

        annotate_cb = QCheckBox('Add significance brackets automatically', frame)
        annotate_cb.setChecked(True)
        grid.addWidget(annotate_cb, 3, 0, 1, 2)

        only_sig_cb = QCheckBox('Only significant pairs (hide n.s.)', frame)
        only_sig_cb.setChecked(True)
        grid.addWidget(only_sig_cb, 4, 0, 1, 2)

        grid.addWidget(QLabel('Title:', frame), 5, 0)
        title_edit = QLineEdit('', frame)
        title_edit.setPlaceholderText('none (journals rarely want plot titles)')
        grid.addWidget(title_edit, 5, 1)

        grid.addWidget(QLabel('Y-axis label:', frame), 6, 0)
        ylabel_edit = QLineEdit('', frame)
        grid.addWidget(ylabel_edit, 6, 1)

        grid.addWidget(QLabel('Panel label:', frame), 7, 0)
        label_edit = QLineEdit('', frame)
        grid.addWidget(label_edit, 7, 1)

        from batoolset.latex_tools import latex_available
        latex_cb = QCheckBox('Typeset the text with LaTeX (axis labels, ticks, title)', frame)
        latex_cb.setEnabled(latex_available())
        latex_cb.setToolTip('Full LaTeX in the labels, e.g. $D$ (\\si{\\micro\\metre\\squared\\per\\second})'
                            if latex_available() else
                            'Needs a LaTeX installation (TeX Live, MiKTeX or MacTeX)')
        grid.addWidget(latex_cb, 8, 0, 1, 2)
        if not latex_available():
            install_btn = QPushButton('Install LaTeX…', frame)
            install_btn.setToolTip('Download TinyTeX (a small TeX Live, about 75 MB)')

            def _install(*_):
                from pyfigures.gui.latex_support import offer_latex_install
                if offer_latex_install(self, 'LaTeX text in plots needs LaTeX'):
                    latex_cb.setEnabled(True)
                    latex_cb.setChecked(True)
                    latex_cb.setToolTip('')
                    install_btn.hide()
            install_btn.clicked.connect(_install)
            grid.addWidget(install_btn, 9, 0, 1, 2)

        sheet_combo = None
        from pyfigures.plot_tables import is_sqlite_file
        if is_sqlite_file(csv_path):
            # an SQLite database: pick a table, or type an SQL query
            try:
                from staplot.api import list_sheets
                tables = list_sheets(csv_path)
            except Exception as e:
                QMessageBox.warning(self, "Cannot read the database", str(e))
                return
            grid.addWidget(QLabel('Table or query:', frame), 10, 0)
            sheet_combo = QComboBox(frame)
            sheet_combo.setEditable(True)
            sheet_combo.addItems(tables)
            sheet_combo.setToolTip('A table or view of the database, or an SQL query, e.g. '
                                   'SELECT genotype, area FROM cells WHERE day = 3')
            grid.addWidget(sheet_combo, 10, 1)
        elif csv_path.lower().endswith(('.xlsx', '.xlsm', '.xls')):
            try:
                from staplot.api import list_sheets
                sheets = list_sheets(csv_path)
            except Exception as e:
                QMessageBox.warning(self, "Cannot read the workbook", str(e))
                return
            if len(sheets) > 1:
                grid.addWidget(QLabel('Sheet:', frame), 10, 0)
                sheet_combo = QComboBox(frame)
                sheet_combo.addItems(sheets)
                grid.addWidget(sheet_combo, 10, 1)

        # violins: whole or half, what goes inside, the points (user, 2026-11-18: "make it
        # half violins"); same options as add_data_plot / edit_data_plot and recipes
        grid.addWidget(QLabel('Violins:', frame), 11, 0)
        violin_row = QFrame(frame)
        violin_lay = QHBoxLayout(violin_row)
        violin_lay.setContentsMargins(0, 0, 0, 0)
        side_combo = QComboBox(violin_row)
        side_combo.addItems(['whole', 'half (left)', 'half (right)'])
        side_combo.setToolTip('Half violins: only one half, the points beside it (a "raincloud")')
        inner_combo = QComboBox(violin_row)
        inner_combo.addItems(['lines inside', 'mini box inside', 'nothing inside'])
        points_cb = QCheckBox('points', violin_row)
        points_cb.setChecked(True)
        points_cb.setToolTip('The individual points (bar, box and violin plots)')
        for w in (side_combo, inner_combo, points_cb):
            violin_lay.addWidget(w)
        grid.addWidget(violin_row, 11, 1)

        # the columns of a tidy table (genotype, treatment, sex, day, area): which ones
        # the plot uses, so no reshaping is needed ("split by sex")
        grid.addWidget(QLabel('Columns (tidy table):', frame), 12, 0)
        cols_row = QFrame(frame)
        cols_lay = QHBoxLayout(cols_row)
        cols_lay.setContentsMargins(0, 0, 0, 0)
        x_combo, split_combo, value_combo = QComboBox(cols_row), QComboBox(cols_row), QComboBox(cols_row)
        x_combo.setToolTip('The groups on the x axis (a factor column). Leave "whole table" to plot the '
                           'table as it is (one column per group, or group, value).')
        split_combo.setToolTip('Split (the two halves of a split violin) or colour by this column '
                               '(a grouped plot); "none" for one factor')
        value_combo.setToolTip('The numbers to plot')
        for w in (x_combo, split_combo, value_combo):
            cols_lay.addWidget(w)
        grid.addWidget(cols_row, 12, 1)

        # facets, a row filter and lines to skip above the table (same options as the MCP
        # tools and the recipes: facet, where, skip_rows)
        grid.addWidget(QLabel('Facets / rows:', frame), 13, 0)
        more_row = QFrame(frame)
        more_lay = QHBoxLayout(more_row)
        more_lay.setContentsMargins(0, 0, 0, 0)
        facet_combo = QComboBox(more_row)
        facet_combo.setToolTip('One plot per value of this column, side by side, each with its own '
                               'statistics (e.g. one per day)')
        # the facets as separate panels side by side, each with its own figure letter (user,
        # 2026-11-20: "side by side but still split"); add_data_plot(facet_panels=True)
        facet_panels_cb = QCheckBox('separate panels', more_row)
        facet_panels_cb.setToolTip('One panel per facet value, side by side in a row, each with its own '
                                   'letter, title and statistics, on one shared y axis range '
                                   '(a plot dropped with other files stays one panel)')
        where_edit = QLineEdit('', more_row)
        where_edit.setPlaceholderText("only rows where... e.g. day == 14")
        where_edit.setToolTip("Keep only the rows matching this condition (pandas query): day == 14, "
                              "sex == 'male', area > 100 and treatment == 'drug'")
        skip_spin = QSpinBox(more_row)
        skip_spin.setRange(-1, 10000)
        skip_spin.setValue(-1)
        skip_spin.setSpecialValueText('skip: auto')
        skip_spin.setPrefix('skip ')
        skip_spin.setToolTip('Lines above the table to skip (an instrument header, a title). '
                             '"auto" finds them.')
        for w in (facet_combo, facet_panels_cb, where_edit, skip_spin):
            more_lay.addWidget(w)
        grid.addWidget(more_row, 13, 1)
        # the animals, effect sizes, and the columns of survival / volcano / ROC plots
        from pyfigures.gui.plot_statistics_options import PlotStatisticsOptions
        stats_options = PlotStatisticsOptions(frame, kind_combo)
        grid.addWidget(stats_options, 14, 0, 1, 2)

        def _fill_columns(*_):
            table = csv_path + (('::' + sheet_combo.currentText()) if sheet_combo is not None
                                and sheet_combo.currentText() else '')
            try:
                from staplot.api import read_table
                from pyfigures.mcp_tools.content import table_factors
                df = read_table(table)
                factors = [f['column'] for f in table_factors(df)]
                numbers = [str(c) for c in df.columns if str(c) not in factors
                           and df[c].dtype.kind in 'if']
                every = [str(c) for c in df.columns]
            except Exception:
                factors, numbers, every = [], [], []
            for combo, first, items in ((x_combo, 'x: whole table', factors), (split_combo, 'split / colour: none',
                                                                                 factors),
                                        (value_combo, 'value: -', numbers), (facet_combo, 'facets: none', factors)):
                combo.blockSignals(True)
                combo.clear()
                combo.addItem(first)
                combo.addItems(items)
                combo.blockSignals(False)
            cols_row.setEnabled(bool(factors and numbers))
            stats_options.set_columns(every)
        _fill_columns()
        if sheet_combo is not None:
            sheet_combo.currentIndexChanged.connect(_fill_columns)

        def _chosen_columns():
            if x_combo.currentIndex() <= 0 or value_combo.currentIndex() <= 0:
                return None
            cols = [x_combo.currentText()]
            if split_combo.currentIndex() > 0:
                cols.append(split_combo.currentText())
            return cols + [value_combo.currentText()]

        def _chosen_table():
            out = {}
            if facet_combo.currentIndex() > 0:
                out['facet'] = facet_combo.currentText()
                if facet_panels_cb.isChecked():
                    out['facet_panels'] = True
            if where_edit.text().strip():
                out['where'] = where_edit.text().strip()
            if skip_spin.value() >= 0:
                out['skip_rows'] = skip_spin.value()
            return out

        def _chosen_layout():
            out = {}
            side = {1: 'left', 2: 'right'}.get(side_combo.currentIndex())
            if side:
                out['violin_side'] = side
            inner = {1: 'box', 2: 'none'}.get(inner_combo.currentIndex())
            if inner:
                out['violin_inner'] = inner
            return out

        cd = CustomDialog(
            title="Add data plot from a table",
            message=(f"{os.path.basename(csv_path)} — columns are groups (wide) or "
                     "'group,value' (long); 'grouped' and 'split_violin' need 'factorA,factorB,value'."),
            main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        if as_panel:
            # dropped with other files: the plot panel joins them, in the drop order and
            # the same row (user, 2026-11-18), instead of a row of its own
            from pyfigures.mcp_tools.content import (_table_path, _make_data_plot_script,
                                                     data_plot_stats_entry)
            table, bad = _table_path(csv_path, sheet_combo.currentText() if sheet_combo is not None else None)
            if bad:
                QMessageBox.warning(self, 'Not added', bad + '.')
                return None
            kind = kind_combo.currentText()
            more = stats_options.arguments()
            columns = more.pop('columns', None) or _chosen_columns()
            chosen = _chosen_table()
            if kind == 'auto':
                from pyfigures.mcp_tools.content import _auto_kind
                kind, why = _auto_kind(table, columns, chosen.get('where'), chosen.get('skip_rows'))
                if not kind:
                    QMessageBox.warning(self, 'Not added', f'No plot kind fits this table on its own: {why}.')
                    return None
            from pyfigures.mcp_tools.content import _plot_columns, _plot_where, _plot_facet
            columns, bad = _plot_columns(table, kind, columns, chosen.get('skip_rows'))
            where, bad2 = _plot_where(table, chosen.get('where'), chosen.get('skip_rows'))
            facets, bad3 = _plot_facet(table, {'facet': chosen.get('facet')}, {}, chosen.get('skip_rows'), where)
            if bad or bad2 or bad3:
                QMessageBox.warning(self, 'Not added', (bad or bad2 or bad3) + '.')
                return None
            layout = _chosen_layout()
            if more or kind in ('survival', 'volcano', 'roc'):
                from pyfigures.mcp_tools.content import _plot_layout, _plot_subject, _plot_table_error, _sel
                read = {'columns': columns, 'where': where, 'skip_rows': chosen.get('skip_rows')}
                subject = more.pop('subject', None)
                bad = _plot_subject(kind, columns) if subject else ''
                if not bad:
                    more, bad = _plot_layout(kind, table, more, **read)
                bad = bad or _plot_table_error(kind, table, _sel({**read, 'subject': subject}), more, facets.get('facet'))
                if bad:
                    QMessageBox.warning(self, 'Not added', bad + '.')
                    return None
                layout.update(more, **({'subject': subject} if subject else {}))
            if columns:
                layout['columns'] = columns
            if where:
                layout['where'] = where
            if chosen.get('skip_rows') is not None:
                layout['skip_rows'] = chosen['skip_rows']
            layout.update(facets)
            if not points_cb.isChecked():
                layout['show_points'] = False
            script = _make_data_plot_script(table, kind, error_combo.currentText(), annotate_cb.isChecked(),
                                            only_sig_cb.isChecked(), title_edit.text().strip(),
                                            ylabel_edit.text().strip(), '', stats_combo.currentText(),
                                            latex=latex_cb.isChecked(), layout=layout)
            # its text 7 pt on the printed page, whatever the panel's size (as add_data_plot)
            from pyfigures.mcp_tools.content import PLOT_TEXT_PT, PLOT_LINE_PT
            img2d = Image2D(custom_loading_script=script, publication_font_on_page=True,
                            publication_font_size=PLOT_TEXT_PT, publication_line_width=PLOT_LINE_PT)
            if annotate_cb.isChecked():
                entry, _note, _warn = data_plot_stats_entry(table, kind, only_sig_cb.isChecked(),
                                                            stats_combo.currentText(), columns=columns,
                                                            where=where, skip_rows=chosen.get('skip_rows'),
                                                            facet=facets.get('facet'),
                                                            **{k: layout.get(k) for k in ('subject', 'paired', 'control')})
                if entry:
                    # recorded once the panel is really added (the drop menu can still be
                    # cancelled); kept off the panel, whose attributes are saved
                    if not hasattr(self, '_pending_plot_stats'):
                        self._pending_plot_stats = {}
                    self._pending_plot_stats[id(img2d)] = (img2d, entry)
            return img2d

        from pyfigures.mcp_server import add_data_plot
        more = stats_options.arguments()
        chosen_columns = more.pop('columns', None) or _chosen_columns()
        self._run_mcp_mutation(
            add_data_plot,
            "Added a data-plot panel — drag it into place.",
            group_path=[],
            csv_path=csv_path,
            kind=kind_combo.currentText(),
            error=error_combo.currentText(),
            annotate_stats=annotate_cb.isChecked(),
            only_significant=only_sig_cb.isChecked(),
            stats_mode=stats_combo.currentText(),
            title=title_edit.text().strip(),
            ylabel=ylabel_edit.text().strip(),
            label=label_edit.text().strip() or None,
            latex=latex_cb.isChecked(),
            sheet=sheet_combo.currentText() if sheet_combo is not None else None,
            columns=chosen_columns,
            show_points=None if points_cb.isChecked() else False,
            **_chosen_layout(),
            **_chosen_table(),
            **more,
        )

    # ------------------------------------------------------------------
    # QC / journal tools — thin GUI wrappers over the (tested) MCP logic.
    # The current figure is saved to a temp .pyf, the pure-XML MCP function
    # runs on it, and (for mutating ops) the result is reloaded.
    # ------------------------------------------------------------------
    # Figure-level data the MCP tools keep in files beside the .pyf (caption,
    # statistics). The GUI hands MCP tools a temp copy of the figure, so these
    # must travel with that copy and any new ones must come back.
    _SIDECAR_EXTS = ('.caption.json', '.stats.json', '.alttext.json', '.sources.json', '.target.json')
    # the source snapshot describes the SAVED figure: it goes to the temp copy
    # (so MCP tools can report changes) but never comes back from it
    _SIDECAR_EXTS_BACK = ('.caption.json', '.stats.json', '.alttext.json', '.target.json')

    def _sidecar_base(self):
        """Path prefix (no extension) of the current figure's sidecars: beside
        the saved .pyf, or in a per-window stash while the figure is unsaved."""
        if self.current_file:
            return os.path.splitext(self.current_file)[0]
        stash = getattr(self, '_sidecar_stash_dir', None)
        if not stash or not os.path.isdir(stash):
            import tempfile
            stash = _temp_folders.make('pyf_sidecars_')
            self._sidecar_stash_dir = stash
        return os.path.join(stash, 'unsaved')

    def _copy_sidecars(self, src_base, dst_base, exts=None):
        """Copy the caption/stats/... sidecars from *src_base* to *dst_base*."""
        import shutil
        if not src_base or not dst_base:
            return
        if os.path.normcase(os.path.abspath(src_base)) == \
                os.path.normcase(os.path.abspath(dst_base)):
            return
        for ext in (exts or self._SIDECAR_EXTS):
            src = src_base + ext
            if os.path.isfile(src):
                try:
                    shutil.copy2(src, dst_base + ext)
                except OSError:
                    logger.error('could not copy sidecar ' + src + ':\n'
                                 + traceback.format_exc())
        if exts is None:
            # the LaTeX-typeset label maths kept next to the figure
            from batoolset.latex_tools import labels_dir_for
            src_dir = labels_dir_for(src_base + '.pyf')
            dst_dir = labels_dir_for(dst_base + '.pyf')
            if os.path.isdir(src_dir) and os.path.normcase(src_dir) != os.path.normcase(dst_dir):
                try:
                    shutil.copytree(src_dir, dst_dir, dirs_exist_ok=True)
                except OSError:
                    logger.error('could not copy the label maths ' + src_dir + ':\n'
                                 + traceback.format_exc())

    def _save_current_to_temp_pyf(self):
        """Save the current figure (plus its sidecars) to a fresh temp folder for
        an MCP tool. Temp folders are removed by _cleanup_qc_temp_dirs()."""
        import tempfile
        self._flush_pending_checkpoints()      # the tool gets the edit made just before
        self._cleanup_qc_temp_dirs()
        d = _temp_folders.make('pyf_qc_')
        self._qc_temp_dirs = getattr(self, '_qc_temp_dirs', []) + [d]
        p = os.path.join(d, 'current.pyf')
        self._save_state_to_file(p)
        self._copy_sidecars(self._sidecar_base(), os.path.splitext(p)[0])
        return p

    def _is_own_temp_copy(self, path):
        """*path* lies in a temp folder this window made for one of its actions."""
        try:
            p = os.path.normcase(os.path.abspath(str(path)))
        except (TypeError, ValueError):
            return False
        for d in getattr(self, '_qc_temp_dirs', []):
            root = os.path.normcase(os.path.abspath(d))
            if p.startswith(root + os.sep):
                return True
        return False

    def _adopt_sidecars_from(self, temp_pyf):
        """After an MCP mutation: bring the sidecars it wrote/updated back to the
        figure (saved file, or the unsaved-figure stash until the next Save)."""
        self._copy_sidecars(os.path.splitext(temp_pyf)[0], self._sidecar_base(),
                            self._SIDECAR_EXTS_BACK)

    def _discard_sidecar_stash(self):
        """Forget the caption/stats kept for an unsaved figure."""
        import shutil
        stash = getattr(self, '_sidecar_stash_dir', None)
        if stash:
            shutil.rmtree(stash, ignore_errors=True)
        self._sidecar_stash_dir = None

    def _cleanup_qc_temp_dirs(self):
        """Delete the temp folders created for earlier MCP calls. Called before
        each new call (the previous figure copy has been fully read by then) and
        on close."""
        import shutil
        for d in getattr(self, '_qc_temp_dirs', []):
            shutil.rmtree(d, ignore_errors=True)
        self._qc_temp_dirs = []

    def _show_report(self, title, text):
        """Show a read-only, scrollable text report in a modal dialog."""
        from pyfigures.gui.qc_reports import humanize
        text = humanize(str(text))      # panels by letter, no advice meant for the MCP server
        self._last_report = text
        frame = QFrame(self)
        lay = QVBoxLayout(frame)
        view = QTextBrowser(frame)
        view.setPlainText(text)
        view.setMinimumSize(420, 220)
        lay.addWidget(view)
        # auto_adjust: without it the dialog took 85 % of the screen
        dlg = CustomDialog(title=title, message="", main_widget=frame,
                           options=['Ok'], parent=self, auto_adjust=True)
        if hasattr(dlg, 'resize'):          # (tests stand in a bare object for the dialog)
            dlg.resize(min(720, max(480, int(self.width() * 0.6))), min(520, max(300, int(self.height() * 0.6))))
        dlg.exec_()

    def _run_busy(self, message, fn, *args, **kwargs):
        """fn(*args, **kwargs) in a worker thread while a busy bar shows: the QC
        tools can take a while (they read every source image) and the window
        looked hung. Exceptions are re-raised here."""
        import threading
        from qtpy.QtCore import QEventLoop
        box = {}

        def work():
            try:
                box['res'] = fn(*args, **kwargs)
            except BaseException as e:      # handed back to the GUI thread
                box['err'] = e
        worker = threading.Thread(target=work, daemon=True)
        busy = QProgressDialog(message, None, 0, 0, self)
        busy.setWindowTitle('Please wait')
        busy.setWindowModality(Qt.WindowModal)
        busy.setCancelButton(None)
        busy.setMinimumDuration(200)
        self._busy_dialog = busy
        worker.start()
        try:
            while worker.is_alive():
                QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
                worker.join(0.03)
        finally:
            busy.close()
            busy.deleteLater()
            self._busy_dialog = None
        if 'err' in box:
            raise box['err']
        return box.get('res')

    def share_figure_toggled(self, checked=None):
        """Tools > Share the open figure with the MCP server (CLI: --share):
        serve this window's figure for python -m pyfigures.assistant.live_mcp."""
        from pyfigures.assistant import launch
        if checked is None:
            checked = not launch.is_sharing(self)
        if not checked:
            launch.stop_live_session(self)
            self.share_figure_action.setChecked(False)
            self.statusBar().showMessage("The figure is no longer shared with the MCP server.", 5000)
            return False
        if not self._confirm_share_handover():
            self.share_figure_action.setChecked(False)
            return False
        try:
            # a plain window hands its figure over to one that can be shared
            win = launch.start_live_session(self).window
        except Exception as e:
            self.share_figure_action.setChecked(False)
            QMessageBox.warning(self, 'Share the figure', str(e))
            return False
        win.share_figure_action.setChecked(True)
        import json
        config = json.dumps({"mcpServers": {"pyfigures-live": launch.mcp_server_entry()}}, indent=2)
        box = QMessageBox(QMessageBox.Icon.Information, 'Share the figure',
                          "This window's figure is shared on this computer.\n\n"
                          "An AI app registered in Tools > MCP server… (Hermes, Claude, LM Studio…) "
                          "edits it through its 'pyfigures-live' server; ask it to use that one. "
                          "Another app: add the configuration below (Show Details). Edits appear "
                          "here with one undo step each; nothing is saved to disk until you save.",
                          QMessageBox.StandardButton.Ok, win)
        box.setDetailedText(config)
        box.exec()
        return win

    def _confirm_share_handover(self):
        """A plain window cannot be shared in place (a Qt window cannot change
        class): it reopens its figure, unsaved work and undo history in a new
        window. Ask first; True when the window can already be shared."""
        from pyfigures.assistant.partner_gui import PartnerGUI
        if isinstance(self, PartnerGUI):
            return True
        answer = QMessageBox.question(
            self, 'Share the figure',
            "To share it, PyFigures reopens this figure in a new window (with your "
            "unsaved changes and undo history) and closes this one.\n\nContinue?",
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Ok)
        return answer == QMessageBox.StandardButton.Ok

    def open_chat_sidebar(self):
        """Tools > Chat sidebar (CLI: --chat): dock qtpy_ai_sidecar, sharing
        the figure with it."""
        from pyfigures.assistant import launch, sidecar_available
        if not sidecar_available():
            # installed with PyFigures and bundled in the apps: only a broken or
            # hand-trimmed install gets here
            from pyfigures.gui.command_box import show_command
            show_command(self, 'Chat sidebar',
                         "The chat sidebar's package, qtpy-ai-sidecar, is missing from this "
                         "installation. Reinstall it with\n\n"
                         "    pip install -U qtpy-ai-sidecar\n\n"
                         "(\"Copy the command\" puts it on the clipboard; or download the "
                         "standalone app again), then choose this entry again. MCP clients "
                         "(Claude, LM Studio…) work without it: "
                         "Tools → Share the open figure with the MCP server.",
                         'pip install -U qtpy-ai-sidecar')
            return None
        if not launch.is_sharing(self) and not self._confirm_share_handover():
            return None
        try:
            dock = launch.attach_sidecar(self)
        except Exception as e:
            QMessageBox.warning(self, 'Chat sidebar', str(e))
            return None
        dock.parent().share_figure_action.setChecked(True)
        if getattr(dock, 'needs_model', False):
            # said only after the first message before ("the model did not launch")
            QMessageBox.information(dock.parent(), 'Chat sidebar: choose a model',
                                    "The chat has no model to talk to yet. Click its Model button:\n\n"
                                    "• On this computer: Set up automatically uses a model already "
                                    "there (LM Studio, Ollama), else asks before downloading one; or\n"
                                    "• LM Studio's or Ollama's server, when one is running; or\n"
                                    "• Online service: Mistral, OpenRouter, OpenAI, Anthropic... "
                                    "with your key.\n\nSending a first message offers the same. "
                                    "Help → Chat & MCP Tutorial walks you through it.")
        return dock

    @staticmethod
    def _replayable(path):
        """A procedure (.json), a chat log (.jsonl) or a chat debug zip (events.jsonl inside)."""
        from pyfigures.assistant import chat_replay as R
        try:
            if path.lower().endswith('.json'):
                R.load_procedure(path)
            else:
                R.load_steps(path)
            return True
        except Exception:
            logger.debug('ignored', exc_info=True)
        try:          # a zip of procedures (one per past chat)
            return path.lower().endswith('.zip') and bool(R.procedures_in_zip(path))
        except Exception:
            return False

    @staticmethod
    def _procedure_summary(path):
        """(one line per step, the steps that run Python) of a procedure file."""
        import json
        from pyfigures.assistant import chat_replay as R
        from pyfigures.recipe import _CODE_TOOLS
        try:
            steps = R.load_procedure(path)
        except Exception as e:
            return [f'(cannot read the steps: {e})'], []
        lines, code = [], []
        for n, s in enumerate(steps, 1):
            args = json.dumps(s.arguments, ensure_ascii=False, default=str)
            runs = s.tool in _CODE_TOOLS
            lines.append(f'{n}. {s.tool} {args[:120]}{"…" if len(args) > 120 else ""}'
                         + ('   ← runs Python code' if runs else ''))
            if runs:
                code.append(n)
        return lines, code

    def replay_drop(self, path, answer=None):
        """A dropped procedure: step through it (Replay a chat…) or run it all now; a
        dropped chat log / debug zip: Replay a chat… on it. *answer* (tests): 'step',
        'run' or 'cancel' instead of asking."""
        if path.lower().endswith('.zip'):
            from pyfigures.assistant import chat_replay as R
            try:
                R.load_steps(path)                    # a chat debug zip
            except ValueError:
                inside = R.procedures_in_zip(path)    # a zip of procedures: all listed in the dialog
                dialog = self.replay_chat_action(str(inside[0]))
                dialog.add_sources(inside)
                return dialog
        if not path.lower().endswith('.json'):
            # a chat: played back in the chat panel, request by request, with the model's
            # answers (the step table showed only calls, user 2026-11-13)
            return self.replay_chat_in_panel(path) or self.replay_chat_action(path)
        if answer is None:
            # what it would do is shown before it runs: "Run all now" ran a received file's
            # steps unseen, script steps included (review 2026-12-17)
            lines, code = self._procedure_summary(path)
            box = QMessageBox(self)
            box.setWindowTitle('Procedure dropped')
            box.setText(f'{os.path.basename(path)} is a procedure (steps saved from a chat).\n\n'
                        'Run all its steps on this figure now, or go through them one by one?'
                        + (f'\n\n{len(code)} step(s) run Python code on this computer: only run '
                           'it if you trust where it comes from.' if code else ''))
            box.setInformativeText('\n'.join(lines[:8]) + ('\n…' if len(lines) > 8 else ''))
            box.setDetailedText('\n'.join(lines))
            run = box.addButton('Run all now', QMessageBox.ButtonRole.AcceptRole)
            step = box.addButton('One by one…', QMessageBox.ButtonRole.ActionRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(step)
            box.exec()
            answer = 'run' if box.clickedButton() is run else 'step' if box.clickedButton() is step else 'cancel'
        if answer == 'run':
            return self.run_procedure_action(path)
        if answer == 'step':
            return self.replay_chat_action(path)
        return None

    def save_last_chat_procedure_action(self, path=None):
        """Tools > Save the last chat as a procedure…: the newest chat's edits, saved next
        to the figure by default (MCP save_chat_procedure). Returns the path, or None."""
        from pyfigures.assistant import chat_replay as R
        from qtpy.QtWidgets import QFileDialog
        chats = R.recent_chats(1)
        steps = R.procedure_steps(R.load_steps(chats[0])) if chats else []
        if not steps:
            QMessageBox.information(self, 'Save the last chat as a procedure',
                                    'The last chat changed nothing in a figure: no procedure to save.')
            return None
        if path is None:
            base = os.path.splitext(self.current_file)[0] if getattr(self, 'current_file', None) else 'figure'
            path, _ = QFileDialog.getSaveFileName(self, f'Save the {len(steps)} step(s) of the last chat',
                                                  base + '_procedure.json', 'PyFigures procedure (*.json)')
            if not path:
                return None
        R.save_procedure(steps, path, source=chats[0])
        self.statusBar().showMessage(f'{len(steps)} step(s) saved to {path}', 8000)
        return path

    def replay_chat_in_panel(self, path):
        """The chat log *path* replayed in the chat sidebar, turn by turn (the sidecar's
        Procedures > Replay a chat…). None when the chat sidebar cannot open."""
        dock = self.open_chat_sidebar()
        if dock is None or not hasattr(dock, 'procedure_action'):
            return None
        return dock.procedure_action('replay', path)

    def replay_chat_action(self, source=None):
        """Tools > Replay a chat…: a recorded chat's operations, step by step, on this
        figure (pyfigures.assistant.chat_replay). Returns the dialog (non-modal)."""
        from pyfigures.gui.replay_dialog import ReplayDialog
        dialog = ReplayDialog(self, source)
        self._replay_dialog = dialog
        dialog.show()
        return dialog

    def chat_video_action(self, chat=None):
        """Tools > Make a demo video from a chat…: part of a past chat filmed off-screen
        (pyfigures.assistant.chat_video). Returns the dialog (non-modal)."""
        from pyfigures.gui.chat_video_dialog import open_dialog
        self._chat_video_dialog = open_dialog(self, chat)
        return self._chat_video_dialog

    def run_procedure_action(self, path=None):
        """Tools > Run a procedure…: every step of a procedure file on this figure at once
        (MCP run_procedure; recipe procedure:). Returns (done, total, failed)."""
        from pyfigures.gui.replay_dialog import run_procedure_on_window
        from qtpy.QtWidgets import QFileDialog
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, 'Run a procedure on this figure', '',
                                                  'PyFigures procedure (*.json)')
            if not path:
                return None
        try:
            done, total, failed = run_procedure_on_window(self, path)
        except Exception as e:
            QMessageBox.warning(self, 'Run a procedure', f'Could not run it: {e}')
            return None
        if not done and not failed and total:
            return None                  # the person did not let the figure be shared
        self._last_procedure = (done, total, failed)
        text = f'{done} of {total} step(s) done.'
        if failed:
            text += '\n\nStopped at step {}: {}\n\nCtrl+Z undoes the steps done.'.format(*failed[0])
            QMessageBox.warning(self, 'Run a procedure', text)
        else:
            self.statusBar().showMessage(text, 8000)
        return done, total, failed

    def open_web_chat(self, use_web=True):
        """Tools > Chat in a web page (CLI: --web-chat): dock an online chat
        page that edits this figure through the same operations as the chat
        sidebar, run only when the user clicks Apply
        (pyfigures/gui/web_chat_panel.py)."""
        from pyfigures.assistant import launch
        from pyfigures.gui.web_chat_panel import accept_terms
        if getattr(self, 'web_chat_dock', None) is None and not accept_terms(self):
            return None            # the terms first: nothing is shared before they are accepted
        if not launch.is_sharing(self) and not self._confirm_share_handover():
            return None
        try:
            window = launch.start_live_session(self).window
        except Exception as e:
            QMessageBox.warning(self, 'Chat in a web page', str(e))
            return None
        window.share_figure_action.setChecked(True)
        from pyfigures.gui.web_chat_panel import attach
        return attach(window, use_web=use_web)

    def mcp_history_dialog(self):
        """Show the MCP calls logged for the saved figure, with an 'Undo last
        MCP change' button (pyfigures/history.py — same as the list_history /
        undo_last tools and python -m pyfigures.history)."""
        from pyfigures import history
        path = getattr(self, 'current_file', None)
        if not path or not os.path.isfile(path):
            QMessageBox.information(self, 'MCP call history',
                                    'Save or open a figure first: the history is kept beside the file.')
            return
        frame = QFrame(self)
        lay = QVBoxLayout(frame)
        view = QTextBrowser(frame)
        view.setPlainText(history.describe(path, last=200))
        view.setMinimumSize(640, 420)
        lay.addWidget(view)
        dlg = CustomDialog(title='MCP call history', message=os.path.basename(path),
                           main_widget=frame, options=['Undo last MCP change', 'Close'], parent=self)
        dlg.exec_()
        if getattr(dlg, 'selected_option', None) == 'Undo last MCP change':
            self.undo_last_mcp_change()

    def undo_last_mcp_change(self, force=False):
        """Undo the last change the MCP server made to the saved figure and
        reload it. Unsaved edits in the window are not touched without asking."""
        from pyfigures import history
        path = getattr(self, 'current_file', None)
        if not path or not os.path.isfile(path):
            return None
        if getattr(self, '_dirty', False):
            QMessageBox.warning(self, 'Unsaved changes',
                                'Save or discard the changes in the window first: the undo '
                                'restores the file as the MCP server left it before its last change.')
            return None
        res = history.undo_last(path, 1, force)
        if res.startswith('ERROR') and 'would delete the figure file' in res:
            # the call that created the open figure: never delete it from here
            QMessageBox.information(self, 'Nothing undone',
                                    'The last MCP change created this figure: there is nothing '
                                    'earlier to go back to.')
            return res
        if res.startswith('ERROR') and 'force=True' in res and not force:
            answer = QMessageBox.question(
                self, 'Undo anyway?',
                res[len('ERROR: '):].replace('Pass force=True to restore', 'Restore')
                + '?', QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return res
            return self.undo_last_mcp_change(force=True)
        if res.startswith('ERROR'):
            QMessageBox.warning(self, 'Nothing undone', res)
            return res
        with self._missing_images_told_later():
            opened = self.reload_state(path, append=False) is not False
        if not opened:
            # No to the script question: the file went back, the window did not
            self._mark_dirty()
            self.statusBar().showMessage('The file was restored but not reopened: this window still '
                                         'shows the figure as it was before the undo.')
            return res
        self._cancel_lazy_loading()
        self._become_figure(path)              # Ctrl+Z starts here: it brought the undone change back
        self._tell_missing_images_now()
        self.statusBar().showMessage(res)
        return res

    def _run_mcp_mutation(self, func, success_msg, **kwargs):
        """Run a mutating MCP function on a temp copy, then reload the result."""
        try:
            p = self._save_current_to_temp_pyf()
            res = func(p, **kwargs)
            if isinstance(res, str) and res.startswith('ERROR'):
                QMessageBox.warning(self, 'Could not apply', res)
                return
            self._adopt_sidecars_from(p)
            self.reload_state(p, append=False)
            if self.auto_lettering_checkbox.isChecked():
                # panels the tool added (Insert → Channel split…) got no letter
                # although automatic lettering was ticked: as after a drop
                self.update_letters()
                self.paint.EZFIG_panel.update()
            self.paint.EZFIG_panel.undo_redo_save_required.emit()
            self.statusBar().showMessage(success_msg)
            # done, but the tool has a remark (e.g. a zoom inset hiding its box)
            notes = [ln[len('WARNING: '):] for ln in str(res).splitlines()
                     if ln.startswith('WARNING: ')] if isinstance(res, str) else []
            if notes:
                QMessageBox.information(self, 'Done, with a remark', '\n\n'.join(notes))
        except Exception:
            logger.error('QC action failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Action failed',
                                'The operation failed (see log).')

    def audit_figure_report(self):
        from pyfigures.mcp_server import audit_figure
        try:
            p = self._save_current_to_temp_pyf()
            from pyfigures.gui.qc_reports import audit_report
            raw = self._run_busy('Auditing the figure…', audit_figure, p)
            self._show_report("Figure audit", audit_report(raw))
        except Exception:
            logger.error('audit failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Audit failed', 'Could not audit (see log).')

    def check_journal_compliance_report(self):
        from pyfigures.mcp_server import check_journal_compliance
        dlg = _JournalDialog(self)
        cd = CustomDialog(title="Check journal compliance",
                          message="Choose the target journal / width.",
                          main_widget=dlg, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        try:
            kwargs = dlg.values()
        except ValueError as e:
            QMessageBox.warning(self, 'Invalid input', str(e))
            return
        try:
            p = self._save_current_to_temp_pyf()
            self._show_report("Journal compliance",
                              self._run_busy('Checking the journal rules…', check_journal_compliance,
                                             p, **kwargs))
        except Exception:
            logger.error('compliance failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Check failed', 'Could not check (see log).')

    def check_resolution_report(self):
        from pyfigures.mcp_server import check_resolution
        dlg = _JournalDialog(self)
        cd = CustomDialog(title="Check print resolution",
                          message="Choose the target journal / width.",
                          main_widget=dlg, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        try:
            v = dlg.values()
        except ValueError as e:
            QMessageBox.warning(self, 'Invalid input', str(e))
            return
        res_kwargs = {k: v[k] for k in ('journal', 'column', 'width_mm', 'min_dpi')
                      if k in v}
        try:
            p = self._save_current_to_temp_pyf()
            self._show_report("Print resolution",
                              self._run_busy('Checking the print resolution…', check_resolution,
                                             p, **res_kwargs))
        except Exception:
            logger.error('resolution failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Check failed', 'Could not check (see log).')

    def apply_journal_guidelines_action(self):
        from pyfigures.mcp_server import apply_journal_guidelines
        dlg = _JournalDialog(self, with_apply_options=True)
        cd = CustomDialog(title="Apply journal guidelines",
                          message="This resizes the figure and adjusts fonts / "
                                  "labels to the journal's rules.",
                          main_widget=dlg, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        try:
            v = dlg.values()
        except ValueError as e:
            QMessageBox.warning(self, 'Invalid input', str(e))
            return
        kwargs = {k: v[k] for k in ('journal', 'column', 'width_mm',
                                    'add_panel_labels', 'fit_height') if k in v}
        from pyfigures.mcp_tools.core import _journal_text_rules
        limits = _journal_text_rules(v.get('journal')).get('text')
        if not limits or v.get('min_font_pt') != limits[0]:       # changed by the user
            kwargs['min_font_pt'] = v.get('min_font_pt', 7.0)
        self._run_mcp_mutation(apply_journal_guidelines,
                               "Applied journal guidelines.", **kwargs)

    def enforce_min_font_action(self):
        val, ok = QInputDialog.getDouble(
            self, "Enforce minimum font size",
            "Raise every font below this size (pt):", 7.0, 1.0, 72.0, 1)
        if not ok:
            return
        from pyfigures.mcp_server import enforce_min_font_size
        self._run_mcp_mutation(enforce_min_font_size,
                               f"Enforced minimum font size of {val} pt.",
                               min_pt=val)

    def add_scale_bar_all(self):
        from pyfigures.mcp_server import set_scale_bar_all
        dlg = _ScaleBarAllDialog(self)
        cd = CustomDialog(title="Add scale bar to all panels",
                          message="Add/update a scale bar on every panel.",
                          main_widget=dlg, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        try:
            kwargs = dlg.values()
        except ValueError as e:
            QMessageBox.warning(self, 'Invalid input', str(e))
            return
        self._run_mcp_mutation(set_scale_bar_all,
                               "Added a scale bar to all panels.", **kwargs)

    def remap_paths_action(self, old_prefix=""):
        from pyfigures.mcp_server import remap_paths
        dlg = _RemapPathsDialog(self, old_prefix=old_prefix or "")
        cd = CustomDialog(title="Remap image paths",
                          message="Rewrite a path prefix on every image filename.",
                          main_widget=dlg, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        try:
            kwargs = dlg.values()
        except ValueError as e:
            QMessageBox.warning(self, 'Invalid input', str(e))
            return

        def run(pyf_path, **kw):
            res = remap_paths(pyf_path, **kw)
            if res.startswith('Changed 0 '):
                return ("ERROR: no image path starts with this folder, so nothing was changed. "
                        f"Check the old folder:\n{kw.get('old_prefix')}")
            return res
        self._run_mcp_mutation(run, "Remapped image paths.", **kwargs)

    # --- MCP-parity actions (integrity / ledger / caption / print / fonts) ---
    def check_integrity_action(self):
        """Screen panels for duplicated / cloned images (MCP: check_image_integrity)."""
        from pyfigures.mcp_server import check_image_integrity
        try:
            p = self._save_current_to_temp_pyf()
            self.statusBar().showMessage('Checking image integrity, please wait...')
            QApplication.setOverrideCursor(Qt.WaitCursor)
            res = self._run_busy('Checking image integrity (every panel is compared)…',
                                 check_image_integrity, p)
        except Exception:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            logger.error('integrity check failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Check failed', 'Could not run the integrity check (see log).')
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().clearMessage()
        from pyfigures.gui.qc_reports import integrity_report
        self._show_report('Image integrity', integrity_report(res))

    def check_scale_consistency_action(self):
        """Flag panels whose displayed physical scale is inconsistent
        (MCP: check_scale_consistency)."""
        from pyfigures.mcp_server import check_scale_consistency
        import json
        try:
            p = self._save_current_to_temp_pyf()
            raw = self._run_busy('Checking the scale bars…', check_scale_consistency, p)
        except Exception:
            logger.error('scale consistency check failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Check failed',
                                'Could not run the scale-consistency check (see log).')
            return
        if raw.startswith('ERROR') or raw.startswith('No raster'):
            self._show_report('Scale-bar consistency', raw)
            return
        d = json.loads(raw)
        lines = [d.get('summary') or d.get('note', ''), '']
        ref = d.get('reference_scale')
        if ref:
            lines.append(f"Reference displayed scale: {ref:.4g} units / on-figure pixel "
                         f"(median)")
            lines.append('')
        for pnl in d.get('panels', []):
            flag = 'ok  ' if pnl['consistent'] else 'FAIL'
            rec = pnl.get('recommended_display_w')
            rec_s = f"  → resize to ~{rec:g}px wide to match" if rec else ""
            lines.append(f"  [{flag}] {pnl['label']} ({pnl['filename']}): "
                         f"scale={pnl['displayed_scale']:.4g}, "
                         f"{pnl['deviation_pct']:g}% from reference{rec_s}")
        missing = d.get('missing_scale', [])
        if missing:
            lines.append('')
            lines.append('No pixel size set (not checked):')
            for m in missing:
                who = m['filename'] if isinstance(m, dict) else m
                lines.append(f"  - {who}")
        self._show_report('Scale-bar consistency', "\n".join(lines))

    def check_text_consistency_action(self):
        """Letters alike, scale-bar labels alike, other texts alike, the non-letter texts in one font
        (MCP: check_text_consistency; recipe checks: "text")."""
        from pyfigures.mcp_server import check_text_consistency
        import json
        try:
            p = self._save_current_to_temp_pyf()
            raw = self._run_busy('Checking the texts…', check_text_consistency, p)
        except Exception:
            logger.error('text consistency check failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Check failed', 'Could not run the text-consistency check (see log).')
            return
        if raw.startswith('ERROR'):
            self._show_report('Text consistency', raw)
            return
        d = json.loads(raw)
        lines = [d['summary'], '']
        for kind, info in d.get('kinds', {}).items():
            s = info['style']
            look = ', '.join(x for x in (s.get('font'), f"{s['size']:g} pt" if s.get('size') else None,
                                        'bold' if s.get('bold') else None, 'italic' if s.get('italic') else None) if x)
            lines.append(f"  {kind} ({info['count']}): {look}")
        if d.get('issues'):
            lines.append('')
            for issue in d['issues']:
                lines.append(f"[FAIL] {issue['kind']}, {issue['property']}"
                             + (f" (most: {issue['most_have']})" if 'most_have' in issue else '') + ':')
                lines.extend(f"    - {x}" for x in issue['differ'])
        self._show_report('Text consistency', "\n".join(lines))

    def figure_review_action(self):
        """Run all mechanical QC checks and list the reviewer questions
        (MCP: figure_review_brief)."""
        from pyfigures.mcp_server import figure_review_brief
        import json
        try:
            p = self._save_current_to_temp_pyf()
            self.statusBar().showMessage('Running pre-submission checks, please wait...')
            QApplication.setOverrideCursor(Qt.WaitCursor)
            raw = self._run_busy('Running every check (this reads all the source images)…',
                                 figure_review_brief, p)
        except Exception:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            logger.error('figure review failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Review failed',
                                'Could not run the review (see log).')
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().clearMessage()
        if raw.startswith('ERROR'):
            self._show_report('Pre-submission review', raw)
            return
        d = json.loads(raw)
        lines = [f"Pre-submission review — {d['figure']}", ""]
        lines.append(f"Caption: {'present' if d['caption_present'] else 'MISSING'}")
        lines.append("")
        lines.append("── Mechanical checks ──")
        for name, val in d['mechanical_checks'].items():
            if isinstance(val, dict):
                summary = val.get('summary') or val.get('note') or ''
                if not summary:
                    # concise fallback from common keys
                    if 'panels_missing_scale_bar' in val:
                        summary = (f"{val.get('n_panels', '?')} panels, "
                                   f"{len(val.get('panels_missing_scale_bar', []))} without a scale bar")
                    elif 'inconsistent_count' in val:
                        summary = f"{val.get('inconsistent_count', 0)} scale-inconsistent panel(s)"
                lines.append(f"  • {name}: {summary}")
            else:
                lines.append(f"  • {name}: {str(val)[:120]}")
        lines.append("")
        lines.append("── Reviewer questions (judge visually) ──")
        for i, q in enumerate(d['visual_rubric'], 1):
            lines.append(f"  {i}. {q}")
        lines.append("")
        lines.append("Tip: also view the figure under colour-blindness "
                     "(QC → Preview figure under colour-blindness…).")
        self._show_report('Pre-submission review', "\n".join(lines))

    def adjustment_ledger_action(self):
        """Show the image-adjustment provenance ledger (MCP: export_adjustment_ledger)."""
        from pyfigures.mcp_server import export_adjustment_ledger
        try:
            p = self._save_current_to_temp_pyf()
            from pyfigures.gui.qc_reports import ledger_report
            raw = self._run_busy('Collecting the image adjustments…', export_adjustment_ledger, p)
            self._show_report('Adjustment provenance ledger', ledger_report(raw))
        except Exception:
            logger.error('adjustment ledger failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Failed', 'Could not build the ledger (see log).')

    def figure_caption_action(self):
        """Edit the figure caption / legend, stored beside the .pyf (MCP:
        set_figure_caption)."""
        from pyfigures.mcp_server import set_figure_caption, get_figure_caption
        if not self.current_file:
            QMessageBox.information(
                self, 'Save the figure first',
                'Save the figure to a .pyf first — the caption is stored in a '
                'sidecar file beside it.')
            return
        cur_title = cur_caption = ''
        try:
            import json
            res = get_figure_caption(self.current_file)
            if not res.startswith('No figure caption'):
                d = json.loads(res)
                cur_title = d.get('title') or ''
                cur_caption = d.get('caption') or ''
        except Exception:
            logger.debug('ignored', exc_info=True)
        # formatted (bold, italics…) in the poster's rich-text editor: it was
        # two plain text boxes
        from pyfigures.gui.caption_dialog import CaptionDialog
        from pyfigures.mcp_tools.overlays import _read_caption_markdown, _caption_field
        from pyfigures.stats_legend import statistics_text
        path = self.current_file
        dlg = CaptionDialog(self, cur_title, cur_caption, _read_caption_markdown(path),
                            statistics=lambda: statistics_text(path),
                            stored_statistics=_caption_field(path, 'statistics'))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        v = dlg.values()
        try:
            set_figure_caption(self.current_file, v["caption"], title=v["title"] or None,
                               caption_markdown=v["caption_markdown"])
            if v.get("statistics"):
                from pyfigures.mcp_tools.overlays import _remember_statistics
                _remember_statistics(self.current_file, v["statistics"])
        except Exception:
            logger.error('set caption failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Failed', 'Could not save the caption (see log).')
            return
        self.statusBar().showMessage('Figure caption saved beside the .pyf.')

    def export_print_ready_action(self):
        """Export a high-DPI CMYK/RGB TIFF for print (MCP: export_print_ready)."""
        from pyfigures.mcp_server import export_print_ready
        if not self.paint.EZFIG_panel.shapes_to_draw:
            QMessageBox.information(self, 'Nothing to export', 'Add some panels first.')
            return
        mode, ok = QInputDialog.getItem(self, 'Print-ready TIFF', 'Colour mode:',
                                        ['cmyk', 'rgb'], 0, False)
        if not ok:
            return
        dpi, ok = QInputDialog.getInt(self, 'Print-ready TIFF', 'Resolution (DPI):',
                                      300, 100, 1200, 50)
        if not ok:
            return
        output_file = saveFileDialog(parent_window=self,
                                     extensions="TIFF (*.tif *.tiff);;All Files (*)",
                                     default_ext='.tif')
        if not output_file:
            return
        self.statusBar().showMessage('Exporting print-ready TIFF, please wait...')
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            p = self._save_current_to_temp_pyf()
            res = export_print_ready(p, output_file, color_mode=mode, dpi=dpi)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            QMessageBox.warning(self, 'Export failed', 'Could not export:\n' + str(e))
            return
        QApplication.restoreOverrideCursor()
        if isinstance(res, str) and res.startswith('ERROR'):
            self.statusBar().clearMessage()
            QMessageBox.warning(self, 'Export failed', res)
            return
        self.statusBar().showMessage(f'Exported {mode.upper()} TIFF at {dpi} DPI')
        QMessageBox.information(self, 'Print-ready TIFF exported',
                               f'Wrote {os.path.basename(output_file)}  ({mode.upper()}, {dpi} DPI).')

    def fonts_report_action(self):
        """Show the portable-font situation and whether the fonts the figure
        uses are installed, with alternatives (MCP: list_fonts)."""
        try:
            from pyfigures.gui.portable_fonts import register_portable_fonts, font_report
            from pyfigures.gui.qc_reports import fonts_report
            register_portable_fonts(QApplication.instance())
            used = []
            if self.paint.EZFIG_panel.shapes_to_draw:
                from pyfigures.mcp_tools.core import _load, _text_families
                used = _text_families(_load(self._save_current_to_temp_pyf())[1])
            self._show_report('Fonts (portable / Helvetica)', fonts_report(font_report(resolve=used)))
        except Exception:
            logger.error('fonts report failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Failed', 'Could not read the fonts (see log).')

    def preview_color_blindness(self):
        """Render the current figure and show it simulated for a chosen
        colour-vision deficiency (pairs with the pixel colour-blind assistant)."""
        panel = self.paint.EZFIG_panel
        if not panel.shapes_to_draw:
            QMessageBox.information(self, 'Nothing to preview',
                                    'Add some panels to the figure first.')
            return
        from pyfigures.cvd import TYPES, simulate_array
        typ, ok = QInputDialog.getItem(
            self, 'Colour-blindness preview', 'Simulate colour vision:',
            list(TYPES), 1, False)
        if not ok:
            return
        import tempfile
        import numpy as np
        from qtpy.QtCore import Qt
        from qtpy.QtGui import QPixmap, QImage
        from qtpy.QtWidgets import QLabel

        tmp = os.path.join(_temp_folders.make('pyf_cvd_'), 'fig.png')
        old_get_dpi = panel.get_dpi
        panel.get_dpi = (lambda _d=150: _d)     # avoid the interactive DPI dialog
        try:
            panel.update_size()
            panel.save(tmp)
        except Exception:
            logger.error('CVD render failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Preview failed',
                                'Could not render the figure (see log).')
            return
        finally:
            panel.get_dpi = old_get_dpi

        try:
            from PIL import Image as PILImage
            im = PILImage.open(tmp).convert('RGBA')
            sim = np.ascontiguousarray(simulate_array(np.asarray(im), typ))
            h, w = sim.shape[:2]
            qimg = QImage(sim.tobytes(), w, h, 4 * w, QImage.Format_RGBA8888)
            pix = QPixmap.fromImage(qimg)
        except Exception:
            logger.error('CVD simulation failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Preview failed',
                                'Could not simulate colour blindness (see log).')
            return

        frame = QFrame(self)
        lay = QVBoxLayout(frame)
        lbl = QLabel(frame)
        lbl.setPixmap(pix.scaled(900, 900, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        lay.addWidget(lbl)
        dlg = CustomDialog(title=f'{typ} preview',
                           message='How the figure looks with this colour-vision '
                                   'deficiency.',
                           main_widget=frame, options=['Ok'], parent=self)
        dlg.exec_()

    def _bind_label_maths(self, pyf_path):
        """Label maths typeset by LaTeX is looked up (and kept) next to the
        figure first (batoolset.latex_tools): it travels with the figure."""
        try:
            from batoolset.latex_tools import bind_figure
            bind_figure(pyf_path if isinstance(pyf_path, str) and pyf_path.lower().endswith('.pyf')
                        and os.path.isfile(pyf_path) else None)
        except Exception:
            logger.debug('ignored', exc_info=True)

    def _restore_lettering(self, gui_params=None):
        """After opening a figure: its own lettering (first letter and on/off),
        not the toolbar's defaults (which re-lettered every opened figure "a,
        b…", and lettered figures built without letters). Saved with the
        figure since 2026-10; for older files (and figures written by recipes
        or the MCP server) it is read from the letters the panels carry."""
        first = getattr(gui_params, 'first_letter', None) if gui_params is not None else None
        auto = getattr(gui_params, 'auto_lettering', None) if gui_params is not None else None
        # one letter per row outside the rows, or one per panel (row_letters.py)
        canvas = self.paint.EZFIG_panel
        canvas.letter_layout = _row_letters.normalise_layout(getattr(gui_params, 'letter_layout', None))
        canvas.row_letter_align = _row_letters.normalise_align(getattr(gui_params, 'row_letter_align', None))
        if canvas.letter_layout == 'row' and auto is None:
            auto = True                  # (the panels carry no letter to read it from)
        if first is None or auto is None:
            try:
                _, images = self.paint.EZFIG_panel.get_full_list_ofimages2D_for_consolidation(
                    exclude_images_without_filename=False, include_insets=False)
            except Exception:
                images = []
            images = [im for im in images if not getattr(im, 'isText', False)]
            letters = [a.getPlainText().strip() for im in images for a in (im.annotations or [])
                       if isinstance(a, TAText2D) and a.is_letter]
            letters = [l for l in letters if len(l) == 1 and l.isalpha()]
            if images:
                if auto is None:
                    auto = bool(letters)
                if first is None and letters:
                    first = min(letters)
        self.letter_line_edit.blockSignals(True)
        self.auto_lettering_checkbox.blockSignals(True)
        try:
            if first:
                self.letter_line_edit.setText(str(first)[:1])
            if auto is not None:
                self.auto_lettering_checkbox.setChecked(bool(auto))
        finally:
            self.letter_line_edit.blockSignals(False)
            self.auto_lettering_checkbox.blockSignals(False)

    def update_letters(self):
        letter = self.letter_line_edit.text()
        shall_add_letter = self.auto_lettering_checkbox.isChecked() and letter
        # one letter per row, outside on the left (row_letters.py): drawn by
        # the canvas, the panels carry none
        canvas = self.paint.EZFIG_panel
        per_row = _row_letters.normalise_layout(getattr(canvas, 'letter_layout', None)) == 'row'
        canvas.row_letters = {'font': self.serializable_font, 'first': letter} \
            if (shall_add_letter and per_row) else None
        if per_row:
            shall_add_letter = False
        # TODO prevent dupes and see why it does not get the virtual ones
        _, all_images = self.paint.EZFIG_panel.get_full_list_ofimages2D_for_consolidation(
            exclude_images_without_filename=False, include_insets=False)
        # maybe need further remove the other stuff

        # Try to edit all the elements by adding a letter to them before updating them -−> TODO
        lettered = []
        for elm in all_images:
            # list all image except insets
            # and add to each of them a letter --> should be easy in fact
            # TODO --> A FAIRE
            if elm.isText:  # do not label text labels
                continue
            # as in recipes and the MCP server (_finalize_draft): a montage is ONE
            # figure panel (lettered on its first frame; each channel-split panel
            # has its own letter), and a LUT calibration bar belongs to the panel
            # next to it (opening a recipe figure used to re-letter every frame)
            from pyfigures.mcp_tools.stacks import shares_first_letter
            script = str(getattr(elm, 'custom_loading_script', '') or '')
            if shares_first_letter(getattr(elm, 'user_comments', '')) or 'ColorbarBase(' in script:
                if elm.annotations:
                    for l in [l for l in elm.annotations if isinstance(l, TAText2D) and l.is_letter]:
                        elm.annotations.remove(l)
                continue
            lettered.append(elm)
        colours = self._figure_letter_colours(lettered) if shall_add_letter else {}
        for elm in lettered:
            # reuse the existing letter annotation when possible: recreating a
            # QTextDocument-backed TAText2D per image on every refresh is expensive
            existing = None
            if elm.annotations:
                letters_found = [l for l in elm.annotations if isinstance(l, TAText2D) and l.is_letter]
                if shall_add_letter and letters_found:
                    existing = letters_found[0]
                for l in letters_found:
                    if l is not existing:
                        elm.annotations.remove(l)
            if shall_add_letter:
                fg = colours.get(id(elm))
                html = self.serializable_font.get_letter_html(letter, foreground=fg)
                if existing is not None:
                    # update in place, and only touch the document if something changed
                    if getattr(existing, '_letter_source_html', None) != html:
                        existing.setText(html)
                        existing._letter_source_html = html
                    existing.fill_color = self.serializable_font.background
                    placement = self.serializable_font.placement
                    if placement is not None and existing.placement is not placement:
                        existing.placement = placement if isinstance(placement, Position) else Position(placement)
                else:
                    txt_to_add = self.serializable_font.get_TaText2D_with_font(letter, foreground=fg)
                    txt_to_add._letter_source_html = html
                    elm.annotations.insert(0, txt_to_add)
                letter = increment_letter(letter)

    def _letter_colour_override(self, elm):
        """Black letters on chart panels (matplotlib figures / SVGs have a white
        background) when the figure's letter colour is light — otherwise a white
        letter is invisible on a data plot. On a micrograph the colour follows
        the corner the letter sits on, as for the MCP tools / recipes: black on
        a bright corner (bright field), white on a dark one (fluorescence, where
        a black letter is invisible). None = use the figure font colour, as
        when the letters have a background box."""
        fg = getattr(self.serializable_font, 'foreground', None)
        if fg is None:
            return None
        if getattr(self.serializable_font, 'background', None) is not None:
            # the letter sits on its own box (white by default): it must contrast
            # with the box, not the image — white was chosen for a dark corner
            # and drawn on the white box, so letters vanished
            return None
        rgb = int(fg) & 0xFFFFFF
        luminance = (0.299 * ((rgb >> 16) & 0xFF) + 0.587 * ((rgb >> 8) & 0xFF)
                     + 0.114 * (rgb & 0xFF))
        light = luminance >= 160
        bright = EZFIG_GUI._letter_corner_brightness(self, elm)
        if bright is None:
            return None
        if light and bright > 0.6:
            return 0x000000
        if not light and bright < 0.4:
            return 0xFFFFFF
        return None

    def _letter_corner_brightness(self, elm):
        """Brightness (0 dark … 1 bright) under the letter of *elm*: 1 for a
        chart (matplotlib figure / SVG on white), the image corner for a
        micrograph (read once per file and cached), None when unknown (merges
        and scripted panels, URLs)."""
        from qtpy.QtSvg import QSvgRenderer
        img = getattr(elm, 'img', None)
        if isinstance(img, plt.Figure):
            # figures that show image data (channel merge, flip) are dark-friendly
            is_chart = not getattr(img, '_pyfigures_image_panel', False)
        else:
            is_chart = isinstance(getattr(elm, 'renderer', None), QSvgRenderer) \
                and not isinstance(img, np.ndarray)
        if is_chart:
            return 1.0
        fn = getattr(elm, 'filename', None)
        placement = getattr(self.serializable_font, 'placement', None)
        if isinstance(placement, Position):
            placement = ' '.join(placement.get_position())
        script = getattr(elm, 'custom_loading_script', None)
        if script:
            try:
                from pyfigures.mcp_tools.core import script_corner_brightness
                return script_corner_brightness(script, str(placement or 'top left'))
            except Exception:
                return None
        if not isinstance(fn, str):
            return None
        try:
            from pyfigures.mcp_tools.core import corner_brightness
            return corner_brightness(fn, str(placement or 'top left'),
                                     (elm.crop_left, elm.crop_right, elm.crop_top, elm.crop_bottom),
                                     getattr(elm, 'LUTs', None))
        except Exception:
            return None

    def _figure_letter_colours(self, panels):
        """{id(panel): 0xRRGGBB or None} for the panels about to get a letter.
        Letters without a box in black or white follow one colour for the
        figure, switched only where it would vanish (core.letter_colours);
        a coloured font or letters on a box keep the font colour (None)."""
        font = self.serializable_font
        fg = getattr(font, 'foreground', None)
        auto = getattr(font, 'background', None) is None and fg is not None \
            and int(fg) & 0xFFFFFF in (0x000000, 0xFFFFFF)
        if not auto or not panels:
            return {}
        from pyfigures.mcp_tools.core import letter_colours
        colours = letter_colours([self._letter_corner_brightness(p) for p in panels])
        return {id(p): c for p, c in zip(panels, colours)}

    # def remove_all_annotations(self):
    #     print('remove all annotations called')
    #     self.paint.EZFIG_panel.remove_all_annotations()

    def force_silent_spinner_update_in_parent(self, value):
        try:
            self.main_space_spinner.blockSignals(True)
            self.main_space_spinner.setValue(value)
            self.main_space_spinner.blockSignals(False)
        except Exception:
            logger.debug('ignored', exc_info=True)

    def force_update_store(self):
        # print('STORE CONTENT NEEDS BE UPDATED -> ACTION REQUIRED')
        # TODO --> do the list of all images and delete all the ones that are no longer in the store after that
        full_list_of_filenames_to_consolidate, _ = self.paint.EZFIG_panel.get_full_list_ofimages2D_for_consolidation(stuff_to_consolidate=None)
        ImageCentralStore.clean(full_list_of_filenames_to_consolidate)


    def text_style_action(self):
        """Annotations → Text style…: restyle letters / labels / label rows /
        scale-bar legends at once (MCP: restyle_texts). Panel letters had
        such controls, other texts did not."""
        from qtpy.QtGui import QFont
        from qtpy.QtWidgets import QFontComboBox
        frame = QFrame(self)
        grid = QGridLayout(frame)
        target = QComboBox(frame)
        for text, key in (("Labels on the panels (not the letters)", "texts"),
                          ("Panel letters (A, B, C…)", "letters"),
                          ("Label rows / columns beside the panels", "label_rows"),
                          ("Scale-bar legends", "scale_bars"),
                          ("All of them", "all")):
            target.addItem(text, key)
        grid.addWidget(QLabel("Texts:", frame), 0, 0)
        grid.addWidget(target, 0, 1)
        family_check = QCheckBox("Font:", frame)
        family = QFontComboBox(frame)
        family.setCurrentFont(QFont("Arial"))
        grid.addWidget(family_check, 1, 0)
        grid.addWidget(family, 1, 1)
        size_check = QCheckBox("Size (pt):", frame)
        size = QDoubleSpinBox(frame)
        size.setRange(4, 72)
        size.setValue(8)
        grid.addWidget(size_check, 2, 0)
        grid.addWidget(size, 2, 1)
        colour_check = QCheckBox("Colour:", frame)
        colour = QComboBox(frame)
        colour.addItems(["white", "black", "yellow", "red", "green", "cyan", "magenta"])
        grid.addWidget(colour_check, 3, 0)
        grid.addWidget(colour, 3, 1)
        bold = QComboBox(frame)
        bold.addItems(["(unchanged)", "bold", "not bold"])
        italic = QComboBox(frame)
        italic.addItems(["(unchanged)", "italic", "not italic"])
        grid.addWidget(QLabel("Bold:", frame), 4, 0)
        grid.addWidget(bold, 4, 1)
        grid.addWidget(QLabel("Italic:", frame), 5, 0)
        grid.addWidget(italic, 5, 1)
        grid.addWidget(QLabel("<i>Only the ticked / chosen properties change; each text keeps its "
                              "words and the rest of its formatting.</i>", frame), 6, 0, 1, 2)
        # a value edited means the user wants it
        family.currentFontChanged.connect(lambda _f: family_check.setChecked(True))
        size.valueChanged.connect(lambda _v: size_check.setChecked(True))
        colour.currentIndexChanged.connect(lambda _i: colour_check.setChecked(True))
        self._text_style_widgets = dict(target=target, family_check=family_check, family=family,
                                        size_check=size_check, size=size, colour_check=colour_check,
                                        colour=colour, bold=bold, italic=italic)
        cd = CustomDialog(title="Text style", message="Restyle a family of texts at once.",
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return
        kw = {"target": target.currentData()}
        if family_check.isChecked():
            kw["font_family"] = family.currentFont().family()
        if size_check.isChecked():
            kw["font_size"] = size.value()
        if colour_check.isChecked():
            kw["color"] = colour.currentText()
        if bold.currentIndex():
            kw["bold"] = bold.currentIndex() == 1
        if italic.currentIndex():
            kw["italic"] = italic.currentIndex() == 1
        if len(kw) == 1:
            return
        from pyfigures.mcp_server import restyle_texts
        self._run_mcp_mutation(restyle_texts, f"Restyled: {target.currentText().lower()}.", **kw)

    def change_lettering_parameters(self):
        # start from the current lettering (it used to always open on the
        # defaults, so Ok silently reset colours/font/position)
        canvas = self.paint.EZFIG_panel
        main = AutoLetteringOptions(font=getattr(self, 'serializable_font', None),
                                    letter_layout=getattr(canvas, 'letter_layout', 'panel'),
                                    row_letter_align=getattr(canvas, 'row_letter_align', 'top'))

        custom_dialog = CustomDialog(title="Auto lettering",
                                     message=None,
                                     main_widget=main, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)

        if custom_dialog.exec_() == QDialog.Accepted:
            self.serializable_font = main.get_serializable_font()
            self.set_letter_layout(main.get_letter_layout(), main.get_row_letter_align(), checkpoint=False)
            self.paint.EZFIG_panel.update()
            self.save_state(show_popup=True)

    def set_letter_layout(self, letter_layout='panel', row_letter_align=None, checkpoint=True):
        """'panel': a letter in each panel; 'row': one letter per row, outside
        the row on the left (row_letters.py; recipe/MCP: letter_layout)."""
        canvas = self.paint.EZFIG_panel
        canvas.letter_layout = _row_letters.normalise_layout(letter_layout)
        if row_letter_align is not None:
            canvas.row_letter_align = _row_letters.normalise_align(row_letter_align)
        if canvas.letter_layout == 'row' and not self.auto_lettering_checkbox.isChecked():
            # asking for row letters means letters: they were silently off
            self.auto_lettering_checkbox.blockSignals(True)
            self.auto_lettering_checkbox.setChecked(True)
            self.auto_lettering_checkbox.blockSignals(False)
        canvas.update()
        if checkpoint:
            self.save_state(show_popup=False)

    def export_source_data_action(self):
        """Export a journal-style Source Data bundle for the figure
        (MCP: export_source_data)."""
        from pyfigures.mcp_server import export_source_data
        from qtpy.QtWidgets import QFileDialog
        import json
        parent = QFileDialog.getExistingDirectory(
            self, "Choose a folder to write the source-data bundle into")
        if not parent:
            return
        stem = (os.path.splitext(os.path.basename(self.current_file))[0]
                if self.current_file else "figure")
        out_dir = os.path.join(parent, f"{stem}_SourceData")
        try:
            p = self._save_current_to_temp_pyf()  # carries caption/stats sidecars
            self.statusBar().showMessage('Building source-data bundle, please wait...')
            QApplication.setOverrideCursor(Qt.WaitCursor)
            res = export_source_data(p, out_dir)
        except Exception:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            logger.error('source-data export failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Export failed',
                                'Could not build the source-data bundle (see log).')
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().clearMessage()
        if isinstance(res, str) and res.startswith('ERROR'):
            QMessageBox.warning(self, 'Export failed', res)
            return
        try:
            d = json.loads(res)
            msg = (f"Source-data bundle written to:\n{d['output_dir']}\n\n"
                   f"{len(d.get('panels', []))} panel(s), "
                   f"{d.get('n_source_files', 0)} source file(s), "
                   f"caption={d.get('caption')}, statistics={d.get('statistics')}, "
                   f"methods={d.get('methods')}.")
        except Exception:
            msg = res
        QMessageBox.information(self, 'Source data exported', msg)

    def draft_figure_action(self):
        """Auto-assemble a first-pass figure from a folder of results
        (MCP: draft_figure), then open it."""
        from pyfigures.mcp_server import draft_figure
        from qtpy.QtWidgets import QFileDialog
        import json
        folder = QFileDialog.getExistingDirectory(
            self, "Choose a folder of images / CSVs to draft a figure from")
        if not folder:
            return

        frame = QFrame(self)
        grid = QGridLayout(frame)
        grid.addWidget(QLabel('Data-plot type:', frame), 0, 0)
        kind_combo = QComboBox(frame)
        kind_combo.addItems(['auto', 'bar', 'box', 'violin', 'scatter', 'grouped', 'split_violin', 'paired', 'line'])
        kind_combo.setToolTip('auto: an x-y table (first column increasing) as a scatter, others as bars')
        grid.addWidget(kind_combo, 0, 1)
        grid.addWidget(QLabel('Journal (optional):', frame), 1, 0)
        journal_combo = QComboBox(frame)
        journal_combo.addItems(['(none)'] + _JournalDialog.journal_names())
        grid.addWidget(journal_combo, 1, 1)
        grid.addWidget(QLabel('Column:', frame), 2, 0)
        column_combo = QComboBox(frame)
        grid.addWidget(column_combo, 2, 1)

        def _journal_columns(name):
            # only the sizes this journal's page gives
            from pyfigures.journal_styles import journal_info as journal_lookup
            column_combo.clear()
            if name != '(none)':
                info = journal_lookup(name)
                for col, mm in (info.get("columns_mm") or {}).items():
                    column_combo.addItem(f"{col} — {mm:g} mm", col)
                for col, mm in (info.get("estimated_mm") or {}).items():
                    column_combo.addItem(f"{col} — {mm:g} mm (estimated, not on the journal's page)",
                                         col)
            column_combo.setEnabled(column_combo.count() > 0)
        journal_combo.currentTextChanged.connect(_journal_columns)
        _journal_columns(journal_combo.currentText())
        grid.addWidget(QLabel('Pixel size (units/px, optional):', frame), 3, 0)
        pxu_edit = QLineEdit('', frame)
        grid.addWidget(pxu_edit, 3, 1)
        grid.addWidget(QLabel('Scale-bar length (units, optional):', frame), 4, 0)
        sb_edit = QLineEdit('', frame)
        grid.addWidget(sb_edit, 4, 1)
        # the useful part of a draft: one row per condition (MCP group_by)
        grid.addWidget(QLabel('Rows:', frame), 5, 0)
        group_combo = QComboBox(frame)
        group_combo.addItem('a balanced grid of all images', 'none')
        group_combo.addItem('one row per sub-folder (e.g. one per condition)', 'subfolder')
        group_combo.addItem('one row per file-name prefix (WT_1, WT_2 | KO_1…)', 'prefix')
        group_combo.setToolTip("How images are split into rows. Name files by condition "
                               "(WT_..., KO_...) or put each condition in its own sub-folder to "
                               "get one row per condition.")
        grid.addWidget(group_combo, 5, 1)
        # how many images (MCP draft_figure count / pick)
        grid.addWidget(QLabel('Images:', frame), 6, 0)
        count_row = QHBoxLayout()
        count_spin = QSpinBox(frame)
        count_spin.setRange(0, 999)
        count_spin.setSpecialValueText('all')
        count_spin.setToolTip("How many of the folder's images to use; 'all' = every image")
        pick_combo = QComboBox(frame)
        pick_combo.addItem('the first ones', 'first')
        pick_combo.addItem('picked at random', 'random')
        count_row.addWidget(count_spin)
        count_row.addWidget(pick_combo)
        grid.addLayout(count_row, 6, 1)

        cd = CustomDialog(title="Draft figure from folder",
                          message=(f"{os.path.basename(folder)} — images become rows of panels, "
                                   "each CSV a data plot with its statistics; letters, scale bars "
                                   "(with a pixel size) and a caption stub are added. A first "
                                   "draft to fine-tune: for an exact layout use a recipe."),
                          main_widget=frame, options=['Ok', 'Cancel'], parent=self, auto_adjust=True)
        if cd.exec_() != QDialog.Accepted:
            return

        kwargs = {"plot_kind": kind_combo.currentText(), "group_by": group_combo.currentData()}
        if count_spin.value():
            kwargs["count"] = count_spin.value()
            kwargs["pick"] = pick_combo.currentData()
        if journal_combo.currentText() != '(none)':
            kwargs["journal"] = journal_combo.currentText()
            kwargs["column"] = column_combo.currentData() or "single"
        try:
            if pxu_edit.text().strip():
                kwargs["px_to_unit"] = float(pxu_edit.text())
            if sb_edit.text().strip():
                kwargs["scale_bar_units"] = float(sb_edit.text())
        except ValueError:
            QMessageBox.warning(self, 'Invalid number',
                                'Pixel size and scale-bar length must be numbers.')
            return

        # asked before the work, not after it
        if not self._maybe_save_before_discard('opening the draft'):
            return
        # never over an earlier draft: it may have been refined since
        out, n = os.path.join(folder, "DraftFigure.pyf"), 1
        while os.path.exists(out):
            n += 1
            out = os.path.join(folder, f"DraftFigure_{n}.pyf")
        try:
            self.statusBar().showMessage('Drafting figure, please wait...')
            QApplication.setOverrideCursor(Qt.WaitCursor)
            res = draft_figure(folder, out, **kwargs)
        except Exception:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            logger.error('draft_figure failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Draft failed',
                                'Could not draft the figure (see log).')
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().clearMessage()
        if isinstance(res, str) and res.startswith('ERROR'):
            QMessageBox.warning(self, 'Draft failed', res)
            return
        try:
            summary = json.loads(res).get('summary', 'Draft created.')
        except Exception:
            summary = 'Draft created.'
        opened = self._open_as_current_figure(out)
        QMessageBox.information(
            self, 'Figure drafted',
            summary + ("\n\nOpened it — drag panels to fine-tune the layout." if opened
                       else f"\n\nIt was saved but not opened here:\n{out}"))

    def build_from_recipe_action(self):
        """Build a figure from a YAML/JSON recipe (MCP: build_figure_from_recipe;
        CLI: python -m pyfigures.recipe build <recipe>), then open it."""
        from pyfigures.recipe import build_figure_from_recipe, RecipeError, RecipeChecksFailed
        recipe = openFileNameDialog(
            parent_window=self,
            extensions="Figure recipes (*.yaml *.yml *.json);;All Files (*)")
        if not recipe:
            return
        recipe = recipe[0] if isinstance(recipe, (list, tuple)) else recipe
        if not self._maybe_save_before_discard('building a figure from a recipe'):
            return
        from pyfigures.recipe import RecipeNeedsConsent, load_recipe, trust_recipe
        choice = None
        try:
            self.statusBar().showMessage('Building figure from recipe, please wait...')
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                res = build_figure_from_recipe(recipe)
            except RecipeNeedsConsent as e:
                # the recipe runs Python: the person decides, once (or always for
                # this exact recipe); the recipe's own allow_scripts no longer does
                QApplication.restoreOverrideCursor()
                choice = self._ask_recipe_code(recipe, e.code)
                if choice is None:
                    self.statusBar().clearMessage()
                    return
                if choice == 'always':
                    trust_recipe(load_recipe(recipe), recipe)
                QApplication.setOverrideCursor(Qt.WaitCursor)
                res = build_figure_from_recipe(recipe, allow_scripts=True)
                # its script panels were just allowed: opening the figure does not ask again
                self._trust_scripts_of(res['output'])
        except RecipeChecksFailed as e:
            # built and saved, only the checks failed: open it so it can be fixed
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            if choice:                         # its script panels were just allowed
                self._trust_scripts_of(e.output)
            self._open_as_current_figure(e.output)
            QMessageBox.warning(self, 'Recipe checks failed', str(e))
            return
        except RecipeError as e:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            QMessageBox.warning(self, 'Recipe error', str(e))
            return
        except Exception:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            logger.error('recipe build failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Build failed', 'Could not build the figure (see log).')
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().clearMessage()
        msg = res['summary']
        if not self._open_as_current_figure(res['output']):
            msg += f"\n\nIt was saved but not opened here:\n{res['output']}"
        if res.get('warnings'):
            msg += "\n\nWarnings:\n- " + "\n- ".join(res['warnings'])
        QMessageBox.information(self, 'Figure built from recipe', msg)

    def _trust_scripts_of(self, path):
        """The user just allowed what *path* was built from: opening it does not ask again."""
        from pyfigures import script_trust
        with open(path, encoding='utf-8') as f:
            script_trust.accept_xml(f.read())

    def _ask_recipe_code(self, recipe, code):
        """'once', 'always' or None (Cancel, the default): may the recipe's Python run?"""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle('This recipe runs Python code')
        box.setText(f'{os.path.basename(str(recipe))} runs Python code on this computer, '
                    'with your rights. Build it only if you wrote it or trust who did.')
        box.setDetailedText('\n'.join(code))
        box.setInformativeText('\n'.join(code[:6]) + ('\n…' if len(code) > 6 else ''))
        once = box.addButton('Run once', QMessageBox.AcceptRole)
        always = box.addButton('Always for this recipe', QMessageBox.AcceptRole)
        cancel = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        return 'once' if clicked is once else ('always' if clicked is always else None)

    def search_library_action(self):
        """Index a folder tree of past figures and search them by panel / label /
        caption (MCP: index_figures + search_figures). Opens the chosen figure."""
        from pyfigures.mcp_server import index_figures, search_figures
        from qtpy.QtWidgets import QFileDialog, QListWidget, QInputDialog
        import json
        root = QFileDialog.getExistingDirectory(
            self, "Choose the folder tree of past figures to search")
        if not root:
            return
        query, ok = QInputDialog.getText(
            self, "Search figure library",
            "Keywords (panel filenames, labels, caption):")
        if not ok or not query.strip():
            return
        try:
            self.statusBar().showMessage('Indexing and searching figures, please wait...')
            QApplication.setOverrideCursor(Qt.WaitCursor)
            idx = json.loads(_off_gui_thread(lambda: index_figures(root)))
            res = json.loads(_off_gui_thread(lambda: search_figures(query.strip(), idx["index"])))
        except Exception:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            logger.error('library search failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Search failed',
                                'Could not search the library (see log).')
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().clearMessage()
        results = res.get("results", [])
        if not results:
            QMessageBox.information(
                self, 'No matches',
                f"No figures matched '{query}' under {os.path.basename(root)}.")
            return

        frame = QFrame(self)
        lay = QVBoxLayout(frame)
        lay.addWidget(QLabel(f"{len(results)} match(es) for '{query}':", frame))
        listw = QListWidget(frame)
        for r in results:
            cap = (r.get("caption_snippet") or "").strip()
            listw.addItem(f"{r['name']}  —  {os.path.dirname(r['path'])}"
                          + (f"\n    {cap}" if cap else ""))
        listw.setMinimumSize(580, 360)
        listw.setCurrentRow(0)
        lay.addWidget(listw)
        cd = CustomDialog(title="Figure library search",
                          message="Select a figure and press Open.",
                          main_widget=frame, options=['Open', 'Cancel'], parent=self)
        if cd.exec_() != QDialog.Accepted:
            return
        row = listw.currentRow()
        if 0 <= row < len(results):
            self._open_as_current_figure(results[row]["path"], 'opening another figure')

    def compare_version_action(self):
        """Visually diff the current figure against another .pyf
        (MCP: export_figure_diff). Opens a self-contained HTML in the browser."""
        from pyfigures.mcp_server import export_figure_diff
        import tempfile, webbrowser, json
        other = openFileNameDialog(
            parent_window=self,
            extensions="PyFigures (*.pyf);;All Files (*)")
        if not other:
            return
        other = other[0] if isinstance(other, (list, tuple)) else other
        try:
            p = self._save_current_to_temp_pyf()  # carries caption/stats sidecars
            # kept (not a QC temp dir): the browser tab still shows this file
            out_html = os.path.join(_temp_folders.make('pyf_diff_'), 'diff.html')
            self.statusBar().showMessage('Building version diff, please wait...')
            QApplication.setOverrideCursor(Qt.WaitCursor)
            # the picked file is treated as the OLD version, current as the NEW
            res = export_figure_diff(other, p, out_html)
        except Exception:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            logger.error('version compare failed:\n' + traceback.format_exc())
            QMessageBox.warning(self, 'Compare failed',
                                'Could not build the version diff (see log).')
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().clearMessage()
        if isinstance(res, str) and res.startswith('ERROR'):
            QMessageBox.warning(self, 'Compare failed', res)
            return
        try:
            n = json.loads(res).get('n_changes', '?')
        except Exception:
            n = '?'
        webbrowser.open('file:///' + out_html.replace('\\', '/'))
        QMessageBox.information(
            self, 'Figure comparison',
            f"{n} change(s) between {os.path.basename(other)} (old) and the current "
            f"figure (new).\nOpened the visual diff in your browser.")

    def _ask_download_remote(self, n_remote):
        """Save and Consolidate: also download the figure's remote images? (default: no)"""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle('Remote images')
        box.setText(f'This figure uses {n_remote} remote image(s) (web links, OME-Zarr or OMERO).\n\n'
                    'Download them into the bundle too?')
        box.setInformativeText('No: they stay links (the consolidated figure needs the network, and an '
                               'OMERO login for private images).\nYes: OMERO and OME-Zarr images are saved '
                               'as local OME-Zarr (what the panel shows, at full bit depth), other links as '
                               'the file itself.')
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        return box.exec() == QMessageBox.StandardButton.Yes

    def save_and_consolidate(self):
        # TODO add a warning/warnings not to mix and or pick files manually
        # TODO ask for a file out for consolidation

        output_filename = saveFileDialog(parent_window=self,
                                         extensions="Supported Files (*.pyf);;All Files (*)",
                                         default_ext='.pyf')
        if output_filename:
            self._flush_pending_checkpoints()      # an edit made just before goes in too

            # this is the consolidation code first attempt
            full_list_of_filenames_to_consolidate, full_list_of_images = self.paint.EZFIG_panel.get_full_list_ofimages2D_for_consolidation()
            # print('full list of images', full_list_of_images)
            # print('len', len(full_list_of_images))
            # print('full_list_of_filenames_to_consolidate', full_list_of_filenames_to_consolidate)
            # print('len2', len(full_list_of_filenames_to_consolidate))
            # now print the consolidated files and the expected filenames

            save_output_folder = smart_name_parser(output_filename, 'TA') + '.files'

            # remote images (URLs, OME-Zarr on a server, OMERO links) stay
            # links unless the user asks to download them (default: no)
            download_remote = False
            n_remote = len({f for f in full_list_of_filenames_to_consolidate
                            if isinstance(f, str) and f.lower().startswith(('http://', 'https://'))})
            if n_remote:
                download_remote = self._ask_download_remote(n_remote)

            # full_list_of_filenames_to_consolidate, consolidated_file_list = smartly_consolidate_files_to_reduce_dupes(full_list_of_filenames_to_consolidate,'mock_folder.files')
            full_list_of_filenames_to_consolidate, consolidated_file_list = smartly_consolidate_files_to_reduce_dupes(
                full_list_of_filenames_to_consolidate, save_output_folder, download_remote=download_remote)
            # print('debug1', len(full_list_of_filenames_to_consolidate) == len(consolidated_file_list))
            # print('debug2', len(full_list_of_filenames_to_consolidate), len(consolidated_file_list))

            # for f1, f2 in zip(full_list_of_filenames_to_consolidate, consolidated_file_list):
            #     print(f1, '->', f2)

            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                not_downloaded = consolidate_files2(save_output_folder, full_list_of_filenames_to_consolidate,
                                                    consolidated_file_list, download_remote=download_remote)
            finally:
                QApplication.restoreOverrideCursor()
            if not_downloaded:
                QMessageBox.warning(self, 'Some remote images were not downloaded',
                                    'These images could not be downloaded and stay links:\n\n'
                                    + '\n'.join(f'{url}\n    {err}' for url, err in not_downloaded))

            # clone all and save it as a .pyf file

            # caption / stats / alt text of the figure before it becomes the new file
            sidecar_base_before = self._sidecar_base()

            # save all
            self._save_state_to_file(output_filename)
            self.reload_state(output_filename, append=False, skip_add_to_stack=True)

            # now list all images again and replace the names in the files by the consolidated version and then save it again with same name

            _, full_list_of_images = self.paint.EZFIG_panel.get_full_list_ofimages2D_for_consolidation()

            for elm in full_list_of_images:
                elm.consolidate_names(full_list_of_filenames_to_consolidate, consolidated_file_list)
                # proceed to replacement directly within the file

            self._save_state_to_file(output_filename)
            # the tables of plot panels (CSV, Excel...) join the images in the bundle,
            # then the figure is reloaded so its plots read the copies
            from pyfigures.plot_tables import consolidate_plot_tables
            if consolidate_plot_tables(output_filename, save_output_folder):
                self.reload_state(output_filename, append=False, skip_add_to_stack=True)
            # caption / stats sidecars follow the figure to its consolidated file
            self._move_sidecars(sidecar_base_before, os.path.splitext(output_filename)[0])
            # its sources are the copies now: the next open compares with these
            try:
                from pyfigures.source_snapshot import record as _record_sources
                _record_sources(output_filename)
            except Exception:
                logger.error('could not record the source snapshot:\n' + traceback.format_exc())
            # the figure now lives in the consolidated file: Save should target it
            self._become_figure(output_filename)

    def open_poster_designer(self):
        # Lazily imported and fully self-contained: the poster module shares no
        # classes, state, or file format with this window / EZFIG_panel.
        from pyfigures.poster.poster_window import PosterWindow
        if not hasattr(self, '_poster_window') or self._poster_window is None:
            self._poster_window = PosterWindow(self)
        self._poster_window.show()
        self._poster_window.raise_()
        self._poster_window.activateWindow()

    def send_to_poster_designer(self):
        """Tools > Send this figure to the poster designer (MCP:
        add_poster_image with the .pyf; poster recipe: a .pyf item). The
        poster links the saved .pyf, so unsaved work is saved first."""
        if self._dirty or not self.current_file:
            reply = QMessageBox.question(
                self, 'Send to the poster designer',
                "The poster shows the saved figure (and draws it as vectors in its PDF / SVG "
                "exports). Save the figure first?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save)
            if reply != QMessageBox.StandardButton.Save or not self.save_pyfigures():
                return None
        self.open_poster_designer()
        return self._poster_window.add_figure_file(self.current_file)

    def open_mcp_server_dialog(self):
        from pyfigures.gui.mcp_server_dialog import McpServerDialog
        dlg = McpServerDialog(self)
        dlg.exec_()
        return dlg

    def open_album_designer(self):
        # Same window class as the poster designer, in album mode: its own
        # window, so a poster never becomes an album.
        from pyfigures.poster.poster_window import PosterWindow
        if getattr(self, '_album_window', None) is None:
            self._album_window = PosterWindow(self, album=True)
        self._album_window.show()
        self._album_window.raise_()
        self._album_window.activateWindow()

    def templatify_figure(self):  # , stuff_to_consolidate=None

        # code is a bit redundant with code in self.paint.EZFIG_panel.templatify but the code below is most likely faster for big figs... --> see if I should dedup the code some day ???

        # if stuff_to_consolidate == False:
        #     stuff_to_consolidate = None
        # print('stuff_to_consolidate', stuff_to_consolidate)

        # trying to templatify all
        # --> just remove all the filenames and keep all the rest --> that should do it
        # --> maybe offer remove all annotations and or letters in a single click

        # maybe warn
        # how can I save as a template vs an error -−> maybe put @template@ as the name -> then I know it is a template --> smart idea
        # if template --> set it to orange and if DND on it then add it to the image below -> can be done rapidly

        # also allow multiple files

        # keep all but templates --> read all images (it may be tricky for insets) -−> can I edit and

        self.current_file = None  # we reset the current file to avoid accidentally overriding a figure
        _, full_list_of_images = self.paint.EZFIG_panel.get_full_list_ofimages2D_for_consolidation(
            include_insets=False)  # stuff_to_consolidate=stuff_to_consolidate,

        for img in full_list_of_images:
            # DEV NOT KEEP for all the images convert image to rect --> this is mandatory to avoid weird issues with templates
            if img.filename is None:
                continue
            else:
                rect = img.getRect(raw=True)
                img.img = QRectF(0, 0, rect.width(), rect.height())

        # I should probably remove all the insets from images
        for img in full_list_of_images:
            # we remove insets as I can't think of an easy way of recreating it dynamically??? except maybe if I store the rect along with the image --> or if I assign a crop variable to rects that need do crops
            if img.annotations:
                for elm in reversed(img.annotations):
                    if isinstance(elm, Image2D):
                        img.annotations.remove(elm)

        file_to_hack = self.save_state(show_popup=False)

        _replace_filename_tags(file_to_hack)

        # _remove_insets(file_to_hack) # DOES NOT WORK

        self.reload_state(file_to_hack, append=False, skip_add_to_stack=True)  # see if

        # for img in full_list_of_images:
        #     # old_name=img.filename
        #     img.filename='@template@'
        #     copy = clone_object(img)
        #     # img.filename=old_name
        #
        #     print('TODO replace parent image by clone')

        # a much simpler stuff wrould be to replace all the filename tags in a save state by '@template@' and then to realod it --> so much simpler than to update each and every image -> TODO

        # just save the file and get it -−> TODO

        # self.save_state(show_popup=False)
        # recover the last saved file from the stack and replace all the filename tags by the desired values then just resave the file exactly as it is and reload it --> TODO

        # then I need to replace all --> TODO
        # see how to code the replacement

        # I probably need to clone all

        self.paint.EZFIG_panel.update()
        self.paint.EZFIG_panel.update_size()

            # print('found AR', AR)
            # print('end debugging same AR')
        # try to force all images to that now


    # I need ask all as single or panel




    # @Slot(object)
    # def update_gui(self, split_images):
    #
    #     if split_images is not None:
    #         # print('split_images passed',split_images)
    #         # This method runs in the main thread and safely updates the GUI
    #
    #         # print('testing',self.paint.EZFIG_panel.shapes_to_draw)
    #         self.paint.EZFIG_panel.shapes_to_draw.extend(split_images)
    #         # self.paint.EZFIG_panel.update_size()
    #         # self.paint.EZFIG_panel.update()

    # @Slot(object)
    # def update_gui(self, split_images):
    #     print('Current thread2:', QThread.currentThread())
    #     # Additional debugging information
    #     print('update_gui called')
    #
    #     if split_images is not None:
    #         print('split_images passed:', split_images)
    #
    #         # Check if paint.EZFIG_panel is valid and initialized
    #         if hasattr(self, 'paint') and hasattr(self.paint, 'EZFIG_panel'):
    #             panel = self.paint.EZFIG_panel
    #
    #             if hasattr(panel, 'shapes_to_draw'):
    #                 print('Current shapes_to_draw:', panel.shapes_to_draw)
    #                 # Check if shapes_to_draw is a list
    #                 if isinstance(panel.shapes_to_draw, list):
    #                     # Add debug prints to ensure safe manipulation
    #                     print('Extending shapes_to_draw with split_images')
    #                     panel.shapes_to_draw.extend(split_images)
    #                     print('Updated shapes_to_draw:', panel.shapes_to_draw)
    #                     # this worked --> so where is the pb ???
    #
    #                     # Uncomment to perform GUI updates
    #                     # panel.update_size()
    #                     # panel.update()
    #                 else:
    #                     print('Error: shapes_to_draw is not a list')
    #             else:
    #                 print('Error: EZFIG_panel has no attribute shapes_to_draw')
    #         else:
    #             print('Error: paint or EZFIG_panel not properly initialized')
    #     else:
    #         print('Error: split_images is None')

        # Any additional error handling or cleanup


    # def process_finished(self):
    #     self._please_wait_dialog.hide()
    #     self.worker.deleteLater()
    #     self._thread.quit()
    #     self._thread.wait()
    #     self._thread.deleteLater()
    #     self._thread = None
    #     self.worker = None
    # def process_finished(self):
    #     self._please_wait_dialog.hide()
    #     self.worker.deleteLater()
    #     self.worker = None
    #     self._thread = None

    # def process_finished(self):
    #     self._please_wait_dialog.hide()
    #     if self.worker:
    #         self.worker.deleteLater()
    #         self.worker = None
    #
    #
    # def cleanup_thread(self):
    #     if self._thread:
    #         self._thread.wait()  # Wait for the thread to fully finish
    #         self._thread.deleteLater()
    #         self._thread = None

    # def process_finished(self):
    #     self._please_wait_dialog.hide()

            # that should be done

            # now I need to clone all and then change names in all the clones and set this as the new image

            # the last thing I need to do is reinject all of these in the clones



    def _debug_check_of_shapes(self):

        # c'est bon
        print(self.undo_stack)
        print(self.redo_stack)

        if self.paint.EZFIG_panel.selected_shape is not None and not isinstance(self.paint.EZFIG_panel.selected_shape, list):
            print('sel shape', self.paint.EZFIG_panel.selected_shape)
            print('type', type(self.paint.EZFIG_panel.selected_shape))
            try:
                print('size',self.paint.EZFIG_panel.selected_shape.get_raw_size())
            except Exception:
                logger.debug('ignored', exc_info=True)
            try:
                print('getRect', self.paint.EZFIG_panel.selected_shape.getRect())
                print('getRect scale=True', self.paint.EZFIG_panel.selected_shape.getRect(scale=True))
                print('getRect all=True', self.paint.EZFIG_panel.selected_shape.getRect(all=True))
            except Exception:
                logger.debug('ignored', exc_info=True)
            try:
                print('shape size', self.paint.EZFIG_panel.selected_shape.size)
            except Exception:
                logger.debug('ignored', exc_info=True)
        else:
            for shape in self.paint.EZFIG_panel.shapes_to_draw:
                print('sel shape', shape)
                print('type', type(shape))
                print('getRect', shape.getRect())
                try:
                    print('getRect scale=True', shape.getRect(scale=True))
                    print('getRect all=True', shape.getRect(all=True))
                except Exception:
                    logger.debug('ignored', exc_info=True)
                try:
                    print('shape size', shape.size)
                except Exception:
                    logger.debug('ignored', exc_info=True)
        try:
            print('ImageCentralStore.keys()', ImageCentralStore.keys())
        except Exception:
            logger.debug('ignored', exc_info=True)

    def _move_sidecars(self, base_before, new_base):
        """The caption, statistics, alt text... of the figure go with it to its new file, with
        what the chat wrote and nobody saved yet."""
        chat = getattr(self, '_chat_sidecars', None)
        if chat is not None:
            chat.copy_sidecars_to(new_base, base_before, becomes_figure=True)
        else:
            self._drop_replaced_sidecars(base_before, new_base)
            self._copy_sidecars(base_before, new_base)

    def _drop_replaced_sidecars(self, base, new_base):
        """Saving over another figure: its caption, statistics... go with it where this one
        (*base*) has none; they were left beside the new figure and taken for its own."""
        if os.path.normcase(os.path.abspath(base)) == os.path.normcase(os.path.abspath(new_base)):
            return
        for ext in self._SIDECAR_EXTS:
            if os.path.isfile(new_base + ext) and not os.path.isfile(base + ext):
                try:
                    os.remove(new_base + ext)
                except OSError:
                    logger.error('could not remove ' + new_base + ext + ':\n' + traceback.format_exc())

    def save_pyfigures(self, file='auto'):
        # print('SAVING AS PZF CALLED')
        # Returns True if the figure was written to disk, False if the user
        # cancelled the dialog or nothing was saved (used by the save-before-discard
        # prompt to decide whether it's safe to proceed).

        self._flush_pending_checkpoints()      # an edit made just before is saved too

        # where the caption/stats sidecars live right now (old file or the
        # unsaved-figure stash) — they must follow the figure to its new name
        sidecar_base_before = self._sidecar_base()

        if file == 'auto' or file is False:
            file = self.current_file

        previous_file = self.current_file
        success = False
        if not file:
            # Save As starts in the folder of the figure's own file, its name filled in
            # (it opened in the home folder, 2026-11-12)
            # (a recovered figure: the file it comes from, replaced only if the person agrees)
            start = self.current_file or getattr(self, '_recovered_from', None) or os.path.expanduser('~')
            file = saveFileDialog(parent_window=self, path=start,
                                  extensions="Supported Files (*.pyf);;All Files (*)",
                                  default_ext='.pyf')
            if file:
                self.current_file = file
                success = True
        else:
            # an explicit path means "save there" (it used to be ignored and the
            # figure written to current_file instead — or not at all)
            self.current_file = file
            success = True

        if self.current_file and success:
            try:
                self._save_state_to_file(self.current_file, popup=f'{self.current_file} Saved')
            except Exception as e:
                # write_atomic gives up on a file locked by OneDrive / an antivirus,
                # a read-only folder, a full disk: the user only saw a console
                # traceback, and on quit the window closed with the figure unsaved
                logger.error('could not save ' + str(self.current_file) + ':\n' + traceback.format_exc())
                failed = self.current_file
                self.current_file = previous_file
                QMessageBox.critical(self, 'Could not save',
                                     f'The figure could not be saved to:\n{failed}\n\n{e}\n\n'
                                     'Nothing was written. Close the program that may hold the '
                                     'file, or use File > Save As to save it elsewhere.')
                return False
            self._move_sidecars(sidecar_base_before, os.path.splitext(self.current_file)[0])
            # snapshot of the source files: the next open reports any that changed
            try:
                from pyfigures.source_snapshot import record as _record_sources
                _record_sources(self.current_file)
            except Exception:
                logger.error('could not record the source snapshot:\n' + traceback.format_exc())
            self._mark_clean()  # figure now matches the file on disk
            return True
        return False

    def _update_remove_scope(self):
        """Annotations → Remove: its header says what will be cleaned."""
        sel = self.paint.EZFIG_panel.selected_shape
        if isinstance(sel, list):
            sel = sel[0] if len(sel) == 1 else (sel or None)
        if sel is None or sel == []:
            text = "— Applies to every panel (nothing selected) —"
        elif isinstance(sel, Image2D):
            text = "— Applies to the selected panel only —"
        else:
            text = "— Applies to the panels of the selection only —"
        self.remove_scope_action.setText(text)
        return text

    def _update_vector_pdf_action(self):
        """Tools → Vector PDF panels: installed (greyed out) or the installer."""
        from pyfigures.extras import has_pymupdf
        act = getattr(self, 'pdf_vector_action', None)
        if act is None:
            return
        act.setCheckable(True)
        installed = has_pymupdf()
        act.setChecked(installed)            # the tick says it is installed
        if installed:
            act.setToolTip("Installed: a PDF added to the figure (a plot from R / Prism, a "
                           "diagram) stays a vector panel, sharp at any zoom.")
        else:
            act.setToolTip("Not installed: a PDF added to the figure (a plot from R / Prism, a "
                           "diagram) becomes a 600-dpi picture. Click to install PyMuPDF (free, "
                           "AGPL v3, from PyPI) and keep PDF panels as vectors.")

    def _offer_vector_pdf(self, reason):
        """Offer PyMuPDF (vector PDF panels); for 'export' only when the figure
        holds PDF panels. Panels already drawn as pictures are converted."""
        from pyfigures.gui import pdf_support
        panels = pdf_support.figure_pdf_panels(self.paint.EZFIG_panel.shapes_to_draw)
        if reason == 'export' and not panels:
            return False
        ok = pdf_support.offer_pymupdf(self, reason, panels, force=(reason == 'menu'))
        if ok and panels:
            self.paint.EZFIG_panel.update()
        return ok

    def export_as_svg(self):
        output_file = saveFileDialog(parent_window=self, extensions="Supported Files (*.svg);;All Files (*)",
                                     default_ext='.svg')
        if output_file:
            self._offer_vector_pdf('export')
        self._save(output_file)

    def export_as_pdf(self):
        output_file = saveFileDialog(parent_window=self, extensions="Supported Files (*.pdf);;All Files (*)",
                                     default_ext='.pdf')
        if output_file:
            self._offer_vector_pdf('export')
        self._save(output_file)

    def export_as_png(self):
        output_file = saveFileDialog(parent_window=self,
                                     extensions="PNG Files (*.png);;All Files (*)",
                                     default_ext='.png')
        self._save(output_file)

    def export_as_tif(self):
        output_file = saveFileDialog(parent_window=self,
                                     extensions="TIF Files (*.tif *.tiff);;All Files (*)",
                                     default_ext='.tif')
        self._save(output_file)

    def export_as_jpg(self):
        output_file = saveFileDialog(parent_window=self,
                                     extensions="JPEG Files (*.jpg *.jpeg);;All Files (*)",
                                     default_ext='.jpg')
        self._save(output_file)

    def _save(self, output_file):
        if not output_file:
            return False
        try:
            written = self.paint.EZFIG_panel.save(output_file)
        except Exception as e:
            logger.error('export failed:\n' + traceback.format_exc())
            QMessageBox.critical(self, 'Export failed',
                                 f'The figure could not be exported to:\n{output_file}\n\n{e}')
            return False
        if written is False:                     # the dpi question was cancelled
            return False
        # counted by Show me how ("file_exported")
        self._exports_done = getattr(self, '_exports_done', 0) + 1
        return True

    def _images_loading(self):
        th = getattr(self, '_pyf_loader_thread', None)
        try:
            running = th is not None and th.isRunning()
        except RuntimeError:
            running = False
        return running or getattr(self, '_pyf_loads_pending', 0) > 0 \
            or bool(getattr(self, '_pyf_load_queue', None)) \
            or bool(getattr(self, '_lazy_img_queue', None)) \
            or bool(getattr(self, '_active_img_loaders', None)) \
            or getattr(self.paint.EZFIG_panel, 'pending_edits', 0) > 0

    def wait_for_images(self, timeout=600):
        """Block (keeping the window responsive) until the figure's images have
        finished loading in the background. Exports call this first: a figure
        exported right after opening used to show the panels not loaded yet as
        empty or black. Returns False on timeout."""
        if not self._images_loading():
            return True
        import time as _time
        self.statusBar().showMessage('Waiting for the images to finish loading…')
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            t0 = _time.time()
            thread_gone_since = None
            while self._images_loading() and _time.time() - t0 < timeout:
                QApplication.processEvents()
                _time.sleep(0.005)
                th = getattr(self, '_pyf_loader_thread', None)
                try:
                    th_running = th is not None and th.isRunning()
                except RuntimeError:
                    th_running = False
                if getattr(self, '_pyf_loads_pending', 0) and not th_running:
                    # the loader's results are normally handled within a few
                    # event-loop passes; never wait forever on a lost one
                    thread_gone_since = thread_gone_since or _time.time()
                    if _time.time() - thread_gone_since > 5:
                        self._pyf_loads_pending = 0
                else:
                    thread_gone_since = None
            # the last image's refresh/reflow are queued: run them now
            for _ in range(3):
                QApplication.processEvents()
            self._flush_lazy_refresh()
        finally:
            QApplication.restoreOverrideCursor()
        return not self._images_loading()

    def export_as_latex(self):
        output_file = saveFileDialog(parent_window=self,
                                     extensions="LaTeX overlay (*.pdf_tex);;All Files (*)",
                                     default_ext='.pdf')
        if not output_file:
            return
        # offer to wrap in a figure float with the stored caption, if one exists
        cap = cap_title = None
        if self.current_file:
            try:
                import json
                from pyfigures.mcp_server import get_figure_caption
                res = get_figure_caption(self.current_file)
                if not res.startswith('No figure caption'):
                    d = json.loads(res)
                    stored_cap = d.get('caption') or ''
                    if stored_cap:
                        ans = QMessageBox.question(
                            self, 'Include caption?',
                            'This figure has a stored caption. Wrap the export in a '
                            'LaTeX figure float with \\caption{...}?\n\n'
                            '(No = plain overlay to \\input inside your own float.)',
                            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                        if ans == QMessageBox.Yes:
                            cap = stored_cap
                            cap_title = d.get('title') or None
            except Exception:
                logger.debug('ignored', exc_info=True)
        self.statusBar().showMessage('Exporting PDF + LaTeX, please wait...')
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            img_path, tex_path = self.paint.EZFIG_panel.save_latex(
                output_file, image_format='pdf', caption=cap, caption_title=cap_title)
        except Exception as e:
            traceback.print_exc()
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            QMessageBox.warning(self, 'LaTeX export failed', 'Could not export:\n' + str(e))
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f'Exported {os.path.basename(img_path)} + {os.path.basename(tex_path)}')
        QMessageBox.information(
            self, 'PDF + LaTeX exported',
            'Wrote:\n  ' + os.path.basename(img_path) + '  (graphics, no text)\n  '
            + os.path.basename(tex_path) + '  (LaTeX text overlay)\n\n'
            'In your document:\n'
            '  \\usepackage{graphicx,color}\n'
            '  \\def\\svgwidth{\\columnwidth}\\input{' + os.path.basename(tex_path) + '}')

    def export_as_pptx(self):
        output_file = saveFileDialog(parent_window=self,
                                     extensions="PowerPoint (*.pptx);;All Files (*)",
                                     default_ext='.pptx')
        if output_file:
            self._export_editable(output_file, 'pptx')

    def export_as_illustrator(self):
        output_file = saveFileDialog(parent_window=self,
                                     extensions="Adobe Illustrator script (*.jsx);;All Files (*)",
                                     default_ext='.jsx')
        if output_file:
            self._export_editable(output_file, 'jsx')

    def export_as_vectorcraft(self):
        output_file = saveFileDialog(parent_window=self,
                                     extensions="VectorCraft document (*.vectorcraft);;All Files (*)",
                                     default_ext='.vectorcraft')
        if output_file:
            self._export_editable(output_file, 'vectorcraft')

    def export_as_deckcraft(self):
        output_file = saveFileDialog(parent_window=self,
                                     extensions="DeckCraft deck (*.deckcraft);;All Files (*)",
                                     default_ext='.deckcraft')
        if output_file:
            self._export_editable(output_file, 'deckcraft')

    def _export_editable(self, output_file, fmt):
        """Editable export (PowerPoint, Illustrator script, VectorCraft document
        or DeckCraft deck) of the current figure."""
        from pyfigures.gui.editable_export import (capture_scene, write_pptx, write_jsx, write_vectorcraft,
                                                   write_deckcraft)
        if not self.paint.EZFIG_panel.shapes_to_draw:
            QMessageBox.information(self, 'Nothing to export', 'The figure contains no panels.')
            return
        self._offer_vector_pdf('export')
        name = {'pptx': 'PowerPoint', 'vectorcraft': 'VectorCraft document',
                'deckcraft': 'DeckCraft deck'}.get(fmt, 'Illustrator script')
        self.statusBar().showMessage(f'Exporting {name}, please wait...')
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            scene = capture_scene(self.paint.EZFIG_panel, movies=fmt == 'pptx')
            if fmt == 'pptx':
                write_pptx(scene, output_file)
                extra = ''
            elif fmt == 'vectorcraft':
                write_vectorcraft(scene, output_file)
                extra = '\n\nIn VectorCraft: File > Open…'
            elif fmt == 'deckcraft':
                write_deckcraft(scene, output_file)
                extra = '\n\nIn DeckCraft: File > Open…'
            else:
                _, assets = write_jsx(scene, output_file)
                extra = ('\n\nKeep the folder ' + os.path.basename(assets) + ' next to it.\n'
                         'In Illustrator: File > Scripts > Other Script…')
        except Exception as e:
            traceback.print_exc()
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            QMessageBox.warning(self, f'{name} export failed', 'Could not export:\n' + str(e))
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f'Exported {os.path.basename(output_file)}')
        QMessageBox.information(self, f'{name} exported', 'Wrote ' + os.path.basename(output_file) + extra)

    def export_as_video(self):
        # only meaningful if the figure actually contains a video / time-stack panel
        if not self.paint.EZFIG_panel._collect_time_stacks():
            QMessageBox.information(self, 'No time-stack to animate',
                                    'This figure has no video or time-stack panel to animate.\n'
                                    'Drop a video (mp4/avi/mkv) or a t-stack image first.')
            return

        output_file = saveFileDialog(parent_window=self,
                                     extensions="Video Files (*.mp4 *.mov *.mkv *.webm *.avi);;All Files (*)",
                                     default_ext='.mp4')
        if not output_file:
            return
        if not output_file.lower().endswith('.avi'):
            # H.264 / VP9 need PyAV; without it the old MPEG-4 codec is written
            from pyfigures.gui.video_support import offer_video_support
            offer_video_support(self, 'h264')

        # how should panels shorter than the longest video behave past their end?
        box = QMessageBox(self)
        box.setWindowTitle('Shorter panels')
        box.setText('Some panels may have fewer frames than the longest video.\n'
                    'What should they show once they run out of frames?')
        freeze_btn = box.addButton('Freeze last frame', QMessageBox.AcceptRole)
        blank_btn = box.addButton('Blank (background) frame', QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.exec_()
        clicked = box.clickedButton()
        if clicked not in (freeze_btn, blank_btn):
            return
        frame_mode = 'freeze' if clicked is freeze_btn else 'blank'

        bg_color = (0, 0, 0)
        if frame_mode == 'blank':
            from qtpy.QtWidgets import QColorDialog
            from qtpy.QtGui import QColor
            picked = QColorDialog.getColor(QColor(0, 0, 0), self, 'Background colour for blank frames')
            if picked.isValid():
                bg_color = (picked.red(), picked.green(), picked.blue())

        self.statusBar().showMessage('Rendering video, please wait...')
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            n = self.paint.EZFIG_panel.save_video(output_file, frame_mode=frame_mode, bg_color=bg_color)
        except Exception as e:
            traceback.print_exc()
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            QMessageBox.warning(self, 'Video export failed', 'Could not export the video:\n' + str(e))
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f'Exported {n} frame(s) to {os.path.basename(output_file)}')

    def _render_png_without_prompt(self, path, dpi=150):
        """Render the figure to *path* for an internal preview (review HTML,
        comment viewer) at a fixed dpi — no "output DPI" question, which
        made no sense there (and cancelling it left no image to show)."""
        panel = self.paint.EZFIG_panel
        old_get_dpi = panel.get_dpi
        panel.get_dpi = (lambda _d=dpi: _d)
        try:
            panel.save(path)
        finally:
            panel.get_dpi = old_get_dpi

    def export_for_review(self):
        """Render the current figure and package it as a self-contained HTML
        file a reviewer can open in any browser (no install, no network) to
        drop click-to-pin comments on. See pyfigures.gui.review."""
        from pyfigures.gui.review import export_review_html, build_mailto_url, \
            default_review_request_text, reveal_in_file_manager
        import tempfile

        output_file = saveFileDialog(parent_window=self,
                                     extensions="HTML Files (*.html);;All Files (*)",
                                     default_ext='.html')
        if not output_file:
            return

        owner_email, ok = QInputDialog.getText(
            self, "Export for review",
            "Your email (optional — lets each reviewer's \"Send back by email\" "
            "button address the reply straight to you):",
            text=getattr(self, "_review_owner_email", ""))
        if ok:
            self._review_owner_email = owner_email.strip()
        owner_email = getattr(self, "_review_owner_email", "")

        source_name = os.path.splitext(os.path.basename(self.current_file or "figure"))[0]
        tmp_png = os.path.join(tempfile.gettempdir(), f"_pyfigures_review_{os.getpid()}.png")
        try:
            self._render_png_without_prompt(tmp_png)
            export_review_html(tmp_png, output_file, source_name=source_name, owner_email=owner_email)
        finally:
            try:
                os.remove(tmp_png)
            except OSError:
                pass

        choice = self._review_send_choice(output_file)
        subject, body = default_review_request_text(source_name, os.path.basename(output_file))
        if choice == 'copy':
            QApplication.clipboard().setText(f"{subject}\n\n{body}")
            reveal_in_file_manager(output_file)
            QMessageBox.information(
                self, "Message copied",
                "A ready message is on the clipboard: paste it into your email or chat, and "
                f"attach {os.path.basename(output_file)} (its folder has been opened).")
            return
        if choice != 'mail':
            return

        recipients, ok = QInputDialog.getText(
            self, "Send for review", "Reviewer email address(es), comma-separated:")
        if not ok or not recipients.strip():
            return
        url = build_mailto_url(recipients.split(","), subject, body)
        QDesktopServices.openUrl(QUrl(url))
        reveal_in_file_manager(output_file)
        QMessageBox.information(
            self, "Almost done",
            "An email draft should now be open, and the exported file's folder has been "
            f"opened for you — drag {os.path.basename(output_file)} into the email as an "
            "attachment, then hit Send. (PyFigures never sends anything on its own.)")

    def _review_send_choice(self, output_file):
        """'copy' (a ready message on the clipboard), 'mail' (an email draft)
        or None. An email draft opens the computer's DEFAULT mail program
        (Outlook for many): a copied message works with any mail or chat."""
        box = QMessageBox(QMessageBox.Information, "Exported for review",
                          f"Saved {output_file}\n\nSend it to your reviewer(s): attach this file "
                          "to an email or a chat message.", parent=self)
        copy_btn = box.addButton("Copy a ready message", QMessageBox.AcceptRole)
        mail_btn = box.addButton("Open an email draft", QMessageBox.ActionRole)
        box.addButton("Done", QMessageBox.RejectRole)
        mail_btn.setToolTip("Opens your computer's default mail program")
        box.setDefaultButton(copy_btn)
        box.exec()
        return {copy_btn: 'copy', mail_btn: 'mail'}.get(box.clickedButton())

    def import_review_comments(self):
        """Read back a reviewed HTML file and merge its comments into the
        sidecar review file for the currently open figure."""
        from pyfigures.gui.review import extract_comments, load_sidecar_comments, \
            save_sidecar_comments, merge_comments

        if not self.current_file:
            QMessageBox.warning(self, "No figure open",
                                "Save this figure first so review comments have somewhere to attach to.")
            return
        html_file = openFileNameDialog(parent_window=self,
                                       extensions="HTML Files (*.html);;All Files (*)")
        if not html_file:
            return
        try:
            incoming = extract_comments(html_file)
        except ValueError as e:
            QMessageBox.warning(self, "Import failed", str(e))
            return
        existing = load_sidecar_comments(self.current_file)
        merged = merge_comments(existing, incoming)
        save_sidecar_comments(self.current_file, merged)
        self.view_review_comments()

    def view_review_comments(self):
        """Show the current figure with all pending review comments pinned on it."""
        from pyfigures.gui.review import load_sidecar_comments, save_sidecar_comments, \
            show_review_comments_dialog
        import tempfile

        if not self.current_file:
            QMessageBox.information(self, "No review comments", "This figure has no saved review comments yet.")
            return
        comments = load_sidecar_comments(self.current_file)
        if not comments:
            QMessageBox.information(self, "No review comments", "No review comments have been imported for this figure yet.")
            return
        tmp_png = os.path.join(tempfile.gettempdir(), f"_pyfigures_review_view_{os.getpid()}.png")
        try:
            self._render_png_without_prompt(tmp_png)
            show_review_comments_dialog(self, tmp_png, comments,
                                        on_clear=lambda: save_sidecar_comments(self.current_file, []))
        finally:
            try:
                os.remove(tmp_png)
            except OSError:
                pass


if __name__ == '__main__':
    # with jvm_context():
    # vraiment pas mal --> j'y suis presque...
    import sys
    import threading

    try:
        import batoolset.IJ.ij_reader as ij_reader

        _use_ij_reader = True
    except ImportError:
        ij_reader = None
        _use_ij_reader = False

    if ij_reader is not None and ij_reader._is_fiji_cached():
        # Fiji already cached — init silently in background
        threading.Thread(target=ij_reader.init_ij, daemon=True).start()
    # else: not cached — init will happen lazily on first image open

    # Qt WebEngine (Tools → Chat in a web page) may then be imported later
    from qtpy.QtCore import QCoreApplication
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    try:
        from pyfigures.gui.portable_fonts import register_portable_fonts
        register_portable_fonts(app)
    except Exception:
        logger.debug('ignored', exc_info=True)
    w = EZFIG_GUI()
    demo = True
    if False:
        import skimage

        f = '/E/Sample_images/sample_images_FIJI/blobs.png'
        img = skimage.io.imread(f)  # why is that
        print('**', img.shape)
        img = skimage.io.imread('/E/Sample_images/sample_images_PA/test.png')
        print('**2', img.shape)
        # fix is there !!!
        import imageio
        from skimage.io._plugins import imageio_plugin

        print('***', imageio_plugin.imread(f).shape)  # wrong order
        print('***', imageio.v2.imread(f).shape)  # order ok --> but do I wanna change my code ?
        f = '/E/Sample_images/sample_images_PA/test.png'
        print('***', imageio_plugin.imread(f).shape)  # wrong order
        print('***', imageio.v2.imread(f).shape)  # order ok --> but do I wanna change my code ?
        img = Img(f)  # it does not work because it is channel first --> need a squeeze to only keep the relevant dims
        print(img.metadata['dimensions'])  # --> it returns hwc whereas it is chw -->  which makes no sense
        img = np.squeeze(img)  #
        print(img.shape)
        img = Img('/E/Sample_images/sample_images_FIJI/first-instar-brain.tif')
        print(img.metadata['dimensions'])
        print(img.shape)
    if demo:
        # w.paint.EZFIG_panel.shapes_to_draw = tst_stacks_n_sizes()
        from pyfigures.gui.keep_tst_images_for_pzf import channel_n_lut_test
        w.paint.EZFIG_panel.shapes_to_draw = channel_n_lut_test()
        # w.paint.EZFIG_panel.shapes_to_draw = mega_image_tst()
        # w.paint.EZFIG_panel.shapes_to_draw = tst_scale_bar()
        # w.paint.EZFIG_panel.shapes_to_draw = tst_empties_and_templates()
        # w.paint.EZFIG_panel.shapes_to_draw = mini_figure()
        # w.paint.EZFIG_panel.shapes_to_draw = mini_figure(single=True)
        # w.paint.EZFIG_panel.shapes_to_draw = mini_tst_svg_rotation()
        # w.paint.EZFIG_panel.shapes_to_draw = mini_tst_svg_rotation(single=True, rotation=0)
        # w.paint.EZFIG_panel.shapes_to_draw = mini_tst_svg_rotation(single=False, rotation=0)
        # w.paint.EZFIG_panel.shapes_to_draw = mini_tst_svg_rotation(single=2, rotation=0)
        # w.paint.EZFIG_panel.shapes_to_draw = mini_tst_svg_rotation(single=False, rotation=45)
        # w.paint.EZFIG_panel.shapes_to_draw = mini_tst_svg_rotation(single=False, rotation=45)
        # w.paint.EZFIG_panel.shapes_to_draw = [mini_test(return_image_directly=True)]
        # w.paint.EZFIG_panel.shapes_to_draw = mini_test(return_image_directly=False)
        # w.save_state(show_popup=False)
        w.on_size_spinbox_value_changed_delayed()
        # w.list.add_to_list(['/E/Sample_images/sample_images_FIJI/AuPbSn40.jpg', '/E/Sample_images/sample_images_FIJI/Cell_Colony.jpg', '/E/Sample_images/sample_images_FIJI/colocsample1bRGB_BG.tif'], check_if_supported=False)
        if False:
            w.list.add_to_list(
                ['/E/Sample_images/sample_images_FIJI/blobs.png', '/E/Sample_images/sample_images_FIJI/AuPbSn40.jpg',
                 '/E/Sample_images/sample_images_FIJI/Cell_Colony.jpg',
                 '/E/Sample_images/sample_images_FIJI/colocsample1bRGB_BG.tif',
                 '/E/Sample_images/sample_images_FIJI/first-instar-brain.tif'], check_if_supported=False)
        # --> all is ok !!!
        # ça marche --> tt marche --> voir comment faire la suite
    # w.setWindowIcon(app_icon)
    # NB il y a des bugs d'elements qui sont à droite --> petit pb d'alignement --> probablement un pb
    # faire toujours fitter le plot à sa taille --> TODO
    w.show()
    sys.exit(app.exec_())