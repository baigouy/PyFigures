"""The files the export tools write: never at the cost of a file that is not theirs.

- ``in_use(document)``: every file a figure (or poster) reads: panels, channels, plot
  tables, scripts, its sidecars. An export onto one of them is refused.
- a file that exists and that PyFigures did not write (or that was edited since) is kept
  beside the export as ``name.previous.ext``. PyFigures' own earlier output is replaced
  without a word, so an export can be repeated.

What was written is remembered per user (path, size, date and hash), and read back from
the call history of the figure for older exports.
"""
from __future__ import annotations

import ast
import datetime
import json
import os
import shutil
import threading

_LIMIT = 3000                 # files remembered
_ACTIVE = threading.local()   # outputs a running tool already takes care of
_LOCK = threading.Lock()


def key(path) -> str:
    return os.path.normcase(os.path.abspath(path))


# ---------------------------------------------------------------------------
# files a document uses
# ---------------------------------------------------------------------------
def in_use(document: str) -> dict[str, str]:
    """{key: what it is} of the files a .pyf figure reads, and the figure itself."""
    from pyfigures.history import SIDECAR_EXTS
    from pyfigures.path_resolution import PathResolver
    from pyfigures.plot_tables import _string_literals, split_sheet
    from .core import _decode, _load
    folder = os.path.dirname(os.path.abspath(document))
    found = {key(document): f"the figure itself ({os.path.basename(document)})"}
    stem = os.path.splitext(os.path.abspath(document))[0]
    for ext in SIDECAR_EXTS:
        found[key(stem + ext)] = f"a file of the figure ({os.path.basename(stem + ext)})"
    try:
        _, root = _load(document, resolve=False)
    except Exception:
        return found
    resolver = PathResolver(document)

    def add(name, what):
        file = split_sheet(name)[0].split("#", 1)[0] if not os.path.isfile(name) else name
        if not os.path.isabs(file):
            file = os.path.join(folder, file)
        for place in (file, resolver.resolve(file)):        # as stored, and where it is now
            if place:
                found.setdefault(key(place), f"{what} ({os.path.basename(place)})")

    for img in root.iter("Image2D"):
        name = _decode(img.findtext("filename"))
        names = name if isinstance(name, list) else [name]
        if isinstance(name, str) and name.startswith("["):
            try:
                names = ast.literal_eval(name)
            except (ValueError, SyntaxError):
                names = [name]
        for n in names:
            if isinstance(n, str) and n not in ("None", "@template@", ""):
                add(n, "a source image of the figure")
        script = _decode(img.findtext("custom_loading_script"))
        if isinstance(script, str) and script != "None":
            for _a, _b, text in _string_literals(script):
                # a path, not any other text of the script
                if "\n" not in text and "\0" not in text and len(text) < 1000 \
                        and os.path.splitext(split_sheet(text)[0])[1] and (
                        os.path.isabs(text) or os.path.isfile(os.path.join(folder, text))):
                    add(text, "a file a panel of the figure reads")
    return found


# ---------------------------------------------------------------------------
# files PyFigures wrote
# ---------------------------------------------------------------------------
def _record_path() -> str:
    from platformdirs import user_data_path
    return str(user_data_path("PyFigures", appauthor=False) / "written_files.json")


def _written() -> dict:
    try:
        with open(_record_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, ImportError):
        return {}


def wrote(*paths) -> None:
    """Remember that PyFigures wrote these files."""
    from pyfigures.atomic_io import write_atomic
    from pyfigures.source_snapshot import _entry
    with _LOCK:
        data = _written()
        for p in paths:
            data.pop(key(p), None)
            try:
                data[key(p)] = _entry(p)
            except OSError:
                continue
        if len(data) > _LIMIT:
            data = {k: v for k, v in data.items() if os.path.isfile(k)}
            data = dict(list(data.items())[-_LIMIT:])
        try:
            write_atomic(_record_path(), json.dumps(data), make_dirs=True)
        except (OSError, ImportError):
            pass                    # at worst the next export keeps a copy of this one


def ours(path: str, documents=()) -> bool:
    """Whether *path* holds what PyFigures last wrote there (also true for an empty file)."""
    from pyfigures.source_snapshot import _sha256
    try:
        st = os.stat(path)
    except OSError:
        return True
    if st.st_size == 0:
        return True
    entry = _written().get(key(path))
    if entry and entry.get("size") == st.st_size:
        if entry.get("mtime_ns") == st.st_mtime_ns:
            return True
        if entry.get("sha256") and entry["sha256"] == _sha256(path):
            return True
    # written before there was a record: the figure's call history says so
    from pyfigures import history
    for doc in documents:
        for call in reversed(history.entries(doc)):
            if call.get("status") == "error" or not isinstance(call.get("arguments"), dict):
                continue
            if not any(isinstance(call["arguments"].get(a), str) and key(call["arguments"][a]) == key(path)
                       for a in ("out_path", "out_html", "out_pyf")):
                continue
            try:
                when = datetime.datetime.fromisoformat(call["time"]).timestamp()
            except (KeyError, TypeError, ValueError):
                continue
            if st.st_mtime <= when + 2:
                return True
    return False


# ---------------------------------------------------------------------------
# around a call that writes files
# ---------------------------------------------------------------------------
def _sidecars(path):
    from pyfigures.history import SIDECAR_EXTS
    stem = os.path.splitext(path)[0]
    return [(ext, stem + ext) for ext in SIDECAR_EXTS if os.path.isfile(stem + ext)] \
        if path.lower().endswith(".pyf") else []


def _keep(path: str) -> list[tuple[str, str]]:
    """Copy *path* (a figure with its sidecars) to a free ``name.previous.ext``."""
    stem, ext = os.path.splitext(path)
    base, k = stem + ".previous", 2
    while os.path.exists(base + ext):
        base, k = f"{stem}.previous{k}", k + 1
    done = []
    for src, dst in [(path, base + ext)] + [(p, base + e) for e, p in _sidecars(path)]:
        shutil.copy2(src, dst)
        done.append((src, dst))
    return done


def _state(path):
    try:
        st = os.stat(path)
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None


class Guard:
    """Keeps the files a tool is about to replace that are not PyFigures' own::

        guard = Guard(paths, documents)     # raises OSError when a copy cannot be made
        ... the tool runs ...
        kept = guard.close()                # ["photo.previous.png"], usually []
    """

    def __init__(self, paths, documents=()):
        active = _ACTIVE.__dict__.setdefault("keys", set())
        documents = [d for d in documents if d.lower().endswith(".pyf")]
        self.paths = [p for p in dict.fromkeys(os.path.abspath(p) for p in paths)
                      if key(p) not in active and not os.path.isdir(p)]
        self.before = {p: _state(p) for p in self.paths}
        self.copies = {}
        try:
            for p in self.paths:
                if self.before[p] is not None and not ours(p, documents):
                    self.copies[p] = _keep(p)
        except OSError:
            self._drop(self.copies)
            raise
        self.keys = {key(p) for p in self.paths}
        active |= self.keys

    @staticmethod
    def _drop(copies):
        for pairs in copies.values():
            for _src, dst in pairs:
                try:
                    os.remove(dst)
                except OSError:
                    pass

    def close(self) -> list[str]:
        _ACTIVE.keys -= self.keys
        changed = [p for p in self.paths if _state(p) != self.before[p]]
        self._drop({p: c for p, c in self.copies.items() if p not in changed})   # nothing was written
        fresh = [p for p in changed if os.path.isfile(p)]
        if fresh:
            wrote(*fresh)
        return [self.copies[p][0][1] for p in changed if p in self.copies]
