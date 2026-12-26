"""Live session of the open figure editor: requests from the local HTTP
bridge run on the Qt thread, with revisions, recovery copies and one undo
step per edit. State lives in ``pyfigures.assistant.runtime_dir()``.
Ported from the MCP partner prototype by packaging/port_assistant.py."""
import os
import sys
from pathlib import Path
import argparse
import collections
import hashlib
import html
import json
import queue
import secrets
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pyfigures.assistant import runtime_dir
from pyfigures.gui.pfgui import EZFIG_GUI, QApplication, QTimer, object_to_xml, TAText2D, Image2D
from qtpy.QtCore import QSettings
from .partner_gui import PartnerGUI
from pyfigures.gui.selection_badges import panel_kind
EZFIG_GUI = PartnerGUI

STATE = runtime_dir()
KEPT_ANSWERS = 100          # answers kept for a repeated request ID (the IDs all are)
_FORGOTTEN = object()
SCRIPT_REFUSED = ('SCRIPT_REFUSED: this edit adds a panel script that PyFigures did not write and the user has not '
                  'accepted. Nothing was changed.')


def _same_path(path):
    return os.path.normcase(os.path.abspath(path))


# operations that change the figure (and may read many images) run on the GUI
# thread: without a sign the window looked frozen for seconds (16 images: 7 s, 2026-11-16)
# batched removals run last address first (see original_tool)
REMOVALS_BY_ADDRESS = {'remove_image', 'remove_group', 'remove_annotation'}


def _address_key(item):
    """Where an item points: (group path, image index, annotation index); later = larger."""
    def number(value):
        return -1 if value is None else int(value)
    return (tuple(int(v) for v in (item.get('group_path') or [])), number(item.get('image_index')),
            number(item.get('annotation_index')))


_BUSY_OPERATIONS = {'original_tool': None, 'arrange_rows': 'arranging the images in rows',
                    'existing_batch': 'editing the figure'}


def busy_message(req):
    """What the status bar says while a chat operation runs, or None (quick reads)."""
    op = req.get('operation')
    if op not in _BUSY_OPERATIONS:
        return None
    if op != 'original_tool':
        return 'Chat: ' + _BUSY_OPERATIONS[op] + '…'
    args = req.get('arguments') or {}
    tool = str(args.get('tool') or 'operation')
    if tool.startswith(('get_', 'list_', 'inspect_', 'describe_', 'check_', 'find_')):
        return None
    n = len(args.get('batch') or [])
    if tool == 'add_image':
        what = f'adding {n} images' if n > 1 else 'adding an image'
    else:
        what = tool.replace('_', ' ') + (f' ({n} items)' if n > 1 else '')
    return f'Chat: {what}…'


class busy_window:
    """Wait cursor + status message while a chat operation runs on the GUI thread."""

    def __init__(self, window, req):
        self.window, self.message = window, busy_message(req)

    def __enter__(self):
        if self.message:
            try:
                from qtpy.QtCore import Qt, QEventLoop
                from qtpy.QtWidgets import QApplication
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                self.window.statusBar().showMessage(self.message)
                # painted now, before the work blocks the event loop (no user input meanwhile)
                QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
            except Exception:
                self.message = None
        return self

    def __exit__(self, *exc):
        if self.message:
            try:
                from qtpy.QtWidgets import QApplication
                QApplication.restoreOverrideCursor()
                status = self.window.statusBar()
                if status.currentMessage() == self.message:
                    status.clearMessage()
            except Exception:
                pass
        return False

class Session:
    def __init__(self, window, recovery_dir=None):
        self.window = window
        # (time, operation) of the last request from another AI app (Hermes, Claude...), not the
        # chat panel: the panel says so (user 2026-11-23: it kept saying "Mistral" while Hermes
        # drove the figure)
        self.last_external = None
        self.id = str(uuid.uuid4())
        self.revision = 0
        self.fingerprint = None
        self.requests = queue.Queue(maxsize=100)
        self.results = {}
        self._kept_answers = collections.deque()
        self._ticks, self._synced_mark = 0, None
        from .recovery import Recovery
        self.runtime = STATE
        self.recovery = Recovery(self, recovery_dir or STATE)
        window._live_session = self
        self._sidecars_seen = None
        self._sidecars_figure = None          # the window's figure (_document_id) they belong to
        # sharing stopped and started again before a save: the chat's unsaved text goes on
        previous = getattr(window, '_chat_sidecars', None)
        if previous is not None and previous._sidecars_seen is not None:
            Path(self._staged_base()).parent.mkdir(parents=True, exist_ok=True)
            window._copy_sidecars(previous._staged_base(), self._staged_base())
            self._sidecars_seen = previous._sidecars_seen
            self._sidecars_figure = previous._sidecars_figure
        window._chat_sidecars = self          # kept after sharing stops: Save still needs it
        from .pointer_context import PointerContext
        self.pointer = PointerContext(self)
        self.timer = QTimer(window)
        self.timer.timeout.connect(self.drain)
        self.timer.start(40)
        self.recovery_timer = QTimer(window)
        self.recovery_timer.timeout.connect(self._recover_if_changed)
        self.recovery_timer.start(1500)

    def _remember(self, request_id, signature, result):
        """Every request ID is kept (a repeated one is never run twice), but only the
        latest answers: each holds a whole description of the figure, and 10000 of them
        stayed in memory, after which the session refused everything (review
        2026-12-17)."""
        self.results[request_id] = (hashlib.sha256(signature.encode()).hexdigest(), result)
        self._kept_answers.append(request_id)
        while len(self._kept_answers) > KEPT_ANSWERS:
            old = self._kept_answers.popleft()
            self.results[old] = (self.results[old][0], _FORGOTTEN)

    def _change_mark(self):
        """Cheap to read, different after an edit that made an undo checkpoint."""
        w = self.window
        return (w.current_index, len(w.undo_stack), len(w.redo_stack), w.last_called_state,
                getattr(w, 'counter', 0), w._dirty, w.current_file,
                len(w.paint.EZFIG_panel.shapes_to_draw))

    def _recover_if_changed(self):
        """The recovery timer (1.5 s): the whole figure was written to XML at every tick,
        even idle. Now only after a change, and every 20th tick (30 s) in case one left no
        undo checkpoint."""
        self._ticks += 1
        timers = [getattr(self.window, 'main_space_spinner_changed_timer', None),
                  getattr(self.window.paint.EZFIG_panel, 'timer', None)]
        pending = any(t is not None and t.isActive() for t in timers)
        if not pending and self._ticks % 20 and self._change_mark() == self._synced_mark:
            return
        self.auto_recover()
        self._synced_mark = self._change_mark()

    def auto_recover(self):
        try:
            self.sync()
        except Exception as exc:
            self.recovery.error = str(exc)

    # Caption, statistics, alt text and target written by the chat wait in a working copy
    # (<runtime>/original_<id>/current.*) until the figure is saved.
    def _staged_base(self):
        return str(self.runtime / ('original_' + self.id) / 'current')

    def _read_sidecars(self, base):
        return {ext: Path(base + ext).read_bytes() if os.path.isfile(base + ext) else None
                for ext in self.window._SIDECAR_EXTS}

    def _sidecars_match(self, base):
        """The working copy belongs to the figure at *base*, as its files are now."""
        self._sidecars_seen = (_same_path(base), self._read_sidecars(base))
        self._sidecars_figure = getattr(self.window, '_document_id', None)

    def refresh_sidecars(self, base=None, start=False):
        """Bring in the working copy what changed beside the figure since it was read: a
        caption typed in the window, or another figure opened (its old text was used for
        both). Text the chat wrote and nobody changed since stays, until the figure is given
        up: opened again, the same file has only what was saved."""
        if self._sidecars_seen is None and not start:
            return
        base, staged = base or self.window._sidecar_base(), self._staged_base()
        if _same_path(base) == _same_path(staged):
            return                                    # an edit is running on the working copy
        now = self._read_sidecars(base)
        seen_base, seen = self._sidecars_seen or (None, {})
        figure = getattr(self.window, '_document_id', None)
        if figure != self._sidecars_figure:
            seen_base = None
        for ext, data in now.items():
            if _same_path(base) != seen_base or data != seen.get(ext):
                if data is None:
                    Path(staged + ext).unlink(missing_ok=True)
                else:
                    Path(staged + ext).write_bytes(data)
        self._sidecars_seen, self._sidecars_figure = (_same_path(base), now), figure

    def copy_sidecars_to(self, dst_base, base=None, becomes_figure=False):
        """The figure's sidecars, with what the chat wrote, copied beside *dst_base*.
        *base*: where they are now (default: the window's figure); *becomes_figure*: the
        window then works on *dst_base* (Save, Save As)."""
        base = base or self.window._sidecar_base()
        self.refresh_sidecars(base)
        if _same_path(dst_base) != _same_path(base):
            self.window._drop_replaced_sidecars(base if self._sidecars_seen is None else self._staged_base(), dst_base)
        self.window._copy_sidecars(base, dst_base)
        if self._sidecars_seen is not None:
            self.window._copy_sidecars(self._staged_base(), dst_base)
            if becomes_figure:
                self._sidecars_match(dst_base)

    def sync(self):
        w = self.window
        self.refresh_sidecars()
        w._flush_pending_checkpoints()
        w.paint.EZFIG_panel.repaint()
        data = object_to_xml(list(w.paint.EZFIG_panel.shapes_to_draw) + [w.serializable_font], is_list=True)
        metadata = (w.main_space_spinner.value(), w.auto_lettering_checkbox.isChecked(),
                    w.letter_line_edit.text(), str(w.paint.EZFIG_panel.page_background), w.current_file)
        staged = STATE / ('original_' + self.id)
        metadata += tuple((ext, hashlib.sha256((staged / ('current' + ext)).read_bytes()).hexdigest())
                          for ext in ('.caption.json', '.stats.json', '.alttext.json', '.target.json')
                          if (staged / ('current' + ext)).exists())
        digest = hashlib.sha256((data + repr(metadata)).encode()).hexdigest()
        if digest != self.fingerprint:
            self.revision += 1
            self.fingerprint = digest
            self.recovery.capture()

    def _last_chat_records(self):
        actions = getattr(self, 'actions', None)
        if actions is None:
            return None, []
        active = actions.active
        records = []
        for path in actions.root.glob('*/journal.json'):
            try:
                record = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            if (not active or record.get('id') != active['record']['id']) and record.get('changed'):
                records.append(record)
        return active, records

    def _is_last_chat_result(self):
        """True when the figure is what the chat's last change made (undoing it is undoing the chat)."""
        active, records = self._last_chat_records()
        if active and any(o.get('status') == 'completed' for o in active['record']['operations']):
            return True
        if not records:
            return False
        last = max(records, key=lambda r: r.get('created_at', 0))
        if last.get('status') != 'applied' or not active:
            return False
        from .assistant_actions import capture
        return capture(self, active['folder'] / 'undo_guard.pyf') == last.get('after_digest')

    def _check_assistant_undo(self):
        """An undo asked by the chat as the first edit of its message must not undo
        something else: when the user already undid the chat's last change (the
        message's undo button), the step before belongs to the user (user chat
        2026-11-12: "No I just wanted you to open the dialog" -> the model's undo
        removed the opened figure)."""
        active, records = self._last_chat_records()
        if not active or not records:
            return
        if any(o.get('status') == 'completed' and o.get('operation') not in ('undo', 'redo')
               for o in active['record']['operations']):
            return                                   # undoing its own edit of this message
        last = max(records, key=lambda r: r.get('created_at', 0))
        quoted = '("' + str(last.get('request', ''))[:80] + '")'
        if last.get('status') == 'undone':
            from .assistant_actions import capture
            if last.get('undo_digest') and capture(self, active['folder'] / 'undo_guard.pyf') != last['undo_digest']:
                return                               # the user changed things since: theirs to undo
            raise ValueError('ALREADY_UNDONE: the user already undid your last change ' + quoted + ' with its undo '
                             'button: the figure is back as it was before it. Another undo would remove an older step '
                             'that is not yours. Nothing was undone; do not undo, do what the user asks now.')
        from .assistant_actions import capture
        if last.get('status') == 'applied' and last.get('baseline') \
                and capture(self, active['folder'] / 'undo_guard.pyf') == last['baseline']:
            # the user's own Ctrl+Z (or the chat's earlier undos) took the change back: what
            # was left of it could be undone, never more (the user's request, 2026-11-12)
            raise ValueError('ALREADY_UNDONE: your last change ' + quoted + ' is already fully undone (the user pressed '
                             'Undo in PyFigures, or your earlier undos took it back): the figure is as it was before it. '
                             'A further undo would remove an older step that is not yours. Nothing was undone.')

    def snapshot(self):
        self.sync()
        from .gui_selection import sync_editor,native_dialog_titles
        sync_editor(self)
        from .partner_gui import panels, letters, state as lettering_state, selection_state
        from .figure_state import specification
        from .pointer_context import geometry
        # a panel whose image file moved draws an error placeholder; without
        # this a model asked "why do they all say error?" could not tell
        missing = set(self.window._missing_image_files())
        unreadable = set(self.window._missing_image_files(unreadable=True))
        references = [{'panel_id': '/'.join(map(str, (*gp, ix))), 'group_path': list(gp),
                       'source_file': str(p.filename) if getattr(p, 'filename', None) else None,
                       'source_missing': ('not found' if p.filename in missing else
                                          'could not be read' if p.filename in unreadable else None),
                       'image_index': ix, 'letters': [a.getPlainText() for a in letters(p)],
                       'rotation_degrees': getattr(p, 'theta', 0), 'geometry': geometry(p),
                       # answers "is c calibrated?", "any scale bars?", "which colours?" without another tool
                       'pixel_size': getattr(p, 'px_to_unit_conversion_factor', None) or None,   # 0 = not set
                       'scale_bars': sum(type(a).__name__ == 'ScaleBar' for a in (p.annotations or [])),
                       'luts': [str(l) if l is not None else None for l in (getattr(p, 'LUTs', None) or [])] or None,
                       # what each channel really shows (its LUT, else the file's own colour):
                       # "swap channels 1 and 2" permutes these (user chat 2026-11-05)
                       'channel_colours': channel_colours(p),
                       # which of them are actually visible: with channel 2 hidden, a model
                       # read channel_colours ["RED","GREEN"] as "shown in red and green"
                       # (text-only model benchmark, 2026-11-17)
                       'visible_channels': visible_channels(p),
                       # the file's own colours: what set_lut "NONE" gives back ("colours look
                       # unnatural" -> offer these first, 2026-11-12)
                       'file_colours': file_colours(p),
                       # None = a single image; else Z/T/channel counts and what is shown
                       'stack': stack_summary(p),
                       # 'image' (pixels), 'code' (script / plot) or 'vector' (SVG, PDF)
                       'kind': panel_kind(p),
                       # the number the canvas shows on a selected panel; panel_ref "#3" names it
                       'number': number}
                      for number, (gp, ix, p) in enumerate(panels(self.window.paint.EZFIG_panel.shapes_to_draw), 1)]
        for r, (_gp, _ix, p) in zip(references, panels(self.window.paint.EZFIG_panel.shapes_to_draw)):
            # what to call it in a reply: its letter, else "#N" (never the panel_id)
            r['name'] = panel_name(r)
            # "list image dimensions": the numpy shape with its axes, tzyxc (user 2026-11-16:
            # the answer gave width x height only, the axes were meant)
            if r.get('kind') == 'image':
                r['dimensions'] = numpy_dimensions(p, (r.get('geometry') or {}).get('source_size'), r.get('stack'))
            elif r.get('kind') == 'code':
                # what it draws: a data plot's CSV, settings, groups and statistics, or a
                # script's code (user, 2026-11-18: q34/q35 found "no p-values", "no
                # comparisons" on a box plot with brackets; q33 broke it with set_script)
                from .plot_info import describe_code_panel
                try:
                    r['code'] = describe_code_panel(p)
                except Exception as e:
                    r['code'] = {'type': 'unknown', 'error': f'{type(e).__name__}: {e}'[:200]}
        from .advanced_annotations import describe, text_inspection_record
        annotations = [text_inspection_record(a, '/'.join(map(str, (*gp, ix))), gp, ix,
                        index, sum(isinstance(v, TAText2D) for v in p.annotations[:index]))
                       for gp, ix, p in panels(self.window.paint.EZFIG_panel.shapes_to_draw)
                       for index, a in enumerate(p.annotations or []) if isinstance(a, TAText2D) and not a.is_letter]
        rois=[dict(panel_id='/'.join(map(str,(*gp,ix))),annotation_index=index,**describe(a))
              for gp,ix,p in panels(self.window.paint.EZFIG_panel.shapes_to_draw)
              for index,a in enumerate(p.annotations or [])
              if type(a).__name__ in ('Rectangle2D','Rect2D','Ellipse2D','Circle2D','Square2D','Line2D','Polygon2D','PolyLine2D','Freehand2D')]
        # the magnified insets: a model told panel b had "no insets yet" (user chat 2026-11-12)
        insets = []
        for gp, ix, p in panels(self.window.paint.EZFIG_panel.shapes_to_draw):
            anns = list(p.annotations or [])
            ids = {getattr(a, 'link_id', None): i for i, a in enumerate(anns) if getattr(a, 'link_id', None)}
            for index, a in enumerate(anns):
                if isinstance(a, Image2D) and not getattr(a, 'isText', False):
                    insets.append(dict(panel_id='/'.join(map(str, (*gp, ix))), annotation_index=index,
                                       placement=str(getattr(a, 'placement', '') or ''),
                                       shows_region=dict(left=a.crop_left, right=a.crop_right, top=a.crop_top, bottom=a.crop_bottom),
                                       roi_annotation_index=ids.get(getattr(a, 'follows_roi', None))))
        objects = self.window.paint.EZFIG_panel.shapes_to_draw
        letter_state = lettering_state(self.window)
        return {'figure_summary': figure_summary(objects, references, missing | unreadable,
                                                 row_letters=[r['text'] for r in letter_state.get('row_letters') or []]),
                'session_id': self.id, 'revision': self.revision,
                'text_annotations': annotations,
                'roi_annotations': rois,
                'insets': insets,
                'selection': selection_state(self.window),
                'verified_letter_specification': specification(letter_state),
                'panel_references': references,
                **({'missing_source_files': {
                    'not_found': sorted(missing), 'could_not_be_read': sorted(unreadable),
                    'effect': 'these panels show an error placeholder instead of the image',
                    'fix': 'the files moved or were renamed: ask the user where they are now, then remap the '
                           'paths (tool remap_paths; GUI: QC > Remap image paths...)'}}
                   if missing or unreadable else {}),
                'last_canvas_click': self.pointer.snapshot(),
                'annotation_editor_status': getattr(self, '_annotation_editor_status', 'closed'),
                'annotation_editor_open': bool(getattr(self, '_annotation_editor_pending', False)),
                'annotation_editor_panel_id': getattr(self, '_annotation_editor_panel_id', None),
                'native_gui_available': True,
                'native_dialogs': native_dialog_titles(self),
                'native_gui_jobs': list(self.native_gui.jobs.values())[-10:] if hasattr(self,'native_gui') else [],
                'path': self.window.current_file, 'dirty': self.window._dirty,
                # short and early in the chat's context: "export it with the same name as the pyf"
                # (2026-11-13: the path sat deep in a 63 KB inspect result, 9 searches, no answer)
                'document': document_info(self.window.current_file, self.window._dirty),
                'row_spacing_px': self.window.main_space_spinner.value(),
                'persistence': {'source_saved': not self.window._dirty,
                                'recovery_snapshot': self.recovery.latest,
                                'recovery_error': self.recovery.error},
                'lettering': {'automatic': self.window.auto_lettering_checkbox.isChecked(),
                              'default_position': str(self.window.serializable_font.placement),
                              # 'row': one letter per row, outside the rows on the left
                              'layout': getattr(self.window.paint.EZFIG_panel, 'letter_layout', 'panel'),
                              'row_letter_align': getattr(self.window.paint.EZFIG_panel, 'row_letter_align', 'top'),
                              'layout_operation': 'set_panel_letter_layout',
                              'bulk_operation': 'edit_panel_letters'},
                'objects': [{'id': str(i), 'type': type(obj).__name__,
                             'image_count': count_images(obj),
                             'text': label_text(obj).getPlainText() if label_text(obj) else None}
                            for i, obj in enumerate(self.window.paint.EZFIG_panel.shapes_to_draw)],
                'capabilities': ['bulk_letters', 'letter_state', 'save_copy', 'recover', 'add_label', 'set_label', 'preview', 'undo', 'redo',
                                 'arrange_rows', 'existing_read', 'existing_batch', 'original_tool']}

    def execute(self, req):
        from .gui_selection import sync_editor
        sync_editor(self)
        if req['operation'] == 'manual_guide':
            from .manual_help import explain
            return explain(req.get('arguments', {}).get('topic', 'overview'))
        if req['operation'] == 'request_rules':           # read-only: the rules the request's words call for
            from .categorized_mcp import request_rules
            args = req.get('arguments', {})
            return {'rules': request_rules(args.get('text', ''), args.get('earlier', ''))}
        if not getattr(self, '_action_passthrough', False):
            op = req['operation']
            controls = {'action_begin', 'action_finish', 'action_undo', 'action_redo', 'action_recover'}
            if op in controls:
                if not hasattr(self, 'actions'):
                    from .assistant_actions import ActionManager
                    self.actions = ActionManager(self)
                args = req.get('arguments', {})
                method = {'action_begin': 'begin', 'action_finish': 'finish',
                          'action_undo': 'undo', 'action_redo': 'redo', 'action_recover': 'recover'}[op]
                return getattr(self.actions, method)(**args)
            if op in ('inspect_native_gui','use_native_gui','open_native_menu','native_gesture','native_drop_files','native_keys'):
                if not hasattr(self,'native_gui'):
                    from .native_gui import NativeGUI
                    self.native_gui=NativeGUI(self)
                args=dict(req.get('arguments',{}))
                if op=='inspect_native_gui': return self.native_gui.inventory(**args)
                self.sync()
                if req.get('session_id')!=self.id or req.get('expected_revision')!=self.revision:
                    raise ValueError('STALE_STATE: Inspect before interacting with native GUI')
                args['request_id']=req.get('request_id')
                method={'use_native_gui':'operate','open_native_menu':'open_menu','native_gesture':'gesture','native_drop_files':'drop_files','native_keys':'keys'}[op]
                return getattr(self.native_gui,method)(**args)
            if op == 'edit_annotation_properties':
                from .gui_selection import sync_editor
                sync_editor(self)
                if getattr(self, '_annotation_editor_pending', False):
                    # the panel's editor is open: change its draft (OK/Cancel decide)
                    self.sync()
                    if req.get('session_id') != self.id or req.get('expected_revision') != self.revision:
                        raise ValueError('STALE_STATE: Inspect before editing the editor draft')
                    from .advanced_annotations import edit_draft
                    return edit_draft(self, **req.get('arguments', {}))
            if getattr(self, '_annotation_editor_pending', False) and op not in ('inspect', 'readability', 'inspect_annotation_objects', 'open_annotation_properties'):
                raise ValueError('ANNOTATION_EDITOR_OPEN: the native "Annotate the image" editor is open and waits for the '
                                 'user. No other tool works until the user presses OK or Cancel in it; there is no tool to '
                                 'close it. Stop calling tools and ask the user to finish or cancel the editor.')
            if op in ('select_live_objects', 'open_annotation_editor', 'open_annotation_properties'):
                self.sync()
                if req.get('session_id') != self.id or req.get('expected_revision') != self.revision:
                    raise ValueError('STALE_STATE: Inspect before selecting or opening an editor')
                if op == 'open_annotation_properties':
                    from .advanced_annotations import open_properties
                    return open_properties(self, **req.get('arguments', {}))
                from .gui_selection import select, open_editor
                return select(self.window, **req.get('arguments', {})) if op == 'select_live_objects' else open_editor(self, **req.get('arguments', {}))
            if getattr(self, 'actions', None) and self.actions.active:
                return self.actions.dispatch(req)
            if op == 'readability':
                from .readability import inspect_readability
                return inspect_readability(self.window)
        if req['operation'] == 'readability':
            from .readability import inspect_readability
            return inspect_readability(self.window)
        if req['operation']=='submission_review':
            from .submission_review import review_live
            return review_live(self,dict(req.get('arguments',{})))
        request_id = req['request_id']
        signature = json.dumps(req, sort_keys=True)
        if request_id in self.results:
            old_signature, result = self.results[request_id]
            if hashlib.sha256(signature.encode()).hexdigest() != old_signature:
                raise ValueError('Request ID reused with different content')
            if result is _FORGOTTEN:
                raise ValueError('This request was already done (its answer is no longer kept); '
                                 'nothing was repeated. Inspect the figure.')
            return result
        self.sync()
        op = req['operation']
        if op == 'inspect':
            result = self.snapshot()
        elif op == 'list_recoveries':
            result = {'snapshots': self.recovery.list()}
        else:
            if req.get('session_id') != self.id:
                raise ValueError('Session unavailable; inspect again')
            if req.get('expected_revision') != self.revision:
                raise ValueError(f'Stale revision; current revision is {self.revision}. Inspect and retry.')
            w = self.window
            panel = w.paint.EZFIG_panel
            args = req.get('arguments', {})
            if op == 'letter_state':
                from .partner_gui import state
                result = {**state(w), 'revision': self.revision}
            elif op == 'inspect_annotation_objects':
                from .advanced_annotations import inspect_objects
                result = inspect_objects(self, **args)
            elif op == 'edit_annotation_properties':
                from .advanced_annotations import edit
                result = edit(self, **args)
            elif op == 'bulk_letters':
                result = self.bulk_letters(args)
            elif op == 'roi_to_inset':
                result = self.bulk_letters(args, roi_inset=True)
            elif op == 'swap_rows':
                result = self.bulk_letters(args, row_swap=True)
            elif op == 'swap_panels':
                result = self.bulk_letters(args, swap=True)
            elif op == 'remove_scale_bars_all':
                result = self.bulk_letters(args, scale_bars=True)
            elif op == 'ungroup_all_images':
                result = self.bulk_letters(args, ungroup=True)
            elif op == 'delete_last_rows':
                result = self.bulk_letters(args, deletion=True)
            elif op == 'reverse_selected_row':
                result = self.bulk_letters(args, reverse_selection=True)
            elif op == 'recover':
                result = self.restore_recovery(args)
            elif op == 'save_copy':
                result = self.save_copy(args)
            elif op == 'original_tool':
                result = self.original_tool(args)
            elif op in ('arrange_rows', 'existing_read', 'existing_batch', 'letter_position'):
                from .existing_tools import arrange_rows, run, set_letter_position
                with tempfile.TemporaryDirectory(prefix='live_tools_', dir=STATE) as directory:
                    path = str(Path(directory) / 'snapshot.pyf')
                    w._save_state_to_file(path)
                    if op == 'existing_read':
                        result = {'results': run(path, args['calls'], read_only=True), **self.snapshot()}
                    else:
                        if op == 'letter_position':
                            response = set_letter_position(path, args['placement'])
                        elif op == 'arrange_rows':
                            response = arrange_rows(path, args.get('columns', 4),
                                args.get('row_width_px') or int(w.size_spinbox.value()),
                                args.get('spacing_px', 3), args.get('row_counts') or None,
                                args.get('group_path') or None)
                        else:
                            response = run(path, args['calls'])
                        # Original tools only touched a temporary snapshot so far.
                        if w.save_state(show_popup=False) is None:
                            raise RuntimeError('Could not checkpoint current document')
                        backup = str(Path(directory) / 'before.pyf')
                        w._save_state_to_file(backup)
                        old_path, old_dirty = w.current_file, w._dirty
                        old_history = (list(w.undo_stack), list(w.redo_stack), w.current_index, w.last_called_state)
                        try:
                            if w.reload_state(path, append=False, skip_add_to_stack=True) is False:
                                raise ValueError(SCRIPT_REFUSED)
                            panel.repaint()
                            page_fit = ''
                            if op == 'arrange_rows':
                                # the rows asked for are kept; too tall for the page: narrower
                                from ..gui.page_fit import fit_to_page
                                page_fit = fit_to_page(w)
                            if w.save_state(show_popup=False) is None:
                                raise RuntimeError('Could not checkpoint edit')
                            w._mark_dirty()
                        except Exception:
                            w.reload_state(backup, append=False, skip_add_to_stack=True)
                            w.undo_stack, w.redo_stack, w.current_index, w.last_called_state = old_history
                            w.current_file = old_path
                            w._mark_dirty() if old_dirty else w._mark_clean()
                            w.update_button_state()
                            raise
                        w.current_file = old_path
                        result = {'operation_result': response, **self.snapshot()}
                        if op == 'arrange_rows' and page_fit:
                            result['page_fit'] = page_fit
            elif op == 'preview':
                # Captures the visible canvas, including its current zoom.
                output = STATE / 'canvas.png'
                if not panel.grab().save(str(output)):
                    raise RuntimeError('Could not capture canvas')
                result = {'path': str(output), 'revision': self.revision}
            elif op == 'show_me_where':
                # teach, never click: highlight every route, clear on success
                from ..gui.show_me_where import ClickGuide
                if getattr(self, 'click_guide', None) is None:
                    self.click_guide = ClickGuide(w)
                if args.get('stop'):
                    self.click_guide.stop()
                    result = self.click_guide.status()
                else:
                    ref, level = args.get('panel_ref'), args.get('level') or 'image'
                    if level not in ('image', 'row'):
                        raise ValueError("level must be 'image' or 'row'")
                    if ref:
                        from .gui_selection import resolve_panel
                        target = resolve_panel(w, ref)
                        if level == 'row':
                            target = next((top for top in panel.shapes_to_draw
                                           if top is target or _contains(top, target)), target)
                        panel.set_current_selection(target)
                        panel.update()
                    where = args.get('where') or 'menu'
                    open_menus = bool(args.get('open_menus', False))
                    tab = args.get('editor_tab')
                    if where == 'editor' and tab:
                        from .gui_selection import editor_tab
                        tab = editor_tab(tab)   # 'scale' -> 'File Infos + Scale', the title to outline
                    elif where == 'editor':
                        # the tab named in the routes instead ([["Edit Image"], ["Rotate + Crop"]]):
                        # without it the editor opened on Annotations (2026-11-10)
                        from .gui_selection import editor_tab_in
                        tab = editor_tab_in([entry for route in (args.get('routes') or []) for entry in route]
                                            + list(args.get('controls') or []))
                    result = self.click_guide.start(args.get('routes') or [], where=where,
                                                    controls=args.get('controls'), editor_tab=tab,
                                                    note=args.get('note'), open_menus=open_menus)
                    if where == 'editor' and open_menus and result.get('status') == 'guidance_shown':
                        # "open it for me": the editor opens on its tab, the buttons stay outlined
                        from .gui_selection import open_editor
                        opened = open_editor(self, panel_ref=ref, tab=tab)
                        result = {**result, 'editor': opened['status'], 'tab': opened['tab']}
            elif op == 'show_me_where_status':
                guide = getattr(self, 'click_guide', None)
                result = guide.status() if guide is not None else {'status': 'idle', 'operation_executed': False}
            elif op == 'overlay_contrast':
                # per panel: letters, texts, scale bars, ROIs that are hard to see, for
                # inspect_figure (a 9B text-only model never asked for the figure view)
                import time
                from .partner_gui import panels as _image_panels
                from ..panel_source_preview import overlay_contrast
                start, measured, skipped = time.monotonic(), {}, []
                for gp, ix, p in _image_panels(panel.shapes_to_draw):
                    pid = '/'.join(map(str, (*gp, ix)))
                    if time.monotonic() - start > 4:
                        skipped.append(pid)
                        continue
                    try:
                        measured[pid] = overlay_contrast(p)
                    except Exception as exc:          # never let a measure break inspect
                        measured[pid] = {'problems': [f'not measured ({type(exc).__name__})'], 'read_well': 0}
                result = {'panels': measured, 'skipped': skipped, 'revision': self.revision}
            elif op == 'panel_source':
                # one panel's whole source with pixel rulers, to choose crop values
                from .gui_selection import resolve_panel
                from ..panel_source_preview import preview_panel
                ref = args.get('panel_ref')
                if not isinstance(ref, str) or not ref.strip():
                    raise ValueError('panel_ref must be a current visible letter or panel ID')
                view = (args.get('view') or 'source').strip().lower()
                if view not in ('source', 'figure'):
                    raise ValueError("view must be 'source' (plain pixels with rulers) or 'figure' (as shown, "
                                     "with letter, texts, scale bar and ROIs)")
                if view == 'figure':
                    # the panel as the reader sees it, overlays on or off (user, 2026-11-17: the
                    # model could only look at plain pixels, never at its scale bar or letter)
                    from ..panel_source_preview import preview_panel_as_shown
                    output = STATE / 'panel_as_shown.png'
                    text = preview_panel_as_shown(
                        resolve_panel(w, ref), str(output), title='panel ' + ref, region=args.get('region'),
                        **{k: bool(args.get(k, True)) for k in ('letters', 'texts', 'scale_bar', 'rois', 'insets')})
                else:
                    output = STATE / 'panel_source.png'
                    text = preview_panel(resolve_panel(w, ref), str(output), title='panel ' + ref,
                                         brighten=bool(args.get('brighten', True)), region=args.get('region'))
                # a code panel: its picture and what makes it, together (user, 2026-11-18)
                panel = resolve_panel(w, ref)
                if panel_kind(panel) == 'code':
                    from .plot_info import preview_text
                    extra = preview_text(panel)
                    if extra:
                        text = (text or '') + '\n\n' + extra
                result = {'path': str(output), 'description': text, 'revision': self.revision}
            elif op in ('undo', 'redo'):
                if op == 'undo':
                    self._check_assistant_undo()
                from .partner_gui import panels as _image_panels
                had_images = op == 'undo' and any(True for _ in _image_panels(panel.shapes_to_draw)) \
                    and not self._is_last_chat_result()
                try:
                    before = self.snapshot().get('figure_summary', {}).get('answer')
                except Exception:
                    before = None
                getattr(w, op)()
                if had_images and not panel.shapes_to_draw:
                    # the step undone was opening / building the whole figure (user chat
                    # 2026-11-12: the model's undo emptied the canvas)
                    w.redo()
                    raise ValueError('UNDO_WOULD_EMPTY: that undo would remove the whole figure (the step before is the '
                                     'figure being opened or built), so it was put back: nothing changed. There is no '
                                     'edit of yours left to undo; tell the user so.')
                result = self.snapshot()
                # which step went: a model undid its layout twice believing it removed an
                # extra image, and the figure ended as one column of loose images (2026-11-16)
                after = result.get('figure_summary', {}).get('answer')
                result['undo_redo_effect'] = {
                    'action': op, 'before': before, 'after': after,
                    'note': ('Undo takes back the LAST step first, one step per call (a layout or '
                             'arrangement is a step of its own, after the images it arranges). Compare '
                             'before/after to see which step went; redo puts it back.' if op == 'undo' else
                             'Redo put back the step undone last; another redo puts back the next one.')}
            elif op in ('add_label', 'set_label'):
                text = args['text']
                if not isinstance(text, str) or len(text) > 10000:
                    raise ValueError('Text must be a string of at most 10000 characters')
                escaped = html.escape(text).replace('\n', '<br>')
                target = None
                if op == 'set_label':
                    target = panel.shapes_to_draw[int(args['object_id'])]
                    target = label_text(target)
                    if target is None:
                        raise ValueError('Only top-level text labels are supported')
                    old_text = target.getHtmlText()
                else:
                    x, y = float(args.get('x', 20)), float(args.get('y', 20))
                    import math
                    if not all(math.isfinite(v) and abs(v) <= 100000 for v in (x, y)):
                        raise ValueError('Invalid label position')
                    label = TAText2D(escaped)
                    target = Image2D(x=x, y=y, width=max(100, label.width()),
                                     height=max(30, label.height()), isText=True, annotations=[label])
                # Capture existing unsaved user edits before the transaction.
                if w.save_state(show_popup=False) is None:
                    raise RuntimeError('Could not checkpoint current document')
                try:
                    if op == 'add_label':
                        panel.shapes_to_draw.append(target)
                    else:
                        target.setText(escaped)
                    panel.update()
                    panel.repaint()
                    if w.save_state(show_popup=False) is None:
                        raise RuntimeError('Could not checkpoint edit')
                except Exception:
                    if op == 'add_label':
                        panel.shapes_to_draw.remove(target)
                    else:
                        target.setText(old_text)
                    panel.update()
                    raise
                w._mark_dirty()
                result = self.snapshot()
            else:
                raise ValueError('Unsupported live operation')
        self._remember(request_id, signature, result)
        return result

    def bulk_letters(self, arguments, swap=False, scale_bars=False, ungroup=False, deletion=False, reverse_selection=False, row_swap=False, roi_inset=False):
        w = self.window
        edit = w.roi_to_inset if roi_inset else w.swap_rows if row_swap else w.reverse_selected_row if reverse_selection else w.delete_last_rows if deletion else w.ungroup_all_images if ungroup else w.remove_scale_bars_all if scale_bars else w.swap_panels if swap else w.edit_panel_letters
        edit(**arguments, validate_only=True)
        from .partner_gui import state
        before_letters = state(w)
        # Validate and edit a separate deserialized instance? Instead use rollback of a
        # complete snapshot on the Qt thread: no repaint/event processing mid-transaction.
        folder = STATE / ('transaction_' + uuid.uuid4().hex)
        folder.mkdir()
        before = folder / 'before.pyf'
        w._save_state_to_file(str(before))
        old_path, old_dirty = w.current_file, w._dirty
        history = (list(w.undo_stack), list(w.redo_stack), w.current_index, w.last_called_state)
        try:
            if w.save_state(show_popup=False) is None:
                raise RuntimeError('Could not checkpoint document')
            report = edit(**arguments)
            w.paint.EZFIG_panel.repaint()
            from .partner_gui import state
            verified = state(w)
            from .figure_state import changes, specification, verify_style
            if reverse_selection or row_swap:
                deltas = changes({**before_letters, 'panels': report.pop('aligned_before')}, verified)
                if deltas:
                    raise ValueError('Row rearrangement changed unexpected letter properties; rolled back')
            elif deletion:
                deltas = changes({**before_letters, 'panels': report.pop('surviving_before')}, verified)
                if deltas or len(verified['panels']) != report['image_count_after']:
                    raise ValueError('DELETE_VERIFICATION_FAILED: Final state changed; deletion rolled back')
            elif ungroup:
                # Container indices change; compare the same ordered image identities.
                aligned = {**before_letters, 'panels': [{**old, 'panel_id': new['panel_id']} for old, new in zip(before_letters['panels'], verified['panels'])]}
                deltas = changes(aligned, verified)
                if deltas:
                    raise ValueError('Ungroup changed lettering; rolled back')
            elif not swap and not scale_bars and not roi_inset and arguments.get('action', 'style') == 'style':
                deltas = verify_style(before_letters, verified, arguments, set(report['matched_panel_ids']))
            else:
                deltas = changes(before_letters, verified)
            report['verified_changes'] = deltas
            if (scale_bars or roi_inset) and deltas:
                raise ValueError('Scale-bar removal changed panel lettering; edit rolled back')
            report['verified_specification'] = specification(verified)
            report['visible_letter_count_before'] = before_letters['visible_letter_count']
            report['visible_letter_count_after'] = verified['visible_letter_count']
            report['unlettered_panel_ids'] = verified['unlettered_panel_ids']
            report['outcome'] = ('LETTERS_REMOVED' if report['action'] == 'remove' else
                                 'NO_VISIBLE_CHANGE' if not report['changed'] and not report.get('row_letters_restyled')
                                 else 'VERIFIED_CHANGE')
            if ungroup:
                report['outcome'] = ('LAYOUT_REFRESHED' if report.get('layout_changed') else 'ALREADY_UNGROUPED') if report['already_ungrouped'] else 'VERIFIED_STRUCTURE_CHANGE'
            affected = set(report['changed_panel_ids'])
            report['verified_panels'] = [p for p in verified['panels'] if p['panel_id'] in affected]
            report['verification'] = 'Actual text styles and placements after GUI lettering refresh; not a guarantee of contrast against every image.'
            if scale_bars:
                report['verification'] = 'All panel ScaleBar annotations removed; letter properties unchanged. One undo step.'
            if deletion:
                report['outcome'] = 'VERIFIED_ROW_DELETION'
                report['verification'] = 'Exact original tail rows absent; all untargeted image objects and actual lettering retained; native layout refreshed. One undo step.'
            if ungroup:
                report['verification'] = 'Zero remaining grouped images verified; native automatic layout refreshed. If ALREADY_UNGROUPED, no change was made; LAYOUT_REFRESHED means structure was already flat but geometry changed.'
                if report['already_ungrouped'] and not report.get('layout_changed'):
                    return {'operation_result': report, **self.snapshot()}
            if w.save_state(show_popup=False) is None:
                raise RuntimeError('Could not checkpoint edit')
            w._mark_dirty()
            return {'operation_result': report, **self.snapshot()}
        except Exception:
            w.reload_state(str(before), append=False, skip_add_to_stack=True)
            w.undo_stack, w.redo_stack, w.current_index, w.last_called_state = history
            w.current_file = old_path
            w._mark_dirty() if old_dirty else w._mark_clean()
            w.update_button_state()
            raise

    def save_copy(self, arguments):
        from datetime import datetime
        destination = arguments.get('path')
        # no path: a copy in the hidden saved_figures folder. The window stays on
        # its own file, unsaved: it was rebound to the copy and marked clean, so
        # the user's next Ctrl+S went to the hidden copy (review 2026-12-17).
        # A path given is Save As, as in the GUI: the window then works on it.
        save_as = bool(destination)
        if not destination:
            stem = Path(self.window.current_file or 'untitled').stem
            destination = STATE / 'saved_figures' / f'{stem}_{datetime.now():%Y%m%d_%H%M%S_%f}.pyf'
        destination = Path(destination).resolve()
        if destination.suffix.lower() != '.pyf':
            raise ValueError('Save paths must be .pyf files')
        if destination.exists() and not arguments.get('overwrite', False):
            raise ValueError('File exists; choose another path or explicitly request overwrite')
        destination.parent.mkdir(parents=True, exist_ok=True)
        w = self.window
        w._save_state_to_file(str(destination))
        self.copy_sidecars_to(str(destination.with_suffix('')), becomes_figure=save_as)
        import xml.etree.ElementTree as ET
        ET.parse(destination)
        if save_as:
            w.current_file = str(destination)
            w._mark_clean()
        self.sync()
        return {'saved_path': str(destination), 'saved': True, 'window_file': w.current_file,
                **self.snapshot()}

    def restore_recovery(self, arguments):
        path = self.recovery.resolve(arguments['snapshot'])
        import xml.etree.ElementTree as ET
        if ET.parse(path).getroot().tag != 'list':
            raise ValueError('Recovery file is not a PyFigures document')
        w = self.window
        old_path = w.current_file
        old_dirty = w._dirty
        backup = STATE / ('restore_before_' + uuid.uuid4().hex + '.pyf')
        w._save_state_to_file(str(backup))
        if w.save_state(show_popup=False) is None:
            raise RuntimeError('Could not checkpoint document')
        staged = STATE / ('original_' + self.id)
        staged.mkdir(exist_ok=True)
        old_metadata = {ext: (staged / ('current' + ext)).read_bytes()
                        for ext in w._SIDECAR_EXTS if (staged / ('current' + ext)).exists()}
        history = (list(w.undo_stack), list(w.redo_stack), w.current_index, w.last_called_state)
        try:
            w.reload_state(str(path), append=False, skip_add_to_stack=True)
            manifest_path = path.with_suffix('.recovery.json')
            manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else {}
            w.current_file = manifest.get('source_path') or old_path
            for ext in w._SIDECAR_EXTS:
                source = Path(str(path.with_suffix('')) + ext)
                target = staged / ('current' + ext)
                if source.exists():
                    import shutil
                    shutil.copy2(source, target)
                elif target.exists():
                    target.unlink()
            w._save_state_to_file(str(staged / 'current.pyf'))
            if w.save_state(show_popup=False) is None:
                raise RuntimeError('Could not checkpoint recovered figure')
            self._sidecars_match(w._sidecar_base())      # the restored ones are kept
            w._mark_dirty()
        except Exception:
            w.reload_state(str(backup), append=False, skip_add_to_stack=True)
            w.current_file = old_path
            w.undo_stack, w.redo_stack, w.current_index, w.last_called_state = history
            for ext in w._SIDECAR_EXTS:
                target = staged / ('current' + ext)
                if ext in old_metadata:
                    target.write_bytes(old_metadata[ext])
                elif target.exists():
                    target.unlink()
            w._mark_dirty() if old_dirty else w._mark_clean()
            w.update_button_state()
            raise
        return {'restored_snapshot': str(path), **self.snapshot()}

    from .plot_lifecycle import scene_transaction
    @scene_transaction
    def original_tool(self, args):
        """Invoke any original figure tool on a retained live-session workspace."""
        import shutil
        from .original_registry import registry, live_parameter, encode, batchable_original
        from .existing_tools import checked
        name = args['tool']
        parameter = live_parameter(name)
        if not parameter:
            raise ValueError('This tool requires its original explicit paths')
        from .gui_selection import resolve_panel_arguments
        batch = args.get('batch')
        if batch is not None and not batchable_original(name):
            raise ValueError(f'{name} cannot run as a batch; call it once per item')

        def resolved(arguments):
            out = resolve_panel_arguments(self.window, dict(arguments))
            out = resolve_relative_sources(self.window, out, skip=parameter)
            out[parameter] = 'live'
            return out
        # a batch: every item edits the same snapshot, then ONE reload (2026-11-13: 26
        # recolours took a save + reload each). Panel refs are resolved before any edit.
        batch_supplied = [resolved(item) for item in batch] if batch is not None else None
        supplied = batch_supplied[0] if batch_supplied else resolved(args.get('arguments', {}))
        w = self.window
        from .partner_gui import state as letter_state, panels as image_panels
        letters_before = letter_state(w)
        page_fit = ''
        folder = STATE / ('original_' + self.id)
        folder.mkdir(exist_ok=True)
        path = folder / 'current.pyf'
        w._save_state_to_file(str(path))
        self.refresh_sidecars(start=True)
        before = path.read_bytes()
        backup = folder / 'before.pyf'
        backup.write_bytes(before)
        sidecars = {p.name: p.read_bytes() for p in folder.glob('current.*') if p.is_file()}
        supplied[parameter] = str(path)
        fn = registry()[name].fn
        if name.startswith('export_') or name in ('render_preview', 'simulate_color_blindness'):
            # Native renderers use the unmodified original GUI, which cannot read
            # prototype policies. Bake actual letter styles into ordinary labels in
            # a separate OUTPUT snapshot so native auto-lettering cannot overwrite them.
            import xml.etree.ElementTree as ET
            root = ET.fromstring(before)
            for annotation in root.iter('TAText2D'):
                if annotation.findtext('is_letter') == 'True':
                    annotation.find('is_letter').text = 'False'
            settings = root.find('SerializableGUIparameters')
            # row letters (one per row, outside) are drawn from the figure
            # settings, never from panel annotations: lettering stays on
            per_row = settings is not None and (settings.findtext('letter_layout') or '').strip().strip('"') == 'row'
            if settings is not None and not per_row:
                field = settings.find('auto_lettering')
                if field is None:
                    field = ET.SubElement(settings, 'auto_lettering')
                field.text = 'False'
            output_snapshot = folder / 'output_snapshot.pyf'
            output_snapshot.write_text(ET.tostring(root, encoding='unicode'), encoding='utf-8')
            w._copy_sidecars(str(path.with_suffix('')), str(output_snapshot.with_suffix('')))
            supplied[parameter] = str(output_snapshot)
        try:
            if batch_supplied is not None:
                response = [None] * len(batch_supplied)
                order = list(range(len(batch_supplied)))
                if name in REMOVALS_BY_ADDRESS:
                    # every letter was turned into its address above, before any edit; removing
                    # the LAST address first keeps the others valid (removing image 1 of a row
                    # makes its image 3 the new image 2; an emptied row may shift later rows)
                    order.sort(key=lambda i: _address_key(batch_supplied[i]), reverse=True)
                    keys = [_address_key(batch_supplied[i]) for i in order]
                    if len(set(keys)) != len(keys):
                        raise ValueError('The same panel is named twice in this removal; nothing was removed. '
                                         'Name each panel once.')
                for i in order:
                    item = batch_supplied[i]
                    item[parameter] = str(path)
                    try:
                        response[i] = {'ok': True, 'result': checked(fn(**item))}
                    except Exception as exc:      # the file tools save atomically: earlier items stay
                        response[i] = {'ok': False, 'error': str(exc)}
            else:
                response = checked(fn(**supplied))
            # Some original layout tools deserialize/reserialize with the original
            # classes, dropping extension metadata. Retain policies only for panels
            # whose filename/script/letter text still identify an exact match.
            if path.read_bytes() != before:
                from .partner_gui import carry_policies
                path.write_bytes(carry_policies(before, path.read_bytes()))
                from .live_structure import protect_empty_groups
                path.write_bytes(protect_empty_groups(path.read_bytes()))
            # Convert images while their temporary render assets still exist.
            encoded = encode(response)
        except Exception:
            path.write_bytes(before)
            for p in folder.glob('current.*'):
                if p.is_file() and p.name not in sidecars:
                    p.unlink()
            for filename, data in sidecars.items():
                (folder / filename).write_bytes(data)
            raise
        changed = path.read_bytes() != before
        sidecar_changed = any(p.read_bytes() != sidecars.get(p.name)
            for p in folder.glob('current.*') if p.is_file() and p.suffix == '.json'
            and any(p.name.endswith(ext) for ext in ('.caption.json', '.stats.json', '.alttext.json', '.target.json')))
        if sidecar_changed:
            w._mark_dirty()
        if changed:
            if w.save_state(show_popup=False) is None:
                path.write_bytes(before)
                raise RuntimeError('Could not checkpoint current document')
            old_path, old_dirty = w.current_file, w._dirty
            old_history = (list(w.undo_stack), list(w.redo_stack), w.current_index, w.last_called_state)
            try:
                if w.reload_state(str(path), append=False, skip_add_to_stack=True) is False:
                    raise ValueError(SCRIPT_REFUSED)
                if name == 'resize_figure':
                    # Native file tools update geometry, not the live GUI control
                    # used by subsequent Split/resize actions. Use effective
                    # geometry, which may differ from width_mm after fit-height.
                    from qtpy.QtCore import QSignalBlocker
                    widths = [obj.width() for obj in w.paint.EZFIG_panel.shapes_to_draw
                              if not getattr(obj, 'isText', False) and hasattr(obj, 'width')]
                    if widths:
                        with QSignalBlocker(w.size_spinbox):
                            w.size_spinbox.setValue(int(round(max(widths))))
                        w.update_size_in_unit()      # the mm / cm label beside it kept the old width
                if name == 'set_figure_properties':
                    translated = {new: supplied[old] for old, new in [
                        ('font_family', 'font_family'), ('font_size', 'font_size'),
                        ('foreground_color', 'color_value'), ('background_color', 'background')]
                        if supplied.get(old) is not None}
                    if translated:
                        w.edit_panel_letters(**translated)
                elif name == 'set_label_background' and supplied.get('include_letters', True):
                    group = supplied.get('group_path')
                    w.edit_panel_letters(background=supplied.get('color', 'black'),
                        scope='group' if group else 'all', group_path=group)
                # a plot edit (bigger text) changes the plot's shape once more when it is
                # drawn: the two plots of a row overlapped (user, 2026-11-19)
                from .assistant_actions import settle_drawn_plots
                settle_drawn_plots(w)
                w.paint.EZFIG_panel.repaint()
                from .live_structure import verify_adoption
                verify_adoption(path.read_bytes(),w.paint.EZFIG_panel.shapes_to_draw)
                from .live_structure import adopt_letter_deltas
                adopt_letter_deltas(before,path.read_bytes(),w,name)
                if name == 'move_image':
                    from .figure_state import movement_changes
                    movement_changes(letters_before, letter_state(w))
                if name == 'set_label_background' and supplied.get('include_letters', True):
                    from .figure_state import verify_style
                    group = supplied.get('group_path') or []
                    ids = {p['panel_id'] for p in letters_before['panels'] if p['group_path'][:len(group)] == group}
                    verify_style(letters_before, letter_state(w), {'background': supplied.get('color', 'black')}, ids)
                if name == 'set_annotation_text':
                    targets = [p for gp, ix, p in image_panels(w.paint.EZFIG_panel.shapes_to_draw)
                               if list(gp) == supplied.get('group_path') and ix == supplied.get('image_index')]
                    texts = [a for p in targets for a in p.annotations or [] if isinstance(a, TAText2D)]
                    index = supplied.get('annotation_index', -1)
                    from pyfigures.mcp_tools.core import _html_to_plain
                    expected = _html_to_plain(supplied.get('html_text', ''))
                    if not 0 <= index < len(texts) or texts[index].getPlainText() != expected:
                        raise ValueError('VERIFICATION_FAILED: Requested annotation text did not survive GUI refresh; edit rolled back. Persistent panel lettering can override this native setter. Discover swap_live_panels for an atomic image or letter-text swap; do not retry individual annotation setters.')
                if name == 'add_corner_labels':
                    targets = [p for gp, ix, p in image_panels(w.paint.EZFIG_panel.shapes_to_draw)
                               if list(gp) == supplied.get('group_path') and ix == supplied.get('image_index')]
                    actual_texts = [a.getPlainText() for p in targets for a in p.annotations or []
                                    if isinstance(a, TAText2D)]
                    from pyfigures.mcp_tools.core import _html_to_plain
                    expected = [_html_to_plain(text) for corner in ('top_left', 'top_right', 'bottom_left', 'bottom_right')
                                for text in (supplied.get(corner) or [])]
                    if not targets or any(text not in actual_texts for text in expected):
                        raise ValueError('VERIFICATION_FAILED: Native add_corner_labels reported success, but requested text is absent after GUI refresh. Edit rolled back. Use swap_live_panels for swaps; do not remove/recreate panel letters.')
                if len(list(image_panels(w.paint.EZFIG_panel.shapes_to_draw))) > len(letters_before['panels']):
                    # images added: kept within one printed page (rows, then narrower), as in the GUI
                    from ..gui.page_fit import fit_to_page
                    page_fit = fit_to_page(w)
                if w.save_state(show_popup=False) is None:
                    raise RuntimeError('Could not checkpoint changed document')
                w._mark_dirty()
            except Exception:
                w.reload_state(str(backup), append=False, skip_add_to_stack=True)
                path.write_bytes(before)
                for p in folder.glob('current.*'):
                    if p.is_file() and p.name not in sidecars:p.unlink()
                for filename,data in sidecars.items():(folder/filename).write_bytes(data)
                w.undo_stack, w.redo_stack, w.current_index, w.last_called_state = old_history
                w._mark_dirty() if old_dirty else w._mark_clean()
                w.update_button_state()
                raise
            finally:
                w.current_file = old_path
        actual_state = self.snapshot()
        letters_after = letter_state(w)
        from .figure_state import changes, specification
        from .figure_state import movement_changes
        from .result_evidence import caption_evidence
        caption_result = caption_evidence(path.with_suffix('.caption.json')) if name == 'set_figure_caption' else {}
        if page_fit:
            caption_result['page_fit'] = page_fit
        return {**caption_result, 'tool_result': encoded, 'document_changed': changed, 'metadata_changed': sidecar_changed,
                'verified_changes': movement_changes(letters_before, letters_after) if name == 'move_image' else changes(letters_before, letters_after),
                'verified_specification': specification(letters_after),
                'verified_lettering': {'visible_count_before': letters_before['visible_letter_count'],
                                      'visible_count_after': letters_after['visible_letter_count'],
                                      'unlettered_panel_ids': letters_after['unlettered_panel_ids'],
                                      'warning': 'No panel letters are visible. Do not claim a letter swap succeeded.' if not letters_after['visible_letter_count'] else None},
                'persistence': actual_state['persistence'],
                'verification': 'GUI adopted the resulting document; inspect_panel_letters reports actual letter styles. A setter alone does not guarantee contrast.',
                'session_id': self.id, 'revision': actual_state['revision'],
                'workspace': str(folder)}

    def drain(self):
        # busy_window repaints the window (processEvents): a timer firing then must not
        # run the next request inside this one
        if getattr(self, '_draining', False):
            return
        self._draining = True
        try:
            self._drain()
        finally:
            self._draining = False

    def _drain(self):
        while not self.requests.empty():
            req, reply = self.requests.get_nowait()
            if not getattr(reply, 'start', lambda: True)():
                continue             # its client was told it was not run
            try:
                with busy_window(self.window, req):
                    result = self.execute(req)
                reply.put({'result': result})
            except Exception as exc:
                message = str(exc)
                code = ('SESSION_CHANGED' if message.startswith('Session unavailable') else
                        'REVISION_CONFLICT' if message.startswith('Stale revision') else 'TOOL_FAILED')
                reply.put({'error': message, 'error_code': code})


_SOURCE_KEYS = ('path', 'paths', 'file', 'files', 'filename', 'filenames', 'csv')
_OUTPUT_WORDS = ('out', 'save', 'export', 'dest')


_PLAIN_COLOURS = {'RED': (1, 0, 0), 'GREEN': (0, 1, 0), 'BLUE': (0, 0, 1), 'GRAY': (1, 1, 1),
                  'MAGENTA': (1, 0, 1), 'CYAN': (0, 1, 1), 'YELLOW': (1, 1, 0)}


def document_info(path, dirty):
    """The open figure's file, for "save / export it next to the pyf, with its name"."""
    if not path:
        return {'file': None, 'name': None, 'folder': None, 'saved': False,
                'note': 'never saved: no file name yet; ask where to save or which name to use'}
    p = Path(str(path))
    return {'file': str(p), 'name': p.stem, 'folder': str(p.parent), 'saved': not dirty,
            'note': 'an export "with the same name" = folder + name + the format extension, '
                    f'e.g. {p.with_suffix(".pptx")}'}


def lut_colour_name(lut):
    """The plain LUT name a file's own colour table matches (its brightest
    colour: an LSM 'green' channel -> GREEN), or 'custom'."""
    import numpy as np
    try:
        a = np.asarray(lut, dtype=float)
        end = a[:, -1] if a.shape[0] == 3 else a[-1, :3]
        top = end.max()
        if top <= 0:
            return 'custom'
        end = end / top
        name, dist = min(((n, float(np.abs(end - c).sum())) for n, c in _PLAIN_COLOURS.items()), key=lambda x: x[1])
        return name if dist < 0.6 else 'custom'
    except Exception:
        return 'custom'


def stack_summary(panel):
    """{'z': 21, 't': 19, 'channels': 2, 'shown': 'max projection of z 0-21'} for a
    panel whose file is a stack, None for a plain image or an unreadable file.
    "tell me which images are stacks?" was searched for thirty times: no tool said it
    (2026-11-12). File header only, read once per file version."""
    from pyfigures.stack_info import header_sizes
    sizes = header_sizes(getattr(panel, 'filename', None), getattr(panel, 'serie_to_open', None))
    if sizes == 'unknown':
        return {'unknown': 'this file format is not read here; the panel editor (double-click) shows its dimensions'}
    if not sizes:
        return None
    z, t, c = sizes.get('d', 1), sizes.get('t', 1), sizes.get('c', 1)
    if z <= 1 and t <= 1:
        return None
    out = {'z': z, 't': t, 'channels': c}
    if z > 1:
        projection = getattr(panel, 'projection', None)
        start = getattr(panel, 'projection_z_start', None)
        end = getattr(panel, 'projection_z_end', None)
        span = f'z {start or 0}-{end if end is not None else z}'
        out['shown'] = f'{projection} projection of {span}' if projection else 'one z slice (no projection)'
    return out


def numpy_dimensions(panel, source_size, stack):
    """{'axes': 'tzyxc', 'shape': [19, 21, 300, 400, 2], 'text': 'tzyxc 19 × 21 × 300 × 400 × 2'}:
    the source image as a numpy array, axes of size 1 left out (y and x always kept).
    From the file header (the stack sizes) and the source width / height; None when
    unknown. Colour images (RGB) count their samples as c."""
    try:
        w, h = int(source_size['width']), int(source_size['height'])
    except (TypeError, KeyError, ValueError):
        return None
    if isinstance(stack, dict) and 'unknown' in stack:
        return None
    z = t = 1
    c = None
    if isinstance(stack, dict):
        z, t, c = stack.get('z', 1), stack.get('t', 1), stack.get('channels', 1)
    if c is None:
        from pyfigures.stack_info import header_sizes
        sizes = header_sizes(getattr(panel, 'filename', None), getattr(panel, 'serie_to_open', None))
        if isinstance(sizes, dict):
            c = sizes.get('c', 1)
        else:
            try:                                   # jpg / png: the header gives the bands
                from PIL import Image
                with Image.open(panel.filename) as im:
                    c = len(im.getbands())
            except Exception:
                c = 1
    axes = [(a, n) for a, n in (('t', t), ('z', z), ('y', h), ('x', w), ('c', c)) if a in 'yx' or (n or 1) > 1]
    shape = [int(n) for _, n in axes]
    letters = ''.join(a for a, _ in axes)
    return {'axes': letters, 'shape': shape, 'text': letters + ' ' + ' × '.join(map(str, shape))}


def _default_channel_colours(panel):
    """What an image whose file names no colours is drawn in: red, green (, blue) for 2-3
    channels; 'grey' when its channels are all the same; None otherwise. Plain RGB images
    were reported with no colours at all: "make every red/green panel magenta" left them
    out, and changed a grey GIF (chat 2026-12-24)."""
    import numpy as np
    img = getattr(panel, 'img', None)
    meta = getattr(img, 'metadata', None) or {}
    dims = str(meta.get('dimensions') or '') if isinstance(meta, dict) else ''
    shape = getattr(img, 'shape', None) or ()
    if not dims.endswith('c') or len(dims) != len(shape) or shape[-1] not in (2, 3):
        return None
    try:
        a = np.asarray(img)
        a = a[tuple(n // 2 for n in shape[:-3])][::4, ::4]      # one plane, thinned: quick on any stack
        if all(np.array_equal(a[..., 0], a[..., i]) for i in range(1, shape[-1])):
            return 'grey'
    except Exception:
        return None
    return ['RED', 'GREEN', 'BLUE'][:shape[-1]]


def channel_colours(panel):
    """Per channel, the colour it is shown in: its LUT when set, else the
    image file's own LUT (named by lut_colour_name). None when unknown
    (image not loaded or single channel without a LUT)."""
    set_luts = list(getattr(panel, 'LUTs', None) or [])
    img = getattr(panel, 'img', None)
    meta = getattr(img, 'metadata', None) or {}
    file_luts = list(meta.get('LUTs') or []) if isinstance(meta, dict) else []
    shown = _default_channel_colours(panel)
    if shown == 'grey':
        file_luts, shown = [], None      # a grey picture stored as RGB (a GIF): not red + green + blue
    if not file_luts and shown:
        file_luts = shown
    n = max(len(set_luts), len(file_luts))
    if n < 1:
        return None
    out = []
    for i in range(n):
        mine = set_luts[i] if i < len(set_luts) else None
        if isinstance(mine, str) and mine.strip():
            out.append(mine.upper())
        elif i < len(file_luts) and file_luts[i] is not None:
            out.append(file_luts[i].upper() if isinstance(file_luts[i], str) else lut_colour_name(file_luts[i]))
        else:
            out.append(None)
    return out if any(out) else None


def visible_channels(panel):
    """None when every channel is shown (or a single-channel image); else what the
    reader sees: "only channel 1 (RED) is shown; hidden: 2 (GREEN)", counted from 1."""
    chans = getattr(panel, 'channels', None)
    if not chans or not isinstance(chans, (list, tuple)) or all(chans) or not any(chans):
        return None
    colours = list(channel_colours(panel) or [])
    colours += [None] * (len(chans) - len(colours))

    def name(i):
        return f'{i + 1}' + (f' ({colours[i]})' if colours[i] else '')
    shown = [name(i) for i, on in enumerate(chans) if on]
    hidden = [name(i) for i, on in enumerate(chans) if not on]
    return (f"only channel{'s' if len(shown) > 1 else ''} {', '.join(shown)} "
            f"{'are' if len(shown) > 1 else 'is'} shown; hidden: {', '.join(hidden)}")


def panel_name(reference):
    """How to name a panel to the user: its visible letter, else its canvas number
    "#3". The internal panel_id ("1/1") means nothing to the user: after "remove all
    letters", "which images are max proj" was answered "1/1 (formerly E)" (2026-11-12)."""
    letters = [str(x) for x in reference.get('letters') or [] if str(x).strip()]
    if letters:
        return letters[0]
    number = reference.get('number')
    return f'#{number}' if number else str(reference.get('panel_id'))


def file_colours(panel):
    """Per channel, the image file's own colour: what set_lut "NONE" restores
    ("the colors look unnatural": the default LUT was never offered, 2026-11-12).
    None when the file stores no colours (then NONE draws gray)."""
    img = getattr(panel, 'img', None)
    meta = getattr(img, 'metadata', None) or {}
    file_luts = list(meta.get('LUTs') or []) if isinstance(meta, dict) else []
    out = [None if lut is None else (lut.upper() if isinstance(lut, str) else lut_colour_name(lut))
           for lut in file_luts]
    return out if any(out) else None


def _contains(group, target):
    """True when *target* is somewhere inside *group* (a row, column or panel)."""
    for child in getattr(group, 'content', None) or []:
        if child is target or _contains(child, target):
            return True
    return False


def resolve_relative_sources(window, arguments, skip=None):
    """A bare file name from a model ("kidney.tif") was opened from whatever
    folder PyFigures was started in (Figure 3 chat runs, 2026-11-02). Look for
    it next to the open figure and next to its images instead; refuse,
    saying where it looked, when it is in none or in several of them."""
    from .partner_gui import panels
    folders = []
    if window.current_file:
        folders.append(os.path.dirname(os.path.abspath(window.current_file)))
    for _gp, _ix, p in panels(window.paint.EZFIG_panel.shapes_to_draw):
        fn = str(getattr(p, 'filename', '') or '')
        if fn and os.path.isabs(fn):
            folders.append(os.path.dirname(fn))
    folders = list(dict.fromkeys(os.path.normcase(os.path.normpath(f)) for f in folders))

    def resolve(key, value):
        if not isinstance(value, str) or not value or os.path.isabs(value) or '://' in value or value.startswith('@'):
            return value
        found = [os.path.join(f, value) for f in folders if os.path.exists(os.path.join(f, value))]
        if len(found) == 1:
            return found[0]
        if not found and os.path.exists(value):      # last resort: the folder PyFigures runs in
            return os.path.abspath(value)
        if len(found) > 1:
            raise ValueError(f'{key}={value!r} is not a full path and exists in several folders of this figure '
                             f'({", ".join(found)}). Use the full path the user means.')
        raise ValueError(f'{key}={value!r} is not a full path and is not next to the open figure or its images'
                         + (f' (looked in {", ".join(folders)})' if folders else '')
                         + '. Use the full path; ask the user which folder the file is in if it was not said.')

    out = dict(arguments)
    for key, value in arguments.items():
        k = key.lower()
        if key == skip or not k.endswith(_SOURCE_KEYS) or any(w in k for w in _OUTPUT_WORDS):
            continue
        out[key] = [resolve(key, v) for v in value] if isinstance(value, list) else resolve(key, value)
    return out


# an empty canvas needs a one-line answer, not a state dump and a preview
# (2026-11-03: a cloud model took two slow steps to say "nothing is loaded")
ADD_CONTENT = ('Ask for images to be added (tool add_image with each file\'s full path; add_group first for a new row), '
               'lay the figure out first with empty placeholder panels (add_placeholder_grid), '
               'or draft a figure from a folder of results (draft_figure). '
               'In the GUI: drag image files onto the canvas, Insert > Images from files or Insert > Empty panel grid, '
               'or File > Open a saved .pyf figure.')


def figure_summary(objects, references, missing=(), row_letters=()):
    if not objects:
        return {'empty': True,
                'answer': 'The figure is empty: no images, plots or text yet. Nothing to preview or describe.',
                'how_to_add_content': ADD_CONTENT}
    letters = [l for r in references for l in r['letters'] if l]
    text = f"{len(references)} image panel(s) in {len(objects)} top-level object(s)"
    if row_letters:
        # one letter per row, drawn outside the rows: the panels carry none
        text += ', one letter per row (outside, on the left): ' + ', '.join(row_letters)
    elif letters:
        text += ', letters ' + ', '.join(letters)
    stacks = []
    for r in references:
        s = r.get('stack')
        if s and 'unknown' not in s:
            name = panel_name(r)
            parts = [f"{s['z']} z" if s['z'] > 1 else '', f"{s['t']} t" if s['t'] > 1 else '']
            stacks.append(f"{name} ({', '.join(p for p in parts if p)})")
    text += '; stacks: ' + ', '.join(stacks) if stacks else '; no stacks (every panel is a single image)'
    if missing:
        text += f'; {len(missing)} image file(s) missing (see missing_source_files)'
    return {'empty': False, 'answer': text}


def label_text(obj):
    if isinstance(obj, Image2D) and obj.isText:
        return next((a for a in obj.annotations if isinstance(a, TAText2D)), None)
    return None


def count_images(obj):
    from batoolset.drawings.shapes.group import Group
    if getattr(obj, 'isText', False):
        return 0
    if isinstance(obj, Image2D):
        return 1
    if isinstance(obj, Group):
        return sum(count_images(child) for child in obj.content)
    return 0


class _Reply(queue.Queue):
    """The answer of one request. Either the window starts it or the waiting client gives
    up on it, never both: a request still waiting when its client timed out ran later,
    and the client, told to try again, made the edit twice (review 2026-12-17)."""

    def __init__(self):
        super().__init__(maxsize=1)
        self._lock, self._taken = threading.Lock(), None

    def _take(self, who):
        with self._lock:
            if self._taken is None:
                self._taken = who
            return self._taken == who

    def start(self):
        return self._take('window')

    def give_up(self):
        return self._take('client')


def serve(session, token):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.headers.get('Authorization') != 'Bearer ' + token:
                self.send_error(403)
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 65536:
                    raise ValueError('Invalid request size')
                self.connection.settimeout(5)
                req = json.loads(self.rfile.read(size))
                if not isinstance(req.get('request_id'), str) or len(req['request_id']) > 100:
                    raise ValueError('Invalid request ID')
                if req.get('origin') == 'external':
                    import time as _time
                    session.last_external = (_time.time(), str(req.get('operation') or ''))
                reply = _Reply()
                session.requests.put_nowait((req, reply))
                result = reply.get(timeout=300 if req.get('operation') == 'original_tool' else 20)
            except queue.Full:
                result = {'error_code': 'BUSY', 'error': 'PyFigures is busy (too many requests are '
                          'waiting): nothing was done. Try again in a moment.'}
            except queue.Empty:
                if reply.give_up():
                    result = {'error_code': 'BUSY', 'error': 'PyFigures did not get to this request in '
                              'time (it is busy, or a dialog is open in its window): it was cancelled, '
                              'nothing was done. Try again in a moment.'}
                else:
                    result = {'error_code': 'OUTCOME_UNCERTAIN', 'error': 'The operation is still '
                              'running in PyFigures. Inspect the figure before repeating it.'}
            except Exception as exc:
                result = {'error': str(exc)}
            payload = json.dumps(result).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
