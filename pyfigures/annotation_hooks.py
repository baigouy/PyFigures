"""Two things the drawing library does not do for the texts on a panel (installed once,
next to connectors.install):

- a turned text stays turned: TAText2D draws and saves its angle but its constructor drops
  it, so slanted lane names came back level on opening, undo and export;
- a time stamp says the time of the frame that is drawn, also after another frame is
  chosen and in every image of an exported movie.
"""
from __future__ import annotations

import traceback

_installed = False


def install() -> None:
    global _installed
    if _installed:
        return
    _installed = True
    from batoolset.drawings.shapes.image2d import Image2D
    from batoolset.drawings.shapes.txt2d import TAText2D
    from .time_stamps import refresh

    init = TAText2D.__init__

    def __init__(self, *args, theta=0, **kwargs):
        init(self, *args, **kwargs)
        try:
            self.theta = float(theta or 0)
        except (TypeError, ValueError):
            pass
    __init__.__wrapped__ = init
    TAText2D.__init__ = __init__

    draw_annotations = Image2D.draw_annotations

    def drawing(self, *args, **kwargs):
        try:
            refresh(self)
        except Exception:                  # never stop a panel from being drawn
            traceback.print_exc()
        return draw_annotations(self, *args, **kwargs)
    Image2D.draw_annotations = drawing
