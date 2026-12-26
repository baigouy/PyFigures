"""Pictures to and from the clipboard: Ctrl+V of a screenshot, Edit > Copy figure / panel
as image."""
from __future__ import annotations

import math
import os
import shutil
import sys
from datetime import datetime

from qtpy.QtCore import QBuffer, QIODevice, QMimeData, QRect, QRectF, QStandardPaths, Qt
from qtpy.QtGui import QImage, QPainter
from qtpy.QtWidgets import QApplication, QMessageBox

from batoolset.tools.logger import TA_logger
from pyfigures import temp_folders

logger = TA_logger()

DPI = 300
# marks a picture copied from PyFigures: Ctrl+V on a selection then still duplicates it
OWN_COPY = 'application/x-pyfigures-copy'


# ---- paste

def _plain(image: QImage) -> QImage:
    """Without a transparency nobody wants: some programs leave it at 0 everywhere, which
    hides the whole picture; the rest (rounded window corners) goes on white, like the page."""
    if not image.hasAlphaChannel():
        return image.convertToFormat(QImage.Format.Format_RGB888)
    alpha = image.convertToFormat(QImage.Format.Format_Alpha8)
    ptr = alpha.constBits()
    ptr.setsize(alpha.sizeInBytes())
    data, line, width = bytes(ptr), alpha.bytesPerLine(), alpha.width()
    # the picture's own columns only: the bytes that fill up each line hold anything
    if not any(any(data[y * line:y * line + width]) for y in range(alpha.height())):
        if image.format() == QImage.Format.Format_ARGB32_Premultiplied:
            image = QImage(image)          # "converted", a pixel of alpha 0 turns black
            image.reinterpretAsFormat(QImage.Format.Format_RGB32)
        return image.convertToFormat(QImage.Format.Format_RGB32).convertToFormat(QImage.Format.Format_RGB888)
    return _on_white(image)


def _on_white(image: QImage) -> QImage:
    out = QImage(image.size(), QImage.Format.Format_RGB888)
    out.fill(Qt.GlobalColor.white)
    painter = QPainter(out)
    painter.drawImage(QRect(0, 0, image.width(), image.height()), image)
    painter.end()
    out.setDotsPerMeterX(image.dotsPerMeterX())
    out.setDotsPerMeterY(image.dotsPerMeterY())
    return out


def _write_new(folder, data) -> str:
    """*data* as a new PNG of *folder*; an existing file is never replaced."""
    os.makedirs(folder, exist_ok=True)
    stem, n = f'pasted_{datetime.now():%Y%m%d_%H%M%S}', 1
    while True:
        path = os.path.join(folder, stem + (f'_{n}' if n > 1 else '') + '.png')
        try:
            with open(path, 'xb') as f:
                f.write(data)
            return path
        except FileExistsError:
            n += 1


def pictures_folder() -> str:
    return os.path.join(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
                        or os.path.join(os.path.expanduser('~'), 'Pictures'), 'PyFigures')


def paste_picture(window, mime) -> bool:
    """Add the picture of the clipboard as a panel, its file kept beside the figure (or in
    Pictures/PyFigures). False when there is none to add."""
    if mime is None or not mime.hasImage():
        return False
    if mime.hasFormat(OWN_COPY) and window.paint.EZFIG_panel.selected_shape:
        return False
    image = QImage(mime.imageData())
    if image.isNull():
        return False
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    _plain(image).save(buffer, 'PNG')
    from pyfigures.gui.recent_figures import in_own_temp_folder
    folders = [pictures_folder()]
    if window.current_file and not in_own_temp_folder(window.current_file):
        folders.insert(0, os.path.dirname(os.path.abspath(window.current_file)))
    error = None
    for folder in folders:
        try:
            path = _write_new(folder, bytes(buffer.data()))
            break
        except OSError as e:              # a read-only folder: the Pictures folder then
            error = e
    else:
        QMessageBox.warning(window, 'Paste a picture', f'The picture could not be saved, so it was not added:\n{error}')
        return True
    window.all_images_directly([path])
    window.statusBar().showMessage(f'Picture pasted; its file is {path}', 15000)
    return True


# ---- copy

def _render(window) -> QImage:
    folder = temp_folders.make('pyf_preview_')
    try:
        path = os.path.join(folder, 'figure.png')
        window._render_png_without_prompt(path, dpi=DPI)
        image = QImage(path)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if image.isNull():
        raise OSError('the figure is too large for the clipboard: use File → Export As')
    return _on_white(image)               # transparent parts turn black in many programs


_flush_at_quit = [False]


def _flush_clipboard():
    """PyFigures ends abruptly (os._exit), and what it copied would leave with it."""
    try:
        import ctypes
        ctypes.WinDLL('ole32').OleFlushClipboard()
    except Exception:
        logger.debug('ignored', exc_info=True)


def _to_clipboard(image):
    mime = QMimeData()
    mime.setImageData(image)
    mime.setData(OWN_COPY, b'1')
    QApplication.clipboard().setMimeData(mime)
    if sys.platform == 'win32' and QApplication.platformName() == 'windows' and not _flush_at_quit[0]:
        _flush_at_quit[0] = True
        QApplication.instance().aboutToQuit.connect(_flush_clipboard)


def copy_figure(window) -> bool:
    canvas = window.paint.EZFIG_panel
    if not canvas.shapes_to_draw:
        window.statusBar().showMessage('The figure is empty: nothing was copied.', 8000)
        return False
    return _copy(window, None)


def copy_panel(window) -> bool:
    """The selected panel (or row, or group), cut out of the exported figure."""
    selected = window.paint.EZFIG_panel.selected_shape
    if isinstance(selected, (list, tuple)):
        selected = selected[0] if len(selected) == 1 else None
    if selected is None:
        QMessageBox.information(window, 'Copy panel as image', 'Click one panel first (or one row or group), '
                                                               'then copy it.')
        return False
    return _copy(window, selected)


def _copy(window, shape) -> bool:
    window._flush_pending_checkpoints()   # an edit made just before is in the picture too
    try:
        image = _render(window)
    except Exception as e:
        logger.error('copy as image failed', exc_info=True)
        QMessageBox.warning(window, 'Copy as image', f'Nothing was copied:\n{e}')
        return False
    if shape is not None:
        bounds, r = window.paint.EZFIG_panel.updateBounds(), QRectF(shape.getRect(all=True))
        scale = DPI / 72
        # whole pixels only: those shared with the gap around it made a pale line on its edge
        x0, y0 = (math.ceil(v * scale - 0.01) for v in (r.left() - bounds.x(), r.top() - bounds.y()))
        x1, y1 = (math.floor(v * scale + 0.01) for v in (r.right() - bounds.x(), r.bottom() - bounds.y()))
        image = image.copy(QRect(x0, y0, max(1, x1 - x0), max(1, y1 - y0)).intersected(image.rect()))
    _to_clipboard(image)
    window.statusBar().showMessage(
        f"{'Figure' if shape is None else 'Panel'} copied as an image ({image.width()} x {image.height()} pixels, "
        f"{DPI} dpi): paste it in another program.", 8000)
    return True
