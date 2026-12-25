"""The time of the frame each time-lapse panel shows, written in a corner: "0 min, 5 min..."

time = start + (frame shown - frame zero) x interval

The label is an ordinary corner text. It also remembers its clock (in its link_id, kept by
save, open and undo), so stamping again replaces it, and it is rewritten when another frame
is shown (annotation_hooks), as in each image of an exported movie.
"""
from __future__ import annotations

import ast
import re

MARK = "timestamp"
# in seconds; the names a file or a person may use are normalised by stack_info
UNITS = {"ms": 0.001, "s": 1.0, "min": 60.0, "h": 3600.0}
_LOOKS_LIKE_A_STAMP = re.compile(r"^(?:[-−]?\d+(?:\.\d+)?(?:e[+-]?\d+)?\s*(?:ms|s|min|h)|frame \d+)$")


class StampError(ValueError):
    """Why a panel has no time to write."""


def unit_name(unit) -> str | None:
    """'ms', 's', 'min' or 'h' for the usual spellings, None otherwise."""
    from .stack_info import _TIME_UNITS
    name = str(unit or "").strip().lower()
    return _TIME_UNITS.get(name, {"hrs": "h", "mins": "min", "secs": "s"}.get(name))


def frame_shown(img, info=None) -> tuple[int, dict]:
    """(index of the time point an <Image2D> shows, stack_info of its file)."""
    from .mcp_tools.core import _child_text, _first_filename
    from .stack_info import StackInfoError, header_sizes, stack_info
    path = _first_filename(img)
    if not path or _child_text(img, "custom_loading_script") not in (None, "", "None"):
        raise StampError("it does not show one image file")
    if str(_child_text(img, "filename") or "").startswith("["):
        raise StampError("it is made of several files")
    from batoolset.img import is_video_file
    if is_video_file(path):
        raise StampError("it is a video file (its frames are not read as time points here)")
    series = _child_text(img, "serie_to_open")
    series = int(float(series)) if series not in (None, "", "None") else None
    if info is None:
        if header_sizes(path, series) is None:       # a single picture: do not read its pixels
            raise StampError("it is a single picture, not a time-lapse")
        try:
            info = stack_info(path, series)
        except StackInfoError as e:
            raise StampError(str(e)) from None
    order, sizes = info["order"], info["sizes"]
    lead = order[:order.index("h")]
    if "t" not in lead or sizes["t"] < 2:
        raise StampError("its file has no time axis")
    if lead[-1] == "t" and str(_child_text(img, "projection")) not in ("None", ""):
        raise StampError("it shows a projection over time, not one moment")
    frame = 0
    try:
        shown = ast.literal_eval(str(_child_text(img, "dimensions")))
        if shown["order"] == order:
            frame = int(shown["values"][lead.index("t")])
    except (ValueError, SyntaxError, TypeError, KeyError, IndexError):
        pass
    return (frame if 0 <= frame < sizes["t"] else 0), info       # out of range: the first one is drawn


def decimals_for(values) -> int:
    """The fewest decimals (at most 3) that write every one of *values* exactly."""
    for n in range(3):
        if all(abs(v - round(v, n)) < 1e-6 * max(1.0, abs(v)) for v in values):
            return n
    return 3


def stamp_text(value: float, unit: str, decimals: int) -> str:
    from .stack_info import format_stamp
    # (the default format keeps 3 significant digits: 102.5 min would read 102)
    text = format_stamp(round(value, decimals) + 0.0, unit, "{value:.%df} {unit}" % decimals)
    return text.replace("-", "−", 1) if value < 0 else text


def clock(interval, unit, start, zero, decimals, frame) -> str:
    return f"{MARK}|{interval!r}|{unit}|{start!r}|{zero}|{decimals}|{frame}"


def refresh(panel) -> None:
    """Rewrite the stamps of a live Image2D when it shows another frame than the one they
    were written for. A stamp the user reworded is left alone."""
    for a in getattr(panel, "annotations", None) or []:
        ident = getattr(a, "link_id", None)
        if not isinstance(ident, str) or not ident.startswith(MARK + "|") or not hasattr(a, "doc"):
            continue
        _, interval, unit, start, zero, decimals, written_for = ident.split("|")
        interval, start, zero, decimals = float(interval), float(start), int(zero), int(decimals)
        dims = getattr(panel, "dimensions", None)
        frame = int(dims["values"][dims["order"].index("t")]) if isinstance(dims, dict) and "t" in dims["order"] else 0

        def text(f):
            value = start + (f - zero) * interval
            return stamp_text(value, unit, max(decimals, decimals_for([value])))
        if frame == int(written_for) or a.doc.toPlainText().strip() != text(int(written_for)):
            continue
        from qtpy.QtGui import QTextCursor
        cursor = QTextCursor(a.doc)
        cursor.setPosition(1)
        look = cursor.charFormat()                      # its font, size and colour stay
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(text(frame), look)
        a.setDoc(a.doc)
        a.link_id = clock(interval, unit, start, zero, decimals, frame)


def old_stamps(annots, corner, montage=False) -> list:
    """The stamps an <annotations> element already has: ours, and the montage's own (any
    corner on a montage panel, else only a stamp-like text in the same corner)."""
    from .mcp_tools.core import _child_text, _label_plain_text
    from .panel_view import marked
    found = marked(annots, MARK)
    for ta in annots.findall("TAText2D"):
        where = " ".join(str(_child_text(ta, "placement") or "").strip("'\"").lower().replace("-", " ").split())
        if ta not in found and _LOOKS_LIKE_A_STAMP.match(_label_plain_text(_child_text(ta, "text"))) \
                and (montage or where == corner):
            found.append(ta)
    return found


def add(root, wanted, interval, unit, start, zero, corner, color, font_pt):
    """Stamp the panels of *root*. Returns ([(panel, text)], [(panel, why not)], colour note).
    Raises StampError; *root* is then not to be saved."""
    from .mcp_tools.core import (_child_text, _color_to_int, _new_tatext2d, _other_text_family, _other_text_size,
                                 letter_colours)
    from .mcp_tools.stacks import SERIES_MARK
    from .panel_view import View, brightness, list_panels, mark, panel_pixels, pick_panels, text_html
    if wanted:
        panels, err = pick_panels(root, wanted)
        if err:
            raise StampError(err)
    else:
        panels = list_panels(root)
    todo, skipped = [], []
    for p in panels:
        try:
            todo.append((p, *frame_shown(p.element)))
        except StampError as e:
            skipped.append((p, str(e)))
    if wanted and skipped:
        raise StampError("; ".join(f"{p.name}: {why}" for p, why in skipped) + ". Nothing was changed.")
    if not todo:
        raise StampError("no panel shows a time-lapse (an image file with a time axis). Nothing was changed.")

    clocks, unknown = [], []
    for p, frame, info in todo:
        step, its_unit = interval, unit
        if step is None:
            step, file_unit = info.get("interval"), info.get("time_unit")
            its_unit = unit or unit_name(file_unit)
            if not step or its_unit is None or unit_name(file_unit) is None:
                unknown.append(p.name)
                continue
            step = step * UNITS[unit_name(file_unit)] / UNITS[its_unit]
        clocks.append((p, frame, float(step), its_unit, start + (frame - zero) * step))
    if unknown:
        raise StampError(f"the file of {', '.join(unknown)} does not say how much time passes between two frames: "
                         "give interval and unit (ask the user, never guess). Nothing was changed.")

    family, size = _other_text_family(root), font_pt or _other_text_size(root)
    if color == "auto":
        light = []
        for p, *_ in clocks:
            view = View.of(p.element)
            light.append(brightness(panel_pixels(p.element), view, [view.corner_box(corner)]) if view else None)
        colours = letter_colours(light)
    else:
        colours = [_color_to_int(color)] * len(clocks)
    decimals = decimals_for([c[-1] for c in clocks])           # the stamps of one figure look alike
    done = []
    for (p, frame, step, its_unit, value), colour in zip(clocks, colours):
        text = stamp_text(value, its_unit, decimals)
        annots = p.element.find("annotations")
        if annots is None:
            import xml.etree.ElementTree as ET
            annots = ET.SubElement(p.element, "annotations")
        montage = str(_child_text(p.element, "user_comments") or "").startswith(SERIES_MARK)
        for old in old_stamps(annots, corner, montage):
            annots.remove(old)
        ta = _new_tatext2d(text_html(text, colour, size, family), corner, is_letter=False)
        mark(ta, clock(step, its_unit, start, zero, decimals, frame))
        annots.append(ta)
        done.append((p, text))
    return done, skipped
