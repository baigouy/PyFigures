"""A PyFigures of its own for test_feat_everyday_20261224.py: opens argv[1], duplicates a
panel, writes a caption, lets autosave copy it, then waits to be killed (argv[2] 'wait')
or stops as a crash does (argv[2] 'crash'). PYFIGURES_AUTOSAVE_DIR says where."""
import json
import os
import sys
import time

from pyfigures.offscreen import use_offscreen
use_offscreen()
from batoolset.settings.global_settings import set_UI
set_UI()
from qtpy.QtWidgets import QApplication

app = QApplication([])
from pyfigures.gui import autosave, recent_figures
from pyfigures.gui.pfgui import EZFIG_GUI

autosave.OFFSCREEN_TOO = True
autosave._offered_this_run[0] = True
recent_figures.add = lambda path: None            # the recent list is the user's own
EZFIG_GUI.show_tips = lambda self: None
w = EZFIG_GUI()
w.show()
assert w._open_as_current_figure(sys.argv[1])
for _ in range(5):
    app.processEvents()
canvas = w.paint.EZFIG_panel
canvas.set_current_selection(canvas.shapes_to_draw[0])
canvas.duplicate()
w._flush_pending_checkpoints()
with open(os.path.splitext(sys.argv[1])[0] + '.caption.json', 'w', encoding='utf-8') as f:
    json.dump({'title': 'Before the crash', 'caption': 'kept'}, f)
assert w._dirty and w._autosave.tick()
w._autosave._job.join(30)
print('READY', flush=True)
if sys.argv[2] == 'wait':
    time.sleep(300)
os._exit(3)
