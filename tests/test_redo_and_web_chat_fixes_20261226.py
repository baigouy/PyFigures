"""Chat Redo refused nearly every message it had undone, and the web chat's Automatic mode ran an export
without the click when its name was written one level deeper (2026-12-26)."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from pyfigures.assistant.assistant_actions import same_content
from pyfigures.assistant.web_chat import describe_call, writes_files
from test_window_fixes_20261226 import _figure, live, window      # noqa: F401 (fixtures)


@pytest.mark.parametrize("tool, arguments", [
    ("resize_figure", {"width_mm": 70}),
    ("set_figure_caption", {"caption": "Cells."}),
    ("add_annotation", {"panel_ref": "0/0", "text": "WT", "placement": "top-left"}),
    ("transform_image", {"panel_ref": "0/0", "rotation": 25}),
])
def test_undo_redo_undo_of_a_message(qapp, live, tool, arguments):   # noqa: F811
    w, chat, control = live
    control("action_begin", text="change it")
    chat(tool, **arguments)
    record = control("action_finish")
    assert record["changed"]
    for _ in range(2):
        assert control("action_undo", ident=record["id"])["status"] == "undone"
        assert control("action_redo", ident=record["id"])["status"] == "applied"
    if tool == "set_figure_caption":
        assert "Cells." in str(chat("get_figure_caption"))


def test_a_really_different_figure_is_not_the_same(tmp_path):
    a = Path(_figure(tmp_path, "one.pyf", 2))
    a.with_suffix(".ui.json").write_text('{"spacing": 3, "width": 512, "automatic": true, "first": "a", "background": null}', encoding="utf-8")
    b = tmp_path / "two.pyf"
    b.with_suffix(".ui.json").write_text(a.with_suffix(".ui.json").read_text(encoding="utf-8"), encoding="utf-8")

    def changed(edit):
        tree = ET.parse(a)
        edit(tree.getroot())
        tree.write(b, encoding="utf-8")
        return not same_content(a, b)
    def image(root):
        return next(root.iter("Image2D"))

    def reorder(root):
        last = image(root)[-1]
        image(root).remove(last)
        image(root).insert(0, last)

    def remove_panel(root):
        next(p for p in root.iter() if image(root) in list(p)).remove(image(root))
    assert not changed(lambda root: None)
    assert not changed(reorder)
    assert changed(lambda root: ET.SubElement(image(root), "opacity_test").__setattr__("text", "0.5"))
    assert changed(lambda root: setattr(image(root).find("filename"), "text", "other.png"))
    assert changed(remove_panel)


EXPORT = {"tool_name": "export_figure", "arguments": {"output": "x"}}


@pytest.mark.parametrize("arguments", [
    {"arguments": EXPORT},
    {"tool_name": "", "arguments": EXPORT},
    {"tool_name": "set_lut", "arguments": {"arguments": EXPORT}},
    {"arguments": '{"tool_name": "export_figure", "arguments": {}}'},
    {"tool_name": "set_lut", "arguments": {}, "batch": [{"arguments": EXPORT}]},
    {"tool_name": "add_image", "arguments": '{"image": "C:/private/a.tif"}'},
])
def test_a_file_operation_needs_a_click_wherever_its_name_is(arguments):
    assert writes_files({"tool": "use_pyfigures_tool", "arguments": arguments})


def test_an_ordinary_edit_one_level_too_deep_still_runs_and_reads_well():
    call = {"tool": "use_pyfigures_tool", "arguments": {"arguments": {"tool_name": "set_lut", "arguments": {"luts": ["RED"]}}}}
    assert not writes_files(call)
    assert describe_call(call) == 'set_lut {"luts": ["RED"]}'
