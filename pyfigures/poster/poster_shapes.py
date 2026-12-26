"""Shape primitives for the poster/collage canvas.

These are intentionally independent from batoolset.drawings.shapes.image2d.Image2D:
Image2D's rotation support crops the image back to its pre-rotation rectangle,
which is exactly the behaviour posters must NOT have (the box must grow to
contain the whole rotated image, nothing clipped). Rather than bending Image2D's
crop-coupled paint/rotation code to do the opposite of what it was built for, the
poster module defines its own small, easy-to-verify image shape with no shared
state or classes with the scientific figure editor.
"""
from batoolset.settings.global_settings import set_UI
set_UI()

import math
import os

from qtpy.QtCore import QRectF, QPointF, Qt
from qtpy.QtGui import (QPixmap, QImageReader, QTransform, QPolygonF, QPainter, QColor, QPen, QTextDocument,
                        QFontMetricsF, QFont, QTextCharFormat, QTextCursor, QTextFormat, QTextOption)

_QT_OR_NOT_IMAGES = {'.png', '.jpg', '.jpeg', '.bmp', '.gif', '.webp', '.svg', '.ico',
                     '.csv', '.tsv', '.txt', '.json', '.yaml', '.yml', '.xml', '.html', '.md',
                     '.py', '.pyf', '.pyfposter', '.pyfalbum', '.pdf', '.tex', ''}


# Qt 6 refuses images above 256 MB once decoded (a 9000 x 8000 px mosaic)
MAX_IMAGE_MB = 4096


def _read_with_qt(path, upright):
    reader = QImageReader(str(path or ''))
    reader.setAutoTransform(bool(upright))
    if not hasattr(QImageReader, 'setAllocationLimit'):      # Qt 5 has no limit
        return QPixmap.fromImage(reader.read())
    before = QImageReader.allocationLimit()
    QImageReader.setAllocationLimit(MAX_IMAGE_MB)
    try:
        return QPixmap.fromImage(reader.read())
    finally:
        QImageReader.setAllocationLimit(before)


def load_pixmap(path, upright=True):
    """The image at *path* as a QPixmap. Files Qt cannot read itself
    (16-bit / 32-bit / float TIFFs, microscopy formats, stacks) are read
    with the figure editor's reader and shown 8-bit over their finite data
    range (first plane of a stack). A null QPixmap if neither can read it.
    *upright*: turned as the camera noted (EXIF); False only for documents
    saved before this was read, whose boxes were made for the raw image."""
    pm = _read_with_qt(path, upright)
    if not pm.isNull() or not path or not os.path.isfile(path):
        return pm
    ext = os.path.splitext(str(path))[1].lower()
    if ext in _QT_OR_NOT_IMAGES:
        return pm          # Qt's own formats, or not an image: no slower reader
    try:
        import numpy as np
        from batoolset.img import Img
        arr = np.asarray(Img(path))
    except Exception:
        return pm
    arr = np.squeeze(arr)
    while arr.ndim > 3 or (arr.ndim == 3 and arr.shape[-1] not in (3, 4)):
        arr = arr[0]
    if arr.ndim != 2 and arr.ndim != 3:
        return pm
    if arr.dtype != np.uint8:
        a = arr.astype(np.float64)
        finite = np.isfinite(a)
        if not finite.any():
            return pm
        lo = a[finite].min()
        hi = a[finite].max()
        a = np.where(finite, a, lo)
        a = (a - lo) * (255.0 / (hi - lo)) if hi > lo else np.zeros_like(a)
        arr = np.clip(a, 0, 255).astype(np.uint8)
    arr = np.ascontiguousarray(arr)
    from qtpy.QtGui import QImage
    h, w = arr.shape[:2]
    if arr.ndim == 2:
        img = QImage(arr.data, w, h, w, QImage.Format.Format_Grayscale8)
    elif arr.shape[2] == 3:
        img = QImage(arr.data, w, h, 3 * w, QImage.Format.Format_RGB888)
    else:
        img = QImage(arr.data, w, h, 4 * w, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(img.copy())


TEMPLATE_SENTINEL = '@template@'
# Same sentinel string/idea as the main editor's Image2D template slots
# (pyfigures/gui/pfgui.py templatify_figure / mcp_server.py fill_template):
# a placeholder shape with no real file, shown as an empty box, that can be
# sketched out as a layout first and filled with real photos one at a time
# later — here via PosterCanvas.sketch_layout()/fill_template_at() or by
# dragging an image onto it.

FRAME_STYLES = ('none', 'simple', 'polaroid')
# (left, top, right, bottom) mm padding around the image content, per frame style.
# Polaroid's fat bottom strip is where the caption goes, matching the real thing.
_FRAME_PADDING_MM = {
    'none': (0.0, 0.0, 0.0, 0.0),
    'simple': (3.0, 3.0, 3.0, 3.0),
    'polaroid': (6.0, 6.0, 6.0, 22.0),
}

# Markdown-style heading presets for PosterText — each is a target height of
# one line expressed as a fraction of the page height rather than a fixed
# point size, so "Heading 1" on an A0 poster comes out proportionally as
# big as "Heading 1" on an A4 page, adapted to the document instead of
# needing to be picked by hand each time. style_font_size_pt gives the point
# size of a text that wraps; the texts of old files scale to the box height.
TEXT_STYLE_PRESETS = {
    'h1': {'label': 'Heading 1 (Title)', 'height_frac': 0.050, 'default_html': 'Heading 1'},
    'h2': {'label': 'Heading 2', 'height_frac': 0.035, 'default_html': 'Heading 2'},
    'h3': {'label': 'Heading 3', 'height_frac': 0.025, 'default_html': 'Heading 3'},
    'body': {'label': 'Body text', 'height_frac': 0.015, 'default_html': 'Body text'},
    'caption': {'label': 'Caption', 'height_frac': 0.011, 'default_html': '<i>Caption</i>'},
}
TEXT_STYLE_ORDER = ('h1', 'h2', 'h3', 'body', 'caption')
MIN_TEXT_WIDTH_MM = 5.0


def style_font_size_pt(style, page_width_mm, page_height_mm):
    """The point size of a text style on one physical page, to the half point.
    From the page's area, so a page turned to landscape keeps its sizes: the
    height used is that of the portrait A-series page of the same area."""
    height_mm = math.sqrt(page_width_mm * page_height_mm * math.sqrt(2.0))
    line_pt = height_mm * TEXT_STYLE_PRESETS[style]['height_frac'] / 25.4 * 72.0
    return max(1.0, round(line_pt * 0.7 * 2.0) / 2.0)      # a line is about 1.4 x its font size


# A text that wraps is laid out with this many units in a point: Qt rounds letters to
# whole units, so at the screen's 96 per inch an 11 pt text printed at 11.25
UNITS_PER_PT = 10
UNIT_MM = 25.4 / 72.0 / UNITS_PER_PT
MAX_FONT_SIZE_PT = 1000


def _stated_sizes(doc):
    """(start, end, points or 0, is_block) for every piece of *doc*: 0 = the default font's."""
    def points(fmt):                      # HTML may state pixels: 96 per inch
        return fmt.fontPointSize() or fmt.intProperty(QTextFormat.Property.FontPixelSize) * 0.75
    block = doc.begin()
    while block.isValid():
        yield block.position(), block.position(), points(block.charFormat()), True
        it = block.begin()
        while not it.atEnd():
            piece = it.fragment()
            yield (piece.position(), piece.position() + piece.length(),
                   points(piece.charFormat()), False)
            it += 1
        block = block.next()


def _scale_fonts(doc, ratio):
    spans = [s for s in _stated_sizes(doc) if s[2] > 0]
    font = QFont(doc.defaultFont())
    font.setPointSizeF(font.pointSizeF() * ratio)
    doc.setDefaultFont(font)
    for start, end, size, is_block in spans:
        fmt = QTextCharFormat()
        fmt.setFontPointSize(size * ratio)
        cursor = QTextCursor(doc)
        cursor.setPosition(start)
        if is_block:
            cursor.mergeBlockCharFormat(fmt)
        else:
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeCharFormat(fmt)


def _state_sizes(doc):
    """Every word of *doc* states its size in points, as once saved and reopened (Qt
    writes the default size on all of them, which then hides a size in pixels)."""
    _scale_fonts(doc, 1.0)
    doc.setHtml(doc.toHtml())


def _to_layout_units(doc):
    """Scale *doc* to UNITS_PER_PT: its letters, and the spaces around its
    paragraphs and lists. The letters in "pixels", as points would be converted
    with the resolution of the screen, and with another one in an SVG export."""
    default = doc.defaultFont().pointSizeF()
    for start, end, size, is_block in list(_stated_sizes(doc)):
        if not size:
            continue
        cursor = QTextCursor(doc)
        # (the first letter's format is read just after it)
        cursor.setPosition(start if is_block else start + 1)
        fmt = cursor.blockCharFormat() if is_block else cursor.charFormat()
        fmt.clearProperty(QTextFormat.Property.FontPointSize)
        fmt.setProperty(QTextFormat.Property.FontPixelSize, round(size * UNITS_PER_PT))
        if is_block:
            cursor.setBlockCharFormat(fmt)
        else:
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            cursor.setCharFormat(fmt)
    font = QFont(doc.defaultFont())
    font.setPixelSize(round(default * UNITS_PER_PT))
    doc.setDefaultFont(font)
    k = 72.0 * UNITS_PER_PT / 96.0             # the spaces are in HTML pixels, 96 per inch
    doc.setIndentWidth(doc.indentWidth() * k)
    block = doc.begin()
    while block.isValid():
        fmt = block.blockFormat()
        for name in ('topMargin', 'bottomMargin', 'leftMargin', 'rightMargin', 'textIndent'):
            getattr(fmt, 'set' + name[0].upper() + name[1:])(getattr(fmt, name)() * k)
        QTextCursor(block).setBlockFormat(fmt)
        block = block.next()

# A multi-page document (see PosterCanvas.pages) mixes these freely:
# 'single' — a plain one-off poster page (the only kind that ever exists in
#   a document with just one page);
# 'spread' — two physical pages designed as one continuous canvas (width_mm
#   is conventionally double a single page's width) so a photo or text box
#   can freely cross the gutter, same idea as a real photobook double-page
#   spread;
# 'cover_front' / 'cover_back' — single physical pages, same tooling as any
#   other page (no separate cover editor), just conventionally first/last.
PAGE_KINDS = ('single', 'spread', 'cover_front', 'cover_back')
PAGE_KIND_LABELS = {
    'single': 'Page',
    'spread': 'Spread',
    'cover_front': 'Front cover',
    'cover_back': 'Back cover',
}


class PosterPage:
    """One page (or two-page spread) of a poster/photo-album document.

    A plain data holder — all the actual editing/painting logic stays in
    PosterCanvas, which always edits exactly one PosterPage at a time
    (`self.current_page`) via properties that proxy to it
    (page_width_mm/page_height_mm/shapes_to_draw/background), so nothing
    elsewhere needs to know a document can have more than one page.
    """

    def __init__(self, width_mm, height_mm, kind='single'):
        self.kind = kind if kind in PAGE_KINDS else 'single'
        self.width_mm = width_mm
        self.height_mm = height_mm
        self.shapes_to_draw = []
        self.background = None


class PosterImage:
    """A freely positioned, freely rotated, never-cropped image on the poster canvas.

    (x_mm, y_mm, width_mm, height_mm) describe the *unrotated image content*
    rectangle (excluding any frame); rotation (theta, degrees, clockwise) is
    applied around the *framed card's* center, so a polaroid rotates the way a
    physical print would. The rendered/selectable bounding box grows with
    rotation instead of clipping the image, see bounding_rect_mm().
    """

    def __init__(self, path, x_mm=0.0, y_mm=0.0, width_mm=80.0, height_mm=60.0, theta=0.0,
                 frame='none', caption=None, group_id=None,
                 crop_left=0.0, crop_top=0.0, crop_right=0.0, crop_bottom=0.0, source_pyf=None, upright=True):
        self.path = path
        self.upright = upright            # see load_pixmap
        # The original .pyf this image was flattened from (see
        # poster_canvas._render_pyf_to_png), if any — `path` itself is
        # always the rendered PNG actually shown on the page; this is only
        # ever used so consolidation (poster_headless.op_export_source_data)
        # can additionally bundle that .pyf's own source data alongside it,
        # nested inside the poster's bundle. None for a plain photo.
        self.source_pyf = source_pyf
        self.x_mm = x_mm
        self.y_mm = y_mm
        self.width_mm = width_mm
        self.height_mm = height_mm
        self.theta = theta  # degrees
        self.locked = False
        self.frame = frame if frame in FRAME_STYLES else 'none'
        self.caption = caption
        # Shapes placed together by one apply_layout/sketch_layout call share
        # a group_id so they can be dragged as a block afterwards — no other
        # coupling (rotation/resizing stay per-image, and there is no
        # auto-alignment/repacking; free rotation doesn't fit that model).
        self.group_id = group_id
        # Fraction (0..1) of the *original* image cropped away from each
        # side — dragging a corner handle with Ctrl held trims content in
        # instead of rescaling it; see PosterCanvas's corner-handle dragging.
        self.crop_left = crop_left
        self.crop_top = crop_top
        self.crop_right = crop_right
        self.crop_bottom = crop_bottom
        self._pixmap = None
        self._pixmap_path = None
        # Set only during a vector (PDF/SVG) export: a QSvgRenderer of the
        # source .pyf rendered as vectors, drawn instead of the PNG flatten so
        # text and plots stay vector and images keep their native resolution.
        self._vector = None

    @property
    def is_template(self):
        """True for an unfilled slot sketched by sketch_layout() — a
        placeholder shown as an empty box until fill_template() gives it a
        real file, mirroring the main editor's @template@ Image2D slots."""
        return self.path in (None, TEMPLATE_SENTINEL)

    def pixmap(self):
        if self.is_template:
            return QPixmap()
        if self._pixmap is None or self._pixmap_path != self.path:
            self._pixmap = load_pixmap(self.path, self.upright)
            self._pixmap_path = self.path
        return self._pixmap

    def fill_template(self, image_path, source_pyf=None):
        """Turn this placeholder into a real photo. The image is fit inside
        the slot's existing box (aspect preserved, centered, never
        stretched — the same rule poster_templates.apply_layout uses per
        slot) instead of keeping whatever size the slot happened to have,
        so filling out of aspect-ratio order still looks right."""
        self.source_pyf = source_pyf
        pm = load_pixmap(image_path)
        if not pm.isNull() and pm.height():
            aspect = pm.width() / pm.height()
            if self.width_mm / self.height_mm > aspect:
                new_h = self.height_mm
                new_w = new_h * aspect
            else:
                new_w = self.width_mm
                new_h = new_w / aspect
            center = self.center_mm()
            self.width_mm, self.height_mm = new_w, new_h
            self.set_center_mm(center.x(), center.y())
        self.path = image_path
        self.upright = True
        self._pixmap = None
        self._pixmap_path = None

    def frame_padding_mm(self):
        return _FRAME_PADDING_MM.get(self.frame, _FRAME_PADDING_MM['none'])

    def unrotated_rect_mm(self):
        return QRectF(self.x_mm, self.y_mm, self.width_mm, self.height_mm)

    def outer_rect_mm(self):
        """Unrotated rect of the image *plus* its frame (identical to
        unrotated_rect_mm() when frame == 'none')."""
        l, t, r, b = self.frame_padding_mm()
        return QRectF(self.x_mm - l, self.y_mm - t, self.width_mm + l + r, self.height_mm + t + b)

    def center_mm(self):
        rect = self.outer_rect_mm()
        return QPointF(rect.left() + rect.width() / 2.0, rect.top() + rect.height() / 2.0)

    def bounding_rect_mm(self):
        """Axis-aligned rect (in mm) that fully contains the rotated, framed image
        — grow, not crop."""
        rect = self.outer_rect_mm()
        if not self.theta:
            return rect
        center = self.center_mm()
        transform = QTransform()
        transform.translate(center.x(), center.y())
        transform.rotate(self.theta)
        transform.translate(-center.x(), -center.y())
        polygon = transform.map(QPolygonF(rect))
        return polygon.boundingRect()

    def set_center_mm(self, cx, cy):
        l, t, r, b = self.frame_padding_mm()
        self.x_mm = cx - (self.width_mm + r - l) / 2.0
        self.y_mm = cy - (self.height_mm + b - t) / 2.0

    def move_by_mm(self, dx, dy):
        self.x_mm += dx
        self.y_mm += dy

    def rotate_handle_pos_mm(self, handle_offset_mm=15.0):
        """Position of the rotate handle: above the (rotated) top-center of the
        framed card."""
        center = self.center_mm()
        outer = self.outer_rect_mm()
        local = QPointF(0.0, -outer.height() / 2.0 - handle_offset_mm)
        transform = QTransform()
        transform.rotate(self.theta)
        p = transform.map(local)
        return QPointF(center.x() + p.x(), center.y() + p.y())

    def corner_handles_mm(self):
        """World-space (rotated) positions of the four resize/crop handles,
        keyed 'tl'/'tr'/'bl'/'br' — the outer (framed) rect's own corners."""
        outer = self.outer_rect_mm()
        center = self.center_mm()
        local = {
            'tl': QPointF(outer.left() - center.x(), outer.top() - center.y()),
            'tr': QPointF(outer.right() - center.x(), outer.top() - center.y()),
            'bl': QPointF(outer.left() - center.x(), outer.bottom() - center.y()),
            'br': QPointF(outer.right() - center.x(), outer.bottom() - center.y()),
        }
        transform = QTransform()
        transform.rotate(self.theta)
        return {key: center + transform.map(pt) for key, pt in local.items()}

    resize_handles_mm = corner_handles_mm

    def source_rect_px(self, pm):
        """The sub-rect of the original pixmap *pm* that crop_left/top/right/
        bottom leaves visible, in source pixel coordinates."""
        w, h = pm.width(), pm.height()
        sx = self.crop_left * w
        sy = self.crop_top * h
        sw = max(w * (1.0 - self.crop_left - self.crop_right), 1.0)
        sh = max(h * (1.0 - self.crop_top - self.crop_bottom), 1.0)
        return QRectF(sx, sy, sw, sh)

    def reshaped(self):
        """(width, height), as fractions of its box, at which a figure (source_pyf) is drawn
        with its own proportions; None when it fills the box. A figure edited after it was
        placed can have another shape: it was stretched into the box."""
        if not self.source_pyf or self.is_template or self.width_mm <= 0 or self.height_mm <= 0:
            return None
        if self._vector is not None:
            w, h = self._vector.size()
        else:
            pm = self.pixmap()
            w, h = pm.width(), pm.height()
        w *= 1.0 - self.crop_left - self.crop_right
        h *= 1.0 - self.crop_top - self.crop_bottom
        if w <= 0 or h <= 0:
            return None
        ratio = (w / h) / (self.width_mm / self.height_mm)
        if abs(ratio - 1.0) <= 0.02:              # rounding to whole pixels
            return None
        return (1.0, 1.0 / ratio) if ratio > 1.0 else (ratio, 1.0)

    def paint(self, painter: QPainter, mm_to_px):
        scale = mm_to_px.scale
        center = self.center_mm()
        cx_px, cy_px = mm_to_px(center.x(), center.y())
        painter.save()
        painter.translate(cx_px, cy_px)
        if self.theta:
            painter.rotate(self.theta)

        def _local(rect_mm):
            return QRectF((rect_mm.left() - center.x()) * scale, (rect_mm.top() - center.y()) * scale,
                          rect_mm.width() * scale, rect_mm.height() * scale)

        outer_local = _local(self.outer_rect_mm())
        img_local = box_local = _local(self.unrotated_rect_mm())
        shape = self.reshaped()
        if shape is not None:
            w, h = box_local.width() * shape[0], box_local.height() * shape[1]
            img_local = QRectF(box_local.center().x() - w / 2.0, box_local.center().y() - h / 2.0, w, h)

        if self.frame != 'none':
            shadow_offset = 2.5
            painter.fillRect(outer_local.translated(shadow_offset, shadow_offset), QColor(0, 0, 0, 70))
            painter.fillRect(outer_local, Qt.white)
            painter.setPen(QPen(QColor(180, 180, 180), 0.75))
            painter.drawRect(outer_local)

        if self.is_template:
            painter.fillRect(img_local, QColor(235, 235, 235))
            painter.setPen(QPen(QColor(150, 150, 150), 1, Qt.DashLine))
            painter.drawRect(img_local)
            r = min(img_local.width(), img_local.height()) * 0.12
            cx, cy = img_local.center().x(), img_local.center().y()
            painter.setPen(QPen(QColor(170, 170, 170), 2))
            painter.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
            painter.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))
        elif self._vector is not None:
            # the whole (uncropped) figure, clipped to the visible part
            vis_w = max(1e-6, 1.0 - self.crop_left - self.crop_right)
            vis_h = max(1e-6, 1.0 - self.crop_top - self.crop_bottom)
            full_w = img_local.width() / vis_w
            full_h = img_local.height() / vis_h
            full = QRectF(img_local.left() - self.crop_left * full_w,
                          img_local.top() - self.crop_top * full_h, full_w, full_h)
            painter.save()
            painter.setClipRect(img_local, Qt.IntersectClip)
            self._vector.render(painter, full, img_local)
            painter.restore()
        else:
            pm = self.pixmap()
            if not pm.isNull():
                painter.drawPixmap(img_local, pm, self.source_rect_px(pm))
            else:
                painter.fillRect(img_local, Qt.lightGray)
                painter.drawRect(img_local)

        if self.frame == 'polaroid' and self.caption:
            font = painter.font()
            # sized in this card's own units: a point size is converted with the
            # DEVICE's dpi, so the same caption was ~12x larger in a 1200 dpi
            # PDF than on screen / in a PNG (96 dpi) and was cut off
            device = painter.device()
            dpi = device.logicalDpiY() if device is not None and device.logicalDpiY() > 0 else 96
            size_local = max(6.0, outer_local.height() * 0.09) * 96.0 / 72.0
            caption_rect = QRectF(outer_local.left(), box_local.bottom(),
                                  outer_local.width(), outer_local.bottom() - box_local.bottom())
            font.setPointSizeF(size_local * 72.0 / dpi)
            # a long caption shrinks to fit the strip instead of being cut
            width = QFontMetricsF(font, device).horizontalAdvance(self.caption)
            avail = caption_rect.width() * 0.92
            if width > avail > 0:
                font.setPointSizeF(font.pointSizeF() * avail / width)
            painter.setFont(font)
            painter.setPen(QColor(60, 60, 60))
            painter.drawText(caption_rect, Qt.AlignCenter, self.caption)

        painter.restore()


class PosterBackground:
    """An image filling the whole page: always covers it edge-to-edge (no
    gaps), and is never rotated — distinct from PosterImage's free placement
    — but is draggable (pan/crop) and wheel-zoomable (crop tighter), like a
    draggable/zoomable version of CSS `background-size: cover`.

    *zoom* >= 1.0 (1.0 = the tightest fit that still covers the page, i.e.
    no extra cropping). *pan_x_frac*/*pan_y_frac* are 0..1 fractions of the
    available "slack" (the part of the oversized image that overflows the
    page at the current zoom): 0.5 is centered, 0/1 are the two extremes.
    Storing pan as a fraction (rather than mm/px) keeps it valid across
    zoom changes and page-size changes with no extra bookkeeping.
    """

    MIN_ZOOM = 1.0
    MAX_ZOOM = 6.0

    def __init__(self, path, zoom=1.0, pan_x_frac=0.5, pan_y_frac=0.5, upright=True):
        self.path = path
        self.upright = upright            # see load_pixmap
        self.zoom = min(max(zoom, self.MIN_ZOOM), self.MAX_ZOOM)
        self.pan_x_frac = min(max(pan_x_frac, 0.0), 1.0)
        self.pan_y_frac = min(max(pan_y_frac, 0.0), 1.0)
        self._pixmap = None
        self._pixmap_path = None

    def pixmap(self):
        if self._pixmap is None or self._pixmap_path != self.path:
            self._pixmap = load_pixmap(self.path, self.upright)
            self._pixmap_path = self.path
        return self._pixmap

    def _cover_size_px(self, page_rect_px):
        """The image size (px) at the current zoom, once scaled to cover
        *page_rect_px* while preserving aspect ratio."""
        pm = self.pixmap()
        base = pm.size()
        base.scale(page_rect_px.size().toSize(), Qt.KeepAspectRatioByExpanding)
        return base.width() * self.zoom, base.height() * self.zoom

    def content_rect_px(self, page_rect_px):
        """Where the (possibly page-overflowing) image sits at the current
        zoom/pan — always fully covering *page_rect_px*."""
        pm = self.pixmap()
        if pm.isNull():
            return QRectF(page_rect_px)
        w, h = self._cover_size_px(page_rect_px)
        slack_w = max(w - page_rect_px.width(), 0.0)
        slack_h = max(h - page_rect_px.height(), 0.0)
        x = page_rect_px.left() - slack_w * self.pan_x_frac
        y = page_rect_px.top() - slack_h * self.pan_y_frac
        return QRectF(x, y, w, h)

    def set_zoom(self, zoom):
        self.zoom = min(max(zoom, self.MIN_ZOOM), self.MAX_ZOOM)

    def pan_by_px(self, dx_px, dy_px, page_rect_px):
        """Shift the image by a mouse-drag delta (canvas px), clamped so it
        keeps covering the page. No-op along an axis with no slack to move in."""
        pm = self.pixmap()
        if pm.isNull():
            return
        w, h = self._cover_size_px(page_rect_px)
        slack_w = max(w - page_rect_px.width(), 0.0)
        slack_h = max(h - page_rect_px.height(), 0.0)
        if slack_w > 0:
            self.pan_x_frac = min(max(self.pan_x_frac - dx_px / slack_w, 0.0), 1.0)
        if slack_h > 0:
            self.pan_y_frac = min(max(self.pan_y_frac - dy_px / slack_h, 0.0), 1.0)

    def reset_view(self):
        self.zoom = 1.0
        self.pan_x_frac = 0.5
        self.pan_y_frac = 0.5

    def paint(self, painter: QPainter, page_rect_px):
        pm = self.pixmap()
        if pm.isNull():
            return
        painter.save()
        painter.setClipRect(page_rect_px)
        painter.drawPixmap(self.content_rect_px(page_rect_px), pm, QRectF(pm.rect()))
        painter.restore()


class PosterText:
    """Freely positioned, freely rotated rich-text box — titles, captions,
    labels floating on the page, same free placement as PosterImage but
    with no photo/frame/crop concept.

    The box (x_mm, y_mm, width_mm, height_mm) always matches the aspect
    ratio the text naturally lays out at (set once, on creation/edit); a
    corner-handle drag scales the *whole block* — font included — rather
    than reflowing/wrapping the text, which keeps it reusing exactly
    PosterCanvas's existing aspect-locked resize-drag code (see
    PosterCanvas._apply_resize_drag) with no per-shape-type branching
    needed there. Editing the words themselves happens in a separate
    dialog (pyfigures.poster.poster_text_dialog), not via the canvas.

    That is how the texts of files saved before 2026-12-24 are kept. A new
    text is made with *font_size_pt* and wraps instead (`wraps`): width_mm is
    the width its lines wrap at, the sizes in its document are points on the
    printed page, and height_mm follows the text (see refit_box).
    """

    # No frame/crop/pixmap concept — PosterCanvas code that is genuinely
    # PosterImage-only (corner-crop, Ctrl+drag pan-crop, template slots)
    # checks isinstance(shape, PosterImage) rather than relying on these,
    # but a couple of shared code paths (template-slot drop-target scan,
    # the crop-hint text under a selection) just read this flag instead.
    is_template = False

    def __init__(self, html=None, x_mm=20.0, y_mm=20.0, width_mm=None, height_mm=None,
                 theta=0.0, group_id=None, style=None, font_size_pt=None):
        self.wraps = font_size_pt is not None
        self._laid = None                 # see _wrapped_doc
        self.doc = QTextDocument()
        self.doc.setDocumentMargin(0.0 if self.wraps else 2.0)
        if self.wraps:
            font = QFont(self.doc.defaultFont())
            font.setPointSizeF(font_size_pt)      # of the words with no size of their own
            self.doc.setDefaultFont(font)
        self.doc.setHtml(html if html is not None else '<span style="font-size:24pt"><b>Title</b></span>')
        self.x_mm = x_mm
        self.y_mm = y_mm
        self.theta = theta
        self.locked = False
        self.group_id = group_id
        # Which size preset (h1/h2/.../caption, or None if never one — e.g.
        # loaded from an old file, or a bespoke width_mm/height_mm) this box
        # currently represents. Purely so the edit dialog's "Size preset"
        # combo can show what's *actually* applied instead of a neutral
        # placeholder — see PosterTextDialog. Manually corner-resizing the
        # box does not clear this; the label is just stale until the combo
        # is touched again.
        self.style = style
        if self.wraps:
            _state_sizes(self.doc)
            self.width_mm = width_mm if width_mm is not None else self.one_line_width_mm()
            self.height_mm = height_mm if height_mm is not None else self._text_height_mm()
            self.refit_box()              # a missing font can make the text taller than saved
            return
        nat_w, nat_h = self._natural_size_px()
        aspect = nat_w / nat_h
        if height_mm is None and width_mm is None:
            height_mm = 20.0
            width_mm = height_mm * aspect
        elif height_mm is None:
            height_mm = width_mm / aspect
        elif width_mm is None:
            width_mm = height_mm * aspect
        self.width_mm = width_mm
        self.height_mm = height_mm

    @property
    def html(self):
        return self.doc.toHtml()

    def set_html(self, html):
        """Replace the text content, then re-fit the box (see refit_box)."""
        self.doc.setHtml(html)
        if self.wraps:
            _state_sizes(self.doc)
        self.refit_box()

    def refit_box(self):
        """Re-derive width_mm from the current height_mm and the document's
        (possibly just-changed) natural aspect ratio, centered on the old
        position — call after the text content changes (set_html, or the
        rich-text dialog editing self.doc directly) so retyping a short
        title into a long sentence doesn't leave the box squashed/stretched.
        A text that wraps keeps its width: its height follows the text."""
        if self.wraps:
            self.set_width_mm(self.width_mm)
            return
        center = self.center_mm()
        nat_w, nat_h = self._natural_size_px()
        self.width_mm = self.height_mm * (nat_w / nat_h)
        self.set_center_mm(center.x(), center.y())

    # ---- texts that wrap ----

    def set_width_mm(self, width_mm, fixed='tl'):
        """Wrap at *width_mm*, same font; the height follows and the corner
        *fixed* ('tl' or 'tr') stays where it is, also on a turned text."""
        before = self.corner_handles_mm()[fixed]
        self.width_mm = max(float(width_mm), MIN_TEXT_WIDTH_MM)
        self.height_mm = self._text_height_mm()
        now = self.corner_handles_mm()[fixed]
        self.move_by_mm(before.x() - now.x(), before.y() - now.y())

    @property
    def font_size_pt(self):
        """The size most of the text has, in points on the page; None for a
        text of an old file, whose size is that of its box."""
        if not self.wraps:
            return None
        default, letters = self.doc.defaultFont().pointSizeF(), {}
        for start, end, size, is_block in _stated_sizes(self.doc):
            if not is_block:
                size = round(size or default, 2)
                letters[size] = letters.get(size, 0) + end - start
        return max(letters, key=letters.get) if letters else round(default, 2)

    def set_font_size_pt(self, points):
        """Give the text this size; words made bigger or smaller stay so in proportion."""
        _scale_fonts(self.doc, points / self.font_size_pt)
        self.refit_box()

    def fit_height_mm(self, height_mm):
        """The largest size (half points) at which the text, wrapped at its
        width, is no taller than *height_mm*. False if even 1 pt is too tall."""
        low, high = 2, 2 * MAX_FONT_SIZE_PT       # half points
        while low < high:
            middle = (low + high + 1) // 2
            self.set_font_size_pt(middle / 2.0)
            if self.height_mm <= height_mm:
                low = middle
            else:
                high = middle - 1
        self.set_font_size_pt(low / 2.0)
        return self.height_mm <= height_mm

    def one_line_width_mm(self):
        """The width at which the longest line just does not wrap."""
        return (math.ceil(self._wrapped_doc(None).idealWidth()) + 1) * UNIT_MM

    def _text_height_mm(self):
        return max(self._wrapped_doc(self.width_mm).size().height(), 1.0) * UNIT_MM

    def _wrapped_doc(self, width_mm):
        """The document as drawn (in units of UNIT_MM), wrapped at *width_mm*
        (None: not at all). A copy: the text editor shows self.doc itself."""
        key = (self.doc.revision(), self.doc.defaultFont().toString())
        if self._laid is None or self._laid[0] != key:
            try:
                from batoolset.drawings.math_text import typeset
                doc = typeset(self.doc)
            except Exception:
                doc = self.doc
            if doc is self.doc:
                doc = doc.clone()
            doc.setDocumentMargin(0.0)            # not copied by clone()
            _to_layout_units(doc)
            option = QTextOption(doc.defaultTextOption())
            option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
            doc.setDefaultTextOption(option)
            self._laid = (key, doc)
        doc = self._laid[1]
        width = -1 if width_mm is None else width_mm / UNIT_MM
        if doc.textWidth() != width:
            doc.setTextWidth(width)
        return doc

    def _layout_doc(self):
        """self.doc with its $…$ typeset as maths (batoolset.drawings.math_text),
        or self.doc itself; self.doc keeps the raw text (saved and edited)."""
        # (cached in math_text, never on self: self is saved and copied)
        try:
            from batoolset.drawings.math_text import typeset_for
            doc = typeset_for(self, self.doc)
        except Exception:
            doc = self.doc
        doc.setTextWidth(-1)
        return doc

    def _natural_size_px(self):
        self.doc.setTextWidth(-1)  # no wrapping — natural single-flow size
        sz = self._layout_doc().size()
        return max(sz.width(), 1.0), max(sz.height(), 1.0)

    def unrotated_rect_mm(self):
        return QRectF(self.x_mm, self.y_mm, self.width_mm, self.height_mm)

    # No frame padding for text — outer rect is just the box itself.
    outer_rect_mm = unrotated_rect_mm

    def center_mm(self):
        rect = self.outer_rect_mm()
        return QPointF(rect.left() + rect.width() / 2.0, rect.top() + rect.height() / 2.0)

    def bounding_rect_mm(self):
        rect = self.outer_rect_mm()
        if not self.theta:
            return rect
        center = self.center_mm()
        transform = QTransform()
        transform.translate(center.x(), center.y())
        transform.rotate(self.theta)
        transform.translate(-center.x(), -center.y())
        polygon = transform.map(QPolygonF(rect))
        return polygon.boundingRect()

    def set_center_mm(self, cx, cy):
        self.x_mm = cx - self.width_mm / 2.0
        self.y_mm = cy - self.height_mm / 2.0

    def move_by_mm(self, dx, dy):
        self.x_mm += dx
        self.y_mm += dy

    def rotate_handle_pos_mm(self, handle_offset_mm=15.0):
        center = self.center_mm()
        outer = self.outer_rect_mm()
        local = QPointF(0.0, -outer.height() / 2.0 - handle_offset_mm)
        transform = QTransform()
        transform.rotate(self.theta)
        p = transform.map(local)
        return QPointF(center.x() + p.x(), center.y() + p.y())

    def corner_handles_mm(self):
        outer = self.outer_rect_mm()
        center = self.center_mm()
        local = {
            'tl': QPointF(outer.left() - center.x(), outer.top() - center.y()),
            'tr': QPointF(outer.right() - center.x(), outer.top() - center.y()),
            'bl': QPointF(outer.left() - center.x(), outer.bottom() - center.y()),
            'br': QPointF(outer.right() - center.x(), outer.bottom() - center.y()),
        }
        transform = QTransform()
        transform.rotate(self.theta)
        return {key: center + transform.map(pt) for key, pt in local.items()}

    def resize_handles_mm(self):
        """The handles shown: the corners, or for a text that wraps the middle
        of its left and right sides ('l', 'r'), which change its width."""
        corners = self.corner_handles_mm()
        if not self.wraps:
            return corners
        return {side: (corners['t' + side] + corners['b' + side]) / 2.0 for side in 'lr'}

    def paint(self, painter: QPainter, mm_to_px):
        scale = mm_to_px.scale
        center = self.center_mm()
        cx_px, cy_px = mm_to_px(center.x(), center.y())
        painter.save()
        painter.translate(cx_px, cy_px)
        if self.theta:
            painter.rotate(self.theta)

        box_w_px = self.width_mm * scale
        box_h_px = self.height_mm * scale
        if self.wraps:
            painter.translate(-box_w_px / 2.0, -box_h_px / 2.0)
            painter.scale(scale * UNIT_MM, scale * UNIT_MM)
            from batoolset.drawings.shapes.txt2d import draw_document
            draw_document(self._wrapped_doc(self.width_mm), painter)
            painter.restore()
            return
        nat_w_px, nat_h_px = self._natural_size_px()
        # Uniform font-scale so the box's aspect-locked resize (shared code
        # with PosterImage) directly controls text size — no reflow/wrap.
        font_scale = min(box_w_px / nat_w_px, box_h_px / nat_h_px)
        painter.translate(-box_w_px / 2.0, -box_h_px / 2.0)
        painter.scale(font_scale, font_scale)
        from batoolset.drawings.shapes.txt2d import draw_document
        draw_document(self._layout_doc(), painter)     # (black text whatever the UI theme)
        painter.restore()
