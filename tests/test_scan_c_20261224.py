"""Code scan of 2026-12-24, area C (figure structure, panel content, MCP server, history):
tools that answered success with nothing done, or damaged the figure or its data. Each case
was reproduced on the code before the fix."""
from __future__ import annotations

import asyncio
import json
import os
import sys

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

M = pytest.importorskip("pyfigures.mcp_server")
from pyfigures import history, mcp_control as C  # noqa: E402
from pyfigures.mcp_tools import core  # noqa: E402
from pyfigures.mcp_tools.category_surface import build  # noqa: E402


def _png(path, w=300, h=300, value=20, mode="RGB"):
    Image.new(mode, (w, h), (value,) * 3 if mode == "RGB" else value).save(path)
    return str(path)


def _figure(tmp_path, *images, groups=1, name="f.pyf"):
    pyf = str(tmp_path / name)
    M.create_figure(pyf, num_groups=groups)
    for g in range(groups):
        for im in images:
            assert not M.add_image(pyf, [g], im).startswith("ERROR")
    return pyf


def _panel(pyf, index=0):
    return list(core._load(pyf)[1].iter("Image2D"))[index]


def _client(name, server=None, **args):
    """The reply an MCP client gets (an error as "ERROR ...")."""
    try:
        if server is not None:
            name, args = "use_pyfigures_tool", {"tool_name": name, "arguments": args}
        res = asyncio.run((server or M.mcp).call_tool(name, args))
    except Exception as e:
        return f"ERROR {e}"
    content = res[0] if isinstance(res, tuple) else res
    return "\n".join(getattr(c, "text", "") for c in content)


def _widths(pyf):
    objects, Group, _ = core._load_objects_lazy(pyf)
    return [round(o.getRect(all=True).width()) for o in objects if isinstance(o, Group)]


# --- text -----------------------------------------------------------------------------

def test_a_control_character_is_refused_and_the_figure_still_opens(tmp_path, qapp):
    pyf = _figure(tmp_path, _png(tmp_path / "a.png"))
    before = open(pyf, "rb").read()
    out = M.add_annotation(pyf, [0], 0, json.loads('"$\\beta$-catenin"'))
    assert out.startswith("ERROR") and "beta" in out
    assert open(pyf, "rb").read() == before
    assert not M.add_annotation(pyf, [0], 0, "β-catenin\tα").startswith("ERROR")
    assert "a.png" in M.describe_figure(pyf)


def test_new_label_text_keeps_the_colour_and_style(tmp_path, qapp):
    pyf = _figure(tmp_path, _png(tmp_path / "a.png"))
    M.add_annotation(pyf, [0], 0, "DAPI")

    def text():
        return core._decode(core._child_text(_panel(pyf).find("annotations/TAText2D"), "text"))
    assert text() == "<font color=#ffffff>DAPI</font>"          # white on a dark image
    M.set_annotation_text(pyf, [0], 0, 0, "p < 0.05 & n")
    assert text() == "<font color=#ffffff>p &lt; 0.05 &amp; n</font>"
    M.set_annotation_text(pyf, [0], 0, 0, "<i>GFP</i>")            # markup: as given
    assert text() == "<i>GFP</i>"


# --- ROIs -----------------------------------------------------------------------------

def test_removing_tiny_rois_keeps_large_polygons(tmp_path, qapp):
    pyf = _figure(tmp_path, _png(tmp_path / "a.png"))
    M.add_roi_polygon(pyf, [0], 0, [[10, 10], [280, 10], [280, 280], [10, 280]])
    M.add_roi_polygon(pyf, [0], 0, [[10, 10], [13, 10], [13, 13]])
    M.add_roi_rect(pyf, [0], 0, 5, 5, 4, 4)
    out = M.remove_rois(pyf, [0], 0, max_size=6)
    assert "1 Polygon2D" in out and "1 Rectangle2D" in out
    left = json.loads(M.get_annotations(pyf))
    assert [a["type"] for a in left] == ["Polygon2D"]


def test_removing_one_line_keeps_the_callout_leader_lines(tmp_path, qapp):
    pyf = _figure(tmp_path, _png(tmp_path / "a.png"))
    M.add_zoom_callout(pyf, [0], 0, 50, 50, 60, 60, parent_width=300, parent_height=300)
    M.add_roi_line(pyf, [0], 0, 1, 1, 6, 1)
    lines = [a["annotation_index"] for a in json.loads(M.get_annotations(pyf)) if a["type"] == "Line2D"]
    assert len(lines) == 3
    assert M.remove_rois(pyf, [0], 0, shapes=["line"], annotation_indexes=lines[-1:]).startswith("Removed 1 ")
    assert sum(a["type"] == "Line2D" for a in json.loads(M.get_annotations(pyf))) == 2
    assert M.remove_rois(pyf, [0], 0, shapes=["line"]).startswith("Removed 2 ")     # all, as before


# --- rotation -------------------------------------------------------------------------

def test_visible_size_is_rotated_then_cropped(tmp_path, qapp):
    pyf = _figure(tmp_path, _png(tmp_path / "wide.png", 1000, 200))
    M.transform_image(pyf, [0], 0, rotation=90)
    assert core._visible_size(_panel(pyf)) == (200, 1000)
    M.transform_image(pyf, [0], 0, crop_left=50, crop_top=100)
    assert core._visible_size(_panel(pyf)) == (150, 900)


def test_scale_bar_length_is_checked_on_the_rotated_image(tmp_path, qapp):
    wide = _figure(tmp_path, _png(tmp_path / "wide.png", 1000, 200), name="w.pyf")
    M.transform_image(wide, [0], 0, rotation=90)
    out = M.set_scale_bar(wide, [0], 0, 400, px_to_unit=1.0)
    assert out.startswith("ERROR") and "only 200 px" in out
    tall = _figure(tmp_path, _png(tmp_path / "tall.png", 200, 1000), name="t.pyf")
    M.transform_image(tall, [0], 0, rotation=90)
    assert not M.set_scale_bar(tall, [0], 0, 300, px_to_unit=1.0).startswith("ERROR")


def test_layout_canvas_gives_a_rotated_image_the_width_asked(tmp_path, qapp):
    pyf = str(tmp_path / "c.pyf")
    M.create_figure(pyf)
    M.add_image(pyf, [], _png(tmp_path / "wide.png", 1000, 200))
    M.transform_image(pyf, [], 0, rotation=90)
    M.layout_canvas(pyf, 100)
    objects, _, Image2D = core._load_objects_lazy(pyf)
    rect = [o for o in objects if isinstance(o, Image2D)][0].getRect(all=True)
    assert (round(rect.width()), round(rect.height())) == (100, 500)


# --- sizes ----------------------------------------------------------------------------

def test_a_sub_group_size_is_refused_not_ignored(tmp_path, qapp):
    im = _png(tmp_path / "a.png")
    pyf = _figure(tmp_path)
    for i in range(2):
        M.add_group(pyf, parent_group_path=[0])
        M.add_image(pyf, [0, i], im)
    before = open(pyf, "rb").read()
    for out in (M.set_size(pyf, 100, [0, 1]), M.resize_figure(pyf, width_mm=20, group_path=[0, 1])):
        assert out.startswith("ERROR") and "[0]" in out
    assert open(pyf, "rb").read() == before


def test_scale_of_one_row_is_relative_to_that_row(tmp_path, qapp):
    pyf = _figure(tmp_path, _png(tmp_path / "a.png"), groups=2)
    M.set_size(pyf, 200, [1])
    first = _widths(pyf)[0]
    M.resize_figure(pyf, scale=0.5, group_path=[1])
    assert _widths(pyf) == [first, 100]


# --- tables and plots -----------------------------------------------------------------

@pytest.fixture
def wide_csv(tmp_path):
    rng = np.random.default_rng(1)
    rows = ["WT,mut"] + [f"{a:.3f},{b:.3f}" for a, b in zip(rng.normal(10, 1, 8), rng.normal(14, 1, 8))]
    path = tmp_path / "wide.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return str(path)


@pytest.fixture
def tidy_csv(tmp_path):
    rng = np.random.default_rng(2)
    rows = ["genotype,day,sex,area"]
    for g, m in (("WT", 10), ("mut", 15)):
        for day in (1, 7, 14):
            rows += [f"{g},{day},{'mf'[i % 2]},{v:.3f}" for i, v in enumerate(rng.normal(m, 1, 8))]
    path = tmp_path / "tidy.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return str(path)


def test_summarize_table_never_replaces_a_file_unasked(tmp_path, wide_csv):
    data = open(wide_csv, "rb").read()
    for overwrite in (False, True):                     # its own table: never
        assert M.summarize_table(wide_csv, out_path=wide_csv, overwrite=overwrite).startswith("ERROR")
    assert open(wide_csv, "rb").read() == data
    out = tmp_path / "s.csv"
    assert "Saved to" in M.summarize_table(wide_csv, out_path=str(out))
    refused = M.summarize_table(wide_csv, out_path=str(out))
    assert refused.startswith("ERROR") and "s_2.csv" in refused
    assert "Saved to" in M.summarize_table(wide_csv, out_path=str(out), overwrite=True)


def test_figure_colours_on_a_plot_with_colours_by_group_name(tmp_path, qapp, wide_csv):
    pytest.importorskip("staplot")
    from pyfigures.assistant.plot_info import parse_data_plot
    from pyfigures.mcp_tools.content import _recolour_plot_script
    pyf = _figure(tmp_path)
    M.add_data_plot(pyf, [0], wide_csv, kind="bar", title="é", colors={"WT": "black", "mut": "red"})
    named = M.get_script(pyf, [0], 0)
    M.set_figure_colors(pyf, ["magenta", "green"])
    script = M.get_script(pyf, [0], 0)
    compile(script, "panel", "exec")                    # a repeated colors= did not compile
    spec = parse_data_plot(script)
    assert spec["colors"] == M._plot_colours(["magenta", "green"])[0] and spec["title"] == "é"
    # a figure already saved with the repeated argument is repaired
    broken = named.replace("_api.plot(_tbl, kind=", "_api.plot(_tbl, colors=['#111111'], kind=")
    with pytest.raises(SyntaxError):
        compile(broken, "panel", "exec")
    fixed = _recolour_plot_script(broken, ["#222222"])
    compile(fixed, "panel", "exec")
    assert parse_data_plot(fixed)["colors"] == ["#222222"]


def test_groups_are_counted_on_the_columns_and_rows_the_plot_uses(tmp_path, qapp, tidy_csv):
    pytest.importorskip("staplot")
    pyf = _figure(tmp_path)
    M.add_data_plot(pyf, [0], tidy_csv, kind="bar", columns=["genotype", "area"], where="day == 7")
    M.add_data_plot(pyf, [0], tidy_csv, kind="grouped", columns=["genotype", "sex", "area"])
    M.add_data_plot(pyf, [0], tidy_csv, kind="grouped", columns=["day", "genotype", "area"])
    out = M.set_figure_colors(pyf, ["magenta", "green"])
    assert "(3 groups)" in out                          # only the plot coloured by day (three days)


def _plot_record(pyf):
    return sorted((e.get("where") or "", e["test"]) for e in core._current_stats(pyf))


def test_statistics_of_plots_of_the_same_table_stay_apart(tmp_path, qapp, tidy_csv):
    pytest.importorskip("staplot")
    pyf = _figure(tmp_path)
    M.add_data_plot(pyf, [0], tidy_csv, kind="bar", columns=["genotype", "area"], facet="day", facet_panels=True)
    before = _plot_record(pyf)
    assert len(before) == 3
    M.edit_data_plot(pyf, [0], 0, stats_mode="nonparametric")
    after = _plot_record(pyf)
    assert len(after) == 3 and len(set(before) - set(after)) == 1
    assert sum("Mann" in test for _, test in after) == 1
    M.remove_image(pyf, [0], 2)
    assert [w for w, _ in _plot_record(pyf)] == ["`day` == 1", "`day` == 7"]


def test_a_copy_of_an_edited_plot_keeps_its_statistics(tmp_path, qapp, wide_csv):
    pytest.importorskip("staplot")
    pyf = _figure(tmp_path)
    for _ in range(2):
        M.add_data_plot(pyf, [0], wide_csv, kind="bar", stats_mode="parametric")
    M.edit_data_plot(pyf, [0], 0, annotate_stats=False)
    assert len(core._current_stats(pyf)) == 1


def test_image_plot_range_starts_at_zero_when_asked():
    from pyfigures.mcp_tools.content import _image_plot_script
    script = _image_plot_script("m.tif", {"vmin": 0, "vmax": 100, "colorbar": False, "title": ""})
    assert "image_plot('m.tif', vmin=0, vmax=100)" in script


# --- colours of images ----------------------------------------------------------------

def test_set_lut_recolours_a_merge_and_a_file_name_does_not_pretend_to(tmp_path, qapp):
    a, b = (_png(tmp_path / n, mode="L") for n in ("a.png", "b.png"))
    pyf = _figure(tmp_path)
    M.add_channel_merge(pyf, [0], [a, b])

    def colours():
        return M._merge_colours(M.get_script(pyf, [0], 0))
    second = colours()[1]
    assert not M.set_lut(pyf, [0], 0, ["RED", None]).startswith("ERROR")
    assert colours() == [(1.0, 0.0, 0.0), second]
    before = open(pyf, "rb").read()
    for out in (M.set_lut(pyf, [0], 0, ["MATPLOTLIB_viridis"]), M.set_lut(pyf, [0], 0, ["NONE"]),
                M.set_lut(pyf, [0], 0, ["RED", "GREEN", "BLUE"]), M.invert_lut(pyf, [0], 0),
                M.set_image_filename(pyf, [0], 0, a)):
        assert out.startswith("ERROR"), out
    assert open(pyf, "rb").read() == before


def test_one_lut_keeps_those_of_the_other_channels(tmp_path, qapp):
    pyf = _figure(tmp_path, _png(tmp_path / "rgb.png"))

    def luts():
        return core._child_text(_panel(pyf), "LUTs")
    M.set_lut(pyf, [0], 0, ["RED", "GREEN", "BLUE"])
    M.set_lut(pyf, [0], 0, ["MAGENTA"])
    assert luts() == "['MAGENTA', 'GREEN', 'BLUE']"
    M.set_lut(pyf, [0], 0, [], normalization='{"per_channel": true}')
    assert luts() == "['MAGENTA', 'GREEN', 'BLUE']"
    M.set_lut(pyf, [0], 0, ["NONE"])                     # still removes them all
    assert luts() in (None, "None")


# --- replies --------------------------------------------------------------------------

def test_nothing_done_is_an_error(tmp_path, qapp):
    pyf = _figure(tmp_path, _png(tmp_path / "a.png"))
    for name in ("filename", "custom_loading_script", "annotations"):
        assert M.set_image_property(pyf, [0], 0, name, "x").startswith("ERROR")
    assert M.recompute_layout(str(tmp_path / "missing.pyf")).startswith("ERROR")
    empty = _figure(tmp_path, name="empty.pyf")
    assert M.match_display_range(empty, min_value=0, max_value=100).startswith("ERROR")


def test_a_client_cannot_replace_a_figure_unasked(tmp_path, qapp):
    pyf = _figure(tmp_path, _png(tmp_path / "a.png"))
    out = _client("create_figure", pyf_path=pyf)
    assert "ERROR" in out and "f_2.pyf" in out and "a.png" in M.describe_figure(pyf)
    assert not _client("create_figure", pyf_path=pyf, overwrite=True).startswith("ERROR")
    assert not _client("create_figure", pyf_path=pyf).startswith("ERROR")          # empty: nothing lost
    M.add_image(pyf, [], str(tmp_path / "a.png"))
    assert M.create_figure(pyf).startswith("Created")            # Python callers (recipes) as before


@pytest.mark.parametrize("small", [False, True])
def test_a_misspelt_argument_is_refused(tmp_path, qapp, small):
    server = build(M.mcp) if small else None
    pyf = _figure(tmp_path, _png(tmp_path / "a.png"))
    before = open(pyf, "rb").read()
    out = _client("transform_image", server, pyf_path=pyf, group_path=[0], image_index=0, rotation=90,
                  crop_lefft=20)
    assert "ERROR" in out and "did you mean crop_left?" in out and "crop_right" in out
    assert open(pyf, "rb").read() == before
    out = _client("transform_image", server, pyf_path=pyf, group_path=[0], image_index=0, rotation=90)
    assert "ERROR" not in out


# --- history and server ---------------------------------------------------------------

def test_a_truncated_history_line_does_not_stop_undo(tmp_path, qapp):
    pyf = _figure(tmp_path, _png(tmp_path / "a.png"))
    args = dict(pyf_path=pyf, group_path=[0], image_index=0)
    _client("add_annotation", text="A", **args)
    with open(os.path.join(history.history_dir(pyf), "log.jsonl"), "a", encoding="utf-8") as f:
        f.write('{"n": 9, "time": "2026')
    _client("add_annotation", text="µB", **args)
    assert [e["tool"] for e in history.entries(pyf)] == ["add_annotation"] * 2
    assert M.undo_last(pyf, steps=2).startswith("Undid")
    assert "TAText2D" not in open(pyf, encoding="utf-8").read()


def _accepted(host, header):
    pytest.importorskip("mcp.server.transport_security")
    from mcp.server.transport_security import TransportSecurityMiddleware
    return TransportSecurityMiddleware(M._transport_security(host))._validate_host(header)


def test_allow_remote_accepts_this_computer_s_names_only():
    import socket
    name = socket.gethostname().lower()
    assert _accepted("0.0.0.0", f"{name}:8765") and _accepted("192.168.1.5", "192.168.1.5:8765")
    assert _accepted("0.0.0.0", "localhost:8765")
    assert not _accepted("0.0.0.0", "evil.example:8765")         # DNS rebinding still refused
    assert not _accepted("127.0.0.1", f"{name}:8765")


def test_the_port_of_a_server_on_every_address_is_seen_open():
    import socket
    with socket.socket() as s:
        s.bind(("0.0.0.0", 0))
        s.listen(1)
        assert C._port_open("0.0.0.0", s.getsockname()[1])


def test_the_standalone_app_starts_its_server_not_a_window(tmp_path, monkeypatch):
    started = []

    class Proc:
        pid, returncode = 999999, 1

        def __init__(self, cmd, **kw):
            started.append(cmd)

        def poll(self):
            return 1
    monkeypatch.setattr(C, "state_path", lambda: str(tmp_path / "state.json"))
    monkeypatch.setattr(C, "_process_identity", lambda pid: {})
    monkeypatch.setattr(C, "_port_open", lambda host, port: False)
    monkeypatch.setattr(C.subprocess, "Popen", Proc)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    C.start_http(8799, wait=1)
    assert "--mcp-server" in started[0] and "-m" not in started[0]
