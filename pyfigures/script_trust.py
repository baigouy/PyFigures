"""Which panel scripts of a figure need the person's yes before they run.

Opening a .pyf runs its panels' scripts. Every figure with a data plot asked "Security
Warning" (a plot is a script), so people learnt to click Yes; and some ways of opening a
figure did not ask at all (review 2026-12-17). Now one rule, asked in one place:

- a script PyFigures generated itself (data plot, seaborn plot, table panel) is
  recognised by regenerating it from its settings: identical text, and a row filter that
  is only a comparison (pyfigures.safe_where) -> trusted, never asked;
- a script the person accepted this session, or that already runs in the open window
  (registered when the window saves its state: undo, recovery copies, the chat's
  transactions), is trusted for the rest of the session;
- anything else asks, once.

User, 2026-12-18: "security should be there but should not make it too painful".
"""
from __future__ import annotations

import hashlib
import threading
import xml.etree.ElementTree as ET

_accepted: set[str] = set()
_generated_cache: dict[str, bool] = {}
_lock = threading.Lock()


def _hash(script: str) -> str:
    return hashlib.sha256(script.encode("utf-8", "surrogatepass")).hexdigest()


def scripts_of(xml_string: str) -> list[str]:
    """The panel scripts of a figure's XML (decoded, non-empty)."""
    try:
        root = ET.fromstring(xml_string)
    except ET.ParseError:
        try:
            from batoolset.serializations.tools import _fromstring_with_repair
            root = _fromstring_with_repair(xml_string)
        except Exception:
            return ["<unreadable figure>"]          # cannot tell: ask
    from pyfigures.mcp_tools.core import _decode
    out = []
    for el in root.iter("custom_loading_script"):
        value = _decode(el.text)
        if isinstance(value, str) and value.strip() and value.strip() != "None":
            out.append(value)
    return out


def _regenerated_data_plot(script: str) -> bool:
    from pyfigures.assistant.plot_info import parse_data_plot
    spec = parse_data_plot(script)
    if not spec:
        return False
    from pyfigures.mcp_tools import content as C
    layout = {k: spec.get(k) for k in C.PLOT_LAYOUT_KEYS if spec.get(k) is not None}
    layout.update(C._sel(spec))
    for k in C._FACET_KEYS:
        if spec.get(k) is not None:
            layout[k] = spec[k]
    for k in ("show_ylabel", "show_xlabel", "show_points"):
        if spec.get(k) is False:
            layout[k] = False
    again = C._make_data_plot_script(
        spec["csv"], spec["kind"], spec["error"], spec["annotate_stats"], spec["only_significant"],
        spec["title"], spec["ylabel"], spec["xlabel"], spec["stats_mode"],
        latex=spec.get("latex", False), colors=spec.get("colors"), layout=layout)
    return again == script and _plain_filter(spec.get("where"))


def _regenerated_from_marker(script: str) -> bool:
    from pyfigures import seaborn_plot, table_panel
    for module in (seaborn_plot, table_panel):
        if script.startswith(module.MARKER):
            # the settings are written twice: sorted in the header line (JSON) and in
            # their own order in the body (_spec = {...}); both must agree, and the
            # script rebuilt from the body's must be the very same text
            import ast
            import json
            try:
                header = json.loads(script.splitlines()[0][len(module.MARKER):])
                line = next(ln for ln in script.splitlines() if ln.startswith("_spec = "))
                spec = ast.literal_eval(line[len("_spec = "):])
            except (ValueError, IndexError, StopIteration, SyntaxError):
                return False
            return (isinstance(spec, dict) and spec == header and module.make_script(spec) == script
                    and _plain_filter(spec.get("where")))
    return False


def _plain_filter(where) -> bool:
    from pyfigures.safe_where import check_where
    return check_where(where) is None


def is_generated(script: str) -> bool:
    """True when *script* is exactly what PyFigures writes for a data plot, seaborn plot
    or table panel (rebuilt from its own settings), with a plain row filter."""
    key = _hash(script)
    with _lock:
        if key in _generated_cache:
            return _generated_cache[key]
    try:
        ok = _regenerated_from_marker(script) or _regenerated_data_plot(script)
    except Exception:
        ok = False
    with _lock:
        if len(_generated_cache) > 5000:
            _generated_cache.clear()
        _generated_cache[key] = ok
    return ok


def untrusted(xml_string: str) -> list[str]:
    """The figure's scripts that need the person's yes (empty: open it without asking)."""
    out = []
    for s in scripts_of(xml_string):
        with _lock:
            known = _hash(s) in _accepted
        if not known and not is_generated(s):
            out.append(s)
    return out


def accept(scripts):
    """The person said yes to these scripts (or they already run in the open window)."""
    with _lock:
        for s in scripts:
            if isinstance(s, str) and s.strip():
                _accepted.add(_hash(s))


def accept_xml(xml_string: str):
    accept(scripts_of(xml_string))


def forget_all():
    """Tests: a fresh session."""
    with _lock:
        _accepted.clear()
        _generated_cache.clear()
