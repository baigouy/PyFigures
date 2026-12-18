"""Join this row / Join this row panel by panel, between two rows of the same
column (review 2026-12-17): the moved panel was appended to the target row,
then removed from every top-level shape, and Group.remove looks inside nested
groups, so it was removed again from the target row: the panel was lost.

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from test_dnd_main_editor import (  # noqa: E402,F401  (fixtures + helpers)
    ui, files, canvas_fig, drag, _centre, _inventory, _all_images, _by_name, _offered,
)


@pytest.fixture
def column_fig(canvas_fig):
    """Rows [A B] and [C D] stacked in one column (the only top-level shape)."""
    from batoolset.drawings.shapes.group import Group
    g, _e = canvas_fig
    panel = g.paint.EZFIG_panel
    rows = [s for s in panel.shapes_to_draw if isinstance(s, Group)]
    assert len(rows) == 2
    panel.shapes_to_draw[:] = [Group(*rows, orientation="Y")]
    panel.update_size()
    panel.update()
    return g, rows


def _holder(panel, shape):
    return panel._group_of(shape)


@pytest.mark.parametrize("method", ["add", "extend"])
@pytest.mark.parametrize("source_first", [True, False])
def test_join_between_rows_of_one_column_keeps_the_panel(column_fig, method, source_first):
    g, (r1, r2) = column_fig
    panel = g.paint.EZFIG_panel
    source, target = (r1, r2) if source_first else (r2, r1)
    moved = source.content[-1]
    before = _inventory(g)
    getattr(panel, method)(moved, target)
    assert _inventory(g) == before, "a panel was lost or duplicated"
    assert any(s is moved for s in target.content)
    assert not any(s is moved for s in source.content)
    assert _holder(panel, moved) is target


@pytest.mark.parametrize("method", ["add", "extend"])
def test_join_a_row_into_another_row_of_the_column(column_fig, method):
    """A whole row dropped onto the other row: every image is kept, once."""
    g, (r1, r2) = column_fig
    panel = g.paint.EZFIG_panel
    before = _inventory(g)
    getattr(panel, method)(r1, r2)
    assert _inventory(g) == before


@pytest.mark.parametrize("method", ["add", "extend"])
def test_join_a_loose_panel_into_a_row_still_works(canvas_fig, qapp, method):
    """The usual case (a top-level panel joins a row) is unchanged."""
    from batoolset.drawings.shapes.group import Group
    from test_dnd_main_editor import _wait
    g, e = canvas_fig
    panel = g.paint.EZFIG_panel
    g.all_images_directly([e])
    _wait(qapp, g, lambda: len(_all_images(g)) == 5)
    loose = next(s for s in panel.shapes_to_draw if not isinstance(s, Group))
    row = next(s for s in panel.shapes_to_draw if isinstance(s, Group))
    before = _inventory(g)
    getattr(panel, method)(loose, row)
    assert _inventory(g) == before
    assert row.content[-1] is loose
    assert not any(s is loose for s in panel.shapes_to_draw)


def test_join_through_the_drop_menu_keeps_every_panel(column_fig, ui):
    """The real drag: B (row 1) onto D (row 2), every Join entry offered."""
    g, (r1, r2) = column_fig
    panel = g.paint.EZFIG_panel
    b, d = r1.content[-1], r2.content[-1]
    before = _inventory(g)
    drag(g, b, _centre(panel, d))                     # menu dismissed: nothing changes
    offered = [x for x in _offered(ui) if x.startswith("Join")]
    for label in offered:
        ui["pick"] = label
        drag(g, b, _centre(panel, d))
        ui["pick"] = None
        assert _inventory(g) == before, (label, _inventory(g))
        assert _holder(panel, b) is not None, label
