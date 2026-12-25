"""Show chosen image panels at the same physical scale: the same µm per mm on the page.

What the layout allows. The panels of a row share one height and a row fills its width,
so one panel cannot be made bigger or smaller alone. Two ways are left:

- "crop" (default): every panel keeps its place and size on the page. The most magnified
  panel stays as it is; the others are cropped, centred on what they show now, until the
  same length is as long in each.
- "resize": the rows whose panels are too magnified are made narrower first, so only the
  differences between panels of the SAME row are cropped.

Crops are whole image pixels, so a scale is reached to within about half a pixel of a
panel's height. The layout is computed here with the engine that draws the figure, and the
result is measured again on the saved file. The pixel sizes are never changed.
"""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET

from .panel_view import View, list_panels, pick_panels

MM_PER_PT = 25.4 / 72.0
_SIDES = ("left", "right", "top", "bottom")


class ScaleError(ValueError):
    """Why the panels cannot be shown at one scale; nothing was changed."""


class _Shown:
    """A chosen panel: its file element, the engine's object and its pixel size."""

    def __init__(self, panel, shape, um_per_px):
        self.panel, self.shape, self.um = panel, shape, um_per_px
        self.crop0 = [float(getattr(shape, f"crop_{s}", 0) or 0) for s in _SIDES]
        self.w0, self.h0 = float(shape.width()), float(shape.height())     # pixels shown now
        self.top = None            # its top-level row, None on the free canvas
        self.keep = 1.0            # share of w0 and h0 that is kept

    @property
    def um_per_pt(self):
        return self.um * float(self.shape.scale)

    def shown(self):
        return float(self.shape.width()), float(self.shape.height())

    def tolerance(self):
        """What whole-pixel crops allow."""
        return 1.0 / max(1.0, min(self.shown()))

    def crop_to(self, keep):
        self.keep = min(1.0, keep)
        width = int(max(1, round(self.w0 * self.keep)))
        height = int(max(1, round(self.h0 * self.keep)))
        cut_w, cut_h = (max(0, int(round(a - b))) for a, b in ((self.w0, width), (self.h0, height)))
        left, right, top, bottom = self.crop0
        self.set_crop([left + cut_w // 2, right + cut_w - cut_w // 2,
                       top + cut_h // 2, bottom + cut_h - cut_h // 2])

    def set_crop(self, values):
        for side, v in zip(_SIDES, values):
            setattr(self.shape, f"crop_{side}", v)

    def crop(self):
        return [float(getattr(self.shape, f"crop_{s}", 0) or 0) for s in _SIDES]


class _Layout:
    """The figure as the engine lays it out, without reading pixels or running scripts."""

    def __init__(self, root):
        from .mcp_tools.core import _ensure_qapp, _sync_raw_sizes, _top_groups
        from batoolset.settings.global_settings import set_UI
        set_UI()
        _ensure_qapp()
        from batoolset.drawings.shapes.group import Group, get_all_contained_images
        from batoolset.drawings.shapes.image2d import Image2D
        from batoolset.serializations.tools import create_object, deserialize_to_dict
        self.Group, self.Image2D = Group, Image2D
        _sync_raw_sizes(root)              # the true size of every image, not a stored guess
        Image2D._lazy_mode = Image2D._skip_sized_scripts = True
        try:
            self.objects = create_object(list.__name__, deserialize_to_dict(ET.tostring(root, encoding="unicode")))
        finally:
            Image2D._lazy_mode = Image2D._skip_sized_scripts = False

        self.shapes, self.rows = [], []
        self.top_of = {}

        def walk(items, top):
            for o in items:
                if isinstance(o, Image2D):
                    if not o.isText:
                        self.shapes.append(o)
                        self.top_of[id(o)] = top
                elif isinstance(o, Group):
                    walk(o.content, top or o)
        walk(self.objects, None)
        self.element_of = {id(o): el for o, el in zip([o for o in self.objects if isinstance(o, Group)],
                                                      _top_groups(root))}

        def prune(group):                  # empty groups have no size to lay out
            group.content[:] = [c for c in group.content if not isinstance(c, Group)
                                or (get_all_contained_images(c) and prune(c))]
            return True
        for o in self.objects:
            if isinstance(o, Group) and get_all_contained_images(o):
                prune(o)
                self.rows.append(o)
        self.width = {id(r): self._asked_width(r) for r in self.rows}
        self.margin = self._row_letter_margin(root)

    @staticmethod
    def _asked_width(row):
        for value in (getattr(row, "size", 0), row.getRect(all=True).width()):
            try:
                if math.isfinite(float(value)) and float(value) > 0:
                    return float(value)
            except (TypeError, ValueError):
                pass
        return 512.0

    def _row_letter_margin(self, root) -> float:
        """Letters beside the rows take their room from the rows (EZFIG.repack_all)."""
        from .mcp_tools.annotations import row_letters_of
        letters = [letter for letter, _ in row_letters_of(root)]
        font = next((o for o in self.objects if hasattr(o, "get_letter_html")), None)
        if not letters or font is None:
            return 0.0
        from .gui.row_letters import edge_pad, gap, make_letter
        widest = max(make_letter(font, letter, 0).getRect(all=True).width() for letter in letters)
        return edge_pad(widest) + widest + gap(widest)

    def lay_out(self, rows=None):
        from batoolset.drawings.shapes.group import set_to_width
        for row in self.rows if rows is None else rows:
            width = self.width[id(row)]
            set_to_width(row, width - self.margin if width - self.margin > 1 else width)


def pixel_size(panel) -> tuple[float | None, str]:
    """(µm per pixel, "") of a panel, or (None, why it has none)."""
    from .mcp_tools.core import _pixel_size
    um, source = _pixel_size(panel.element)
    if not um or not math.isfinite(um) or um <= 0:
        return None, "no pixel size"
    if abs(um - 1.0) < 1e-9 and source == "figure":
        return None, "no pixel size (1 per pixel is what an image without calibration reads as)"
    return um, ""


def panels_and_pixel_sizes(root, trust_1_um=False) -> list:
    """[(panel, µm per pixel or None, why not)] of every image panel (plots, drawings and
    empty slots left out), for a dialog to list."""
    return [(p, um, why) for p, _shape, um, why in _candidates(root, _Layout(root), trust_1_um)]


def _candidates(root, layout, trust_1_um):
    from .mcp_tools.core import _pixel_size
    from .mcp_tools.qc import _is_raster_panel
    panels = list_panels(root)
    if len(panels) != len(layout.shapes):
        raise ScaleError("the figure could not be read completely by the layout engine. Nothing was changed.")
    out = []
    for panel, shape in zip(panels, layout.shapes):
        if not _is_raster_panel(shape) or shape.is_template():
            continue
        um, why = pixel_size(panel)
        if um is None and trust_1_um and _pixel_size(panel.element)[0] == 1.0:
            um, why = 1.0, ""
        out.append((panel, shape, um, why))
    return out


def match(root, wanted=None, method="crop", um_per_mm=None, trust_1_um=False):
    """Change *root* (a loaded .pyf) so that the panels share one scale.

    Returns (chosen panels, left-out panels as [(panel, why)], changed?). Raises
    ScaleError, with *root* unusable for saving."""
    layout = _Layout(root)
    candidates = _candidates(root, layout, trust_1_um)
    if wanted:
        picked, err = pick_panels(root, wanted)
        if err:
            raise ScaleError(err)
        known = {id(c[0].element): c for c in candidates}
        drawn = [p.name for p in picked if id(p.element) not in known]
        if drawn:
            raise ScaleError(f"{', '.join(drawn)}: a plot, a drawing or an empty slot has no physical scale. "
                             "Nothing was changed.")
        candidates = [known[id(p.element)] for p in picked]
        uncalibrated = [f"{p.name}: {why}" for p, _s, um, why in candidates if um is None]
        if uncalibrated:
            raise ScaleError("these panels are not calibrated: " + "; ".join(uncalibrated) + ". Set their real "
                             "pixel size first (from the microscope: ask the user, never guess), or leave them "
                             "out. Nothing was changed.")
    left_out = [(p, why) for p, _s, um, why in candidates if um is None]
    chosen = [_Shown(p, s, um) for p, s, um, _w in candidates if um is not None]
    if not chosen or (len(chosen) < 2 and um_per_mm is None):
        names = "; ".join(f"{p.name}: {why}" for p, why in left_out)
        raise ScaleError("at least two calibrated image panels are needed"
                         + (f" (not calibrated: {names})" if names else "") + ". Nothing was changed.")

    for c in chosen:
        c.top = layout.top_of[id(c.shape)]
    layout.lay_out()
    target = um_per_mm * MM_PER_PT if um_per_mm is not None else None

    if _spread(chosen, target)[1]:         # already so, as far as whole pixels allow
        return chosen, left_out, False
    widths = dict(layout.width)
    if method == "resize":
        target = _narrow_rows(layout, chosen, target)
    elif target is not None:
        short = [c for c in chosen if c.um_per_pt < target * (1 - c.tolerance())]
        if short:
            most = min(c.um_per_pt for c in chosen) / MM_PER_PT
            raise ScaleError(f"at {um_per_mm:g} µm per mm these panels would have to show more than they do: "
                             + ", ".join(c.panel.name for c in short) + f". Ask for {most:.4g} µm per mm or less, "
                             "or use method=\"resize\". Nothing was changed.")

    if not _spread(chosen, target)[1]:
        _crop(layout, chosen, target)
    _refuse_slivers(chosen)
    _write(chosen, layout, widths)
    return chosen, left_out, True


def _spread(chosen, target):
    """(largest relative difference from the common scale, all within pixel rounding?)."""
    reference = min(chosen, key=lambda c: c.um_per_pt)
    aim = target or reference.um_per_pt
    slack = 0.0 if target else reference.tolerance()
    errors = [(abs(c.um_per_pt / aim - 1), c.tolerance() + slack) for c in chosen]
    return max(e for e, _ in errors), all(e <= t for e, t in errors)


def _narrow_rows(layout, chosen, target):
    """Make each row as narrow as its most magnified panel needs; returns the scale."""
    rows = {}
    for c in chosen:
        rows.setdefault(id(c.top) if c.top is not None else id(c), []).append(c)
    if target is None:
        target = max(min(c.um_per_pt for c in row) for row in rows.values())
    for row in rows.values():
        top = row[0].top
        if top is None or min(c.um_per_pt for c in row) >= target * (1 - 1e-9):
            continue
        low, high = 0.0, layout.width[id(top)]
        # labels and gaps do not scale with the panels: solved, not computed by a ratio
        for _ in range(50):
            layout.width[id(top)] = (low + high) / 2
            layout.lay_out([top])
            um = [c.um_per_pt for c in row]
            if min(um) <= 0 or min(um) > target:      # (negative: no room left for the panels)
                low = layout.width[id(top)]
            else:
                high = layout.width[id(top)]
        layout.width[id(top)] = high
        layout.lay_out([top])
    for c in chosen:                       # a loose image has a size of its own
        if c.top is None:
            c.shape.scale = target / c.um
    return target


def _crop(layout, chosen, target):
    """Crop towards the common scale. Cropping by whole pixels changes a panel's shape a
    little, hence the row's height: repeated, the closest result kept."""
    reference = min(chosen, key=lambda c: c.um_per_pt) if target is None else None
    best = None
    for _ in range(12):
        aim = target or reference.um_per_pt
        for c in chosen:
            if c is not reference:
                w, h = c.shown()
                c.crop_to(math.sqrt(w * h / (c.w0 * c.h0)) * aim / c.um_per_pt)
        layout.lay_out()
        for c in chosen:                   # a loose image has a size of its own: exact
            if c.top is None and c is not reference:
                c.shape.scale = (target or reference.um_per_pt) / c.um
        error = _spread(chosen, target)[0]
        if best is None or error < best[0] - 1e-12:
            best = error, [(c.crop(), c.shape.scale) for c in chosen]
    for c, (crop, scale) in zip(chosen, best[1]):
        c.set_crop(crop)
        if c.top is None:
            c.shape.scale = scale
    layout.lay_out()


def _write(chosen, layout, widths):
    from .mcp_tools.core import _set_child_text
    for c in chosen:
        for side, new, old in zip(_SIDES, c.crop(), c.crop0):
            if new != old:
                _set_child_text(c.panel.element, f"crop_{side}", str(int(new)) if new == int(new) else repr(new))
        if c.top is None:
            _set_child_text(c.panel.element, "scale", repr(float(c.shape.scale)))
        elif layout.width[id(c.top)] != widths[id(c.top)]:
            _set_child_text(layout.element_of[id(c.top)], "size", repr(float(layout.width[id(c.top)])))


def _refuse_slivers(chosen):
    from .mcp_tools.core import _crop_leaves_a_sliver
    for c in chosen:
        w, h = c.shown()
        whole = View(c.shape.get_raw_size(), getattr(c.shape, "theta", 0))    # as the other crop tools judge it
        if (w, h) != (c.w0, c.h0) and (_crop_leaves_a_sliver(w, whole.full_w)
                                       or _crop_leaves_a_sliver(h, whole.full_h)):
            most = min(chosen, key=lambda o: o.um_per_pt)
            raise ScaleError(
                f"{c.panel.name} would keep only {w:g} x {h:g} of its {c.w0:g} x {c.h0:g} pixels: it is far less "
                f"magnified than {most.panel.name}. Put the two in rows with fewer or more panels, use "
                "method=\"resize\", leave one out, or show them as an overview and a zoom (add_zoom_callout). "
                "Nothing was changed.")


def measure(root, chosen) -> list[float]:
    """µm per mm of the chosen panels in *root* (the saved file, read again)."""
    layout = _Layout(root)
    layout.lay_out()
    by_place = {(tuple(p.group_path), p.index): s for p, s in zip(list_panels(root), layout.shapes)}
    return [c.um * float(by_place[(tuple(c.panel.group_path), c.panel.index)].scale) / MM_PER_PT for c in chosen]


def hidden_annotations(c) -> int:
    """How many drawings and free texts of a panel were inside its view and now are not."""
    from .mcp_tools.core import _child_text
    from .mcp_tools.structure import _anchor
    annots = c.panel.element.find("annotations")
    if annots is None or c.crop() == c.crop0:
        return 0
    size = c.shape.get_raw_size()
    before, after = (View(size, getattr(c.shape, "theta", 0), crop) for crop in (c.crop0, c.crop()))
    n = 0
    for a in annots:
        placed = str(_child_text(a, "placement") or "").strip("'\" ").lower()
        if a.tag in ("Image2D", "ScaleBar") or placed not in ("", "none", "free"):
            continue                       # pinned to a corner: moves with the view
        x, y = before.to_shown(*_anchor(a))

        def inside(v):
            return v.left <= x <= v.right and v.top <= y <= v.bottom
        n += inside(before) and not inside(after)
    return n


def bar_too_long(c) -> bool:
    """The panel's scale bar is longer than what the panel shows now."""
    from .mcp_tools.core import _find_scale_bar, _scalebar_info
    bar = _find_scale_bar(c.panel.element)
    try:
        length = float(_scalebar_info(bar)["bar_width_in_units"]) if bar is not None else 0.0
    except (TypeError, ValueError):
        return False
    return length > 0.95 * c.um * c.shown()[0]


def describe(c) -> str:
    """'panel B (b.tif): cropped, centred, from 512 x 512 to 128 x 128 px ...'"""
    w, h = c.shown()
    seen = f"shows {w * c.um:.4g} x {h * c.um:.4g} µm"
    if (w, h) == (c.w0, c.h0):
        return f"{c.panel.name}: not cropped, {seen}"
    gone = 100 * (1 - w * h / (c.w0 * c.h0))
    return (f"{c.panel.name}: cropped, centred, from {c.w0:g} x {c.h0:g} to {w:g} x {h:g} px "
            f"({gone:.0f} % of what it showed is hidden), {seen}")
