"""Dialogs of the Annotations menu for image panels: same scale, time stamps, blot labels.

Each one asks, then runs the MCP tool of the same feature on the open figure through
window._run_mcp_mutation, so undo, warnings and the result are those of the tool.
"""
from __future__ import annotations

import os

from qtpy.QtCore import QPointF, QRectF, Qt, Signal
from qtpy.QtGui import QColor, QImage, QPainter, QPen, QTransform
from qtpy.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout,
                            QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSpinBox,
                            QTableWidget, QTableWidgetItem)

from batoolset.GUI.customdialog import CustomDialog
from batoolset.drawings.shapes.group import get_all_contained_images
from batoolset.drawings.shapes.image2d import Image2D
from pyfigures.gui.region_picker import RegionPicker

COLOURS = ['auto', 'white', 'black', 'yellow', 'cyan', 'magenta', 'red', 'green']


def _ask(window, title, message, frame) -> bool:
    dialog = CustomDialog(title=title, message=message, main_widget=frame, options=['Ok', 'Cancel'], parent=window,
                          auto_adjust=True)
    frame.show()                           # hidden by an earlier round
    accepted = dialog.exec_() == QDialog.Accepted
    frame.hide()
    frame.setParent(window)                # kept, to ask again with what was typed
    return accepted


def _run(window, tool, title, report=False, **kwargs) -> str:
    """Run *tool* on the open figure; its answer. An error is shown by _run_mcp_mutation."""
    said = {}

    def run(path, **kw):
        said['text'] = tool(path, **kw)
        return said['text']
    window._run_mcp_mutation(run, title, **kwargs)
    text = said.get('text') or ''
    if report and text and not text.startswith('ERROR'):
        window._show_report(title, '\n'.join(ln for ln in text.splitlines() if not ln.startswith('WARNING: ')))
    return text


def _selected_paths(window) -> list:
    """[group..., image index] of every selected image panel."""
    selected = window.paint.EZFIG_panel.selected_shape
    if selected is None:
        return []
    items = selected if isinstance(selected, list) else [selected]
    out = []
    for item in items:
        for image in ([item] if isinstance(item, Image2D) else get_all_contained_images(item)):
            place = window._locate_panel(image) if isinstance(image, Image2D) and not image.isText else None
            if place is not None and list(place[0]) + [place[1]] not in out:
                out.append(list(place[0]) + [place[1]])
    return out


def _panel_list(frame, entries, selected):
    """A list of panels to tick. *entries*: [(name, path, why it cannot be used or '')].
    With two or more panels selected in the figure only those are ticked."""
    box = QListWidget(frame)
    box.setMinimumWidth(380)
    box.setToolTip('Tick the panels to change; greyed ones cannot be used, for the reason written')
    only = [p for _n, p, why in entries if p in selected and not why]
    for name, path, why in entries:
        item = QListWidgetItem(f'{name}  ({why})' if why else name, box)
        item.setData(Qt.ItemDataRole.UserRole, path)
        if why:
            item.setFlags(Qt.ItemFlag.NoItemFlags)
        else:
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if len(only) < 2 or path in only else Qt.CheckState.Unchecked)
    return box


def _ticked(box) -> list:
    items = [box.item(i) for i in range(box.count())]
    return [i.data(Qt.ItemDataRole.UserRole) for i in items
            if i.flags() & Qt.ItemFlag.ItemIsUserCheckable and i.checkState() == Qt.CheckState.Checked]


def _figure_root(window):
    from pyfigures.mcp_tools.core import _load
    return _load(window._save_current_to_temp_pyf())[1]


# ---------------------------------------------------------------------------
# same physical scale
# ---------------------------------------------------------------------------
def same_scale(window):
    from pyfigures.mcp_server import match_physical_scale
    from pyfigures.same_scale import ScaleError, panels_and_pixel_sizes
    try:
        found = panels_and_pixel_sizes(_figure_root(window))
    except ScaleError as e:
        QMessageBox.warning(window, 'Same scale', str(e))
        return
    if sum(um is not None or '1 per pixel' in why for _p, um, why in found) < 2:
        QMessageBox.information(
            window, 'Same scale', 'At least two image panels with a pixel size are needed. Set it in the panel '
                                  'editor: double-click the panel, Scale tab.')
        return
    frame = QFrame(window)
    grid = QGridLayout(frame)
    panels = _panel_list(frame, [(p.name + (f'  {um:.4g} µm per pixel' if um else ''), p.group_path + [p.index],
                                  why) for p, um, why in found], _selected_paths(window))
    grid.addWidget(panels, 0, 0, 1, 2)
    method = QComboBox(frame)
    method.addItem('Crop, every panel keeps its place and size', 'crop')
    method.addItem('Make rows narrower first, then crop what is left', 'resize')
    method.setToolTip('The most magnified panel stays as it is. The panels of a row share one height, so\n'
                      'differences inside a row can only be removed by cropping. Crops are centred.')
    grid.addWidget(QLabel('How:', frame), 1, 0)
    grid.addWidget(method, 1, 1)
    wanted = QDoubleSpinBox(frame)
    wanted.setDecimals(4)
    wanted.setRange(0, 1e6)
    wanted.setSpecialValueText('smallest change')
    wanted.setToolTip('µm of the sample shown by 1 mm of the page. Type the same value in several figures\n'
                      'to give them all the same scale.')
    grid.addWidget(QLabel('µm per mm on the page:', frame), 2, 0)
    grid.addWidget(wanted, 2, 1)
    really_1 = QCheckBox('Images at exactly 1 µm per pixel are calibrated', frame)
    really_1.setToolTip('1 per pixel is what an image without calibration reads as, so such panels are left out\n'
                        'unless you know that 1 µm per pixel is their real size.')
    unsure = [i for i, (_p, um, why) in enumerate(found) if um is None and '1 per pixel' in why]

    def use_unsure(on):
        for i in unsure:
            item = panels.item(i)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable if on else Qt.ItemFlag.NoItemFlags)
            item.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
    really_1.toggled.connect(use_unsure)
    really_1.setVisible(bool(unsure))
    grid.addWidget(really_1, 3, 0, 1, 2)
    if not _ask(window, 'Same scale for panels', 'The same length will be equally long in the ticked panels.', frame):
        return
    _run(window, match_physical_scale, 'Same scale for panels', report=True, panels=_ticked(panels),
         method=method.currentData(), um_per_mm=wanted.value() or None, trust_1_um_per_px=really_1.isChecked())


# ---------------------------------------------------------------------------
# time stamps
# ---------------------------------------------------------------------------
def time_stamps(window):
    from pyfigures.mcp_server import add_time_stamps
    from pyfigures.panel_view import list_panels
    from pyfigures.time_stamps import StampError, frame_shown, unit_name
    entries, infos = [], []
    for p in list_panels(_figure_root(window)):
        try:
            shown, info = frame_shown(p.element)
        except StampError:
            continue
        infos.append(info)
        entries.append((f'{p.name}  frame {shown + 1} of {info["sizes"]["t"]}', p.group_path + [p.index], ''))
    if not entries:
        QMessageBox.information(window, 'Time stamps', 'No panel shows a time-lapse (an image file with several '
                                                       'time points).')
        return
    frame = QFrame(window)
    grid = QGridLayout(frame)
    panels = _panel_list(frame, entries, _selected_paths(window))
    grid.addWidget(panels, 0, 0, 1, 2)
    known = next((i for i in infos if i.get('interval') and unit_name(i.get('time_unit'))), None)
    interval = QDoubleSpinBox(frame)
    interval.setDecimals(4)
    interval.setRange(0, 1e6)
    interval.setSpecialValueText('as written in the file' if known else 'not in the file: type it')
    interval.setToolTip('Time between two frames, in the unit below. Left at 0: each file\'s own interval'
                        + (f' ({known["interval"]:g} {known["time_unit"]} in {os.path.basename(known["path"])})'
                           if known else ''))
    unit = QComboBox(frame)
    unit.addItems(['s', 'min', 'h'])
    unit.setCurrentText(unit_name(known['time_unit']) if known else 'min')
    unit.setToolTip('The unit written; an interval read from the file is converted')
    start = QDoubleSpinBox(frame)
    start.setDecimals(3)
    start.setRange(-1e6, 1e6)
    start.setToolTip('Time of the frame below, e.g. -10 when the movie starts 10 min before the treatment')
    zero = QSpinBox(frame)
    zero.setRange(1, max(i['sizes']['t'] for i in infos))
    zero.setToolTip('The frame (1 = first of the file) that has the start time')
    corner = QComboBox(frame)
    corner.addItems(['top right', 'top left', 'bottom right', 'bottom left'])
    colour = QComboBox(frame)
    colour.addItems(COLOURS)
    colour.setToolTip('auto: white or black, whichever reads on the image')
    for row, (text, widget) in enumerate((('Time between frames:', interval), ('Unit:', unit), ('Start time:', start),
                                          ('at frame:', zero), ('Corner:', corner), ('Colour:', colour)), start=1):
        grid.addWidget(QLabel(text, frame), row, 0)
        grid.addWidget(widget, row, 1)
    if not _ask(window, 'Time stamps', 'The time of the frame each ticked panel shows.', frame):
        return
    _run(window, add_time_stamps, 'Time stamps added.', panels=_ticked(panels), interval=interval.value() or None,
         unit=unit.currentText(), start=start.value(), time_zero=zero.value() - 1, corner=corner.currentText(),
         color=colour.currentText())


# ---------------------------------------------------------------------------
# blot / gel labels
# ---------------------------------------------------------------------------
class BlotPicture(RegionPicker):
    """The blot as shown (turned, not cropped): drag from the first lane to the last, with
    the top of the box where the names end; click = a height for the marker being filled."""
    clicked = Signal(float, float)

    def __init__(self, qimage, size, parent=None):
        super().__init__(qimage, size, parent, max_side=460)
        self.setToolTip('Drag a box from the centre of the first lane to the centre of the last one, its top just '
                        'above the bands.\nClick a band of the ladder to give its height to the size marker being filled.')
        self.lanes, self.marks, self.names_y = [], [], None

    def mouseReleaseEvent(self, event):
        start = self._start
        end = self._to_image(event.position() if hasattr(event, 'position') else event.pos())
        near = 4 * self.image_w / max(1, self.width())
        if start is not None and abs(end.x() - start.x()) < near and abs(end.y() - start.y()) < near:
            self._start = None
            self.region = QRectF()
            self.clicked.emit(start.x(), start.y())
            self.update()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        from pyfigures.gui.theme import ui_colors
        sx, sy = self.width() / max(1, self.image_w), self.height() / max(1, self.image_h)
        painter = QPainter(self)
        painter.setPen(QPen(QColor(ui_colors()['danger']), 2))
        top = 0 if self.names_y is None else self.names_y * sy
        for x in self.lanes:
            painter.drawLine(QPointF(x * sx, top), QPointF(x * sx, top + 14))
        for y in self.marks:
            painter.drawLine(QPointF(0, y * sy), QPointF(14, y * sy))
        painter.end()


class BlotForm(QFrame):
    """Lane names with their positions, size markers with their heights."""

    def __init__(self, qimage, view, parent=None):
        super().__init__(parent)
        self.view = view
        grid = QGridLayout(self)
        self.picture = BlotPicture(qimage, (view.full_w, view.full_h), self)
        grid.addWidget(self.picture, 0, 0, 9, 1)
        width = view.right - view.left

        def position(value, lo, hi, tip):
            box = QDoubleSpinBox(self)
            box.setDecimals(1)
            box.setRange(lo, hi)
            box.setValue(value)
            box.setToolTip(tip)
            return box
        self.names = QLineEdit(self)
        self.names.setPlaceholderText('WT, KO 1, KO 2, rescue')
        self.names.setToolTip('One name per lane, separated by commas; nothing between two commas = a lane without '
                              'a name')
        self.first = position(view.left + 0.2 * width, view.left, view.right, 'Centre of the first lane, in image pixels')
        self.last = position(view.left + 0.9 * width, view.left, view.right, 'Centre of the last lane, in image pixels')
        self.names_y = position(0, 0, view.bottom, 'Where the names end, in image pixels from the top; 0 = at the top '
                                                   'edge of the picture')
        self.names_y.setSpecialValueText('top edge')
        self.angle = QComboBox(self)
        for text, value in (('slanted (45°)', 45), ('horizontal', 0), ('upright (90°)', 90)):
            self.angle.addItem(text, value)
        self.colour = QComboBox(self)
        self.colour.addItems(COLOURS)
        self.colour.setToolTip('auto: black or white, whichever reads on the image')
        for row, (text, widget) in enumerate((('Lane names:', self.names), ('First lane x:', self.first),
                                              ('Last lane x:', self.last), ('Names end at y:', self.names_y),
                                              ('Direction:', self.angle), ('Colour:', self.colour))):
            grid.addWidget(QLabel(text, self), row, 1)
            grid.addWidget(widget, row, 2)
        self.lanes = self._table(['Lane', 'x (px)'], 'Evenly spaced between the first and the last lane; type another '
                                                     'x to move one name')
        self.markers = self._table(['kDa', 'y (px)'], 'Type a size, then click its band on the picture (or type y)')
        for _ in range(8):
            self.markers.insertRow(self.markers.rowCount())
        self.markers.setCurrentCell(0, 0)
        grid.addWidget(QLabel('Lanes:', self), 6, 1)
        grid.addWidget(QLabel('Size markers:', self), 6, 2)
        tables = QHBoxLayout()
        tables.addWidget(self.lanes)
        tables.addWidget(self.markers)
        grid.addLayout(tables, 7, 1, 1, 2)
        more = QPushButton('Add a marker row', self)
        more.clicked.connect(lambda: self.markers.insertRow(self.markers.rowCount()))
        grid.addWidget(more, 8, 2)
        self.names.textChanged.connect(self.space_lanes)
        self.first.valueChanged.connect(self.space_lanes)
        self.last.valueChanged.connect(self.space_lanes)
        self.names_y.valueChanged.connect(self.show_places)
        self.lanes.itemChanged.connect(self.show_places)
        self.markers.itemChanged.connect(self.show_places)
        self.picture.regionChanged.connect(self._dragged)
        self.picture.clicked.connect(self._clicked)

    def _table(self, titles, tip):
        table = QTableWidget(0, 2, self)
        table.setHorizontalHeaderLabels(titles)
        table.setToolTip(tip)
        table.verticalHeader().hide()
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setMinimumWidth(210)
        return table

    @staticmethod
    def _cell(table, row, column) -> str:
        item = table.item(row, column)
        return item.text().strip() if item is not None else ''

    def lane_names(self) -> list:
        text = self.names.text().strip()
        return [n.strip() for n in text.split(',')] if text else []

    def space_lanes(self, *_):
        """Names of the line, at x evenly spaced from the first lane to the last."""
        from pyfigures.blot_labels import lane_positions
        names = self.lane_names()
        self.lanes.blockSignals(True)
        self.lanes.setRowCount(len(names))
        for row, (name, x) in enumerate(zip(names, lane_positions(len(names), self.first.value(), self.last.value()))):
            label = QTableWidgetItem(name)
            label.setFlags(Qt.ItemFlag.ItemIsEnabled)        # edited in the line above
            self.lanes.setItem(row, 0, label)
            self.lanes.setItem(row, 1, QTableWidgetItem(f'{x:.1f}'))
        self.lanes.blockSignals(False)
        self.show_places()

    def show_places(self, *_):
        def numbers(table):
            out = []
            for row in range(table.rowCount()):
                try:
                    out.append(float(self._cell(table, row, 1).replace(',', '.')))
                except ValueError:
                    pass
            return out
        self.picture.lanes, self.picture.marks = numbers(self.lanes), numbers(self.markers)
        self.picture.names_y = self.names_y.value() or None
        self.picture.update()

    def _dragged(self, x, y, w, _h):
        self.first.setValue(x)
        self.last.setValue(x + w)
        self.names_y.setValue(y)

    def _clicked(self, _x, y):
        row = max(0, self.markers.currentRow())
        self.markers.setItem(row, 1, QTableWidgetItem(f'{y:.1f}'))
        if row + 1 < self.markers.rowCount():
            self.markers.setCurrentCell(row + 1, 0)

    def values(self) -> dict:
        """The tool's arguments. Raises ValueError naming the cell that is not a number."""
        def number(text, what):
            try:
                return float(text.replace(',', '.'))
            except ValueError:
                raise ValueError(f'{what}: "{text}" is not a position in pixels.') from None
        lanes = self.lane_names()
        lane_x = [number(self._cell(self.lanes, r, 1), f'Lane {name or r + 1}') for r, name in enumerate(lanes)]
        markers = []
        for r in range(self.markers.rowCount()):
            label, y = self._cell(self.markers, r, 0), self._cell(self.markers, r, 1)
            if label and not y:
                raise ValueError(f'Size marker {label}: click its band on the picture, or type its y.')
            if y and not label:
                raise ValueError(f'The size marker at y {y} has no size.')
            if label:
                markers.append([label, number(y, f'Size marker {label}')])
        return dict(lanes=lanes or None, lane_x=lane_x or None, lane_y=self.names_y.value() or None,
                    angle=self.angle.currentData(), markers=markers or None, color=self.colour.currentText())


def _as_shown(panel):
    """The panel's picture turned as in the figure, not cropped."""
    if getattr(panel, 'qimage', None) is None:
        panel.update_qimage()
    image = panel.qimage
    if panel.theta:
        image = image.convertToFormat(QImage.Format.Format_ARGB32).transformed(
            QTransform().rotate(float(panel.theta)), Qt.TransformationMode.SmoothTransformation)
    return image


def blot_labels(window):
    from pyfigures.mcp_server import add_blot_labels
    from pyfigures.panel_view import View
    found = window._selected_image_panel('add the blot labels')
    if not found:
        return
    panel, group_path, image_index = found
    view = View(panel.get_raw_size(), panel.theta,
                [getattr(panel, f'crop_{s}', 0) for s in ('left', 'right', 'top', 'bottom')], panel.scale)
    form = BlotForm(_as_shown(panel), view, window)
    while _ask(window, 'Blot / gel labels', 'Drag on the picture from the first lane to the last; click a band of the '
                                            'ladder for each size marker.', form):
        try:
            values = form.values()
        except ValueError as e:
            QMessageBox.warning(window, 'Blot / gel labels', str(e))
            continue
        said = _run(window, add_blot_labels, 'Blot labels added.', group_path=group_path, image_index=image_index,
                    **values)
        if not said.startswith('ERROR'):   # else nothing was changed: ask again
            break
    form.deleteLater()
