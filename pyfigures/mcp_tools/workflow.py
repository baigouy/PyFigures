"""PyFigures MCP tools — Folder-to-figure workflows: scan, create from folder, draft figure, auto-configure images.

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
from batoolset.img import is_image_file, sorted_like_file_browser, has_no_extension
from .app import (
    mcp,
)
from .core import (
    _figure_font,
    _restyle_letters,
    _apply_scalebar_to_img,
    _child_text,
    _corner_brightness,
    _decode,
    _iter_panel_elements,
    _length_unit_factor,
    _load,
    _new_tatext2d,
    _save,
    _scale_bar_legend_html,
    _scale_bar_length_error,
    _set_child_text,
    _top_groups,
    _unreadable_image,
    letter_colours,
)
from .structure import (
    add_image,
    create_figure,
    resize_figure,
)
from .content import (
    _DATA_PLOT_KINDS,
    add_data_plot,
)
from .overlays import (
    _default_bar_label,
    set_figure_caption,
)

# ===========================================================================
# Folder-to-figure workflow
# ===========================================================================


_FLUORESCENCE_LUTS: dict[int, list[str]] = {
    1: ["GRAY"],
    2: ["GREEN", "RED"],
    3: ["BLUE", "GREEN", "RED"],
    4: ["BLUE", "GREEN", "RED", "CYAN"],
    5: ["BLUE", "GREEN", "RED", "CYAN", "MAGENTA"],
}
_FLUOR_CYCLE = ["BLUE", "GREEN", "RED", "CYAN", "MAGENTA", "YELLOW", "ORANGE", "PURPLE"]


def _luts_for_preset(preset: str, n_channels: int) -> list[str] | None:
    """Return a LUT list for *n_channels* under *preset*, or None to skip."""
    if preset == "none":
        return None
    if preset == "gray":
        return ["GRAY"] * n_channels
    if preset == "rgb":
        base = ["RED", "GREEN", "BLUE"]
        return (base + ["DEFAULT"] * max(0, n_channels - 3))[:n_channels]
    # fluorescence (default)
    if n_channels in _FLUORESCENCE_LUTS:
        return _FLUORESCENCE_LUTS[n_channels]
    return [_FLUOR_CYCLE[i % len(_FLUOR_CYCLE)] for i in range(n_channels)]


def _try_read_image_info(filepath: str) -> dict:
    """Try to read channel count and pixel size from an image file.

    Returns a dict with any of: channels (int), px_to_unit (µm per pixel), unit ("µm").
    Returns {} on failure or for unsupported formats.  Only .tif/.tiff files
    are currently supported (requires tifffile, which is already a dependency).
    """
    if not os.path.isfile(filepath):
        return {}
    if Path(filepath).suffix.lower() not in (".tif", ".tiff"):
        return {}
    try:
        import tifffile  # already a project dependency
        from pyfigures.stack_info import _norm_unit
        with tifffile.TiffFile(filepath) as tif:
            info: dict = {}
            ij = tif.imagej_metadata or {}
            # Channel count: prefer ImageJ metadata, then series axes, then heuristic
            if "channels" in ij:
                info["channels"] = max(1, int(ij["channels"]))
            elif tif.series:
                axes = tif.series[0].axes.upper()
                shape = tif.series[0].shape
                if "C" in axes:
                    info["channels"] = shape[axes.index("C")]
                elif len(shape) == 2:
                    info["channels"] = 1
                elif len(shape) >= 3:
                    # Heuristic: small leading dim is likely channels
                    info["channels"] = shape[0] if 1 <= shape[0] <= 6 else 1
            # Pixel size: ImageJ unit string + XResolution TIFF tag
            unit_str = ij.get("unit", "")
            if unit_str and tif.pages:
                page = tif.pages[0]
                xr = page.tags.get("XResolution")
                if xr is not None:
                    val = xr.value
                    if isinstance(val, tuple) and len(val) == 2 and val[0] and val[1]:
                        px_per_unit = val[0] / val[1]
                        # in µm, as pixel sizes are stored (65 nm/px was read as 65 µm/px); a
                        # unit that is no length known here ("pixel", "inch") is no calibration
                        factor = _length_unit_factor(_norm_unit(str(unit_str).replace("Âµ", "µ")))
                        if px_per_unit > 0 and factor:
                            info["px_to_unit"] = factor / px_per_unit
                            info["unit"] = "µm"
            return info
    except Exception:
        return {}


def _collect_image_files(
    folder: str,
    pattern: str = "*",
    recursive: bool = False,
) -> list[str]:
    """Return the image files in *folder* matching *pattern*, in the order the
    system's file browser shows them ("the first 20 files" = the first 20 there).

    When *pattern* is the catch-all ``"*"``, files are further filtered to
    known image extensions.  Provide an explicit pattern like ``"*.tif"`` to
    bypass that extension filter.
    *recursive*: when True, also descend into immediate sub-directories.
    """
    folder = os.path.normpath(folder)
    if not os.path.isdir(folder):
        return []

    catch_all = pattern.strip() in ("*", "**", "")
    files: list[str] = []

    walker = os.walk(folder) if recursive else [(folder, [], os.listdir(folder))]
    for dirpath, _dirs, filenames in walker:
        for name in filenames:
            fpath = os.path.join(dirpath, name)
            if not os.path.isfile(fpath):
                continue
            if not fnmatch.fnmatch(name.lower(), pattern.lower()):
                continue
            if catch_all and not is_image_file(fpath):      # the formats the GUI drop takes (no extension: by content)
                continue
            files.append(fpath)
    return _browser_order(files)


def _browser_order(paths: list[str]) -> list[str]:
    """The file browser's order (Explorer: case-insensitive, numbers by value);
    a case-sensitive sort put every lowercase name after all capitalised ones."""
    return sorted_like_file_browser(paths)


def _file_kind(path: str) -> str:
    """What a non-image file is to a figure: "table" (a plot or a table panel),
    "script" (a panel drawn by Python), "text", or "other" (cannot be placed).
    A file with no extension is judged by its content."""
    from pyfigures.plot_tables import is_plot_table
    low = path.lower()
    if is_plot_table(path):
        return "table"
    if low.endswith(".py"):
        return "script"
    if low.endswith((".txt", ".md", ".tex", ".json", ".xml", ".log")):
        return "text"
    if has_no_extension(path):
        try:
            with open(path, "rb") as f:
                head = f.read(4096)
            head.decode("utf-8")
            return "text" if b"\x00" not in head else "other"
        except (OSError, UnicodeDecodeError):
            return "other"
    return "other"


_TABLE_EXTS = (".csv", ".tsv", ".xlsx", ".xlsm", ".xls")


def _other_files(folder: str) -> list[str]:
    """The folder's files that are not images (tables, text, movies PyFigures
    cannot open...), lock and hidden files left out."""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return _browser_order([os.path.join(folder, n) for n in names
                           if not n.startswith(("~$", ".")) and os.path.isfile(os.path.join(folder, n))
                           and not is_image_file(os.path.join(folder, n))])


MAX_AUTO_COLUMNS = 5          # images per row chosen automatically (more only when asked)


def _auto_grid(n: int) -> tuple[int, int]:
    """Return (num_cols, num_rows) for *n* images in a near-square landscape grid,
    never more than MAX_AUTO_COLUMNS per row (a row of more is hard to read;
    the user's choice, 2026-11-16: an explicit num_cols still gives more)."""
    if n <= 1:
        return (1, 1)
    base = max(1, round(math.sqrt(n)))
    best: tuple[int, int] = (min(n, MAX_AUTO_COLUMNS), math.ceil(n / min(n, MAX_AUTO_COLUMNS)))
    best_score: float = float("inf")
    top = min(n, base + 3, MAX_AUTO_COLUMNS)
    for cols in range(min(max(1, base - 2), top), top + 1):
        rows = math.ceil(n / cols)
        empty = cols * rows - n
        aspect = cols / max(1, rows)
        # Penalise wasted slots heavily; prefer aspect ratio ≈ 1.5 (landscape)
        score = empty * 10.0 + abs(aspect - 1.5)
        if score < best_score:
            best_score = score
            best = (cols, rows)
    return best


@mcp.tool()
def scan_folder(folder: str, pattern: str = "*", sample: int = 0, seed: int | None = None) -> str:
    """Scan a folder for image files and return layout suggestions as JSON.

    The returned object contains:

    - ``files``: naturally sorted list of matched image paths
    - ``count``: number of matched files
    - ``subfolders``: dict mapping sub-folder name → file list (only when image
      files exist directly inside immediate sub-directories)
    - ``layout_suggestions``: list of layout objects ready for
      ``create_figure_from_folder``, each with ``name``, ``layout``,
      ``num_cols``, ``num_rows`` (and ``groups`` for the subfolder suggestion)

    *pattern*: shell glob to filter filenames.  Default ``"*"`` restricts to
    known image extensions (.tif, .tiff, .lif, .czi, .nd2, .jpg, .png, …).
    Use ``"*.tif"`` or ``"MAX_*.tif"`` for tighter control.

    *sample*: for "N random images from this folder", N: ``random_sample``
    then lists N files drawn at random (really random, not the first N of
    the sorted list); add exactly those, all in one add_image batch.
    *seed* makes the draw repeatable.

    **Typical workflow**::

        scan_folder("/data/exp1")          # preview files and pick a layout
        create_figure_from_folder(
            "/data/exp1/fig.pyf", "/data/exp1",
            layout="grid", num_cols=3)
        auto_configure_images("/data/exp1/fig.pyf")
    """
    if not os.path.isdir(folder):
        return json.dumps({"error": f"Folder not found: {folder}"}, ensure_ascii=False)

    files = _collect_image_files(folder, pattern)
    n = len(files)

    # Detect immediate sub-directories that contain matching image files
    subfolders: dict[str, list[str]] = {}
    try:
        for entry in sorted(os.listdir(folder)):
            sub_path = os.path.join(folder, entry)
            if os.path.isdir(sub_path):
                sub_files = _collect_image_files(sub_path, pattern)
                if sub_files:
                    subfolders[entry] = sub_files
    except OSError:
        pass

    suggestions: list[dict] = []
    if n > 0:
        seen: set[tuple[int, int]] = set()

        def _add(name: str, layout: str, cols: int, rows: int,
                 extra: dict | None = None) -> None:
            key = (cols, rows)
            if layout == "grid" and key in seen:
                return
            seen.add(key)
            entry: dict = {"name": name, "layout": layout,
                           "num_cols": cols, "num_rows": rows}
            if extra:
                entry.update(extra)
            suggestions.append(entry)

        auto_c, auto_r = _auto_grid(n)
        if auto_c > 1 and auto_r > 1:
            _add(f"{auto_c}×{auto_r} grid (auto)", "grid", auto_c, auto_r)
        _add(f"Single row of {n}", "row", n, 1)
        _add(f"Single column of {n}", "column", 1, n)

        base = max(1, round(math.sqrt(n)))
        for c in range(max(1, base - 2), min(n, base + 4) + 1):
            r = math.ceil(n / c)
            if c > 1 and r > 1:
                _add(f"{c}×{r} grid", "grid", c, r)

        if subfolders:
            suggestions.append({
                "name": f"Grouped by subfolder ({len(subfolders)} group(s))",
                "layout": "subfolder",
                "num_cols": None,
                "num_rows": None,
                "groups": {k: len(v) for k, v in subfolders.items()},
            })

    out = {"folder": folder}
    others = _other_files(folder) if pattern.strip() in ("*", "**", "") else []
    if others:
        # "the first 20 files" took 20 images: the spreadsheets among them were never seen, and
        # a note after the 57 paths was not read either (chats 2026-11-19): it comes first
        kinds = [_file_kind(f) for f in others]
        tables = [os.path.basename(f) for f, k in zip(others, kinds) if k == "table"]
        out["other_files_note"] = (
            f"files lists the {n} images only; the folder also holds {len(others)} other file(s)"
            + (f", tables among them: {', '.join(tables[:10])}" if tables else "")
            + ". When the user says files (not images), add them with add_folder_files(folder, "
            "first=N) in one call: it takes all_files_in_order, tables as data plots. A file "
            "with no extension is judged by its content.")
        out["other_files"] = [{"file": f, "kind": k} for f, k in zip(others, kinds)]
        out["all_files_in_order"] = [os.path.basename(f) for f in _browser_order(files + others)]
    out.update({"count": n, "files": files, "subfolders": subfolders, "layout_suggestions": suggestions})
    if sample and sample > 0:
        # "10 randomly selected images": a model took the first files of the sorted list
        import random
        out["random_sample"] = random.Random(seed).sample(files, min(int(sample), n))
        out["random_sample_note"] = (f"{len(out['random_sample'])} of {n} files drawn at random"
                                     + (f" (seed {seed})" if seed is not None else "")
                                     + ": add exactly these, in one add_image batch.")
    return json.dumps(out, ensure_ascii=False, indent=2)


@mcp.tool()
def add_folder_files(pyf_path: str, folder: str, first: int = 0, names: list[str] | None = None,
                     pick: str = "first", images_only: bool = False) -> str:
    """Add a folder's FILES to the figure in one call: images as image panels, tables
    (CSV, TSV, Excel, also with no extension) as data plots, in the file browser's order.

    "the first 20 files of this folder" = first=20 (every file counts, a table too);
    "5 random images from this folder" = first=5, pick="random", images_only=True;
    *names*: only these files (their names, in the order given); neither = every file.
    Files that cannot be placed (notes, XML...) are named in the reply, not added.
    Then add_table_panel / edit_data_plot change a table's panel if asked.
    """
    # chats 2026-11-19: told three times that "files" include the tables, the model still
    # added 20 images; one operation that takes the files in their order cannot skip them
    if not os.path.isdir(folder):
        return f"ERROR: Folder not found: {folder}"
    if pick not in ("first", "random"):
        return f"ERROR: pick must be 'first' or 'random' (got {pick!r}). Nothing was changed."
    everything = _browser_order(_collect_image_files(folder) + ([] if images_only else _other_files(folder)))
    if pick == "random" and not names:
        # chat 2026-11-23: "5 random images from <folder>" had only draft_figure (a new file)
        import random
        n = int(first) if first and int(first) > 0 else len(everything)
        everything = _browser_order(random.sample(everything, min(n, len(everything))))
    if names:
        by_name = {os.path.basename(p).lower(): p for p in everything}
        missing = [n for n in names if os.path.basename(str(n)).lower() not in by_name]
        if missing:
            return (f"ERROR: not in {folder}: {', '.join(map(str, missing[:10]))}. "
                    f"Its files: {', '.join(os.path.basename(p) for p in everything[:40])}")
        chosen = [by_name[os.path.basename(str(n)).lower()] for n in names]
    elif first and int(first) > 0:
        chosen = everything[:int(first)]
    else:
        chosen = everything
    if not chosen:
        return f"ERROR: {folder} holds no files."
    added, plots, tables, left_out, failed = [], [], [], [], []
    for path in chosen:
        name = os.path.basename(path)
        if is_image_file(path):
            res = add_image(pyf_path, [], path)
        elif _file_kind(path) == "table":
            res = add_data_plot(pyf_path, [], path)
            if not str(res).startswith("ERROR"):
                plots.append(name)
            else:
                # no plot fits it on its own (several measures): its numbers as a table panel,
                # so the file is still in; the reply says which plot needs a measure named
                from .content import add_table_panel
                why = str(res)[7:].split("\n")[0][:160]
                res = add_table_panel(pyf_path, [], path, max_rows=12)
                if not str(res).startswith("ERROR"):
                    tables.append(f"{name} ({why})")
        else:
            left_out.append(f"{name} ({_file_kind(path)})")
            continue
        if str(res).startswith("ERROR"):
            failed.append(f"{name}: {str(res)[7:].split(chr(10))[0][:160]}")
        else:
            added.append(name)
    lines = [f"Added {len(added)} of the {len(chosen)} file(s) from {folder}, in the folder's order: "
             + ", ".join(added)]
    if plots:
        lines.append(f"Data plots made from the tables: {', '.join(plots)} (add_table_panel instead if a table "
                     "of the numbers is wanted).")
    if tables:
        lines.append("Shown as a table panel, no plot fitting it on its own: " + "; ".join(tables)
                     + ". Ask the user which measure to plot (add_data_plot with columns) if a plot is wanted.")
    if left_out:
        lines.append(f"Not placed (not an image or a table): {', '.join(left_out)}.")
    if failed:
        lines.append("ERRORS: " + "; ".join(failed[:10]))
    return "\n".join(lines)


# (count, "first" | "random") set by draft_figure for create_figure_from_folder: how many of
# the folder's images it lays out
from contextvars import ContextVar
_PICK: ContextVar = ContextVar("pyfigures_draft_pick", default=None)


@mcp.tool()
def create_figure_from_folder(
    pyf_path: str,
    folder: str,
    pattern: str = "*",
    layout: str = "auto",
    num_cols: int | None = None,
    num_rows: int | None = None,
    group_by: str = "none",
    spacing: float = 3.0,
    label_from_filename: bool = True,
) -> str:
    """Create a .pyf figure populated with all image files from a folder.

    Scans *folder*, lays the files out in the requested grid, and saves a
    ready-to-open .pyf.  Follow up with ``auto_configure_images()`` to set LUTs
    and scale bars, or use ``scan_folder()`` first to preview the layout options.

    *pyf_path*: output path (e.g. ``"/data/exp1/fig.pyf"``).
    *folder*:   directory to scan.
    *pattern*:  shell glob filter (default ``"*"`` = all image formats).

    *layout*:
      - ``"auto"``   — near-square landscape grid (default)
      - ``"row"``    — single horizontal row
      - ``"column"`` — single vertical column
      - ``"grid"``   — explicit grid; use *num_cols* and/or *num_rows*

    *num_cols* / *num_rows*: fix one or both grid dimensions (``layout="grid"``).
      Providing just one computes the other automatically.

    *group_by*:
      - ``"none"``      — distribute files evenly across rows (default)
      - ``"subfolder"`` — one group per immediate sub-folder
      - ``"prefix"``    — group by the filename prefix before the first ``_`` or ``-``

    *spacing*: pixel gap between images and groups (default 3).
    *label_from_filename*: label each image with its file stem (default True).
    """
    if not os.path.isdir(folder):
        return f"ERROR: Folder not found: {folder}"
    # an unknown layout fell through to the grid branch
    if layout.lower().strip() not in ("auto", "row", "column", "grid"):
        return f"ERROR: layout must be 'auto', 'row', 'column' or 'grid' (got {layout!r})."
    if group_by not in ("none", "subfolder", "prefix"):
        return f"ERROR: group_by must be 'none', 'subfolder' or 'prefix' (got {group_by!r})."

    # files that cannot be opened are dropped before the layout is planned
    # (planned first, a broken file left an empty row behind)
    skipped: list[str] = []

    def _readable(paths: list[str]) -> list[str]:
        good = []
        for p in paths:
            bad = _unreadable_image(p)
            if bad:
                skipped.append(f"{Path(p).name} ({bad.replace(p, '').split(' (')[0].strip()})")
            else:
                good.append(p)
        return good

    # For subfolder grouping, images may live entirely in sub-directories;
    # defer the "no files" check until after we've scanned those sub-dirs.
    files = _readable(_collect_image_files(folder, pattern))
    pick = _PICK.get()
    if pick and files:
        # draft_figure(count=5, pick="random"): only that many (replay 2026-11-20: "5 images
        # (random)" drafted all 9, and the model then tried to delete 6 of them)
        count, how = pick
        if 0 < count < len(files):
            if how == "random":
                import random
                keep = set(random.sample(files, count))
                files = [f for f in files if f in keep]          # in the folder's order
            else:
                files = files[:count]
    if not files and group_by != "subfolder":
        return (f"ERROR: No readable image files found in {folder!r} (pattern={pattern!r})."
                + (f" Unreadable: {'; '.join(skipped[:10])}" if skipped else ""))

    n = len(files)
    spacing_int = max(0, int(spacing))

    # ---- Determine groups of files ----------------------------------------
    groups: list[tuple[str, list[str]]] = []  # (label, file_paths)
    inner_orientation = "X"  # images within each group; overridden for "column"

    if group_by == "subfolder":
        # Scan immediate sub-directories for image files
        try:
            for entry in sorted(os.listdir(folder)):
                sub_path = os.path.join(folder, entry)
                if os.path.isdir(sub_path):
                    sub_files = _readable(_collect_image_files(sub_path, pattern))
                    if sub_files:
                        groups.append((entry, sub_files))
        except OSError:
            pass
        # Also include top-level files (if any)
        if files:
            groups.append(("", files))
        if not groups:
            return (
                f"ERROR: No image files found in {folder!r} or its immediate "
                f"sub-directories (pattern={pattern!r})."
            )

    elif group_by == "prefix":
        prefix_map: dict[str, list[str]] = {}
        for f in files:
            stem = Path(f).stem
            prefix = re.split(r"[_\-\s]", stem)[0]
            prefix_map.setdefault(prefix, []).append(f)
        for prefix, pf in prefix_map.items():
            groups.append((prefix, pf))

    else:  # group_by == "none" — distribute into rows
        layout_l = layout.lower().strip()
        if layout_l == "row":
            # One group, images side-by-side
            groups = [("", files)]
        elif layout_l == "column":
            # One group, images stacked vertically
            groups = [("", files)]
            inner_orientation = "Y"
        else:
            # "grid" or "auto": multiple groups (rows) of images side-by-side
            if layout_l == "grid":
                if num_cols is not None and num_rows is not None:
                    num_cols_eff, num_rows_eff = num_cols, num_rows
                    if num_cols * num_rows < n:
                        # 9 images in a 2 x 2 grid laid out 4 and said nothing of the others
                        return (f"ERROR: a grid of {num_rows} row(s) x {num_cols} column(s) holds "
                                f"{num_cols * num_rows} images, the folder has {n}. Give only num_cols or "
                                f"num_rows (the other is computed), a larger grid, or a narrower pattern. "
                                f"Nothing was created.")
                elif num_cols is not None:
                    num_cols_eff = num_cols
                    num_rows_eff = math.ceil(n / num_cols_eff)
                elif num_rows is not None:
                    num_rows_eff = num_rows
                    num_cols_eff = math.ceil(n / num_rows_eff)
                else:
                    num_cols_eff, num_rows_eff = _auto_grid(n)
            else:  # auto
                num_cols_eff, num_rows_eff = _auto_grid(n)

            for row_idx in range(num_rows_eff):
                row_files = files[row_idx * num_cols_eff: (row_idx + 1) * num_cols_eff]
                if row_files:
                    groups.append(("", row_files))

    if not groups:
        return "ERROR: Could not determine group layout (no image files found)."

    # ---- Build the figure -------------------------------------------------
    result = create_figure(
        pyf_path,
        mode="groups",
        num_groups=len(groups),
        orientation=inner_orientation,
        spacing=spacing_int,
    )
    if result.startswith("ERROR"):
        return result

    total_added = 0
    for g_idx, (_lbl, group_files) in enumerate(groups):
        for img_path in group_files:
            lbl = Path(img_path).stem if label_from_filename else ""
            res = add_image(pyf_path, [g_idx], img_path, label=lbl)
            if res.startswith("ERROR"):
                skipped.append(f"{Path(img_path).name} ({res[len('ERROR: '):].split(' (')[0]})")
            else:
                total_added += 1

    # ---- Summary ----------------------------------------------------------
    lines = [
        f"Created {pyf_path}",
        f"  {len(groups)} group(s), {total_added} image(s) from {folder}",
    ]
    if skipped:
        lines.append(f"WARNING: {len(skipped)} file(s) skipped: " + "; ".join(skipped[:10])
                     + (" …" if len(skipped) > 10 else ""))
    if group_by != "none":
        lines.append(f"  Grouped by: {group_by}")
        for lbl, gf in groups:
            lines.append(f"    {lbl or '(root)'}: {len(gf)} image(s)")
    else:
        cols_first = len(groups[0][1]) if groups else 0
        lines.append(
            f"  Grid: {len(groups)} row(s) × up to {cols_first} image(s) per row"
        )
    if group_by != "subfolder":
        # only the top level is read: say so when sub-folders hold images
        left_out = {}
        for entry in sorted(os.listdir(folder)):
            sub_path = os.path.join(folder, entry)
            if os.path.isdir(sub_path):
                n_sub = len(_collect_image_files(sub_path, pattern))
                if n_sub:
                    left_out[entry] = n_sub
        if left_out:
            lines.append(
                f"NOTE: {sum(left_out.values())} image(s) in sub-folder(s) "
                + ", ".join(f"{k} ({v})" for k, v in left_out.items())
                + " were not included; pass group_by='subfolder' for one row per sub-folder.")
    lines.append("\nNext: call auto_configure_images() to set LUTs and scale bars.")
    return "\n".join(lines)


def _caption_stub(pyf_path: str) -> str:
    """'Figure. (A) wt; (B) ko; (C) data plot. [Describe …]' for the panels of
    a figure, in panel order (used by draft_figure and recipes)."""
    import string
    from .stacks import SERIES_MARK
    from .export import _panel_label_texts
    _, root = _load(pyf_path)
    letters = string.ascii_uppercase
    parent = {c: p for p in root.iter() for c in p}
    # one entry per lettered panel: a montage is ONE panel (lettered on its
    # first frame) — the stub listed every frame, (A)-(F) for a figure
    # lettered A-C; each channel-split panel has its letter; text panels none
    entries: list[list] = []
    series_entry: dict = {}
    for img in _iter_panel_elements(root):
        if _child_text(img, "isText") is True:
            continue
        fn = _decode(img.findtext("filename"))
        base = (os.path.splitext(os.path.basename(str(fn)))[0]
                if fn and fn not in ("None", "@template@") else "data plot")
        comment = str(_decode(img.findtext("user_comments")) or "")
        if comment.startswith(SERIES_MARK) and "] channel split of " not in comment:
            key = parent.get(img)
            names = [t for t in _panel_label_texts(img) if not (len(t) <= 2 and t.isalpha() and t.isupper())]
            if key in series_entry:
                series_entry[key][1].extend(names)
                continue
            series_entry[key] = [base, list(names)]
            entries.append(series_entry[key])
        elif "] channel split of " in comment:
            entries.append([base, [comment.rsplit(": ", 1)[-1]]])      # (B) cells (GFP)
        else:
            entries.append([base, []])
    parts = []
    for idx, (base, names) in enumerate(entries):
        L = letters[idx] if idx < 26 else f"P{idx}"
        parts.append(f"({L}) {base}" + (f" ({', '.join(names)})" if names else ""))
    return ("Figure. " + "; ".join(parts)
            + ". [Describe the experiment, scale bars and statistics here.]")


def _finalize_draft(pyf_path, letter_panels, placement, px_to_unit, sb_units,
                    sb_unit, sb_color=0xFFFFFF, no_bar: dict | None = None):
    """One XML pass over a drafted figure: add a scale bar to each raster
    micrograph (if pixel size given) and a sequential A/B/C corner letter to each
    panel that lacks one. Returns (n_lettered, n_scale_bars). *no_bar* is filled with
    {why: [file names]} of the images the bar does not fit (longer than the image)."""
    import string
    tree, root = _load(pyf_path)
    from .annotations import letter_layout_of
    if letter_layout_of(root)["letter_layout"] == "row":
        letter_panels = False        # lettered per row, outside the rows: the panels carry none
    letters = string.ascii_uppercase
    lettered = bars = i = 0
    new_letters = []                        # (annots, letter, brightness under it)
    for img in _iter_panel_elements(root):
        # a text cell (a row of column titles) is no panel: no letter, no scale bar, and it
        # takes no letter of the sequence (as the GUI's update_letters; MCP check
        # 2026-11-21: "DAPI | GFP | RFP | Merge" took A-D, the images started at E)
        if (_decode(img.findtext("isText")) or "False") not in ("False", "None", False):
            continue
        fn = _decode(img.findtext("filename"))
        script = img.findtext("custom_loading_script")
        is_raster = (bool(fn and fn not in ("None", "@template@"))
                     and (not script or script.strip() in ("", "None")))
        annots = img.find("annotations")
        if annots is None:
            annots = ET.SubElement(img, "annotations")
        if px_to_unit and sb_units and is_raster:
            factor = _length_unit_factor(sb_unit) or 1.0        # both are stored in µm
            misfit = _scale_bar_length_error(img, float(sb_units), float(px_to_unit), sb_unit, factor)
            if misfit:
                # the same refusal as set_scale_bar: it was drawn cut to the panel, a wrong length
                if no_bar is not None:
                    no_bar.setdefault(misfit, []).append(os.path.basename(str(fn)))
                if float(px_to_unit) > 0:
                    _set_child_text(img, "px_to_unit_conversion_factor", str(float(px_to_unit) * factor))
            else:
                _apply_scalebar_to_img(img, float(sb_units) * factor,
                                       f"{sb_units:g} {sb_unit}".strip(),
                                       "bottom right", sb_color, float(px_to_unit) * factor)
                bars += 1
        # a montage is ONE figure panel: letter its first frame only (each
        # panel of a channel split has its own letter)
        from .stacks import shares_first_letter
        series_tail = shares_first_letter(_decode(img.findtext("user_comments")))
        # a LUT calibration bar belongs to the panel next to it: no letter of its own
        is_colour_bar = bool(script) and "ColorbarBase(" in (_decode(script) or "")
        if letter_panels and not series_tail and not is_colour_bar:
            has_letter = any(a.findtext("is_letter") in ("True", "b'True'")
                             for a in annots.iter("TAText2D"))
            if not has_letter and i < len(letters):
                # coloured below, for the whole figure at once (white on a
                # bright-field image vanished; a data-plot chart is white)
                is_chart = bool(script) and "from staplot import api" in (_decode(script) or "")
                # merges, kymographs, orthogonal views, equations: judged by
                # what they draw (core.script_corner_brightness); unknown: None
                bright = 1.0 if is_chart else _corner_brightness(img, placement)
                new_letters.append((annots, letters[i], bright))
                lettered += 1
        if not series_tail:
            i += 1
    # visible on each panel even when exported headless, one colour for the
    # figure where possible (core.letter_colours, as the GUI's auto-lettering)
    colours = letter_colours([b for _, _, b in new_letters])
    for (annots, letter, _), colour in zip(new_letters, colours):
        # first, so pack2 keeps the letter in the corner and stacks
        # any label sharing that corner (e.g. "WT") below it
        annots.insert(0, _new_tatext2d(letter, placement, is_letter=True, color=colour))
    if lettered:
        font = _figure_font(root)           # new letters in the figure's own font
        if font:
            _restyle_letters(root, **font)
    _save(tree, pyf_path)
    return lettered, bars


def _auto_plot_kind(csv_path: str) -> str:
    """'scatter' for an x-y table (two numeric columns, the first strictly
    increasing: a dose or time series), else 'bar'. Drawn as bars, an x-y
    table compared x against y with a t-test."""
    try:
        from staplot.api import _read_csv
        df = _read_csv(csv_path)
    except Exception:
        return "bar"
    num = df.select_dtypes("number")
    if df.shape[1] == 2 and num.shape[1] == 2:
        x = num.iloc[:, 0].dropna()
        if len(x) >= 5 and x.is_monotonic_increasing and x.is_unique:
            return "scatter"
    return "bar"


def _free_path(path: str) -> str:
    """*path*, or the next free name when it exists: Draft.pyf, Draft_2.pyf, Draft_3.pyf."""
    stem, ext = os.path.splitext(path)
    k = 2
    while os.path.exists(path):
        path = f"{stem}_{k}{ext}"
        k += 1
    return path


@mcp.tool()
def draft_figure(
    folder: str,
    out_pyf: str,
    pattern: str = "*",
    plot_kind: str = "auto",
    group_by: str = "none",
    journal: str | None = None,
    column: str = "single",
    px_to_unit: float | None = None,
    scale_bar_units: float | None = None,
    scale_bar_unit: str = "µm",
    letter_panels: bool = True,
    caption: bool = True,
    count: int = 0,
    pick: str = "first",
) -> str:
    """**Draft a complete multi-panel figure from a folder of results into a NEW
    .pyf file** (not the open figure: add_folder_files fills that one).

    *count*: how many images ("a figure with 5 images": count=5; 0 = all);
    *pick*: "first" (the folder's order) or "random" ("5 random images").

    Point it at a folder of images (and/or CSVs) and it assembles a ready-to-open
    ``.pyf``: it lays the images out in a grid, turns each CSV into a data-plot
    panel (with automatic significance tests), adds scale bars to the micrographs,
    letters every panel A/B/C…, sizes the figure to a journal column, and drafts a
    caption stub. Open the result and fine-tune — it does the tedious assembly so
    you start from a real draft, not a blank canvas.

    This is an orchestration over the individual tools (create_figure_from_folder,
    add_data_plot, set_scale_bar, resize_figure, set_figure_caption); call those
    directly for finer control.

    *folder*: directory of source files. *out_pyf*: output figure path; when that file
    exists the next free name is used (Figure1_2.pyf) and returned as "output".
    *pattern*: glob to filter images (CSVs are always included).
    *plot_kind*: chart type for CSV panels ("auto"/"bar"/"box"/"violin"/"scatter"/
      "grouped"/"split_violin"); "auto" (default) draws an x-y table (two numeric columns, the
      first increasing) as a scatter and any other as bars.
    *group_by*: image grouping — "none" | "subfolder" | "prefix"; with
      "subfolder" the CSVs of the sub-folders are plotted too.
    *journal* / *column*: size to a journal preset (e.g. journal="nature",
      column="double"); omit to leave native size.
    *px_to_unit* + *scale_bar_units*: pixel size (units/px) and bar length to add a
      scale bar to each micrograph (e.g. px_to_unit=0.1, scale_bar_units=10).
    *scale_bar_unit*: physical unit label (default "µm").
    *letter_panels*: add A/B/C… corner letters (default True).
    *caption*: draft a caption stub listing the panels (default True).

    Returns JSON summarising what was assembled + suggested next steps.

    Example — draft a Nature double-column figure from a results folder::

        draft_figure("/data/exp1", "/data/exp1/Figure1.pyf",
                     journal="nature", column="double",
                     px_to_unit=0.1, scale_bar_units=10)
    """
    if not os.path.isdir(folder):
        return f"ERROR: no such folder: {folder}"
    if not out_pyf.lower().endswith(".pyf"):
        return "ERROR: out_pyf must end in .pyf."
    if plot_kind != "auto" and plot_kind not in _DATA_PLOT_KINDS:
        return f"ERROR: plot_kind must be 'auto' or one of {_DATA_PLOT_KINDS}."
    if pick not in ("first", "random"):
        return f"ERROR: pick must be 'first' or 'random' (got {pick!r}). Nothing was changed."
    try:
        count = max(0, int(count or 0))
    except (TypeError, ValueError):
        return f"ERROR: count is a number of images (got {count!r}). Nothing was changed."
    wanted = os.path.abspath(out_pyf)
    out_pyf = _free_path(wanted)

    def _csvs_in(d):
        # Excel workbooks are tables too (first sheet); "~$book.xlsx" is Excel's lock file
        from pyfigures.plot_tables import is_sqlite_file
        found = {str(p) for ext in ("*.csv", "*.tsv", "*.xlsx", "*.xlsm", "*.xls")
                 for p in Path(d).glob(ext) if not p.name.startswith("~$")}
        found |= {str(p) for ext in ("*.db", "*.sqlite", "*.sqlite3", "*.db3")
                  for p in Path(d).glob(ext) if is_sqlite_file(str(p))}
        return sorted(found)

    images = _collect_image_files(folder, pattern)
    csvs = _csvs_in(folder)
    if group_by == "subfolder":
        # images may live only in the condition sub-folders (one row each);
        # counting the top level alone drafted a figure with no images at all
        # (and their CSVs were left out)
        for entry in sorted(os.listdir(folder)):
            sub_path = os.path.join(folder, entry)
            if os.path.isdir(sub_path):
                images += _collect_image_files(sub_path, pattern)
                csvs += _csvs_in(sub_path)
    if not images and not csvs:
        return f"ERROR: no image or CSV files found in {folder!r}."

    steps = []
    warnings = []
    if out_pyf != wanted:
        warnings.append(f"{os.path.basename(wanted)} already exists and was kept: this draft is "
                        f"{os.path.basename(out_pyf)}")
    n_laid_out = 0
    if images:
        token = _PICK.set((count, pick) if count else None)
        try:
            r = create_figure_from_folder(out_pyf, folder, pattern=pattern,
                                          group_by=group_by,
                                          label_from_filename=(not letter_panels))
        finally:
            _PICK.reset(token)
        if isinstance(r, str) and r.startswith("ERROR"):
            if not csvs:
                return r
            # only unreadable images: the plots still make a figure
            warnings.append(r[len("ERROR: "):])
            images = []
            create_figure(out_pyf, mode="canvas")
        else:
            m = re.search(r"(\d+) image\(s\) from", r)
            n_laid_out = int(m.group(1)) if m else len(images)
            # unreadable files were counted as laid out
            warnings += [ln[len("WARNING: "):] for ln in r.splitlines() if ln.startswith("WARNING: ")]
            steps.append(f"laid out {n_laid_out} image(s)")
    else:
        create_figure(out_pyf, mode="canvas")

    n_plots = 0
    plot_path = []
    if images and csvs:
        # the plots join the layout (they were loose free-canvas panels, at
        # their own big size): one or two end the last image row, at the
        # images' height (alone in a row they took the full width); more make
        # a row of their own
        _t, _root = _load(out_pyf)
        n_rows = len(_top_groups(_root))
        if len(csvs) <= 2 and n_rows:
            plot_path = [n_rows - 1]
        else:
            from .structure import add_group
            rg = add_group(out_pyf, orientation="X")
            if not (isinstance(rg, str) and rg.startswith("ERROR")):
                plot_path = [n_rows]
    kinds_used = []
    for c in csvs:
        kind = _auto_plot_kind(c) if plot_kind == "auto" else plot_kind
        rr = add_data_plot(out_pyf, plot_path, c, kind=kind, annotate_stats=True)
        if not (isinstance(rr, str) and rr.startswith("ERROR")):
            n_plots += 1
            kinds_used.append(kind)
        else:
            warnings.append(f"{os.path.basename(c)} not plotted: {rr[len('ERROR: '):]}")
    if n_plots:
        steps.append(f"added {n_plots} data-plot panel(s) ({', '.join(sorted(set(kinds_used)))})")

    no_bar: dict = {}
    lettered, bars = _finalize_draft(out_pyf, letter_panels, "top left",
                                     px_to_unit, scale_bar_units, scale_bar_unit, no_bar=no_bar)
    for why, names in no_bar.items():
        warnings.append(f"no scale bar on {', '.join(names[:5])}{' ...' if len(names) > 5 else ''}: {why}")
    if bars:
        steps.append(f"added scale bars to {bars} micrograph(s)")
    if lettered:
        steps.append(f"lettered {lettered} panel(s)")

    if journal:
        rj = resize_figure(out_pyf, journal=journal, column=column)
        if not (isinstance(rj, str) and rj.startswith("ERROR")):
            steps.append(f"sized to {journal} {column}-column")
        else:
            warnings.append(f"NOT sized to {journal} ({column}): {rj[len('ERROR: '):]}")
            journal = None

    if caption:
        set_figure_caption(out_pyf, _caption_stub(out_pyf), title="Figure")
        steps.append("drafted a caption stub")

    return json.dumps({
        "output": out_pyf,
        "n_images": n_laid_out,
        "n_data_plots": n_plots,
        "panels_lettered": lettered,
        "scale_bars": bars,
        "journal": f"{journal} ({column})" if journal else None,
        "steps": steps,
        "warnings": warnings,
        # chat 2026-11-23 (local Qwen): it drafted into a new file, found the open figure still
        # empty and drafted again into "live.pyf"; say where the figure went and how to fill
        # the open one instead
        "note": (f"A NEW file was written ({out_pyf}); the figure open in PyFigures is unchanged. "
                 "To put the images in the open figure, use add_folder_files(folder, first=N, "
                 "pick='random' for random ones) instead."),
        "next_steps": [
            "Open in PyFigures and drag panels to fine-tune the layout.",
            "Refine the caption stub (File -> Figure caption / legend).",
            "Run QC: check_resolution, check_scale_consistency, audit_figure.",
        ],
        "summary": (f"Drafted '{os.path.basename(out_pyf)}' with "
                    f"{n_laid_out + n_plots} panel(s): " + ", ".join(steps) + "."
                    + (f" {len(warnings)} warning(s)." if warnings else "")),
    }, ensure_ascii=False, indent=2)


@mcp.tool()
def auto_configure_images(
    pyf_path: str,
    lut_preset: str = "fluorescence",
    read_metadata: bool = True,
    set_scale_bar_from_metadata: bool = True,
    scale_bar_width: float = 10.0,
    unit: str = "µm",
    bar_placement: str = "bottom right",
    first_image_only: bool = False,
) -> str:
    """Auto-configure LUTs and scale bars for all images in a figure.

    Reads each image file's metadata to detect channel count and pixel size,
    then applies display settings in a single pass and saves the figure.

    **LUT presets** (*lut_preset*)

    - ``"fluorescence"`` (default) — biologically conventional colours:
        1 ch → GRAY,  2 ch → GREEN + RED,
        3 ch → BLUE + GREEN + RED,  4 ch → BLUE + GREEN + RED + CYAN
    - ``"rgb"``  — RED + GREEN + BLUE
    - ``"gray"`` — all channels in GRAY
    - ``"none"`` — skip LUT assignment

    **Scale bar**

    When *set_scale_bar_from_metadata* is True (default) and a pixel size can
    be extracted from the file (ImageJ TIFF metadata), a scale bar of
    *scale_bar_width* ``*unit*`` is added at *bar_placement*.

    *read_metadata*: False → skip file I/O (apply preset defaults only).
    *first_image_only*: True → configure only the first image per group.
    """
    if lut_preset not in ("fluorescence", "rgb", "gray", "none"):
        return "ERROR: lut_preset must be 'fluorescence', 'rgb', 'gray', or 'none'."

    tree, root = _load(pyf_path)

    # ---- Collect all content images (mirrors list_images traversal) --------
    all_images: list[tuple[ET.Element, list[int], int]] = []

    for ii, img in enumerate(c for c in root if c.tag == "Image2D"):
        all_images.append((img, [], ii))

    def _walk(grp: ET.Element, path: list[int]) -> None:
        content = grp.find("content")
        if content is None:
            return
        sub_g = img_i = 0
        for child in content:
            if child.tag == "Image2D":
                if child.findtext("isText", "False") != "True":  # skip side-labels
                    all_images.append((child, path, img_i))
                img_i += 1
            elif child.tag == "Group":
                if child.findtext("isText", "False") in ("False", ""):
                    _walk(child, path + [sub_g])
                sub_g += 1

    for gi, grp in enumerate(_top_groups(root)):
        if grp.findtext("isText", "False") in ("False", ""):
            _walk(grp, [gi])

    if not all_images:
        return "No configurable images found in the figure."

    # ---- Optionally restrict to first image per group ---------------------
    if first_image_only:
        seen_groups: set[tuple[int, ...]] = set()
        filtered: list[tuple[ET.Element, list[int], int]] = []
        for img, gp, ii in all_images:
            key = tuple(gp)
            if ii == 0 or key not in seen_groups:
                filtered.append((img, gp, ii))
                seen_groups.add(key)
        all_images = filtered

    # ---- Apply settings ---------------------------------------------------
    changed: list[str] = []
    unchanged: list[str] = []

    for img, group_path, img_idx in all_images:
        loc = ("canvas" if not group_path else f"group{group_path}") + f"[{img_idx}]"
        filename_raw = _decode(img.findtext("filename"))
        filepath = str(filename_raw) if filename_raw else ""

        info: dict = _try_read_image_info(filepath) if (read_metadata and filepath) else {}
        n_ch = info.get("channels", 1)
        img_changed: list[str] = []

        # LUT
        if lut_preset != "none":
            luts = _luts_for_preset(lut_preset, n_ch)
            if luts:
                _set_child_text(img, "LUTs", repr(luts))
                img_changed.append(f"LUTs={luts}")

        # Scale bar
        if set_scale_bar_from_metadata and "px_to_unit" in info:
            px_to_unit = info["px_to_unit"]
            text = _default_bar_label(scale_bar_width, unit)
            factor = _length_unit_factor(unit) or 1.0
            _set_child_text(img, "px_to_unit_conversion_factor", str(float(px_to_unit)))
            too_long = _scale_bar_length_error(img, scale_bar_width, None, unit, factor)
            if too_long:
                img_changed.append(f"NO scale bar: {too_long}")
            else:
                legend_html = _scale_bar_legend_html(text, 16777215)  # white
                action = _apply_scalebar_to_img(
                    img, scale_bar_width * factor, legend_html, bar_placement, 16777215, px_to_unit
                )
                img_changed.append(
                    f"scale bar {action} ({text}, px_to_unit={px_to_unit:.5g} µm)"
                )

        if img_changed:
            changed.append(f"  {loc}: {', '.join(img_changed)}")
        else:
            unchanged.append(loc)

    _save(tree, pyf_path)

    if not changed:
        sample = ", ".join(unchanged[:8]) + (" …" if len(unchanged) > 8 else "")
        return (
            f"Processed {len(all_images)} image(s) — no changes applied.\n"
            f"  Images: {sample}\n"
            "  Hint: metadata not readable (non-TIFF or missing ImageJ pixel-size tags)."
        )
    lines = [f"Configured {len(changed)} image(s):"] + changed
    if unchanged:
        sample = ", ".join(unchanged[:5]) + (" …" if len(unchanged) > 5 else "")
        lines.append(
            f"  ({len(unchanged)} image(s) unchanged — no metadata: {sample})"
        )
    return "\n".join(lines)


def _saved_style_names():
    try:
        from ..journal_styles import list_styles
        return [s["use_as"] for s in list_styles()]
    except Exception:
        return []


@mcp.tool()
def recipe_reference() -> str:
    """The recipe grammar: an annotated example plus EVERY accepted key, per
    panel kind, with the journal names and export formats — read this before
    writing a recipe for build_figure_from_recipe. Generated from the recipe
    code itself, so it is always complete and current (the long-form guide with
    explanations is docs/RECIPES.md)."""
    from .. import recipe as R
    from .core import _JOURNAL_ALIASES, _JOURNAL_PRESETS
    ref = {
        "overview": R.__doc__.strip(),
        "top_level_keys": sorted(R._TOP_KEYS),
        "panel_kinds": "a panel is a bare file name (an image) or a mapping whose kind key "
                       "holds the source: " + ", ".join(R._PANEL_KINDS),
        "keys_per_panel_kind": {k: sorted(v) for k, v in R._KIND_KEYS.items()},
        "defaults_keys": sorted(R._DEFAULT_KEYS),
        "row_mapping_keys": sorted(R._ROW_KEYS),
        "sub_keys": {
            "crop": sorted(R._CROP_KEYS), "scale_bar": sorted(R._SCALE_BAR_KEYS),
            "arrows[]": sorted(R._ARROW_KEYS), "kymograph": sorted(R._KYMO_KEYS),
            "orthogonal": sorted(R._ORTHO_KEYS), "text[]": sorted(R._TEXT_KEYS),
            "corner_labels": list(R._CORNERS), "rois[]": sorted(R._ROI_KEYS),
            "inset": sorted(R._INSET_KEYS), "zoom": sorted(R._ZOOM_KEYS),
            "brackets[]": sorted(R._BRACKET_KEYS), "font": sorted(R._FONT_KEYS),
            "auto_configure": sorted(R._AUTO_KEYS), "exports[] (mapping form)": sorted(R._EXPORT_KEYS),
        },
        "roi_values": {k: f"{n} numbers" for k, n in R._ROI_ARITY.items()},
        "zoom_region": "box: [x, y, width, height] in image pixels, x/y = the region's TOP-LEFT "
                       "corner; for a region around a point (\"a bundle around (435, 415)\") "
                       "write center: [435, 415] and box_size: 120 (px, or [w, h]) instead.",
        "flip": sorted(R._FLIPS),
        "exports": sorted(R._EXPORTS),
        "checks": {k: sorted(v) for k, v in R._CHECKS.items()},
        "journals": {k: v for k, v in sorted(_JOURNAL_PRESETS.items())},
        "journal_aliases": dict(sorted(_JOURNAL_ALIASES.items())),
        "saved_journal_styles": _saved_style_names(),
        "column": "one of the columns the journal has (see journals: widths in mm), e.g. "
                  "single, 1.5, double, triple; also '2 columns', 'full width'. A journal "
                  "that is missing: import its pasted guidelines (prepare_journal_style_import).",
        "layout_formula": {
            "what": "instead of rows: give the whole layout as one formula, and each panel "
                    "once under panels: (a mapping id: panel)",
            "syntax": "',' or '|' side by side, '/' stacked (',' binds tighter: a,b/c,d = row "
                      "a,b over row c,d), '( )' nest to any depth — a group spans the rows/"
                      "columns it holds, e.g. (a,(b/c))/d puts a beside b-over-c; '[ ]' a grid "
                      "whose cells are centre-cropped to one aspect ratio so they line up. "
                      "'^' adds insets without a letter: a^b shows image b in a corner of a, "
                      "a^a a zoom callout of a itself (box on the centre, to refine in the "
                      "GUI). Spaces are ignored. Notation inspired by Griphus.",
            "ids": "a panel id from panels:, a file name (no , / ( ) [ ] | or spaces), or the "
                   "name of exactly one file next to the recipe (a -> a.png). Letters follow "
                   "the formula's reading order.",
            "example": "layout: \"(split,plot)/[c1,c2/c3,c4]\"\npanels:\n  split: {split: "
                       "cells.tif, names: [DNA, actin]}\n  plot: {plot: counts.csv, kind: box}\n"
                       "  c1: wt.tif\n  c2: ko.tif\n  c3: {image: rescue.tif, crop: {bottom: 20}}"
                       "\n  c4: ctrl.tif",
        },
        "layout_picture": {
            "what": "another way to write layout: draw the figure, one line per row of cells, "
                    "panel ids separated by spaces; repeat an id over the cells it spans (its "
                    "cells must form a rectangle); every line has the same number of cells",
            "example": "layout: |\n  big big wt\n  big big ko\n  plot plot rescue\npanels:\n  big: "
                       "overview.tif\n  wt: wt.tif\n  ko: ko.tif\n  rescue: rescue.tif\n  plot: "
                       "{plot: counts.csv, kind: box}",
            "more_examples": {
                "two panels above three": "a a a b b b\nc c d d e e",
                "one full-width panel below two": "a b\nc c",
            },
            "note": "images are centre-cropped to the shape of their cells so everything lines "
                    "up (the build warns when most of an image is cut away; a formula keeps "
                    "whole images); panels that interlock like a pinwheel (no straight line "
                    "between them) are refused",
        },
        "whole_figure_colors": {
            "example": "colors: [magenta, green]",
            "what": "TOP-LEVEL colors recolours the WHOLE figure — use it for requests such as "
                    "'use magenta and green': channel 1 of every multi-channel image, merge "
                    "and channel split takes the first colour, channel 2 the second (later "
                    "channels keep theirs; split labels follow); single-channel images become "
                    "gray; colour photographs (bright field, histology) are kept; a data plot "
                    "takes the colours only when it has that many groups, otherwise the "
                    "colour-blind-safe Okabe-Ito palette. colors: [colorblind] = magenta/green "
                    "channels and Okabe-Ito on every plot. A plot panel's own colors changes "
                    "that plot only.",
            "existing_figure": "for a colour-only change of a built figure, either add colors: "
                               "to the SAME complete recipe (keep every other key, crops, zoom "
                               "boxes and sizes unchanged) or call set_figure_colors(pyf, "
                               "colors), which changes nothing else",
        },
        "notes": [
            "Paths are relative to the recipe file.",
            "px_to_unit is the pixel size (units per pixel), e.g. 0.1 for 0.1 um/pixel; "
            "never invent it: ask the user or read it from the image metadata "
            "(auto_configure: true). The numbers in the examples here (pixel sizes, "
            "bar lengths, crops) are illustrative, not values to copy.",
            "When editing a built figure, rebuild from the previous complete recipe and change "
            "only what was asked: the build warns when a zoom inset's size changed.",
            "Give either journal (+ column) or one explicit width, not both.",
            "Build with build_figure_from_recipe(recipe_path, recipe_text=...), then check "
            "the result with render_preview; to change the figure, edit the recipe and build again.",
        ],
    }
    return json.dumps(ref, ensure_ascii=False, indent=1)


@mcp.tool()
def build_figure_from_recipe(recipe_path: str, recipe_text: str | dict | None = None,
                             allow_scripts: bool = False) -> str:
    """Build a figure from a declarative **recipe** (YAML or JSON) — the
    reproducible, git-diffable description of a figure. Often the simplest way
    to make a whole figure: call recipe_reference() FIRST for every accepted
    key, write the recipe, build it in one call, check render_preview, then
    edit the recipe and build again.

    *recipe_path*: the recipe file (.yaml/.yml/.json). With *recipe_text* (the
    recipe itself, YAML or JSON), the text is checked, written to recipe_path
    (so you need no file-writing tool and the figure stays reproducible) and
    built; relative paths in it are relative to recipe_path's folder.
    *recipe_text* can also be the recipe as a JSON OBJECT (same keys,
    {"output": ..., "rows": [[{"image": "a.tif"}, ...], ...]}): no YAML
    indentation to get right — the easiest form when YAML keeps failing.
    Invalid recipes are refused before anything is built.

    The recipe lists rows of panels (``image`` / ``glob`` / ``plot`` / ``montage``
    / ``split`` / ``merge`` / ``colorbar`` / ``script``) with LUTs, crops,
    rotation/flip, channels, display range, scale bars, text, corner labels,
    ROIs (rect, square, ellipse, circle, line, polygon, point markers), arrows, brackets, insets, zoom callouts, kymographs, orthogonal views
    and data-plot options; rows can be columns with their own spacing, label row
    and side label; plus lettering, journal or explicit width, fonts, min font
    size, typography tidy, metadata auto-configuration, alt text, style copied
    from another figure, caption and exports (pdf/png/svg/tif/latex/print/
    video/source_data/review/caption/ledger/colorblind/pptx/illustrator); ``properties`` sets any
    stored panel field. ``checks`` (integrity, scale, scale_bars, labels,
    resolution, journal) run before the exports — a failure returns an ERROR
    naming the failed checks (the .pyf is saved, nothing exported).
    ``consolidate`` bundles the source files; ``template`` + ``fill`` builds from
    a template's slots instead of rows. Every key: docs/RECIPES.md. Building only
    orchestrates the existing tools. Re-running it after
    the data changed rebuilds the figure and re-runs the statistics — also from
    the command line: ``python -m pyfigures.recipe build fig1.yaml``.

    Minimal example (paths relative to the recipe file)::

        output: Figure1.pyf
        journal: nature
        column: double
        defaults: {px_to_unit: 0.1, scale_bar: {units: 10, unit: um}}
        rows:
          - - {image: wt.tif, lut: red}
            - {image: ko.tif, lut: red}
          - - {glob: "reps/rep*.tif"}
          - - {plot: counts.csv, kind: box, ylabel: "cells / field"}

    Returns JSON {output, rows, panels, images, plots, stack_series,
    other_panels, lettered, journal, size, caption, exports, checks, consolidated,
    template, warnings, summary},
    or an ERROR string (missing file, unknown key,
    invalid value) — nothing is half-built silently.

    *allow_scripts*: a recipe with Python code (``script`` panels, code steps of its
    ``procedure``) is refused until the user says yes: ask them, then call again
    with allow_scripts=true.
    """
    from ..recipe import (build_figure_from_recipe as _build, RecipeError, save_recipe_text,
                          recipe_zooms, zoom_size_changes)
    try:
        before = []
        if isinstance(recipe_text, dict):
            recipe_text = _recipe_object_text(recipe_text, recipe_path)
        if recipe_text:
            before = recipe_zooms(recipe_path)
            recipe_path = save_recipe_text(recipe_text, recipe_path)
        res = _build(recipe_path, allow_scripts=bool(allow_scripts))
        if before:
            res["warnings"] = zoom_size_changes(before, res.get("zoom_insets") or []) \
                + list(res.get("warnings") or [])
        _LAST_RECIPE_ERROR.pop(os.path.abspath(recipe_path), None)
        return json.dumps(res, ensure_ascii=False, indent=2)
    except RecipeError as e:
        # the same recipe resent unchanged (small models looped up to 30 times)
        key = os.path.abspath(recipe_path)
        sig = (recipe_text or "", str(e))
        again = _LAST_RECIPE_ERROR.get(key) == sig
        _LAST_RECIPE_ERROR[key] = sig
        tail = ""
        if "invalid YAML" in str(e):
            tail = ("\nNo YAML needed: recipe_text can be the recipe as a JSON object, e.g. "
                    '{"output": "fig.pyf", "rows": [[{"split": "a.tif"}], '
                    '[{"image": "b.tif"}, {"plot": "c.csv", "kind": "box"}]]}')
        if again:
            return (f"ERROR: this exact recipe was already refused for the same reason — resending "
                    f"it unchanged cannot work; change what the message says (or ask the user "
                    f"one focused question): {e}{tail}")
        return f"ERROR: {e}{tail}"


_LAST_RECIPE_ERROR: dict = {}     # recipe path -> (recipe text, error) of its last refusal


def _recipe_object_text(recipe: dict, recipe_path: str) -> str:
    """A recipe given as an object, written as the file's language: YAML for
    .yaml/.yml (readable, git-diffable), JSON otherwise."""
    if recipe_path.lower().endswith((".yaml", ".yml")):
        try:
            import yaml
            return yaml.safe_dump(recipe, sort_keys=False, allow_unicode=True,
                                  default_flow_style=None)
        except ImportError:
            pass
    return json.dumps(recipe, ensure_ascii=False, indent=1)


# -- chats replayed as procedures (pyfigures.assistant.chat_replay) -------------------------
@mcp.tool()
def list_chat_steps(chat_path: str = "", include_reads: bool = False) -> str:
    """The operations a recorded chat ran (the chat sidebar's log, a .jsonl, or the
    "sidecar-debug" zip of its Debug export), one per line with the request each answered.
    Without *chat_path*: the most recent chats. By default only the steps that changed
    the figure (not the reads, failed calls or requests undone afterwards).
    GUI: Tools > Replay a chat…"""
    from ..assistant import chat_replay as R
    if not chat_path:
        chats = R.recent_chats(15)
        if not chats:
            return f"No chat log in {R.chats_folder()}."
        return "Recent chats (newest first):\n" + "\n".join(str(p) for p in chats)
    try:
        steps = R.load_steps(chat_path)
    except (OSError, ValueError) as e:
        return f"ERROR: {e}"
    shown = steps if include_reads else R.procedure_steps(steps)
    lines = [f"{k}. [request {s.turn}: {s.request[:60]!r}] {s.describe()[:200]}"
             + (" (read)" if s.reads_only else " (failed)" if s.recorded_error else
                " (undone)" if s.turn_undone else "") for k, s in enumerate(shown, 1)]
    return f"{len(shown)} step(s) of {len(steps)}:\n" + "\n".join(lines)


@mcp.tool()
def save_chat_procedure(procedure_path: str, chat_path: str = "") -> str:
    """Save the steps of a chat that changed the figure as a procedure file (.json), to
    repeat the same changes on other figures ("save what we did as a procedure / macro",
    "I want to do the same on my other figures"). Without *chat_path*: the current chat
    (the newest log of the chat sidebar). In the live chat put it next to the figure:
    procedure_path = document.folder + "/" + document.name + "_procedure.json". Paths
    under the chat figure's folder / with its name become {folder} / {name} (the figure
    the procedure runs on). Run it with Tools > Run a procedure… or drop it on a figure.
    GUI: Tools > Replay a chat… > Save as procedure…"""
    from ..assistant import chat_replay as R
    if not chat_path:
        chats = R.recent_chats(1)
        if not chats:
            return f"ERROR: no chat log in {R.chats_folder()}."
        chat_path = str(chats[0])
    try:
        steps = R.procedure_steps(R.load_steps(chat_path))
    except (OSError, ValueError) as e:
        return f"ERROR: {e}"
    if not steps:
        return "ERROR: this chat changed nothing in the figure: no procedure to save."
    R.save_procedure(steps, procedure_path, source=chat_path)
    return f"Saved {len(steps)} step(s) to {procedure_path}."


@mcp.tool()
def make_chat_video(chat_path: str, output_path: str, first_request: int = 1, last_request: int = 0,
                    video_format: str = "both", step_seconds: float = 1.0, final_seconds: float = 3.0,
                    intermediate_messages: bool = True, max_seconds: float = 60.0) -> str:
    """A demo video (MP4 and/or GIF) of part of a past chat, without asking the model
    again: requests *first_request*..*last_request* (from 1; 0 = the last one) typed in the
    chat sidebar, the edits the model made then shown one by one on the figure, its
    recorded answers as they appeared, filmed off-screen from the copy of the figure saved
    before the first request. *video_format*: mp4, gif or both (same name, both
    extensions). A film longer than *max_seconds* (0 = no limit) has its steps and
    answers shortened alike. list_chat_steps lists a chat's requests. Takes about a minute.
    GUI: Tools > Make a demo video from a chat…; command line:
    python -m pyfigures.assistant.chat_video CHAT --from N --to M -o demo.mp4"""
    from ..assistant import chat_video as V
    if video_format not in ("mp4", "gif", "both"):
        return "ERROR: video_format is mp4, gif or both"
    try:
        requests = V.requests_of(chat_path)
    except (OSError, ValueError) as e:
        return f"ERROR: {e}"
    last = last_request or len(requests)
    try:
        if not 1 <= first_request <= last <= len(requests):
            raise ValueError(f"choose requests from 1 to {len(requests)}, the first before the last")
        V.start_state(requests, first_request)
    except ValueError as e:
        return f"ERROR: {e}"
    formats = ("mp4", "gif") if video_format == "both" else (video_format,)
    program, args = V.video_command(chat_path, first_request, last, output_path,
                                    V.Options(step_seconds=step_seconds, final_seconds=final_seconds,
                                              intermediate=intermediate_messages, formats=formats,
                                              max_seconds=max_seconds))
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "QT_QPA_PLATFORM": "offscreen"}
    try:
        done = subprocess.run([program] + args, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=env, timeout=1800,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0)
    except subprocess.TimeoutExpired:
        return "ERROR: the video took more than 30 minutes; choose fewer requests."
    report = next((json.loads(line[7:]) for line in done.stdout.splitlines() if line.startswith("REPORT ")), None)
    if done.returncode != 0 or report is None:
        return "ERROR: the video could not be made: " + (done.stderr or done.stdout)[-1500:]
    text = (f"Filmed requests {first_request}–{last} ({report['seconds']} s): " + ", ".join(report["outputs"])
            + f". Started from {report['start']['note']}.")
    if report["failed_now"]:
        text += f" {len(report['failed_now'])} operation(s) failed now: " + "; ".join(
            f["error"][:120] for f in report["failed_now"][:3])
    if report["skipped"]:
        text += f" Requests undone in the chat, not filmed: {report['skipped']}."
    return text


@mcp.tool()
def run_procedure(procedure_path: str, figure_path: str, output_path: str = "",
                  keep_going: bool = False) -> str:
    """Run every step of a procedure (saved from a chat: save_chat_procedure, or Tools >
    Replay a chat…) on the figure *figure_path*, saved to *output_path* (default: in
    place). Panels are named by their letters, as in the chat it was recorded from, so
    the figure should be laid out alike. Stops at the first failed step unless
    *keep_going*. GUI: Tools > Run a procedure…; recipe key procedure:."""
    from ..assistant import chat_replay as R
    if not os.path.isfile(figure_path):
        return f"ERROR: no such figure: {figure_path}"
    try:
        result = R.run_procedure_on_file(procedure_path, figure_path, output_path or None,
                                         stop_on_error=not keep_going)
    except (OSError, ValueError, RuntimeError) as e:
        return f"ERROR: {e}"
    if result.get("saved", True):
        text = f"{result['done']} of {result['total']} step(s) done; saved to {result['output']}."
    else:
        text = (f"ERROR: stopped after {result['done']} of {result['total']} step(s); nothing was "
                f"saved, {figure_path} is unchanged (keep_going=True runs the other steps and saves).")
    if result["failed"]:
        text += " Failed: " + "; ".join(f"step {n}: {err}" for n, err in result["failed"])
    return text
