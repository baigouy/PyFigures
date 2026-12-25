"""Lane names above and size markers (kDa) at the left of a blot / gel panel.

They are ordinary annotations of the panel (free texts and lines): they move with the
image and are edited like any other. They remember what they are for, so labelling the
panel again replaces them.

Positions are pixels of the image as it is shown: for a panel turned to straighten the
blot, of the turned image, so names and ticks are level on the page. Texts and ticks have
a fixed size on the page (points): they are placed for the panel's present size.
"""
from __future__ import annotations

import math

from .panel_view import View, brightness, list_panels, mark, marked, panel_pixels, text_html

LANE, MARKER = "blot_lane", "blot_marker"
TICK_PT, GAP_PT, EDGE_PT = 5.0, 1.5, 1.5       # tick length, text to tick, text to panel edge
TICK_STROKE = 0.75


class BlotError(ValueError):
    """Why the labels cannot be drawn; nothing was changed."""


def lane_positions(n: int, first_x: float, last_x: float) -> list[float]:
    """Centres of *n* lanes evenly spaced from first_x to last_x."""
    if n == 1:
        return [float(first_x)]
    return [first_x + (last_x - first_x) * i / (n - 1) for i in range(n)]


def text_size(html) -> tuple[float, float]:
    """(width, height) of a label in points, as it is drawn."""
    from batoolset.settings.global_settings import set_UI
    set_UI()
    from .mcp_tools.core import _ensure_qapp
    _ensure_qapp()
    from batoolset.drawings.shapes.txt2d import TAText2D
    label = TAText2D(html)
    return float(label.width()), float(label.height())


def _spread_of(w, h, angle):
    """Half width and half height taken by a w x h label turned by *angle* degrees."""
    a = math.radians(angle)
    return (w * math.cos(a) + h * math.sin(a)) / 2, (w * math.sin(a) + h * math.cos(a)) / 2


def _free_text(html, view, centre, size, turn, name):
    """A text whose CENTRE is on a shown pixel: its centre stays there at any panel size."""
    from .mcp_tools.core import _new_free_text, _set_child_text
    x, y = view.to_image(*centre)
    ta = _new_free_text(html, x - size[0] / 2, y - size[1] / 2)
    if turn - view.theta:
        _set_child_text(ta, "theta", repr(float(turn - view.theta)))       # the panel turns it too
    mark(ta, name)
    return ta


def add(img, lanes=None, lane_x=None, lane_y=None, angle=45.0, markers=None, marker_x=None, title="kDa",
        color="auto", font_pt=7.0, family=None):
    """Label an <Image2D>. *lanes*: names (empty = a lane left without a name) at *lane_x*;
    *markers*: [(label, y)]. Returns (lane names drawn, markers drawn, replaced, notes)."""
    from .mcp_tools.core import _color_to_int, _new_roi_line
    import xml.etree.ElementTree as ET
    view = View.of(img)
    if view is None:
        raise BlotError("the size of this image cannot be read. Nothing was changed.")
    s = view.scale                                       # image pixels per point
    names, sizes, notes = [], {}, []
    for label in [str(n).strip() for n in lanes or []] + [str(m[0]).strip() for m in markers or []] + [title or ""]:
        sizes.setdefault(label, text_size(text_html(label, 0, font_pt, family)) if label else (0.0, 0.0))

    def cut(box):
        return box[0] < view.left - s / 2 or box[2] > view.right + s / 2 \
            or box[1] < view.top - s / 2 or box[3] > view.bottom + s / 2

    # lane names: centred over the lane, or starting over it when slanted
    placed_lanes = []
    if lanes:
        slant = math.radians(angle)
        extents = {n: _spread_of(*sizes[n], angle) for n in map(str.strip, map(str, lanes)) if n}
        tallest = max((2 * e[1] for e in extents.values()), default=0.0)
        if lane_y is None:
            lane_y = view.top + (EDGE_PT + tallest) * s
        for name, x in zip([str(n).strip() for n in lanes], lane_x):
            if not name:
                continue
            w, h = sizes[name]
            cx, cy = x, lane_y - extents[name][1] * s
            if angle:                                    # the middle of its start is over the lane
                cx = x + w / 2 * math.cos(slant) * s
                cy = lane_y - (h / 2 * math.cos(slant) + w / 2 * math.sin(slant)) * s
            ex, ey = (e * s for e in extents[name])
            placed_lanes.append((name, (cx, cy), (cx - ex, cy - ey, cx + ex, cy + ey)))
        off = [n for n, _c, box in placed_lanes if cut(box)]
        if off:
            raise BlotError(
                f"{', '.join(repr(n) for n in off)} would be cut off at the edge of the picture (a panel draws only "
                f"inside itself). The names need {tallest * s:.0f} px above lane_y={lane_y:.0f} and the picture shows "
                f"x {view.left:g} to {view.right:g}, y {view.top:g} to {view.bottom:g}. Use angle=90, shorter names, a "
                "smaller font_pt, a lower lane_y or a wider picture. Nothing was changed.")
        if not angle:
            row = sorted(placed_lanes, key=lambda p: p[1][0])
            if any(a[2][2] > b[2][0] for a, b in zip(row, row[1:])):
                notes.append("the lane names touch each other: use angle=45 or 90, or a smaller font_pt")

    placed_markers = []
    ticks = []
    if markers:
        widest = max(sizes[str(m[0]).strip()][0] for m in markers)
        if marker_x is None:                             # against the left edge of the picture
            marker_x = view.left + (EDGE_PT + max(widest, sizes[title or ""][0]) + GAP_PT + TICK_PT) * s
        text_right = marker_x - (TICK_PT + GAP_PT) * s
        for label, y in markers:
            label = str(label).strip()
            w, h = (v * s for v in sizes[label])
            placed_markers.append((label, (text_right - w / 2, y), (text_right - w, y - h / 2, text_right, y + h / 2)))
            ticks.append((marker_x - TICK_PT * s, marker_x, y))
        off = [n for n, _c, box in placed_markers if cut(box)]
        if off:
            raise BlotError(
                f"the marker(s) {', '.join(off)} would be cut off at the edge of the picture, which shows "
                f"x {view.left:g} to {view.right:g}, y {view.top:g} to {view.bottom:g}: check their y, or give a larger "
                "marker_x. Nothing was changed.")
        column = sorted(placed_markers, key=lambda p: p[1][1])
        # (a line of text has room above and below its digits)
        if any(b[1][1] - a[1][1] < 0.7 * (a[2][3] - a[2][1]) for a, b in zip(column, column[1:])):
            notes.append("some size markers are so close that their numbers overlap: leave one out or use a smaller "
                         "font_pt")
        if title:
            w, h = (v * s for v in sizes[title])
            y = column[0][1][1] - h
            box = (text_right - w, y - h / 2, text_right, y + h / 2)
            over = [b for _n, _c, b in placed_lanes if b[0] < box[2] and box[0] < b[2] and b[1] < box[3] and box[1] < b[3]]
            if cut(box) or over:
                notes.append(f"there was no room to write {title!r} above the top marker")
            else:
                placed_markers.append((title, (text_right - w / 2, y), box))

    if color == "auto":
        pixels = panel_pixels(img)

        def shade(boxes):
            light = brightness(pixels, view, boxes)
            return 0x000000 if light is None or light > 0.5 else 0xFFFFFF
        lane_colour = shade([b for _n, _c, b in placed_lanes])
        marker_colour = shade([b for _n, _c, b in placed_markers])
    else:
        lane_colour = marker_colour = _color_to_int(color)

    annots = img.find("annotations")
    if annots is None:
        annots = ET.SubElement(img, "annotations")
    old = (marked(annots, LANE) if lanes else []) + (marked(annots, MARKER) if markers else [])
    for a in old:
        annots.remove(a)
    for name, centre, _box in placed_lanes:
        annots.append(_free_text(text_html(name, lane_colour, font_pt, family), view, centre, sizes[name], -angle, LANE))
        names.append(name)
    for name, centre, _box in placed_markers:
        annots.append(_free_text(text_html(name, marker_colour, font_pt, family), view, centre, sizes[name], 0.0, MARKER))
    for x0, x1, y in ticks:
        line = _new_roi_line(*view.to_image(x0, y), *view.to_image(x1, y), marker_colour, TICK_STROKE, 1.0, False, False)
        mark(line, MARKER)
        annots.append(line)
    return names, len(ticks), len(old), notes


def find_panel(root, group_path, image_index):
    for p in list_panels(root):
        if p.group_path == list(group_path or []) and p.index == image_index:
            return p
    return None
