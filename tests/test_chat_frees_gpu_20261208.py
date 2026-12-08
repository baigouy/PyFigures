"""Closing the chat sidebar frees the GPU (user 2026-12-08: "add free_model to pyfig too").
A fake backend only: no model is started."""
import os

import pytest

os.environ.setdefault('QT_API', 'pyqt6')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('qtpy_ai_sidecar')

from qtpy.QtCore import Qt
from qtpy.QtWidgets import QApplication, QDockWidget, QMainWindow, QWidget

from pyfigures.assistant.launch import free_when_closed


class Dock(QDockWidget):
    def __init__(self, parent):
        super().__init__('Chat', parent)
        self.setWidget(QWidget())
        self.freed = 0
        self.visibilityChanged.connect(lambda visible: free_when_closed(self))

    def free_model(self):
        self.freed += 1


@pytest.fixture
def window():
    app = QApplication.instance() or QApplication([])
    win = QMainWindow()
    win.setCentralWidget(QWidget())
    yield win
    win.close()
    win.deleteLater()
    app.processEvents()


def test_closing_the_chat_frees_the_model(window):
    dock = Dock(window)
    window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
    window.show()
    QApplication.processEvents()
    assert dock.freed == 0
    dock.close()                                   # its x button
    QApplication.processEvents()
    assert dock.freed == 1
    dock.show()
    QApplication.processEvents()
    assert dock.freed == 1


def test_a_minimized_window_or_a_tab_behind_another_keeps_the_model(window):
    dock = Dock(window)
    other = QDockWidget('Other', window)
    other.setWidget(QWidget())
    window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
    window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, other)
    window.show()
    QApplication.processEvents()
    window.tabifyDockWidget(dock, other)
    other.raise_()                                 # the chat is now a tab behind
    QApplication.processEvents()
    dock.raise_()
    QApplication.processEvents()
    window.showMinimized()
    QApplication.processEvents()
    window.showNormal()
    QApplication.processEvents()
    assert dock.freed == 0


def test_a_dock_without_free_model_is_left_alone(window):
    dock = QDockWidget('Web chat', window)
    window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
    window.show()
    dock.close()
    free_when_closed(dock)                         # no error
