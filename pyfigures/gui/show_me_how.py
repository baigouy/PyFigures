"""GUI side of “Show me how” (registry and client: pyfigures/guides.py).

GuideRunner turns an authored guide into TutorialSteps on the window's own
TutorialController: the real menu actions are looked up live and outlined one
level at a time, the canvas is spotlit for selection / right-click steps, and
the bubble's close button ends the guide. Nothing here edits the figure: each
step only watches for what the user did (a menu opened, a dialog opened, a
split row appeared, the LUTs of the selected image changed…).

GuideMailbox is the window's end of the local request folder that the MCP
tools and the command line write to (see pyfigures.guides).
"""
from __future__ import annotations

import json
import os
import time
import uuid

from qtpy.QtCore import QEvent, QObject, Qt, QTimer
from qtpy.QtWidgets import QApplication, QFrame

from pyfigures import guides as _guides
from pyfigures.gui.tutorial import TutorialStep, _image_stack, _is_channel_panel
from pyfigures.gui.theme import themed  # interface colours from batoolset.theme


def _clean(text: str) -> str:
    return " ".join(str(text).replace("&", "").replace("...", "…").split()).casefold()


def find_action(menu, title):
    """The QAction called *title* in *menu* (a QMenu or the QMenuBar), or
    LookupError: a guide never invents a route the GUI does not have."""
    want = _clean(title)
    for action in menu.actions():
        if _clean(action.text()) == want:
            return action
    raise LookupError(f"menu entry not found: {title!r}")


def resolve_menu_path(win, path):
    """[(container, action), ...] for a menu path such as
    ['Annotations', 'Stack views', 'Channel split (each channel + merge)…']."""
    out = []
    container = win.menuBar
    for i, title in enumerate(path):
        action = find_action(container, title)
        out.append((container, action))
        if i < len(path) - 1:
            container = action.menu()
            if container is None:
                raise LookupError(f"{title!r} is not a submenu")
    return out


def _selected(win):
    sel = win.paint.EZFIG_panel.selected_shape
    if isinstance(sel, list):
        sel = sel[0] if len(sel) == 1 else None
    return sel


def _selected_image(win, channel=False):
    from batoolset.drawings.shapes.image2d import Image2D
    sel = _selected(win)
    if not isinstance(sel, Image2D):
        return None
    if channel:
        try:
            if not (isinstance(sel.filename, str) and os.path.isfile(sel.filename)
                    and _is_channel_panel(sel)):
                return None
        except Exception:
            return None
    return sel


def _norm_file(name) -> str:
    """A panel's file name, comparable across / and \\ (and case on Windows)."""
    name = str(name)
    if name in ("None", "") or name.startswith("@"):
        return name
    return os.path.normcase(os.path.normpath(name))


def _modal_open():
    return QApplication.activeModalWidget() is not None


class _ModalWatch(QObject):
    """App event filter: reports every modal window as it is shown."""

    def __init__(self, on_shown):
        super().__init__()
        self._on_shown = on_shown

    def eventFilter(self, obj, event):
        try:
            if event.type() == QEvent.Show and obj.isWidgetType() and obj.isWindow() \
                    and obj.windowModality() != Qt.NonModal:
                self._on_shown(obj)
        except Exception:      # a filter must never raise into Qt (PyQt6 aborts)
            pass
        return False


class GuideRunner:
    """Runs one guide at a time on the window's TutorialController."""

    def __init__(self, win):
        self.win = win
        self.controller = win._tutorial
        self.guide_id = None
        self.steps = None
        self.completed = False
        self.cancelled = False
        self._anchors = []
        self._target_image = None
        self._baseline = None
        self._saw_dialog = False
        self._image_state0 = None
        self._used_modal = None
        self._shown_modals = []
        self._modal_watch = None

    # ---- results the guides watch for -----------------------------------
    def _snapshot(self):
        imgs = list(_image_stack(self.win))
        insets = 0
        bars = set()
        from batoolset.drawings.shapes.scalebar import ScaleBar
        from batoolset.drawings.shapes.image2d import Image2D
        for img in imgs:
            for ann in (img.annotations or []):
                if isinstance(ann, ScaleBar):
                    bars.add(id(ann))     # new or replaced bars are new objects
                elif isinstance(ann, Image2D) and getattr(
                        ann, "fraction_of_parent_image_width_if_image_is_inset", None):
                    insets += 1
        splits = sum(1 for i in imgs if "channel split of" in str(getattr(i, "user_comments", "")))
        # the panels in reading order, and the rows: order_changed compares them
        order = tuple(id(i) for i in imgs)
        rows = tuple(id(s) for s in self.win.paint.EZFIG_panel.shapes_to_draw)

        def nesting(shape):
            content = getattr(shape, "content", None)
            if content is None or isinstance(shape, Image2D):
                return id(shape)
            return (id(shape), tuple(nesting(c) for c in content))
        structure = tuple(nesting(s) for s in self.win.paint.EZFIG_panel.shapes_to_draw)
        # real pictures only: a grey template slot is half-way, not a replacement
        # (normalised: the same file with / or \ is not a new picture)
        files = tuple(_norm_file(getattr(i, "filename", None)) for i in imgs
                      if not (hasattr(i, "is_template") and i.is_template()))
        try:            # the figure's width: "figure_resized"
            rects = [s.getRect(all=True) for s in self.win.paint.EZFIG_panel.shapes_to_draw]
            width = round(max(r.right() for r in rects) - min(r.left() for r in rects), 1) if rects else 0
        except Exception:
            width = 0
        return {"images": len(imgs), "insets": insets, "bars": bars, "splits": splits,
                "order": order, "rows": rows, "structure": structure, "files": files,
                "exports": getattr(self.win, "_exports_done", 0), "width": width}

    def _image_state(self, img):
        if img is None:
            return None
        return (repr(getattr(img, "LUTs", None)),
                tuple(getattr(img, a, 0) or 0 for a in
                      ("crop_left", "crop_right", "crop_top", "crop_bottom", "theta")))

    def _done(self, kind):
        b = self._baseline or {}
        now = self._snapshot()
        if kind == "split_created":
            return now["splits"] >= b.get("splits", 0) + 2
        if kind == "scalebar_added":
            return bool(now["bars"]) and now["bars"] != b.get("bars", set())
        if kind == "file_exported":
            return now["exports"] > b.get("exports", 0)
        if kind == "figure_resized":
            return abs(now["width"] - b.get("width", now["width"])) > 0.5
        if kind == "inset_added":
            return now["insets"] > b.get("insets", 0)
        if kind == "panel_added":
            return now["images"] > b.get("images", 0)
        if kind == "order_changed":
            # the same panels in another order (or the rows reordered)
            same = sorted(now["order"]) == sorted(b.get("order", ()))
            return same and (now["order"] != b.get("order") or now["rows"] != b.get("rows"))
        if kind == "layout_changed":
            # the same panels, grouped differently (e.g. two stacked inside a row)
            return (now["images"] == b.get("images")
                    and now["structure"] != b.get("structure", now["structure"]))
        if kind == "image_replaced":
            # same panels, one now showing a file the figure did not have
            old = set(b.get("files", ()))
            return (now["images"] == b.get("images")
                    and any(f not in old and f not in ("None", "") for f in now["files"]))
        if kind in ("lut_changed", "crop_changed"):
            img = self._target_image
            if img is None or self._image_state0 is None:
                return False
            img = self._current_version(img)
            k = 0 if kind == "lut_changed" else 1
            return self._image_state(img)[k] != self._image_state0[k]
        if kind == "dialog_closed":
            if _modal_open():
                self._saw_dialog = True
                return False
            return self._saw_dialog
        return False

    def _new_modal(self):
        """A dialog opened for THIS step: not the one that completed the step
        before (two "open it" steps in a row — the panel editor, then Edit
        ScaleBar inside it — were both ticked off by the editor alone)."""
        modal = QApplication.activeModalWidget()
        if modal is None or modal is self._used_modal:
            modal = self._take_shown_modal()
            if modal is None:
                return False
        self._used_modal = modal
        return True

    def _take_shown_modal(self):
        """A dialog the filter saw open since the last step, even if it is already closed:
        the 400 ms poll alone missed a dialog answered quickly (a busy CI runner, a fast
        user), and the guide waited for ever (CI 2026-11-21)."""
        while self._shown_modals:
            modal = self._shown_modals.pop(0)
            if modal is not self._used_modal:
                return modal
        return None

    def _shown_since_used(self):
        """The menu entry opened its dialog, seen by the filter though it may be closed already."""
        modal = QApplication.activeModalWidget() or self._take_shown_modal()
        if modal is None:
            return False
        self._used_modal = modal
        self._shown_modals = [m for m in self._shown_modals if m is not modal]
        return True

    def _on_modal_shown(self, modal):
        self._saw_dialog = True
        self._shown_modals.append(modal)

    def _current_version(self, img):
        """The panel now standing for *img*: the image editor (Ok) replaces
        the edited panel by its edited clone, so the guide watching the
        old object never saw the crop it asked for."""
        imgs = list(_image_stack(self.win))
        if any(i is img for i in imgs):
            return img
        sel = _selected(self.win)
        if sel is not None and getattr(sel, "filename", None) == getattr(img, "filename", None):
            return sel
        same = [i for i in imgs if getattr(i, "filename", None) == getattr(img, "filename", None)]
        return same[0] if len(same) == 1 else img

    # ---- highlight helpers -----------------------------------------------
    def _anchor(self, container, action, fallback):
        frame = QFrame(container)
        frame.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        frame.setStyleSheet(themed("background: transparent; border: 2px solid $accent; border-radius: 3px;"))
        frame.hide()
        self._anchors.append(frame)

        def target(win):
            rect = container.actionGeometry(action)
            if not container.isVisible() or rect.isEmpty():
                return fallback(win)
            frame.setGeometry(rect.adjusted(0, 0, -1, -1))
            frame.show()
            frame.raise_()
            return frame
        return target

    def _menu_steps(self, path, final_check):
        chain = resolve_menu_path(self.win, path)
        steps = []
        prev_target = lambda w: w.menuBar
        for i, (container, action) in enumerate(chain):
            last = i == len(chain) - 1
            target = self._anchor(container, action, prev_target)
            label = action.text().replace("&", "")
            if last:
                check = final_check
                msg = f"Click <b>{label}</b>."
            else:
                sub = action.menu()
                check = (lambda w, m=sub: m.isVisible())
                msg = (f"Click <b>{label}</b> in the menu bar." if i == 0
                       else f"Open <b>{label}</b>.")
            steps.append(TutorialStep(label, msg, get_target=target,
                                      completion_check=check, auto_advance=True))
            prev_target = target
        return steps

    # ---- public API ------------------------------------------------------
    def start(self, guide_id):
        g = _guides.GUIDES[guide_id]
        self.stop()
        self.controller.stop()      # a guide replaces any tutorial that was running
        done_kind = g["done"]
        self.guide_id = guide_id
        self.completed = False
        self.cancelled = False
        self._saw_dialog = False
        self._used_modal = None
        self._shown_modals = []
        self._modal_watch = _ModalWatch(self._on_modal_shown)
        QApplication.instance().installEventFilter(self._modal_watch)
        self._target_image = None
        self._image_state0 = None
        self._baseline = self._snapshot()
        canvas = lambda w: w.paint.EZFIG_panel

        def done_check(w):
            if self.completed:
                return True
            ok = self._done(done_kind)
            if ok:
                self.completed = True
                # the user may have taken a shortcut (another menu, a key):
                # whatever step is showing, the guide ends shortly after
                QTimer.singleShot(1500, self._finish_if_active)
            return ok

        steps = []
        for spec in g["steps"]:
            if "select" in spec:
                channel = spec["select"] == "channel_image"

                def select_check(w, channel=channel):
                    img = _selected_image(w, channel)
                    if img is None:
                        return False
                    if self._target_image is not img:
                        self._target_image = img
                        self._image_state0 = self._image_state(img)
                    return True
                steps.append(TutorialStep("Select the image", spec["text"], get_target=canvas,
                                          completion_check=select_check, auto_advance=True))
            elif "menu" in spec:
                steps.extend(self._menu_steps(
                    spec["menu"], lambda w: self._shown_since_used() or done_check(w)))
            elif "context" in spec:
                steps.append(TutorialStep("Open it from the image", spec["context"],
                                          get_target=canvas,
                                          completion_check=lambda w: self._new_modal() or done_check(w),
                                          auto_advance=True))
            elif "dialog" in spec:
                steps.append(TutorialStep(
                    "Finish in the dialog", spec["dialog"],
                    get_target=lambda w: QApplication.activeModalWidget() or w.paint.EZFIG_panel,
                    completion_check=done_check, auto_advance=True))
        for i, s in enumerate(steps):
            s.title = f"{g['title']}: {s.title}"
            own = s.completion_check
            if i == len(steps) - 1 and "select" not in g["steps"][-1]:
                # the last step waits for the result: a dialog that is merely
                # open (the panel editor of the step before) ended the guide
                # before it saw the change (scale_bar_units, 2026-11-06)
                s.completion_check = done_check
            elif own is not done_check:    # the result also completes every step
                s.completion_check = (lambda w, own=own: done_check(w) or bool(own and own(w)))
        self.steps = steps
        bubble = self.controller._bubble
        try:
            bubble.skip_requested.disconnect(self._on_close_clicked)
        except (TypeError, RuntimeError):
            pass
        bubble.skip_requested.connect(self._on_close_clicked)
        self.controller.start(steps)
        return self.status()

    def _finish_if_active(self):
        if self.active() and self.completed:
            self.controller.stop()
            self._cleanup()

    def _on_close_clicked(self):
        if self.active():
            self.cancelled = True
        self._cleanup()

    def active(self):
        return self.steps is not None and self.controller._steps is self.steps

    def stop(self):
        if self.active():
            self.cancelled = not self.completed
            self.controller.stop()
        self._cleanup()

    def _cleanup(self):
        if self._modal_watch is not None:
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self._modal_watch)
            self._modal_watch = None
        self._shown_modals = []
        for a in self._anchors:
            a.hide()
            a.deleteLater()
        self._anchors = []
        bubble = self.controller._bubble
        try:
            bubble.skip_requested.disconnect(self._on_close_clicked)
        except (TypeError, RuntimeError):
            pass

    def status(self):
        visible = self.active() and self.controller._bubble.isVisible()
        if self.guide_id is None:
            state = "no_guide"
        elif self.completed:
            state = "completed"
        elif visible:
            state = "guidance_shown"
        elif self.cancelled:
            state = "cancelled"
        else:
            state = "guidance_closed"
        if not visible and self.steps is not None and not self.active():
            self._cleanup()
        return {"status": state, "guide": self.guide_id,
                "title": _guides.GUIDES[self.guide_id]["title"] if self.guide_id else None,
                "step": self.controller._index + 1 if visible else None,
                "steps": len(self.steps or []),
                "step_title": (self.controller._steps[self.controller._index].title
                               if visible else None),
                "user_result_detected": bool(self.completed),
                "operation_executed": False}


class GuideMailbox(QObject):
    """The window's end of ~/.pyfigures/gui_sessions/<pid>_<token>/. Polled on
    the Qt thread; a request can only name a registry guide."""

    MAX_REQUEST_BYTES = 16384

    def __init__(self, win, root=None):
        super().__init__(win)
        self.win = win
        self.runner = GuideRunner(win)
        self.token = uuid.uuid4().hex
        root = root or _guides.sessions_root()
        self.folder = os.path.join(root, f"{os.getpid()}_{self.token[:8]}")
        os.makedirs(self.folder, exist_ok=True)
        self._figure = None
        self._write_session()
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.poll)
        self.timer.start()

    def _write_session(self):
        from pyfigures.atomic_io import write_atomic
        self._figure = getattr(self.win, "current_file", None) or ""
        write_atomic(os.path.join(self.folder, "session.json"), json.dumps(
            {"version": 1, "pid": os.getpid(), "token": self.token, "created": time.time(),
             "figure": self._figure}))

    def poll(self):
        if (getattr(self.win, "current_file", None) or "") != self._figure:
            try:
                self._write_session()
            except OSError:
                pass
        try:
            names = sorted(n for n in os.listdir(self.folder) if n.endswith(".request.json"))
        except OSError:
            return
        for name in names:
            path = os.path.join(self.folder, name)
            try:
                if os.path.getsize(path) > self.MAX_REQUEST_BYTES:
                    raise ValueError("request too large")
                with open(path, encoding="utf-8") as f:
                    req = json.load(f)
                if req.get("token") != self.token:
                    raise ValueError("wrong GUI session")
                if abs(time.time() - float(req.get("created", 0))) > 30:
                    raise ValueError("expired request")
                response = self.handle(req.get("action"), req.get("topic"))
            except Exception as e:      # noqa: BLE001 - every failure is answered
                response = {"status": "error", "error": str(e), "operation_executed": False}
            try:
                from pyfigures.atomic_io import write_atomic
                write_atomic(path.replace(".request.json", ".response.json"),
                             json.dumps(response, ensure_ascii=False))
            except OSError:
                pass
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass

    def handle(self, action, topic=None):
        if action == "show":
            if topic not in _guides.GUIDES:
                return {"status": "unknown_operation", "available": list(_guides.GUIDES),
                        "operation_executed": False}
            try:
                return self.runner.start(topic)
            except LookupError as e:
                return {"status": "target_unavailable", "error": str(e), "guide": topic,
                        "operation_executed": False}
        if action == "status":
            return self.runner.status()
        if action == "close":
            self.runner.stop()
            return self.runner.status()
        raise ValueError(f"unsupported action {action!r}")

    def close(self):
        self.timer.stop()
        self.runner.stop()
        import shutil
        shutil.rmtree(self.folder, ignore_errors=True)
