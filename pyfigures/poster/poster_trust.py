"""Which figures of a poster may run their panel scripts when no window can ask.

Drawing a .pyf runs its panels' scripts. The poster window asks (pyfigures.script_trust);
the command line and the MCP tools cannot, and drew the figures of a poster someone sent
without a word (2026-12-26). Without a window a figure is now drawn only when:

- PyFigures wrote its scripts itself, or they were accepted in this process
  (script_trust.untrusted: the figure editor's own rule);
- the person allowed these very scripts for a poster before, in the poster window or with
  --allow-scripts / allow_scripts=true (remembered here, by the scripts' hash);
- the person placed this very file on a poster on this computer (see placed_here).

Anything else is not run: the poster keeps the figure's stored picture and says so.
"""
from __future__ import annotations

import json
import os

UNREADABLE = '<unreadable figure>'      # script_trust's mark for a figure it cannot read


class ScriptsNotAllowed(PermissionError):
    pass


def _store():
    from pyfigures.recipe import _trust_store
    return os.path.join(os.path.dirname(_trust_store()), 'trusted_poster_scripts.json')


def _known():
    try:
        with open(_store(), encoding='utf-8') as f:
            return [h for h in json.load(f) if isinstance(h, str)]
    except (OSError, ValueError, TypeError):
        return []


def _read(pyf_path):
    with open(pyf_path, encoding='utf-8') as f:
        return f.read()


def remember(scripts):
    """The person allowed these scripts: posters do not need a new yes for them."""
    from pyfigures.atomic_io import write_atomic
    from pyfigures.script_trust import _hash, is_generated
    known = _known()
    new = {_hash(s) for s in scripts if s != UNREADABLE and not is_generated(s)} - set(known)
    if not new:
        return
    try:
        write_atomic(_store(), json.dumps((known + sorted(new))[-2000:]), make_dirs=True)
    except OSError:
        pass                            # not remembered: the next export says so again


def remember_figure(pyf_path):
    """Remember the scripts of a figure that may run in this process."""
    from pyfigures import script_trust
    try:
        remember(script_trust.scripts_of(_read(pyf_path)))
    except (OSError, UnicodeDecodeError):
        pass


def remember_accepted(pyf_paths):
    """Remember the figures whose scripts this process already accepted (the open window's,
    before a command line process draws them)."""
    from pyfigures import script_trust
    for path in pyf_paths:
        try:
            xml = _read(path)
        except (OSError, UnicodeDecodeError):
            continue
        if not script_trust.untrusted(xml):
            remember(script_trust.scripts_of(xml))


def placed_here(pyf_path, picture_path):
    """True when the person put this very file on a poster on this computer: its picture is
    in their render folder and the file has not changed since."""
    try:
        figure = os.stat(pyf_path)
        # st_ctime: when the file came to this folder (Windows) or last changed (elsewhere);
        # a received file can carry an old modification time
        return os.stat(picture_path).st_mtime >= max(figure.st_mtime, figure.st_ctime)
    except OSError:
        return False


def not_allowed(pyf_path):
    """The figure's scripts nobody allowed yet ([]: it can be drawn)."""
    from pyfigures import script_trust
    try:
        scripts = script_trust.untrusted(_read(pyf_path))
    except OSError:
        return []                       # the render reports the missing / unreadable file
    except UnicodeDecodeError:
        return [UNREADABLE]
    if not scripts:
        return []
    known = set(_known())
    return [s for s in scripts if s == UNREADABLE or script_trust._hash(s) not in known]


def check(pyf_path, picture_path):
    """Raise ScriptsNotAllowed unless *pyf_path* may be drawn without asking."""
    scripts = not_allowed(pyf_path)
    if not scripts:
        return
    if placed_here(pyf_path, picture_path):
        remember_figure(pyf_path)       # a later edit of the figure keeps its scripts allowed
        return
    raise ScriptsNotAllowed(
        f'its {len(scripts)} panel script(s) were not run: PyFigures did not write them. If you trust '
        'them, allow them with --allow-scripts (command line) or allow_scripts=true (MCP, after '
        'asking the user)')
