"""PyFigures MCP tools — Captions/legends, scale bars, insets and zoom callouts, row/column label rows.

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
from pathlib import Path
from textwrap import indent
from mcp.server.fastmcp import FastMCP, Image
from .app import (
    mcp,
)
from .core import (
    _corner_error,
    _apply_scalebar_to_img,
    _scale_bars_in_text_font,
    _first_filename,
    _pixel_size,
    _scale_bar_length_error,
    _length_unit_factor,
    _atomic_write_text,
    _caption_sidecar_path,
    _check_property_value,
    _child_text,
    _color_to_int,
    _decode,
    _encode_str,
    _encode_value,
    _find_scale_bar,
    _get_container,
    _html_to_plain,
    _load,
    _navigate_group,
    _new_image2d,
    _new_roi_line,
    _new_roi_rect,
    _new_tatext2d,
    _next_group_id,
    _read_caption,
    _resolve_image_property,
    _save,
    _scale_bar_legend_html,
    _scalebar_info,
    _set_child_text,
    _stored_image_property,
    _top_groups,
)

def _stored_units_per(unit) -> float:
    """How many stored pixel-size units (µm) one *unit* is: 1000 for mm, so a
    "100 mm" bar is 100 mm long (it was 100 µm long with a "100 mm" label: on
    a CT scan, a label without a bar). 1 for µm, px and units not known as
    lengths."""
    return _length_unit_factor(unit) or 1.0


def _default_bar_label(units, unit) -> str:
    """'10 µm': the number without a trailing '.0' and a space before the unit
    (SI style; it read '10.0µm')."""
    try:
        number = f"{float(units):g}"
    except (TypeError, ValueError):
        number = str(units)
    unit = (unit or "").strip()
    # "um" is the ASCII stand-in for µm (and models type it): print the real unit
    unit = {"um": "µm", "micron": "µm", "microns": "µm", "μm": "µm"}.get(unit.lower(), unit)
    return f"{number} {unit}" if unit else number


@mcp.tool()
def set_figure_caption(pyf_path: str, caption: str, title: str | None = None,
                       caption_markdown: str | None = None) -> str:
    """Store the figure's caption/legend (and optional title) alongside the .pyf —
    the text that describes the panels in the paper.

    *caption*: the legend text (plain text; may include panel refs like "(a) …").
    *title*: optional short title, e.g. "Figure 1".
    *caption_markdown*: the same caption with formatting (**bold**, *italic*
      species names…), written by export_caption(fmt="md"). A new plain
      *caption* without it drops the old formatted version.

    Saved to a ``<figure>.caption.json`` sidecar next to the .pyf (kept out of the
    figure XML so it can never corrupt the figure's own settings; consolidate/move
    the pair together). Use get_figure_caption() to read it and export_caption() to
    write it out for submission. Empty caption clears it.
    """
    if not os.path.isfile(pyf_path):
        return f"ERROR: no such .pyf file: {pyf_path}"
    p = _caption_sidecar_path(pyf_path)
    if not caption and title is None:
        if os.path.isfile(p):
            os.remove(p)
        return "Figure caption cleared."
    old_title, _ = _read_caption(pyf_path)
    entry = {"title": title if title is not None else old_title, "caption": caption}
    if caption_markdown:
        entry["caption_markdown"] = caption_markdown
    stored = _caption_field(pyf_path, "statistics")
    if stored:
        entry["statistics"] = stored          # the statistics text inserted last (add_statistics_to_caption)
    _atomic_write_text(p, json.dumps(entry, ensure_ascii=False, indent=2))
    return (f"Figure caption set ({len(caption)} chars)"
            + (f", title={title!r}" if title is not None else "")
            + f" → {os.path.basename(p)}.")


def _remember_statistics(pyf_path: str, text: str) -> None:
    """The statistics text inserted in the caption (the GUI's Insert statistics)."""
    p = _caption_sidecar_path(pyf_path)
    try:
        with open(p, encoding="utf-8") as f:
            entry = json.load(f)
    except (OSError, ValueError):
        return
    entry["statistics"] = text
    _atomic_write_text(p, json.dumps(entry, ensure_ascii=False, indent=2))


def _caption_field(pyf_path: str, key: str):
    try:
        with open(_caption_sidecar_path(pyf_path), encoding="utf-8") as f:
            return json.load(f).get(key)
    except (OSError, ValueError):
        return None


def _read_caption_markdown(pyf_path: str):
    """The formatted (Markdown) caption written by the GUI, or None."""
    try:
        with open(_caption_sidecar_path(pyf_path), encoding="utf-8") as f:
            return json.load(f).get("caption_markdown")
    except (OSError, ValueError):
        return None


@mcp.tool()
def get_figure_caption(pyf_path: str) -> str:
    """Return the figure's stored caption/legend and title as JSON, or a note if
    none has been set. Pairs with set_figure_caption() / export_caption()."""
    if not os.path.isfile(pyf_path):
        return f"ERROR: no such .pyf file: {pyf_path}"
    title, caption = _read_caption(pyf_path)
    if not caption and not title:
        return "No figure caption set. Use set_figure_caption() to add one."
    out = {"title": title, "caption": caption}
    note = _statistics_note(pyf_path, caption)
    if note:
        out["statistics_note"] = note
    return json.dumps(out, ensure_ascii=False, indent=2)


def _statistics_note(pyf_path: str, caption: str | None):
    """A warning when the statistics inserted in the caption no longer match the plots."""
    stored = _caption_field(pyf_path, "statistics")
    if not stored or not caption:
        return None
    try:
        from pyfigures.stats_legend import statistics_text
        fresh = statistics_text(pyf_path)
    except Exception:
        return None
    if fresh == stored:
        return None
    if stored in caption:
        return ("The statistics in the caption no longer match the plots (data or tests changed): "
                "add_statistics_to_caption updates them.")
    return ("The statistics paragraph was edited by hand and the plots' statistics changed since: "
            "check it (caption_statistics gives the current text).")


@mcp.tool()
def caption_statistics(pyf_path: str) -> str:
    """The Statistics paragraph for the figure legend, from its data plots (read-only).

    Per plot (by panel letter): the test and its result, n, two-way ANOVA effects,
    what the stars compare, then the star key. add_statistics_to_caption puts it in
    the caption."""
    if not os.path.isfile(pyf_path):
        return f"ERROR: no such .pyf file: {pyf_path}"
    from pyfigures.stats_legend import statistics_text
    return statistics_text(pyf_path) or "No tested data plot in this figure."


@mcp.tool()
def add_statistics_to_caption(pyf_path: str, force: bool = False) -> str:
    """Add the plots' Statistics paragraph to the figure caption, or update it.

    The text inserted is remembered: a later call replaces it while the user has not
    edited it; an edited paragraph is left alone (*force*=True adds the new one at
    the end). Use it for "put the stats in the legend", "the ANOVA in the caption"."""
    if not os.path.isfile(pyf_path):
        return f"ERROR: no such .pyf file: {pyf_path}"
    from pyfigures.stats_legend import statistics_text, merged_caption
    fresh = statistics_text(pyf_path)
    if not fresh:
        return "No tested data plot in this figure: nothing to add."
    title, caption = _read_caption(pyf_path)
    stored = _caption_field(pyf_path, "statistics")
    new, status = merged_caption(caption or "", stored, fresh, force)
    if status == "edited":
        return ("The Statistics paragraph of the caption was edited by hand: left as it is. The current "
                "statistics: " + fresh + " (force=True adds this at the end).")
    entry = {"title": title, "caption": new, "statistics": fresh}
    md = _read_caption_markdown(pyf_path)
    if md:
        esc = (lambda t: t.replace("*", "\\*"))
        md_new, _ = merged_caption(md, esc(stored) if stored else None, esc(fresh), force)
        entry["caption_markdown"] = md_new
    _atomic_write_text(_caption_sidecar_path(pyf_path), json.dumps(entry, ensure_ascii=False, indent=2))
    return {"added": "Statistics paragraph added to the caption: ",
            "updated": "Statistics paragraph of the caption updated: ",
            "unchanged": "The caption's statistics are up to date: "}[status] + fresh


@mcp.tool()
def export_caption(pyf_path: str, out_path: str | None = None, fmt: str = "txt") -> str:
    """Write the figure's stored caption to a text file for manuscript submission.

    *out_path*: output file (default ``<pyf-stem>_caption.<fmt>`` next to the .pyf).
    *fmt*: "txt" (plain) or "md" (title as a Markdown heading).

    Returns the output path. Requires a caption set via set_figure_caption().
    """
    if not os.path.isfile(pyf_path):
        return f"ERROR: no such .pyf file: {pyf_path}"
    fmt = fmt.lower().lstrip(".")
    if fmt not in ("txt", "md"):
        return "ERROR: fmt must be 'txt' or 'md'."
    title, caption = _read_caption(pyf_path)
    if not caption:
        return "ERROR: no caption set — use set_figure_caption() first."
    if out_path is None:
        out_path = os.path.splitext(pyf_path)[0] + "_caption." + fmt
    out_path = os.path.abspath(out_path)
    if fmt == "md":
        # the formatted caption (bold, italics) when one was written
        rich = _read_caption_markdown(pyf_path) or caption
        body = (f"## {title}\n\n" if title else "") + rich + "\n"
    else:
        body = ((title + "\n\n") if title else "") + caption + "\n"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(body)
    return json.dumps({"output": out_path, "chars": len(caption),
                       "title": title}, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Scale bar MCP tools
# ---------------------------------------------------------------------------

@mcp.tool()
def get_scale_bar(
    pyf_path: str,
    group_path: list[int],
    image_index: int,
) -> str:
    """Return the scale bar settings on a specific image as JSON.

    *group_path*: [] for free-canvas, [0] for top-level group 0, [0,1] for sub-group.
    *image_index*: 0-based index among Image2D elements at that location.

    Returns a JSON object with fields:
      bar_width_in_units, unit_to_pixel_conversion_factor, placement,
      bar_color (int), isSet (bool), label_plain, label_html.
    Returns a message if the image has no scale bar.

    The pixel conversion factor stored on the *image* (px_to_unit_conversion_factor)
    overrides the ScaleBar's own field at render time — check that too via
    get_image_property(..., "px_to_unit_conversion_factor").

    Use set_scale_bar() to add or update a scale bar,
    remove_scale_bar() to delete one.
    """
    _, root = _load(pyf_path)
    container, err = _get_container(root, group_path)
    if err:
        return f"ERROR: {err}"
    imgs = [c for c in container if c.tag == "Image2D"]
    if not 0 <= image_index < len(imgs):
        return f"ERROR: image_index {image_index} out of range ({len(imgs)} images)."
    sb = _find_scale_bar(imgs[image_index])
    if sb is None:
        return "No scale bar on this image. Use set_scale_bar() to add one."
    info = _scalebar_info(sb)
    # Also report the image-level px_to_unit so callers see the full picture
    info["image_px_to_unit"] = _child_text(imgs[image_index], "px_to_unit_conversion_factor")
    return json.dumps(info, indent=2, default=str)


@mcp.tool()
def set_scale_bar(
    pyf_path: str,
    group_path: list[int],
    image_index: int,
    bar_width_in_units: float | None = None,
    label: str | None = None,
    unit: str = "µm",
    placement: str | None = None,
    bar_color: str | int | None = None,
    label_color: str | int | None = None,
    px_to_unit: float | None = None,
    bar_height_px: float | None = None,
    confirm_recalibration: bool = False,
) -> str:
    """Add or update the scale bar on a specific image.

    A *px_to_unit* that differs from the pixel size the image already has is refused
    unless *confirm_recalibration* is True (only when the user says the calibration
    itself is wrong).

    If the image already has a ScaleBar annotation it is updated; otherwise a new
    one is added.  Reopen the figure in PyFigures to see the change.

    To change ONE thing of an existing bar, pass only that: "too thick" is
    bar_height_px alone, "move it to the left" placement alone, "no text"
    label="" alone, "black bar" bar_color alone. What is not passed is kept
    (length, text, corner, colours). A new bar without *bar_width_in_units*
    gets a round length of about 15 % of the image width (10, 15, 20, 50 ...):
    when the user gave no length, do not ask, leave it out.
    The user has the final word: a length they give is used exactly, however
    small or large. The automatic text is written with at most 3 digits
    (50000 µm reads "50 mm", the same length); to keep the user's own wording
    ("50000 µm"), pass it as *label*.

    *group_path*: [] for free-canvas, [0] for top-level group 0, [0,1] sub-group.
    *image_index*: 0-based index among Image2D elements at that location.
    *bar_width_in_units*: numeric width of the bar in physical units (e.g. 10).
    *label*: text shown next to the bar. If omitted, auto-generated as
             "10 µm" (combining bar_width_in_units and unit). ``""`` (or
             "none") is a bar WITHOUT text. Pass a text only when the user
             gives one: a text naming another length than the bar is kept
             but answered with a WARNING (and flagged by audit_figure).
    *bar_height_px*: thickness of the bar in pixels (default 3; "thinner" 2
                     or 1.5, "thicker" 5 or 6).
    *unit*: the unit of *bar_width_in_units* (and of *px_to_unit*), shown in
            the auto-label: "µm" (default), "nm", "mm", "cm", "m". Pixel sizes
            are kept in µm, so a bar in another unit is converted: 100 with
            unit="mm" is a 100 mm bar (large samples: CT, whole organs). A bar
            shorter than one pixel is refused, as is one wider than the image.
    *placement*: "bottom right" | "bottom left" | "top right" | "top left"
                 (default "bottom right").
    *bar_color*: color of the bar itself — name ("white", "yellow", …), #rrggbb
                 hex string, or integer (e.g. 16777215 for white), or "auto": white
                 or black, whichever reads best on this panel (measured). A NEW bar
                 without a colour gets "auto". Visibility comes before the same
                 colour everywhere.
    *label_color*: color of the text label (same formats as bar_color; with
                 bar_color "auto" the text follows the bar unless given).
    *px_to_unit*: pixel size in physical units — how many *unit*s per pixel
                  of the raw image (e.g. 0.1 means 1px = 0.1µm).
                  When supplied this is stored on the image's
                  ``px_to_unit_conversion_factor`` field, which PyFigures reads
                  when rendering to compute the bar length in pixels.
                  Example: bar_width_in_units=10, px_to_unit=0.1
                           → bar is 10/0.1 = 100px wide on the original image.
                  If omitted the existing value is left unchanged.

    Color quick reference: white=16777215, black=0, yellow=16776960,
    red=16711680, green=65280, blue=255, cyan=65535, magenta=16711935.
    """
    auto_colour = isinstance(bar_color, str) and bar_color.strip().lower() == "auto"
    try:
        bar_color_int = None if bar_color is None or auto_colour else _color_to_int(bar_color)
        label_color_int = None if label_color is None else _color_to_int(label_color)
    except ValueError as e:
        return f"ERROR: {e}"
    if placement is not None and _corner_error(placement):
        return f"ERROR: {_corner_error(placement)}"
    if bar_height_px is not None and not 0 < float(bar_height_px) <= 100:
        return f"ERROR: bar_height_px is the bar's thickness in pixels, between 0 and 100 (got {bar_height_px})."
    no_text = label is not None and str(label).strip().lower() in ("", "none", "hidden", "off", "no")

    tree, root = _load(pyf_path)
    container, err = _get_container(root, group_path, refuse_label_rows=True)
    if err:
        return f"ERROR: {err}"
    imgs = [c for c in container if c.tag == "Image2D"]
    if not 0 <= image_index < len(imgs):
        return f"ERROR: image_index {image_index} out of range ({len(imgs)} images)."
    if px_to_unit is not None:
        from .core import recalibration_refusal
        refusal = recalibration_refusal(imgs[image_index], px_to_unit * _stored_units_per(unit),
                                        confirm_recalibration)
        if refusal:
            return refusal
    calibrated = px_to_unit is not None or _pixel_size(imgs[image_index])[0] is not None
    factor = _stored_units_per(unit) if calibrated else 1.0
    annotations = imgs[image_index].find("annotations")
    existing = annotations.find("ScaleBar") if annotations is not None else None
    chosen = ""
    if bar_width_in_units is None and existing is None:
        # no length asked: a round one of about 15 % of the shown width (do not ask the user)
        from .core import _default_bar_length, _visible_size
        px = px_to_unit if px_to_unit is not None else (_pixel_size(imgs[image_index])[0] if calibrated else 1.0)
        visible = (_visible_size(imgs[image_index]) or (0, 0))[0]
        # the width in the bar's own unit: a stored pixel size is in µm, px_to_unit in *unit*
        # (with unit="mm" the stored µm were read as mm: a width 1000x too large, review
        # 2026-12-17)
        per_px = (px if px_to_unit is not None else px / _stored_units_per(unit)) if calibrated else px
        pick = _default_bar_length(visible * per_px, unit if calibrated else "px") \
            if visible > 0 and per_px else None
        # no round length of 10-25 % in that unit (a 2 mm wide image: only "1 mm", half
        # of it): the same width in µm gives one (200 µm)
        if calibrated and pick is not None and _stored_units_per(unit) > 1:
            width_in_unit = visible * per_px
            if pick[1] == unit and pick[0] > 0.3 * width_in_unit:
                in_um = _default_bar_length(width_in_unit * _stored_units_per(unit), "µm")
                if in_um is not None:
                    pick = in_um
        if pick is None:
            return ("ERROR: this image has no scale bar yet and its width is unknown: give its length in "
                    "bar_width_in_units. Nothing was changed.")
        bar_width_in_units, picked_unit = pick
        if calibrated and picked_unit != unit:
            if px_to_unit is not None:         # given in the old unit
                px_to_unit = px_to_unit * factor / _stored_units_per(picked_unit)
            unit, factor = picked_unit, _stored_units_per(picked_unit)
        chosen = f" No length was given: {bar_width_in_units:g} {picked_unit} (about 15 % of the image width) was chosen."
    elif bar_width_in_units is not None and label is None and calibrated:
        # the length asked for, exactly, but written with at most 3 digits: 50000 µm reads 50 mm
        from .core import _readable_length
        shown, shown_unit = _readable_length(float(bar_width_in_units), unit)
        if shown_unit != unit:
            if px_to_unit is not None:         # given in the old unit
                px_to_unit = px_to_unit * factor / _stored_units_per(shown_unit)
            bar_width_in_units, unit, factor = shown, shown_unit, _stored_units_per(shown_unit)
    uncal = []
    stored_width = None
    if bar_width_in_units is not None:
        too_long = _scale_bar_length_error(imgs[image_index], bar_width_in_units, px_to_unit, unit, factor)
        if too_long:
            return f"ERROR: {too_long} Nothing was changed."
        # the bar is stored in the pixel size's unit (µm): "100 mm" is 100000 of them, labelled 100 mm
        stored_width = bar_width_in_units * factor
        from .core import _scale_bar_small_note
        small = _scale_bar_small_note(imgs[image_index], bar_width_in_units, px_to_unit, unit, factor)
    else:
        small = ""
    # the legend: none, the text given, the default for a new length, or (nothing asked) the one it has
    old_legend = (existing.findtext("legend") or "") if existing is not None else ""
    old_text = "" if old_legend.strip() in ("", "None") else _html_to_plain(old_legend).strip()
    old_colour = _legend_colour(existing)
    colour = label_color_int if label_color_int is not None else (16777215 if old_colour is None else old_colour)
    if no_text:
        text, legend_html = "no text", ""
    elif label is not None:
        text = str(label)
        legend_html = _scale_bar_legend_html(text, colour)
    elif bar_width_in_units is not None:
        if not calibrated:
            # no pixel size anywhere: the bar is a length in pixels and says so
            uncal = [os.path.basename(str(_first_filename(imgs[image_index])))]
        text = _default_bar_label(bar_width_in_units, unit if calibrated else "px")
        # a bar whose text was removed stays without text when only its length changes
        hidden = existing is not None and old_legend.strip() == "None"
        legend_html = None if hidden else _scale_bar_legend_html(text, colour)
    elif label_color_int is not None and old_text:
        text, legend_html = old_text, _scale_bar_legend_html(old_text, colour)
    else:
        text, legend_html = old_text or "no text", None
    action = _apply_scalebar_to_img(
        imgs[image_index], stored_width, legend_html,
        placement, bar_color_int, None if px_to_unit is None else px_to_unit * factor,
        bar_height_px=bar_height_px,
    )
    _scale_bars_in_text_font(tree.getroot())        # in the font of the other texts
    colour_note = ""
    if auto_colour or (action == "added" and bar_color is None):
        picked = _fit_bar_colour(imgs[image_index], keep_text_colour=label_color_int is not None)
        if picked:
            colour_note = f" Colour: {picked}, the one that reads best on this panel."
    elif bar_color_int is not None:
        colour_note = _poor_bar_note([imgs[image_index]], [f"image {image_index}"])
    _save(tree, pyf_path)
    loc = "canvas" if not group_path else f"group {group_path}"
    px_note = f", px_to_unit={px_to_unit}" if px_to_unit is not None else ""
    bar = annotations.find("ScaleBar") if annotations is not None else imgs[image_index].find("annotations/ScaleBar")
    where = (bar.findtext("placement") if bar is not None else None) or placement or "bottom right"
    thick = f", {float(bar.findtext('bar_height_in_px') or 3):g} px thick" if bar is not None else ""
    return (
        f"Scale bar {action} on image {image_index} in {loc}: "
        f"{text}, {where}{thick}{px_note}." + chosen + colour_note + _uncalibrated_warning(uncal, unit) + small
        + _label_mismatch_warning(bar, calibrated, [f"image {image_index}"])
    )


def _label_mismatch_warning(bars, calibrated: bool, names: list[str]) -> str:
    """A WARNING when a bar's text names another length than the bar (the text is kept:
    the user may want it; a model must not invent one)."""
    from .core import scale_bar_label_mismatch, _scalebar_info
    if not calibrated:
        return ""
    if not isinstance(bars, (list, tuple)):
        bars = [bars]
    found = []
    for bar, name in zip(bars, names):
        if bar is None:
            continue
        info = _scalebar_info(bar)
        try:
            width = float(info.get("bar_width_in_units") or 0)
        except (TypeError, ValueError):
            continue
        msg = scale_bar_label_mismatch(info.get("label_plain") or "", width)
        if msg:
            found.append(f"{name}: {msg}")
    if not found:
        return ""
    return ("\nWARNING: the scale bar text does not match its length (" + "; ".join(found) + "). The text was "
            "kept as given. Unless the user asked for this exact text, set the text from the length (leave "
            "label out) or the length from the text; otherwise tell the user, the figure would show a wrong scale.")


_BAR_CHOICES = (("white", 0xFFFFFF), ("black", 0x000000))


def _bar_visibility(img: ET.Element, colour: int | None = None, text_colour: int | None = None) -> float | None:
    """How well the scale bar of *img* reads (scale_bar_visibility), drawn in *colour*
    (bar) and *text_colour* (its text) when given; None when it cannot be measured."""
    import copy
    try:
        from batoolset.serializations.tools import element_to_dict, create_object
        from batoolset.settings.global_settings import set_UI
        from .core import _ensure_qapp
        from ..panel_source_preview import scale_bar_visibility
        el = copy.deepcopy(img)
        bar = _find_scale_bar(el)
        if bar is None:
            return None
        if colour is not None:
            _set_child_text(bar, "color", str(int(colour)))
            _set_child_text(bar, "bar_color", str(int(colour)))
        if text_colour is not None:
            legend = bar.find("legend")
            if legend is not None and legend.text and legend.text.strip() != "None":
                legend.text = re.sub(r'color="#[0-9a-fA-F]{6}"', f'color="#{int(text_colour) & 0xFFFFFF:06x}"',
                                     legend.text)
        set_UI()
        _ensure_qapp()
        props = element_to_dict(el)
        panel = create_object("Image2D", props.get("Image2D", props))
        return scale_bar_visibility(panel)
    except Exception:
        return None


def _fit_bar_colour(img: ET.Element, keep_text_colour: bool = False) -> str | None:
    """Give the scale bar of *img* the colour (white or black) that reads best on this
    panel, its text too unless *keep_text_colour*. Visibility comes before a uniform
    look (user, 2026-11-18: black bars on every panel were invisible on the dark ones).
    Returns the colour chosen, None when it could not be measured (the bar is kept)."""
    scores = []
    for name, value in _BAR_CHOICES:
        v = _bar_visibility(img, value, None if keep_text_colour else value)
        if v is not None:
            scores.append((v, name, value))
    if not scores:
        return None
    _score, name, value = max(scores)
    bar = _find_scale_bar(img)
    _set_child_text(bar, "color", str(value))
    _set_child_text(bar, "bar_color", str(value))
    legend = bar.find("legend")
    if not keep_text_colour and legend is not None and legend.text and legend.text.strip() != "None":
        # <font color="#…">, or Qt's "color:#…" once saved by the GUI; a text that names no
        # colour is drawn black
        text, n = re.subn(r"""(?<![-\w])(colou?r\s*[:=]\s*["']?)#[0-9a-fA-F]{6}""", rf"\g<1>#{value:06x}", legend.text)
        legend.text = text if n else _scale_bar_legend_html(_html_to_plain(text), value)
    return name


def _legend_colour(bar: ET.Element | None) -> int | None:
    """The colour of a scale bar's text (<font color="#…"> or, once saved by the GUI,
    Qt's "color:#…"), None when it has none."""
    m = re.search(r"(?<!-)colou?r\s*[:=]\s*[\"']?#([0-9a-fA-F]{6})", (bar.findtext("legend") or "") if bar is not None else "")
    return int(m[1], 16) if m else None


def _poor_bar_note(imgs: list, names: list[str]) -> str:
    """A note on the bars that read poorly in the colour asked for."""
    poor = []
    for img, name in zip(imgs, names):
        v = _bar_visibility(img)
        if v is not None and v < 3:
            poor.append(f"{name} ({v:.1f}:1)")
    if not poor:
        return ""
    return (f"\nWARNING: in this colour the bar is hard to see on {', '.join(poor)}. A visible bar matters more "
            f"than the same colour everywhere: bar_color='auto' gives each bar the colour (white or black) that "
            f"reads best on its own panel.")


@mcp.tool()
def remove_scale_bar(
    pyf_path: str,
    group_path: list[int],
    image_index: int,
) -> str:
    """Remove the scale bar from a specific image.

    *group_path*: [] for free-canvas, [0] for top-level group 0, [0,1] sub-group.
    *image_index*: 0-based index among Image2D elements at that location.

    Returns a confirmation or an error if no scale bar was found.
    """
    tree, root = _load(pyf_path)
    container, err = _get_container(root, group_path)
    if err:
        return f"ERROR: {err}"
    imgs = [c for c in container if c.tag == "Image2D"]
    if not 0 <= image_index < len(imgs):
        return f"ERROR: image_index {image_index} out of range ({len(imgs)} images)."
    annots = imgs[image_index].find("annotations")
    if annots is None:
        return "No annotations element — image has no scale bar."
    sb = annots.find("ScaleBar")
    if sb is None:
        return "Image has no scale bar to remove."
    annots.remove(sb)
    _save(tree, pyf_path)
    loc = "canvas" if not group_path else f"group {group_path}"
    return f"Scale bar removed from image {image_index} in {loc}."


@mcp.tool()
def set_scale_bar_all(
    pyf_path: str,
    bar_width_in_units: float | None = None,
    label: str | None = None,
    unit: str = "µm",
    placement: str | None = None,
    bar_color: str | int | None = None,
    label_color: str | int | None = None,
    px_to_unit: float | None = None,
    px_to_unit_scope: str = "all",
    bar_height_px: float | None = None,
    confirm_recalibration: bool = False,
) -> str:
    """Add or update the scale bar on EVERY image in the figure at once.

    A *px_to_unit* (scope "all") that differs from the pixel size of an image that already
    has one is refused unless *confirm_recalibration* is True (the user says those
    calibrations are wrong); px_to_unit_scope="missing" calibrates only the others.

    "Add scale bars to all" with no length: call it with NO
    *bar_width_in_units*, ONE call: when no image has a bar yet, every image
    gets one with its own round length of about 15 % of its width (in µm for
    a calibrated image, in px otherwise). Do not ask for a length, do not add
    them one panel at a time.
    Once bars exist, WITHOUT *bar_width_in_units* nothing is added: the bars
    that exist are restyled with what is passed, the rest kept ("no text on
    the bars": label="" alone; "bars in black": bar_color alone; "thinner
    bars": bar_height_px alone; "bars on the left": placement alone).

    When the user gives ONE pixel size for the figure, pass it as *px_to_unit*
    and leave *px_to_unit_scope* at "all" (the default): every image then uses
    it. "missing" leaves each image that already has a pixel size with its
    own, so the bars of those images do NOT use the value given.

    Applies the same scale bar settings to all Image2D elements, including
    images inside nested sub-groups (grids).  Existing scale bars are updated;
    images without one get a new scale bar added.

    Parameters are identical to set_scale_bar(), except *group_path* and
    *image_index* are omitted — this tool always targets all images.

    Pixel size: each image keeps its own (from its file's metadata or set
    before) unless *px_to_unit* is given. *px_to_unit_scope*: ``"all"``
    (default) — *px_to_unit* replaces the pixel size of every image;
    ``"missing"`` — it is used only for images that have none (a calibrated
    image keeps its own). An image left without any pixel size gets a bar
    drawn at 1 unit per pixel: the reply flags it as NOT calibrated — never
    present such a bar as a real scale (ask the user for the pixel size).

    Typical workflow::

        # All images share the same pixel size (0.1 µm/px).
        # Add a 10µm white scale bar at the bottom-right of every image:
        set_scale_bar_all("figure.pyf", 10, unit="µm", px_to_unit=0.1)

        # Custom label, yellow bar, white text:
        set_scale_bar_all("figure.pyf", 50, label="50 nm",
                          bar_color="yellow", label_color="white")

    Colours: new bars without *bar_color*, and bar_color="auto", get per panel the
    colour (white or black) that reads best on that panel, measured: a dark image a
    white bar, a bright one a black bar. Visibility comes before the same colour
    everywhere; pass one colour only when the user asks for it (the reply then names
    the panels where it is hard to see).

    Returns a summary: how many images were updated vs. how many got a new bar.
    """
    auto_colour = isinstance(bar_color, str) and bar_color.strip().lower() == "auto"
    if auto_colour:
        bar_color = None
    try:
        bar_color_int = None if bar_color is None else _color_to_int(bar_color)
        label_color_int = None if label_color is None else _color_to_int(label_color)
    except ValueError as e:
        return f"ERROR: {e}"

    if px_to_unit_scope not in ("all", "missing"):
        return "ERROR: px_to_unit_scope must be 'all' or 'missing'."
    if placement is not None and _corner_error(placement):
        return f"ERROR: {_corner_error(placement)}"
    if bar_height_px is not None and not 0 < float(bar_height_px) <= 100:
        return f"ERROR: bar_height_px is the bar's thickness in pixels, between 0 and 100 (got {bar_height_px})."
    no_text = label is not None and str(label).strip().lower() in ("", "none", "hidden", "off", "no")
    text_colour = 16777215 if label_color_int is None else label_color_int
    if bar_width_in_units is not None and label is None:
        # the length asked for, exactly, written with at most 3 digits: 50000 µm reads 50 mm
        from .core import _readable_length
        shown, shown_unit = _readable_length(float(bar_width_in_units), unit)
        if shown_unit != unit:
            if px_to_unit is not None:
                px_to_unit = px_to_unit * _stored_units_per(unit) / _stored_units_per(shown_unit)
            bar_width_in_units, unit = shown, shown_unit
    width_for_text = 0 if bar_width_in_units is None else bar_width_in_units
    text = label if label is not None else _default_bar_label(width_for_text, unit)
    legend_html = _scale_bar_legend_html(text, text_colour)

    tree, root = _load(pyf_path)
    if px_to_unit is not None and px_to_unit_scope == "all" and not confirm_recalibration:
        from .core import recalibration_refusal
        clash = []
        for img in root.iter("Image2D"):
            if recalibration_refusal(img, px_to_unit * _stored_units_per(unit), False):
                clash.append(f"{os.path.basename(str(_first_filename(img) or 'image'))} "
                             f"({_pixel_size(img)[0]:g} µm/px)")
        if clash:
            return (f"ERROR: {len(clash)} image(s) already have their own pixel size: {', '.join(clash[:8])}. "
                    f"px_to_unit={px_to_unit:g} would change their calibration, so their scale bars would be "
                    f"wrong. Use px_to_unit_scope='missing' to calibrate only the images without one; only if "
                    f"the USER says those calibrations are wrong, call again with confirm_recalibration=True. "
                    f"Nothing was changed.")

    added = 0
    updated = 0
    skipped = 0
    kept_own = 0
    touched: list = []          # (element, name, was added) of every bar set
    too_long: list[str] = []
    uncalibrated: list[str] = []
    used: list[str] = []         # the pixel size each bar was drawn with
    chosen: list[str] = []       # the length picked per image (no length given)
    no_width: list[str] = []
    # no length and no bar anywhere yet: a new bar on every image, each with
    # its own round length (restyling bars that do not exist would do nothing)
    # ("no text on the bars" with no bar anywhere still adds nothing: it asks about bars)
    auto_length = bar_width_in_units is None and not no_text and not any(
        _find_scale_bar(i) is not None for i in root.iter("Image2D"))

    def _process_img(img: ET.Element):
        nonlocal added, updated, skipped, kept_own
        # label-row cells and side labels are text: a bar drawn over them
        # crossed the words (it looked like clipped text)
        if (_decode(img.findtext("isText")) or "False") not in ("False", "None"):
            return
        # a chart or a LUT calibration bar has no pixel size: no scale bar,
        # nor an equation or another vector drawing
        script = _decode(img.findtext("custom_loading_script")) or ""
        fn = str(_decode(img.findtext("filename")) or "")
        if "from staplot import api" in script or "ColorbarBase(" in script \
                or fn.lower().endswith((".svg", ".pdf")):
            skipped += 1
            return
        px = px_to_unit
        own, _source = _pixel_size(img)
        if px is not None and px_to_unit_scope == "missing" and own is not None:
            px = None                    # a calibrated image keeps its own pixel size
            kept_own += 1
        factor = _stored_units_per(unit) if (px is not None or own is not None) else 1.0
        if auto_length:
            # "add scale bars to all": each image its own round length, about
            # 15 % of its shown width (a chat model gave up after the old
            # refusal and added the 9 bars one call at a time, 4 minutes)
            name = os.path.basename(str(_first_filename(img)))
            px_um = px * factor if px is not None else own
            pick = _auto_bar_length(img, px_um)
            if pick is None:
                no_width.append(name)
                return
            length, picked_unit = pick
            if px_um is None:
                uncalibrated.append(name)
            else:
                used.append(f"{name} {px_um:g} µm")
            chosen.append(f"{name} {_default_bar_label(length, picked_unit)}")
            touched.append((img, name, True))
            action = _apply_scalebar_to_img(
                img, length * (_stored_units_per(picked_unit) if px_um is not None else 1.0),
                "" if no_text else (_scale_bar_legend_html(label, text_colour) if label is not None
                                    else _scale_bar_legend_html(_default_bar_label(length, picked_unit),
                                                                text_colour)),
                placement or "bottom right", 16777215 if bar_color_int is None else bar_color_int,
                None if px is None else px * factor, bar_height_px=bar_height_px,
            )
            if action == "added":
                added += 1
            else:
                updated += 1
            return
        if bar_width_in_units is None:
            # "no text on the bars", "bars in black", "thinner bars": the bars that exist, restyled
            bar = _find_scale_bar(img)
            if bar is None:
                skipped += 1
                return
            old_legend = bar.findtext("legend") or ""
            old_text = "" if old_legend.strip() in ("", "None") else _html_to_plain(old_legend).strip()
            legend = None
            if no_text:
                legend = ""
            elif label is not None:
                legend = legend_html
            elif label_color_int is not None and old_text:
                legend = _scale_bar_legend_html(old_text, label_color_int)
            _apply_scalebar_to_img(img, None, legend, placement, bar_color_int,
                                   None if px is None else px * factor, bar_height_px=bar_height_px)
            touched.append((img, os.path.basename(str(_first_filename(img))), False))
            updated += 1
            return
        err = _scale_bar_length_error(img, bar_width_in_units, px, unit, factor)
        if err:
            too_long.append(f"{os.path.basename(str(_first_filename(img)))}: {err}")
            return
        # a bar that is there keeps its corner, its colours and "no text" when only its
        # length was asked for (black bars moved and turned white, unseen on a bright image)
        bar = _find_scale_bar(img)
        name = os.path.basename(str(_first_filename(img)))
        shown = text
        if px is None and own is None:
            uncalibrated.append(name)
            shown = _default_bar_label(width_for_text, "px")     # no pixel size: the bar says pixels
        elif px is not None:
            used.append(f"{name} {px * factor:g} (given)")
        else:
            used.append(f"{name} {own:g} (its own"
                        + (", kept: NOT the value given)" if px_to_unit is not None else ")"))
        if no_text:
            legend = ""
        elif bar is not None and label is None and (bar.findtext("legend") or "").strip() == "None":
            legend = None
        else:
            old = _legend_colour(bar) if label_color_int is None else None
            legend = _scale_bar_legend_html(shown, text_colour if old is None else old)
        touched.append((img, name, bar is None))
        if bar is None:
            where, colour = placement or "bottom right", 16777215 if bar_color_int is None else bar_color_int
        else:
            where, colour = placement, bar_color_int
        action = _apply_scalebar_to_img(
            img, bar_width_in_units * factor, legend, where, colour,
            None if px is None else px * factor, bar_height_px=bar_height_px,
        )
        if action == "added":
            added += 1
        else:
            updated += 1

    # Free-canvas images
    for img in (c for c in root if c.tag == "Image2D"):
        _process_img(img)

    # Group-based images — recursive walk
    def _walk(grp: ET.Element):
        content = grp.find("content")
        if content is None:
            return
        for child in content:
            if child.tag == "Image2D":
                _process_img(child)
            elif child.tag == "Group":
                _walk(child)

    for grp in _top_groups(root):
        _walk(grp)

    if too_long:
        return "ERROR: " + " | ".join(too_long[:3]) + " Nothing was changed."
    total = added + updated
    # each bar in the colour that reads on its own panel (new bars without a colour, or
    # "auto"); a colour asked for is kept, with a word on the panels where it is not seen
    colour_note = ""
    fit = [(img, name) for img, name, new in touched if auto_colour or (new and bar_color is None)]
    if fit:
        picks: dict = {}
        for img, name in fit:
            picked = _fit_bar_colour(img, keep_text_colour=label_color_int is not None)
            if picked:
                picks.setdefault(picked, []).append(name)
        if picks:
            colour_note = ("\nColours, the one that reads best on each panel: "
                           + "; ".join(f"{c}: {', '.join(n[:10])}" for c, n in picks.items()) + ".")
    elif bar_color_int is not None and touched:
        colour_note = _poor_bar_note([t[0] for t in touched], [t[1] for t in touched])
    # a text that names another length than its bar: said, never refused (the user's call)
    calibrated_bars = [(t[0], t[1]) for t in touched if _pixel_size(t[0])[0] is not None]
    colour_note += _label_mismatch_warning([_find_scale_bar(i) for i, _ in calibrated_bars], True,
                                           [n for _, n in calibrated_bars])
    if auto_length:
        if not total:
            return ("ERROR: no image width could be read for a scale bar: give the length in "
                    "bar_width_in_units. Nothing was changed.")
        _scale_bars_in_text_font(tree.getroot())
        _save(tree, pyf_path)
        return (f"Scale bar added to {total} image(s), {placement or 'bottom right'}. No length was "
                f"given: each image got a round one of about 15 % of its width: " + "; ".join(chosen[:12])
                + (f"; and {len(chosen) - 12} more" if len(chosen) > 12 else "") + "."
                + (f" Skipped {skipped} data-plot / colour-bar / vector panel(s)." if skipped else "")
                + (f"\nWidth unknown, NO bar added (give a length): {', '.join(no_width)}." if no_width else "")
                + (f"\nPixel size per image: " + "; ".join(used[:12]) + "." if used else "")
                + colour_note + _uncalibrated_warning(uncalibrated, unit))
    if bar_width_in_units is None:
        if not updated:
            return ("ERROR: no image has a scale bar yet: give the length in bar_width_in_units "
                    "to add them. Nothing was changed.")
        _scale_bars_in_text_font(tree.getroot())
        _save(tree, pyf_path)
        what = [w for w, on in (("no text", no_text), (f"text '{label}'", label is not None and not no_text),
                                (f"bar colour {bar_color}", bar_color is not None),
                                (f"text colour {label_color}", label_color is not None),
                                (f"{placement}", placement is not None),
                                (f"{bar_height_px:g} px thick" if bar_height_px is not None else "", bar_height_px is not None)) if on]
        if auto_colour:
            what.append("colour per panel")
        return (f"{updated} existing scale bar(s) restyled ({', '.join(what) or 'nothing to change'}); "
                f"lengths kept. {skipped} image(s) without a scale bar left as they are." + colour_note)
    if total == 0:
        return "No images found in this figure."
    _scale_bars_in_text_font(tree.getroot())        # in the font of the other texts
    _save(tree, pyf_path)
    px_note = f", px_to_unit={px_to_unit}" if px_to_unit is not None else ""
    if px_to_unit is not None and kept_own:
        px_note += f" (only for images without a pixel size; {kept_own} kept their own)"
    skip_note = (f" Skipped {skipped} data-plot / colour-bar / vector panel(s)."
                 if skipped else "")
    return (
        f"Scale bar applied to {total} image(s): "
        f"{added} added, {updated} updated. "
        f"Settings: '{'no text' if no_text else text}', "
        f"{placement or ('bottom right' if added else 'corners and colours not named are kept')}{px_note}.{skip_note}"
        + (" The bars that were there keep their corner and the colours not named." if added and updated else "")
        # per image: a 27B model chose "missing", then said every image used 1.24
        + (f"\nPixel size per image (µm/px): " + "; ".join(used[:12])
           + (f"; and {len(used) - 12} more" if len(used) > 12 else "") + "." if used else "")
        + (f"\nNOTE: {kept_own} image(s) kept their own pixel size instead of "
           f"px_to_unit={px_to_unit:g}. If the user gave one pixel size for the whole figure, "
           f"call again with px_to_unit_scope='all'." if px_to_unit is not None and kept_own else "")
        + colour_note + _uncalibrated_warning(uncalibrated, unit)
    )


def _auto_bar_length(img: ET.Element, px_um: float | None) -> tuple[float, str] | None:
    """A round bar length of about 15 % of the image's shown width (rotated, crops
    removed): in µm/nm/mm/cm when *px_um* (µm per pixel) is known, else in
    px. None when the width cannot be read."""
    from .core import _default_bar_length, _visible_size
    visible = (_visible_size(img) or (0, 0))[0]
    if visible <= 0:
        return None
    if px_um is None:
        return _default_bar_length(visible, "px")
    return _default_bar_length(visible * px_um, "µm") if px_um > 0 else None


def _uncalibrated_warning(names: list, unit: str) -> str:
    """The bars drawn without any pixel size (1 unit per pixel): they look
    like real scales, so the reply says they are not."""
    if not names:
        return ""
    shown = ", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")
    return (f"\nWARNING: NOT CALIBRATED — {len(names)} image(s) have no pixel size (none in the "
            f"file, none set): {shown}. Their bar is labelled in pixels (px), not {unit}. Give "
            f"their pixel size (px_to_unit, {unit} per pixel) for a {unit} scale bar.")


# ---------------------------------------------------------------------------
# Inset / picture-in-picture MCP tools
# ---------------------------------------------------------------------------

def _get_insets(img: ET.Element) -> list[ET.Element]:
    """Return all Image2D elements nested inside *img*'s <annotations> (insets)."""
    annots = img.find("annotations")
    if annots is None:
        return []
    return [c for c in annots if c.tag == "Image2D"]


@mcp.tool()
def add_inset(
    pyf_path: str,
    group_path: list[int],
    image_index: int,
    inset_filename: str,
    placement: str = "top right",
    size_fraction: float = 0.25,
    border_size: int | None = 3,
    border_color: str = "white",
) -> str:
    """Add a picture-in-picture (inset) image to an existing image panel.

    An inset is a second image overlaid on the parent panel — typically a
    magnified detail, a different channel, or a comparison crop.  PyFigures
    renders it as a fraction of the parent image's width and places it in the
    chosen corner.

    *group_path*: [] for free-canvas, [0] for top-level group 0, [0,1] sub-group.
    *image_index*: 0-based index of the **parent** panel.
    *inset_filename*: absolute path to the inset image file.
    *placement*: corner — "top right" | "top left" | "bottom right" | "bottom left"
                 (default "top right").
    *size_fraction*: width of the inset as a fraction of the parent image width
                     (0.0–1.0, default 0.25 = 25%).  Height is set automatically
                     to preserve the inset image's aspect ratio.
    *border_size*: frame thickness in pixels (default 3).  Pass 0 or None for
                   no border.
    *border_color*: frame color — name ("white", "yellow", …), #rrggbb, or int
                    (default "white" = 16777215).

    The inset inherits the full Image2D field set, so you can later call
    set_inset_property() to change crop, LUTs, opacity, rotation, etc.
    Use list_insets() to discover inset indices and remove_inset() to delete.

    Example — add a 30 % magnified detail at the bottom-right with a yellow border::

        add_inset("fig.pyf", [0], 2, "/data/detail.png",
                  placement="bottom right", size_fraction=0.30,
                  border_color="yellow")
    """
    try:
        border_color_int = _color_to_int(border_color)
    except ValueError as e:
        return f"ERROR: {e}"
    if not (0.0 < size_fraction <= 1.0):
        return "ERROR: size_fraction must be between 0 (exclusive) and 1.0."
    if border_size is not None and border_size < 0:
        return f"ERROR: border_size must be 0 (no border) or more pixels (got {border_size})."
    from .core import _placement_error, _unreadable_image, _missing_image_note
    # an unknown placement ('middle-ish') was stored and drawn top right
    bad = _placement_error(placement) or _unreadable_image(inset_filename)
    if bad:
        return f"ERROR: {bad}"

    tree, root = _load(pyf_path)
    container, err = _get_container(root, group_path, refuse_label_rows=True)
    if err:
        return f"ERROR: {err}"
    imgs = [c for c in container if c.tag == "Image2D"]
    if not 0 <= image_index < len(imgs):
        return f"ERROR: image_index {image_index} out of range ({len(imgs)} images)."

    parent_img = imgs[image_index]
    annots = parent_img.find("annotations")
    if annots is None:
        annots = ET.SubElement(parent_img, "annotations")

    # Build the inset as a standard Image2D, then customise inset-specific fields
    inset = _new_image2d(inset_filename)
    _set_child_text(inset, "placement", placement)
    _set_child_text(inset, "fraction_of_parent_image_width_if_image_is_inset",
                    str(float(size_fraction)))
    _set_child_text(inset, "border_size",
                    str(int(border_size)) if border_size else "None")
    _set_child_text(inset, "border_color", str(border_color_int))

    annots.append(inset)
    _save(tree, pyf_path)

    inset_idx = len(_get_insets(parent_img)) - 1
    loc = "canvas" if not group_path else f"group {group_path}"
    border_note = f", border={border_size}px {border_color}" if border_size else ", no border"
    return (
        f"Inset {inset_idx} added to image {image_index} in {loc}: "
        f"{Path(inset_filename).name}, {placement}, "
        f"size={int(size_fraction * 100)}%{border_note}."
        + _missing_image_note(inset_filename)
    )


def _not_an_image(filename: str) -> str | None:
    """Why the existing file *filename* cannot be drawn (a text file...), or None."""
    from .core import _raw_size_from_file
    if _raw_size_from_file(filename) or filename.lower().endswith((".svg", ".pdf")):
        return None
    from batoolset.img import Img, is_video_file
    if is_video_file(filename):
        return None
    try:
        if len(Img(filename).shape) >= 2:
            return None
    except Exception:
        pass
    return f"{filename} cannot be read as an image"


@mcp.tool()
def add_zoom_callout(
    pyf_path: str,
    group_path: list[int],
    image_index: int,
    source_x: float,
    source_y: float,
    source_w: float,
    source_h: float,
    parent_width: float,
    parent_height: float,
    inset_corner: str = "top right",
    inset_fraction: float = 0.4,
    box_color: str | int = "yellow",
    line_color: str | int = "yellow",
    stroke: float = 0.65,
    connectors: int = 2,
    inset_border: int = 2,
    inset_filename: str | None = None,
) -> str:
    """Add a zoom / magnified-detail callout to a panel — the micrograph staple:
    a box around a region of interest, a magnified inset of that region in a
    corner, and leader lines connecting the box to the inset.

    Everything is placed in the parent panel's *image-pixel* space, so you must
    give the parent image's pixel size (*parent_width*, *parent_height*) — the
    geometry is then exact and needs no image loading. The magnified inset shows
    the parent's own *source* region (created by cropping a copy of the parent);
    pass *inset_filename* only if the magnified view is a different file.

    *source_x/y/w/h*: the region of interest, in parent pixels.
    *parent_width/height*: the parent image's pixel dimensions (see list_images /
    describe_figure, or the source file).
    *inset_corner*: where the magnified inset sits — "top right" (default),
    "top left", "bottom right", "bottom left".
    *inset_fraction*: inset width as a fraction of the parent width (0-1).
    *box_color* / *line_color*: ROI box and leader-line colour.
    *stroke*: line width in points on the page (default 0.65 pt).
    *connectors*: number of leader lines (0, 1 or 2; 2 = the usual funnel).
    *inset_border*: inset frame thickness in px (0 = none).

    Example — box a region and magnify it 40 % in the top-right, 2 leaders::

        add_zoom_callout("fig.pyf", [0], 0, source_x=300, source_y=220,
                         source_w=120, source_h=120,
                         parent_width=1024, parent_height=1024)

    The inset is drawn flush in its corner, so the leader lines end exactly on
    its corners (also in single-pass exports). GUI: Annotations -> Add zoom
    callout to selected panel.
    """
    corners = {"top right", "top left", "bottom right", "bottom left"}
    # 'top_left', 'Top-Left' and 'TopLeft' mean 'top left'
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(inset_corner))
    inset_corner = " ".join(w for w in re.split(r"[\s\-_]+", spaced.strip().lower()) if w)
    if inset_corner not in corners:
        return f"ERROR: inset_corner must be one of {sorted(corners)}."
    if not (0.0 < inset_fraction <= 1.0):
        return "ERROR: inset_fraction must be between 0 (exclusive) and 1.0."
    if source_w <= 0 or source_h <= 0:
        return "ERROR: source_w and source_h must be positive."
    if parent_width <= 0 or parent_height <= 0:
        return "ERROR: parent_width and parent_height must be positive."
    if connectors not in (0, 1, 2):
        return "ERROR: connectors must be 0, 1 or 2."
    if inset_filename is not None:
        # a missing file was taken: the callout's inset stayed empty
        from .core import _unreadable_image
        bad = _unreadable_image(inset_filename) or (
            None if os.path.isfile(inset_filename) else f"no such file: {inset_filename}") \
            or _not_an_image(inset_filename)
        if bad:
            return f"ERROR: inset_filename: {bad}. Nothing was changed."
    if source_x < 0 or source_y < 0 or source_x + source_w > parent_width + 0.5 \
            or source_y + source_h > parent_height + 0.5:
        # a box beyond the image magnified a smear of edge pixels (a model gave
        # x1, y1, x2, y2 where x, y, width, height is expected)
        hint = ""
        if source_w > source_x and source_h > source_y and source_w <= parent_width \
                and source_h <= parent_height:
            hint = (f" If {source_w:g}, {source_h:g} are the opposite corner, the size is "
                    f"{source_w - source_x:g} x {source_h - source_y:g}.")
        return (f"ERROR: the zoom box (x={source_x:g}, y={source_y:g}, width={source_w:g}, "
                f"height={source_h:g}) goes outside the {parent_width:g} x {parent_height:g} px "
                f"image; the box is x, y, width, height in image pixels.{hint}")

    tree, root = _load(pyf_path)
    container, err = _get_container(root, group_path, refuse_label_rows=True)
    if err:
        return f"ERROR: {err}"
    imgs = [c for c in container if c.tag == "Image2D"]
    if not 0 <= image_index < len(imgs):
        return f"ERROR: image_index {image_index} out of range ({len(imgs)} images)."
    parent_img = imgs[image_index]
    from .core import _raw_size_from_file, _visible_size
    size = _raw_size_from_file(_first_filename(parent_img))
    if size and not any(abs(parent_width - w) <= 1 and abs(parent_height - h) <= 1
                        for w, h in (size, size[::-1], _visible_size(parent_img) or size)):
        return (f"ERROR: this image is {size[0]} x {size[1]} px, not {parent_width:g} x {parent_height:g}: give "
                f"parent_width={size[0]}, parent_height={size[1]} and a zoom box inside them. Nothing was changed.")
    src_name = _decode(parent_img.findtext("filename"))
    if inset_filename is None and (not isinstance(src_name, str) or src_name in ("", "None", "@template@")):
        # a merge of channel files or another script: a copy of it cannot be cropped into an inset
        return ("ERROR: this panel is drawn by a script (e.g. a merge of separate channel files), so its region "
                "cannot be magnified from a file. Export the region or the merge as an image and give it as "
                "inset_filename. Nothing was changed.")
    annots = parent_img.find("annotations")
    if annots is None:
        annots = ET.SubElement(parent_img, "annotations")

    bc = _color_to_int(box_color)
    lc = _color_to_int(line_color)

    # 1) source ROI box (exact, parent px)
    box_el = _new_roi_rect(source_x, source_y, source_w, source_h, bc, None, stroke, 1.0)
    annots.append(box_el)

    # 2) magnified inset, corner-placed; 3) the leader lines are added by
    # connect_roi_to_inset below: sticky, and on the inset's drawn corners also on a
    # rotated panel (they were computed as if upright there and stayed behind, 2026-11-13)
    src_file = inset_filename or _decode(parent_img.findtext("filename")) or ""
    inset = _new_image2d(str(src_file))
    _set_child_text(inset, "placement", inset_corner)
    _set_child_text(inset, "fraction_of_parent_image_width_if_image_is_inset",
                    str(float(inset_fraction)))
    _set_child_text(inset, "border_size", str(int(inset_border)) if inset_border else "None")
    _set_child_text(inset, "border_color", str(bc))
    if inset_filename is None:   # magnify the parent's own source region via crop
        # shown like the parent (same LUTs, channels, series…), also after later
        # changes to the parent: follow_parent_display (it used to show grey)
        for tag in ("LUTs", "channels", "normalization", "projection", "projection_z_start",
                    "projection_z_end", "dimensions", "serie_to_open"):
            value = parent_img.findtext(tag)
            if value is not None:
                _set_child_text(inset, tag, value)
        _set_child_text(inset, "follow_parent_display", "True")
        _set_child_text(inset, "crop_left",   str(int(source_x)))
        _set_child_text(inset, "crop_top",    str(int(source_y)))
        _set_child_text(inset, "crop_right",  str(int(max(0, parent_width - (source_x + source_w)))))
        _set_child_text(inset, "crop_bottom", str(int(max(0, parent_height - (source_y + source_h)))))
        # it shows the box's region, also once the box is moved
        from ..connectors import xml_link_id
        from .core import _encode_str
        _set_child_text(inset, "follows_roi", _encode_str(xml_link_id(box_el)))
    annots.append(inset)

    from pyfigures import history
    before = history.capture(pyf_path)
    _save(tree, pyf_path)
    if connectors:
        joined = connect_roi_to_inset(pyf_path, group_path, image_index, roi_index=list(annots).index(box_el),
                                      inset_index=[a for a in annots if a.tag == "Image2D"].index(inset),
                                      connectors=connectors, line_color=lc, stroke=stroke)
        if str(joined).startswith("ERROR"):
            history.restore(before)          # not half a callout (a box and an empty inset)
            return f"ERROR: the zoom callout could not be added: {joined[7:]} Nothing was changed."
    loc = "canvas" if not group_path else f"group {group_path}"
    return (
        f"Zoom callout added to image {image_index} in {loc}: source "
        f"({source_x:g},{source_y:g}) {source_w:g}×{source_h:g}px → {int(inset_fraction*100)}% "
        f"inset at {inset_corner}, {connectors} leader line(s), box/line color={box_color}."
        + _zoom_overlap_warning(source_x, source_y, source_w, source_h,
                                parent_width, parent_height, inset_fraction, inset_corner)
    )


def _zoom_fraction_limit(box, parent_w, parent_h, corner) -> float:
    """Largest inset fraction (of the parent width) at *corner* that leaves the
    zoomed box visible: the inset must clear the box horizontally OR vertically,
    and stay inside the image."""
    bx1, by1, bx2, by2 = box
    aspect = (by2 - by1) / (bx2 - bx1)
    free_x = (parent_w - bx2) if "right" in corner else bx1
    free_y = by1 if "top" in corner else (parent_h - by2)
    fit_h = parent_h / (parent_w * aspect)            # inset taller than the image
    return max(0.0, min(1.0, fit_h, max(free_x / parent_w, free_y / (parent_w * aspect))))


def _zoom_overlap_warning(sx, sy, sw, sh, parent_w, parent_h, fraction, corner) -> str:
    """A warning (with the largest fraction / a better corner) when the inset
    covers the zoomed region: the box and leader lines disappear under it, and
    the reader no longer sees where the detail comes from."""
    box = (sx, sy, sx + sw, sy + sh)
    limit = _zoom_fraction_limit(box, parent_w, parent_h, corner)
    if fraction <= limit + 1e-9:
        return ""
    best = max(("top right", "top left", "bottom right", "bottom left"),
               key=lambda c: _zoom_fraction_limit(box, parent_w, parent_h, c))
    best_limit = _zoom_fraction_limit(box, parent_w, parent_h, best)
    hint = f"use inset_fraction <= {limit:.2f} at {corner}"
    if best != corner and best_limit > limit + 0.02:
        hint += f", or inset_corner='{best}' (up to {best_limit:.2f})"
    return (f"\nWARNING: the inset ({fraction:.2f} of the width) covers the zoomed region, so "
            f"the box and its leader lines are hidden — {hint}; or enlarge the whole panel instead.")


def _xml_crops(el) -> tuple[float, float, float, float]:
    def num(tag):
        try:
            return float(_decode(el.findtext(tag)) or 0)
        except (TypeError, ValueError):
            return 0.0
    return tuple(num(t) for t in ("crop_left", "crop_right", "crop_top", "crop_bottom"))


def _xml_raw_size(el) -> tuple[float, float] | None:
    from .core import _raw_size_from_file
    size = _raw_size_from_file(_decode(el.findtext("filename")) or None)
    if size:
        return size
    try:
        return float(_decode(el.findtext("width"))), float(_decode(el.findtext("height")))
    except (TypeError, ValueError):
        return None


def _measured_inset_corners(parent_el, annotation_index):
    """The drawn corners of annotation *annotation_index* (an inset) of the
    panel *parent_el*, in its image pixels, from a real paint; None on failure."""
    try:
        from batoolset.settings.global_settings import set_UI
        set_UI()
        from batoolset.serializations.tools import create_object, element_to_dict
        from .core import _ensure_qapp
        from ..zoom_geometry import measured_inset_corners
        _ensure_qapp()
        props = element_to_dict(parent_el)
        panel = create_object("Image2D", props.get("Image2D", props))
        corners = measured_inset_corners(panel, panel.annotations[annotation_index])
        return [(c.x(), c.y()) for c in corners] if corners else None
    except Exception:
        return None


@mcp.tool()
def connect_roi_to_inset(
    pyf_path: str,
    group_path: list[int],
    image_index: int,
    roi_index: int | None = None,
    inset_index: int | None = None,
    connectors: int = 2,
    line_color: str | int | None = None,
    stroke: float | None = None,
) -> str:
    """Join a rectangular ROI and an inset of the same panel with leader lines
    ("connect the ROI to the inset with 2 lines", "show they are the same
    region"). The lines go from the ROI corners facing the inset to the inset
    corners facing the ROI, computed from where the inset is really drawn —
    never compute the endpoints yourself and never draw them with add_roi_line.

    *roi_index*: annotation_index of the rectangle (get_annotations); omit when
    the panel has one rectangle. *inset_index*: index among the panel's insets
    (list_insets); omit when it has one. *connectors*: 1 or 2 lines.
    *line_color* / *stroke*: default to the ROI's own colour and line width.
    Leader lines already joining these two are replaced, not doubled.
    GUI: image editor → Annotations → Connect ROI ↔ inset.
    """
    from ..zoom_geometry import inset_rect, leader_lines, leader_lines_to_corners
    if connectors not in (1, 2):
        return "ERROR: connectors must be 1 or 2."
    tree, root = _load(pyf_path)
    container, err = _get_container(root, group_path)
    if err:
        return f"ERROR: {err}"
    imgs = [c for c in container if c.tag == "Image2D"]
    if not 0 <= image_index < len(imgs):
        return f"ERROR: image_index {image_index} out of range ({len(imgs)} images)."
    parent = imgs[image_index]
    annots = parent.find("annotations")
    items = list(annots) if annots is not None else []
    rects = [(i, a) for i, a in enumerate(items) if a.tag == "Rectangle2D"]
    insets = [a for a in items if a.tag == "Image2D"]
    # the choices, in the error: a model told only "annotation 1 is not a rectangle ROI"
    # tried every index from 1 to 30 (replay 2026-11-20); the panel had none
    kinds = {"TAText2D": "text", "ScaleBar": "scale bar", "Image2D": "inset", "Rectangle2D": "rectangle ROI"}
    present = ", ".join(f"{i} {kinds.get(a.tag, a.tag)}" for i, a in enumerate(items)) or "none"
    no_rect = ("this panel has no rectangle ROI (its annotations: " + present + "), so there is "
               "nothing to join; do not try other indexes. Draw the box first (add_roi_rect), or tell the user.")
    if roi_index is not None and not any(i == roi_index for i, _ in rects):
        if not rects:
            return f"ERROR: {no_rect} Nothing was changed."
        return (f"ERROR: annotation {roi_index} is not a rectangle ROI; the rectangle ROIs are "
                f"{[i for i, _ in rects]} (annotations: {present}). Nothing was changed.")
    if roi_index is not None:
        rects = [(i, a) for i, a in rects if i == roi_index]
    if len(rects) != 1:
        return ("ERROR: " + (no_rect if not rects else
                f"the panel has {len(rects)} rectangle ROIs: give roi_index "
                f"(one of {[i for i, _ in rects]}).") + " Nothing was changed.")
    # the inset made from this ROI shows its region: with two insets the lines went to
    # the other one (user chat 2026-11-12: "connected to the wrong inset")
    made_from = [k for k, ins in enumerate(insets) if _inset_shows(ins, _rect_box(rects[0][1]))]
    note = ""
    if len(made_from) == 1 and len(insets) > 1:
        if inset_index is not None and inset_index != made_from[0]:
            note = (f" Inset {inset_index} shows another region: joined inset {made_from[0]}, "
                    "the one made from this ROI.")
        inset_index = made_from[0]
    if inset_index is not None:
        if not 0 <= inset_index < len(insets):
            return f"ERROR: inset_index {inset_index} out of range ({len(insets)} insets)."
        insets = [insets[inset_index]]
    if len(insets) != 1:
        return "ERROR: " + ("this panel has no inset." if not insets else
                            f"the panel has {len(insets)} insets: give inset_index (list_insets).")
    roi_i, roi = rects[0]
    inset = insets[0]

    def num(el, tag, default=0.0):
        try:
            return float(_decode(el.findtext(tag)))
        except (TypeError, ValueError):
            return default
    box = tuple(num(roi, t) for t in ("x", "y", "width", "height"))
    parent_size = _xml_raw_size(parent)
    inset_size = _xml_raw_size(inset)
    if not parent_size or not inset_size:
        return "ERROR: the image size is unknown (missing file?): the inset position cannot be computed."
    fraction = num(inset, "fraction_of_parent_image_width_if_image_is_inset", 0.25)
    where = inset_rect(parent_size, _xml_crops(parent), inset_size, _xml_crops(inset),
                       fraction, inset.findtext("placement") or "top right")
    lines = leader_lines(box, where, connectors)
    if num(parent, "theta", 0.0):
        # a rotated panel: ROIs turn with the image, the inset stays upright —
        # measured on a real paint of the panel
        corners = _measured_inset_corners(parent, items.index(inset))
        if corners:
            xs, ys = [c[0] for c in corners], [c[1] for c in corners]
            where = (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
            lines = leader_lines_to_corners(box, corners, connectors)
    color = _color_to_int(line_color) if line_color is not None else int(num(roi, "color", 0xFFFF00))
    width = float(stroke) if stroke is not None else num(roi, "stroke", 1.5) or 1.5

    # earlier leaders between these two (one end on the ROI, the other on the inset) go
    def on_rect(x, y, r, tol=2.0):
        rx, ry, rw, rh = r
        inside = rx - tol <= x <= rx + rw + tol and ry - tol <= y <= ry + rh + tol
        return inside and min(abs(x - rx), abs(x - rx - rw), abs(y - ry), abs(y - ry - rh)) <= tol
    removed = 0
    for a in list(items):
        if a.tag != "Line2D":
            continue
        p1 = (num(a, "x1"), num(a, "y1"))
        p2 = (num(a, "x2"), num(a, "y2"))
        if (on_rect(*p1, box) and on_rect(*p2, where)) or (on_rect(*p2, box) and on_rect(*p1, where)):
            annots.remove(a)
            removed += 1
    # before the inset, so the inset is drawn over their ends
    pos = list(annots).index(inset)
    from ..connectors import xml_attach
    for k, ((x1, y1), (x2, y2)) in enumerate(lines):
        line = _new_roi_line(x1, y1, x2, y2, color, width, 1.0, False, False)
        # sticky: the lines follow the ROI and the inset when either moves (2026-11-12)
        xml_attach(line, roi, inset, box, where)
        annots.insert(pos + k, line)
    _save(tree, pyf_path)
    ends = "; ".join(f"({x1:.0f},{y1:.0f})→({x2:.0f},{y2:.0f})" for (x1, y1), (x2, y2) in lines)
    return (f"{len(lines)} leader line(s) join ROI {roi_i} and the inset (drawn at x={where[0]:.0f}, "
            f"y={where[1]:.0f}, {where[2]:.0f}×{where[3]:.0f} px): {ends}. They stay attached when the "
            "ROI or the inset moves."
            + (f" Replaced {removed} earlier line(s) between them." if removed else "") + note)


@mcp.tool()
def add_connector(
    pyf_path: str,
    group_path: list[int],
    image_index: int,
    from_index: int,
    to_index: int,
    from_site: str = "auto",
    to_site: str = "auto",
    line_color: str | int | None = None,
    stroke: float | None = None,
    arrow: bool = False,
) -> str:
    """A connector: a line between two annotations of the same panel that stays
    attached to them when they move, as connectors do in PowerPoint ("join these
    two ROIs with a line", "connect the box to the label").

    *from_index* / *to_index*: annotation_index of the two shapes (get_annotations):
    rectangle or ellipse ROIs, polygons, texts or an inset. *from_site* /
    *to_site*: where each end sits on its shape's box: "auto" (default, the
    nearest corners or edge middles), "top left", "top", "top right", "right",
    "bottom right", "bottom", "bottom left", "left" or "center".
    *line_color* / *stroke*: default to the first shape's own; *arrow*: an
    arrowhead at the second shape. Nothing is connected unless asked.
    For an ROI and its inset, connect_roi_to_inset draws the usual two leader lines.
    GUI: panel editor → select two shapes → Connect two shapes.
    """
    from ..connectors import SITES, normalise_site, xml_attach
    try:
        from_site, to_site = normalise_site(from_site), normalise_site(to_site)
    except ValueError as exc:
        return f"ERROR: {exc}"
    tree, root = _load(pyf_path)
    container, err = _get_container(root, group_path)
    if err:
        return f"ERROR: {err}"
    imgs = [c for c in container if c.tag == "Image2D"]
    if not 0 <= image_index < len(imgs):
        return f"ERROR: image_index {image_index} out of range ({len(imgs)} images)."
    parent = imgs[image_index]
    annots = parent.find("annotations")
    items = list(annots) if annots is not None else []
    for index in (from_index, to_index):
        if not 0 <= index < len(items):
            return f"ERROR: annotation_index {index} out of range ({len(items)} items; see get_annotations)."
    if from_index == to_index:
        return "ERROR: a connector joins two different shapes."
    first, second = items[from_index], items[to_index]
    boxes = []
    for el in (first, second):
        box = _xml_box(parent, el)
        if box is None:
            return (f"ERROR: annotation {items.index(el)} ({el.tag}) has no box a connector can attach to "
                    "(lines and scale bars cannot be connected).")
        boxes.append(box)
    from ..connectors import _box_sites
    import math
    sites_a, sites_b = _box_sites(boxes[0]), _box_sites(boxes[1])
    pick_a = [sites_a[from_site]] if from_site != "auto" else [v for k, v in sites_a.items() if k != "center"]
    pick_b = [sites_b[to_site]] if to_site != "auto" else [v for k, v in sites_b.items() if k != "center"]
    (x1, y1), (x2, y2) = min(((a, b) for a in pick_a for b in pick_b), key=lambda pair: math.dist(*pair))

    def num(el, tag, default):
        try:
            return float(_decode(el.findtext(tag)))
        except (TypeError, ValueError):
            return default
    color = _color_to_int(line_color) if line_color is not None else int(num(first, "color", 0xFFFF00))
    width = float(stroke) if stroke is not None else (num(first, "stroke", 1.5) or 1.5)
    line = _new_roi_line(x1, y1, x2, y2, color, width, 1.0, bool(arrow), False)
    xml_attach(line, first, second, boxes[0], boxes[1], from_site, to_site)
    annots.append(line)
    _save(tree, pyf_path)
    return (f"Connector added (annotation {len(items)}): from annotation {from_index} ({from_site}) to "
            f"{to_index} ({to_site}), ({x1:.0f},{y1:.0f})→({x2:.0f},{y2:.0f}). It stays attached when either "
            "shape moves; remove it with remove_annotation.")


def _xml_box(parent: ET.Element, el: ET.Element):
    """(x, y, w, h) of an annotation stored in a .pyf, in the panel's image pixels."""
    from ..zoom_geometry import inset_rect
    if el.tag == "Image2D":
        parent_size, inset_size = _xml_raw_size(parent), _xml_raw_size(el)
        if not parent_size or not inset_size:
            return None
        try:
            fraction = float(_decode(el.findtext("fraction_of_parent_image_width_if_image_is_inset")) or 0.25)
        except (TypeError, ValueError):
            fraction = 0.25
        return inset_rect(parent_size, _xml_crops(parent), inset_size, _xml_crops(el), fraction,
                          el.findtext("placement") or "top right")
    if el.tag in ("Rectangle2D", "Ellipse2D", "Square2D", "Circle2D"):
        box = _rect_box(el)
        return box if box[2] > 0 and box[3] > 0 else None
    if el.tag in ("Polygon2D", "PolyLine2D", "Freehand2D"):
        # their points are stored flat in coords_as_list ([x0, y0, x1, y1...]): the tags
        # read here before ('points', 'polygon') do not exist, so every polygon, polyline
        # and freehand ROI was refused (review 2026-12-17)
        try:
            import ast
            from ..mcp_tools.core import _decode as dec
            raw = dec(el.findtext("coords_as_list"))
            values = ast.literal_eval(raw) if isinstance(raw, str) else (raw or [])
            if values and isinstance(values[0], (list, tuple)):
                values = [c for p in values for c in p[:2]]
            xs = [float(v) for v in values[0::2]]
            ys = [float(v) for v in values[1::2]]
            n = min(len(xs), len(ys))
            xs, ys = xs[:n], ys[:n]
            return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)) if xs else None
        except Exception:
            return None
    return None


def _rect_box(rect: ET.Element) -> tuple[float, float, float, float]:
    def num(tag):
        try:
            return float(_decode(rect.findtext(tag)) or 0)
        except (TypeError, ValueError):
            return 0.0
    return tuple(num(t) for t in ("x", "y", "width", "height"))


def _inset_shows(inset: ET.Element, box, tol: float = 3.0) -> bool:
    """True when *inset* shows the source region *box* (x, y, w, h): an inset made
    from that ROI (its crops cut the rest of the same image away)."""
    size = _xml_raw_size(inset)
    if not size:
        return False
    left, right, top, bottom = _xml_crops(inset)
    region = (left, top, size[0] - left - right, size[1] - top - bottom)
    return all(abs(a - b) <= tol for a, b in zip(region, box))


def _inset_leaders(parent: ET.Element, inset: ET.Element):
    """The leader lines that end on *inset* where it is drawn now, with the ROI each
    starts from: [(line, roi)]. Used to redraw them when the inset moves or goes."""
    from ..zoom_geometry import inset_rect
    parent_size, inset_size = _xml_raw_size(parent), _xml_raw_size(inset)
    if not parent_size or not inset_size:
        return []
    try:
        fraction = float(_decode(inset.findtext("fraction_of_parent_image_width_if_image_is_inset")) or 0.25)
    except (TypeError, ValueError):
        fraction = 0.25
    where = inset_rect(parent_size, _xml_crops(parent), inset_size, _xml_crops(inset),
                       fraction, inset.findtext("placement") or "top right")
    annots = parent.find("annotations")
    items = list(annots) if annots is not None else []
    rects = [a for a in items if a.tag == "Rectangle2D"]

    def num(el, tag):
        try:
            return float(_decode(el.findtext(tag)) or 0)
        except (TypeError, ValueError):
            return 0.0

    def on_rect(x, y, r, tol=2.0):
        rx, ry, rw, rh = r
        inside = rx - tol <= x <= rx + rw + tol and ry - tol <= y <= ry + rh + tol
        return inside and min(abs(x - rx), abs(x - rx - rw), abs(y - ry), abs(y - ry - rh)) <= tol
    found = []
    for line in items:
        if line.tag != "Line2D":
            continue
        ends = ((num(line, "x1"), num(line, "y1")), (num(line, "x2"), num(line, "y2")))
        for here, there in (ends, ends[::-1]):
            roi = next((r for r in rects if on_rect(*here, _rect_box(r))), None)
            if roi is not None and on_rect(*there, where):
                found.append((line, roi))
                break
    return found


@mcp.tool()
def list_insets(
    pyf_path: str,
    group_path: list[int],
    image_index: int,
) -> str:
    """List all inset images on a specific panel as JSON.

    *group_path*: [] for free-canvas, [0] for top-level group 0, [0,1] sub-group.
    *image_index*: 0-based index of the parent panel.

    Each entry in the returned array:
      inset_index, filename, placement, size_fraction, border_size, border_color,
      crop_left/right/top/bottom, has_script.

    Use add_inset() to add a new inset, remove_inset() to delete one, and
    set_inset_property() to change any field.
    """
    _, root = _load(pyf_path)
    container, err = _get_container(root, group_path)
    if err:
        return f"ERROR: {err}"
    imgs = [c for c in container if c.tag == "Image2D"]
    if not 0 <= image_index < len(imgs):
        return f"ERROR: image_index {image_index} out of range ({len(imgs)} images)."

    insets = _get_insets(imgs[image_index])
    if not insets:
        return "No insets on this image. Use add_inset() to add one."

    result = []
    for ii, ins in enumerate(insets):
        fn = _child_text(ins, "filename")
        script = _child_text(ins, "custom_loading_script")
        result.append({
            "inset_index": ii,
            "filename": fn,
            # placement is a Position — stored as raw text, decode without ""..."" stripping
            "placement": ins.findtext("placement") or "",
            "size_fraction": _decode(ins.findtext("fraction_of_parent_image_width_if_image_is_inset")),
            "border_size":  _decode(ins.findtext("border_size")),
            "border_color": _decode(ins.findtext("border_color")),
            "crop_left":    _decode(ins.findtext("crop_left")),
            "crop_right":   _decode(ins.findtext("crop_right")),
            "crop_top":     _decode(ins.findtext("crop_top")),
            "crop_bottom":  _decode(ins.findtext("crop_bottom")),
            "has_script":   script is not None,
        })
    return json.dumps(result, indent=2, default=str)


@mcp.tool()
def remove_inset(
    pyf_path: str,
    group_path: list[int],
    image_index: int,
    inset_index: int,
) -> str:
    """Remove an inset image from a panel.

    *group_path*: [] for free-canvas, [0] for top-level group 0, [0,1] sub-group.
    *image_index*: 0-based index of the parent panel.
    *inset_index*: 0-based index among the insets (from list_insets()).
    """
    tree, root = _load(pyf_path)
    container, err = _get_container(root, group_path)
    if err:
        return f"ERROR: {err}"
    imgs = [c for c in container if c.tag == "Image2D"]
    if not 0 <= image_index < len(imgs):
        return f"ERROR: image_index {image_index} out of range ({len(imgs)} images)."

    insets = _get_insets(imgs[image_index])
    if not 0 <= inset_index < len(insets):
        return f"ERROR: inset_index {inset_index} out of range ({len(insets)} insets)."

    annots = imgs[image_index].find("annotations")
    # its leader lines go with it (they were left pointing at nothing, 2026-11-12)
    leaders = _inset_leaders(imgs[image_index], insets[inset_index])
    for line, _roi in leaders:
        annots.remove(line)
    annots.remove(insets[inset_index])
    _save(tree, pyf_path)
    loc = "canvas" if not group_path else f"group {group_path}"
    return (f"Inset {inset_index} removed from image {image_index} in {loc}."
            + (f" Its {len(leaders)} leader line(s) were removed too." if leaders else ""))


@mcp.tool()
def set_inset_property(
    pyf_path: str,
    group_path: list[int],
    image_index: int,
    inset_index: int,
    property_name: str,
    value: str | int | float | bool | list | None,
) -> str:
    """Set any property on an inset Image2D.

    Insets share the same field schema as regular panels, so all the same
    property names apply.  Common use cases:

    ┌──────────────────────────────────────────────┬──────────────────────────┐
    │ property_name                                │ example value            │
    ├──────────────────────────────────────────────┼──────────────────────────┤
    │ size_fraction (inset width / parent width)   │ "0.3"  (0 < f <= 1)      │
    │ placement                                    │ "bottom left"            │
    │ border_size                                  │ "5"                      │
    │ border_color                                 │ "16776960"  (yellow)     │
    │ filename                                     │ "/new/path/detail.png"   │
    │ crop_left / crop_right / crop_top / crop_bottom │ "20" (px cut away    │
    │   from that EDGE, not a coordinate: x 275-375 of │  a 650 px image =   │
    │   a 650 px wide image is left 275, right 275)    │  left 275 right 275) │
    │ opacity                                      │ "0.8"                    │
    │ LUTs                                         │ "['GREEN', None, None]"  │
    │ theta                                        │ "45"                     │
    └──────────────────────────────────────────────┴──────────────────────────┘

    *group_path*: [] for free-canvas, [0] for top-level group 0, [0,1] sub-group.
    *image_index*: 0-based index of the parent panel.
    *inset_index*: 0-based index among the insets (from list_insets()).
    *property_name*: a field name as returned by list_insets() (e.g.
    size_fraction) or the exact XML tag name. An unknown name is rejected and
    nothing is changed.
    *value*: new value as a string — auto-encoded (see set_image_property docs).

    The change is saved immediately; the reply gives the value read back from
    the saved file.
    """
    _LAYOUT_FIELDS = {"x", "y", "width", "height", "scale",
                      "__init_called__", "__version__", "extra_user_translation"}
    if property_name in _LAYOUT_FIELDS:
        return (
            f"ERROR: '{property_name}' is a layout field managed by PyFigures — "
            "do not set it directly on an inset."
        )

    tree, root = _load(pyf_path)
    container, err = _get_container(root, group_path)
    if err:
        return f"ERROR: {err}"
    imgs = [c for c in container if c.tag == "Image2D"]
    if not 0 <= image_index < len(imgs):
        return f"ERROR: image_index {image_index} out of range ({len(imgs)} images)."

    insets = _get_insets(imgs[image_index])
    if not 0 <= inset_index < len(insets):
        return f"ERROR: inset_index {inset_index} out of range ({len(insets)} insets)."
    property_name, err = _resolve_image_property(insets[inset_index], property_name)
    if err:
        return err
    if property_name in _LAYOUT_FIELDS:
        return (
            f"ERROR: '{property_name}' is a layout field managed by PyFigures — "
            "do not set it directly on an inset."
        )

    from .core import _property_to_store
    value, err = _property_to_store(property_name, value)
    if err:
        return f"ERROR: {err} Nothing was changed."
    # placement is a Position object — serialised by PyFigures as a plain string
    # (no ""..."" wrapping).  filename always needs the double-quote wrapping.
    # Everything else goes through the smart encoder.
    if property_name == "placement":
        raw = str(value).strip()
        from .core import _placement_error
        bad = _placement_error(raw)
        if bad:
            return f"ERROR: {bad}"
    elif property_name == "filename":
        raw = _encode_str(str(value))
    else:
        raw = _encode_value(value)
    err = _check_property_value(property_name, raw)
    if err:
        return err
    # its leader lines follow it: moved to the top left, they still pointed at the top right
    # and had to be found and removed by hand (user chat 2026-11-12)
    leaders = _inset_leaders(imgs[image_index], insets[inset_index])
    _set_child_text(insets[inset_index], property_name, raw)
    if property_name.startswith("crop_"):
        # crops are margins cut from each side, not coordinates: a model set
        # crop_right=375 meaning "up to x 375" next to crop_left=275 on a
        # 650 px image, and the inset became 0 px wide, invisible (2026-11-06).
        # The same check as set_image_property / transform_image.
        from .core import _crop_fit_error
        crop_err = _crop_fit_error(insets[inset_index])
        if crop_err:
            return (f"ERROR: {crop_err} For an inset made from an ROI: move/resize the ROI, then "
                    "remove_inset and roi_to_inset again. "
                    "Nothing was changed.")
    annots = imgs[image_index].find("annotations")
    redraw = {}
    for line, roi in leaders:
        annots.remove(line)
        entry = redraw.setdefault(id(roi), [roi, 0, line])
        entry[1] += 1
    _save(tree, pyf_path)
    stored = _stored_image_property(pyf_path, group_path, image_index, property_name,
                                    inset_index=inset_index)
    redrawn = 0
    for roi, count, line in redraw.values():
        box = _rect_box(roi)
        _, fresh = _load(pyf_path)
        container_now, _err = _get_container(fresh, group_path)
        items = list([c for c in container_now if c.tag == "Image2D"][image_index].find("annotations"))
        index = next((k for k, a in enumerate(items) if a.tag == "Rectangle2D" and _rect_box(a) == box), None)
        if index is None:
            continue
        try:
            colour = int(float(_decode(line.findtext("color"))))
        except (TypeError, ValueError):
            colour = None
        try:
            stroke = float(_decode(line.findtext("stroke")))
        except (TypeError, ValueError):
            stroke = None
        reply = connect_roi_to_inset(pyf_path, group_path, image_index, roi_index=index,
                                     inset_index=inset_index, connectors=min(2, count),
                                     line_color=colour, stroke=stroke)
        if not str(reply).startswith("ERROR"):
            redrawn += min(2, count)
    loc = "canvas" if not group_path else f"group {group_path}"
    return (
        f"Inset {inset_index} on image {image_index} in {loc}: "
        f"{property_name} = {stored} (read back from the saved file)"
        + (f"; its {redrawn} leader line(s) were redrawn to its new position" if redrawn else "")
    )


# ---------------------------------------------------------------------------
# Row / column label MCP tools
# ---------------------------------------------------------------------------

# Map user-facing orientation names to internal TAText2D text_orientation values
_TEXT_ORIENT_MAP = {
    "horizontal":        "None",
    "vertical":          _encode_str("Y"),
    "vertical_flipped":  _encode_str("-Y"),
}


def _new_text_label_image2d(label_text: str, text_orientation: str = "horizontal") -> ET.Element:
    """Create an Image2D with isText=True used as a label cell in a text row."""
    img = ET.Element("Image2D")
    for tag, val in [
        ("x",           "0.0"),
        ("y",           "0.0"),
        ("width",       "512.0"),
        ("height",      "256.0"),
        ("filename",    "None"),
        ("custom_loading_script", "None"),
        ("crop_left",   "0"),
        ("crop_right",  "0"),
        ("crop_top",    "0"),
        ("crop_bottom", "0"),
        ("line_style",  "None"),
        ("placement",   "top right"),
        ("fraction_of_parent_image_width_if_image_is_inset", "0.25"),
        ("border_size", "None"),
        ("border_color","16777215"),
        ("color",       "16776960"),
        ("fill_color",  "None"),
        ("stroke",      "0.65"),
        ("opacity",     "1"),
        ("isSet",       "False"),
        ("scale",       "1"),
        ("theta",       "None"),
        ("incompressible_width",  "0"),
        ("incompressible_height", "0"),
        ("immutable",   "False"),
        ("__init_called__", "True"),
        ("__version__", "1.0"),
        ("translation", "PyQt6.QtCore.QPointF()"),
        ("isText",      "True"),
    ]:
        ET.SubElement(img, tag).text = val
    # extra_user_translation: two empty <int/> elements (x, y offsets)
    etu = ET.SubElement(img, "extra_user_translation")
    ET.SubElement(etu, "int")
    ET.SubElement(etu, "int")

    ann = ET.SubElement(img, "annotations")
    ta = _new_tatext2d(label_text, placement="center_h center_v")
    # Override text_orientation to the requested style
    to_el = ta.find("text_orientation")
    if to_el is not None:
        to_el.text = _TEXT_ORIENT_MAP.get(text_orientation, "None")
    ann.append(ta)
    return img


def _find_group_index_in_root(root: ET.Element, group_path: list[int]) -> int:
    """Return the index of the target Group inside root (among ALL children, not just Groups)."""
    target, err = _navigate_group(root, group_path)
    if err:
        return -1
    for i, child in enumerate(root):
        if child is target:
            return i
    return -1


@mcp.tool()
def add_label_row(
    pyf_path: str,
    group_path: list[int],
    labels: list[str] | str,
    position: str = "above",
    text_orientation: str = "horizontal",
) -> str:
    """Add a row of text labels above or below a group.

    This creates a separate label-row Group immediately adjacent to the target
    group — exactly what PyFigures does when you right-click a panel row and
    choose "Above / Below the row".

    *group_path*: must be a top-level group, i.e. [0], [1], …
    *labels*: the text(s) to display.

      - A **list** of strings assigns one label per column in the target group
        (e.g. ["WT", "KO", "Rescue"] for a 3-image row).  The list length must
        match the number of non-label children in that group.
      - A **single string** creates one label that spans the entire row (useful
        when you want one header above a multi-image panel).

    *position*: "above" (default) or "below".
    *text_orientation*: "horizontal" (default), "vertical", or "vertical_flipped".

    Example::

        # Add column headers "WT", "KO" above a 2-image row
        add_label_row("fig.pyf", [0], ["WT", "KO"], position="above")

        # Single centred header below the row
        add_label_row("fig.pyf", [0], "Figure 1", position="below")
    """
    position = position.strip().lower()
    if position not in ("above", "below"):
        return "ERROR: position must be 'above' or 'below'."
    if text_orientation not in _TEXT_ORIENT_MAP:
        return f"ERROR: text_orientation must be one of {list(_TEXT_ORIENT_MAP)}."
    if len(group_path) != 1:
        return "ERROR: add_label_row only supports top-level groups (group_path length must be 1)."

    tree, root = _load(pyf_path)
    grp, err = _navigate_group(root, group_path)
    if err:
        return f"ERROR: {err}"

    # Count non-label children to know how many label cells to create
    content = grp.find("content")
    content_children = list(content) if content is not None else []
    non_label_count = sum(
        1 for c in content_children
        if c.tag in ("Image2D", "Group") and c.findtext("isText", "False") not in ("True",)
    )

    grp_orient = (_child_text(grp, "orientation") or "X").upper()
    # Resolve labels list
    if isinstance(labels, str):
        labels_list = [labels]
    else:
        labels_list = list(labels)
        if grp_orient == "Y" and len(labels_list) != 1:
            # the GUI gives a column one header (associate_text_row)
            return ("ERROR: group is a column (vertical): a label row above or below it "
                    "holds one header — pass a single string.")
        if grp_orient != "Y" and len(labels_list) != non_label_count:
            return (
                f"ERROR: {non_label_count} non-label children in the group but "
                f"{len(labels_list)} label(s) supplied. "
                "Provide one label per child, or a single string for a spanning header."
            )

    spacing = _child_text(grp, "space") or 3
    new_id = _next_group_id(root)

    # isText value on the label-row Group describes where the CONTENT is relative to it
    istext_val = _encode_str("above" if position == "below" else "below")

    # Build the label-row Group
    label_grp = ET.Element("Group")
    content_el = ET.SubElement(label_grp, "content")
    for lbl in labels_list:
        content_el.append(_new_text_label_image2d(lbl, text_orientation))
    for tag, val in [
        ("space",       str(spacing)),
        # always a row, as the GUI builds it: a vertical label row's layout
        # divided by zero and sent every panel below it to y = 1e30
        ("orientation", _encode_str("X")),
        ("size",        "512.0"),
        ("ID",          str(new_id)),
        ("fill_color",  "None"),
        ("immutable",   "False"),
        ("isText",      istext_val),
    ]:
        ET.SubElement(label_grp, tag).text = val

    # Find the index of the target group in root and insert accordingly
    root_idx = _find_group_index_in_root(root, group_path)
    if root_idx < 0:
        return "ERROR: could not locate group in root."
    if position == "above":
        root.insert(root_idx, label_grp)
        new_label_path = [group_path[0]]   # inserted before → same index
    else:
        root.insert(root_idx + 1, label_grp)
        new_label_path = [group_path[0] + 1]

    _save(tree, pyf_path, recompute=True)
    loc = f"group {group_path}"
    texts_preview = ", ".join(f'"{l}"' for l in labels_list[:4])
    if len(labels_list) > 4:
        texts_preview += f" … ({len(labels_list)} total)"
    # the row is a top-level group of its own: every later group moved one index
    first_moved = group_path[0] + (0 if position == "above" else 1)
    target_now = group_path[0] + (1 if position == "above" else 0)
    return (
        f"Label row added {position} {loc} (new path {new_label_path}): "
        f"{texts_preview}. Top-level groups from [{first_moved}] on moved down one "
        f"index (the labelled group is now [{target_now}]); use the new paths."
    )


@mcp.tool()
def add_side_label(
    pyf_path: str,
    group_path: list[int],
    label: str,
    position: str = "left",
    text_orientation: str = "auto",
) -> str:
    """Add a side text label to the left/right (or top/bottom) of a group.

    A side label is a special Image2D with isText=True inserted as the first or
    last element of the group's content — exactly what PyFigures produces when
    you choose "Left / top of row/col" or "Right / bottom of row/col".

    For a **horizontal row** (orientation=X):
      - position="left"  → label appears to the LEFT of all images.
      - position="right" → label appears to the RIGHT of all images.

    For a **vertical column** (orientation=Y):
      - position="top"   → label appears ABOVE all images.
      - position="bottom"→ label appears BELOW all images.

    Aliases: "left"="top", "right"="bottom" are both accepted for either orientation.

    *group_path*: [] for free-canvas, [0] for top-level group 0, [0,1] sub-group.
    *label*: text string (plain or Qt HTML).
    *text_orientation*: "auto" (default, chooses based on group orientation),
                        "horizontal", "vertical", or "vertical_flipped".

    Example::

        # Add a vertical label to the left of a horizontal row of images
        add_side_label("fig.pyf", [0], "Condition A", position="left")

        # Add a horizontal label below a vertical column
        add_side_label("fig.pyf", [1], "n = 5", position="bottom")
    """
    position = position.strip().lower()
    if position not in ("left", "right", "top", "bottom"):
        return "ERROR: position must be 'left', 'right', 'top', or 'bottom'."
    from .core import _html_to_plain
    # an empty label still takes a strip of the row (a blank gap)
    if not _html_to_plain(str(label or "")).strip():
        return "ERROR: label is empty: give the text to show beside the group."

    tree, root = _load(pyf_path)
    container, err = _get_container(root, group_path)
    if err:
        return f"ERROR: {err}"

    # Determine group orientation to auto-select text direction
    if group_path:
        grp, _ = _navigate_group(root, group_path)
        grp_orient = (_child_text(grp, "orientation") or "X").upper() if grp is not None else "X"
    else:
        grp_orient = "X"

    if text_orientation == "auto":
        # Match what ezfig.py does: -Y for X-group, X for Y-group
        resolved_orient = "vertical_flipped" if grp_orient == "X" else "horizontal"
    else:
        resolved_orient = text_orientation
    if resolved_orient not in _TEXT_ORIENT_MAP:
        return f"ERROR: text_orientation must be one of {list(_TEXT_ORIENT_MAP)} or 'auto'."

    label_img = _new_text_label_image2d(label, resolved_orient)
    # a side label is a narrow strip beside the panels, not a 512 x 256 cell:
    # with that placeholder the label took the whole row width and, with no
    # spacing to absorb the rounding, the layout divided by zero
    across = "width" if resolved_orient.startswith("vertical") else "height"
    _set_child_text(label_img, across, "15.0")

    if position in ("left", "top"):
        container.insert(0, label_img)
    else:
        container.append(label_img)

    _save(tree, pyf_path, recompute=True)
    loc = "canvas" if not group_path else f"group {group_path}"
    return f"Side label '{label}' added to the {position} of {loc}."


@mcp.tool()
def list_label_rows(pyf_path: str) -> str:
    """List all text-row / label-row Groups in the figure as JSON.

    Returns every Group whose isText field is not False — these are the text
    rows that appear above, below, or beside content rows.  Each entry includes:

      group_index (position in top-level list), group_path, position_hint
      (decoded isText value, e.g. "above"/"below"), and labels (list of plain
      text strings for each label cell).

    Use add_label_row() to add new label rows and remove_label_row() to delete.
    """
    _, root = _load(pyf_path)
    result = []
    gi = 0
    for raw_idx, child in enumerate(root):
        if child.tag != "Group":
            continue
        ist = child.findtext("isText", "False")
        is_label = ist not in ("False", "")
        if is_label:
            content = child.find("content")
            labels = []
            if content is not None:
                for img in content:
                    if img.tag == "Image2D":
                        ann = img.find("annotations")
                        if ann is not None:
                            for ta in ann.findall("TAText2D"):
                                plain = _html_to_plain(_child_text(ta, "text") or "")
                                orient = _decode(ta.findtext("text_orientation"))
                                labels.append({"text": plain, "text_orientation": orient})
            result.append({
                "group_index": gi,
                "group_path": [gi],
                "position_hint": _decode(ist),
                "labels": labels,
            })
        gi += 1
    if not result:
        return "No label-row groups found. Use add_label_row() to add one."
    return json.dumps(result, indent=2, default=str)


@mcp.tool()
def remove_label_row(pyf_path: str, group_path: list[int]) -> str:
    """Remove a label-row Group from the figure.

    *group_path*: the path of the label-row group to remove, e.g. [1].
    Use list_label_rows() or describe_figure() to identify the correct path.

    Returns an error if the target group is not a label row (isText != False) —
    use remove_group() to delete regular content groups.
    """
    if len(group_path) != 1:
        return "ERROR: remove_label_row only operates on top-level groups."
    tree, root = _load(pyf_path)
    grp, err = _navigate_group(root, group_path)
    if err:
        return f"ERROR: {err}"
    ist = grp.findtext("isText", "False")
    if ist in ("False", ""):
        return (
            f"ERROR: group {group_path} is not a label row (isText={ist!r}). "
            "Use remove_group() to remove regular content groups."
        )
    root.remove(grp)
    _save(tree, pyf_path, recompute=True)
    return f"Label-row group {group_path} removed."


@mcp.tool()
def match_physical_scale(
    pyf_path: str,
    panels: list[str | list[int]] | None = None,
    method: str = "crop",
    um_per_mm: float | None = None,
    trust_1_um_per_px: bool = False,
) -> str:
    """Show image panels at the same physical scale (same µm per mm on the page: "same magnification").

    Pixel sizes are never changed; the panels are cropped, centred on what they show now.

    *panels*: letters ("B"), "#3" (third panel in reading order) or [group..., image index];
      default: every calibrated image panel. A named panel without a pixel size is refused;
      by default such panels are left out and named in the reply.
    *method*: "crop" = every panel keeps its place and size on the page: the most magnified
      one stays as it is and the others are cropped to its scale. "resize" = rows that are too
      magnified are made narrower first, so only differences INSIDE a row are cropped (the
      panels of a row share one height); the rows then have different widths.
    *um_per_mm*: the scale wanted, e.g. 10 = 1 mm on the page shows 10 µm (default: the
      smallest change). Useful to give several figures the same scale.
    *trust_1_um_per_px*: a stored size of exactly 1 is what an image without calibration
      reads as, so it does not count; True only if the USER says it really is 1 µm per pixel.

    The reply says what each panel lost: tell the user. check_scale_consistency only measures.

    Example::

        match_physical_scale("fig.pyf", panels=["A", "C"])
    """
    from .. import same_scale
    if method not in ("crop", "resize"):
        return f"ERROR: method must be 'crop' or 'resize', not {method!r}. Nothing was changed."
    if um_per_mm is not None and not (math.isfinite(um_per_mm) and um_per_mm > 0):
        return "ERROR: um_per_mm must be a positive number. Nothing was changed."
    if panels is not None and not panels:
        return "ERROR: panels is empty: name the panels, or leave it out for every calibrated panel. Nothing was changed."
    with open(pyf_path, encoding="utf-8") as f:
        before = f.read()
    tree, root = _load(pyf_path)
    try:
        chosen, left_out, changed = same_scale.match(root, panels, method, um_per_mm, trust_1_um_per_px)
    except same_scale.ScaleError as e:
        return f"ERROR: {e}"
    if changed:
        _save(tree, pyf_path, recompute=True)
    # measured again on the saved file: never reported from the computation alone
    scales = same_scale.measure(_load(pyf_path)[1], chosen)
    off = max(scales) / min(scales) - 1
    if changed and off > 2 * max(c.tolerance() for c in chosen):
        _atomic_write_text(pyf_path, before)
        return (f"ERROR: the panels could not be brought closer than {off:.1%} to one scale in this layout; "
                "the figure was put back as it was.")
    skipped = ("\nLeft out: " + "; ".join(f"{p.name}: {why}" for p, why in left_out) + ".") if left_out else ""
    mean = sum(scales) / len(scales)
    scale = f"1 mm on the page shows {mean:.4g} µm (the panels agree within {max(off, 0.0001):.2%}, whole pixels)"
    if not changed:
        return f"Already at the same scale, nothing was changed: {scale}.{skipped}"
    from .app import _warn
    for c in chosen:
        n = same_scale.hidden_annotations(c)
        if n:
            _warn(f"{c.panel.name}: {n} drawing(s) or text(s) are now outside what it shows.")
        if same_scale.bar_too_long(c):
            _warn(f"{c.panel.name}: its scale bar is longer than what it shows now; use a shorter bar "
                  "(set_scale_bar_all gives every panel the same).")
    lines = "\n".join("- " + same_scale.describe(c) for c in chosen)
    narrower = " The rows were made narrower." if method == "resize" else ""
    return f"Same scale: {scale}.{narrower}\n{lines}{skipped}"


@mcp.tool()
def add_time_stamps(
    pyf_path: str,
    panels: list[str | list[int]] | None = None,
    interval: float | None = None,
    unit: str | None = None,
    start: float = 0.0,
    time_zero: int = 0,
    corner: str = "top right",
    color: str | int = "auto",
    font_pt: float | None = None,
) -> str:
    """Write the time of the frame shown on time-lapse panels: "0 min", "5 min", "10 min"...

    time = *start* + (frame shown - *time_zero*) x interval. Stamping again replaces the stamps
    (a montage's own ones too). add_stack_montage makes a montage with stamps in one call.

    *panels*: letters ("B"), "#3" (third panel in reading order) or [group..., image index];
      default: every panel showing an image file with a time axis.
    *interval*, *unit*: time between two frames, in "s", "min", "h" (or "ms"). Default: the
      file's own interval; *unit* alone converts it. Never guess an interval: ask the user.
    *start*: time of frame *time_zero*, in the same unit (-10 for 10 min before treatment).
    *time_zero*: the frame (0 = the first of the file) whose time is *start*.
    *corner*: "top left", "top right", "bottom left" or "bottom right".
    *color*: "auto" = white or black, whichever reads on the image; or a name / #rrggbb.
    *font_pt*: true size on the page; default the size of the figure's other labels.
    """
    from .. import time_stamps
    err = _corner_error(corner)
    if err:
        return f"ERROR: {err}. Nothing was changed."
    words = str(corner).lower().replace("-", " ").replace("_", " ").split()
    corner = " ".join(sorted(words, key=lambda w: w in ("left", "right")))
    if unit is not None:
        known = time_stamps.unit_name(unit)
        if known is None:
            return f"ERROR: unit must be s, min or h (or ms), not {unit!r}. Nothing was changed."
        unit = known
    if interval is not None and not (math.isfinite(interval) and interval > 0):
        return "ERROR: interval must be a positive number. Nothing was changed."
    if interval is not None and unit is None:
        return "ERROR: give the unit of the interval (s, min or h). Nothing was changed."
    if not math.isfinite(start) or (font_pt is not None and not (math.isfinite(font_pt) and font_pt > 0)):
        return "ERROR: start must be a number and font_pt a positive number. Nothing was changed."
    if panels is not None and not panels:
        return "ERROR: panels is empty: name the panels, or leave it out for every time-lapse panel. Nothing was changed."
    tree, root = _load(pyf_path)
    try:
        done, _skipped = time_stamps.add(root, panels, interval, unit, float(start), int(time_zero), corner, color,
                                         font_pt)
    except ValueError as e:            # StampError, or a colour that does not exist
        text = str(e)
        return f"ERROR: {text}" + ("" if "Nothing was changed" in text else " Nothing was changed.")
    _save(tree, pyf_path)
    return (f"Time stamps written ({corner}): " + "; ".join(f"{p.name}: {text}" for p, text in done)
            + ". A stamp follows the frame its panel shows, also in an exported movie.")
