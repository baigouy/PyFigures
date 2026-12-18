"""Every tool the server's own words send a model to is a registered tool.
audit_figure lost its @mcp.tool() (a helper inserted above it took the decorator)
while the instructions, the categories and draft_figure's reply kept naming it
(review 2026-12-17)."""
from __future__ import annotations

import inspect
import os
import re

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyfigures import mcp_server as M  # noqa: E402

_NAME = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")


@pytest.fixture(scope="module")
def tools():
    return set(M.mcp._tool_manager._tools)


def _named_functions(text):
    """Names in *text* that are public functions of the MCP server module."""
    out = set()
    for name in _NAME.findall(text):
        obj = getattr(M, name, None)
        if callable(obj) and inspect.isfunction(obj) and not name.startswith("_") \
                and obj.__module__.startswith("pyfigures.mcp_tools"):
            out.add(name)
    return out


def test_audit_figure_is_registered(tools):
    assert "audit_figure" in tools


def test_tools_named_in_the_instructions_exist(tools):
    named = _named_functions(M.mcp.instructions or "")
    assert named and not named - tools, sorted(named - tools)


def test_tools_named_in_the_category_texts_exist(tools):
    from pyfigures.assistant import categorized_mcp
    named = _named_functions(inspect.getsource(categorized_mcp))
    # a name pattern of category_for (matches data_plot_code...), not a tool it names
    named.discard("plot_panel_code")
    assert not named - tools, sorted(named - tools)


def test_tools_named_in_tool_replies_exist(tools):
    from pyfigures.mcp_tools import workflow, overlays
    named = _named_functions(inspect.getsource(workflow) + inspect.getsource(overlays))
    # helpers called from Python only are fine; a reply must not send a model to them
    missing = sorted(n for n in named - tools
                     if re.search(rf"['\"][^'\"\n]*\b{n}\(", inspect.getsource(workflow)
                                  + inspect.getsource(overlays)))
    assert not missing, missing
