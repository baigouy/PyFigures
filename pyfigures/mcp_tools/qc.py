"""PyFigures MCP tools — Journal QC: resolution, scale consistency, minimum font size, journal compliance and guidelines.

Split out of pyfigures/mcp_server.py (which re-exports every name and
remains the server entry point: ``python -m pyfigures.mcp_server``).
"""
from __future__ import annotations

import fnmatch
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from html import unescape
from pathlib import Path
from textwrap import indent
from mcp.server.fastmcp import FastMCP, Image
from .app import (
    mcp,
)
from .core import (
    _child_text,
    _decode,
    _encode_str,
    _figure_height_mm,
    _file_pixel_size,
    _find_scale_bar,
    _journal_max_height,
    _journal_text_rules,
    _raw_size_from_file,
    _rotated_size,
    _stored_target,
    _load,
    _load_objects_lazy,
    _resolve_target_mm,
    _resolve_target_for,
    _save,
    _set_child_text,
    _top_groups,
)
from .structure import (
    add_corner_labels,
    resize_figure,
)
from .annotations import (
    set_figure_properties,
)
from .overlays import (
    set_scale_bar_all,
)

def _is_raster_panel(img) -> bool:
    """A panel made of pixels (it has a print resolution and a pixel scale):
    not text, not an SVG/PDF, and not a data plot / colour bar, which are drawn
    as vectors (a box plot was rated at ~70 DPI and models then blamed the plot).
    Image-like script panels (channel merges) mark themselves as images."""
    if getattr(img, "isText", False):
        return False
    fn = img.filename
    if isinstance(fn, str) and fn.lower().endswith((".svg", ".pdf")):
        return False
    script = getattr(img, "custom_loading_script", None)
    if not fn and not script and getattr(img, "img", None) is None:
        return False                    # empty placeholder (pads a grid / montage row)
    if isinstance(script, str) and ("staplot" in script or "ColorbarBase(" in script) \
            and "_pyfigures_image_panel" not in script:
        return False
    return True


def _where(img, loc):
    """'panel B (group 0, img 1)': the letter the reader sees, then where
    the MCP tools find it; just *loc* for a panel without a letter."""
    for a in getattr(img, "annotations", None) or []:
        if getattr(a, "is_letter", False):
            try:
                letter = a.getPlainText().strip()
            except Exception:
                letter = ""
            if letter:
                return f"panel {letter} ({loc})"
    return loc


def _cut_off_labels(pyf_path: str) -> list[str]:
    """Side labels and label-row cells whose text is longer than the space the
    layout gives them: the drawing clips them ('Treated with a long name' in a
    row 87 pt tall printed as 'ed with a long n'). Both lengths are canvas pt."""
    objects, Group, Image2D = _load_objects_lazy(pyf_path)
    cut = []

    def walk(o):
        if isinstance(o, Group):
            for c in getattr(o, "content", None) or []:
                walk(c)
            return
        if not (isinstance(o, Image2D) and o.isText):
            return
        box = o.getRect(all=True)
        for a in o.annotations or []:
            if not hasattr(a, "getPlainText"):
                continue
            text = a.getRect(all=True)      # rotated for vertical text
            over_w = text.width() - box.width()
            over_h = text.height() - box.height()
            if over_w > 1 or over_h > 1:
                need, have = ((text.height(), box.height()) if over_h > over_w
                              else (text.width(), box.width()))
                cut.append(f"{a.getPlainText()!r} needs {need / 72 * 25.4:.0f} mm but has "
                           f"{have / 72 * 25.4:.0f} mm")

    for o in objects:
        walk(o)
    return cut


def _panel_resolutions(pyf_path: str, target_mm: float) -> list[dict]:
    """Return one dict per raster panel describing its effective print resolution
    if the figure were printed *target_mm* wide. Vector (svg) and text panels are
    skipped. Fields: label, filename, raw_w, raw_h (source px), shown_w, shown_h (the part
    shown), display_w, physical_mm, dpi."""
    objects, Group, Image2D = _load_objects_lazy(pyf_path)

    def _imgs_in(group):
        out = []
        for c in getattr(group, "content", []):
            if isinstance(c, Image2D):
                out.append(c)
            elif isinstance(c, Group):
                out.extend(_imgs_in(c))
        return out

    _is_real_raster = _is_raster_panel

    def _one(img, denom_w, letter):
        raw, shown = _source_and_shown_px(img)
        raw_w, raw_h = raw or (None, None)
        shown_w, shown_h = shown or (None, None)
        disp = img.width(all=True)
        frac = (disp / denom_w) if denom_w else 0.0
        phys_mm = frac * target_mm
        dpi = (shown_w / (phys_mm / 25.4)) if (shown_w and phys_mm > 0) else None
        return {
            "label": letter,
            "filename": os.path.basename(str(img.filename)) if img.filename else "(in-memory)",
            "raw_w": raw_w, "raw_h": raw_h, "shown_w": shown_w, "shown_h": shown_h,
            "display_w": round(disp, 1),
            "physical_mm": round(phys_mm, 2),
            "dpi": round(dpi) if dpi else None,
        }

    results: list[dict] = []
    top_groups = [o for o in objects if isinstance(o, Group)]
    free_imgs = [o for o in objects if isinstance(o, Image2D)]

    for gi, grp in enumerate(top_groups):
        denom = grp.width(all=True)
        for ii, img in enumerate(_imgs_in(grp)):
            if not _is_real_raster(img):
                continue
            results.append(_one(img, denom, _where(img, f"group {gi}, img {ii}")))

    if free_imgs:
        canvas_w = max((im.x() + im.width(all=True)) for im in free_imgs)
        for ii, img in enumerate(free_imgs):
            if not _is_real_raster(img):
                continue
            results.append(_one(img, canvas_w, _where(img, f"canvas img {ii}")))

    return results


def _micrographs_without_bar(root) -> tuple[list, int]:
    """(panel elements still needing a scale bar, number of micrographs).

    Micrographs are real image panels: not text labels, not inset images, not
    scripted panels (data plots, colour bars, equations). The panels of one
    montage / channel split are ONE micrograph — the usual convention is one bar
    per series (on its last panel), which the recipes and tools follow; counting
    each panel reported such figures as missing most of their bars. A series
    without any bar is reported by its last panel."""
    from .stacks import SERIES_MARK
    from .core import _iter_panel_elements
    parent = {c: p for p in root.iter() for c in p}
    units: dict = {}
    from .core import _is_empty_placeholder
    for img in _iter_panel_elements(root):
        if _child_text(img, "isText") is not False or _is_empty_placeholder(img):
            continue
        script = _child_text(img, "custom_loading_script")
        if isinstance(script, str) and script not in ("", "None"):
            continue
        comment = str(_decode(img.findtext("user_comments")) or "")
        key = parent.get(img) if comment.startswith(SERIES_MARK) else img
        has_bar, _ = units.get(key, (False, None))
        units[key] = (has_bar or _find_scale_bar(img) is not None, img)
    return [img for has_bar, img in units.values() if not has_bar], len(units)


def _scale_bar_coverage(root) -> tuple[int, int]:
    """(micrographs with a scale bar, micrographs) for the scale-bar rule."""
    missing, n = _micrographs_without_bar(root)
    return n - len(missing), n


@mcp.tool()
def check_resolution(
    pyf_path: str,
    min_dpi: int = 300,
    journal: str | None = None,
    column: str = "single",
    width_mm: float | None = None,
    width_cm: float | None = None,
    width_in: float | None = None,
) -> str:
    """Report the effective print resolution of every raster panel *if the figure
    were printed at the target physical width*, and flag panels below *min_dpi*.

    A panel's effective DPI = (its source pixels shown, crop removed) / (its printed width in inches).
    Panels scaled up to fill space lose resolution; this catches the ones that
    would look soft or pixelated at the journal's column width. Vector (SVG) and
    text-label panels are ignored (resolution-independent).

    Specify the target width via *journal*+*column* (e.g. journal="nature",
    column="double") or explicit *width_mm* / *width_cm* / *width_in*.
    Typical requirements: 300 DPI (photographic/halftone), 600 DPI (line art).

    Example::

        check_resolution("fig.pyf", min_dpi=300, journal="nature", column="single")
    """
    try:
        target_mm, src = _resolve_target_for(pyf_path, journal, column, width_mm, width_cm, width_in)
    except ValueError as e:
        return f"ERROR: {e}"
    try:
        panels = _panel_resolutions(pyf_path, target_mm)
    except Exception as e:
        return f"ERROR: could not analyse resolution — {e}"
    if not panels:
        return f"No raster panels found to check (target {src})."

    lines = [f"Resolution check at {src} (min {min_dpi} DPI):"]
    n_bad = 0
    for p in panels:
        if p["dpi"] is None:
            flag, note = "?", "unknown source size"
        elif p["dpi"] < min_dpi:
            flag, note = "FAIL", f"{p['dpi']} DPI — needs a smaller display size or a higher-res source"
            n_bad += 1
        else:
            flag, note = "ok", f"{p['dpi']} DPI"
        lines.append(
            f"  [{flag}] {p['label']} ({p['filename']}): "
            f"{p['raw_w']}x{p['raw_h']} px"
            + (f" ({p['shown_w']}x{p['shown_h']} px shown)"
               if p["shown_w"] and (p["shown_w"], p["shown_h"]) != (p["raw_w"], p["raw_h"]) else "")
            + f" -> {p['physical_mm']}mm wide -> {note}"
        )
    lines.append("")
    lines.append(
        f"Summary: {len(panels) - n_bad}/{len(panels)} panel(s) meet {min_dpi} DPI."
        if n_bad == 0 else
        f"Summary: {n_bad}/{len(panels)} panel(s) BELOW {min_dpi} DPI — show them "
        f"smaller (e.g. more panels per row or a narrower figure) or use a "
        f"higher-resolution source. Do not upsample the image: it adds no detail."
    )
    return "\n".join(lines)


def _raw_width_from_file(filename) -> int | None:
    """Read an image's source-pixel width from its file header without decoding
    the pixels. Returns None for non-file / unreadable / multi-series formats."""
    size = _raw_size_from_file(filename)
    return int(size[0]) if size else None


def _source_and_shown_px(img) -> tuple:
    """((width, height) of the source, (width, height) of what the panel shows of it:
    rotated, crop removed) in image pixels, each None when unknown. A cropped panel is
    magnified more than its whole image: its print resolution and scale follow the part
    shown."""
    # the file header first: get_raw_size() can be a 512 px placeholder in lazy mode
    raw = _raw_size_from_file(img.filename if isinstance(img.filename, str) else None)
    if raw is None:
        try:
            raw = img.get_raw_size()
        except Exception:
            raw = None
    if not raw or not raw[0] or not raw[1]:
        return None, None

    def _num(name):
        try:
            return max(0.0, float(getattr(img, name, 0) or 0))
        except (TypeError, ValueError):
            return 0.0
    try:
        theta = float(getattr(img, "theta", 0) or 0)
    except (TypeError, ValueError):
        theta = 0.0
    w, h = _rotated_size(raw[0], raw[1], theta)
    w = round(w - _num("crop_left") - _num("crop_right"))
    h = round(h - _num("crop_top") - _num("crop_bottom"))
    return tuple(raw), ((w, h) if w > 0 and h > 0 else None)


def _scale_consistency_panels(pyf_path: str) -> list[dict]:
    """One dict per raster panel describing its *displayed* physical scale — the
    physical length one on-figure pixel represents. Two panels are visually
    comparable (a 10 µm feature looks the same size in both) only when this
    matches. Fields: label, filename, px_to_unit (µm per source px), shown_w (source px
    shown, crop removed),
    display_w, displayed_scale (µm per figure px, or None if px_to_unit unset)."""
    objects, Group, Image2D = _load_objects_lazy(pyf_path)

    def _imgs_in(group):
        out = []
        for c in getattr(group, "content", []):
            if isinstance(c, Image2D):
                out.append(c)
            elif isinstance(c, Group):
                out.extend(_imgs_in(c))
        return out

    _is_real_raster = _is_raster_panel

    def _one(img, letter):
        _raw, shown = _source_and_shown_px(img)
        shown_w = shown[0] if shown else None
        disp = img.width(all=True)
        try:
            px_to_unit = float(getattr(img, "px_to_unit_conversion_factor", 0) or 0)
        except (TypeError, ValueError):
            px_to_unit = 0.0
        if not px_to_unit > 0:                      # not set in the figure: the one the file records
            px_to_unit = _file_pixel_size(img.filename) or 0.0
        scale = None
        if px_to_unit > 0 and shown_w and disp:
            scale = px_to_unit * shown_w / disp     # µm per on-figure pixel
        return {
            "label": letter,
            "filename": os.path.basename(str(img.filename)) if img.filename else "(in-memory)",
            "px_to_unit": px_to_unit or None,
            "shown_w": shown_w,
            "display_w": round(disp, 1) if disp else None,
            "displayed_scale": scale,
        }

    results: list[dict] = []
    top_groups = [o for o in objects if isinstance(o, Group)]
    free_imgs = [o for o in objects if isinstance(o, Image2D)]
    for gi, grp in enumerate(top_groups):
        for ii, img in enumerate(_imgs_in(grp)):
            if _is_real_raster(img):
                results.append(_one(img, _where(img, f"group {gi}, img {ii}")))
    for ii, img in enumerate(free_imgs):
        if _is_real_raster(img):
            results.append(_one(img, _where(img, f"canvas img {ii}")))
    return results


@mcp.tool()
def check_scale_consistency(pyf_path: str, tolerance: float = 0.05) -> str:
    """Flag panels whose **displayed physical scale is inconsistent** — a subtle
    integrity issue where micrographs placed side by side can't honestly be
    compared by eye because a given physical length occupies a different number
    of on-figure pixels in each.

    For every raster panel with a pixel size (``px_to_unit_conversion_factor``, else
    the one its file records) this computes the displayed scale =
    ``px_to_unit x source_pixels_shown / on-figure_width`` (crop removed; physical units
    per on-figure pixel), takes the median as the reference, and flags any panel deviating by
    more than *tolerance* (fractional, default 0.05 = 5 %). For each flagged panel
    it reports the on-figure width it *would* need to match the reference.

    Also lists panels with **no pixel size** (can't be checked — set one with
    set_scale_bar's px_to_unit or configure_image). Assumes all panels use the
    same physical unit (e.g. µm). This reports; it does not modify the figure.

    Example::

        check_scale_consistency("fig.pyf", tolerance=0.05)
    """
    if tolerance < 0:
        return "ERROR: tolerance must be >= 0."
    try:
        panels = _scale_consistency_panels(pyf_path)
    except Exception as e:
        return f"ERROR: could not analyse scale consistency — {e}"
    if not panels:
        return json.dumps({"panels_total": 0, "inconsistent_count": 0,
                           "summary": "No raster panels found to check."}, indent=2)

    scaled = [p for p in panels if p["displayed_scale"]]
    missing = [p for p in panels if not p["displayed_scale"]]

    result: dict = {
        "panels_total": len(panels),
        "panels_with_scale": len(scaled),
        "panels_without_scale": len(missing),
        "tolerance": tolerance,
    }
    if not scaled:
        result["reference_scale"] = None
        result["note"] = ("No panel has a pixel size set, so scale consistency "
                          "cannot be checked. Set px_to_unit via set_scale_bar or "
                          "configure_image.")
        result["inconsistent_count"] = 0
        result["summary"] = result["note"]
        result["missing_scale"] = [p["label"] for p in missing]
        return json.dumps(result, ensure_ascii=False, indent=2)

    values = sorted(p["displayed_scale"] for p in scaled)
    n = len(values)
    ref = values[n // 2] if n % 2 else 0.5 * (values[n // 2 - 1] + values[n // 2])
    result["reference_scale"] = ref
    result["reference_scale_note"] = "median physical units per on-figure pixel"

    reports = []
    n_bad = 0
    for p in scaled:
        dev = abs(p["displayed_scale"] / ref - 1.0) if ref else 0.0
        consistent = dev <= tolerance
        if not consistent:
            n_bad += 1
        entry = {
            "label": p["label"],
            "filename": p["filename"],
            "px_to_unit": round(p["px_to_unit"], 6),
            "displayed_scale": round(p["displayed_scale"], 6),
            "deviation_pct": round(dev * 100, 1),
            "consistent": consistent,
        }
        if not consistent and p["shown_w"]:
            entry["recommended_display_w"] = round(p["px_to_unit"] * p["shown_w"] / ref, 1)
        reports.append(entry)

    result["panels"] = reports
    result["missing_scale"] = [{"label": p["label"], "filename": p["filename"]}
                               for p in missing]
    result["inconsistent_count"] = n_bad
    if n_bad:
        result["summary"] = (f"{n_bad}/{len(scaled)} panel(s) deviate from the reference "
                             f"displayed scale by more than {tolerance*100:g}% — features "
                             f"cannot be compared by eye across panels. match_physical_scale "
                             f"(GUI: Annotations → Same scale for panels…) shows them at one scale, "
                             f"or note the different magnifications explicitly.")
    else:
        result["summary"] = (f"All {len(scaled)} scaled panel(s) share a consistent "
                             f"displayed scale (within {tolerance*100:g}%).")
    if missing:
        result["summary"] += (f" {len(missing)} panel(s) have no pixel size set and "
                              f"were not checked.")
    return json.dumps(result, ensure_ascii=False, indent=2)


_CSS = re.compile(r"(font-family|font-size|font-weight|font-style|text-decoration)\s*:\s*([^;\"]+)")


def _html_text_style(html: str) -> dict | None:
    """The look of the text a Qt rich-text string shows: font family, size (pt),
    bold, italic, underline; the body style overridden by its first span that holds
    text. None when it shows no text."""
    if not html:
        return None
    plain = re.sub(r"<[^>]+>", "", re.sub(r"<head>.*?</head>", "", html, flags=re.S)).strip()
    if not plain:
        return None
    style: dict = {}

    def take(css):
        for key, value in _CSS.findall(css or ""):
            value = value.strip().strip("'\"")
            if key == "font-family":
                style["font"] = value.split(",")[0].strip().strip("'\"")
            elif key == "font-size" and value.endswith("pt"):
                try:
                    style["size"] = float(value[:-2])
                except ValueError:
                    pass
            elif key == "font-weight":
                style["bold"] = value in ("bold", "bolder") or (value.isdigit() and int(value) >= 600)
            elif key == "font-style":
                style["italic"] = value in ("italic", "oblique")
            elif key == "text-decoration":
                style["underline"] = "underline" in value
    body = re.search(r"<body[^>]*style=\"([^\"]*)\"", html)
    take(body.group(1) if body else "")
    for css, inner in re.findall(r"<span[^>]*style=\"([^\"]*)\"[^>]*>(.*?)</span>", html, flags=re.S):
        if re.sub(r"<[^>]+>", "", inner).strip():
            take(css)
            break
    for flag in ("bold", "italic", "underline"):
        style.setdefault(flag, False)
    return style


def _html_text_sizes(html: str) -> set:
    """Every font size (pt) in which a rich text shows some text; None for a part without one."""
    sizes, stack = set(), [None]
    for tag, text in re.findall(r"(<[^>]+>)|([^<]+)", re.sub(r"<head>.*?</head>", "", html, flags=re.S)):
        if text:
            if unescape(text).strip():
                sizes.add(stack[-1])
        elif tag.startswith("</"):
            if len(stack) > 1:
                stack.pop()
        elif not tag.endswith("/>") and not re.match(r"<(br|img|hr|meta|!)", tag, re.I):
            m = re.search(r"font-size:\s*([\d.]+)pt", tag)
            stack.append(float(m[1]) if m else stack[-1])
    return sizes


def _figure_texts(root) -> list[dict]:
    """Every text a reader sees: panel letters, scale-bar labels and the other texts,
    with their style and where they are."""
    parent = {c: p for p in root.iter() for c in p}
    out = []
    panel_no = 0
    letter_of = {}
    for img in root.iter("Image2D"):
        ann = img.find("annotations")
        if ann is None or parent.get(img) is not None and parent[img].tag == "annotations":
            continue                                 # an inset: no texts of its own
        panel_no += 1
        name = f"#{panel_no}"
        for ta in ann.findall("TAText2D"):
            if (ta.findtext("is_letter") or "") == "True":
                letter = re.sub(r"<[^>]+>", "", re.sub(r"<head>.*?</head>", "",
                                _decode(ta.findtext("text") or ""), flags=re.S)).strip()
                if letter:
                    name = letter
                    break
        letter_of[img] = name
    for el in root.iter():
        if el.tag not in ("TAText2D", "ScaleBar"):
            continue
        html = _decode(el.findtext("legend" if el.tag == "ScaleBar" else "text") or "")
        style = _html_text_style(html)
        if style is None:
            continue
        holder = parent.get(parent.get(el)) if parent.get(el) is not None and parent[el].tag == "annotations" else None
        where = f"panel {letter_of[holder]}" if holder in letter_of else "figure"
        fill = (el.findtext("fill_color") or "").strip().strip('"')
        style["box"] = None if fill in ("", "None") else fill
        own_size = False
        if el.tag == "ScaleBar":
            role = "scale-bar labels"
        elif (el.findtext("is_letter") or "") == "True":
            role = "panel letters"
            # the letter's own settings (chat / MCP) are drawn over its stored text
            try:
                policy = json.loads(_decode(holder.findtext("live_letter_policy") or "") or "{}") if holder is not None else {}
            except ValueError:
                policy = {}
            effective = {**(policy.get("base") or {}), **{k: v for k, v in policy.items() if k != "base"}}
            for key, ours in (("font_family", "font"), ("font_size", "size"), ("bold", "bold"),
                              ("italic", "italic"), ("underline", "underline"), ("background", "box")):
                if key in effective:
                    style[ours] = effective[key]
            own_size = bool(effective.get("font_size"))
        else:
            role = "other texts"
        text = unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<head>.*?</head>", "", html, flags=re.S)))
        text = re.sub(r"\s+", " ", text).strip()
        # every size the text is drawn in ("7 pt ab, 20 pt HUGE" read as 7 pt)
        sizes = [style["size"]] if own_size else sorted(_html_text_sizes(html), key=lambda s: s or 0)
        out.append(dict(role=role, where=where, text=text[:30], sizes=sizes or [None], **style))
    # one letter per row: drawn in the figure font, not stored as texts
    from .annotations import row_letters_of
    font_el = root.find("SerializableQFont")
    for i, (letter, _row) in enumerate(row_letters_of(root)):
        font = {k: _child_text(font_el, k) if font_el is not None else None
                for k in ("family", "size", "style", "italic", "background")}
        size = float(font["size"] or 12)
        out.append(dict(role="panel letters", where=f"row {i + 1}", text=letter, sizes=[size], size=size,
                        font=font["family"] or "Arial", italic=font["italic"] is True, underline=False,
                        bold=str(font["style"]).isdigit() and int(font["style"]) >= 600, box=font["background"]))
    return out


_GENERIC_FONTS = {"sans serif", "sans-serif", "ms shell dlg", "ms shell dlg 2", "helvetica", "system-ui", ""}


def _drawn_family(family):
    """The family compared across texts: None for Qt's generic default name ("Sans
    Serif", "MS Shell Dlg 2"), which the scale-bar labels of a saved figure carry when
    no font was chosen for them; which font it is drawn with depends on the computer."""
    if family is None or family.strip().lower() in _GENERIC_FONTS:
        return None
    return family


@mcp.tool()
def check_text_consistency(pyf_path: str) -> str:
    """Check that the texts of the figure look consistent: every panel letter in one
    font, size and weight, every scale-bar label alike, the other texts (labels,
    titles, captions on the figure) alike, and one font family for every text other
    than the letters (the letters may have their own font).
    A letter or label that differs (one bold letter, one scale bar in another size) is
    named, with the style most others have. Read-only; fix with edit_panel_letters
    (letters), set_scale_bar_all (scale bars) or restyle_texts (other texts).
    Sizes may differ between kinds (letters larger than scale-bar labels); that is
    only reported, not flagged. Returns JSON (summary, kinds, issues)."""
    try:
        _, root = _load(pyf_path)
    except Exception as e:
        return f"ERROR: could not read {pyf_path}: {e}"
    texts = _figure_texts(root)
    if not texts:
        return json.dumps({"summary": "No text in the figure.", "issues": [], "consistent": True})
    names = {"font": "font", "size": "size", "bold": "bold", "italic": "italic", "underline": "underline",
             "box": "background box"}
    kinds, issues = {}, []
    for role in ("panel letters", "scale-bar labels", "other texts"):
        items = [t for t in texts if t["role"] == role]
        if not items:
            continue
        common = {}
        for key in names:
            values = [t.get(key) for t in items]
            most = max(set(map(repr, values)), key=lambda v: sum(repr(x) == v for x in values))
            common[key] = next(v for v in values if repr(v) == most)
            if role == "other texts" and key == "size":
                continue                             # titles and small labels differ on purpose
            odd = [t for t in items if repr(t.get(key)) != most]
            if odd:
                issues.append({"kind": role, "property": key, "most_have": common[key],
                               "differ": [f"{t['where']} ('{t['text']}'): {t.get(key)}" for t in odd]})
        kinds[role] = {"count": len(items), "style": common}
    # the letters have their font; every other text (scale-bar labels, legends, labels)
    # shares one, which may differ from the letters' (user, 2026-11-12)
    rest = [t for t in texts if t["role"] != "panel letters"]
    families = sorted({_drawn_family(t.get("font")) for t in rest if t.get("font")} - {None})
    if len(families) > 1:
        uses = {f: sorted({t["role"] for t in rest if _drawn_family(t.get("font")) == f}) for f in families}
        issues.append({"kind": "texts other than letters", "property": "font",
                       "differ": [f"{f}: {', '.join(r)}" for f, r in uses.items()]})
    unnamed = [t for t in rest if t.get("font") and _drawn_family(t.get("font")) is None]
    if families and unnamed:
        # beside texts in a named font, those with none of their own are drawn in each computer's
        # default sans-serif: "consistent ... in Arial" was said of a figure where 8 channel
        # names had no font (MCP check 2026-11-21)
        issues.append({"kind": "texts other than letters", "property": "font", "most_have": families[0],
                       "differ": [f"{t['where']} ('{t['text']}'): no font of its own ({t.get('font')}), drawn "
                                  f"in the computer's default" for t in unnamed],
                       "fix": f"restyle_texts with font_family={families[0]!r}"})
    if issues:
        summary = (f"{len(issues)} inconsistenc{'y' if len(issues) == 1 else 'ies'}: " +
                   "; ".join(f"{i['kind']}: {names.get(i['property'], i['property'])} ({len(i['differ'])} differ)"
                             for i in issues) +
                   ". In a figure the letters should all look alike, and so should the scale-bar labels and the "
                   "other texts, which share one font (the letters may have their own).")
    else:
        summary = ("Texts are consistent: " + ", ".join(f"{k} ({v['count']})" for k, v in kinds.items()) +
                   (f"; texts other than letters in {families[0]}." if families else "."))
    return json.dumps({"summary": summary, "consistent": not issues, "kinds": kinds, "issues": issues},
                      ensure_ascii=False, indent=2)


def _bump_font_size_in_html(html: str, min_pt: float) -> tuple[str, int]:
    """Raise every 'font-size:Npt' below *min_pt* in a Qt rich-text string to
    *min_pt*. Returns (new_html, number_bumped)."""
    n = 0

    def _repl(m):
        nonlocal n
        val = float(m.group(1))
        if val < min_pt:
            n += 1
            return f"font-size:{int(min_pt) if float(min_pt).is_integer() else min_pt}pt"
        return m.group(0)

    return re.sub(r"font-size:\s*([\d.]+)pt", _repl, html), n


def _is_letter_text(t: dict) -> bool:
    """The texts marked as panel letters, the ones the tools restyle (a one-letter label
    such as "β" was judged as one but never changed)."""
    return t["role"] == "panel letters"


_UNSIZED_PT = 9.0        # a text saved without a size is drawn at the computer's default, 9 pt


def _sizes_of(t: dict) -> list[float]:
    return sorted({s or _UNSIZED_PT for s in t["sizes"]})


def _cased(text: str, case: str) -> str:
    """*text* in 'upper' or 'lower' case; a character with no one-character form ("ß") is kept."""
    return "".join(new if len(new := getattr(c, case)()) == 1 else c for c in text)


def _page_plots(root):
    """The plots drawn with their text at a size on the page; an image has the same
    fields, unused."""
    return [img for img in root.iter("Image2D") if img.findtext("publication_font_on_page") == "True"]


def _journal_text_results(root, rules: dict) -> list[tuple[str, bool, str]]:
    """The compliance lines for what the journal asks of the text (_JOURNAL_TEXT)."""
    from .core import _font_report
    from .content import text_parts_of
    out = []
    texts = _figure_texts(root)
    letters = [t for t in texts if _is_letter_text(t)]
    sizes = [(s, f"{t['where']} {t['text']!r}") for t in texts if not _is_letter_text(t) for s in _sizes_of(t)]
    for img in _page_plots(root):
        value = _child_text(img, "publication_font_size")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            sizes.append((float(value), "a plot"))
        sizes += [(float(s["pt"]), f"a plot's {p}") for p, s in text_parts_of(img).items() if s.get("pt")]
    low, high = rules.get("text") or (None, None)
    if sizes and high:
        over = sorted({f"{w} {s:g}pt" for s, w in sizes if s > high})
        out.append(("largest text", not over,
                    f"largest text {max(s for s, _ in sizes):g}pt vs max {high:g}pt (panel letters apart)"
                    + (": " + "; ".join(over[:4]) if over else "")))
    if sizes and low:
        under = sorted({f"{w} {s:g}pt" for s, w in sizes if s < low})
        if under:
            out.append(("smallest text", False, f"under {low:g}pt: " + "; ".join(under[:4])))
    asked = rules.get("letters") or {}
    if letters and asked:
        wrong = []
        size = asked.get("size")
        have = sorted({s for t in letters for s in _sizes_of(t)})
        if size and have != [size]:
            wrong.append(f"{size:g}pt (they are {', '.join(f'{s:g}' for s in have)}pt)")
        if asked.get("bold") and not all(t.get("bold") for t in letters):
            wrong.append("bold")
        case = asked.get("case")
        if case and any(t["text"] != _cased(t["text"], case) for t in letters):
            wrong.append("capitals" if case == "upper" else "lower case")
        out.append(("panel letters", not wrong, "the journal asks for " + ", ".join(wrong) if wrong
                    else "as the journal asks"))
    fonts = rules.get("fonts")
    # the font each text is drawn in, not the default its rich text starts from
    requested = {t.get("font") for t in texts}
    for img in _page_plots(root):
        requested |= {_decode(img.findtext("publication_font") or "")}
        requested |= {s.get("font") for s in text_parts_of(img).values()}
    requested = sorted(f for f in requested if f and f not in ("None", "figure") and _drawn_family(f))
    if fonts and requested:
        rep = _font_report(requested)
        drawn = rep.get("drawn_as", {}) if isinstance(rep, dict) else {}
        others = sorted({drawn.get(f, f) for f in requested if drawn.get(f, f) not in fonts and f not in fonts})
        names = ", ".join(fonts)
        out.append(("journal font", not (others and rules.get("only")),
                    f"text in {', '.join(others)}; the journal "
                    + (f"accepts only {names}" if rules.get("only") else f"prefers {names}") if others
                    else f"one of the journal's fonts ({names})"))
    return out


def _set_letter_case(root, case: str) -> int:
    """Panel letters in 'upper' or 'lower' case, wherever the figure keeps them."""
    n = 0
    for ta in root.iter("TAText2D"):
        el = ta.find("text")
        if (ta.findtext("is_letter") or "") != "True" or el is None or not el.text:
            continue
        html = _decode(el.text)
        head = re.match(r".*</head>|", html, flags=re.S).end()


        def recase(m):
            tag, entity, text = m.groups()
            if entity:                       # "&eacute;" is a letter, "&amp;" is not
                char = unescape(entity)
                return _cased(char, case) if char.isalpha() else entity
            return tag or _cased(text, case)
        new = html[:head] + re.sub(r"(<[^>]*>)|(&#?\w+;)|([^<&]+)", recase, html[head:])
        if new != html:
            el.text = _encode_str(new)
            n += 1
    gui = root.find("SerializableGUIparameters")
    if gui is not None:                      # none stored: the lettering starts at "A"
        first = str(_decode(gui.findtext("first_letter") or "") or "A")
        _set_child_text(gui, "first_letter", _encode_str(_cased(first, case)))
    for el in root.iter("live_letter_policy"):
        try:
            policy = json.loads(_decode(el.text or "") or "{}")
        except ValueError:
            continue
        if isinstance(policy, dict):
            for d in (policy, policy.get("base") or {}):
                if isinstance(d.get("text"), str):
                    d["text"] = _cased(d["text"], case)
            el.text = _encode_str(json.dumps(policy))
    return n


def _raise_small_letters(root, low: float) -> int:
    """Panel letters under *low* pt brought to it, for a journal that gives the letters no
    size of their own, with the figure font they follow. How many places changed."""
    n = 0
    for ta in root.iter("TAText2D"):
        el = ta.find("text")
        if (ta.findtext("is_letter") or "") == "True" and el is not None and el.text:
            new, bumped = _bump_font_size_in_html(_decode(el.text), low)
            if bumped:
                el.text = _encode_str(new)
                n += 1
    for el in root.iter("live_letter_policy"):
        try:
            policy = json.loads(_decode(el.text or "") or "{}")
        except ValueError:
            continue
        small = [d for d in (policy, policy.get("base") or {}) if d.get("font_size") and d["font_size"] < low] \
            if isinstance(policy, dict) else []
        for d in small:
            d["font_size"] = low
        if small:
            el.text = _encode_str(json.dumps(policy))
            n += 1
    font_el = root.find("SerializableQFont")
    size = _child_text(font_el, "size") if font_el is not None else None
    if isinstance(size, (int, float)) and size < low:
        _set_child_text(font_el, "size", str(math.ceil(low)))
        n += 1
    return n


def _fit_text_to_journal(pyf_path: str, rules: dict, font_family: str | None) -> str:
    """Every text brought to what the journal asks: sizes into its range, letters in its
    style. What its pages do not state is left as it is."""
    from .annotations import restyle_texts
    from .content import text_parts_of
    from .core import _restyle_html_batch
    done = []
    low, high = rules.get("text") or (None, None)

    def fitted(v):
        return max(low or v, min(high or v, v))
    if low or high:
        tree, root = _load(pyf_path)
        fields = [(ta, "text") for ta in root.iter("TAText2D") if (ta.findtext("is_letter") or "") != "True"]
        fields += [(sb, "legend") for sb in root.iter("ScaleBar")]
        unsized, changed = [], 0
        for el, field in fields:
            html = _decode(el.findtext(field) or "") or ""
            if html in ("", "None") or not re.sub(r"<[^>]+>", "", html).strip():
                continue
            if not re.search(r"font-size:\s*[\d.]+pt", html):
                unsized.append((el, field, html))
                continue
            new = re.sub(r"font-size:\s*([\d.]+)pt", lambda m: f"font-size:{fitted(float(m.group(1))):g}pt", html)
            if None in _html_text_sizes(html) and fitted(_UNSIZED_PT) != _UNSIZED_PT and "<body" not in html:
                new = f'<span style="font-size:{fitted(_UNSIZED_PT):g}pt;">{new}</span>'   # the part with no size
            if new != html:
                _set_child_text(el, field, _encode_str(new))
                changed += 1
        if unsized:
            new = _restyle_html_batch([h for *_, h in unsized], font_size=fitted(_UNSIZED_PT))
            if isinstance(new, str):
                return "ERROR: " + new
            for (el, field, _), html in zip(unsized, new):
                _set_child_text(el, field, _encode_str(html))
            changed += len(unsized)
        letters = _raise_small_letters(root, low) if low and not (rules.get("letters") or {}).get("size") else 0
        plots = 0
        for img in _page_plots(root):
            v = _child_text(img, "publication_font_size")
            if isinstance(v, (int, float)) and not isinstance(v, bool) and fitted(v) != v:
                _set_child_text(img, "publication_font_size", f"{fitted(v):g}")
                plots += 1
            parts = text_parts_of(img)
            if any(s.get("pt") and fitted(s["pt"]) != s["pt"] for s in parts.values()):
                for s in parts.values():
                    if s.get("pt"):
                        s["pt"] = fitted(s["pt"])
                _set_child_text(img, "publication_text_parts", _encode_str(json.dumps(parts, ensure_ascii=False)))
                plots += 1
        if changed or plots or letters:
            _save(tree, pyf_path)
        limits = f"{low:g} to {high:g}pt" if high else f"at least {low:g}pt"
        done.append(f"text sizes {limits}: {changed} text(s) and {plots} plot(s) changed"
                    + (f", panel letters raised to {low:g}pt" if letters else ""))
    if font_family is not None:
        tree, root = _load(pyf_path)
        own = [img for img in _page_plots(root)       # the others follow the labels
               if _decode(img.findtext("publication_font") or "") not in ("figure", font_family)]
        for img in own:
            _set_child_text(img, "publication_font", _encode_str(font_family))
        if own:
            _save(tree, pyf_path)
        res = restyle_texts(pyf_path, target="all", font_family=font_family)
        if res.startswith("ERROR"):
            return res
        done.append(f"font {font_family} (" + res.split(":")[0].lower() + ")")
    asked = rules.get("letters") or {}
    if asked.get("size") or asked.get("bold"):
        res = restyle_texts(pyf_path, target="letters", font_size=asked.get("size"), bold=asked.get("bold"))
        if res.startswith("ERROR"):
            return res
    if asked.get("case"):
        tree, root = _load(pyf_path)
        _set_letter_case(root, asked["case"])
        _save(tree, pyf_path)
    if asked:
        done.append("panel letters: " + ", ".join(filter(None, [
            f"{asked['size']:g}pt" if asked.get("size") else "", "bold" if asked.get("bold") else "",
            {"upper": "capitals", "lower": "lower case"}.get(asked.get("case"), "")])))
    return "text as the journal asks: " + "; ".join(done)


@mcp.tool()
def enforce_min_font_size(
    pyf_path: str,
    min_pt: float = 7.0,
    font_family: str | None = None,
) -> str:
    """Raise every font below *min_pt* points up to the minimum, across the whole
    figure. PyFigures measures text in points and does not shrink text with panels,
    so the stored point size is the on-page size — this makes the figure satisfy a
    journal's minimum-font-size rule (commonly 5–8 pt).

    Bumps three things: the figure-level font (auto-lettering / labels), the
    embedded font-size in any rich-text annotation, and each panel's
    publication_font_size (matplotlib / scripted plot panels). Optionally also sets
    *font_family* (e.g. "Arial" / "Helvetica") on the figure-level font.

    Example::

        enforce_min_font_size("fig.pyf", min_pt=7, font_family="Arial")
    """
    if not (isinstance(min_pt, (int, float)) and math.isfinite(min_pt) and min_pt > 0):
        return f"ERROR: min_pt must be a positive font size in points (got {min_pt!r})."
    tree, root = _load(pyf_path)
    changed: list[str] = []

    # 1. figure-level SerializableQFont
    font_el = root.find("SerializableQFont")
    if font_el is None:
        font_el = ET.SubElement(root, "SerializableQFont")
    cur = _child_text(font_el, "size")
    try:
        cur_val = float(cur) if cur is not None else None
    except ValueError:
        cur_val = None
    if cur_val is None or cur_val < min_pt:
        whole = math.ceil(min_pt)              # the figure font has whole sizes: never under the minimum
        _set_child_text(font_el, "size", str(whole))
        changed.append(f"figure font size {cur_val or '?'} -> {whole}pt")
    if font_family is not None:
        _set_child_text(font_el, "family", _encode_str(font_family))
        changed.append(f"figure font family -> {font_family!r}")

    # 2. embedded font-size in every rich-text annotation
    ann_bumped = 0
    for ta in root.iter("TAText2D"):
        text_el = ta.find("text")
        if text_el is None or not text_el.text:
            continue
        raw = _decode(text_el.text)
        new, n = _bump_font_size_in_html(raw, min_pt)
        if n:
            text_el.text = _encode_str(new)
            ann_bumped += n
    if ann_bumped:
        changed.append(f"{ann_bumped} annotation font-size(s) raised to {min_pt:g}pt")

    # 3. per-image publication_font_size (scripted / plot panels)
    pub_bumped = 0
    for img in root.iter("Image2D"):
        pf = img.find("publication_font_size")
        if pf is None:
            continue
        try:
            v = float(pf.text) if pf.text is not None else None
        except (ValueError, TypeError):
            v = None
        if v is not None and v < min_pt:
            pf.text = f"{min_pt:g}"
            pub_bumped += 1
    if pub_bumped:
        changed.append(f"{pub_bumped} scripted-panel publication_font_size(s) -> {min_pt:g}pt")

    if not changed:
        return f"All fonts already ≥ {min_pt}pt — nothing changed."
    _save(tree, pyf_path)
    return f"Enforced ≥{min_pt}pt: " + "; ".join(changed) + "."


@mcp.tool()
def change_text_size(pyf_path: str, delta_pt: float = 1.0) -> str:
    """Make EVERY text of the figure bigger (or smaller, negative *delta_pt*) by the same
    number of points: panel letters, labels and stamps, scale-bar texts, and the text of
    plot panels. Use it for "make the text bigger everywhere", "I can't read it",
    "all text 2 pt smaller". When the request names one kind of text only ("bigger
    letters"), change that kind (restyle_texts / edit_panel_letters) instead; when it is
    unclear which text is meant, ask. Default +1 pt; no text goes below 4 pt.
    """
    if not (isinstance(delta_pt, (int, float)) and math.isfinite(delta_pt)) or delta_pt == 0 or abs(delta_pt) > 30:
        return f"ERROR: delta_pt must be a non-zero number of points up to ±30 (got {delta_pt!r})."
    tree, root = _load(pyf_path)

    def new_size(v):
        out = max(4.0, v + float(delta_pt))
        return int(out) if float(out).is_integer() else round(out, 1)

    counts = {"figure font": 0, "texts": 0, "plot panels": 0}
    font_el = root.find("SerializableQFont")
    if font_el is not None:
        try:
            cur = float(_child_text(font_el, "size"))
            _set_child_text(font_el, "size", str(new_size(cur)))
            counts["figure font"] = 1
        except (TypeError, ValueError):
            pass
    pattern = re.compile(r"font-size:\s*([\d.]+)pt")
    for el in root.iter():
        if el.tag == "SerializableQFont" or not el.text or "font-size" not in el.text:
            continue
        raw = _decode(el.text)
        if not isinstance(raw, str):
            continue
        n_before = len(pattern.findall(raw))
        new = pattern.sub(lambda m: f"font-size:{new_size(float(m.group(1)))}pt", raw)
        if n_before and new != raw:
            el.text = _encode_str(new)
            counts["texts"] += 1
    for img in root.iter("Image2D"):
        pf = img.find("publication_font_size")
        try:
            v = float(pf.text) if pf is not None and pf.text not in (None, "None") else None
        except (TypeError, ValueError):
            v = None
        if v is not None:
            pf.text = str(new_size(v))
            counts["plot panels"] += 1
    if not any(counts.values()):
        return "No text with a size was found; nothing was changed."
    _save(tree, pyf_path)
    sign = "+" if delta_pt > 0 else ""
    return (f"All text sizes changed by {sign}{delta_pt:g} pt: figure font (panel letters) "
            f"{'yes' if counts['figure font'] else 'no'}, {counts['texts']} text(s) "
            f"(labels, stamps, scale-bar texts), {counts['plot panels']} panel(s) with plot text.")


@mcp.tool()
def check_journal_compliance(
    pyf_path: str,
    journal: str | None = None,
    column: str = "single",
    width_mm: float | None = None,
    width_cm: float | None = None,
    width_in: float | None = None,
    dpi: int = 300,
    min_font_pt: float = 7.0,
    min_dpi: int = 300,
    require_scale_bars: bool = False,
    require_panel_labels: bool = False,
    require_sans_serif: bool = True,
    max_height_mm: float | None = None,
) -> str:
    """Read-only compliance report: check the current figure against a journal's
    formatting rules and list what passes and what needs fixing. Nothing is
    modified — use apply_journal_guidelines() to fix issues.

    Checks: figure width vs the target column width, figure height vs the
    journal's maximum height (*max_height_mm* when given, else the journal's
    own; without either the height is only reported), minimum font size
    (figure font + scripted-panel fonts), sans-serif font family, per-panel
    print resolution, and (optionally) presence of scale bars and panel labels.

    Paste the journal's guidelines, extract the numbers, then call this with the
    matching parameters (journal preset or explicit width, dpi, min_font_pt, …).
    """
    try:
        target_mm, wsrc = _resolve_target_for(pyf_path, journal, column, width_mm, width_cm, width_in)
    except ValueError as e:
        return f"ERROR: {e}"

    # a journal style imported from the journal's guidelines: its minimum font
    # size and photograph DPI replace the defaults (not values the caller gave)
    from ..journal_styles import user_style_for
    style = user_style_for(journal)
    style_notes = []
    # a built-in journal's own text rules (sizes, letters, fonts)
    named = journal if journal is not None or width_mm or width_cm or width_in \
        else (_stored_target(pyf_path) or {}).get("journal")
    text_rules = _journal_text_rules(named) if style is None else {}
    if min_font_pt == 7.0 and text_rules.get("text"):
        min_font_pt = float(text_rules["text"][0])
    if style is not None:
        from ..journal_styles import min_value
        fmin = min_value(style, "font_size")
        if fmin and min_font_pt == 7.0:
            min_font_pt = fmin[0]
            style_notes.append(f"minimum font {min_font_pt:g} pt from rule '{fmin[1]['label']}'")
        dmin = min_value(style, "resolution", r"photo|halftone|colou?r|gr[ae]y|image|raster|combination")
        if dmin and min_dpi == 300:
            min_dpi = int(round(dmin[0]))
            style_notes.append(f"minimum {min_dpi} DPI from rule '{dmin[1]['label']}' "
                               f"({dmin[1]['applies_to']})")

    # canvas units are points (1/72 in) — see resize_figure; *dpi* only sets the
    # pixel count of a raster export
    target_px = round(target_mm / 25.4 * 72.0)
    _, root = _load(pyf_path)
    results: list[tuple[str, bool, str]] = []  # (criterion, ok, detail)

    # ── width ────────────────────────────────────────────────────────────────
    groups = _top_groups(root)
    cur_sizes = []
    for g in groups:
        s = g.get("size") or _child_text(g, "size")
        try:
            cur_sizes.append(float(s))
        except (TypeError, ValueError):
            pass
    # the journal's maximum height (or the one the figure was narrowed to fit)
    stored = _stored_target(pyf_path) or {}
    height_journal = journal if journal is not None else (
        stored.get("journal") if width_mm is None and width_cm is None and width_in is None
        else None)
    max_h = _journal_max_height(height_journal)
    if stored.get("max_height_mm") and (journal is None or journal == stored.get("journal")):
        if max_h is None or stored["max_height_mm"] < max_h[0]:
            max_h = (float(stored["max_height_mm"]), "the height the figure was fitted to")
    if max_height_mm is not None:
        try:
            if float(max_height_mm) <= 0:
                raise ValueError
            max_h = (float(max_height_mm), "the maximum height you gave")
        except (TypeError, ValueError):
            return f"ERROR: max_height_mm must be a positive number of mm, not {max_height_mm!r}."
    height_mm = _figure_height_mm(pyf_path)
    if cur_sizes:
        cur_px = max(cur_sizes)
        ok_w = abs(cur_px - target_px) <= max(2, target_px * 0.01)
        detail = f"figure {cur_px / 72.0 * 25.4:.1f}mm vs target {target_mm:.1f}mm ({wsrc})"
        if not ok_w and cur_px < target_px and height_mm is not None and max_h is not None \
                and height_mm >= max_h[0] * 0.98 and height_mm <= max_h[0] * 1.01:
            ok_w = True              # narrowed on purpose: at the maximum height
            detail += f"; narrower so that its height fits the maximum {max_h[0]:g}mm"
        results.append(("width", ok_w, detail))
    else:
        results.append(("width", False, "no group size found (free-canvas?)"))
    if max_h is not None:
        if height_mm is None:
            results.append(("height", False, f"could not measure the figure height "
                                             f"(maximum {max_h[0]:g}mm: {max_h[1]})"))
        else:
            from .core import _MIN_FIT_WIDTH_MM
            fit_w = (cur_px / 72.0 * 25.4) * max_h[0] / height_mm if cur_sizes and height_mm else None
            hint = (" — resize_figure with the journal narrows it to fit, or choose a smaller "
                    "column (fit_height='column')")
            if fit_w is not None and fit_w < _MIN_FIT_WIDTH_MM:
                hint = (f" — far too tall to fit by narrowing (it would be about {fit_w:.0f}mm "
                        f"wide): split it into several figures or put more panels side by side")
            results.append(("height", height_mm <= max_h[0] * 1.01,
                            f"figure {height_mm:.1f}mm tall vs maximum {max_h[0]:g}mm "
                            f"({max_h[1]})"
                            + ("" if height_mm <= max_h[0] * 1.01 else hint)))
    elif height_mm is not None:
        # nothing to compare with: say how tall it is (the check was invisible)
        results.append(("height", True, f"figure {height_mm:.1f}mm tall; the journal gives no "
                                        f"maximum height (give max_height_mm to check one)"))

    # ── font size ──────────────────────────────────────────────────────────────
    font_el = root.find("SerializableQFont")
    fig_size = None
    family = None
    if font_el is not None:
        try:
            fig_size = float(_child_text(font_el, "size"))
        except (TypeError, ValueError):
            pass
        family = _decode(_child_text(font_el, "family"))
    ann_min = None
    for ta in root.iter("TAText2D"):
        raw = _decode((ta.find("text").text if ta.find("text") is not None else "") or "")
        for m in re.finditer(r"font-size:\s*([\d.]+)pt", raw):
            v = float(m.group(1))
            ann_min = v if ann_min is None else min(ann_min, v)
    pub_min = None
    for img in root.iter("Image2D"):
        pf = img.find("publication_font_size")
        if pf is not None and pf.text:
            try:
                v = float(pf.text)
                pub_min = v if pub_min is None else min(pub_min, v)
            except ValueError:
                pass
    smallest = min([v for v in (fig_size, ann_min, pub_min) if v is not None] or [None])
    if smallest is None:
        results.append(("font size", True, "no font info found (assumed ok)"))
    else:
        results.append(("font size", smallest >= min_font_pt,
                        f"smallest font {smallest:g}pt vs min {min_font_pt:g}pt"))

    # ── sans-serif ─────────────────────────────────────────────────────────────
    if require_sans_serif:
        # judged on the family each text is really drawn and exported in: a
        # requested font that is not installed is replaced by another one
        from .core import _font_report, _text_families
        serif_fonts = {"times", "georgia", "garamond", "cambria", "serif", "roman", "minion", "palatino"}
        requested = _text_families(root)
        rep = _font_report(requested) if requested else {}
        drawn = rep.get("drawn_as", {}) if isinstance(rep, dict) else {}
        parts, is_sans = [], bool(requested)
        for fam in requested:
            real = drawn.get(fam, fam)
            # "sans" in a name (e.g. "Noto Serif Sans" never, "DejaVu Sans") wins over a serif hint
            if "sans" not in real.lower() and any(s in real.lower() for s in serif_fonts):
                is_sans = False
            parts.append(f"{fam!r}" if real == fam else f"{fam!r} (not installed here: drawn and exported as {real!r})")
        if not isinstance(rep, dict):
            parts.append(f"(could not check which fonts are installed: {rep})")
        elif requested and not is_sans:
            from pyfigures.gui.portable_fonts import _STYLE_FAMILIES
            installed = {f.lower(): f for f in rep.get("installed_families", [])}
            sans = [installed[f.lower()] for f in _STYLE_FAMILIES["sans"] if f.lower() in installed][:5]
            if sans:
                parts.append("installed sans-serif alternatives: " + ", ".join(repr(f) for f in sans))
        results.append(("sans-serif font", is_sans,
                        "font family " + ", ".join(parts) if requested else "no font family set"))

    if text_rules:
        try:
            results += _journal_text_results(root, text_rules)
        except Exception as e:
            results.append(("journal text rules", False, f"could not analyse: {e}"))

    # ── consistent texts (letters alike, the other texts in one font) ─────────
    try:
        tc = json.loads(check_text_consistency(pyf_path))
        results.append(("consistent texts", tc["consistent"], tc["summary"]))
    except Exception as e:
        results.append(("consistent texts", False, f"could not analyse: {e}"))

    # ── resolution ─────────────────────────────────────────────────────────────
    try:
        panels = _panel_resolutions(pyf_path, target_mm)
        bad = [p for p in panels if p["dpi"] is not None and p["dpi"] < min_dpi]
        if not panels:
            results.append(("resolution", True, "no raster panels"))
        else:
            worst = min((p["dpi"] for p in panels if p["dpi"]), default=None)
            results.append(("resolution", not bad,
                            f"{len(bad)}/{len(panels)} panel(s) below {min_dpi} DPI"
                            + (f" (worst {worst} DPI)" if worst else "")
                            + (f" — to reach {min_dpi} DPI that panel must be printed "
                               f"{min_dpi / worst:.2f}x smaller, or come from a source with "
                               f"{min_dpi / worst:.2f}x more pixels per side"
                               if bad and worst else "")))
    except Exception as e:
        results.append(("resolution", False, f"could not analyse: {e}"))

    # ── labels that do not fit (clipped in the export) ─────────────────────────
    try:
        cut = _cut_off_labels(pyf_path)
        if cut:
            results.append(("labels fit", False,
                            f"{len(cut)} label(s) cut off: " + "; ".join(cut[:4])
                            + " — shorten the text, use a horizontal side label, or make "
                              "that row taller (e.g. a wider figure)"))
    except Exception as e:
        results.append(("labels fit", False, f"could not analyse: {e}"))

    # ── scale bars ─────────────────────────────────────────────────────────────
    if require_scale_bars:
        n_ok, n_units = _scale_bar_coverage(root)
        results.append(("scale bars", n_units > 0 and n_ok == n_units,
                        f"{n_ok}/{n_units} micrograph(s) have a scale bar (a montage or "
                        "channel split counts once; plots are not counted)"))

    # ── panel labels ───────────────────────────────────────────────────────────
    if require_panel_labels:
        from .annotations import row_letters_of
        row_letters = row_letters_of(root)         # one per row, outside (set_panel_letter_layout)
        if row_letters:
            results.append(("panel labels", True,
                            f"{len(row_letters)} row letter(s), one per row outside the rows"))
        else:
            n_labels = sum(1 for ta in root.iter("TAText2D")
                           if _child_text(ta, "is_letter") is True)
            results.append(("panel labels", n_labels >= len(groups) and n_labels > 0,
                            f"{n_labels} panel label(s) for {len(groups)} group(s)"))

    n_fail = sum(1 for _, ok, _ in results if not ok)
    header = ("COMPLIANT" if n_fail == 0
              else f"{n_fail} issue(s) to fix")
    lines = [f"Journal compliance [{wsrc}]: {header}"]
    for crit, ok, detail in results:
        lines.append(f"  [{'ok' if ok else 'FAIL'}] {crit}: {detail}")
    # a 9B model read COMPLIANT as "the figure is ready" with a wrong row layout
    lines.append("  (These are the journal's mechanical rules only — not whether the "
                 "arrangement matches what was asked, nor a visual review; describe_figure "
                 "shows the actual layout.)")
    # two models answered "ready for submission" right after a [FAIL] resolution
    failed = [crit for crit, ok, _ in results if not ok]
    if failed:
        lines.append(f"VERDICT: NOT READY — {len(failed)} check(s) FAIL ({', '.join(failed)}). "
                     "Fix them, or tell the user plainly that they remain unresolved; do not "
                     "call the figure ready for submission.")
    else:
        lines.append("VERDICT: the mechanical checks pass. Readiness for submission also needs "
                     "the requested content and layout checked and the user's own review.")
    if style is not None:
        from ..journal_styles import describe_rules
        lines.append(f"Journal style {style['journal']!r} ({style['status']}, stage "
                     f"{style['stage']}): " + ("; ".join(style_notes) or "widths only")
                     + ". All its rules — the ones above are checked, check the others yourself:")
        lines.extend(f"  - {d}" for d in describe_rules(style))
        if style["status"] != "reviewed":
            lines.append("  (draft style: its rules were extracted automatically and not yet "
                         "reviewed by a person — QC → Journal styles…)")
    return "\n".join(lines)


@mcp.tool()
def apply_journal_guidelines(
    pyf_path: str,
    journal: str | None = None,
    column: str = "single",
    width_mm: float | None = None,
    width_cm: float | None = None,
    width_in: float | None = None,
    dpi: int = 300,
    font_family: str | None = "Arial",
    min_font_pt: float = 7.0,
    add_panel_labels: bool = False,
    panel_label_start: str = "a",
    scale_bar_units: float | None = None,
    scale_bar_unit: str = "µm",
    scale_bar_px_to_unit: float | None = None,
    fit_height: bool | str = True,
) -> str:
    """One-shot reformat of a figure to a journal's guidelines, then report
    compliance. Bundles the individual tools so a pasted set of guidelines can be
    applied in a single call.

    Steps (each optional depending on arguments):
      1. resize the figure to the target column width (journal preset or explicit);
         a figure then taller than the journal's maximum height is narrowed
         (*fit_height* True/'shrink'), put in the widest column it fits in
         ('column') or left too tall (False) — see resize_figure.
      2. a built-in journal: every text size put in its range, the panel letters in
         its size, weight and case, the font *font_family* (default Arial). Otherwise the
         figure font, and every font raised to *min_font_pt*.
      3. if *add_panel_labels*: add a letter (a, b, c, …) to the top-left of the first
         image of each top-level group, starting at *panel_label_start*; bold only
         when the journal asks for it.
      4. if *scale_bar_units*: add/update a scale bar on every image
         (*scale_bar_px_to_unit* = µm-per-pixel, if the images lack that metadata).

    Then returns the check_journal_compliance() report so you can see what still
    needs manual attention (e.g. under-resolution panels, which this cannot fix).

    Example — Nature single-column, Arial ≥7pt, panel labels, 10µm bars::

        apply_journal_guidelines("fig.pyf", journal="nature", column="single",
                                 add_panel_labels=True,
                                 scale_bar_units=10, scale_bar_px_to_unit=0.1)
    """
    try:
        target_mm, wsrc = _resolve_target_mm(journal, column, width_mm, width_cm, width_in)
    except ValueError as e:
        return f"ERROR: {e}"

    steps: list[str] = []

    # 1. resize
    r = resize_figure(pyf_path, journal=journal, column=column, dpi=dpi,
                      width_mm=width_mm, width_cm=width_cm, width_in=width_in,
                      fit_height=fit_height)
    if r.startswith("ERROR"):
        return "ERROR during resize: " + r
    steps.append("resize: " + (r.split(".")[0] if r else "done"))
    m = re.search(r"At [\d.]+mm wide the figure is .*?Choices: [^\n]*?\.(?=  |$)", r)
    if m:
        steps.append("height: " + m.group(0))
    stored = _stored_target(pyf_path) or {}
    if journal is not None and stored.get("column") and stored.get("column") != column:
        column = stored["column"]            # fit_height='column' moved it to another column

    # 2. font family + min size
    text_rules = _journal_text_rules(journal)
    if font_family is not None:
        set_figure_properties(pyf_path, font_family=font_family)
    text_failed = ""
    if text_rules:
        res = _fit_text_to_journal(pyf_path, text_rules, font_family)
        if res.startswith("ERROR"):
            text_failed = res[len("ERROR:"):].strip()
            res = "TEXT NOT FITTED to the journal: " + text_failed
        steps.append(res)
    elif min_font_pt == 7.0:                 # an imported journal's own minimum, as the check uses
        from ..journal_styles import min_value, user_style_for
        style = user_style_for(journal)
        own = min_value(style, "font_size") if style is not None else None
        min_font_pt = float(own[0]) if own else min_font_pt
    if not text_rules or min_font_pt != 7.0:           # a minimum the caller asked for
        steps.append(enforce_min_font_size(pyf_path, min_pt=min_font_pt, font_family=font_family))

    # 3. panel labels
    if add_panel_labels:
        from .core import _is_label_row_group
        _, root = _load(pyf_path)
        groups = _top_groups(root)
        # a lettered figure (draft_figure, recipes, the GUI) got a second set:
        # 'A' and 'a' in the same corner
        n_have = sum(1 for ta in root.iter("TAText2D") if _child_text(ta, "is_letter") is True)
        from .annotations import row_letters_of
        n_rows = len(row_letters_of(root))
        if n_rows:
            steps.append(f"panel labels: the figure has {n_rows} row letter(s) (one per row, "
                         f"outside the rows) — none added")
        elif n_have:
            steps.append(f"panel labels: the figure already has {n_have} panel letter(s) — none added")
        else:
            asked = text_rules.get("letters") or {}
            letter = getattr(panel_label_start, asked["case"])() if asked.get("case") else panel_label_start
            look = "".join([f"font-family:'{font_family}';" if font_family else "",
                            f"font-size:{asked['size']:g}pt;" if asked.get("size") else "",
                            "font-weight:700;" if asked.get("bold") else ""])
            added = 0
            for gi, grp in enumerate(groups):
                if _is_label_row_group(grp):        # a row of column titles is no panel
                    continue
                res = add_corner_labels(pyf_path, [gi], 0, top_left=[f'<span style="{look}">{letter}</span>'])
                if not res.startswith("ERROR"):
                    added += 1
                    letter = _increment_label_letter(letter)
            steps.append(f"panel labels: added {added} letter(s)"
                         + (", bold as the journal asks" if asked.get("bold") else ""))

    # 4. scale bars
    if scale_bar_units is not None:
        sb = set_scale_bar_all(pyf_path, scale_bar_units, unit=scale_bar_unit,
                               px_to_unit=scale_bar_px_to_unit)
        steps.append("scale bars: " + (sb.split(".")[0] if sb else "done"))

    report = check_journal_compliance(
        pyf_path, journal=journal, column=column, width_mm=width_mm,
        width_cm=width_cm, width_in=width_in, dpi=dpi, min_font_pt=min_font_pt,
        min_dpi=min_dpi_default(dpi),
        require_scale_bars=scale_bar_units is not None,
        require_panel_labels=add_panel_labels,
        require_sans_serif=font_family is not None,
    )
    return (f"{'PARTLY applied' if text_failed else 'Applied'} journal guidelines [{wsrc}]:\n  - "
            + "\n  - ".join(steps) + "\n\n" + report)


def min_dpi_default(export_dpi: int) -> int:
    """Reasonable default minimum acceptable DPI given the intended export DPI."""
    return 300 if export_dpi >= 300 else export_dpi


def _increment_label_letter(letter: str) -> str:
    """a→b, z→aa, az→ba, Z→AA (spreadsheet-style), for sequential panel labels."""
    if not letter:
        return "a"
    chars = list(letter)
    i = len(chars) - 1
    while i >= 0:
        if chars[i] in "zZ":
            chars[i] = "a" if chars[i] == "z" else "A"
            i -= 1
        else:
            chars[i] = chr(ord(chars[i]) + 1)
            return "".join(chars)
    return chars[0] + "".join(chars)
