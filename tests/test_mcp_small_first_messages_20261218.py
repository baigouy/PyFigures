"""The MCP server's first messages stay small (user rule, 2026-11-19): every client
registered with Claude Desktop, Claude Code or LM Studio got all 211 tools (~372k
characters up front); a search for "data plot" answered ~40k characters of
schemas; a query of filler words returned 211 "matches" (review 2026-12-17)."""
from __future__ import annotations

import asyncio
import json
import os

import pytest

pytest.importorskip("mcp")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def surface():
    from pyfigures import mcp_server as M
    from pyfigures.mcp_tools.category_surface import build
    tools = build(M.mcp)._tool_manager._tools
    return {name: t.fn for name, t in tools.items()}


def test_the_default_server_lists_three_tools(tmp_path):
    from mcp import ClientSession
    from mcp.client.stdio import stdio_client
    from test_mcp_stdio_protocol import _server_params

    async def listing():
        async with stdio_client(_server_params(tmp_path, tools=None)) as (read, write):   # no --tools
            async with ClientSession(read, write) as session:
                await asyncio.wait_for(session.initialize(), 60)
                return (await session.list_tools()).tools
    names = sorted(t.name for t in asyncio.run(listing()))
    assert names == ["find_pyfigures_tools", "list_pyfigures_categories", "use_pyfigures_tool"]


def test_a_search_answers_one_schema_and_summaries(surface):
    out = surface["find_pyfigures_tools"](query="data plot")
    size = len(json.dumps(out))
    assert size < 20000, size                                   # was ~40k
    full = [t for t in out["tools"] if "arguments_schema" in t]
    short = [t for t in out["tools"] if "summary" in t]
    assert len(full) == 1 and short and all(t["arguments"] is not None for t in short)
    assert "details" in out


def test_naming_an_operation_gives_its_schema(surface):
    out = surface["find_pyfigures_tools"](query="add_data_plot", offset=0)
    first = out["tools"][0]
    assert first["name"] == "add_data_plot" and "arguments_schema" in first


def test_filler_words_match_nothing(surface):
    out = surface["find_pyfigures_tools"](query="how do I do it please")
    assert out["total_matches"] == 0 and out["tools"] == [] and "hint" in out


def test_a_category_listing_is_compact(surface):
    out = surface["find_pyfigures_tools"](category="plots", limit=12)
    assert out["tools"] and len(json.dumps(out)) < 40000
