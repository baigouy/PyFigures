"""Automatic mode of the web chat runs ordinary figure edits by itself, but a click
is needed for anything that reaches files or the app's own menus: list-valued and
nested paths, batched steps and the native-GUI tools got through the old check.
And nothing is read from, or typed into, a site other than the chat site the person
opened (review 2026-12-17)."""
from __future__ import annotations

import pytest

from pyfigures.assistant.web_chat import writes_files


def call(tool, **arguments):
    return {"tool": "use_pyfigures_tool", "arguments": {"tool_name": tool, "arguments": arguments}}


@pytest.mark.parametrize("c", [
    call("native_gui_drop_files", control_id="canvas", paths=["C:/Users/me/secret.tif"]),
    call("add_images", images={"first": {"path": "/home/me/a.tif"}}),
    call("set_annotation", text="ok", source=["~/notes.txt"]),
    {"tool": "use_native_gui", "arguments": {"action": "activate", "target": "File > Quit"}},
    {"tool": "open_native_menu", "arguments": {"menu": "File"}},
    {"tool": "use_pyfigures_tool", "arguments": {"tool_name": "set_lut", "arguments": {},
                                                 "batch": [{"tool_name": "export_figure",
                                                            "arguments": {"output": "x.png"}}]}},
    call("save_live_figure", path="C:/x.pyf"),
])
def test_needs_a_click(c):
    assert writes_files(c)


@pytest.mark.parametrize("c", [
    call("set_lut", group_path=[0], image_index=0, luts=["RED"]),
    call("add_annotation", panel_ref="a", text="WT / KO"),
    call("set_scale_bar", pyf_path="live", bar_width_in_units=10),
    call("transform_image", panel_ref="b", rotation=25),
    {"tool": "inspect_figure", "arguments": {}},
])
def test_ordinary_edits_run_by_themselves(c):
    assert not writes_files(c)


@pytest.mark.parametrize("chosen,shown,ok", [
    ("https://chat.mistral.ai/chat", "https://chat.mistral.ai/chat/123", True),
    ("https://chat.mistral.ai/chat", "https://auth.mistral.ai/login", True),        # its sign-in
    ("https://chatgpt.com/", "https://www.chatgpt.com/c/1", True),
    ("https://claude.ai/new", "https://evil.example/claude.ai", False),
    ("https://chat.mistral.ai/", "https://mistral.ai.evil.example/", False),
    ("https://chatgpt.com/", "about:blank", False),
    ("", "https://anything.example/", True),                                      # nothing chosen yet
])
def test_only_the_chosen_chat_site(chosen, shown, ok):
    pytest.importorskip("qtpy")
    from pyfigures.gui.web_chat_panel import same_site
    assert same_site(chosen, shown) is ok
