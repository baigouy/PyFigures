# all seems now ok and working well maybe do advanced tests so that I can do this even better

import os
import sys

def _remove_temp_folders():
    """os._exit skips every exit handler: this run's temporary folders go first."""
    done = sys.modules.get("pyfigures.temp_folders")
    if done is not None:
        done.remove_made()


if __name__ == '__main__':
    # before the figure editor is imported: an MCP client waits for the server to answer
    if '--live-mcp' in sys.argv:
        # the chat sidebar's MCP server in the standalone apps, where
        # `python -m pyfigures.assistant.live_mcp` has no python to run
        from pyfigures.assistant.live_mcp import main as run_live_mcp
        run_live_mcp()
        sys.stdout.flush()
        _remove_temp_folders()
        os._exit(0)
    if '--mcp-server' in sys.argv:
        # the saved-file MCP server in the standalone apps (what clients registered in
        # Tools > MCP server… start); `-m pyfigures.mcp_server` would open a window there
        from pyfigures.mcp_server import main as run_mcp_server
        run_mcp_server(sys.argv[sys.argv.index('--mcp-server') + 1:])
        sys.stdout.flush()
        _remove_temp_folders()
        os._exit(0)

from batoolset.settings.global_settings import set_UI
set_UI()
from qtpy.QtWidgets import QApplication, QMessageBox, QProgressDialog
from pyfigures.gui.pfgui import EZFIG_GUI
# os.environ['QT_FONT_DPI'] = '144'
# os.environ['QT_LOGGING_RULES'] = 'qt.qpa.wayland*=false' # --> silences wayland bugs but still crashes

def run_pyfigures():
    """
    Runs the PyFigures GUI.

    This function sets the UI and initializes the QApplication.
    The EPySeg PyFigures window is created and shown.
    The application event loop is started and the program exits
    when the GUI window is closed.
    """

    try:
        import batoolset.IJ.ij_reader as ij_reader  # availability check — no JVM started yet
        _use_ij_reader = True
    except ImportError:
        ij_reader = None
        _use_ij_reader = False

    # Initialize the QApplication. Shared GL contexts first: Qt WebEngine (Tools →
    # Chat in a web page) can then be imported later, when the panel opens
    from qtpy.QtCore import QCoreApplication, Qt as _Qt
    QCoreApplication.setAttribute(_Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    from pyfigures.icons import set_app_identity
    set_app_identity('pyfigures')

    # Install a Qt-safe global exception hook: without it, any unhandled exception
    # raised inside a slot/timer/event makes PyQt6 abort the whole app with
    # 0xC0000409. With it, the error is logged and shown, and the app keeps running.
    from batoolset.GUI.exception_handler import install_global_exception_handler
    install_global_exception_handler()

    from pyfigures.gui.theme import apply_theme, load_saved_theme
    apply_theme(load_saved_theme())

    from pyfigures.temp_folders import clean_old_in_background
    clean_old_in_background()          # what crashed or killed runs left behind

    if False:
        # just a trick to override the default cursor...
        from qtpy.QtGui import QCursor, QPixmap
        # Load a custom cursor image
        cursor_image = QPixmap("/home/aigouy/Téléchargements/cursor-mini.png")
        # Create a custom cursor object with the cursor image
        custom_cursor = QCursor(cursor_image)
        # Set the custom cursor globally for the application
        QApplication.setOverrideCursor(custom_cursor)

    if True:  # TODO -> set this to true at some point
        if _use_ij_reader:
            from qtpy.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout,
                                        QLabel, QPushButton, QFrame)
            from qtpy.QtCore import Qt, QTimer
            import threading

            import queue as _queue
            import io as _io
            import re as _re
            import time as _time

            _ANSI_RE = _re.compile(r'\x1b\[[0-9;]*[mGKHF]')

            class _QueueWriter(_io.TextIOBase):
                """Tees stdout/stderr to the original stream and a queue for the dialog."""
                def __init__(self, original, q):
                    self._original = original
                    self._q = q
                def write(self, text):
                    self._original.write(text)
                    self._original.flush()
                    clean = _ANSI_RE.sub('', text).replace('\r', '').strip()
                    if clean:
                        self._q.put(clean)
                    return len(text)
                def flush(self):
                    self._original.flush()

            class FijiInitDialog(QDialog):
                """Progress dialog for Fiji initialisation with Skip and Quit options."""

                def __init__(self, log_queue, parent=None):
                    super().__init__(parent)
                    from qtpy.QtWidgets import QTextEdit
                    self._programmatic_close = False
                    self._log_queue = log_queue
                    self.setWindowTitle('Fiji initialisation')
                    self.setWindowFlags(
                        Qt.Window |
                        Qt.WindowStaysOnTopHint |
                        Qt.WindowTitleHint
                    )
                    self.setFixedSize(560, 420)
                    self.user_skipped = False
                    self.user_quit    = False

                    layout = QVBoxLayout()
                    layout.setSpacing(12)
                    layout.setContentsMargins(20, 20, 20, 20)

                    title = QLabel('Fiji (ImageJ) — First Time Setup')
                    title.setStyleSheet('font-size: 14pt; font-weight: bold;')
                    layout.addWidget(title)

                    line = QFrame()
                    line.setFrameShape(QFrame.HLine)
                    line.setFrameShadow(QFrame.Sunken)
                    layout.addWidget(line)

                    msg = QLabel(
                        'Fiji is being downloaded and initialised for the first time.<br>'
                        'This requires a one-time download of about <b>650 MB</b> (Java and Fiji).<br><br>'
                        '<b style="color:red;">⚠ This can take 5 to 20 minutes</b> depending on your '
                        'internet speed — hundreds of dependencies must be resolved.<br>'
                        'Subsequent launches will be <b>instant</b> — this only happens once.'
                    )
                    msg.setWordWrap(True)
                    msg.setStyleSheet('font-size: 10pt;')
                    layout.addWidget(msg)

                    auto_close = QLabel(
                        '<html>&#9432;&nbsp; This window will close automatically once initialisation is complete.'
                    )
                    auto_close.setWordWrap(True)
                    auto_close.setStyleSheet('font-size: 10pt; color: red; font-style: italic;')
                    layout.addWidget(auto_close)

                    self._spinner_label = QLabel('Please wait...')
                    self._spinner_label.setAlignment(Qt.AlignCenter)
                    self._spinner_label.setStyleSheet('font-size: 10pt; color: grey;')
                    layout.addWidget(self._spinner_label)

                    self._log_view = QTextEdit()
                    self._log_view.setReadOnly(True)
                    self._log_view.setFixedHeight(100)
                    self._log_view.setStyleSheet('font-size: 8pt; font-family: monospace; background: #1e1e1e; color: #d4d4d4;')
                    layout.addWidget(self._log_view)

                    layout.addSpacing(4)

                    line2 = QFrame()
                    line2.setFrameShape(QFrame.HLine)
                    line2.setFrameShadow(QFrame.Sunken)
                    layout.addWidget(line2)

                    options_label = QLabel('Or choose an option below:')
                    options_label.setStyleSheet('font-size: 9pt; color: grey;')
                    layout.addWidget(options_label)

                    btn_layout = QHBoxLayout()
                    btn_skip = QPushButton('Skip (use legacy reader)')
                    btn_quit = QPushButton('Quit')
                    btn_skip.setMinimumWidth(160)
                    btn_quit.setMinimumWidth(80)
                    btn_quit.setStyleSheet('color: red;')
                    btn_layout.addWidget(btn_skip)
                    btn_layout.addStretch()
                    btn_layout.addWidget(btn_quit)
                    layout.addLayout(btn_layout)

                    self.setLayout(layout)

                    btn_skip.clicked.connect(self._on_skip)
                    btn_quit.clicked.connect(self._on_quit)

                    self._spinner_states = ['Please wait .  ', 'Please wait .. ', 'Please wait ...']
                    self._spinner_idx = 0
                    self._status = ''
                    self._timer = QTimer()
                    self._timer.timeout.connect(self._tick)
                    self._timer.start(400)

                def _tick(self):
                    self._spinner_idx += 1
                    # drain the log queue: progress tuples from ij_reader (a running file
                    # count goes on the status line, milestones in the log), printed text
                    try:
                        while True:
                            line = self._log_queue.get_nowait()
                            if isinstance(line, tuple):
                                text, transient = line
                                if transient:
                                    self._status = text
                                    continue
                                line = text
                            self._log_view.append(line)
                            self._log_view.verticalScrollBar().setValue(
                                self._log_view.verticalScrollBar().maximum())
                    except _queue.Empty:
                        pass
                    dots = self._spinner_states[self._spinner_idx % len(self._spinner_states)]
                    self._spinner_label.setText(f'{dots}   {self._status}' if self._status else dots)

                def _on_skip(self):
                    self.user_skipped = True
                    self._timer.stop()
                    self.accept()

                def _on_quit(self):
                    self.user_quit = True
                    self._timer.stop()
                    self.reject()

                def closeEvent(self, event):
                    if not self._programmatic_close:
                        self.user_skipped = True
                    self._timer.stop()
                    event.accept()

            if not ij_reader._is_fiji_cached():
                # Fiji not cached — show dialog and wait for download
                log_queue = _queue.Queue()
                dialog = FijiInitDialog(log_queue=log_queue, parent=app.activeWindow())
                dialog.show()
                app.processEvents()

                done  = threading.Event()
                error = [None]

                def _run():
                    import sys as _sys
                    import logging as _logging
                    _orig_out = _sys.stdout
                    _orig_err = _sys.stderr
                    try:
                        _sys.stdout = _QueueWriter(_orig_out, log_queue)
                        _sys.stderr = _QueueWriter(_orig_err, log_queue)

                        # ij_reader turns the jgo/scyjava/cjdk debug flood (thousands of
                        # lines) into a few milestones and a running file count for the
                        # dialog (user 2026-11-27); an older batoolset has no sink: the
                        # dialog then shows what ij_reader prints
                        _set_sink = getattr(ij_reader, 'set_fiji_progress_sink', None)
                        if _set_sink:
                            _set_sink(lambda text, transient: log_queue.put((text, transient)))
                        try:
                            ij_reader.init_ij()
                        except Exception as e:
                            error[0] = str(e)
                        finally:
                            if _set_sink:
                                _set_sink(None)
                    finally:
                        _sys.stdout = _orig_out
                        _sys.stderr = _orig_err
                        done.set()

                threading.Thread(target=_run, daemon=True).start()

                while not done.is_set() and dialog.isVisible():
                    app.processEvents()
                    _time.sleep(0.05)

                dialog._programmatic_close = True
                dialog.close()
                app.processEvents()

                if dialog.user_quit:
                    sys.exit(0)

                if error[0]:
                    QMessageBox.warning(
                        None, 'Fiji download not finished',
                        'Fiji (used to open microscopy formats such as .czi, .nd2, .lif) '
                        'could not be downloaded this time.\n\n'
                        'PyFigures works normally for common image formats (TIFF, PNG, '
                        'JPG...). Check your internet connection and restart PyFigures: '
                        'the download resumes where it stopped.\n\n'
                        f'Details: {error[0][:500]}')
                elif not dialog.user_skipped:
                    print('Fiji loaded successfully.')

            else:
                # Fiji already cached — init silently in background
                def _init_fiji_cached():
                    try:
                        ij_reader.init_ij()
                        print('Fiji loaded successfully.')
                    except Exception:
                        pass
                threading.Thread(target=_init_fiji_cached, daemon=True).start()

    # Only NOW create the main window — Fiji is fully ready (or skipped)
    from pyfigures.gui.user_prefs import load_chat_at_start
    from pyfigures.assistant import sidecar_available
    if load_chat_at_start() and '--chat' not in sys.argv and sidecar_available():
        sys.argv.append('--chat')       # View → Open the chat at start-up
    from pyfigures.gui.user_prefs import load_share_at_start
    if load_share_at_start() and '--share' not in sys.argv:
        sys.argv.append('--share')      # View → Share the open figure with AI apps at start-up
    from pyfigures.assistant import ai_features_enabled
    # the no-AI install has no chat and shares nothing, whatever the command line says
    share = ai_features_enabled() and ('--share' in sys.argv or '--chat' in sys.argv or '--web-chat' in sys.argv)
    if share:
        # a window that can share its figure with `python -m pyfigures.assistant.live_mcp`
        from pyfigures.assistant.partner_gui import PartnerGUI
        w = PartnerGUI()
    else:
        w = EZFIG_GUI()
    w.show()
    w.open_guide_mailbox()      # MCP show_me_how / `python -m pyfigures.guides show …`
    if share:
        from pyfigures.assistant.launch import apply_launch_flags
        try:
            apply_launch_flags(w, sys.argv[1:])
        except Exception as e:
            QMessageBox.warning(w, 'Share the figure', str(e))
    from pyfigures.assistant import is_mcp_app
    if getattr(sys, 'frozen', False) and is_mcp_app():
        offer_mcp_registration(w)

    # Run the event loop; it returns once the last window is closed.
    exit_code = app.exec_() if hasattr(app, 'exec_') else app.exec()
    # Force-terminate: the ImageJ/JVM background threads are non-daemon and would
    # otherwise keep the interpreter alive after the window closes. closeEvent has
    # already run its cleanup by this point.
    _remove_temp_folders()
    os._exit(exit_code)


def offer_mcp_registration(window):
    """The MCP Edition app, first launch: when no AI app lists PyFigures yet, open
    Tools > MCP server… to register it (Mistral Vibe, Claude, Hermes...)."""
    from pyfigures.gui.user_prefs import take_mcp_app_welcome
    if not take_mcp_app_welcome():
        return False
    from pyfigures import mcp_control
    try:
        if any(r["registered"] for r in mcp_control.registrations()):
            return False
    except Exception:
        pass
    from qtpy.QtCore import QTimer
    QTimer.singleShot(500, window.open_mcp_server_dialog)
    return True


def requested_tool(argv, executable):
    """'album' or 'poster' when that designer should open instead of the
    figure editor: `--album`/`--poster` on the command line, or, in the
    standalone app, the 'PyFigures Album' / 'PyFigures Poster' executables
    (copies of PyFigures built by pyfigures.spec, told apart only by their
    name). None otherwise."""
    if '--album' in argv:
        return 'album'
    if '--poster' in argv:
        return 'poster'
    name = os.path.basename(executable).lower()
    for tool in ('album', 'poster'):
        if tool in name:
            return tool
    return None


if __name__ == '__main__':
    if '--chat-video' in sys.argv:
        # Tools > Make a demo video from a chat… in the standalone apps (no python
        # to run `python -m pyfigures.assistant.chat_video`)
        from pyfigures.assistant.chat_video import main as chat_video
        rest = sys.argv[sys.argv.index('--chat-video') + 1:]
        code = chat_video(rest)
        sys.stdout.flush()
        _remove_temp_folders()
        os._exit(code)
    if '--self-test' in sys.argv:
        # build check: PyFigures --self-test report.json (see pyfigures/self_test.py)
        from pyfigures.self_test import run as run_self_test
        args = sys.argv[sys.argv.index('--self-test') + 1:]
        code = run_self_test(args[0] if args else 'pyfigures_self_test.json')
        sys.stdout.flush()
        _remove_temp_folders()
        os._exit(code)
    from pyfigures.assistant.web_chat import is_web_chat_app
    if (getattr(sys, 'frozen', False) and is_web_chat_app(sys.executable)
            and '--web-chat' not in sys.argv and not requested_tool(sys.argv[1:], '')):
        sys.argv.append('--web-chat')     # the "PyFigures Web Chat" app opens with the web chat
    tool = requested_tool(sys.argv[1:], sys.executable if getattr(sys, 'frozen', False) else '')
    if tool is not None:
        from pyfigures.poster.__main__ import run_poster_designer
        run_poster_designer(album=tool == 'album')
    else:
        # Run the PyFigures GUI
        run_pyfigures()