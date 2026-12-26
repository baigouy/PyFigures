"""Save & Consolidate: the files of a figure copied beside it, in its ``.files`` folder.

- a file already in the folder stays where it is, and an identical copy made before is
  used again: consolidating twice, or a figure onto itself, changes nothing;
- nothing is ever deleted from the folder (it can hold the files of another figure);
- a file that cannot be copied keeps its original path in the figure and is reported.

UI-free. The tables of plots are copied by ``plot_tables.consolidate_plot_tables``.
"""
from __future__ import annotations

import ast
import os
import re
import shutil
import uuid
import xml.etree.ElementTree as ET


def _is_remote(name) -> bool:
    return name.lower().startswith(("http://", "https://"))


def _inside(path: str, folder: str) -> bool:
    folder = os.path.normcase(os.path.abspath(folder))
    return os.path.normcase(os.path.abspath(path)).startswith(folder + os.sep)


def _tree(folder: str) -> dict:
    out = {}
    for base, _dirs, files in os.walk(folder):
        for f in files:
            st = os.stat(os.path.join(base, f))
            out[os.path.relpath(os.path.join(base, f), folder)] = (st.st_size, int(st.st_mtime))
    return out


def _same(a: str, b: str) -> bool:
    """Same file, or same folder (a local OME-Zarr image) by sizes and dates."""
    from pyfigures.plot_tables import _same_file
    try:
        if os.path.isdir(a) or os.path.isdir(b):
            return os.path.isdir(a) and os.path.isdir(b) and _tree(a) == _tree(b)
    except OSError:
        return False
    return _same_file(a, b)


def _copy(src: str, files_dir: str) -> str:
    """The copy of *src* in *files_dir* (an identical one is used again). Raises OSError."""
    name = os.path.basename(src.rstrip("/\\"))
    if os.path.isdir(files_dir):
        for sub in os.listdir(files_dir):
            there = os.path.join(files_dir, sub, name)
            if os.path.exists(there) and _same(src, there):
                return there
    folder = os.path.join(files_dir, str(uuid.uuid4()))     # two files may have one name
    os.makedirs(folder)
    dst = os.path.join(folder, name)
    try:
        if os.path.isdir(src):
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    except (OSError, shutil.Error) as e:
        shutil.rmtree(folder, ignore_errors=True)            # the one just made
        raise e if type(e) is not shutil.Error else OSError(str(e)) from e
    return dst


def names_in(filename) -> list[str]:
    """The files of a panel's ``filename``: one, or a list written as text."""
    if not isinstance(filename, str):
        return []
    if filename.startswith("[") and filename.endswith("]"):
        try:
            return [n for n in ast.literal_eval(filename) if isinstance(n, str)]
        except (ValueError, SyntaxError):
            pass
    return [filename]


def bundle_files(filenames, files_dir: str, download_remote: bool = False):
    """Copy the files of *filenames* (panels' ``filename`` values) into *files_dir*.

    Returns ({original: copy}, [(url, error)] not downloaded, [(path, reason)] not copied).
    A file missing from the first keeps its path."""
    files_dir = os.path.abspath(files_dir)
    copies, not_downloaded, not_copied = {}, [], []
    for name in dict.fromkeys(n for f in filenames for n in names_in(f)):
        if name in ("", "None", "@template@") or name.startswith("__"):
            continue                                         # no file: a slot, a plot
        if _is_remote(name):
            if download_remote:
                folder = os.path.join(files_dir, str(uuid.uuid4()))
                try:
                    from batoolset.remote_download import download, local_name
                    dst = os.path.join(folder, local_name(name))
                    os.makedirs(folder)
                    download(name, dst)
                    copies[name] = dst
                except Exception as e:
                    shutil.rmtree(folder, ignore_errors=True)
                    not_downloaded.append((name, f"{type(e).__name__}: {e}"))
            continue
        # "cells.zarr#level=1": a part of an image
        path, mark, part = (name, "", "") if os.path.exists(name) else name.partition("#")
        if not os.path.exists(path):
            not_copied.append((name, "file not found"))
        elif not _inside(path, files_dir):
            try:
                copies[name] = _copy(path, files_dir) + mark + part
            except OSError as e:
                not_copied.append((name, e.strerror or str(e)))
    return copies, not_downloaded, not_copied


def renamed(filename, copies: dict) -> str:
    """A panel's ``filename`` with its files replaced by their copies."""
    names = names_in(filename)
    if not any(n in copies for n in names):
        return filename
    new = [copies.get(n, n) for n in names]
    return new[0] if names == [filename] else str(new)


def bundle_script_files(pyf_path: str, files_dir: str) -> list[tuple[str, str]]:
    """Copy the files that scripts of PyFigures' own (channel merges, kymographs, side
    views) read, and point the scripts at the copies. Returns [(path, reason)] of the
    files that stay outside: missing ones, and those of scripts written by hand."""
    from pyfigures.atomic_io import write_atomic
    from pyfigures.plot_tables import _decode, _string_literals, is_plot_script, split_sheet
    files_dir = os.path.abspath(files_dir)
    tree = ET.parse(pyf_path)
    left, changed = {}, False
    for img in tree.getroot().iter("Image2D"):
        el = img.find("custom_loading_script")
        script, wrapped = _decode(el.text if el is not None else None)
        if script.strip() in ("", "None"):
            continue
        own = script.startswith(("# pyfigures", "# an image drawn with its coordinate axes"))
        edits = []
        for a, b, text in _string_literals(script):
            path = split_sheet(text)[0]
            if "\n" in path or not re.match(r"[A-Za-z]:[\\/]|/|\\\\", path) \
                    or not os.path.splitext(path)[1] or _inside(path, files_dir):
                continue
            if not os.path.exists(path):
                if own or is_plot_script(script):
                    left[path] = "file not found"
            elif is_plot_script(script):
                continue                                     # plot_tables copies these
            elif not own:
                left[path] = "read by a script of the figure, which was left as it is"
            else:
                try:
                    edits.append((a, b, repr(_copy(path, files_dir))))
                except OSError as e:
                    left[path] = e.strerror or str(e)
        for a, b, new in reversed(edits):
            script = script[:a] + new + script[b:]
        if edits:
            el.text = f'""{script}""' if wrapped else script
            changed = True
    if changed:
        write_atomic(pyf_path, ET.tostring(tree.getroot(), encoding="unicode"))
    return list(left.items())
