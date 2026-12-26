from batoolset.settings.global_settings import set_UI # set the UI to qtpy
set_UI()
from pyfigures.gui.lutmultiselector import LutWidget
from pyfigures import connectors as _connectors
_connectors.install()      # sticky connectors, insets that follow their ROI (also when run alone)
import matplotlib.pyplot as plt
import numpy as np
from batoolset.img import guess_dimensions
from batoolset.strings.tools import reload_string_list, find_letter_before_h
# import pzfconfig # this is to store the path to be used for the consolidated files
from pyfigures.gui.scalebareditor import ScaleBarEditor
from pyfigures.gui.zoom_links import zoom_links, follow_zoom_links
from pyfigures.gui import editor_interaction as EI
from pyfigures.arrowheads import ARROWHEAD_ONLY, make_head_only
from pyfigures.gui.widget_for_inset import InsetWidget
import traceback
from batoolset.drawings.shapes.rectangle2d import Rectangle2D
from batoolset.GUI.open import OpenFileOrFolderWidget
from batoolset.pyqts.tools import check_antialiasing, get_shape_after_rotation_and_crop, \
    get_original_shape_from_rect_and_angle, get_centroid, create_dim_slider, clear_layout
from pyfigures.gui.ctrl_key import getCtrlModifier, getCtrlModifierAsString
from batoolset.serializations.tools import clone_object
from pyfigures.flip import legacy_state as legacy_flip_state
from batoolset.GUI.customdialog import CustomDialog
from batoolset.icons.tools import get_icon
import sys
import os
import math
import qtawesome as qta
from functools import partial
from qtpy.QtGui import QPalette, QPainter, QColor, QIcon, QPen,QKeySequence, QMouseEvent,QImage,QTransform
from qtpy.QtSvg import QSvgGenerator
from qtpy.QtWidgets import QMenu, QApplication, QMainWindow, QPushButton, QWidget, QLabel,QCheckBox, QScrollArea,QWidget, \
    QAction, QProgressBar, QDockWidget, QSpinBox, QComboBox, QGridLayout, QDialog, QGroupBox, QDoubleSpinBox, QColorDialog, QVBoxLayout,QFormLayout,QHBoxLayout,QToolButton,QFrame,QTabWidget,QTextEdit,QShortcut,QLineEdit, QSizePolicy, QMessageBox, QSlider, QListWidget, QRadioButton, QButtonGroup
from batoolset.drawings.shapes.Position import Position
from pyfigures.gui.textEditWatcher import TextEditWatcher
from batoolset.drawings.shapes.group import Group, set_to_size
from batoolset.GUI.list_gui import ListGUI
from batoolset.drawings.shapes.polygon2d import Polygon2D
from batoolset.drawings.shapes.line2d import Line2D
from batoolset.drawings.shapes.scalebar import ScaleBar
from batoolset.drawings.shapes.square2d import Square2D
from batoolset.drawings.shapes.ellipse2d import Ellipse2D
from batoolset.drawings.shapes.circle2d import Circle2D
from batoolset.drawings.shapes.freehand2d import Freehand2D
from batoolset.drawings.shapes.rectangle2d import Rectangle2D
from batoolset.drawings.shapes.point2d import Point2D
from batoolset.drawings.shapes.polyline2d import PolyLine2D
from batoolset.drawings.shapes.image2d import Image2D
from qtpy.QtCore import QPointF, QRectF, Qt, QRect, QSize, QPoint, QPointF, QTimer,Signal
from batoolset.drawings.shapes.txt2d import TAText2D
from batoolset.figure.alignment import updateBoudingRect, setToHeight, setToWidth2
from pyfigures.gui.simple_text_editor import TextEditor
from batoolset.tools.logger import TA_logger # logging

logger = TA_logger()

__DEBUG__ = False

class VectorialDrawPane2(QWidget):

    FIT_TO_WIDTH = 0
    FIT_TO_HEIGHT = 1
    line_styles = [Qt.SolidLine, Qt.DashLine, Qt.DashDotLine, Qt.DotLine, Qt.DashDotDotLine, Qt.CustomDashLine]

    shapeAdded = Signal() # add a signal that emits when shapes are added
    selectionChanged = Signal() # add a signal that emits when there is a new selection
    shapeChanged = Signal()
    scaleChanged = Signal(float)   # the zoom label of the editor follows it
    # TODO change parameters
    def __init__(self, parent=None, demo=False, background=None):
        super(QWidget, self).__init__(parent)
        # takes the keyboard when clicked: the arrow keys nudge the selected shapes
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

        self.ctrl_key = getCtrlModifierAsString()

        self.default_page_width = 512  # TODO change this at some point
        self.default_page_height = 768  # TODO change this at some point
        # color parameters for shape drawing
        self.contour_color = QColor(255, 255, 255)
        self.fill_color = None
        self.opacity = 1
        self.stroke = 0.65
        self.theta = 0
        self.positions = None
        self.shapes = []
        self.currently_drawn_shape = None
        self.shape_to_draw = Rectangle2D # None # Rectangle2D
        # significance-bracket tool: a horizontal drag places a stats bracket
        # (a 4-vertex PolyLine2D) + a centred label (TAText2D). Both already
        # serialize, so no new shape class is needed.
        self._bracket_mode = False
        self._bracket_dragging = False
        self.selected_shape = []
        self.background = background # this will code for the bg image over which we will always draw over --> TODO
        self.rotate_n_crop_polygon = None
        self.rotate_n_crop_lines = None  # {side: (QPointF, QPointF)} for color-coded borders
        # where image pixel (0, 0) is drawn: moved right/down when a rotated crop
        # frame reaches past the image's top / left edge, so it is all visible
        self.view_origin = QPointF(0, 0)
        self.crops = [] # this will contain all the crops the user generated so that they can be exported easily!!!
        self.add_text_button = None
        self.filter_out_unwanted_shapes_based_on_distance = True # if set to True the tool will attempt to filter accidental drawings by the user (based on distance between draw points)

        # default scaling parameters # maybe allow users to set them
        self.scale = 1.0
        # a whole 8192 px image must fit a window (it needs ~0.06): 0.1 did not
        self.min_scaling_factor = 0.01
        self.max_scaling_factor = 20
        self.zoom_increment = 0.05
        self.zoom_factor = 1.25        # each zoom step multiplies: +0.05 did nothing visible on big images

        # Ctrl+Z: snapshots of the annotations (list + geometry) before each edit
        self._undo = []
        self._press_snapshot = None
        self._drag_endpoint = None     # 1 / 2 while an end of the selected line is dragged
        self._drag_box = None          # the handle of the selected rectangle / ellipse being dragged
        self._crop_grab = None         # a crop side / corner / 'move' being dragged
        self.crop_controller = None    # MainWindow while the Rotate + Crop tab is shown
        self.inset_geometry = None     # MainWindow: an inset's corners as the figure draws it

        # line style parameters
        self.line_style = None

        # arrowhead parameters
        self.arrowhead_width_scaler = 4
        self.arrowhead_height_scaler = 12
        self.drawing_mode = True
        # KEEP IMPORTANT required to track mouse even when not clicked
        self.setMouseTracking(True)  # KEEP IMPORTANT

        # demo = True
        if demo:
          from pyfigures.gui.keep_tst_images_for_pzf import demo_img
          self.background = demo_img()

        # self.update_size()
        # self.update()


    def set_scale(self, scale):
        # same scale nothing to do
        if scale == self.scale:
            return
        if scale >= self.max_scaling_factor:
            self.scale = self.max_scaling_factor
            logger.warning('Zoom exceeds max_scaling_factor --> ignoring')
        elif scale <= self.min_scaling_factor:
            self.scale = self.min_scaling_factor
            logger.warning('Zoom is below min_scaling_factor --> ignoring')
        else:
            self.scale = scale
        self.update_size()
        self.update()
        self.scaleChanged.emit(self.scale)


    def _image_point(self, event):
        """The mouse position in image pixels."""
        return event.position() / self.scale - self.view_origin

    def frame_extent(self):
        """(origin, bottom-right) for the rotated crop frame, in image pixels:
        the origin keeps its top / left part on screen (user report 2026-11-05)."""
        if not self.rotate_n_crop_lines:
            return QPointF(0, 0), None
        pts = [p for pair in self.rotate_n_crop_lines.values() for p in pair]
        origin = QPointF(max(0.0, -min(p.x() for p in pts)), max(0.0, -min(p.y() for p in pts)))
        return origin, QPointF(max(p.x() for p in pts), max(p.y() for p in pts))

    def updateBoudingRect(self):
        objects = []
        if self.background:
            objects.append(self.background)
        objects.extend(self.shapes)


        return updateBoudingRect(*objects)

    # pas trop dur en fait
    def scale_to_window(self, window_size, mode=FIT_TO_WIDTH, scroll_size=20):
        if window_size is not None:
            bounds = self.updateBoudingRect() #updateBoudingRect(*self.shapes)
            if mode == self.FIT_TO_WIDTH:
                scaling_to_fit = (window_size.width() - scroll_size) / bounds.width()
            else:
                scaling_to_fit = (window_size.height() - scroll_size) / bounds.height()
            self.set_scale(scaling_to_fit)

    def duplicate(self):
        if self.selected_shape is not None:
            self.push_undo()
            copy = clone_object(self.selected_shape)

            if isinstance(copy, list):
                self.selected_shape = copy
                self.background.annotations.extend(copy)
            else:
                self.selected_shape = [copy]  # do select drawn shape
                self.background.annotations.append(copy)

            self.shapeAdded.emit()
            # print('duplicated copy',type(copy), copy)
            self.selectionChanged.emit()

    def reset_scale(self):
        self.set_scale(1)

    def zoom_in(self):
        self.set_scale(self.scale * self.zoom_factor)

    def zoom_out(self):
        self.set_scale(self.scale / self.zoom_factor)

    def wheelEvent(self, event):
        """Ctrl + wheel zooms; the plain wheel still scrolls."""
        if event.modifiers() & getCtrlModifier():
            if event.angleDelta().y() > 0:
                self.zoom_in()
            elif event.angleDelta().y() < 0:
                self.zoom_out()
            event.accept()
            return
        event.ignore()

    # -- undo ----------------------------------------------------------------
    def _current_snapshot(self):
        crops = None
        if self.crop_controller is not None:
            try:
                crops = self.crop_controller.current_crops()
            except Exception:
                crops = None
        return (EI.snapshot(self.shapes), crops)

    def push_undo(self, snap=None):
        """Remember the annotations as they are now (or *snap*, taken before
        the edit) so Ctrl+Z can put them back."""
        self._undo.append(snap if snap is not None else self._current_snapshot())
        del self._undo[:-EI.UNDO_DEPTH]

    def _same(self, a, b):
        return a[1] == b[1] and EI.same_snapshot(a[0], b[0])

    def undo(self):
        """Undo the last move / drawing / deletion / crop drag. True if
        something was undone."""
        while self._undo:
            snap = self._undo.pop()
            if self._same(snap, self._current_snapshot()):
                continue                       # nothing changed since that one
            shapes_snap, crops = snap
            EI.apply_snapshot(self.shapes, shapes_snap)
            if self.background is not None and self.background.annotations is not self.shapes:
                self.background.annotations[:] = self.shapes
            if crops is not None and self.crop_controller is not None:
                self.crop_controller.restore_crops(crops)
            self.selected_shape = [s for s in (self.selected_shape or []) if any(s is t for t in self.shapes)]
            self.currently_drawn_shape = None
            self.selectionChanged.emit()
            self.shapeChanged.emit()
            self.update_size()
            self.update()
            return True
        return False

    def _insets_at_figure_position(self):
        """[(inset, corners)] for the placed insets the figure draws elsewhere
        than this raw view does (the panel is cropped or rotated)."""
        if self.inset_geometry is None or not self.background or not self.background.annotations:
            return []
        out = []
        for a in self.background.annotations:
            if isinstance(a, Image2D) and getattr(a, 'placement', None) is not None:
                try:
                    corners = self.inset_geometry(a)
                except Exception:
                    corners = None
                if corners:
                    out.append((a, corners))
        return out

    def _draw_inset_at(self, painter, inset, corners):
        tl, tr = corners[0], corners[1]
        width = math.hypot(tr.x() - tl.x(), tr.y() - tl.y())
        if width <= 0:
            return
        angle = math.degrees(math.atan2(tr.y() - tl.y(), tr.x() - tl.x()))
        try:
            inset._sync_display_from_parent(self.background)
        except Exception:
            logger.debug('ignored', exc_info=True)
        # drawn with its parent (for the border), which sizes it as a fraction of the
        # parent's width: the fraction giving the figure's width here
        fraction = inset.fraction_of_parent_image_width_if_image_is_inset
        inset.fraction_of_parent_image_width_if_image_is_inset = width / max(1e-6, self.background.width(all=True))
        inset.set_to_scale(1)
        inset.set_to_scale(inset.width(all=True) / width)
        inset.setTopLeft(0, 0)
        painter.save()
        painter.translate(tl)
        painter.rotate(angle)
        try:
            inset.draw(painter=painter, parent=self.background)
        finally:
            painter.restore()
            inset.fraction_of_parent_image_width_if_image_is_inset = fraction
            inset.setTopLeft(tl.x(), tl.y())      # selecting / dragging it uses its rect

    def nudge(self, dx, dy):
        """Move the selected shapes by (dx, dy) image pixels (arrow keys: 1 px, with
        Shift 10 px); one undo step per press. MCP: move_annotations."""
        if not self.selected_shape or self.currently_drawn_shape is not None:
            return False
        self.push_undo()
        delta = QPointF(dx, dy)
        for shape in self.selected_shape:
            links = zoom_links(self.shapes, shape, moving=self.selected_shape)
            shape.translate(delta)
            if links:
                follow_zoom_links(links, delta)
        self.update_size()
        self.update()
        self.shapeChanged.emit()
        return True

    def event(self, event):
        # the figure window's arrow-key shortcuts (move panels) must not take the arrows
        # while shapes are selected here
        from qtpy.QtCore import QEvent
        if event.type() == QEvent.Type.ShortcutOverride and self.selected_shape and event.key() in (
                Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        steps = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        step = steps.get(event.key())
        if step and self.selected_shape:
            big = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            if self.nudge(step[0] * big, step[1] * big):
                event.accept()
                return
        super().keyPressEvent(event)

    def _single_selected_line(self):
        if self.selected_shape and len(self.selected_shape) == 1 and isinstance(self.selected_shape[0], Line2D):
            return self.selected_shape[0]
        return None

    _BOX_SHAPES = ('Rectangle2D', 'Rect2D', 'Square2D', 'Ellipse2D', 'Circle2D')

    def _single_selected_box(self):
        """The one selected rectangle, square, ellipse or circle (not rotated): it
        gets 8 resize handles, as a line gets its end handles."""
        if not self.selected_shape or len(self.selected_shape) != 1:
            return None
        shape = self.selected_shape[0]
        if type(shape).__name__ not in self._BOX_SHAPES or (getattr(shape, 'theta', 0) or 0):
            return None
        return shape

    def color_picker(self, method_to_set_color):
        try:
            dialog = QColorDialog(self)
            dialog.show()
            result = dialog.exec_()
        except Exception:
            logger.error('TODO here reimplement that')
            result =True

        if result == QDialog.Accepted:
            c = dialog.selectedColor()
            if c.isValid():  # make sure the user did not cancel otherwise ignore # useless with current code
                self.sender().setStyleSheet("background-color: " + str(c.name()))
                self.sender().setText(c.name())
                method_to_set_color(c)
        elif result == QDialog.Rejected:
            pass
        else:
            self.sender().setStyleSheet('background-color: none;')
            self.sender().setText('None')
            method_to_set_color(None)
            # return None

    def change_shape(self):
        sender = self.sender().toolTip().lower()

        # any other tool cancels an in-progress bracket placement
        self._bracket_mode = False
        self._bracket_dragging = False
        self._head_only = False

        if 'arrowhead' in sender:
            # an arrow whose line is shorter than its head: only the head shows
            self._head_only = True
            self.shape_to_draw = partial(Line2D, arrow=True, arrowhead_width_scaler=ARROWHEAD_ONLY[0],
                                         arrowhead_height_scaler=ARROWHEAD_ONLY[1])
        elif 'bracket' in sender or 'accolade' in sender:
            # significance bracket: handled by the dedicated drag branch in the
            # mouse handlers (shape_to_draw stays None so the box-shape path is inert)
            self._bracket_mode = True
            self.shape_to_draw = None
        elif 'square' in sender:
            self.shape_to_draw = Square2D
        elif 'rect' in sender:
            self.shape_to_draw = Rectangle2D
        elif 'elli' in sender:
            self.shape_to_draw = Ellipse2D
        elif 'ircle' in sender:
            self.shape_to_draw = Circle2D
        elif 'point' in sender:
            self.shape_to_draw = Point2D
        elif 'free' in sender or 'hand' in sender:
            self.shape_to_draw = Freehand2D
        elif 'poly' in sender and 'line' in sender:
            self.shape_to_draw = PolyLine2D
        elif 'poly' in sender and 'gon' in sender:
            self.shape_to_draw = Polygon2D
        elif 'line' in sender:
            self.shape_to_draw = Line2D
        elif 'arrow' in sender and not 'ual' in sender:
            self.shape_to_draw = partial(Line2D, arrow=True)
        elif 'arrow' in sender and 'ual' in sender:
            self.shape_to_draw = partial(Line2D, arrow=True, arrow_at_both_ends=True)
        elif 'oating' in sender:
            self.shape_to_draw = partial(TAText2D, text='<font color=#66FF66>Your text here</font>', placement=None)
        elif 'cale' in sender:
            self.shape_to_draw = partial(ScaleBar, bar_width_in_units=100, legend=TAText2D(''), placement='bottom-right')
        else:
            print(sender, 'Shape not supported yet!!!')
            self.shape_to_draw = None

    # ── significance bracket ────────────────────────────────────────────────
    def _resolve_contour_color(self):
        """Current contour colour as a 0xRRGGBB int (mirrors the box-shape path);
        defaults to white when nothing is set."""
        c = self.contour_color
        if isinstance(c, QColor):
            return int(c.name().replace('#', ''), 16)
        if c is None:
            return 0xFFFFFF
        return c

    def _make_bracket_polyline(self, p1, p2):
        """A stats bracket as a 4-vertex PolyLine2D: down-tick, across, down-tick.
        Built from the drag box (x1..x2 = horizontal extent, bar at the top edge)."""
        x1 = min(p1.x(), p2.x())
        x2 = max(p1.x(), p2.x())
        y = min(p1.y(), p2.y())            # bar sits at the top of the drag
        tick = max(6.0, 0.15 * abs(x2 - x1))
        stroke = self.stroke if self.stroke else 0.65
        return PolyLine2D(x1, y + tick, x1, y, x2, y, x2, y + tick,
                          color=self._resolve_contour_color(), stroke=stroke)

    def _commit_bracket(self, p1, p2):
        """Append the bracket polyline (+ optional centred label) to self.shapes."""
        if p1 is None or p2 is None:
            return
        if math.hypot(p2.x() - p1.x(), p2.y() - p1.y()) < 3:
            return  # ignore an accidental click
        poly = self._make_bracket_polyline(p1, p2)
        self.push_undo()
        self.shapes.append(poly)

        from qtpy.QtWidgets import QInputDialog
        text, ok = QInputDialog.getText(
            self, 'Significance label',
            'Label (e.g. *, **, n.s., p<0.001) — leave empty for none:', text='*')
        if ok and text.strip():
            label = TAText2D(text=text.strip(), placement=None)
            font_pt = 12
            try:
                fs = label.getFontSize()
                if fs:
                    font_pt = fs
            except Exception:
                logger.debug('ignored', exc_info=True)
            half_w = 0.25 * font_pt * max(1, len(text.strip()))
            x1 = min(p1.x(), p2.x())
            x2 = max(p1.x(), p2.x())
            y = min(p1.y(), p2.y())
            cx = (x1 + x2) / 2.0
            label.setTopLeft(QPointF(cx - half_w, y - font_pt * 1.8))
            self.shapes.append(label)

        self.shapeAdded.emit()
        self.selected_shape = [poly]
        self.selectionChanged.emit()

    def __save_selection_position(self):
        self.positions = None
        if self.selected_shape is None or not self.selected_shape:
            return self.positions
        self.positions = [img.topLeft() for img in self.selected_shape]

    def __restore_selection_position(self):
        if self.selected_shape is None  or not self.selected_shape:
            return
        if self.positions is None:
            return
        for pos in range(len(self.positions)):
            self.selected_shape[pos].setTopLeft(self.positions[pos])

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            self._paint(painter)
        finally:
            # an error while painting left the painter active: Qt crashed natively a
            # moment later (as the main canvas did); the error itself still goes up
            painter.end()

    def _settle_annotations(self):
        """Labels, scale bars and insets find their place while they are drawn: one pass
        first, on nothing, so that the pass on screen has them placed. (The whole panel,
        its image or plot included, was drawn twice at each repaint for this.)"""
        if not getattr(self.background, 'annotations', None):
            return
        image = QImage(100, 100, QImage.Format_RGB32)
        painter = QPainter(image)
        try:
            painter.save()
            self.background.draw_annotations(painter, parent=None, restore_painter_in_the_end=True)
        except Exception:
            traceback.print_exc()
        finally:
            painter.end()

    def _paint(self, painter):
        painter.setOpacity(1)
        visibleRect = None

        if self.background:
            self._settle_annotations()

        painter.save()
        if self.scale != 1.0:
            painter.scale(self.scale, self.scale)
        if self.view_origin.x() or self.view_origin.y():
            painter.translate(self.view_origin)

        if self.background is not None:
            self.background.draw_bg(painter, parent=None, restore_painter_in_the_end=False)
            moved = self._insets_at_figure_position()
            if moved:
                # a cropped / rotated panel: its insets sit in the crop window (and stay
                # upright) in the figure; drawn there, lines to them meet them here too
                annotations = self.background.annotations
                self.background.annotations = [a for a in annotations if not any(a is m for m, _c in moved)]
                try:
                    self.background.draw_annotations(painter, parent=None, restore_painter_in_the_end=True)
                finally:
                    self.background.annotations = annotations
                for inset, corners in moved:
                    self._draw_inset_at(painter, inset, corners)
            else:
                self.background.draw_annotations(painter, parent=None, restore_painter_in_the_end=True)
        else:
            pass

        if self.rotate_n_crop_polygon and not self.rotate_n_crop_lines:
            # (the coloured frame below is the rotated outline; this cyan one stayed upright)
            painter.save()
            pen = QPen(Qt.cyan, 2)
            painter.setPen(pen)
            painter.drawPolygon(self.rotate_n_crop_polygon)
            painter.restore()

        if self.rotate_n_crop_lines:
            painter.save()
            _CROP_COLORS = {
                'left':   QColor('#e74c3c'),
                'right':  QColor('#3498db'),
                'top':    QColor('#2ecc71'),
                'bottom': QColor('#f39c12'),
            }
            for side, (p1, p2) in self.rotate_n_crop_lines.items():
                painter.setPen(QPen(_CROP_COLORS[side], 2))
                painter.drawLine(p1, p2)
            painter.restore()

        for shape in self.shapes:
            if visibleRect is not None:
                # only draws if in visible rect
                if shape.boundingRect().intersects(QRectF(visibleRect)):
                    sel = shape.draw(painter)
            else:
                sel = shape.draw(painter)

        if self.currently_drawn_shape is not None:
            self.currently_drawn_shape.draw(painter)

        if self._bracket_mode and self._bracket_dragging \
                and self.firstPoint is not None and self.lastPoint is not None:
            self._make_bracket_polyline(self.firstPoint, self.lastPoint).draw(painter)

        sel = self.create_master_rect()

        # draw a selection on top of everything else
        self.draw_sel(sel,painter)
        if self.crop_controller is not None:
            # Rotate + Crop tab: the crop rectangle can be grabbed at these squares (or inside)
            painter.save()
            painter.setOpacity(1)
            painter.setPen(QPen(QColor(0, 0, 0), 1 / max(self.scale, 1e-6)))
            painter.setBrush(QColor(255, 255, 255))
            h = EI.HANDLE_PX * 0.8 / max(self.scale, 1e-6)
            for p in self.crop_controller.crop_handles():
                painter.drawRect(QRectF(p.x() - h, p.y() - h, 2 * h, 2 * h))
            painter.restore()
        line = self._single_selected_line()
        if line is not None:
            # end handles: drag one to move that end (the rest of the line moves the whole line)
            painter.save()
            painter.setOpacity(1)
            painter.setPen(QPen(QColor(0xFF0000), 1.5 / max(self.scale, 1e-6)))
            painter.setBrush(QColor(255, 255, 255))
            for r in EI.handle_rects(line, self.scale):
                painter.drawRect(r)
            painter.restore()
        box = self._single_selected_box()
        if box is not None and self.crop_controller is None:
            # resize handles on the corners and edge middles: hollow, so the shape
            # stays visible under them (a tiny ROI disappeared under white squares)
            painter.save()
            painter.setOpacity(1)
            painter.setPen(QPen(QColor(0xFF0000), 1.2 / max(self.scale, 1e-6)))
            painter.setBrush(QColor(255, 255, 255, 60))
            for r in EI.box_handle_rects(box, self.scale):
                painter.drawRect(r)
            painter.restore()

        painter.restore()

    def draw_sel(self, sel, painter, col=QColor(0xFF0000)):
        if sel is not None and self.shapes:
            # 2 screen pixels at any zoom (a thick frame hid tiny ROIs), in dashes of its
            # colour alternating with black: a red dash-dot frame vanished on red images
            # (user, 2026-11-17)
            from pyfigures.gui.selection_style import draw_two_tone_rect
            painter.setOpacity(1)
            draw_two_tone_rect(painter, sel, col, 2, cosmetic=True)

    def group_contains(self, x, y):
        # checks if master rect for group contains click
        # get bounds and create union and compare
        master_rect = self.create_master_rect()
        if master_rect is None:
            return False
        return master_rect.contains(int(x), int(y))

    def create_master_rect(self):
        master_rect = None
        if self.selected_shape:
            for shape in self.selected_shape:
                if master_rect is None:
                    # master_rect = shape.boundingRect()
                    master_rect = shape.getRect(all=True)
                else:
                    # master_rect = master_rect.united(shape.boundingRect())
                    master_rect = master_rect.united(shape.getRect(all=True))
        return master_rect

    def set_rotation(self, theta, ignore=False):
        if theta is not None:
            self.theta = theta
        if ignore:
            return
        if self.selected_shape:
            for shape in self.selected_shape:
                if not isinstance(shape, Group) and not isinstance(shape,Point2D) and not isinstance(shape, Circle2D):
                    shape.theta = self.theta
            self.update()

    def set_opacity(self, opacity, ignore=False):
        if opacity is not None:
            if opacity >= 2:
                opacity /= 100
            if opacity < 0:
                logger.error('opacity must be between 0 and 1 or 0 and 100')
                return
            self.opacity = opacity
        if ignore:
            return
        if self.selected_shape:
            for shape in self.selected_shape:
                if not isinstance(shape, Group):
                    shape.set_opacity(self.opacity)
            self.update()

    def set_stroke(self, stroke, ignore=False):
        if stroke is not None:
            self.stroke = stroke
        if ignore:
            return
        if self.selected_shape:
            for shape in self.selected_shape:
                if not isinstance(shape, Group):
                    shape.stroke = self.stroke
            self.update()

    def set_fill_color(self, fill_color, ignore=False):
        self.fill_color = fill_color
        if self.fill_color:
            if isinstance(self.fill_color, QColor):
                self.fill_color = self.fill_color.rgb()&0xFFFFFF
        if ignore:
            return
        if self.selected_shape:
            for shape in self.selected_shape:
                if not isinstance(shape, Group):
                    shape.fill_color = self.fill_color
            self.update()
            self.shapeChanged.emit()
        else:
            if self.background is not None:
                self.background.fill_color = self.fill_color
                self.update()
                self.shapeChanged.emit()

    def set_contour_color(self, contour_color, ignore=False):
        self.contour_color = contour_color
        if self.contour_color:
            if isinstance(self.contour_color, QColor):
                self.contour_color = self.contour_color.rgb() & 0xFFFFFF
        else:
            self.contour_color=0xFFFFFF # do not allow no color
        if ignore:
            return
        if self.selected_shape:
            for shape in self.selected_shape:
                if not isinstance(shape, Group):
                    shape.color = self.contour_color
            self.update()
            self.shapeChanged.emit()

    def set_arrowhead_size(self, width, height, ignore=False):
        self.arrowhead_width_scaler = width
        self.arrowhead_height_scaler = height
        if ignore:
            return
        if self.selected_shape:
            smthg_changed= False
            for shape in self.selected_shape:
                if isinstance(shape, Line2D):
                    if shape.arrow:
                        shape.arrowhead_width_scaler = self.arrowhead_width_scaler
                        shape.arrowhead_height_scaler = self.arrowhead_height_scaler
                        smthg_changed=True
            if smthg_changed:
                self.update()


    def set_line_style(self, style, ignore=False):
        '''allows lines to be dashed or dotted or have custom pattern

        :param style: a list of numbers or any of the following Qt.SolidLine, Qt.DashLine, Qt.DashDotLine, Qt.DotLine, Qt.DashDotDotLine but not Qt.CustomDashLine, Qt.CustomDashLine is assumed by default if a list is passed in. None is also a valid value that resets the line --> assume plain line
        :return:
        '''

        # TODO add more controls or do it in a more comprehensive way
        if isinstance(style, list):
            if len(style) % 2 != 0:
                logger.error('Dash pattern not of even length --> ignoring, try 1,4 or 1,4,5,4 or alike')
                return
        else:
            if style not in self.line_styles[:-1]:
                logger.error('Unknonw Dash pattern --> ignoring')
                return

        self.line_style = style
        if ignore:
            return
        # if style is a list then assume custom pattern otherwise apply solidline
        if self.selected_shape:
            for shape in self.selected_shape:
                shape.set_line_style(self.line_style)
            self.update()

    # i guess this needs a recode but see later
    def bring_to_front(self):
        # print('bring sel to front')
        if self.selected_shape:
            self.shapes = [e for e in self.shapes if e not in self.selected_shape]
            self.shapes.extend(self.selected_shape)
        self.update()

    def send_to_back(self):
        # print('send to back')
        if self.selected_shape:
            self.shapes = [e for e in self.shapes if e not in self.selected_shape]
            # TODO maybe I should keep the original order in the list, but ok for now and no big deal
            for shape in self.selected_shape:
                self.shapes.insert(0, shape)
        self.update()

    def move_to_origin(self): # TODO --> make this fire an orderChanged like for the list and add a listener -−> that should do the job
        if self.selected_shape:
            for shape in self.selected_shape:
                shape.setTopLeft(QPointF(0,0))  # TODO fix setTopLeft that it always works the same for every shapes and takes point or values here 0,0 does not work for some shapes dunno which
        self.update()

    def erode(self):
        # only lines can erode; other shapes are skipped (a raising slot would abort the app)
        if self.selected_shape:
            for shape in self.selected_shape:
                if hasattr(shape, 'erode'):
                    shape.erode()
        self.update()

    def dilate(self):
        # only lines can dilate; other shapes are skipped
        if self.selected_shape:
            for shape in self.selected_shape:
                if hasattr(shape, 'dilate'):
                    shape.dilate()
        self.update()

    def remove_selection(self):
        # print('called remove sel', self.selected_shape, self.currently_drawn_shape)
        if self.selected_shape:
            self.push_undo()
            self.shapes = [e for e in self.shapes if e not in self.selected_shape]
            del self.selected_shape
            self.selected_shape = []
            self.selectionChanged.emit()
        del self.currently_drawn_shape
        self.currently_drawn_shape = None
        self.update()

    def mousePressEvent(self, event):
        self.dragged = False
        self.setFocus(Qt.FocusReason.MouseFocusReason)   # the arrow keys then nudge the selection
        # self.can_go_deeper = False
        if event.button() == Qt.LeftButton:
            self.drawing = True
            self.lastPoint = self._image_point(event)
            self.firstPoint = self._image_point(event)
            self._press_snapshot = self._current_snapshot()

            if self.crop_controller is not None and not self._bracket_mode:
                # Rotate + Crop tab: drag a side, a corner or the inside of the crop rectangle
                self._crop_grab = self.crop_controller.crop_grab(self.lastPoint, self.scale)
                if self._crop_grab:
                    return

            line = self._single_selected_line()
            if line is not None and self.currently_drawn_shape is None:
                self._drag_endpoint = EI.line_handle_at(line, self.lastPoint, self.scale)
                if self._drag_endpoint:
                    return

            box = self._single_selected_box()
            if box is not None and self.currently_drawn_shape is None and self.crop_controller is None:
                self._drag_box = EI.box_handle_at(box, self.lastPoint, self.scale)
                if self._drag_box:
                    self._drag_box_start = EI.box_rect(box)
                    return

            if self._bracket_mode:
                # begin a bracket drag; skip the normal selection/creation logic
                self._bracket_dragging = True
                self.update()
                return

            shapeFound = False
            if self.currently_drawn_shape is None:
                for shape in reversed(self.shapes):
                    if shape.contains(self.lastPoint) and not (self.selected_shape is None or shape in self.selected_shape):
                        logger.debug('you clicked shape:' + str(shape))

                        if event.modifiers() == getCtrlModifier():
                            if shape not in self.selected_shape:  # avoid doublons
                                self.selected_shape.append(shape)  # add shape to group
                                logger.debug('adding shape to group')
                                # shapeFound = True
                        else:
                            # if selected shape was already this one then browse inside further --> go deeper
                            # print('testing')
                            if not self.group_contains(self.lastPoint.x(), self.lastPoint.y()):
                                # print('going not deeper')
                                self.selected_shape = [shape]
                                self.selectionChanged.emit()
                                logger.debug('only one element is selected')
                                # shapeFound = True
                            else:
                                # self.can_go_deeper = True
                                pass

                        self.__save_selection_position()

                        # update drawing of selection
                        self.update_size()
                        self.update()
                        return
                    # else:
                    #     # print('shape was already selected ...')
                    #     # if self.selected_shape is not None and len(self.selected_shape)==1 and shape in self.selected_shape:
                    #     #     self.can_go_deeper = True
                    #     pass


                if not shapeFound and event.modifiers() == getCtrlModifier():
                    for shape in reversed(self.shapes):
                        if shape.contains(self.lastPoint):
                            if shape in self.selected_shape:  # avoid doublons
                                logger.debug('you clicked again shape:' + str(shape))
                                self.selected_shape.remove(shape)  # add shape to group
                                logger.debug('removing a shape from group')
                                shapeFound = True
                # no shape found --> reset sel
                if not shapeFound and not self.group_contains(self.lastPoint.x(), self.lastPoint.y()):
                    logger.debug('resetting sel')
                    self.selected_shape = []
                    self.selectionChanged.emit()

            # check if a shape is selected and only move that
            if self.drawing_mode and not self.selected_shape and self.currently_drawn_shape is None:
                # do not reset shape if not done drawing...
                if self.shape_to_draw is not None:
                    # here I need to pass in the parameters for color and stroke, etc...
                    parameters = {}
                    if self.stroke is not None:
                        parameters['stroke'] = self.stroke
                    # pass fill color to new object

                    if isinstance(self.fill_color, QColor):
                        parameters['fill_color'] = int(self.fill_color.name().replace('#', ''), 16)
                    else:
                        parameters['fill_color'] = self.fill_color

                    # print(parameters['fill_color'])
                    # pass contour color to new object
                    # if self.contour_color is not None:
                    if isinstance(self.contour_color, QColor):
                        parameters['color'] = int(self.contour_color.name().replace('#', ''), 16)
                    else:
                        if self.contour_color is None:
                            self.contour_color=0xFFFFFF # very dirty hack --> why do I have to do that ????
                        parameters['color'] = self.contour_color # set it even if None
                    # else:
                    #     # allow None color for contour if fill color is set
                    #     if self.fill_color is not None:
                    #         parameters['color'] = None
                    # pass line style parameters to new object
                    if self.line_style is not None:
                        parameters['line_style'] = self.line_style
                    if self.opacity is not None:
                        parameters['opacity'] = self.opacity
                    if self.arrowhead_width_scaler is not None:
                        parameters['arrowhead_width_scaler'] = self.arrowhead_width_scaler
                    if self.arrowhead_height_scaler is not None:
                        parameters['arrowhead_height_scaler'] = self.arrowhead_height_scaler

                    # not a good idea to set angle here...
                    # if self.theta is not None and self.theta != 0:
                    #     parameters['theta'] = self.theta

                    # if no color for contour and filling --> prevent drawing shape and raise a warning
                    if self.fill_color is None and self.contour_color is None :
                        self.currently_drawn_shape = None
                        # show a warning
                        print('no color set for line contour --> nothing to draw1...')
                        return
                    # handle shapes that need a contour color to be drawn
                    elif self.contour_color is None and self.shape_to_draw in [Line2D, PolyLine2D,
                                                                               Freehand2D, TAText2D, ScaleBar]:  # TODO check if freehand is filled or not --> maybe change that the future # , Freehand2D
                        self.currently_drawn_shape = None
                        # show a warning
                        print('no color set for line contour --> nothing to draw2...')
                        return

                    self.currently_drawn_shape = self.shape_to_draw(**parameters)
                else:
                    self.currently_drawn_shape = None

            if self.drawing_mode and not self.selected_shape:
                if self.currently_drawn_shape is not None:
                    # print("here", self.currently_drawn_shape)
                    # print(self.currently_drawn_shape.listVertices())
                    # TODO fix that cause not really nice in fact setTopLeft should only be used to set the origin of the stuff and nothing else here it may be set origin (first point)
                    if not isinstance(self.currently_drawn_shape, Polygon2D):
                        self.currently_drawn_shape.setTopLeft(QPointF(self.lastPoint.x(), self.lastPoint.y()))
                    else:
                        self.currently_drawn_shape.append(QPointF(self.lastPoint.x(), self.lastPoint.y()))

            self.update_size()
            self.update()


    def mouseMoveEvent(self, event):
        self.dragged = True
        point = self._image_point(event)
        if self._crop_grab:
            self.crop_controller.crop_drag_to(point)
            self.lastPoint = point
            return
        if self._drag_endpoint:
            line = self._single_selected_line()
            if line is not None:
                (line.setP1 if self._drag_endpoint == 1 else line.setP2)(QPointF(point))
                self.update_size()
                self.update()
            self.lastPoint = point
            return
        if self._drag_box:
            box = self._single_selected_box()
            if box is not None:
                square = type(box).__name__ in ('Square2D', 'Circle2D')
                EI.set_box_rect(box, EI.resized_box(self._drag_box_start, self._drag_box, point, keep_square=square))
                self.update_size()
                self.update()
            self.lastPoint = point
            return
        if not event.buttons():
            self._hover_cursor(point)
        if self._bracket_mode and self._bracket_dragging:
            self.lastPoint = self._image_point(event)
            self.update()
            return
        # '&' (the left button among those held): 'and' was true for any button, so a
        # right- or middle-button drag moved the selected annotations (review 2026-12-17)
        if event.buttons() & Qt.MouseButton.LeftButton:
            if self.selected_shape and self.currently_drawn_shape is None:
                logger.debug('moving' + str(self.selected_shape))
                delta = self._image_point(event) - self.lastPoint
                for shape in self.selected_shape:
                    # a zoom callout's leader lines (and the inset's crop when
                    # the box moves) follow: they stayed behind
                    links = zoom_links(self.shapes, shape, moving=self.selected_shape)
                    shape.translate(delta)
                    if links:
                        follow_zoom_links(links, delta)
                self.update_size()
                self.update()

        if self.currently_drawn_shape is not None and not isinstance(self.currently_drawn_shape, (TAText2D, ScaleBar)):
            self.currently_drawn_shape.add(self.firstPoint, self.lastPoint)
            self.update_size()
            self.update()

        self.lastPoint = self._image_point(event)

    def _hover_cursor(self, point):
        """Resize / move cursors over the crop rectangle and line ends."""
        grab = None
        line = self._single_selected_line()
        if self.crop_controller is not None:
            grab = self.crop_controller.crop_hit(point, self.scale)
        elif line is not None and EI.line_handle_at(line, point, self.scale):
            grab = ('end',)
        elif self._single_selected_box() is not None:
            handle = EI.box_handle_at(self._single_selected_box(), point, self.scale)
            if handle:
                grab = tuple(handle.split()) if ' ' in handle else (handle,)
        if not grab:
            self.unsetCursor()
            return
        if grab == ('move',):
            shape = Qt.CursorShape.SizeAllCursor
        elif grab == ('end',):
            shape = Qt.CursorShape.CrossCursor
        elif len(grab) == 2:
            diag = set(grab) in ({'left', 'top'}, {'right', 'bottom'})
            shape = Qt.CursorShape.SizeFDiagCursor if diag else Qt.CursorShape.SizeBDiagCursor
        elif grab[0] in ('left', 'right'):
            shape = Qt.CursorShape.SizeHorCursor
        else:
            shape = Qt.CursorShape.SizeVerCursor
        self.setCursor(shape)

    def _record_press_edit(self):
        """After a mouse edit: one undo step if the press changed anything."""
        snap, self._press_snapshot = self._press_snapshot, None
        if snap is not None and not self._same(snap, self._current_snapshot()):
            self.push_undo(snap)

    def mouseReleaseEvent(self, event):
        self.dragged=False

        if event.button() == Qt.LeftButton and (self._crop_grab or self._drag_endpoint or self._drag_box):
            ended_line = bool(self._drag_endpoint or self._drag_box)
            self._crop_grab = None
            self._drag_endpoint = None
            self._drag_box = None
            self.drawing = False
            self._record_press_edit()
            if ended_line:
                self.shapeChanged.emit()
            self.update()
            return

        # I probably do not need that anymore
        if event.button() == Qt.LeftButton:
            self._record_press_edit_later()
            self.drawing = False
            if self._bracket_mode and self._bracket_dragging:
                self._bracket_dragging = False
                self._commit_bracket(self.firstPoint, self.lastPoint)
                self._bracket_mode = False  # one-shot, like the text / scale-bar tools
                self.update()
                return
            if self.drawing_mode and self.currently_drawn_shape is not None:
                # the shape ends where the mouse was released (it ended at the
                # last move event)
                self.lastPoint = self._image_point(event)
                if not isinstance(self.currently_drawn_shape, (TAText2D, ScaleBar)):
                    self.currently_drawn_shape.add(self.firstPoint, self.lastPoint)
                # see how to do that


                if isinstance(self.currently_drawn_shape, Freehand2D):
                    #     # this closes the freehand shape
                    self.currently_drawn_shape.add(self.lastPoint,
                                                   self.firstPoint)  # should I keep it closed or opened maybe do two buttons and ask for the option by a button
                if isinstance(self.currently_drawn_shape, Freehand2D) or (
                        not isinstance(self.currently_drawn_shape, PolyLine2D) and not isinstance(
                    self.currently_drawn_shape,Polygon2D)):

                    size_ok = self.check_shape_size_before_adding_it()
                    if size_ok:
                        if getattr(self, '_head_only', False) and isinstance(self.currently_drawn_shape, Line2D):
                            make_head_only(self.currently_drawn_shape)
                        self.shapes.append(self.currently_drawn_shape)
                        self.shapeAdded.emit()
                        self.selected_shape = [self.currently_drawn_shape]  # do select drawn shape
                        self.selectionChanged.emit()

                        if isinstance(self.currently_drawn_shape, (TAText2D, ScaleBar)):
                            # we do not want to add too many of these because this is annoying
                            self.shape_to_draw = None

                        self.currently_drawn_shape = None

                    else:
                        return

                self.update_size()
                self.update()



    def _record_press_edit_later(self):
        # after the release has added / moved the shape (and before the next press)
        snap = self._press_snapshot
        if snap is None:
            return

        def record():
            if self._press_snapshot is snap:
                self._record_press_edit()
            elif not self._same(snap, self._current_snapshot()):
                self.push_undo(snap)
        QTimer.singleShot(0, record)

    ACCIDENTAL_DRAG_FRACTION = 0.01     # of the visible editor area
    ACCIDENTAL_DRAG_MIN_PX = 4

    def accidental_drag_limit(self):
        """Screen pixels under which a drawn shape (both sides) counts as a slip."""
        visible = self.visibleRegion().boundingRect()
        side = min(visible.width(), visible.height())
        if side <= 0:
            side = min(self.width(), self.height())
        return max(self.ACCIDENTAL_DRAG_MIN_PX, self.ACCIDENTAL_DRAG_FRACTION * side)

    def check_shape_size_before_adding_it(self):
        if self.filter_out_unwanted_shapes_based_on_distance:  # TODO maybe allow arrowheads to be drawn and stay small, allow lines only if they are in arrwohed only mode (if so do not allow the body of the li,ne to be drawn)
            rect = self.currently_drawn_shape.getRect()

            # print('checking drawn rect', rect)

            # only a slip of the mouse is dropped: under 1 % of the visible editor area
            # (at least 4 screen px). It was 40 screen px whatever the window, so ROIs
            # around small dots could not be drawn (the user, 2026-11-16)
            limit = self.accidental_drag_limit()
            if not isinstance(self.currently_drawn_shape,(Point2D, TAText2D, ScaleBar)) and (abs(rect.width())* self.scale < limit and abs(rect.height())* self.scale < limit):
                logger.warning(str(self.currently_drawn_shape) + '-->' +
                               'distance between first and last clicks too small, drawing is ignored, the software assumes unintended drawing, zoom more (' + self.ctrl_key + ' +) and redraw the shape if wanted')
                self.currently_drawn_shape = None
                self.update()
                # print(distance )
                return False
            return True



    def update_size(self):
        # seems to work but do this properly and handle scale ???
        # shapes = [self.background] # I need append the bg to the list of objects
        # shapes.extend(self.shapes)

        # bounds = updateBoudingRect(*shapes)
        bounds = self.updateBoudingRect()

        # this never changes -−> why is that
        # print('just checking',self.background.get_raw_size(), self.background.boundingRect(), self.background.width(),self.background.height(),bounds)


        origin, corner = self.frame_extent()
        if bounds:
            right, bottom = bounds.width() + bounds.x(), bounds.height() + bounds.y()
            if corner is not None:
                right, bottom = max(right, corner.x()), max(bottom, corner.y())
            self.setMinimumSize(int((right + origin.x()) * self.scale),
                                int((bottom + origin.y()) * self.scale))  # marche
        else:
            self.setMinimumSize(512,512)  # marche

    def mouseDoubleClickEvent(self, event):
        # print(event)
        if self.selected_shape:
            if isinstance(self.selected_shape[0], TAText2D):
                # print('double clicked on a text --> further edit it')
                # do a popup for editing the text --> make it a dialog as the others maybe
                # TODO
                # --> in a way this is simpler!!!!
                shape = self.selected_shape[0]
                text = shape.getHtmlText()
                # the editor changes these on the label itself: Cancel puts them back
                before = {k: getattr(shape, k) for k in ('placement', 'text_orientation', 'fill_color')}
                editor = TextEditor(shape, select_all=True)

                custom_dialog = CustomDialog(title="Edit text", message="Do you want to proceed?", main_widget=editor, parent=self, options=['Ok','Cancel'], auto_adjust=True) # that is really very good --> I can do it like that
                # custom_dialog.adjustSize()
                result = custom_dialog.exec_()
                if result:
                    # self.selected_shape[0].sync_text() # make sure the text is synced

                    # print('in there')

                    # in fact here I don't want to have the stuff
                    self.shapeChanged.emit()
                    self.selectionChanged.emit()
                else:
                    for k, v in before.items():
                        setattr(shape, k, v)
                    shape.setText(text)
                    self.update()

            if isinstance(self.selected_shape[0], ScaleBar):
                scale_bar = self.selected_shape[0]
                clone_of_text = None
                try:
                    clone_of_text = clone_object(scale_bar.legend)
                except Exception:
                    logger.debug('ignored', exc_info=True)
                bar_size = scale_bar.bar_width_in_units
                bar_placement = scale_bar.placement

                background = getattr(self, 'background', None)
                editor = ScaleBarEditor(self, scale_bar, calibrated=bool(
                    getattr(background, 'px_to_unit_conversion_factor', 0) or background is None))

                custom_dialog = CustomDialog(title="Edit ScaleBar", message="Do you want to proceed?", main_widget=editor, parent=self, options=['Ok','Cancel'], auto_adjust=True) # that is really very good --> I can do it like that
                result = custom_dialog.exec_()
                if result:
                    scale = editor.getScaleBar()
                    from pyfigures.text_fonts import scale_bar_in_text_font
                    scale_bar_in_text_font(scale)        # a new label: the font of the other texts
                    self.selected_shape[0].__init__(**scale.to_dict())


                    self.update()

                    # try:
                    #     image = QImage(100, 100, QImage.Format_RGB32)
                    #     painter = QPainter(image)
                    #     self.background.draw(painter)
                    #     painter.end()
                    #     del painter
                    # except Exception as e:
                    #     traceback.print_exc()
                    #     print('drawing error can be ignored:', str(e))
                    # pass

                    self.update_size()
                    self.shapeChanged.emit()



                    # self.selectionChanged.emit()
                else:
                    scale_bar.legend = clone_of_text
                    scale_bar.setBarWidth(bar_size)
                    scale_bar.update_bar_at_scale(1.)
                    scale_bar.placement = bar_placement

            # if the user clicks on an inset image2D then offer change settings of inset
            if isinstance(self.selected_shape[0], Image2D):
                editor = InsetWidget(self,self.selected_shape[0])
                custom_dialog = CustomDialog(title="Edit Inset", message="Do you want to proceed?", main_widget=editor, parent=self, options=['Ok','Cancel'], auto_adjust=True) # that is really very good --> I can do it like that
                result = custom_dialog.exec_()
                if result:
                    color = None
                    try:
                        color = editor.get_color().rgb()
                    except Exception:
                        logger.debug('ignored', exc_info=True)
                    fraction = editor.get_percentage()
                    border_size = editor.get_border_size()
                    self.selected_shape[0].border_size = border_size
                    self.selected_shape[0].border_color = color
                    self.selected_shape[0].fraction_of_parent_image_width_if_image_is_inset = fraction

                    # dirty hack to force repositioning of inset
                    # try:
                    #     image = QImage(100, 100, QImage.Format_RGB32)
                    #     painter = QPainter(image)
                    #     self.background.draw(painter)
                    #     painter.end()
                    #     del painter
                    # except Exception as e:
                    #     traceback.print_exc()
                    #     print('drawing error can be ignored:', str(e))
                    # pass

                    # in fact here I don't want to have the stuff
                    self.shapeChanged.emit()
                    self.selectionChanged.emit()

        if isinstance(self.currently_drawn_shape, PolyLine2D) or isinstance(self.currently_drawn_shape, Polygon2D):

            size_ok = self.check_shape_size_before_adding_it()
            if size_ok:
                self.push_undo()
                self.shapes.append(self.currently_drawn_shape)
                self.shapeAdded.emit()
                self.selected_shape = [self.currently_drawn_shape]  # do select drawn shape
                self.selectionChanged.emit()
                self.currently_drawn_shape = None

    # this contains the right click event
    # adds context/right click menu but only in vectorial mode
    def contextMenuEvent(self, event):

        event.ignore()

        if False: # maybe some day add menus there
            # if not self.vdp.active:
            #     return
            cmenu = QMenu(self)
            # newAct = cmenu.addAction("New")
            # opnAct = cmenu.addAction("Open")
            quitAct = cmenu.addAction("Quit")
            action = cmenu.exec_(self.mapToGlobal(event.pos()))
            if action == quitAct:
                # qApp.quit()
                sys.exit(0)

    def cm_to_inch(self, size_in_cm):
        return size_in_cm / 2.54

    def scaling_factor_to_achieve_DPI(self, desired_dpi):
        return desired_dpi / 72

    # TODO maybe get bounding box size in px by measuring the real bounding box this is especially important for raster images so that everything is really saved...
    SVG_INKSCAPE = 96
    SVG_ILLUSTRATOR = 72

    def paint(self, painter):
        painter.save()
        for shape in self.shapes:
            shape.draw(painter)
        painter.restore()

    def getBounds(self):
        # loop over shape to get bounds to be able to draw an image
        bounds = QRectF()
        max_width = 0
        max_height = 0
        for shape in self.shapes:
            rect = shape.boundingRect()
            max_width = max(max_width, rect.x() + rect.width())
            max_height = max(max_height, rect.y() + rect.height())
        bounds.setWidth(max_width)
        bounds.setHeight(max_height)
        return bounds

class MainWindow(QWidget):

    normalization_params_changed = Signal(dict)

    def __init__(self, qt_viewer=None):
        QWidget.__init__(self, parent=None)
        self.ctrl_key = getCtrlModifierAsString()
        self.ignore_changes = False # can be used to ignore GUI inputs without having to disconnect and reconnect them

        self.CURRENT_MODE = True
        self.qt_viewer = qt_viewer

        self.qt_viewer.shapeAdded.connect(self.shape_added)
        self.qt_viewer.shapeChanged.connect(self.shape_changed)
        self.qt_viewer.selectionChanged.connect(self.selectionUpdated)

        # self._qt_window = self
        # self._qt_window.setAttribute(Qt.WA_DeleteOnClose)
        # self._qt_center = QWidget(self._qt_window)
        # self.scrollArea = QScrollArea(self.qt_viewer)
        self.scrollArea = QScrollArea()

        self.scrollArea.setBackgroundRole(QPalette.Dark)

        self.scrollArea.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.scrollArea.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.scrollArea.setWidgetResizable(True)
        self.scrollArea.setWidget(self.qt_viewer)

        self.ignore_changes = False # this is set to true if value changes should be ignored

        self.dimsliders = [] # will contain all the dimensions that can be edited
        self.channel_boxes = [] # will contain all the channels to be displayed

        if True:
            # Create actions
            self.zoomInAct = QAction("Zoom &In (25%)", self, shortcut="" + self.ctrl_key + "++",
                                     enabled=True, triggered=self.qt_viewer.zoom_in)
            self.zoomInAct2 = QAction("Zoom In", self, shortcut="" + self.ctrl_key + "+=",
                                      enabled=True, triggered=self.qt_viewer.zoom_in)   # + without Shift
            self.fitWholeAct = QAction("Fit the whole image", self, shortcut="" + self.ctrl_key + "+0",
                                       enabled=True, triggered=self.fit_whole)
            self.undoAct = QAction("Undo", self, shortcut=QKeySequence(QKeySequence.StandardKey.Undo),
                                   enabled=True, triggered=self.undo)
            for act in (self.zoomInAct2, self.fitWholeAct, self.undoAct):
                act.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
                self.addAction(act)
            self.zoomOutAct = QAction("Zoom &Out (25%)", self, shortcut="" + self.ctrl_key + "+-",
                                      enabled=True, triggered=self.qt_viewer.zoom_out)
            self.normalSizeAct = QAction("&Normal Size", self, shortcut="" + self.ctrl_key + "+N",
                                         enabled=True, triggered=self.qt_viewer.reset_scale)
            self.fitToWindowAct = QAction("&Fit to Window", self, shortcut="" + self.ctrl_key + "+F",
                                          enabled=True, triggered=self.fitToWindow)
            self.showDrawWidgetAct = QAction("Draw widget", self, enabled=True,
                                             shortcut="", triggered=self.show_draw_widget)

            self.duplicate = QAction("Duplicate", self, shortcut="" + self.ctrl_key + "+D",
                                     enabled=True, triggered=self.qt_viewer.duplicate)
            self.duplicate2 = QAction("Copy/Paste", self, shortcut="" + self.ctrl_key + "+V",
                                     enabled=True, triggered=self.qt_viewer.duplicate)

            # Add actions to main window
            self.addAction(self.zoomInAct)
            self.addAction(self.zoomOutAct)
            self.addAction(self.normalSizeAct)
            self.addAction(self.fitToWindowAct)
            self.addAction(self.showDrawWidgetAct)
            self.addAction(self.duplicate)
            self.addAction(self.duplicate2)

            # Setup hotkeys
            deleteShortcut = QShortcut(QKeySequence(Qt.Key_Delete), self)
            deleteShortcut.activated.connect(self.down)

              # add status bar
        if False:
            statusBar = self.statusBar()  # sets an empty status bar --> then can add messages in it
            self.progress = QProgressBar(self)
            self.progress.setGeometry(200, 80, 250, 20)
            statusBar.addWidget(self.progress)

        # allow DND
        if True:
            # KEEP IMPORTANT absolutely required to allow DND on window
            self.setAcceptDrops(True)  # KEEP IMPORTANT

        if False:
            # Create a dock widget
            self.dockWidget = QDockWidget("Dock Widget", self)

            # Create a widget to contain the contents of the dock widget
            dockWidgetContents = QWidget()
            dockWidgetContentsLayout = QVBoxLayout(dockWidgetContents)

            # Add contents to the dock widget
            dockWidgetContentsLayout.addWidget(QLabel("Dock Widget Contents"))

            # Set the contents of the dock widget
            self.dockWidget.setWidget(dockWidgetContents)

            # Add the dock widget to a layout
            mainLayout = QHBoxLayout(self)
            mainLayout.addWidget(self._qt_center)
            mainLayout.addWidget(self.dockWidget)

            # Set the layout as the main layout of the QWidget
            self.setLayout(mainLayout)

        if True:
            # Create a widget to hold the scroll area and the button
            # self.main_widget = QWidget()
            # self.main_layout = QVBoxLayout(self.main_widget) # this line seems useless and can be commneted out
            # self.scroll_area = QScrollArea()
            # self.main_layout.addWidget(self.scroll_area) # this line seems useless and can be commneted out

            # Create a widget to hold the scroll area content
            self.content_widget = QWidget()
            # self.scroll_area.setWidget(self.content_widget)

            self.script_widget = QWidget()
            layout_script = QVBoxLayout(self.script_widget)
            layout_script.addWidget(QLabel('Script:'))
            if False:
                self.script_label = QLabel('Status: <font color=#00FF00>ok</font>')  # maybe I shall allow to select a file there to replace the original
                layout_script.addWidget(self.script_label)
            self.script_text_edit = QTextEdit(self)
            layout_script.addWidget(self.script_text_edit)
            self.execute_script_button = QPushButton('Add and Execute') # TODO --> add a big and strong warning to that
            self.execute_script_button.setFocusPolicy(Qt.NoFocus)
            layout_script.addWidget(self.execute_script_button)
            self.execute_script_button.clicked.connect(self.execute_script)
            layout_script.addWidget(QLabel('Log:'))
            self.script_log = QTextEdit(self)
            self.script_log.setReadOnly(True)
            layout_script.addWidget(self.script_log)

            # ── Publication style tab ──────────────────────────────────────
            self.publication_widget = QWidget()
            pub_scroll = QScrollArea()
            pub_scroll.setWidgetResizable(True)
            pub_scroll.setWidget(self.publication_widget)
            pub_main_layout = QVBoxLayout(self.publication_widget)

            pub_group = QGroupBox('Matplotlib / script figures')
            pub_layout = QVBoxLayout(pub_group)

            self.publication_style_checkbox = QCheckBox('Apply publication style on export')
            self.publication_style_checkbox.setChecked(True)
            self.publication_style_checkbox.setToolTip(
                'When checked, font size, line width and font family are enforced on export (raster and vector).')
            pub_layout.addWidget(self.publication_style_checkbox)

            pub_params_layout = QFormLayout()

            self.publication_font_size_spinbox = QDoubleSpinBox()
            self.publication_font_size_spinbox.setDecimals(1)
            self.publication_font_size_spinbox.setRange(1, 72)
            self.publication_font_size_spinbox.setSingleStep(0.5)
            self.publication_font_size_spinbox.setValue(12)
            self.publication_font_size_spinbox.setSuffix(' pt')
            # a data plot's text at the size of the figure's labels (not the letters)
            self.publication_size_labels_check = QCheckBox("Labels' size")
            self.publication_size_labels_check.setToolTip(
                "The size of the figure's labels (the texts other than the panel letters), "
                "followed when they change; 7 pt when the figure has no labels")
            size_row = QHBoxLayout()
            size_row.addWidget(self.publication_font_size_spinbox)
            size_row.addWidget(self.publication_size_labels_check)
            pub_params_layout.addRow('Font size:', size_row)

            self.publication_line_width_spinbox = QDoubleSpinBox()
            self.publication_line_width_spinbox.setDecimals(2)
            self.publication_line_width_spinbox.setRange(0.1, 10)
            self.publication_line_width_spinbox.setSingleStep(0.05)
            self.publication_line_width_spinbox.setValue(0.65)
            self.publication_line_width_spinbox.setSuffix(' pt')
            pub_params_layout.addRow('Line width:', self.publication_line_width_spinbox)

            pub_layout.addLayout(pub_params_layout)

            # Font family radio buttons
            font_radio_layout = QVBoxLayout()
            self.publication_font_button_group = QButtonGroup(self)
            self.publication_font_radio_helvetica = QRadioButton('Sans-serif (Helvetica / Arial)')
            self.publication_font_radio_keep = QRadioButton('Keep figure font')
            self.publication_font_radio_labels = QRadioButton("The figure's label font")
            self.publication_font_radio_labels.setToolTip(
                "The font of the figure's labels (the texts other than the panel letters), "
                "followed when they change")
            self.publication_font_button_group.addButton(self.publication_font_radio_helvetica, 0)
            self.publication_font_button_group.addButton(self.publication_font_radio_keep, 1)
            self.publication_font_button_group.addButton(self.publication_font_radio_labels, 2)
            self.publication_font_radio_helvetica.setChecked(True)
            font_radio_layout.addWidget(self.publication_font_radio_labels)
            font_radio_layout.addWidget(self.publication_font_radio_helvetica)

            font_name_row = QHBoxLayout()
            font_name_row.addSpacing(20)
            self.publication_font_edit = QLineEdit()
            self.publication_font_edit.setPlaceholderText('font name')
            font_name_row.addWidget(self.publication_font_edit)
            font_radio_layout.addLayout(font_name_row)
            font_radio_layout.addWidget(self.publication_font_radio_keep)
            pub_layout.addLayout(font_radio_layout)

            # one part of a plot's text with its own size / font (user, 2026-11-20: "make
            # the title bigger" made all the text bigger); empty = as the whole plot
            parts_box = QGroupBox('Parts of the text (empty = as above)')
            parts_grid = QGridLayout(parts_box)
            parts_grid.addWidget(QLabel('Size'), 0, 1)
            parts_grid.addWidget(QLabel('Font'), 0, 2)
            self.publication_part_size_spinboxes = {}
            self.publication_part_font_edits = {}
            for row, (part, name) in enumerate((('title', 'Title'), ('axis_labels', 'Axis labels'),
                                                ('ticks', 'Tick labels'), ('legend', 'Legend')), start=1):
                spin = QDoubleSpinBox()
                spin.setDecimals(1)
                spin.setRange(0, 72)
                spin.setSingleStep(0.5)
                spin.setSpecialValueText('as above')     # 0: the size of the whole plot
                spin.setSuffix(' pt')
                spin.setToolTip(f"The size of the plot's {name.lower()} on the page; 'as above' = the plot's size")
                edit = QLineEdit()
                edit.setPlaceholderText('as above')
                edit.setToolTip(f"The font of the plot's {name.lower()}; empty = the plot's font")
                parts_grid.addWidget(QLabel(name), row, 0)
                parts_grid.addWidget(spin, row, 1)
                parts_grid.addWidget(edit, row, 2)
                self.publication_part_size_spinboxes[part] = spin
                self.publication_part_font_edits[part] = edit
                spin.valueChanged.connect(self.on_publication_style_changed)
                edit.editingFinished.connect(self.on_publication_style_changed)
            pub_layout.addWidget(parts_box)
            pub_main_layout.addWidget(pub_group)

            # SVG images
            svg_group = QGroupBox('SVG images')
            svg_layout = QFormLayout(svg_group)

            stroke_row = QHBoxLayout()
            self.publication_svg_stroke_check = QCheckBox()
            self.publication_svg_stroke_check.setChecked(True)
            self.publication_svg_stroke_spinbox = QDoubleSpinBox()
            self.publication_svg_stroke_spinbox.setDecimals(2)
            self.publication_svg_stroke_spinbox.setRange(0.01, 10.0)
            self.publication_svg_stroke_spinbox.setSingleStep(0.05)
            self.publication_svg_stroke_spinbox.setValue(0.65)
            self.publication_svg_stroke_spinbox.setSuffix(' pt')
            stroke_row.addWidget(self.publication_svg_stroke_check)
            stroke_row.addWidget(self.publication_svg_stroke_spinbox)
            svg_layout.addRow('Set stroke width to:', stroke_row)
            svg_layout.addRow(QLabel(
                '<i>Font family uses the setting above.<br>'
                'Font size is intentionally not changed<br>to preserve SVG text layout.</i>'))

            pub_main_layout.addWidget(svg_group)
            pub_main_layout.addStretch()

            self.publication_style_checkbox.toggled.connect(self.on_publication_style_changed)
            self.publication_font_size_spinbox.valueChanged.connect(self.on_publication_style_changed)
            self.publication_size_labels_check.toggled.connect(self.on_publication_style_changed)
            self.publication_line_width_spinbox.valueChanged.connect(self.on_publication_style_changed)
            self.publication_font_edit.editingFinished.connect(self.on_publication_style_changed)
            self.publication_font_button_group.buttonClicked.connect(self.on_publication_font_radio_changed)
            self.publication_svg_stroke_check.toggled.connect(self._on_svg_stroke_check_toggled)
            self.publication_svg_stroke_spinbox.valueChanged.connect(self.on_publication_style_changed)
            self.on_publication_font_radio_changed()  # set initial enabled state

            self.comments_widget= QWidget()
            layout_comments = QVBoxLayout(self.comments_widget)

            self.input_file_widget = OpenFileOrFolderWidget(parent_window=self, add_timer_to_changetext=True,
                                                      show_ok_or_not_icon=True,  # label_text=label_input,
                                                      show_size=True,
                                                      tip_text='Drag and drop file(s)',
                                                      # objectName='open_input_button',
                                                      finalize_text_change_method_overrider=self.finalize_text_change_method_overrider,
                                                      allow_multiple_drop = True,
                                                      is_file=True,
                                                      use_qtextedit=True)  # objectName +'open_input_button'
            layout_comments.addWidget(self.input_file_widget)

            scale_parameters_layout = QHBoxLayout()
            label = QLabel('Pixel to unit conversion factor:<br><i>NB: if 0/unknown assuming 1</i>')
            # label_hint = QLabel('')
            scale_parameters_layout.addWidget(label)

            self.scale_conversion_spinner = QDoubleSpinBox()
            self.scale_conversion_spinner.setDecimals(6) # show 6 decimals after comma --> can be useful
            self.scale_conversion_spinner.setSingleStep(0.01)
            self.scale_conversion_spinner.setRange(0, 1000)
            self.scale_conversion_spinner.setValue(0)
            # Connect the valueChanged signal to the slot
            self.scale_conversion_spinner.valueChanged.connect(self.scale_conversion_spinner_changed)
            scale_parameters_layout.addWidget(self.scale_conversion_spinner)
            layout_comments.addLayout(scale_parameters_layout)

            label = QLabel('User comments:')
            layout_comments.addWidget(label)

            self.comments_text_edit= QTextEdit(self)
            layout_comments.addWidget(self.comments_text_edit)

            # indeed --> put a group here where one can play with these parameters and then see how to save them if there is an error -−> just roll back to orig maybe -−> TODO
            self.image_dimension_browser_toolbox = QGroupBox('Dimensions', objectName='image_dimension_browser_toolbox')
            self.image_dimension_browser_toolbox.setEnabled(False)
            # self.image_dimension_browser_toolbox.setVisible(False)
            self.image_dimension_browser_toolbox.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
            self.image_dimension_browser_toolbox_layout = QVBoxLayout(self.image_dimension_browser_toolbox)

            self.image_projection_box = QGroupBox('Projection', objectName='image_projection_box')
            self.image_projection_box.setEnabled(True)
            self.image_projection_box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
            self.image_projection_box_layout = QVBoxLayout(self.image_projection_box)
            self.projection_combo_box = QComboBox()
            self.projection_combo_box.addItem("None", None) # I didn't know I could do that --> that simplifies a lot the stuff!!!
            self.projection_combo_box.addItem("Max", "max")
            self.projection_combo_box.addItem("Min", "min")
            self.projection_combo_box.addItem("Avg", "avg")
            # self.projection_combo_box.addItem("Median", "median") # TODO --> add that later at some point



            self.update_projection() # need load this at the beginning

            self.projection_combo_box.currentIndexChanged.connect(self.projection_changed)

            self.image_projection_box_layout.addWidget(self.projection_combo_box)

            # Z-range row — shown only when projection is active and image has a d/z dimension
            self.proj_z_range_widget = QWidget()
            proj_z_range_layout = QHBoxLayout(self.proj_z_range_widget)
            proj_z_range_layout.setContentsMargins(0, 0, 0, 0)
            proj_z_range_layout.addWidget(QLabel("Z from:"))
            self.proj_z_start_spin = QSpinBox()
            self.proj_z_start_spin.setMinimum(0)
            self.proj_z_start_spin.setMaximum(0)
            self.proj_z_start_spin.setToolTip("First Z slice included in projection (0-based)")
            proj_z_range_layout.addWidget(self.proj_z_start_spin)
            proj_z_range_layout.addWidget(QLabel("to:"))
            self.proj_z_end_spin = QSpinBox()
            self.proj_z_end_spin.setMinimum(1)
            self.proj_z_end_spin.setMaximum(1)
            self.proj_z_end_spin.setToolTip("Last Z slice (exclusive) in projection")
            proj_z_range_layout.addWidget(self.proj_z_end_spin)
            self.proj_z_range_widget.setVisible(False)
            self.image_projection_box_layout.addWidget(self.proj_z_range_widget)

            # typing "100" goes through 1 and 10: the range is applied once the
            # user pauses (or leaves the box / presses Enter), not per keystroke
            self.timer_proj_range = QTimer(self)
            self.timer_proj_range.setSingleShot(True)
            self.timer_proj_range.setInterval(400)
            self.timer_proj_range.timeout.connect(self.apply_proj_z_range)
            self._proj_range_sender = None
            for spin in (self.proj_z_start_spin, self.proj_z_end_spin):
                spin.valueChanged.connect(self.proj_z_range_changed)
                spin.editingFinished.connect(self.apply_proj_z_range)

            layout_comments.addWidget(self.image_projection_box)

            self.image_normalization_box = QGroupBox('Normalization', objectName='image_normalization_box')
            self.image_normalization_box.setEnabled(True)
            self.image_normalization_box_layout = QFormLayout(self.image_normalization_box)

            # your other code here
            self.timer = QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.setInterval(800)  # delay in milliseconds
            self.timer.timeout.connect(self.update_other_spin_box)
            self.source = None
            self._display_range_step = 1.
            self._shown_display_range = {}      # spin box: (value shown, exact value loaded)

            # your other code here
            self.timer_dim_slider = QTimer(self)
            self.timer_dim_slider.setSingleShot(True)
            self.timer_dim_slider.setInterval(200)  # delay in milliseconds
            self.timer_dim_slider.timeout.connect(self.slider_dimension_value_changed)


            self.min_max_combo_box = QComboBox()
            # self.min_combo_box.addItem("Auto", "auto")
            self.min_max_combo_box.addItem("Whole Stack (all dims)", "all")
            self.min_max_combo_box.addItem("Displayed Only", "display")
            self.min_max_combo_box.addItem("Custom", "custom")


            self.min_spin_box = QDoubleSpinBox()
            self.min_spin_box.setEnabled(False)
            self.min_spin_box.setRange(0, 2 ** 32-1) # make sure it is always below
            self.min_spin_box.setDecimals(0)
            self.min_spin_box.setValue(0)

            #
            # self.max_combo_box = QComboBox()
            # # self.max_combo_box.addItem("Auto", "auto")
            # self.max_combo_box.addItem("Whole Stack (all dims)", "all")
            # self.max_combo_box.addItem("Displayed Only", "display")
            # self.max_combo_box.addItem("Custom", "custom")


            self.max_spin_box = QDoubleSpinBox()
            self.max_spin_box.setEnabled(False)
            self.max_spin_box.setRange(1, 2 ** 32) # make sure it is awlays above
            self.max_spin_box.setDecimals(0)
            self.max_spin_box.setValue(255)


            self.per_channel_checkbox = QCheckBox("Per Channel")
            self.ignore_hot_spots = QCheckBox("Ignore hot px (<0.001 of the img)")
            # self.ignore_hot_spots.setChecked(True)



            self.image_normalization_box_layout.addRow(QLabel("Min-Max Value Range:"), self.min_max_combo_box)
            self.image_normalization_box_layout.addRow(QLabel("Min Value:"), self.min_spin_box)
            # self.image_normalization_box_layout.addRow(QLabel("Max Value Range:"), self.max_combo_box)
            self.image_normalization_box_layout.addRow(QLabel("Max Value:"), self.max_spin_box)
            self.image_normalization_box_layout.addRow(self.per_channel_checkbox) # TODO -> add and activate this later
            self.image_normalization_box_layout.addRow(self.ignore_hot_spots) # TODO -> add and activate this later

            # self.update_normalization()

            self.min_spin_box.valueChanged.connect(self.on_min_changed)
            self.min_max_combo_box.currentIndexChanged.connect(self.on_min_max_combo_box_changed)
            # self.max_combo_box.currentIndexChanged.connect(self.on_max_combo_box_changed)
            self.max_spin_box.valueChanged.connect(self.on_max_changed)
            self.per_channel_checkbox.toggled.connect(self.on_per_channel_toggled)
            self.ignore_hot_spots.toggled.connect(self.on_ignore_outliers_changed)

            layout_comments.addWidget(self.image_normalization_box)


            # image_dimension_browser_toolbox_layout.addWidget(QLabel('bototo'))

            # self.update_dimension_sliders()

            # horiz_lay = QHBoxLayout()
            # horiz_lay.addWidget(QLabel('Ch'))
            # self.channels =QComboBox()
            # self.channels.addItems(["merge","0", "1", "2"])
            # horiz_lay.addWidget(self.channels)
            # self.channels.currentIndexChanged.connect(self.slider_dimension_value_changed)
            #
            # layout_comments.addLayout(horiz_lay)

            # Create a QHBoxLayout to hold the check boxes
            self.channel_box = QGroupBox("Active Channels")
            tmp_box = QVBoxLayout(self.channel_box)



            self.channel_layout = QHBoxLayout()
            tmp_box.addLayout(self.channel_layout)
            # if None --> activate all channels

            # self.update_channel_layout()
            # self.channel_layout.addWidget(QPushButton('Luts')) --> it is there then removed but why

            another_h_layout = QHBoxLayout()

            button = QPushButton(f"Set LUTs") # this should always be accessible even for single channel images -−> I DON't get why I can't see it --> anyway --> maybe keep it always
            button.setFocusPolicy(Qt.NoFocus)
            another_h_layout.addWidget(button) # why is it not visible ???
            button.clicked.connect(self.set_LUTs)

            button_reset_Luts = QPushButton(f"Reset all LUTs") # this should always be accessible even for single channel images -−> I DON't get why I can't see it --> anyway --> maybe keep it always
            button_reset_Luts.setFocusPolicy(Qt.NoFocus)
            another_h_layout.addWidget(button_reset_Luts)  # why is it not visible ???
            button_reset_Luts.clicked.connect(self.reset_LUTs)

            layout_comments.addWidget( self.channel_box )

            # "Change Series" button — visible only for multi-series files
            self.series_box = QGroupBox("Series")
            series_box_layout = QHBoxLayout(self.series_box)
            self.change_series_button = QPushButton("Change Series")
            self.change_series_button.setFocusPolicy(Qt.NoFocus)
            self.change_series_button.clicked.connect(self.change_series)
            series_box_layout.addWidget(self.change_series_button)
            self.series_box.setVisible(False)  # hidden until a multi-series image is loaded
            layout_comments.addWidget(self.series_box)

            layout_comments.addWidget(self.image_dimension_browser_toolbox)
            tmp_box.addLayout(another_h_layout)


            # add support for dimensions !!!







            # Create a layout for the scroll area content
            content_layout = QGridLayout(self.content_widget)

            # Create a scroll area for the content of the second dock widget
            self.scroll_area2 = QScrollArea()
            self.populate_texts_from_annotations()

            # Adjust scroll area properties
            self.scroll_area2.setWidgetResizable(True)

            # Now we create a dockwidget that will contain a list of all the objects
            self.list = ListGUI(custom_label='<font color=#FF0000>(Re)Order by Drag n Drop</font>/Select/Delete annotations',
                                supported_files=[],
                                default_double_click_behaviour=None, detect_list_order_change=True)
            self.list.list.selectionModel().selectionChanged.connect(self.listSelectionChanged)
            self.list.list.selectionModel().selectionChanged.connect(self.selectionUpdated)
            self.list.list.orderChanged.connect(self.listOrderChanged)
            self.list.deletePressed.connect(self.deletePressedInTheList)

            # Below we will only keep the interesting buttons from the qtoolbar
            actions_to_keep = ['elete']
            # Get a list of all QToolButtons in the toolbar
            tool_buttons = self.list.tb.findChildren(QToolButton)
            # Iterate over the QToolButtons and remove the ones that don't match the patterns in actions_to_keep

            for tool_button in tool_buttons:
                match_found = False
                # Get the associated QAction of the tool_button
                action = tool_button.defaultAction()
                if action is not None:
                    for pattern in actions_to_keep:
                        if pattern in action.text():
                            match_found = True
                            break
                    if not match_found:
                        # Remove the QAction associated with the QToolButton from the toolbar
                        self.list.tb.removeAction(action)
                        # Delete the QToolButton object
                        tool_button.setParent(None) # DEV NOTE KEEP bug fix to allow for delete later to work
                        tool_button.deleteLater()

            # add the crop and rotate widget here
            content_widget3 = QWidget()
            self.scroll_area3 = QScrollArea()
            self.scroll_area3.setWidgetResizable(True)
            rotate_n_crop_layout = QVBoxLayout(content_widget3)
            self.scroll_area3.setWidget(content_widget3)

            self.rotate_toolbox = QGroupBox('Rotate',objectName='rotate_toolbox')
            self.rotate_toolbox.setEnabled(True)
            self.rotate_toolbox.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
            rotate_toolbox_layout = QGridLayout(self.rotate_toolbox)
            label = QLabel('Angle (degrees):')
            rotate_toolbox_layout.addWidget(label, 0, 0)
            self.rotate_image_spinbox = QDoubleSpinBox()
            self.rotate_image_spinbox.setSingleStep(1)
            self.rotate_image_spinbox.setValue(0)
            self.rotate_image_spinbox.setRange(-359,359)
            self.rotate_image_spinbox.valueChanged.connect(self.compute_rotation_n_crop_polygon)
            rotate_toolbox_layout.addWidget(self.rotate_image_spinbox, 0, 1)
            # Add a "Reset Angle" button
            reset_angle_button = QPushButton("Reset Angle")
            reset_angle_button.setFocusPolicy(Qt.NoFocus)
            reset_angle_button.clicked.connect(self.reset_angle)
            rotate_toolbox_layout.addWidget(reset_angle_button, 1, 0, 1, 2)

            rotate_n_crop_layout.addWidget(self.rotate_toolbox)

            # mirroring is a drawing property: the image's pixels stay the original
            self.flip_toolbox = QGroupBox('Flip', objectName='flip_toolbox')
            flip_toolbox_layout = QVBoxLayout(self.flip_toolbox)
            self.flip_h_checkbox = QCheckBox('Flip horizontally (left ↔ right)')
            self.flip_v_checkbox = QCheckBox('Flip vertically (top ↔ bottom)')
            for box in (self.flip_h_checkbox, self.flip_v_checkbox):
                box.setFocusPolicy(Qt.NoFocus)
                box.toggled.connect(self.apply_flip)
                flip_toolbox_layout.addWidget(box)
            rotate_n_crop_layout.addWidget(self.flip_toolbox)

            self.crop_toolbox = QGroupBox('Crop', objectName='crop_toolbox')
            self.crop_toolbox.setEnabled(True)
            crop_toolbox_layout = QGridLayout(self.crop_toolbox)

            _CROP_COLORS = {
                'left':   '#e74c3c',
                'right':  '#3498db',
                'top':    '#2ecc71',
                'bottom': '#f39c12',
            }

            label = QLabel('Left:')
            label.setStyleSheet(f'color: {_CROP_COLORS["left"]}; font-weight: bold;')
            crop_toolbox_layout.addWidget(label, 0, 0)
            self.crop_left_spinbox = QSpinBox()
            self.crop_left_spinbox.setMaximum(100000)
            self.crop_left_spinbox.setSingleStep(1)
            self.crop_left_spinbox.setValue(0)
            self.crop_left_spinbox.valueChanged.connect(self.compute_rotation_n_crop_polygon)
            crop_toolbox_layout.addWidget(self.crop_left_spinbox, 0, 1)

            label = QLabel('Right:')
            label.setStyleSheet(f'color: {_CROP_COLORS["right"]}; font-weight: bold;')
            crop_toolbox_layout.addWidget(label, 1, 0)
            self.crop_right_spinbox = QSpinBox()
            self.crop_right_spinbox.setMaximum(100000)
            self.crop_right_spinbox.setSingleStep(1)
            self.crop_right_spinbox.setValue(0)
            self.crop_right_spinbox.valueChanged.connect(self.compute_rotation_n_crop_polygon)
            crop_toolbox_layout.addWidget(self.crop_right_spinbox, 1, 1)

            label = QLabel('Top:')
            label.setStyleSheet(f'color: {_CROP_COLORS["top"]}; font-weight: bold;')
            crop_toolbox_layout.addWidget(label, 2, 0)
            self.crop_top_spinbox = QSpinBox()
            self.crop_top_spinbox.setMaximum(100000)
            self.crop_top_spinbox.setSingleStep(1)
            self.crop_top_spinbox.setValue(0)
            self.crop_top_spinbox.valueChanged.connect(self.compute_rotation_n_crop_polygon)
            crop_toolbox_layout.addWidget(self.crop_top_spinbox, 2, 1)

            label = QLabel('Bottom:')
            label.setStyleSheet(f'color: {_CROP_COLORS["bottom"]}; font-weight: bold;')
            crop_toolbox_layout.addWidget(label, 3, 0)
            self.crop_bottom_spinbox = QSpinBox()
            self.crop_bottom_spinbox.setMaximum(100000)
            self.crop_bottom_spinbox.setSingleStep(1)
            self.crop_bottom_spinbox.setValue(0)
            self.crop_bottom_spinbox.valueChanged.connect(self.compute_rotation_n_crop_polygon)
            crop_toolbox_layout.addWidget(self.crop_bottom_spinbox, 3, 1)

            # Add a "Reset Crops" button
            reset_crops_button = QPushButton("Reset Crops")
            reset_crops_button.setFocusPolicy(Qt.NoFocus)
            reset_crops_button.clicked.connect(self.reset_crops)
            crop_toolbox_layout.addWidget(reset_crops_button, 4, 0, 1, 2)

            rotate_n_crop_layout.addWidget(self.crop_toolbox)

            self.AR_display_toolbox = QGroupBox('AR', objectName='AR_display_toolbox')
            self.AR_display_toolbox.setEnabled(True)
            crop_toolbox_layout = QHBoxLayout(self.AR_display_toolbox)
            self.AR_display = QLabel('current AR (w/h): 1.0')
            crop_toolbox_layout.addWidget(self.AR_display)

            rotate_n_crop_layout.addWidget(self.AR_display_toolbox)

            tab_widget = QTabWidget()
            tab_widget.setMaximumWidth(500)

            # Add the dock widgets to the tab widget
            tab_widget.addTab(self.comments_widget, "File Infos + Scale")
            tab_widget.addTab(self.content_widget, "Annotations")
            tab_widget.addTab(self.scroll_area2, "Texts")
            tab_widget.addTab(self.scroll_area3, "Rotate + Crop")
            tab_widget.addTab(self.script_widget, "Script")
            tab_widget.addTab(pub_scroll, "Export style")
            tab_widget.addTab(self.list, "Layers")
            self.tab_widget = tab_widget        # open_tab(): Draw ROIs… starts on the drawing tools

            mainLayout = QHBoxLayout(self)
            mainLayout.addWidget(self._image_column())
            mainLayout.addWidget(tab_widget)
            # the Rotate + Crop tab lets the mouse drag the crop rectangle
            tab_widget.currentChanged.connect(self._on_tab_changed)
            # the drawing tools first (a double click on a panel opened 'File Infos')
            self.open_tab('Annotations')

            self.shapes_toolbox = QGroupBox('Shapes',objectName='shapes_toolbox')
            self.shapes_toolbox.setEnabled(True)

            shapes_toolbox_layout = QGridLayout()

            rectangle = QPushButton()
            rectangle.setFocusPolicy(Qt.NoFocus)
            rectangle.setIcon(get_icon("mdi.rectangle-outline"))
            rectangle.setToolTip("Rectangle")
            rectangle.clicked.connect(
                self.qt_viewer.change_shape)  # this is how one can pass the button to the function to
            shapes_toolbox_layout.addWidget(rectangle, 0, 0)
            circle = QPushButton()
            circle.setFocusPolicy(Qt.NoFocus)
            circle.setIcon(get_icon("fa5.circle"))
            circle.setToolTip("Circle")
            circle.clicked.connect(self.qt_viewer.change_shape)
            shapes_toolbox_layout.addWidget(circle, 0, 1)

            arrow = QPushButton()
            arrow.setFocusPolicy(Qt.NoFocus)
            arrow.setIcon(get_icon("mdi.arrow-top-right-bottom-left"))
            arrow.setToolTip("Dual Headed Arrow")
            arrow.clicked.connect(self.qt_viewer.change_shape)
            shapes_toolbox_layout.addWidget(arrow, 0, 2)
            significance_bracket = QPushButton("Significance (*)")
            significance_bracket.setFocusPolicy(Qt.NoFocus)
            significance_bracket.setToolTip(
                "Significance bracket — drag horizontally over two bars, then type a label (*, n.s., p<0.001…)")
            significance_bracket.clicked.connect(self.qt_viewer.change_shape)
            shapes_toolbox_layout.addWidget(significance_bracket, 4, 1, 1, 2)   # (4, 0) is 'arrowhead only'
            text = QPushButton()
            text.setFocusPolicy(Qt.NoFocus)
            text.setIcon(get_icon("ri.text"))
            text.setToolTip("Floating txt")
            text.clicked.connect(self.qt_viewer.change_shape)
            # content_layout.addWidget(text)
            shapes_toolbox_layout.addWidget(text, 1, 1)

            line = QPushButton()
            line.setFocusPolicy(Qt.NoFocus)
            line.setIcon(get_icon("ph.line-segment-fill"))
            line.setToolTip("Line")
            line.clicked.connect(self.qt_viewer.change_shape)
            shapes_toolbox_layout.addWidget(line, 1, 2)

            freehand = QPushButton()
            freehand.setFocusPolicy(Qt.NoFocus)
            freehand.setIcon(get_icon("mdi6.draw"))
            freehand.setToolTip("hand drawing")
            freehand.clicked.connect(self.qt_viewer.change_shape)
            shapes_toolbox_layout.addWidget(freehand, 2, 0)

            square = QPushButton()
            square.setFocusPolicy(Qt.NoFocus)
            square.setIcon(get_icon("mdi6.square-outline"))
            square.setToolTip("square")
            square.clicked.connect(self.qt_viewer.change_shape)
            shapes_toolbox_layout.addWidget(square, 2, 1)

            polyline = QPushButton()
            polyline.setFocusPolicy(Qt.NoFocus)
            polyline.setIcon(get_icon("mdi.vector-polyline"))
            polyline.setToolTip("polyline")
            polyline.clicked.connect(self.qt_viewer.change_shape)
            shapes_toolbox_layout.addWidget(polyline, 2, 2)

            Ellipse = QPushButton()
            Ellipse.setFocusPolicy(Qt.NoFocus)
            Ellipse.setIcon(get_icon("mdi.ellipse-outline"))
            Ellipse.setToolTip("Ellipse")
            Ellipse.clicked.connect(self.qt_viewer.change_shape)
            shapes_toolbox_layout.addWidget(Ellipse, 3, 0)

            polygon = QPushButton()
            polygon.setFocusPolicy(Qt.NoFocus)
            polygon.setIcon(get_icon("mdi.pentagon-outline"))
            polygon.setToolTip("Polygon")
            polygon.clicked.connect(self.qt_viewer.change_shape)
            shapes_toolbox_layout.addWidget(polygon, 3, 1)

            scale_bar_button = QPushButton("ScaleBar")
            scale_bar_button.setFocusPolicy(Qt.NoFocus)
            scale_bar_button.setToolTip("Scale Bar")
            scale_bar_button.clicked.connect(self._add_scale_bar)
            shapes_toolbox_layout.addWidget(scale_bar_button, 3, 2)

            arrow = QPushButton()
            arrow.setFocusPolicy(Qt.NoFocus)
            arrow.setIcon(get_icon("mdi.arrow-bottom-right"))
            arrow.setToolTip("Arrow")
            arrow.clicked.connect(self.qt_viewer.change_shape)
            shapes_toolbox_layout.addWidget(arrow, 1, 0)

            # the head alone, larger, as in papers: drag towards the feature
            arrowhead = QPushButton()
            arrowhead.setFocusPolicy(Qt.NoFocus)
            arrowhead.setIcon(get_icon("mdi.navigation"))
            arrowhead.setToolTip("Arrowhead only (a larger head, no line): drag towards the feature")
            arrowhead.clicked.connect(self.qt_viewer.change_shape)
            shapes_toolbox_layout.addWidget(arrowhead, 4, 0)

            if False:
                # not implemented yet
                Edit = QPushButton('Edit selected ROI')
                # Edit.setEnabled(False)
                Edit.setToolTip("Edit selected ROI")
                # content_layout.addWidget(Edit)
                shapes_toolbox_layout.addWidget(Edit, 4, 0, 1, 3)

                changeWidthHeight = QPushButton('width/height')
                # changeWidthHeight.setEnabled(False)
                # content_layout.addWidget(changeWidthHeight)
                shapes_toolbox_layout.addWidget(changeWidthHeight, 5, 0, 1, 3)

            jLabel2 = QLabel('Contour:')
            shapes_toolbox_layout.addWidget(jLabel2, 6, 0)
            self.contourColor = QPushButton()  # new Commons.PaintedButton()
            self.contourColor.setFocusPolicy(Qt.NoFocus)
            self.set_button_color(self.contourColor, self.qt_viewer.contour_color)
            self.contourColor.clicked.connect(partial(self.qt_viewer.color_picker, self.qt_viewer.set_contour_color))
            shapes_toolbox_layout.addWidget(self.contourColor, 6, 1, 1, 2)

            jLabel12 = QLabel('Fill:')
            shapes_toolbox_layout.addWidget(jLabel12, 7, 0)
            self.fillColor = QPushButton()  # new Commons.PaintedButton()
            self.fillColor.setFocusPolicy(Qt.NoFocus)
            self.set_button_color(self.fillColor, self.qt_viewer.fill_color)
            self.fillColor.clicked.connect(partial(self.qt_viewer.color_picker, self.qt_viewer.set_fill_color))
            self.fillColor.clicked.connect(self.set_scroll_area_bg_color)
            self.set_scroll_area_bg_color() # apply the bg color if any
            shapes_toolbox_layout.addWidget(self.fillColor, 7, 1, 1, 1)

            self.removeFillColor = QPushButton('Reset')  # new Commons.PaintedButton()
            self.removeFillColor.setToolTip('Remove background color')
            self.removeFillColor.setFocusPolicy(Qt.NoFocus)
            self.removeFillColor.clicked.connect(self.reset_fill_color)
            shapes_toolbox_layout.addWidget(self.removeFillColor, 7, 2, 1, 1)
            # the panel's background in the colour of the image's own background (MCP:
            # set_image_property fill_color="auto")
            self.matchFillColor = QPushButton('From image')
            self.matchFillColor.setToolTip("Panel background (seen around a rotated image) in the colour of "
                                           "the image's own background, read from its edge pixels")
            self.matchFillColor.setFocusPolicy(Qt.NoFocus)
            self.matchFillColor.clicked.connect(self.match_image_background)
            shapes_toolbox_layout.addWidget(self.matchFillColor, 7, 3, 1, 1)
            jLabel17 = QLabel('Opacity')
            shapes_toolbox_layout.addWidget(jLabel17, 8, 0)
            self.opacity_spinner = QDoubleSpinBox()
            self.opacity_spinner.setSingleStep(0.05)
            self.opacity_spinner.setRange(0, 1)
            self.opacity_spinner.setValue(1)
            self.opacity_spinner.valueChanged.connect(self.opacity_changed)

            shapes_toolbox_layout.addWidget(self.opacity_spinner, 8, 1, 1, 2)

            jLabel9 = QLabel('Rotation :')
            shapes_toolbox_layout.addWidget(jLabel9, 9, 0)
            self.rotation_spinner = QDoubleSpinBox(objectName='rotation_spinner')
            self.rotation_spinner.setSingleStep(1)
            self.rotation_spinner.setRange(-359, 359)
            self.rotation_spinner.setValue(0)
            self.rotation_spinner.valueChanged.connect(self.rotation_changed)
            # content_layout.addWidget(jSpinner7)
            shapes_toolbox_layout.addWidget(self.rotation_spinner, 9, 1, 1, 2)
            # "COnvert a rectangular ROI to an image inset"
            self.toInset = QPushButton('Rect ROI --> Inset')
            self.toInset.setFocusPolicy(Qt.NoFocus)
            self.toInset.clicked.connect(self.ROI_to_crop_or_inset)
            shapes_toolbox_layout.addWidget(self.toInset, 10, 0)
            self.toCrop = QPushButton('Rect ROI --> Crop')
            self.toCrop.setFocusPolicy(Qt.NoFocus)
            self.toCrop.clicked.connect(self.ROI_to_crop_or_inset)
            shapes_toolbox_layout.addWidget(self.toCrop, 10, 1, 1, 2)
            # leader lines from the ROI to its inset, ending exactly on the inset's corners
            self.connectInset = QPushButton('Connect ROI \u2194 inset')
            self.connectInset.setFocusPolicy(Qt.NoFocus)
            self.connectInset.setToolTip('Two lines from the rectangle ROI to its inset (the magnified view), '
                                         'so one sees they are the same region. Select the ROI first when '
                                         'the image has several.')
            self.connectInset.clicked.connect(self.connect_roi_to_inset)
            shapes_toolbox_layout.addWidget(self.connectInset, 11, 0, 1, 3)
            # a line that stays attached to two shapes when they move, as in PowerPoint
            self.connectShapes = QPushButton('Connect two shapes')
            self.connectShapes.setFocusPolicy(Qt.NoFocus)
            self.connectShapes.setToolTip('Select two shapes (ROIs, texts or an inset; Ctrl+click), then click: '
                                          'a connector line joins their nearest corners or edge middles and '
                                          'stays attached when either is moved.')
            self.connectShapes.clicked.connect(self.connect_two_shapes)
            shapes_toolbox_layout.addWidget(self.connectShapes, 12, 0, 1, 2)
            # where the connector ends sit: the nearest corners / edge middles, or the
            # centres of the two shapes (the user's request, 2026-11-12)
            self.connectSite = QComboBox()
            self.connectSite.addItem('Nearest corner/edge', 'auto')
            self.connectSite.addItem('Shape centres', 'center')
            self.connectSite.setToolTip('Where the connector ends attach on the two shapes')
            shapes_toolbox_layout.addWidget(self.connectSite, 12, 2)
            # every ROI at once (a chat removed 26 ellipses one by one, 2026-11-13)
            self.removeAllRois = QPushButton('Remove all ROIs')
            self.removeAllRois.setFocusPolicy(Qt.NoFocus)
            self.removeAllRois.setToolTip('Remove every rectangle, ellipse and polygon of this image, and the '
                                          'connectors joining them (Ctrl+Z puts them back). The ROI an inset '
                                          'shows, lines, arrows, texts and scale bars stay.')
            self.removeAllRois.clicked.connect(self.remove_all_rois)
            shapes_toolbox_layout.addWidget(self.removeAllRois, 13, 0, 1, 3)

            self.shapes_toolbox.setLayout(shapes_toolbox_layout)
            content_layout.addWidget(self.shapes_toolbox)

            # line style toolbox
            self.line_toolbox = QGroupBox('Line style',objectName='line_toolbox')
            self.line_toolbox.setEnabled(True)

            line_toolbox_layout = QGridLayout()
            jLabel1 = QLabel('Stroke Size:')
            # content_layout.addWidget(jLabel1)
            line_toolbox_layout.addWidget(jLabel1, 0, 0)
            self.line_stroke_size = QDoubleSpinBox(objectName='line_stroke_size')
            # self.line_stroke_size.setRange(0.0, 100.0)
            self.line_stroke_size.setMinimum(0.1)
            self.line_stroke_size.setValue(0.65)
            self.line_stroke_size.setSingleStep(0.05)
            self.line_stroke_size.valueChanged.connect(self.on_line_stroke_size_value_changed)
            line_toolbox_layout.addWidget(self.line_stroke_size, 0, 1)

            jLabel5 = QLabel('Type:')
            line_toolbox_layout.addWidget(jLabel5, 1, 0)
            self.line_dotted_pattern_combo = QComboBox(objectName='self.line_dotted_pattern_combo')
            self.line_dotted_pattern_combo.addItems(["SolidLine", "DashLine", "DashDotLine", "DotLine", "DashDotDotLine", "CustomDashLine"])
            self.line_dotted_pattern_combo.currentTextChanged.connect(self.line_style_changed)

            # content_layout.addWidget(self.line_dotted_pattern_combo)
            line_toolbox_layout.addWidget(self.line_dotted_pattern_combo, 1, 1)
            jLabel6 = QLabel('Custom dash pattern:')
            # content_layout.addWidget(jLabel6)
            line_toolbox_layout.addWidget(jLabel6, 2, 0)
            self.lineEdit = QLineEdit()
            self.lineEdit.setText('1, 4, 5, 4')
            self.lineEdit.setEnabled(False)
            self.lineEdit.textChanged.connect(self.line_style_changed)
            line_toolbox_layout.addWidget(self.lineEdit, 2, 1)
            # add a text change to adapt the pattern after some delay maybe

            self.line_toolbox.setLayout(line_toolbox_layout)
            content_layout.addWidget(self.line_toolbox)

            if True:
                # arrow parameters -−> maybe reactivate some day
                # new group
                self.arrow_toolbox = QGroupBox('Arrow style', objectName='arrow_toolbox')
                # self.arrow_toolbox.setEnabled(False)
                arrow_toolbox_layout = QGridLayout()
                jLabel3 = QLabel('Head w (scale):')
                arrow_toolbox_layout.addWidget(jLabel3, 0, 0)
                # content_layout.addWidget(jLabel3)
                self.arrow_width_scaler = QSpinBox(objectName='self.arrow_width_scaler')
                self.arrow_width_scaler.setValue(4)
                self.arrow_width_scaler.valueChanged.connect(self.arrowhead_width_height_changed)
                arrow_toolbox_layout.addWidget(self.arrow_width_scaler, 0, 1)
                # content_layout.addWidget(self.arrow_width_scaler)
                jLabel10 = QLabel('Head h (scale):')
                # content_layout.addWidget(jLabel10)
                arrow_toolbox_layout.addWidget(jLabel10, 0, 2)
                self.arrow_height_scaler = QSpinBox(objectName='self.arrow_height_scaler')
                self.arrow_height_scaler.setValue(12)
                self.arrow_height_scaler.valueChanged.connect(self.arrowhead_width_height_changed)
                # content_layout.addWidget(self.arrow_height_scaler)
                arrow_toolbox_layout.addWidget(self.arrow_height_scaler, 0, 3)

                if False:
                    # maybe specify arrowhead type here
                    jLabel11 = QLabel('Type:')
                    # content_layout.addWidget(jLabel11)
                    arrow_toolbox_layout.addWidget(jLabel11, 1, 0)
                    jComboBox2 = QComboBox(objectName='jComboBox2')
                    # add single headed arrow option
                    jComboBox2.addItem("Single Headed Arrow →")
                    # add double headed arrow option
                    jComboBox2.addItem("Double Headed Arrow ↔")
                    # content_layout.addWidget(jComboBox2)
                    arrow_toolbox_layout.addWidget(jComboBox2, 1, 1, 1, 3)

                if False:
                    jLabel13 = QLabel('Filling:')
                    # content_layout.addWidget(jLabel13)
                    arrow_toolbox_layout.addWidget(jLabel13, 1, 2)
                    # "Filled", "Outline", "Fancy"
                    jComboBox4 = QComboBox(objectName='jComboBox4')
                    # content_layout.addWidget(jComboBox4)
                    arrow_toolbox_layout.addWidget(jComboBox4, 1, 3)
                self.arrow_toolbox.setLayout(arrow_toolbox_layout)

                if False: # so far inactivate the arrowhead width and height until I set it
                    content_layout.addWidget(self.arrow_toolbox)

            if False:
                # not implemented yet
                self.bracket_toolbox = QGroupBox('Bracket',objectName='bracket_toolbox')
                self.bracket_toolbox.setEnabled(False)

                bracket_toolbox_layout = QGridLayout()

                jLabel4 = QLabel('Bracket Width:')
                # content_layout.addWidget(jLabel4)
                bracket_toolbox_layout.addWidget(jLabel4, 0, 0)
                jSpinner3 = QSpinBox(objectName='jSpinner3')
                # content_layout.addWidget(jSpinner3)
                bracket_toolbox_layout.addWidget(jSpinner3, 0, 1)

                self.bracket_toolbox.setLayout(bracket_toolbox_layout)
                content_layout.addWidget(self.bracket_toolbox)

                # new toolbox
                self.misc_toolbox = QGroupBox('Misc',objectName='misc_toolbox')
                self.misc_toolbox.setEnabled(True)

                misc_toolbox_layout = QGridLayout()

                # other tools
                # jList1 = new javax.swing.JList()
                # content_layout.addWidget(jList1)
                erode = QPushButton('Erode')
                erode.setEnabled(False)
                erode.clicked.connect(self.qt_viewer.erode)
                # content_layout.addWidget(erode)
                misc_toolbox_layout.addWidget(erode, 0, 0)
                dilate = QPushButton('Dilate')
                dilate.setEnabled(False)
                dilate.clicked.connect(self.qt_viewer.dilate)
                # content_layout.addWidget(dilate)
                misc_toolbox_layout.addWidget(dilate, 0, 1)
                reCenter = QPushButton('Move to ori (0,0)')
                reCenter.clicked.connect(self.qt_viewer.move_to_origin)
                misc_toolbox_layout.addWidget(reCenter, 0, 2)

                self.misc_toolbox.setLayout(misc_toolbox_layout)
                content_layout.addWidget(self.misc_toolbox)

            # Adjust scroll area properties
            # self.scroll_area.setWidgetResizable(True)

        # we reload all the parameters of the image
        self.load_background_parameters()
        # the display range too: it was never loaded, so the editor showed the
        # defaults and touching any range control overwrote a saved custom range
        if self.qt_viewer.background:
            self.update_normalization()
            self.update_spin_boxes()
        self.update_dimension_sliders()
        self.update_proj_z_range_widget()
        self.update_channel_layout()

        if self.qt_viewer.background:
            self.qt_viewer.background.setTopLeft(0, 0)
            self.qt_viewer.background.set_to_scale(1)
            self.qt_viewer.background.set_rotation(0)
            # I need reset crop when I do that
            self.qt_viewer.background.crop_left=0
            self.qt_viewer.background.crop_right = 0
            self.qt_viewer.background.crop_top = 0
            self.qt_viewer.background.crop_bottom = 0

        self.setMinimumSize(800, 600)
        # self.resize(800, 700)
        # self.setFixedSize(900, 760)
        self.qt_viewer.update_size()
        self.qt_viewer.update()


    def slider_dimension_value_changed_delayed(self):
        self.timer_dim_slider.start()

    def update_channel_layout(self):
        clear_layout(self.channel_layout)
        self.channel_boxes = []
        # Iterate over the channels in the image
        if self.qt_viewer.background and isinstance(self.qt_viewer.background.img, np.ndarray) and 'c' in guess_dimensions(self.qt_viewer.background.img): # if no c we must not do anything with the last channel as this is not a 'c'
            for i in range(self.qt_viewer.background.img.shape[-1]):
                # Create a new QCheckBox for this channel
                check_box = QCheckBox(f"{i + 1}")  # channels counted from 1, as everywhere else
                if self.qt_viewer.background.channels and len(self.qt_viewer.background.channels)==self.qt_viewer.background.img.shape[-1]:
                    # we try to reload the previously loaded channels
                    check_box.setChecked(self.qt_viewer.background.channels[i])
                else:
                    check_box.setChecked(True)
                check_box.stateChanged.connect(self.slider_dimension_value_changed)
                # Add the check box to the layout
                self.channel_layout.addWidget(check_box)
                self.channel_boxes.append(check_box)

            # Create a QPushButton instance
            # print('I shall be called') #--> it is called so why is it not visible


            # self.channel_layout.addWidget(QLabel('test'))
            # self.channel_layout.addWidget(QLabel('test2'))

            # self.channel_layout.update()
            # self.channel_box.adjustSize()
            # self.channel_layout.update()
            # print('I shall be called2')
        else:
            # print('cancelled dab')
            pass
        self.update_series_widget()

    def reset_LUTs(self):
        # print('resetting_luts called ACTION REQUIRED!!!')
        self.qt_viewer.background.LUTs = None
        self.qt_viewer.background.update_qimage()  # we force the qimage to change and display the right LUT --> TODO
        self.qt_viewer.update()

    def set_LUTs(self):
        # print('widget to set the LUTS ACTION REQUIRED')
        old_luts= self.qt_viewer.background.LUTs
        # specified_luts = [None, None, 'DNA']  # simulate existing channels
        # Create a LutWidget instance
        guessed_dims = guess_dimensions(self.qt_viewer.background.img)

        # print('guessed_dims',guessed_dims)
        if guessed_dims and 'c' in guessed_dims:
            lut_widget = LutWidget(nb_channels=self.qt_viewer.background.img.shape[-1], user_specified_luts=old_luts)
        else:
            lut_widget = LutWidget(nb_channels=1, user_specified_luts=old_luts)

        custom_dialog = CustomDialog(title="Edit Look Up Tables (LUTs)", message="Do you want to proceed?", main_widget=lut_widget,
                                     parent=self, options=['Ok', 'Cancel'],
                                     auto_adjust=True)  # that is really very good --> I can do it like that
        if custom_dialog.exec_() == QDialog.Accepted:
            # print('need to recover the image and do things with it')
            # # TODO I need also restore the initial scale of the image --> so I need get it before hand
            # print(custom_dialog.main_widget.qt_viewer.background)  # TODO --> maybe add a method to simplify that ???? because that is a bit heavy
            # print('new luts to apply to the image', lut_widget.getAllLuts())
            self.qt_viewer.background.LUTs = lut_widget.getAllLuts()
            self.qt_viewer.background.update_qimage() # we force the qimage to change and display the right LUT --> TODO
            self.qt_viewer.update()
        else:
            # print('need to reset the changes --> see how to implement that can I simply clone all the shapes and edit the clone or do I need smthg smarter ??? no clue not so easy ')  # need a bit of thinking
            # else keep previous lut and restore them and nothing todo
            self.qt_viewer.background.LUTs = old_luts

    def update_series_widget(self):
        """Show or hide the series group box depending on whether the image has multiple series."""
        if not hasattr(self, 'series_box'):
            return
        bg = self.qt_viewer.background
        if bg is None or not isinstance(getattr(bg, 'filename', None), str):
            self.series_box.setVisible(False)
            return
        try:
            from batoolset.img import get_series_info
            n, _ = get_series_info(bg.filename)
            self.series_box.setVisible(n > 1)
        except Exception:
            self.series_box.setVisible(False)

    def change_series(self):
        """Reload the background image using a user-selected series."""
        bg = self.qt_viewer.background
        if bg is None or not isinstance(getattr(bg, 'filename', None), str):
            return
        try:
            from batoolset.img import get_series_info, Img
            n, names = get_series_info(bg.filename)
        except Exception:
            return
        if n <= 1:
            return

        # Build and show a simple selection dialog
        dlg = QDialog(self)
        dlg.setWindowTitle("Change Series")
        layout = QVBoxLayout(dlg)
        import os as _os
        layout.addWidget(QLabel(
            f"<b>{_os.path.basename(bg.filename)}</b> — select series to display:"
        ))
        list_widget = QListWidget()
        for i, name in enumerate(names):
            list_widget.addItem(f"[{i}] {name}")
        current_serie = getattr(bg, 'serie_to_open', None) or 0
        list_widget.setCurrentRow(current_serie)
        layout.addWidget(list_widget)

        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("Apply")
        cancel_btn = QPushButton("Cancel")
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

        selected = [None]

        def on_ok():
            selected[0] = list_widget.currentRow()
            dlg.accept()

        ok_btn.clicked.connect(on_ok)
        cancel_btn.clicked.connect(dlg.reject)
        list_widget.itemDoubleClicked.connect(lambda _: on_ok())

        if dlg.exec_() != QDialog.Accepted or selected[0] is None:
            return

        new_serie = selected[0]
        if new_serie == getattr(bg, 'serie_to_open', None):
            return  # nothing changed

        try:
            new_img = Img(bg.filename, serie_to_open=new_serie)
        except Exception:
            return

        bg.serie_to_open = new_serie
        bg.img = new_img
        # Reset all state that is specific to the old series
        bg.dimensions = None       # slider positions — must be cleared before update_qimage
        bg.lower_indices = None
        bg.upper_indices = None
        bg.lower_values = None
        bg.upper_values = None
        bg.update_qimage()
        self.qt_viewer.update_size()
        self.qt_viewer.update()
        self.update_dimension_sliders()  # rebuild sliders for the new image shape
        self.update_proj_z_range_widget()
        self.update_channel_layout()

    def update_conversion_factor(self):
        # self.ignore_changes = True
        try:
            if self.qt_viewer.background.px_to_unit_conversion_factor:
                try:
                    self.scale_conversion_spinner.setValue(self.qt_viewer.background.px_to_unit_conversion_factor)
                except Exception:
                    print('Setting conversion factor failed --> resetting to 1',
                          self.qt_viewer.background.px_to_unit_conversion_factor)
                    self.scale_conversion_spinner.setValue(0)
            else:
                self.scale_conversion_spinner.setValue(0)
            self.qt_viewer.update()
        except Exception:
            self.scale_conversion_spinner.setValue(0)
        # self.qt_viewer.update()
        # self.ignore_changes = False

    def update_normalization(self):
        # print('update_normalization called --> ACTION REQUIRED!!!')

        if self.timer.isActive():
            self.update_other_spin_box()        # what is being typed wins over a refresh

        self.ignore_changes = True

        if self.qt_viewer.background and self.qt_viewer.background.normalization and isinstance(self.qt_viewer.background.img, np.ndarray):
            normalization = self.qt_viewer.background.normalization
            # (searched by its text, the saved range was never found and came back as "Whole Stack")
            self.min_max_combo_box.setCurrentIndex(max(0, self.min_max_combo_box.findData(normalization.get('range'))))
            self._show_display_range(normalization.get('min_value'), normalization.get('max_value'))
            # (each box used to be loaded from the OTHER setting, so reopening the
            # editor swapped "per channel" and "ignore hot spots")
            try:
                self.per_channel_checkbox.setChecked(bool(self.qt_viewer.background.normalization['per_channel']))
            except Exception:
                self.per_channel_checkbox.setChecked(False)
            try:
                self.ignore_hot_spots.setChecked(bool(self.qt_viewer.background.normalization['ignore_hot_spots']))
            except Exception:
                self.ignore_hot_spots.setChecked(False)
        else:
            self.min_max_combo_box.setCurrentIndex(0)
            self._show_display_range()
            self.per_channel_checkbox.setChecked(False)
            self.ignore_hot_spots.setChecked(False)

        self.ignore_changes = False

    def _show_display_range(self, low=None, high=None):
        """Show the display range in the two boxes without saving it back into the image. A limit
        that is not given is the image's own. Float images get the decimals they need."""
        img = self.qt_viewer.background.img if self.qt_viewer.background else None
        is_float = isinstance(img, np.ndarray) and img.dtype.kind == 'f'
        lowest, highest = 0., 255.
        if isinstance(img, np.ndarray) and img.size and img.dtype.kind in 'buif':
            values = img[np.isfinite(img)] if is_float else img
            if values.size:
                lowest, highest = float(values.min()), float(values.max())

        def number(value, default):
            try:
                value = float(value)
            except (TypeError, ValueError):
                return default
            return value if np.isfinite(value) else default
        low, high = number(low, lowest), number(high, highest)
        decimals = 0
        if is_float or not (low.is_integer() and high.is_integer()):
            # four significant digits of the narrowest of the two ranges
            spans = [s for s in (abs(high - low), abs(highest - lowest)) if s > 0]
            decimals = int(np.clip(4 - np.floor(np.log10(min(spans))), 2, 15)) if spans else 4
        self._display_range_step = 10. ** -decimals
        bound = max(2. ** 32, *(2 * abs(v) for v in (low, high, lowest, highest)))
        signed = is_float or min(low, lowest) < 0
        self._shown_display_range = {}
        for spin, value, smallest in ((self.min_spin_box, low, 0), (self.max_spin_box, high, 1)):
            spin.blockSignals(True)
            spin.setDecimals(decimals)
            spin.setSingleStep(1 if not decimals else max(abs(highest - lowest) / 100, self._display_range_step))
            spin.setRange(-bound if signed else 0 if decimals else smallest, bound)
            spin.setValue(value)
            spin.blockSignals(False)
            self._shown_display_range[spin] = (spin.value(), value)

    def _display_limit(self, spin):
        """The limit in *spin*: the exact loaded one as long as the box still shows it."""
        shown, exact = self._shown_display_range.get(spin, (None, None))
        return exact if spin.value() == shown else spin.value()

    def flush_pending_changes(self):
        """Apply now what waits for a pause in typing (called on Ok)."""
        for timer, apply in ((self.timer, self.update_other_spin_box),
                             (self.timer_proj_range, self.apply_proj_z_range),
                             (self.timer_dim_slider, self.slider_dimension_value_changed)):
            if timer.isActive():
                timer.stop()
                if self.qt_viewer.background:
                    apply()

    def update_projection(self):
        self.ignore_changes = True
        if self.qt_viewer.background:
            # if isinstance(self.qt_viewer.background.img, np.ndarray):
                if self.qt_viewer.background.projection:
                    idx = self.projection_combo_box.findData(self.qt_viewer.background.projection)
                    if idx>=0:
                        self.projection_combo_box.setCurrentIndex(idx)
                else:
                    self.projection_combo_box.setCurrentIndex(0)

                # print('force update sliders')

        self.ignore_changes = False
        # projections only make sense for a Z / time stack: offered on a plain
        # image they did nothing (kept visible if a saved projection is set)
        self.image_projection_box.setVisible(self._has_projectable_axis()
                                             or self.projection_combo_box.currentData() is not None)
        self.update_proj_z_range_widget()

    def _has_projectable_axis(self):
        """True if the image has an axis with several frames before h (Z, time)."""
        bg = self.qt_viewer.background
        img = getattr(bg, 'img', None)
        if not isinstance(img, np.ndarray):
            return False
        try:
            dims = guess_dimensions(img)
            letter = find_letter_before_h(dims) if dims else None
            return bool(letter) and img.shape[dims.index(letter)] > 1
        except Exception:
            return False

    def open_tab(self, name):
        """Show the tab called *name* ('Annotations' holds the drawing tools:
        ROIs, arrows, texts). True when found."""
        tabs = getattr(self, 'tab_widget', None)
        if tabs is None:
            return False
        import re

        def norm(t):
            return re.sub(r'[^a-z0-9]', '', str(t).lower())
        for i in range(tabs.count()):
            if norm(tabs.tabText(i)) == norm(name):
                tabs.setCurrentIndex(i)
                return True
        return False

    # -- zoom bar, undo, crop rectangle -----------------------------------------
    def _image_column(self):
        """The image with a zoom bar above it (- / + / Fit / 100 %)."""
        column = QFrame()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        # the same icons as the figure window's zoom toolbar
        self.zoom_buttons = {}
        for name, icon, text, tip, slot in (
                ('in', 'ei.zoom-in', 'Zoom in', 'Zoom in (' + self.ctrl_key + ' +, or ' + self.ctrl_key + ' + wheel)', self.qt_viewer.zoom_in),
                ('out', 'ei.zoom-out', 'Zoom out', 'Zoom out (' + self.ctrl_key + ' -, or ' + self.ctrl_key + ' + wheel)', self.qt_viewer.zoom_out),
                ('fit', 'mdi.fit-to-page-outline', 'Fit', 'Fit the whole image in the window (' + self.ctrl_key + ' 0)', self.fit_whole),
                ('100', 'ei.resize-full', '100 %', 'Actual size, 1 image pixel = 1 screen pixel', self.qt_viewer.reset_scale)):
            b = QToolButton()
            b.setText(text)
            try:
                b.setIcon(get_icon(icon))
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            except Exception:
                logger.debug('ignored', exc_info=True)                  # no icon font: the text alone
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _checked=False, slot=slot: slot())
            bar.addWidget(b)
            self.zoom_buttons[name] = b
        self.zoom_label = QLabel()
        bar.addWidget(self.zoom_label)
        bar.addStretch(1)
        layout.addLayout(bar)
        layout.addWidget(self.scrollArea)
        self.qt_viewer.scaleChanged.connect(self._show_zoom)
        self._show_zoom(self.qt_viewer.scale)
        # a big image opens whole, not as its top-left corner at 100 %
        QTimer.singleShot(0, self._fit_if_too_big)
        return column

    def _show_zoom(self, scale):
        self.zoom_label.setText(f'{scale * 100:.0f} %')

    def _fit_if_too_big(self):
        try:
            bounds = self.qt_viewer.updateBoudingRect()
            view = self.scrollArea.viewport().size()
            if bounds and (bounds.width() > view.width() or bounds.height() > view.height()):
                self.fit_whole()
        except RuntimeError:
            pass                      # dialog already closed

    def fit_whole(self):
        """Zoom so the whole image (and its annotations) fits the window."""
        bounds = self.qt_viewer.updateBoudingRect()
        if not bounds or bounds.width() <= 0 or bounds.height() <= 0:
            return
        view = self.scrollArea.viewport().size()
        w = bounds.width() + max(0, bounds.x())
        h = bounds.height() + max(0, bounds.y())
        self.qt_viewer.set_scale(max(self.qt_viewer.min_scaling_factor,
                                     min((view.width() - 4) / w, (view.height() - 4) / h)))

    def undo(self):
        """Ctrl+Z in the editor: the last move, drawing, deletion or crop drag."""
        if self.qt_viewer.undo():
            self.update_annotations_list(lst=self.qt_viewer.shapes, update=True,
                                         repopulate_list=True, repopulate_texts=True)
            return True
        return False

    def _on_tab_changed(self, _index=None):
        crop_tab = self.tab_widget.currentWidget() is self.scroll_area3
        self.qt_viewer.crop_controller = self if crop_tab and self.qt_viewer.background is not None else None
        self.qt_viewer.unsetCursor()
        self.qt_viewer.update()

    def _crop_params(self):
        rect = self.qt_viewer.background.getRect(raw=True)
        return rect.width(), rect.height(), self.rotate_image_spinbox.value()

    def current_crops(self):
        return (self.crop_left_spinbox.value(), self.crop_right_spinbox.value(),
                self.crop_top_spinbox.value(), self.crop_bottom_spinbox.value())

    def restore_crops(self, crops):
        boxes = (self.crop_left_spinbox, self.crop_right_spinbox, self.crop_top_spinbox, self.crop_bottom_spinbox)
        for box, value in zip(boxes, crops):
            box.blockSignals(True)
            box.setValue(int(value))
            box.blockSignals(False)
        self.compute_rotation_n_crop_polygon()

    def crop_hit(self, point, scale):
        if self.qt_viewer.background is None:
            return None
        w, h, angle = self._crop_params()
        return EI.crop_hit(point, w, h, angle, self.current_crops(), scale)

    def figure_inset_corners(self, inset):
        """The inset's corners (tl, tr, br, bl) in image pixels as the FIGURE
        draws it: the panel with this editor's crop and rotation. None when
        the panel is neither cropped nor rotated (this view is then exact)."""
        from pyfigures.zoom_geometry import measured_inset_corners
        bg = self.qt_viewer.background
        if bg is None:
            return None
        crops = self.current_crops()
        angle = self.rotate_image_spinbox.value()
        if not any(crops) and not angle:
            return None
        key = (id(inset), crops, angle, inset.fraction_of_parent_image_width_if_image_is_inset,
               str(inset.placement), tuple(getattr(inset, c, 0) for c in ('crop_left', 'crop_right', 'crop_top', 'crop_bottom')))
        cache = getattr(self, '_inset_corner_cache', None)
        if cache is None:
            cache = self._inset_corner_cache = {}
        if key not in cache:
            saved = (bg.crop_left, bg.crop_right, bg.crop_top, bg.crop_bottom, bg.theta, bg.topLeft(), bg.scale)
            saved_inset = (inset.topLeft(), inset.scale)
            try:
                bg.crop(*crops)
                bg.theta = angle
                bg.setTopLeft(0, 0)
                bg.set_to_scale(1)
                cache[key] = measured_inset_corners(bg, inset)
            finally:
                bg.crop(*saved[:4])
                bg.theta = saved[4]
                bg.setTopLeft(saved[5])
                bg.set_to_scale(saved[6])
                inset.setTopLeft(saved_inset[0])
                inset.set_to_scale(saved_inset[1])
            if len(cache) > 64:
                cache.pop(next(iter(cache)))
        return cache[key]

    def crop_handles(self):
        if self.qt_viewer.background is None:
            return []
        w, h, angle = self._crop_params()
        return EI.crop_handle_points(w, h, angle, self.current_crops())

    def crop_grab(self, point, scale):
        """A press on the crop rectangle: remember what is dragged."""
        grab = self.crop_hit(point, scale)
        self._crop_drag = (grab, self.current_crops(), QPointF(point)) if grab else None
        return grab

    def crop_drag_to(self, point):
        if not getattr(self, '_crop_drag', None):
            return
        grab, start, start_point = self._crop_drag
        w, h, angle = self._crop_params()
        self.restore_crops(EI.drag_crops(grab, start, start_point, point, w, h, angle))

    def update_dimension_sliders(self):
        self.dimsliders = []
        # self.channel_boxes = []
        # empty_widget_layout(self.image_dimension_browser_toolbox)
        clear_layout(self.image_dimension_browser_toolbox_layout)
        if self.qt_viewer.background:
            guessed_dims = guess_dimensions(self.qt_viewer.background.img)
        else:
            guessed_dims = None

        # print('dimensions found0', guessed_dims)

        # print('guessed_dims', guessed_dims, self.qt_viewer.background)

        # empty_layout = self.image_dimension_browser_toolbox.layout()

        # print('empty_layout', empty_layout)

        if guessed_dims:

            # print('dimensions found', guessed_dims)

            try_update = False

            # print('current_dimensions',self.qt_viewer.background.dimensions)

            if self.qt_viewer.background.dimensions:

                try:
                    try_update = len(self.qt_viewer.background.dimensions['order']) == len(self.qt_viewer.background.img.shape) and guess_dimensions(self.qt_viewer.background.img) ==self.qt_viewer.background.dimensions['order']
                except Exception:
                    traceback.print_exc()

            # print('try_update',try_update)

            letter_before_h = find_letter_before_h(guessed_dims)

            self.image_dimension_browser_toolbox.setEnabled(True)
            # if hasattr(self.qt_viewer.background.img,'metadata'):
            for ddd, dim in enumerate(guessed_dims):
                if dim == 'h':  # we stop at h, all other dims are taken into account though
                    break

                dimslider_layout, dimslider = create_dim_slider(dimension=dim,
                                                                max_dim=self.qt_viewer.background.img.shape[ddd])

                # recover from it the slider
                # print(type(dimslider.itemAt(1)))
                # print(dimslider.itemAt(1).value())
                # print('dimslider.value()',dimslider.value()) # now connect all the sliders to somthing cool

                if try_update:
                    try:
                            dimslider.setValue(self.qt_viewer.background.dimensions['values'][ddd])
                    except Exception:
                        # traceback.print_exc()
                        logger.debug('ignored', exc_info=True) # just if dim mismatch is there --> no big deal


                dimslider.valueChanged.connect(self.slider_dimension_value_changed_delayed)
                self.dimsliders.append(dimslider)

                if self.projection_combo_box.currentData(): # if there is a projection ignore the slider that is associated to the projected dim --> smarter idea
                    if dim == letter_before_h :
                        # do I wanna fo that --> No --> maybe set to None
                        # print('skipping dimension due to projection', dim)
                        break

                self.image_dimension_browser_toolbox_layout.addLayout(dimslider_layout)

        else:
            self.image_dimension_browser_toolbox.setEnabled(False)
            if self.qt_viewer.background:
                self.qt_viewer.background.dimensions=None


        # a plain 2-D image (or one whose only extra axis is projected) has no
        # slider to show: the empty box was squeezed into an odd shape
        self.image_dimension_browser_toolbox.setVisible(self.image_dimension_browser_toolbox_layout.count() > 0)
        if hasattr(self, 'image_projection_box'):   # the file may have changed
            self.image_projection_box.setVisible(self._has_projectable_axis()
                                                 or self.projection_combo_box.currentData() is not None)
        # self.comments_widget.update()
        if self.projection_combo_box.currentData() and len(self.dimsliders)>1:
            self.image_dimension_browser_toolbox.adjustSize()
        elif not self.projection_combo_box.currentData():
            self.image_dimension_browser_toolbox.adjustSize()
        # self.comments_widget.adjustSize()

    def update_proj_z_range_widget(self):
        """Show/hide and populate the Z-range spinboxes based on image dims and projection state."""
        if not hasattr(self, 'proj_z_range_widget'):
            return
        bg = self.qt_viewer.background
        has_proj = self.projection_combo_box.currentData() is not None
        has_z = False
        n_z = 1
        if bg is not None and isinstance(getattr(bg, 'img', None), np.ndarray):
            dims = guess_dimensions(bg.img)
            # Use find_letter_before_h (same logic as the projection code) so any
            # projectable dimension (d, t, …) is accepted, not just 'd'.
            proj_letter = find_letter_before_h(dims) if dims else None
            if proj_letter:
                try:
                    n_z = bg.img.shape[dims.index(proj_letter)]
                    has_z = True
                except (IndexError, ValueError):
                    pass
        self.proj_z_range_widget.setVisible(has_proj and has_z)
        if has_proj and has_z:
            if self.timer_proj_range.isActive():
                self.apply_proj_z_range()       # what is being typed wins over a refresh
            self.ignore_changes = True
            self.proj_z_start_spin.setMaximum(n_z - 1)
            self.proj_z_end_spin.setMaximum(n_z)
            z_start = getattr(bg, 'projection_z_start', None)
            z_end   = getattr(bg, 'projection_z_end',   None)
            self.proj_z_start_spin.setValue(int(z_start) if z_start is not None else 0)
            self.proj_z_end_spin.setValue(int(z_end) if z_end is not None else n_z)
            self.ignore_changes = False

    def proj_z_range_changed(self):
        """Called when either Z-range spinbox changes: applied after a short
        pause (see timer_proj_range)."""
        if self.ignore_changes:
            return
        self._proj_range_sender = self.sender()
        sender = self._proj_range_sender
        # the window's focus widget, not hasFocus(): the latter is False while the window is inactive
        if sender is not None and sender.window().focusWidget() in (sender, sender.lineEdit()):
            self.timer_proj_range.start()       # being typed / stepped: wait for a pause
        else:
            self.apply_proj_z_range()           # set from code: at once

    def apply_proj_z_range(self):
        """Apply the Z range typed in the two spin boxes to the image."""
        self.timer_proj_range.stop()
        bg = self.qt_viewer.background
        if bg is None or self.ignore_changes:
            return
        z_start = self.proj_z_start_spin.value()
        z_end   = self.proj_z_end_spin.value()
        if (z_start, z_end) == (getattr(bg, 'projection_z_start', None), getattr(bg, 'projection_z_end', None)):
            return
        # Keep start < end
        if z_start >= z_end:
            self.ignore_changes = True
            if self._proj_range_sender is self.proj_z_start_spin:
                self.proj_z_end_spin.setValue(z_start + 1)
                z_end = z_start + 1
            else:
                self.proj_z_start_spin.setValue(z_end - 1)
                z_start = z_end - 1
            self.ignore_changes = False
        bg.projection_z_start = z_start
        bg.projection_z_end   = z_end
        bg.update_qimage()
        self.qt_viewer.update()

    def projection_changed(self):
        if  self.ignore_changes:
            return

        self.update_dimension_sliders()
        self.qt_viewer.background.projection = self.projection_combo_box.currentData()
        # Reset Z range when projection is turned off
        if self.qt_viewer.background.projection is None:
            self.qt_viewer.background.projection_z_start = None
            self.qt_viewer.background.projection_z_end   = None
        self.update_proj_z_range_widget()
        self.qt_viewer.background.update_qimage()
        self.qt_viewer.update()
        self.qt_viewer.update_size()

        # very good

    def update_spin_boxes(self):
        min_enabled = self.min_max_combo_box.currentData() == "custom"
        self.min_spin_box.setEnabled(min_enabled)
        self.max_spin_box.setEnabled(min_enabled)

    def update_other_spin_box(self):
        if self.source == self.min_spin_box:
            min_value = self.min_spin_box.value()
            if min_value >= self.max_spin_box.value():
                self.max_spin_box.setValue(min_value + self._display_range_step)
        elif self.source == self.max_spin_box:
            max_value = self.max_spin_box.value()
            if max_value <= self.min_spin_box.value():
                self.min_spin_box.setValue(max_value - self._display_range_step)
        self.timer.stop()                       # applied here: not a second time by the timer
        self.emit_params_changed()

    def on_min_max_combo_box_changed(self, index):
        self.update_spin_boxes()
        self.emit_params_changed()

    # def on_max_combo_box_changed(self, index):
    #     self.update_spin_boxes()
    #     self.emit_params_changed()

    def on_min_changed(self, value):
        self.source = self.min_spin_box
        # if value >= self.max_spin_box.value():
        #     # self.max_spin_box.setValue(value + 1)
        #     self.timer.start()
        # else:
        self.timer.start()

    def on_max_changed(self, value):
        self.source = self.max_spin_box
        # if value <= self.min_spin_box.value():
        #     # self.min_spin_box.setValue(value - 1)
        #     self.timer.start()
        # else:
        self.timer.start()

    def on_ignore_outliers_changed(self):
        self.emit_params_changed()
    def on_per_channel_toggled(self, checked):
        self.emit_params_changed()

    def emit_params_changed(self):
        # print('emit_params_changed called',self.ignore_changes)
        if self.ignore_changes:
            return
        # print('emit_params_changed really entering')
        normalization = {
            "range": self.min_max_combo_box.currentData(),
            "min_value": self._display_limit(self.min_spin_box),
            "max_value": self._display_limit(self.max_spin_box),
            "per_channel": self.per_channel_checkbox.isChecked(),
            "ignore_hot_spots": self.ignore_hot_spots.isChecked(),
        }
        self.normalization_params_changed.emit(normalization)
        # do format that whole stuff within a single dict
        self.qt_viewer.background.normalization = normalization
        self.qt_viewer.background.update_qimage()
        self.qt_viewer.update()
        self.qt_viewer.update_size()


    def _add_scale_bar(self):
        """Open ScaleBarEditor to configure a new scale bar and add it to the canvas."""
        # Use the image's stored pixel-to-unit conversion factor if available
        conversion_factor = 0.0
        if self.qt_viewer.background and hasattr(self.qt_viewer.background, 'px_to_unit_conversion_factor'):
            cf = self.qt_viewer.background.px_to_unit_conversion_factor
            if cf:
                conversion_factor = cf

        # Build a default scale bar pre-filled with the image's conversion factor
        default_sb = ScaleBar(
            bar_width_in_units=10 * (conversion_factor if conversion_factor else 1),
            # no legend unless the user types one: the old placeholder text
            # ("Double click to edit") ended up in figures when left as is
            legend=TAText2D(''),
            unit_to_pixel_conversion_factor=conversion_factor if conversion_factor else 1,
            placement='bottom-right',
        )

        editor = ScaleBarEditor(self, default_sb, calibrated=bool(conversion_factor))
        custom_dialog = CustomDialog(
            title='Add Scale Bar',
            message='Set bar size and legend, then click Ok.',
            main_widget=editor,
            parent=self,
            options=['Ok', 'Cancel'],
            auto_adjust=True,
        )

        if custom_dialog.exec_():
            scale_bar = editor.getScaleBar()
            # in the font of the figure's other texts (not Qt's generic "Sans Serif")
            from pyfigures.text_fonts import scale_bar_in_text_font
            scale_bar_in_text_font(scale_bar)
            self.qt_viewer.shapes.append(scale_bar)
            self.qt_viewer.shapeAdded.emit()

    def scale_conversion_spinner_changed(self):
        # print('scale changed ACTION REQUIRED --> TODO --> code that', self.scale_conversion_spinner.value())
        try:
            self.qt_viewer.background.px_to_unit_conversion_factor = self.scale_conversion_spinner.value()
            self.qt_viewer.update_size()
            self.qt_viewer.update()
        except Exception:
            traceback.print_exc()
            print('scale could not be applied --> ignoring')

    def slider_dimension_value_changed(self):
        # print('slider value changed -−> ACTION REQUIRED')
        # print(self.sender(), self.sender().objectName(), self.sender().value()) # I coud put name
        # print('list of all sliders', self.dimsliders)

        # besides name I can get the index directly from the stuff so it is easy
        # I need store the dimensions of the image maybe and the initial image dimensions
        # see how to do that, I guess I may need to do some adjustments at some point!!

        # print('self.channel_boxes',self.channel_boxes)

        if  self.channel_boxes:
            self.qt_viewer.background.channels = None if not self.channel_boxes else [box.isChecked() for box in self.channel_boxes]#[iii for iii, box in enumerate(self.channel_boxes) if box.isChecked()]
            # print('len(self.qt_viewer.background.channels)',self.qt_viewer.background.channels)
        else:
            self.qt_viewer.background.channels = None

        # print('channels_state', self.qt_viewer.background.channels)

        all_the_dims = {}
        all_the_dims['order'] = guess_dimensions(self.qt_viewer.background.img)
        dims = []

        # self.channels

        for slider in self.dimsliders:
            if slider.objectName() =='h': # stop at h dimension
                break
            # image_to_display = image_to_display[slider.value()]
            dims.append(slider.value())
            # print('dim --> ', slider.objectName(), slider.value())

        all_the_dims['values']=dims


        self.qt_viewer.background.dimensions=all_the_dims
        self.qt_viewer.background.update_qimage()
        self.qt_viewer.update()
        self.qt_viewer.update_size()
        #
        #
        #
        # print('all_the_dims', all_the_dims)
        #
        # from batoolset.img import toQimage
        #
        # # plt.close('all')
        # # plt.imshow(image_to_display)
        # # then I need reupdate the qimage from that in fact -> should actually be quite easy in fact
        # self.qt_viewer.background.qimage =toQimage(image_to_display)
        # # plt.show()
        #
        # print('image_to_display at the end', image_to_display.shape, 'vs', self.qt_viewer.background.img.shape)
        # # that works super well and I could really get all --> easy TODO

        # self.qt_viewer.update()

        # in fact that will not be too hard to do

        # maybe offer max proj and if so find the dimensions of the stuff
        # maybe proj should be done before or after ???
        # I need to think about it


        # and selection of color channels should also be done --> see how to do that
        # then I will need plenty of sample images
        # can I also open online images





        # see where the projection should be put ??? beacuse brwosing and crawling will complicate things








        # loop over all sliders in the appropriate order and just get what is needed --> TODO
        # all is very easy in fact TODO -−> DO it






        # I will need to update the image and I need to see how TODO that

        # TODO --> do delay only if necessary
        # self.delayed_dimension_preview.stop()
        # self.delayed_dimension_preview.start(600)

        # self.delayed_dimension_preview.timeout.connect

        # if self.delayed_dimension_preview.dis

        # TODO only allow this when the dimension changing is over
        # if the dimension exists --> print it
        # print(self.sender(), self.sender().objectName(), self.sender().value())
        # print(self.sender(), self.sender().objectName())
        # print(sender)
        #
        # try:
        #     # need change just the displayed image
        #     if self.paint.raw_image.metadata['dimensions']:
        #         # change the respective dim
        #         # need all the spinner values to be recovered in fact
        #         # and send the stuff
        #         # print('dimension exists', self.objectName(),'--> changing it')
        #
        #         # need gather all the dimensions --> TODO
        #         dimensions = self.paint.raw_image.metadata['dimensions']
        #         position_h =  dimensions.index('h')
        #         image_to_display = self.paint.raw_image
        #         if position_h!=0:
        #             # loop for all the dimensions before
        #             # print('changing stuff')
        #             for pos_dim in range(0,position_h):
        #                 dim = dimensions[pos_dim]
        #                 value_to_set = self.get_dim_value_by_name(dim)
        #                 if value_to_set == None:
        #                     continue
        #                 else:
        #                     image_to_display = image_to_display[value_to_set]
        #                 # if not dimensions[pos_dim]==self.sender().objectName():
        #                 #     image_to_display = image_to_display[0]
        #                 # else:
        #                 #     image_to_display = image_to_display[self.sender().value()]
        #         self.paint.set_display(image_to_display)
        # except:
        #     traceback.print_exc()

        # try:
        #     meta = None
        #     try:
        #         meta = self.paint.raw_image.metadata
        #     except:
        #         pass
        #     # metadata is required to get the luts properly
        #     self.paint.set_display(self.get_image_to_display_including_all_dims(), metadata=meta)
        # except:
        #     traceback.print_exc()

    def reset_crops(self):
        self.crop_left_spinbox.setValue(0)
        self.crop_right_spinbox.setValue(0)
        self.crop_top_spinbox.setValue(0)
        self.crop_bottom_spinbox.setValue(0)

    def reset_angle(self):
        self.rotate_image_spinbox.setValue(0)

    def apply_flip(self):
        """Mirror the edited image as the Flip boxes say (Cancel discards it with the other edits)."""
        bg = self.qt_viewer.background
        if not bg:
            return
        if legacy_flip_state(bg.custom_loading_script) is not None:
            # a flip saved by an older version re-read the file: reload the original pixels
            bg.custom_loading_script = None
            self.qt_viewer.background = bg = clone_object(bg)
            self.script_text_edit.setText('')
            self.update_dimension_sliders()
            self.update_normalization()
            self.update_channel_layout()
        bg.set_flip(self.flip_h_checkbox.isChecked(), self.flip_v_checkbox.isChecked())
        self.qt_viewer.update()

    def _show_flip_state(self, bg):
        state = legacy_flip_state(bg.custom_loading_script) or (getattr(bg, 'flip_h', False), getattr(bg, 'flip_v', False))
        for box, on in zip((self.flip_h_checkbox, self.flip_v_checkbox), state):
            box.blockSignals(True)
            box.setChecked(bool(on))
            box.blockSignals(False)

    def load_background_parameters(self):
        if self.qt_viewer.background:
            # print('crops checks', self.qt_viewer.background.theta, self.qt_viewer.background.crop_left,self.qt_viewer.background.crop_right,self.qt_viewer.background.crop_top, self.qt_viewer.background.crop_bottom)
            self.update_annotations_list(lst=self.qt_viewer.background.annotations, update=True, repopulate_list=True,
                                         repopulate_texts=True)
            self.script_text_edit.setText(
                self.qt_viewer.background.custom_loading_script if self.qt_viewer.background.custom_loading_script else '')
            bg = self.qt_viewer.background
            # setting the widgets below must not save them back into the panel
            from batoolset.drawings.shapes.image2d import parse_text_parts
            self._publication_loaded = False
            parts = parse_text_parts(getattr(bg, 'publication_text_parts', None))
            self.publication_style_checkbox.setChecked(getattr(bg, 'publication_style', True))
            self.publication_font_size_spinbox.setValue(getattr(bg, 'publication_font_size', 12))
            self.publication_line_width_spinbox.setValue(getattr(bg, 'publication_line_width', 0.65))
            from qtpy.QtCore import QSignalBlocker
            with QSignalBlocker(self.publication_size_labels_check):
                self.publication_size_labels_check.setChecked(
                    bool(getattr(bg, 'publication_font_size_from_labels', False)))
            self.publication_font_size_spinbox.setEnabled(not self.publication_size_labels_check.isChecked())
            pub_font = getattr(bg, 'publication_font', None)
            if pub_font == 'figure':
                self.publication_font_radio_labels.setChecked(True)
                self.publication_font_edit.setText('')
            elif pub_font:
                self.publication_font_radio_helvetica.setChecked(True)
                self.publication_font_edit.setText(pub_font)
            else:
                self.publication_font_radio_keep.setChecked(True)
                self.publication_font_edit.setText('')
            for part, spin in self.publication_part_size_spinboxes.items():
                with QSignalBlocker(spin):
                    spin.setValue((parts.get(part) or {}).get('pt') or 0)
                with QSignalBlocker(self.publication_part_font_edits[part]):
                    self.publication_part_font_edits[part].setText((parts.get(part) or {}).get('font') or '')
            self.on_publication_font_radio_changed()

            svg_stroke = getattr(bg, 'publication_svg_stroke_width', 0.65)
            self.publication_svg_stroke_check.setChecked(svg_stroke is not None)
            self.publication_svg_stroke_spinbox.setValue(svg_stroke if svg_stroke is not None else 0.65)
            self.publication_svg_stroke_spinbox.setEnabled(svg_stroke is not None)
            self._publication_loaded = True
            self.comments_text_edit.setText(
                self.qt_viewer.background.user_comments if self.qt_viewer.background.user_comments else '')
            self.input_file_widget.path.setText(
                self.qt_viewer.background.filename if self.qt_viewer.background.filename else '')
            # if self.qt_viewer.background.px_to_unit_conversion_factor:
            #     self.scale_conversion_spinner.setValue(self.qt_viewer.background.px_to_unit_conversion_factor) # update the scale (TODO at some point make sure the values are there)
            if self.qt_viewer.background.theta is not None:
                self.rotate_image_spinbox.setValue(self.qt_viewer.background.theta)
            self._show_flip_state(self.qt_viewer.background)
            if self.qt_viewer.background.crop_left is not None:
                self.crop_left_spinbox.setValue(self.qt_viewer.background.crop_left)
            if self.qt_viewer.background.crop_right is not None:
                self.crop_right_spinbox.setValue(self.qt_viewer.background.crop_right)
            if self.qt_viewer.background.crop_top is not None:
                self.crop_top_spinbox.setValue(self.qt_viewer.background.crop_top)
            if self.qt_viewer.background.crop_bottom is not None:
                self.crop_bottom_spinbox.setValue(self.qt_viewer.background.crop_bottom)


            # print('self.qt_viewer.background.px_to_unit_conversion_factor',self.qt_viewer.background.px_to_unit_conversion_factor)
            self.update_conversion_factor()

        # Ideally I should disconnect all the buttons above before doing that but maybe ok for now as it is not a big deal to compute
        self.compute_rotation_n_crop_polygon() # force update the rect

    def finalize_text_change_method_overrider(self):


        # print('finalize_text_change_method_overrider called')
        txt = self.input_file_widget.text()
        if txt:
            if os.path.exists(txt):
                self.input_file_widget.set_icon_ok(True)
            else:
                if not txt.strip().startswith("['") and not txt.strip().endswith("']"):
                    self.input_file_widget.set_icon_ok(False)
                else:
                    # can I label the wong files in red and the good ones in green in the text label ???
                    txt=reload_string_list(txt)
                    txt_output=''
                    failure = False
                    if isinstance(txt, str):
                        failure=True
                    if isinstance(txt, list) and not failure:
                        for file in txt:
                            if not os.path.exists(file):
                                txt_output+=f"<font color=#FF0000>'{file}'</font>,"
                                failure=True
                            else:
                                txt_output+=f"<font color=#00FF00>'{file}'</font>,"
                    if failure:
                        self.input_file_widget.set_icon_ok(False)
                    else:
                        self.input_file_widget.set_icon_ok(True)
                    if txt_output:
                        txt_output=txt_output[:-1]
                        # we temporarily disconnect text change
                        self.input_file_widget.path.blockSignals(True)
                        # we set text
                        self.input_file_widget.path.setHtml('['+txt_output+']')
                        # we reconnect text change
                        self.input_file_widget.path.blockSignals(False)

            # print('finalize_text_change_method_overrider changing bg')

            # print('checking if exists', self.qt_viewer.background)

            if self.qt_viewer.background:
                # print('finalize_text_change_method_overrider changing bg')

                if self.qt_viewer.background.filename == str(txt): # if new name is same as old name --> do not waste time and skip everything
                    # file was not changed --> so no need to reload it a priori -−> break
                    # print('skipping update')
                    return
                self.qt_viewer.background.filename = str(txt)
                self.qt_viewer.background = clone_object(self.qt_viewer.background) # the file was changed so we need rebuild it
                self.qt_viewer.background.get_px_to_unit_conversion_factor_from_metadata()  # try reload px size from file/script
                self.update_conversion_factor()
                self.update_dimension_sliders() # since the file was changed we ened to update the dimension sliders!!!
                self.update_normalization()
                self.update_channel_layout()
                self.update_annotations_list(lst=self.qt_viewer.background.annotations, update=True,
                                             repopulate_list=True,
                                             repopulate_texts=True)  # of course this is just such a big change that I need reload everything
                self.qt_viewer.update_size()
                self.qt_viewer.update()

    def show_warning(self, message):
        msg_box = QMessageBox(self)
        msg_box.setIcon(QMessageBox.Warning)
        msg_box.setWindowTitle("Warning")
        msg_box.setText(message)
        msg_box.exec_()

    def remove_all_rois(self):
        """'Remove all ROIs': every rectangle, square, ellipse, circle and polygon of the
        image (and the connectors joining them) in one click, Ctrl+Z to undo. The ROI an
        inset shows stays; lines, arrows, texts, scale bars and insets stay.
        (MCP: remove_rois; user, 2026-11-13: a chat removed 26 ellipses one by one.)"""
        from pyfigures.connectors import link_id
        shapes = list(self.qt_viewer.shapes)
        area = ('Rectangle2D', 'Rect2D', 'Square2D', 'Ellipse2D', 'Circle2D', 'Polygon2D', 'PolyLine2D', 'Freehand2D')
        followed = {getattr(s, 'follows_roi', None) for s in shapes if isinstance(s, Image2D)} - {None, ''}
        gone = [s for s in shapes if type(s).__name__ in area
                and not (getattr(s, 'link_id', None) and s.link_id in followed)]
        if not gone:
            self.show_warning('This image has no rectangle, ellipse or polygon ROI to remove '
                              '(the ROI an inset shows is kept).')
            return 0
        ids = {getattr(s, 'link_id', None) for s in gone} - {None, ''}
        for s in shapes:
            if isinstance(s, Line2D) and ids and any(str(getattr(s, k, '') or '').split(':')[0] in ids
                                                     for k in ('connect_start', 'connect_end')):
                gone.append(s)
        self.qt_viewer.push_undo()
        kept = [s for s in shapes if all(s is not g for g in gone)]
        self.qt_viewer.selected_shape = []
        self.update_annotations_list(lst=kept, update=True, repopulate_list=True, repopulate_texts=True)
        self.qt_viewer.update_size()
        self.qt_viewer.update()
        return len(gone)

    def connect_two_shapes(self):
        """'Connect two shapes': a sticky connector between the two selected shapes
        (pyfigures.connectors): it follows them when they move."""
        from pyfigures.connectors import make_connector, snap
        bg = self.qt_viewer.background
        selected = [s for s in (self.qt_viewer.selected_shape or []) if not isinstance(s, Line2D)]
        if bg is None or len(selected) != 2:
            self.show_warning('Select exactly two shapes (ROIs, texts or an inset; Ctrl+click the second one), '
                              'then click Connect two shapes.')
            return False
        self.qt_viewer.push_undo()
        site = self.connectSite.currentData() if hasattr(self, 'connectSite') else 'auto'
        line = make_connector(selected[0], selected[1], site or 'auto', site or 'auto')
        shapes = list(self.qt_viewer.shapes)
        shapes.append(line)
        snap(bg, shapes)
        self.update_annotations_list(lst=shapes, update=True, repopulate_list=True, repopulate_texts=True)
        self.qt_viewer.update_size()
        self.qt_viewer.update()
        return True

    def connect_roi_to_inset(self, connectors=2):
        """'Connect ROI <-> inset': leader lines from the rectangle ROI to the
        inset, ending on the corners where the inset is drawn in the figure.
        The selected ROI / inset, else the only one on the image."""
        from pyfigures.zoom_geometry import inset_rect, leader_lines, leader_lines_to_corners
        bg = self.qt_viewer.background
        if bg is None:
            return False
        shapes = list(self.qt_viewer.shapes)
        selected = list(self.qt_viewer.selected_shape or [])
        rois = [a for a in shapes if type(a) is Rectangle2D]
        insets = [a for a in shapes if isinstance(a, Image2D)]
        roi = next((a for a in selected if a in rois), rois[0] if len(rois) == 1 else None)
        inset = next((a for a in selected if a in insets), insets[0] if len(insets) == 1 else None)
        if roi is None or inset is None:
            self.show_warning('Needs one rectangle ROI and one inset on this image: select the ROI '
                              '(and the inset) when there are several. Rect ROI --> Inset makes an inset from an ROI.')
            return False
        raw_w, raw_h = bg.get_raw_size()
        in_w, in_h = inset.get_raw_size()
        parent_crops = (self.crop_left_spinbox.value(), self.crop_right_spinbox.value(),
                        self.crop_top_spinbox.value(), self.crop_bottom_spinbox.value())
        inset_crops = tuple(getattr(inset, c, 0) or 0 for c in ('crop_left', 'crop_right', 'crop_top', 'crop_bottom'))
        r = roi.getRect()
        box = (r.x(), r.y(), r.width(), r.height())
        measured = self.figure_inset_corners(inset)
        if measured:
            # cropped / rotated panel: where the figure really draws it
            pts = [(q.x(), q.y()) for q in measured]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            where = (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
            lines = leader_lines_to_corners(box, pts, connectors)
        else:
            where = inset_rect((raw_w, raw_h), parent_crops, (in_w, in_h), inset_crops,
                               inset.fraction_of_parent_image_width_if_image_is_inset, inset.placement)
            lines = leader_lines(box, where, connectors)
        self.qt_viewer.push_undo()

        def on_rect(p, rect, tol=2.0):
            x, y, w, h = rect
            inside = x - tol <= p.x() <= x + w + tol and y - tol <= p.y() <= y + h + tol
            return inside and min(abs(p.x() - x), abs(p.x() - x - w), abs(p.y() - y), abs(p.y() - y - h)) <= tol
        # leaders already joining them are replaced, not doubled
        keep = [a for a in self.qt_viewer.shapes if not (isinstance(a, Line2D) and (
            (on_rect(a.p1(), box) and on_rect(a.p2(), where)) or (on_rect(a.p2(), box) and on_rect(a.p1(), where))))]
        pos = keep.index(inset)
        from pyfigures.connectors import attach
        for k, ((x1, y1), (x2, y2)) in enumerate(lines):
            line = Line2D(x1, y1, x2, y2, color=roi.color, stroke=roi.stroke or 0.65)
            attach(line, roi, inset, box, where, bg)     # they follow the ROI and the inset (2026-11-12)
            keep.insert(pos + k, line)
        self.update_annotations_list(lst=keep, update=True, repopulate_list=True, repopulate_texts=True)
        self.qt_viewer.update_size()
        self.qt_viewer.update()
        return True

    def ROI_to_crop_or_inset(self):

        if not self.qt_viewer.selected_shape:
            # print('Draw a rectangular ROI and select it before pressing this button')
            self.show_warning("Draw a rectangular ROI and select it before pressing this button")
            return


        from batoolset.drawings.shapes.scalebar import ScaleBar
        from batoolset.drawings.shapes.image2d import Image2D as _Inset
        from batoolset.drawings.shapes.txt2d import TAText2D as _Text
        # a scale bar, a text or an inset is a Rectangle2D too, not an ROI
        shape = self.qt_viewer.selected_shape[0]
        if not isinstance(shape, Rectangle2D) or isinstance(shape, (ScaleBar, _Inset, _Text)):
            self.show_warning("Draw a rectangular ROI and select it before pressing this button")
            # print('Draw a rectangular ROI and select it before pressing this button')
            return


        to_crop=False
        if self.sender()==self.toCrop:
            to_crop =True

        theta = self.qt_viewer.selected_shape[0].theta
        rect = self.qt_viewer.selected_shape[0].getRect()
        color = self.qt_viewer.selected_shape[0].color

        angle, crop_left, crop_right, crop_top, crop_bottom = get_original_shape_from_rect_and_angle(self.qt_viewer.background.getRect(raw=True),rect, theta)

        clone = clone_object(self.qt_viewer.background)
        if not to_crop:
            clone.border_size=3
            clone.border_color =color

        clone.crop(crop_left, crop_right, crop_top, crop_bottom)

        clone.theta = angle
        clone.annotations = []  # maybe just keep the scale bar but maybe not ???
        clone = clone_object(clone)
        if not to_crop:
            # the inset re-crops to its ROI when the ROI is moved (an ROI moved by hand left
            # its inset showing the old region, 2026-11-12)
            from pyfigures.connectors import follow_roi
            follow_roi(clone, self.qt_viewer.selected_shape[0])

        if to_crop:
            # send a message
            # print('crop succesfully added')
            self.qt_viewer.crops.append(clone)
        else:
            self.qt_viewer.background.annotations.append(clone)
            self.update_annotations_list(lst=self.qt_viewer.background.annotations, update=True,
                                         repopulate_list=True,
                                         repopulate_texts=True)
            self.qt_viewer.update_size()
            self.qt_viewer.update()

            # try:
            #     image = QImage(100, 100, QImage.Format_RGB32)
            #     painter = QPainter(image)
            #     self.qt_viewer.background.draw(painter)
            #     painter.end()
            #     del painter
            # except Exception as e:
            #     traceback.print_exc()
            #     print('drawing error can be ignored:', str(e))
            # pass

            # self.qt_viewer.update_size()
            # self.qt_viewer.update()

    def execute_script(self):
        self.qt_viewer.selected_shape = None
        if self.qt_viewer.background:
            warning_dialog = QMessageBox(parent=self)
            warning_dialog.setWindowTitle("Warning")
            warning_dialog.setProperty('pyfigures_private', True)   # only the person answers, never the chat's model
            warning_dialog.setText("Caution: Executing arbitrary code can pose significant risks, including system damage or data loss. Please ensure you trust the source and understand the implications before proceeding. \n\nAre you certain you want to continue?")
            warning_dialog.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            warning_dialog.setDefaultButton(QMessageBox.No)
            warning_dialog.setIcon(QMessageBox.Warning)

            if warning_dialog.exec_() == QMessageBox.Yes:
                self.qt_viewer.background.custom_loading_script = self.script_text_edit.toPlainText()
                self.qt_viewer.background = clone_object(self.qt_viewer.background)# here too --> I may have changed the file so I need to rebuild it # see how I can recover the script errors ???
                self.qt_viewer.background.get_px_to_unit_conversion_factor_from_metadata() # try reload px size from file/script
                self.update_dimension_sliders()  # since the file was changed we ened to update the dimension sliders!!!
                self.update_normalization()
                self.update_channel_layout()
                if self.qt_viewer.background.script_log:
                    self.script_log.setText(self.qt_viewer.background.script_log)
                self.load_background_parameters()
                self.update_annotations_list(lst=self.qt_viewer.background.annotations, update=True, repopulate_list=True,
                                             repopulate_texts=True) # of course this is just such a big change that I need reload everything
                self.qt_viewer.update_size()
                self.qt_viewer.update()

                # if True:
                #     # MEGA TODO --> UNDERSTAND WHY THE INSET IS NOT RESIZED PROPERLY ???
                #     try:
                #         image = QImage(100, 100, QImage.Format_RGB32)
                #         painter = QPainter(image)
                #         self.qt_viewer.background.draw(painter)
                #         painter.end()
                #         del painter
                #     except Exception as e:
                #         traceback.print_exc()
                #         print('drawing error can be ignored:', str(e))
                #     pass
                # self.qt_viewer.update_size() # for some reason the inset image is not updated and needs be clicked again to be placed there --> why is this bug there
                # self.qt_viewer.update()

    def _on_svg_stroke_check_toggled(self, checked):
        self.publication_svg_stroke_spinbox.setEnabled(checked)
        self.on_publication_style_changed()

    def on_publication_font_radio_changed(self, *_):
        use_custom = self.publication_font_radio_helvetica.isChecked()
        self.publication_font_edit.setEnabled(use_custom)
        if use_custom and not self.publication_font_edit.text().strip():
            from batoolset.matplolibs.tools import best_helvetica_clone
            self.publication_font_edit.setText(best_helvetica_clone())
        self.on_publication_style_changed()

    def on_publication_style_changed(self):
        # until the panel's own values are shown, the widgets hold defaults, not the user's choice
        if self.qt_viewer.background and getattr(self, '_publication_loaded', False):
            bg = self.qt_viewer.background
            bg.publication_style = self.publication_style_checkbox.isChecked()
            bg.publication_font_size = self.publication_font_size_spinbox.value()
            bg.publication_font_size_from_labels = self.publication_size_labels_check.isChecked()
            self.publication_font_size_spinbox.setEnabled(not bg.publication_font_size_from_labels)
            bg.publication_line_width = self.publication_line_width_spinbox.value()
            if self.publication_font_radio_labels.isChecked():
                bg.publication_font = 'figure'
            elif self.publication_font_radio_helvetica.isChecked():
                font_text = self.publication_font_edit.text().strip()
                bg.publication_font = font_text if font_text else None
            else:
                bg.publication_font = None
            bg.publication_svg_stroke_width = (self.publication_svg_stroke_spinbox.value()
                                               if self.publication_svg_stroke_check.isChecked() else None)
            parts = {}
            for part, spin in getattr(self, 'publication_part_size_spinboxes', {}).items():
                style = {}
                if spin.value() > 0:
                    style['pt'] = spin.value()
                font = self.publication_part_font_edits[part].text().strip()
                if font:
                    style['font'] = font
                if style:
                    parts[part] = style
            import json
            bg.publication_text_parts = json.dumps(parts) if parts else None

    def match_image_background(self):
        """'From image': the panel's background colour = the median colour of the
        image's edge pixels, as shown (2026-11-13, "fit the bg to the bg of each image")."""
        from pyfigures.panel_source_preview import border_colour
        bg = self.qt_viewer.background
        if bg is None:
            return None
        try:
            colour = border_colour(bg)
        except ValueError as e:
            self.show_warning(str(e))
            return None
        bg.fill_color = colour
        self.set_button_color(self.fillColor, colour)
        self.set_scroll_area_bg_color()
        self.qt_viewer.update()
        self.qt_viewer.shapeChanged.emit()
        return colour

    def reset_fill_color(self):
        self.qt_viewer.set_fill_color(None, self.ignore_changes)
        self.set_button_color(self.fillColor, None)
        self.set_scroll_area_bg_color() # also reset the bg color if reset


    def rotation_changed(self):
        self.qt_viewer.set_rotation(self.rotation_spinner.value(), self.ignore_changes)

    def opacity_changed(self):
        self.qt_viewer.set_opacity(self.opacity_spinner.value(), self.ignore_changes)

    def arrowhead_width_height_changed(self):
        self.qt_viewer.set_arrowhead_size(self.arrow_width_scaler.value(), self.arrow_height_scaler.value(), self.ignore_changes)

    def line_style_changed(self):
        if isinstance(self.sender(), QComboBox):
            sel = self.sender().currentText()
            idx = self.sender().currentIndex()
            self.lineEdit.setEnabled('ustom' in sel.lower())
        else:
            sel = 'custom'
        if not 'ustom' in sel.lower():
            self.qt_viewer.set_line_style(VectorialDrawPane2.line_styles[idx], self.ignore_changes)
        else:
            try:
                txt = self.lineEdit.text()
                if ',' in txt or ";" in txt:
                    txt = txt.replace(";", ",")
                    my_list = txt.split(",")
                else:
                    my_list = txt.split()
                my_list = [int(e) for e in my_list]

                self.qt_viewer.set_line_style(my_list)
            except Exception:
                logger.warning('invalid custom dash pattern, try something like: "1, 4, 5, 4" without quotess')

    def set_button_color(self, btn, color):
        if color is not None:
            if isinstance(color, int):
                color = QColor.fromRgb(color)
            btn.setStyleSheet("background-color: " + color.name())
            btn.setText(color.name())
        else:
            btn.setStyleSheet('background-color: none;')  # reset style sheet
            btn.setText(str(color))


    def show_draw_widget(self):
        self.dockedWidgetShapes.show()

    def fitToWindow(self):
        self.qt_viewer.scale_to_window(self.scrollArea.size(), mode=0 if self.CURRENT_MODE else 1)

        if self.CURRENT_MODE:
            self.CURRENT_MODE = False
        else:
            self.CURRENT_MODE = True

    def add_new_text(self):
        if __DEBUG__:
            print('add new text to the image --> action required and also need update the stuff and I also need to update this one')
        self.qt_viewer.background.annotations.append(TAText2D('Your text here', placement=Position('top-left')))
        self.update_annotations_list(lst=self.qt_viewer.background.annotations, update=True, repopulate_list=True, repopulate_texts=True)

    def empty_texts_layout(self):
        while self.texts_layout.count():
            item = self.texts_layout.takeAt(0)
            # Delete the widget associated with the item
            if item.widget() is not None:
                item.widget().deleteLater()
            # Delete the item
            del item

    def refresh_texts(self):
        if self.qt_viewer.background and self.text_edit_watcher:
            for txtedit in self.text_edit_watcher.get_associated_texts():
                txtedit.refresh()

    def populate_texts_from_annotations(self):
        try:
            del self.text_edit_watcher
        except Exception:
            logger.debug('ignored', exc_info=True)

        content_widget2 = QWidget()
        texts_layout = QVBoxLayout(content_widget2)
        self.scroll_area2.setWidget(content_widget2)

        if self.qt_viewer.background:
            all_text_editors = []
            for obj in self.qt_viewer.background.annotations:
                if isinstance(obj, TAText2D):
                    txt = TextEditor(obj)
                    texts_layout.addWidget(txt)
                    all_text_editors.append(txt)
            self.add_text_button = QPushButton('Add Text')
            self.add_text_button.setFocusPolicy(Qt.NoFocus)
            self.add_text_button.clicked.connect(self.add_new_text)
            texts_layout.addWidget(self.add_text_button)
            self.text_edit_watcher = TextEditWatcher(all_text_editors, self.on_text_changed)
        else:
            self.text_edit_watcher = None

    def scaleImage(self, factor):
        self.scale += factor
        self.qt_viewer.resize(self.scale * self.qt_viewer.size())
        self.qt_viewer.scale = self.scale

        self.adjustScrollBar(self.scrollArea.horizontalScrollBar(), factor)
        self.adjustScrollBar(self.scrollArea.verticalScrollBar(), factor)

        self.zoomInAct.setEnabled(self.scale < self.max_scaling_factor)
        self.zoomOutAct.setEnabled(self.scale > self.min_scaling_factor)

    def adjustScrollBar(self, scrollBar, factor):
        scrollBar.setValue(int(factor * scrollBar.value()
                               + ((factor - 1) * scrollBar.pageStep() / 2)))

    # allow DND
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:
            event.ignore()

    @staticmethod
    def _crop_border_lines(rect, angle, crop_left, crop_right, crop_top, crop_bottom):
        """Return {side: (QPointF, QPointF)} for the 4 crop borders in image-space coords,
        or None when neither rotation nor crop is active."""
        if not angle and not crop_left and not crop_right and not crop_top and not crop_bottom:
            # (user report 2026-11-05: a rotation alone drew no frame, only the
            # handles turned while the outline stayed on the upright image)
            return None
        r = QRectF(0, 0, rect.width(), rect.height())
        center = r.center()
        fwd = QTransform()
        if angle:
            fwd.translate(center.x(), center.y())
            fwd.rotate(angle)
            fwd.translate(-center.x(), -center.y())
        rb = fwd.mapToPolygon(r.toRect()).boundingRect()
        rb.setLeft(int(rb.left() + crop_left))
        rb.setRight(int(rb.right() - crop_right))
        rb.setTop(int(rb.top() + crop_top))
        rb.setBottom(int(rb.bottom() - crop_bottom))
        bwd = QTransform()
        if angle:
            bwd.translate(center.x(), center.y())
            bwd.rotate(-angle)
            bwd.translate(-center.x(), -center.y())
        tl = bwd.map(QPointF(rb.left(),  rb.top()))
        tr = bwd.map(QPointF(rb.right(), rb.top()))
        bl = bwd.map(QPointF(rb.left(),  rb.bottom()))
        br = bwd.map(QPointF(rb.right(), rb.bottom()))
        return {'left': (tl, bl), 'right': (tr, br), 'top': (tl, tr), 'bottom': (bl, br)}

    def compute_rotation_n_crop_polygon(self):
        if self.qt_viewer.background:
            rect = self.qt_viewer.background.getRect(raw=True)
            angle = self.rotate_image_spinbox.value()
            crop_left = self.crop_left_spinbox.value()
            crop_right = self.crop_right_spinbox.value()
            crop_top = self.crop_top_spinbox.value()
            crop_bottom = self.crop_bottom_spinbox.value()
            AR, self.qt_viewer.rotate_n_crop_polygon = get_shape_after_rotation_and_crop(
                rect, angle, crop_left, crop_right, crop_top, crop_bottom, return_AR=True)
            self.qt_viewer.rotate_n_crop_lines = self._crop_border_lines(
                rect, angle, crop_left, crop_right, crop_top, crop_bottom)
            self.qt_viewer.inset_geometry = self.figure_inset_corners
            self.qt_viewer.view_origin = self.qt_viewer.frame_extent()[0]
            self.qt_viewer.update_size()
            self.AR_display.setText(f'current AR (w/h): {AR}')
            self.qt_viewer.update()

    def down(self):
        if __DEBUG__:
            print(' def down(self):')
        self.qt_viewer.remove_selection()
        self.update_annotations_list(lst=self.qt_viewer.shapes,update=True, repopulate_list=True, repopulate_texts=True)

    def populate_list_from_annotations(self):
        if __DEBUG__:
            print('in populate_list_from_annotations')

        self.list.clearList()
        if self.qt_viewer.background:
            for obj in self.qt_viewer.background.annotations:
                self.list.add_object_to_list_no_check(
                    obj)  # ideally that would be great to add a picture of the element but maybe of for now

    def deletePressedInTheList(self):
        if __DEBUG__:
            print('delete pressed in list detected --> action required')
        self.update_annotations_list(update=True, repopulate_texts=True)

    def listSelectionChanged(self):
        if __DEBUG__:
            print('listSelectionChanged(self):')
        self.qt_viewer.selected_shape = self.list.get_selection(mode='multi')
        self.qt_viewer.update()

    def listOrderChanged(self):
        if __DEBUG__:
            print('list order changed')
        self.update_annotations_list(update=True)

    def update_annotations_list(self, lst=None,update=False, repopulate_list=False, repopulate_texts=False, refresh_texts=True):
        if __DEBUG__:
            print('in update_annotations_list')

        if lst is not None:
            reordered_list = lst
        else:
            reordered_list = self.list.get_full_list()
        # for some reason I need to do that or it does not work !!! -−> is there a better way to keep the lists in sync ?
        if self.qt_viewer.background:
            self.qt_viewer.background.annotations = reordered_list
        self.qt_viewer.shapes = reordered_list
        if update:
            self.qt_viewer.update()
        if repopulate_list:
            self.populate_list_from_annotations()
        if repopulate_texts:
            self.populate_texts_from_annotations()
        if refresh_texts:
            self.refresh_texts()

    def set_scroll_area_bg_color(self):
        """
        Sets the background color of the QScrollArea to the given color.

        Args:
            color (QColor or int): The color to set the background to. This can be a QColor object or an integer representing a color value in the format 0xAARRGGBB.
        """
        if self.qt_viewer.background:
            color = self.qt_viewer.background.fill_color
            if color is None:
                # if color is None, reset the background color to the default value
                # self.scrollArea.setPalette(QPalette())
                self.scrollArea.setStyleSheet("background-color: none;")
                return
            elif isinstance(color, QColor):
                # if color is a QColor object, use it directly
                color_str = color.name()
            elif isinstance(color, int):
                # if color is an integer, convert it to a hex string
                color_str = f"#{color:06x}"
            else:
                raise ValueError("color must be a QColor object or an integer")

            self.scrollArea.setStyleSheet(f"background-color: {color_str};")

    def selectionUpdated(self):
        if __DEBUG__:
            print('selectionUpdated')

        if self.qt_viewer.selected_shape:
            self.ignore_changes = True
            self.set_button_color(self.fillColor, self.qt_viewer.selected_shape[0].fill_color)
            self.qt_viewer.fill_color = self.qt_viewer.selected_shape[0].fill_color

            color = self.qt_viewer.selected_shape[0].color
            if color is None:
                color=0xFFFFFF
            self.set_button_color(self.contourColor, color)

            self.qt_viewer.contour_color = self.qt_viewer.selected_shape[0].color

            # MEGA TODO prevent loop --> setting the value will reapply it to the shape which is useless but probably not such a big deal (but I could disconnect the spinners and reconnect them after...)
            self.opacity_spinner.setValue(self.qt_viewer.selected_shape[0].opacity)
            self.rotation_spinner.setValue(self.qt_viewer.selected_shape[0].theta if self.qt_viewer.selected_shape[0].theta else 0)

            self.line_stroke_size.setValue(self.qt_viewer.selected_shape[0].stroke)
            # below we reload the shape pattern --> not that hard in fact !!!
            dash_dot_pattern = self.qt_viewer.selected_shape[0].line_style
            pen_style_map = {
                Qt.SolidLine: "SolidLine",
                Qt.DashLine: "DashLine",
                Qt.DashDotLine: "DashDotLine",
                Qt.DotLine: "DotLine",
                Qt.DashDotDotLine: "DashDotDotLine",
                'custom': "CustomDashLine"
            }

            # Get the current value of line_style
            current_pattern = dash_dot_pattern

            # If dash_dot_pattern is None, assume a solid line (default value)
            if current_pattern is None:
                current_pattern = Qt.SolidLine

            # Look up the string representation of the current pattern in the dictionary
            try:
                pattern_string = pen_style_map.get(current_pattern, "CustomDashLine")
            except Exception:
                pattern_string = "CustomDashLine"
                self.lineEdit.setText(', '.join(str(x) for x in current_pattern))

            # Get the index of the item in the combo box that corresponds to the current pattern
            index = self.line_dotted_pattern_combo.findText(pattern_string)

            # Set the current index of the combo box to the index of the item that corresponds to the current pattern
            self.line_dotted_pattern_combo.setCurrentIndex(index)

            # if the shape is a line then add to it
            if isinstance(self.qt_viewer.selected_shape[0], Line2D):
                if self.qt_viewer.selected_shape[0].arrow:
                    # arrows from Annotations → Add arrow… store float head
                    # sizes: setValue(float) raised in this slot and left the
                    # editor half updated (it looked frozen)
                    shape = self.qt_viewer.selected_shape[0]
                    self.arrow_width_scaler.setValue(int(round(float(shape.arrowhead_width_scaler or 0))))
                    self.arrow_height_scaler.setValue(int(round(float(shape.arrowhead_height_scaler or 0))))

        self.ignore_changes = False

    def shape_changed(self):
        if __DEBUG__:
            print('shape changed called --> action required')
        self.refresh_texts()

    def shape_added(self):
        if __DEBUG__:
            print('a shape was added in the viewer pane --> action needs be taken')
            print(len(self.qt_viewer.shapes), len(self.qt_viewer.background.annotations))
        self.update_annotations_list(lst=self.qt_viewer.shapes, update=True, repopulate_list=True, repopulate_texts=True)

    def on_text_changed(self, text_edit):
        if __DEBUG__:
            print(f"Text has changed upper capture in {text_edit}")
        self.qt_viewer.update()

    def on_line_stroke_size_value_changed(self):
        self.qt_viewer.set_stroke(self.line_stroke_size.value(), self.ignore_changes)

if __name__ == '__main__':
    app = QApplication(sys.argv)
    bg = None
    print('#'*20)
    # svg_file2 = Image2D('/E/Sample_images/EZF_SF_scientifig_EZFig/sample_images_svg/epithelium.svg', fill_color=0xFF00FF) # not good it appears sheared
    # svg_file2.set_rotation(45)
    # svg_file2 = Image2D('/E/Sample_images/sample_images_denoise_manue/29-1_lif/ON 290119.lif - Series001.tif') # not good it appears sheared
    # svg_file2 = Image2D('/E/Sample_images/sample_images_denoise_manue/29-1_lif/ON 290119.lif - Series003.tif') # not good it appears sheared
    # svg_file2 = Image2D('/E/Sample_images/sample_images_FIJI/confocal-series.tif') # really a cool one!!!
    # svg_file2 = Image2D('/E/Sample_images/epithelia_examples/image_soichi_folding_wing/model_tests/first.tif') # really a cool one!!!
    # svg_file2 = Image2D('/E/Sample_images/sample_images_FIJI/organ-of-corti.tif') # really a cool one!!!
    # svg_file2 = Image2D('/E/Sample_images/sample_images_FIJI/mitosis.tif') # really a cool one!!!
    # svg_file2 = Image2D('/E/Sample_images/sample_images_FIJI/confocal-series.tif') # really a cool one!!!
    # svg_file2 = Image2D('/E/Sample_images/sample_images_FIJI/first-instar-brain.tif') # really a cool one!!!
    # svg_file2 = Image2D('/E/Sample_images/sample_images_FIJI/MAX_organ-of-corti.tif') # really a cool one!!!
    svg_file2 = Image2D('/E/Sample_images/sample_images_FIJI/graffiti.tif') # really a cool one!!! -−> the normalization is in rollback mode !! I need to be able to set the LUT of that --> even thuugh there is only one channel
    # svg_file2 = Image2D('/E/Sample_images/epithelia_examples/xenope/macroconfocal/MAX_crb3-1-82ng.tif') # really a cool one!!! # is there a LUT saved in there because if this is the case I do not read it...
    # svg_file2 = Image2D('/E/Sample_images/sample_images_FIJI/mri-stack.tif') # really a cool one!!!
    # svg_file2 = Image2D('/E/Sample_images/sample_images_PA/mini_vide/focused_Series012.png') # --> pb --> that shifts the channels
    # svg_file2 = None

    try:
        print('starting', svg_file2.img.shape) # target −> 'dhwc'
    except Exception:
        logger.debug('ignored', exc_info=True) # svg image no big deal

    # try with a user generated numpy array

    bg = svg_file2
    vdp = VectorialDrawPane2(background=bg)
    main = MainWindow(qt_viewer=vdp)

    # Create and show the custom dialog, passing the MainWindow widget as parent
    custom_dialog = CustomDialog(title="Annotate the image", message="Done with your edits? Press 'Ok' to apply the changes or 'Cancel' to ignore all changes.", main_widget=main, options=['Ok', 'Cancel'])
    if custom_dialog.exec_() == QDialog.Accepted:
        # print('need to recover the image and do things with it')
        # TODO I need also restore the initial scale of the image --> so I need get it before hand
        print(custom_dialog.main_widget.qt_viewer.background) # TODO --> maybe add a method to simplify that ???? because that is a bit heavy
    else:
        print('need to reset the changes --> see how to implement that can I simply clone all the shapes and edit the clone or do I need smthg smarter ??? no clue not so easy ')  # need a bit of thinking
    print('#'*20)