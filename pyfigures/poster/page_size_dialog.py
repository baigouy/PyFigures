"""The "Custom…" page size of the poster / album designer: width and height in mm."""
from batoolset.settings.global_settings import set_UI
set_UI()

from qtpy.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel


class PageSizeDialog(QDialog):
    def __init__(self, width_mm, height_mm, parent=None, album=False):
        super().__init__(parent)
        self.setWindowTitle('Custom page size')
        layout = QFormLayout(self)
        self.width_spin = self._spin(width_mm)
        self.height_spin = self._spin(height_mm)
        layout.addRow('Width:', self.width_spin)
        layout.addRow('Height:', self.height_spin)
        hint = QLabel('What is on the page stays where it is, measured from the top left corner.'
                      + (' This is the size of one page: a spread is two of them side by side, and '
                         'every page of the album changes.' if album else ''))
        hint.setWordWrap(True)
        layout.addRow(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    @staticmethod
    def _spin(value):
        spin = QDoubleSpinBox()
        spin.setDecimals(1)
        spin.setRange(10.0, 5000.0)           # a PDF page is at most 5080 mm
        spin.setSuffix(' mm')
        spin.setValue(value)
        return spin

    def size_mm(self):
        return self.width_spin.value(), self.height_spin.value()
