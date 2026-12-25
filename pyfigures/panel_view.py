"""The image panels of a figure file, and where things are on them as they are shown.

Shared by the same-scale, time-stamp and blot-label tools: naming panels the way the
reader does (their letter), turning a point of the picture as shown (turned, cropped)
into the image pixels annotations are stored in and back, and choosing black or white
for a text from the pixels under it.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass


@dataclass
class Panel:
    """One image panel of a figure file."""
    element: object        # its <Image2D>
    group_path: list       # [] on the free canvas
    index: int             # among the images of its group
    letter: str
    file: str
    number: int            # 1, 2, 3... in reading order

    @property
    def name(self) -> str:
        where = f"panel {self.letter}" if self.letter else f"panel #{self.number}"
        return f"{where} ({self.file})" if self.file else where


def list_panels(root) -> list[Panel]:
    """Every layout panel that is not a text, in reading order (insets excluded)."""
    from .mcp_tools.core import _child_text, _decode, _first_filename, _html_to_plain
    found = []

    def letter_of(img):
        for ta in img.findall("annotations/TAText2D"):
            if (ta.findtext("is_letter") or "") in ("True", "b'True'"):
                return _html_to_plain(str(_decode(ta.findtext("text")) or "")).strip()
        return ""

    def walk(container, path):
        groups = images = 0
        for child in container:
            if child.tag == "Group":
                content = child.find("content")
                if content is not None:
                    walk(content, path + [groups])
                groups += 1
            elif child.tag == "Image2D":
                if str(_child_text(child, "isText")) != "True":
                    file = os.path.basename(_first_filename(child) or "")
                    found.append(Panel(child, path, images, letter_of(child), file, len(found) + 1))
                images += 1
    walk(root, [])
    return found


def pick_panels(root, wanted) -> tuple[list[Panel], str]:
    """(panels, error) named by *wanted*: letters ("B"), "#3" (the third panel in reading
    order) or [group..., image index] paths."""
    every = list_panels(root)
    if isinstance(wanted, str):
        wanted = [wanted]
    out = []
    for ref in wanted:
        if isinstance(ref, (list, tuple)):
            hits = [p for p in every if p.group_path + [p.index] == [int(v) for v in ref]]
        elif str(ref).strip().startswith("#"):
            hits = [p for p in every if f"#{p.number}" == str(ref).strip()]
        else:
            hits = [p for p in every if p.letter and p.letter.lower() == str(ref).strip().lower()]
        if len(hits) != 1:
            letters = ", ".join(p.letter or f"#{p.number}" for p in every) or "none"
            problem = "several panels have the letter" if hits else "there is no panel"
            return [], (f"{problem} {ref!r}. The panels are: {letters}. Name a panel by its letter, \"#3\" "
                        "(the third one) or [group, image index]. Nothing was changed.")
        if hits[0] not in out:
            out.append(hits[0])
    return out, ""


class View:
    """Geometry of a panel as it is shown.

    Shown pixels: those of the image once turned, before its crop. Without a rotation
    they are the image's own pixels. Annotations are stored in the image's own pixels."""

    def __init__(self, size, theta=0.0, crop=(0, 0, 0, 0), scale=1.0):
        from .mcp_tools.core import _rotated_size
        self.w, self.h = float(size[0]), float(size[1])
        self.theta = float(theta or 0)
        self.full_w, self.full_h = self.w, self.h
        if self.theta:
            # rounded up as rotate_image does
            self.full_w, self.full_h = (max(1, math.ceil(v - 1e-6))
                                        for v in _rotated_size(self.w, self.h, self.theta))
        self.left, right, self.top, bottom = (float(v or 0) for v in crop)
        self.right, self.bottom = self.full_w - right, self.full_h - bottom
        self.scale = float(scale or 1)        # image pixels per point on the page

    @classmethod
    def of(cls, img) -> "View | None":
        """The view of an <Image2D> element, None when its size is unknown."""
        from .mcp_tools.annotations import _panel_raw_size
        from .mcp_tools.core import _child_text

        def num(name, default=0.0):
            try:
                return float(_child_text(img, name) or default)
            except (TypeError, ValueError):
                return default
        size = _panel_raw_size(img)
        if not size:
            return None
        return cls(size, num("theta"), [num("crop_" + s) for s in ("left", "right", "top", "bottom")],
                   num("scale", 1.0))

    def to_image(self, x, y) -> tuple[float, float]:
        """Shown pixel -> image pixel."""
        a = math.radians(-self.theta)
        dx, dy = x - self.full_w / 2, y - self.full_h / 2
        return (dx * math.cos(a) - dy * math.sin(a) + self.w / 2,
                dx * math.sin(a) + dy * math.cos(a) + self.h / 2)

    def to_shown(self, x, y) -> tuple[float, float]:
        """Image pixel -> shown pixel."""
        a = math.radians(self.theta)
        dx, dy = x - self.w / 2, y - self.h / 2
        return (dx * math.cos(a) - dy * math.sin(a) + self.full_w / 2,
                dx * math.sin(a) + dy * math.cos(a) + self.full_h / 2)

    def corner_box(self, corner) -> tuple[float, float, float, float]:
        """(x0, y0, x1, y1) where a short corner label sits, in shown pixels."""
        w, h = 0.25 * (self.right - self.left), 0.15 * (self.bottom - self.top)
        x0 = self.left if "left" in corner else self.right - w
        y0 = self.top if "top" in corner else self.bottom - h
        return x0, y0, x0 + w, y0 + h


def panel_pixels(img):
    """The displayed pixels (h, w, 3) of an <Image2D> element: its frame, LUTs, contrast
    and flips, not turned nor cropped. None for a panel drawn by a script (never run just
    for this) or an unreadable file."""
    from .mcp_tools.core import _child_text, _ensure_qapp
    if _child_text(img, "custom_loading_script") not in (None, "", "None"):
        return None
    try:
        from batoolset.serializations.tools import create_object, element_to_dict
        from batoolset.settings.global_settings import set_UI
        set_UI()
        _ensure_qapp()
        from .panel_source_preview import panel_rgb
        props = element_to_dict(img)
        return panel_rgb(create_object("Image2D", props.get("Image2D", props)))
    except Exception:
        return None


def brightness(pixels, view: View, boxes) -> float | None:
    """Mean brightness (0 dark ... 1 bright) of *boxes* (shown pixels) as they are seen;
    outside the turned image is the white page."""
    import numpy as np
    if pixels is None or not boxes:
        return None
    luma = pixels[..., :3] @ np.array([0.2126, 0.7152, 0.0722]) / 255.0
    h, w = luma.shape
    values = []
    for x0, y0, x1, y1 in boxes:
        for u in np.linspace(0.05, 0.95, 16):
            for v in np.linspace(0.05, 0.95, 12):
                x, y = view.to_image(x0 + u * (x1 - x0), y0 + v * (y1 - y0))
                inside = 0 <= x < view.w and 0 <= y < view.h
                values.append(luma[min(h - 1, int(y * h / view.h)), min(w - 1, int(x * w / view.w))]
                              if inside else 1.0)
    return float(np.mean(values))


def text_html(text: str, color: int, font_pt: float | None, family: str | None) -> str:
    """A plain (never bold) label. Text that is already HTML keeps its own marks."""
    from .mcp_tools.core import _escape_if_plain
    css = f"color:#{int(color) & 0xFFFFFF:06x}; font-weight:400;"
    if font_pt:
        css = f"font-size:{font_pt:g}pt; " + css
    if family:
        css = f"font-family:'{family}'; " + css
    return f'<span style="{css}">{_escape_if_plain(str(text))}</span>'


def mark(element, name: str) -> None:
    """Remember what an annotation is for (kept by save, open and undo), so that asking
    again replaces it instead of drawing a second one over it."""
    from .mcp_tools.core import _encode_str, _set_child_text
    _set_child_text(element, "link_id", _encode_str(name))


def marked(annots, name: str) -> list:
    """The annotations of an <annotations> element marked *name*."""
    from .mcp_tools.core import _child_text
    return [a for a in list(annots) if str(_child_text(a, "link_id") or "").split("|")[0] == name]
