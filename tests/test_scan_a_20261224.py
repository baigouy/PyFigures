"""Bugs of the main window found by the code scan of 24 December 2026 (area A): files
overwritten by the wrong figure, edits lost on closing, captions lost, undo without a
start, merged settings, images landing in another figure. Each test reproduces one and
failed before its fix."""
from __future__ import annotations

import json
import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image  # noqa: E402
from qtpy import QtWidgets  # noqa: E402
from qtpy.QtWidgets import QMessageBox  # noqa: E402

from pyfigures.gui import pfgui  # noqa: E402
from batoolset.drawings.shapes.group import Group, set_to_width_im2d  # noqa: E402
from batoolset.drawings.shapes.image2d import Image2D  # noqa: E402


def _png(path, value=90, w=120, h=60):
    Image.fromarray(np.full((h, w, 3), value, np.uint8)).save(path)
    return str(path)


def _pump(qapp, seconds=0.05):
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        time.sleep(0.005)


def _settle(qapp, g):
    end = time.time() + 20
    while time.time() < end and (g._images_loading() or getattr(g, "_pyf_loads_pending", 0)):
        _pump(qapp)
    _pump(qapp)
    g._flush_pending_checkpoints()


def _panels(g):
    return list(g._panels_in_order(g.paint.EZFIG_panel.shapes_to_draw))


def _names(g):
    return [os.path.basename(str(p.filename)) for p in _panels(g)]


def _holds(pyf, name):
    with open(pyf, encoding="utf-8") as f:
        return name in f.read()


@pytest.fixture
def files(tmp_path):
    return [_png(tmp_path / f"{c}.png", v) for c, v in (("a", 60), ("b", 120), ("c", 180))]


@pytest.fixture
def asked(monkeypatch):
    """Every message box shown; the answer to a warning is asked['answer'] (default No)."""
    log = {"titles": [], "answer": QMessageBox.No, "texts": []}

    def box(kind):
        def show(*a, **k):
            log["titles"].append(a[1])
            log["texts"].append(a[2])
            return log["answer"] if kind == "warning" else QMessageBox.Ok
        return staticmethod(show)
    for kind in ("warning", "information", "question", "critical"):
        monkeypatch.setattr(QMessageBox, kind, box(kind))

    class _Ok:
        def __init__(self, *a, **k):
            pass

        def exec_(self):
            return QtWidgets.QDialog.Accepted
    monkeypatch.setattr(pfgui, "CustomDialog", _Ok)
    return log


@pytest.fixture
def window(qapp, asked):
    made = []

    def make(*images, save=None):
        g = pfgui.EZFIG_GUI(headless=True)
        made.append(g)
        if images:
            g.add_images_to_new_row(list(images))
            _settle(qapp, g)
        if save:
            assert g.save_pyfigures(str(save))
        return g
    yield make
    for g in made:
        g._stop_all_img_loaders()
        g._flush_pending_checkpoints()
        g._dirty = False
        g.close()


def _library(monkeypatch, folder, pyf):
    import pyfigures.mcp_server as M
    monkeypatch.setattr(QtWidgets.QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(folder)))
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", staticmethod(lambda *a, **k: ("x", True)))
    monkeypatch.setattr(M, "index_figures", lambda root: json.dumps({"index": "i"}))
    monkeypatch.setattr(M, "search_figures", lambda q, i: json.dumps(
        {"results": [{"name": "found", "path": str(pyf)}]}))


# 1 ---------------------------------------------------------------------------
def test_draft_asks_first_and_never_replaces_an_earlier_draft(window, files, asked, monkeypatch, tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    _png(folder / "z.png")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(folder)))
    old = folder / "DraftFigure.pyf"
    g = window(files[0], save=old)
    g.main_space_spinner.setValue(30)                    # unsaved, not even checkpointed yet
    asked["answer"] = QMessageBox.Cancel
    g.draft_figure_action()
    assert asked["titles"] == ["Unsaved changes"] and _names(g) == ["a.png"]
    assert sorted(p.name for p in folder.glob("*.pyf")) == ["DraftFigure.pyf"]
    asked["answer"] = QMessageBox.Discard
    g.draft_figure_action()
    assert _names(g) == ["z.png"] and os.path.basename(g.current_file) == "DraftFigure_2.pyf"
    assert _holds(old, "a.png") and not g._dirty


# 2 ---------------------------------------------------------------------------
def test_library_figure_refused_at_the_script_question_is_not_the_current_file(
        window, files, asked, monkeypatch, tmp_path):
    from pyfigures import script_trust
    from pyfigures.mcp_tools.core import _encode_str, _load, _save
    ran = tmp_path / "ran.txt"
    other = tmp_path / "other.pyf"
    window(files[1], save=other)
    tree, root = _load(str(other))
    root.find(".//Image2D").find("custom_loading_script").text = _encode_str(
        f"open({str(ran)!r}, 'w').write('x')\n")
    _save(tree, str(other))
    script_trust.forget_all()
    before = other.read_bytes()

    mine = tmp_path / "mine.pyf"
    g = window(files[0], save=mine)
    _library(monkeypatch, tmp_path, other)
    g.search_library_action()
    assert "Security Warning" in asked["titles"] and not ran.exists()
    assert g.current_file == str(mine) and _names(g) == ["a.png"]
    g.save_pyfigures()
    assert other.read_bytes() == before


# 3 ---------------------------------------------------------------------------
def test_undo_after_a_recipe_stays_in_its_figure(window, files, asked, monkeypatch, tmp_path, qapp):
    g = window(files[0], save=tmp_path / "A.pyf")
    out, recipe = tmp_path / "B.pyf", tmp_path / "r.json"
    recipe.write_text(json.dumps({"output": str(out), "rows": [[files[2]]]}), encoding="utf-8")
    monkeypatch.setattr(pfgui, "openFileNameDialog", lambda *a, **k: str(recipe))
    g.build_from_recipe_action()
    _pump(qapp)
    assert _names(g) == ["c.png"]
    g.undo()
    assert _names(g) == ["c.png"] and not g._dirty       # it was the figure A under the name B
    g.save_pyfigures()
    assert _holds(out, "c.png") and not _holds(out, "a.png")


def test_first_edit_after_a_library_figure_can_be_undone(window, files, monkeypatch, tmp_path, qapp):
    pyf = tmp_path / "lib.pyf"
    window(files[1], save=pyf)
    g = window()
    _library(monkeypatch, tmp_path, pyf)
    g.search_library_action()
    _pump(qapp)
    gap = g.main_space_spinner.value()
    g.main_space_spinner.setValue(gap + 20)
    g.undo()
    assert g.main_space_spinner.value() == gap and _names(g) == ["b.png"]


# 4 ---------------------------------------------------------------------------
@pytest.mark.parametrize("edit", ["gap", "width", "move"])
def test_an_edit_made_just_before_closing_is_not_lost(window, files, asked, tmp_path, edit):
    pyf = tmp_path / "f.pyf"
    g = window(files[0], files[1], save=pyf)
    panel = g.paint.EZFIG_panel
    if edit == "gap":
        g.main_space_spinner.setValue(27)
    elif edit == "width":
        g.size_spinbox.setValue(256)
    else:
        panel.set_current_selection(_panels(g)[0])
        panel.right_pressed()
    asked["answer"] = QMessageBox.Cancel
    assert not g._maybe_save_before_discard("quitting") and asked["titles"] == ["Unsaved changes"]


def test_save_writes_a_width_typed_just_before(window, files, tmp_path, qapp):
    g = window(files[0], files[1], save=tmp_path / "f.pyf")
    g.size_spinbox.setValue(256)
    assert g.save_pyfigures()
    assert round(g.paint.EZFIG_panel.shapes_to_draw[0].width()) == 256
    _pump(qapp, 1.0)
    assert not g._dirty                                  # nothing was still waiting


def test_a_typed_width_goes_to_the_panel_selected_then(window, files, qapp):
    g = window(files[0])
    g.add_images_to_new_row([files[1]])
    _settle(qapp, g)
    first, second = g.paint.EZFIG_panel.shapes_to_draw
    before = round(second.width())
    g.paint.EZFIG_panel.set_current_selection(first)
    g.size_spinbox.setValue(300)
    g.paint.EZFIG_panel.set_current_selection(second)    # clicked before the width applied
    g._flush_pending_checkpoints()
    assert round(first.width()) == 300 and round(second.width()) == before


# 5 ---------------------------------------------------------------------------
def test_consolidate_keeps_caption_stats_and_alt_text(window, files, monkeypatch, tmp_path, qapp):
    src, out = tmp_path / "f.pyf", tmp_path / "bundle" / "g.pyf"
    out.parent.mkdir()
    g = window(files[0], save=src)
    for ext in ("caption", "stats", "alttext"):
        (tmp_path / f"f.{ext}.json").write_text(json.dumps({"from": ext}), encoding="utf-8")
    monkeypatch.setattr(pfgui, "saveFileDialog", lambda *a, **k: str(out))
    g.save_and_consolidate()
    for ext in ("caption", "stats", "alttext"):
        assert json.loads((out.parent / f"g.{ext}.json").read_text(encoding="utf-8")) == {"from": ext}
    from pyfigures.source_snapshot import compare, describe
    assert not describe(compare(str(out)))               # the snapshot is about the copies
    _pump(qapp)
    gap = g.main_space_spinner.value()
    g.main_space_spinner.setValue(gap + 9)
    g.undo()
    assert g.main_space_spinner.value() == gap and g.current_file == str(out)


# 6 ---------------------------------------------------------------------------
def test_merging_a_figure_keeps_gap_background_and_font(window, files, tmp_path, qapp):
    small = tmp_path / "small.pyf"
    window(files[2], save=small)
    g = window(files[0])
    g.main_space_spinner.setValue(15)
    g._choose_page_background(0x000000)
    g._flush_pending_checkpoints()
    font = g.serializable_font
    g._start_pyf_loader([str(small)], append=True)
    _settle(qapp, g)
    assert _names(g) == ["a.png", "c.png"]
    assert g.main_space_spinner.value() == g.paint.EZFIG_panel.space == 15
    assert g.paint.EZFIG_panel.page_background == 0 and g.serializable_font is font


# 7 ---------------------------------------------------------------------------
@pytest.mark.parametrize("theta, crop, expected", [(0, 0, 600), (90, 0, 150), (90, 100, 100), (270, 0, 150)])
def test_printed_resolution_of_a_turned_panel(qapp, tmp_path, theta, crop, expected):
    from pyfigures.gui.selection_badges import effective_dpi
    im = Image2D(_png(tmp_path / "wide.png", w=1200, h=300))
    im.theta = theta
    im.crop_left = crop
    im.update_qimage()
    set_to_width_im2d(im, 144)                           # 2 inches
    assert effective_dpi(im) == pytest.approx(expected, rel=0.01)


# 8 ---------------------------------------------------------------------------
def test_images_still_loading_do_not_land_in_a_new_figure(window, files, qapp):
    g = window()
    g.add_images_to_new_row([files[0], files[1]])
    g.new_fig()
    _settle(qapp, g)
    _pump(qapp, 0.3)
    assert _names(g) == [] and not g._dirty
    g.add_images_to_new_row([files[2]])                  # loading works as before afterwards
    _settle(qapp, g)
    assert _names(g) == ["c.png"]


# 9 ---------------------------------------------------------------------------
def test_combine_with_a_panel_no_longer_on_the_canvas(window, files, qapp):
    g = window(files[0], files[1])
    gone = _panels(g)[0]
    g.main_space_spinner.setValue(9)
    g.undo()                                             # undo rebuilds every panel
    g.add_images_combined_with_target([files[2]], gone, "X")
    _settle(qapp, g)
    assert sorted(_names(g)) == ["a.png", "b.png", "c.png"]


# 11 --------------------------------------------------------------------------
def test_template_slots_take_loaded_panels(window, files, qapp):
    g = window(files[0], files[1])
    g.templatify_figure()
    slots = _panels(g)
    assert [s.is_template() for s in slots] == [True, True]
    g.assign_to_template(slots[0], [Image2D(files[2]), files[1], files[0]])
    assert _names(g) == ["c.png", "b.png"] and all(p.img is not None for p in _panels(g))
    assert "1 dropped item(s) not added" in g.statusBar().currentMessage()


# 12 --------------------------------------------------------------------------
def test_arranging_rows_keeps_the_gap_inside_them(window, files):
    g = window(*files)
    g.paint.EZFIG_panel.shapes_to_draw[0].space = 14
    assert g.arrange_images_in_rows("2")
    assert [s.space for s in g.paint.EZFIG_panel.shapes_to_draw if isinstance(s, Group)] == [14, 14]


def test_remap_that_matches_nothing_says_so(window, files, asked, monkeypatch):
    g = window(files[0])
    monkeypatch.setattr(pfgui._RemapPathsDialog, "values",
                        lambda self: {"old_prefix": "Q:/typo", "new_prefix": "D:/new"})
    g.remap_paths_action()
    assert asked["titles"] == ["Could not apply"] and "nothing was changed" in asked["texts"][0]
    assert "Remapped" not in g.statusBar().currentMessage()


def test_always_for_a_recipe_covers_its_procedure_file(window, asked, monkeypatch, tmp_path):
    """The trust kept for a recipe includes its procedure and template: they are found from its path."""
    import pyfigures.recipe as R
    path = tmp_path / "r.json"
    path.write_text(json.dumps({"output": "f.pyf", "allow_scripts": True, "rows": [[
        {"script": "import numpy as np\nself.img = np.zeros((20, 30), np.uint8)\n"}]]}), encoding="utf-8")
    kept = []
    monkeypatch.setattr(R, "trust_recipe", lambda recipe, where="": kept.append(where))
    monkeypatch.setattr(pfgui, "openFileNameDialog", lambda **k: str(path))
    g = window()
    monkeypatch.setattr(g, "_ask_recipe_code", lambda *a: "always")
    g.build_from_recipe_action()
    assert kept == [str(path)] and os.path.basename(g.current_file) == "f.pyf", asked["texts"]


def test_undo_in_a_new_window_is_not_a_change(window):
    g = window()
    g.undo()
    assert not g._dirty and not g.undo_button.isEnabled()


def test_a_file_that_cannot_be_opened_leaves_the_figure_its_name_and_undo(window, files, qapp, monkeypatch, tmp_path):
    other = tmp_path / "other.pyf"
    window(files[1], save=other)
    g = window(files[0], save=tmp_path / "mine.pyf")
    mine, steps = g.current_file, list(g.undo_stack)

    def broken(*a, **k):
        raise ValueError("cannot be built")
    monkeypatch.setattr(pfgui, "create_object", broken)
    g._start_pyf_loader([str(other)], append=False, reset_undo=True)
    _settle(qapp, g)
    assert _names(g) == ["a.png"] and g.current_file == mine
    assert steps and g.undo_stack == steps
