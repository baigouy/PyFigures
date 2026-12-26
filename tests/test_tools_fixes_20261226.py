"""Tools, scan of 2026-12-26: labels holding "<" or "&", montage stamps, side views, exports
that replaced the user's files, consolidation, and smaller findings (1.1, 1.8, 1.9, 2.3 to
2.5, 6.3). Made-up files only."""
from __future__ import annotations

import json
import os
import shutil
import xml.etree.ElementTree as ET

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from pyfigures import mcp_server as M  # noqa: E402


@pytest.fixture(autouse=True)
def own_record(tmp_path, monkeypatch):
    """The list of files PyFigures wrote is a throw-away one."""
    try:
        from pyfigures.mcp_tools import outputs
    except ImportError:
        return
    monkeypatch.setattr(outputs, "_record_path", lambda: str(tmp_path / "written" / "files.json"))


def _png(path, w=300, h=200, level=60, seed=0):
    a = np.clip(np.random.default_rng(seed).normal(level, 12, (h, w)), 0, 255).astype(np.uint8)
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    Image.fromarray(a).save(path)
    return str(path)


def _fig(folder, n=2, name="f.pyf", **kw):
    p = str(folder / name)
    M.create_figure(p, num_groups=1)
    for i in range(n):
        M.add_image(p, [0], _png(folder / f"i{i}.png", seed=i, **kw))
    return p


def _panels(pyf):
    return list(ET.parse(pyf).getroot().iter("Image2D"))


def _files(pyf):
    return [(e.findtext("filename") or "").strip('"') for e in _panels(pyf)]


def _drawn(pyf):
    """Every text as Qt draws it."""
    from pyfigures.mcp_tools.core import _ensure_qapp
    _ensure_qapp()
    from qtpy.QtGui import QTextDocument
    out = []
    root = ET.parse(pyf).getroot()
    for raw in [t.findtext("text") for t in root.iter("TAText2D")] + [b.findtext("legend") for b in root.iter("ScaleBar")]:
        doc = QTextDocument()
        doc.setHtml(raw[2:-2] if raw.startswith('""') else raw)
        out.append(doc.toPlainText())
    return out


# ── 1.1 labels ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text", ["p<0.05", "<10 µm", "n<5, m>2", "a<b and c>d", "R&D", "<siRNA>", "p < 0.05"])
def test_plain_text_is_drawn_as_written_by_every_label_tool(tmp_path, text):
    p = _fig(tmp_path)
    M.add_annotation(p, [0], 0, text)
    M.add_corner_labels(p, [0], 1, bottom_left=[text])
    M.set_scale_bar(p, [0], 0, 50, label=text, px_to_unit=1.0)
    M.add_image(p, [0], _png(tmp_path / "c.png"), label=text)
    M.add_arrow(p, [0], 1, 50, 50, label=text)
    M.add_significance_bracket(p, [0], 1, 20, 80, 90, label=text)
    M.add_label_row(p, [0], text)
    M.add_side_label(p, [1], text)
    drawn = _drawn(p)
    assert len(drawn) == 8 and set(drawn) == {text}, drawn


def test_a_label_text_replaced_by_plain_text_is_drawn_as_written(tmp_path):
    p = _fig(tmp_path, 1)
    M.add_annotation(p, [0], 0, "<b>WT</b>")
    M.set_annotation_text(p, [0], 0, 0, "a<b and c>d")
    assert _drawn(p) == ["a<b and c>d"]
    assert json.loads(M.get_annotations(p))[0]["text"] == "a<b and c>d"


@pytest.mark.parametrize("text,shown", [
    ("<b>A</b>", "A"), ("Dl<sup>+</sup>", "Dl+"), ("<i>p</i><0.05", "p<0.05"), ("<b>p&lt;0.01</b>", "p<0.01"),
    ('<span style="color:#ff0000; font-family:\'Arial\'">x</span>', "x"), ("<font color=red>R&D</font>", "R&D")])
def test_simple_tags_and_entities_keep_working(tmp_path, text, shown):
    from pyfigures.mcp_tools.core import _escape_if_plain
    p = _fig(tmp_path, 1)
    M.add_annotation(p, [0], 0, text)
    M.set_scale_bar(p, [0], 0, 50, label=text, px_to_unit=1.0)
    assert _drawn(p) == [shown, shown]
    once = _escape_if_plain(text)
    assert _escape_if_plain(once) == once and once.count("<b>") == text.count("<b>")


def test_a_recipe_label_with_a_smaller_than_sign_stays_white(tmp_path):
    from pyfigures.recipe import _label_html
    assert _label_html("a<b and c>d") == "<font color=#ffffff>a&lt;b and c&gt;d</font>"
    assert _label_html("<i>x</i>") == "<i>x</i>"


# ── 1.8 / 1.9 stacks ──────────────────────────────────────────────────────────
def _stack(path, axes="TYX", n=4, **metadata):
    import tifffile
    a = np.random.default_rng(0).integers(0, 90, (n, 60, 80), dtype=np.uint8)
    res = metadata.pop("resolution", None)
    tifffile.imwrite(path, a, imagej=True, metadata={"axes": axes, **metadata}, **({"resolution": res} if res else {}))
    return str(path)


def test_montage_stamps_convert_the_file_s_interval(tmp_path):
    t = _stack(tmp_path / "t.tif", finterval=600, tunit="sec")
    p = str(tmp_path / "f.pyf")
    M.create_figure(p, num_groups=1)
    M.add_stack_montage(p, t, axis="t", unit="min")
    assert _drawn(p) == ["0 min", "10 min", "20 min", "30 min"]
    q = str(tmp_path / "g.pyf")
    M.create_figure(q, num_groups=1)
    M.add_stack_montage(q, t, axis="t", interval=5, unit="min")            # given: as given
    assert _drawn(q) == ["0 min", "5 min", "10 min", "15 min"]
    assert M.add_stack_montage(q, t, axis="t", unit="days").startswith("ERROR")


def test_z_stamps_convert_too(tmp_path):
    z = _stack(tmp_path / "z.tif", axes="ZYX", spacing=0.5, unit="um", resolution=(4.0, 4.0))
    p = str(tmp_path / "f.pyf")
    M.create_figure(p, num_groups=1)
    M.add_stack_montage(p, z, axis="z", unit="nm")
    assert _drawn(p) == ["0 nm", "500 nm", "1000 nm", "1500 nm"]


def test_a_stamp_keeps_all_its_digits():
    from pyfigures.stack_info import format_stamp
    assert format_stamp(512.5, "s") == "512.5 s" and format_stamp(1234.25, "s") == "1234.25 s"
    assert format_stamp(2.5, "s") == "2.5 s" and format_stamp(0.125, "s") == "0.125 s"


def test_side_views_use_the_pixel_size_the_user_set(tmp_path):
    z = _stack(tmp_path / "z.tif", axes="ZYX", n=5, spacing=2.0, unit="um", resolution=(4.0, 4.0))   # 0.25 µm/px
    p = str(tmp_path / "f.pyf")
    M.create_figure(p, num_groups=1)
    M.add_image(p, [0], z)
    assert "Z ×8" in M.add_orthogonal_views(p, [0], 0, 10, 10)
    M.set_image_property(p, [0], 0, "px_to_unit_conversion_factor", 0.5, confirm_recalibration=True)
    assert "Z ×4" in M.add_orthogonal_views(p, [0], 0, 10, 10)


# ── 2.3 exports over a file the figure uses, or the user's own ─────────────────
def test_an_export_never_replaces_a_channel_a_table_or_the_figure(tmp_path):
    a, b = _png(tmp_path / "dapi.png"), _png(tmp_path / "gfp.png", seed=1)
    csv = tmp_path / "data.csv"
    csv.write_text("g,v\n" + "\n".join(f"{g},{v}" for g in "AB" for v in (1, 2, 3, 4)), encoding="utf-8")
    p = str(tmp_path / "f.pyf")
    M.create_figure(p, num_groups=1)
    M.add_channel_merge(p, [0], [a, b])
    M.add_data_plot(p, [0], str(csv), kind="bar")
    M.set_figure_caption(p, "hello")
    before = {f: open(f, "rb").read() for f in (a, b, str(csv), p, str(tmp_path / "f.caption.json"))}
    for call in (lambda: M.export_figure(p, a, dpi=50), lambda: M.export_caption(p, str(csv)),
                 lambda: M.export_caption(p, p), lambda: M.export_caption(p, str(tmp_path / "f.caption.json"))):
        r = call()
        assert r.startswith("ERROR") and "overwrite" in r, r
    assert before == {f: open(f, "rb").read() for f in before}


def test_a_file_pyfigures_did_not_write_is_kept_and_its_own_is_replaced(tmp_path):
    p = _fig(tmp_path, 1)
    M.set_figure_caption(p, "hello")
    mine = tmp_path / "notes.txt"
    mine.write_text("WEEKS OF WORK", encoding="utf-8")
    r = json.loads(M.export_caption(p, str(mine)))
    kept = tmp_path / "notes.previous.txt"
    assert "hello" in mine.read_text(encoding="utf-8") and str(kept) in r["kept"]
    assert kept.read_text(encoding="utf-8") == "WEEKS OF WORK"
    # the same export again: no question, no copy
    M.set_figure_caption(p, "hello again")
    assert "kept" not in json.loads(M.export_caption(p, str(mine)))
    assert "again" in mine.read_text(encoding="utf-8") and len(list(tmp_path.glob("notes*"))) == 2
    # edited since: kept too
    mine.write_text("hello, corrected by hand", encoding="utf-8")
    assert "kept" in json.loads(M.export_caption(p, str(mine)))
    assert (tmp_path / "notes.previous2.txt").read_text(encoding="utf-8") == "hello, corrected by hand"


def test_a_refused_export_leaves_no_copy_behind(tmp_path):
    p = _fig(tmp_path, 1)
    (tmp_path / "x.txt").write_text("mine", encoding="utf-8")
    assert M.export_caption(p, str(tmp_path / "x.txt")).startswith("ERROR")        # no caption set
    assert sorted(f.name for f in tmp_path.glob("x*")) == ["x.txt"]


def test_an_earlier_export_is_recognised_by_the_call_history(tmp_path):
    from pyfigures import history
    from pyfigures.mcp_tools import outputs
    p = _fig(tmp_path, 1)
    out = tmp_path / "fig.png"
    out.write_bytes(b"an export made by an earlier version")
    assert not outputs.ours(str(out), [p])
    history.record(p, "export_figure", {"pyf_path": p, "out_path": str(out)}, "{}", history.capture(p))
    assert outputs.ours(str(out), [p])
    os.utime(out, (os.path.getmtime(out) + 100,) * 2)                               # changed since
    assert not outputs.ours(str(out), [p])


# ── 2.4 source data ───────────────────────────────────────────────────────────
def test_the_source_data_bundle_never_replaces_the_user_s_texts(tmp_path):
    p = _fig(tmp_path, 1)
    M.set_figure_caption(p, "cap")
    out = tmp_path / "paper"
    out.mkdir()
    for name in ("methods.txt", "caption.txt", "statistics.json", "MANIFEST.txt"):
        for f in out.iterdir():
            f.unlink()
        (out / name).write_text("MY OWN", encoding="utf-8")
        r = M.export_source_data(p, str(out), dpi=50)
        assert r.startswith("ERROR") and name in r and "paper_2" in r, r
        assert [f.name for f in out.iterdir()] == [name] and (out / name).read_text(encoding="utf-8") == "MY OWN"


def test_a_bundle_is_made_again_until_one_of_its_texts_is_edited(tmp_path):
    p = _fig(tmp_path, 1)
    M.set_figure_caption(p, "cap")
    out = tmp_path / "bundle"
    for _ in range(2):
        assert json.loads(M.export_source_data(p, str(out), dpi=50))["figure"]
    assert len(list((out / "sources").iterdir())) == 1
    (out / "methods.txt").write_text("rewritten for the journal", encoding="utf-8")
    r = M.export_source_data(p, str(out), dpi=50)
    assert r.startswith("ERROR") and "methods.txt" in r
    assert (out / "methods.txt").read_text(encoding="utf-8") == "rewritten for the journal"


def test_a_bundle_without_a_record_is_still_a_bundle(tmp_path):
    from pyfigures.mcp_tools import outputs
    p = _fig(tmp_path, 1)
    out = tmp_path / "bundle"
    json.loads(M.export_source_data(p, str(out), dpi=50))
    os.remove(outputs._record_path())                         # made by an earlier version, or elsewhere
    assert json.loads(M.export_source_data(p, str(out), dpi=50))["figure"]


# ── 2.5 consolidation ─────────────────────────────────────────────────────────
def _tree(folder):
    return sorted(os.path.relpath(os.path.join(a, f), folder) for a, _b, c in os.walk(folder) for f in c)


def test_consolidate_lists_a_missing_image_and_keeps_its_path(tmp_path):
    p = _fig(tmp_path)
    gone = str(tmp_path / "i1.png")
    os.remove(gone)
    out = tmp_path / "share" / "b.pyf"
    r = json.loads(M.consolidate_figure(p, str(out)))
    assert [os.path.normcase(x["file"]) for x in r["not_copied"]] == [os.path.normcase(gone)] and r["warning"]
    first, second = _files(str(out))
    assert "b.files" in first and os.path.isfile(first)
    assert os.path.normcase(os.path.abspath(second)) == os.path.normcase(gone)


def test_consolidating_again_keeps_the_bundled_images(tmp_path):
    p = _fig(tmp_path)
    out = str(tmp_path / "b.pyf")
    M.consolidate_figure(p, out)
    bundle = _tree(tmp_path / "b.files")
    assert "not_copied" not in json.loads(M.consolidate_figure(p, out)) and _tree(tmp_path / "b.files") == bundle
    assert not M.consolidate_figure(out, out).startswith("ERROR") and _tree(tmp_path / "b.files") == bundle
    # moved, with the figure of origin beside it: every image was deleted
    away = tmp_path / "away"
    away.mkdir()
    for name in ("b.pyf", "b.files", "f.pyf"):
        shutil.move(str(tmp_path / name), str(away / name))
    for i in range(2):
        os.remove(tmp_path / f"i{i}.png")
    M.consolidate_figure(str(away / "b.pyf"), str(away / "b.pyf"))
    assert _tree(away / "b.files") == bundle and all(os.path.isfile(f) for f in _files(str(away / "b.pyf")))


def test_consolidating_over_another_figure_keeps_it_and_its_bundle(tmp_path):
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    one, two = _fig(tmp_path / "one"), str(tmp_path / "two" / "z.pyf")
    M.create_figure(two, num_groups=1)
    M.add_image(two, [0], _png(tmp_path / "two" / "i0.png", seed=9))
    out = str(tmp_path / "b.pyf")
    M.consolidate_figure(one, out)
    M.set_figure_caption(out, "caption of one")               # worked on since
    M.add_annotation(out, [0], 0, "WT")
    bundle = _tree(tmp_path / "b.files")
    r = json.loads(M.consolidate_figure(two, out))
    kept = str(tmp_path / "b.previous.pyf")
    assert kept in r["kept"] and set(bundle) < set(_tree(tmp_path / "b.files"))
    assert len(_files(kept)) == 2 and all(os.path.isfile(f) for f in _files(kept))
    assert (tmp_path / "b.previous.caption.json").is_file() and not (tmp_path / "b.caption.json").exists()
    with open(_files(out)[0], "rb") as a, open(tmp_path / "two" / "i0.png", "rb") as b:
        assert a.read() == b.read()


def test_the_channels_of_a_merge_join_the_bundle(tmp_path):
    a, b = _png(tmp_path / "src" / "dapi.png"), _png(tmp_path / "src" / "gfp.png", seed=1)
    p = str(tmp_path / "f.pyf")
    M.create_figure(p, num_groups=1)
    M.add_channel_merge(p, [0], [a, b])
    out = str(tmp_path / "b.pyf")
    r = json.loads(M.consolidate_figure(p, out))
    assert "not_copied" not in r and [os.path.basename(f) for f in _tree(tmp_path / "b.files")].count("dapi.png") == 1
    from pyfigures.mcp_tools.content import _parse_channel_merge_script
    from pyfigures.mcp_tools.core import _child_text
    merge = _parse_channel_merge_script(_child_text(_panels(out)[0], "custom_loading_script"))
    assert merge and all("b.files" in f and os.path.isfile(f) for f in merge["files"])


# ── 6.3 smaller ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("change,kind", [
    (lambda p: M.set_image_property(p, [0], 0, "opacity", 0.3), "appearance_changed"),
    (lambda p: M.set_image_property(p, [0], 0, "border_size", 5), "appearance_changed"),
    (lambda p: M.set_scale_bar(p, [0], 0, bar_color="red"), "scale_bar_changed"),
    (lambda p: M.set_scale_bar(p, [0], 0, placement="top left"), "scale_bar_changed"),
    (lambda p: M.restyle_texts(p, "texts", color="red"), "label_style_changed"),
    (lambda p: M.edit_data_plot(p, [0], 1, ylabel="Volts"), "plot_changed"),
    (lambda p: M.set_figure_properties(p, page_background="black"), "page_changed"),
    (lambda p: None, None)])
def test_diff_sees_plots_opacity_borders_and_colours(tmp_path, change, kind):
    p = _fig(tmp_path, 1)
    M.add_annotation(p, [0], 0, "WT")
    M.set_scale_bar(p, [0], 0, 50, px_to_unit=0.5)
    csv = tmp_path / "data.csv"
    csv.write_text("g,v\n" + "\n".join(f"{g},{v}" for g in "AB" for v in (1, 2, 3, 4)), encoding="utf-8")
    M.add_data_plot(p, [0], str(csv), kind="bar")
    q = str(tmp_path / "g.pyf")
    shutil.copy(p, q)
    change(q)
    found = json.loads(M.diff_figures(p, q))["changes_by_type"]
    assert kind in found if kind else not found, found


def test_auto_bar_colour_recolours_a_text_saved_by_the_window(tmp_path):
    p = _fig(tmp_path, 1, level=235)
    M.set_scale_bar(p, [0], 0, 50, bar_color="white", label_color="white", px_to_unit=1.5)
    tree = ET.parse(p)
    bar = next(tree.getroot().iter("ScaleBar"))
    bar.find("legend").text = ('<html><body><p style=" -qt-block-indent:0;"><span style=" background-color:#ffffff; '
                               'color:#ffffff;">50 µm</span></p></body></html>')
    tree.write(p, encoding="utf-8")
    M.set_scale_bar(p, [0], 0, bar_color="auto")
    text = next(ET.parse(p).getroot().iter("ScaleBar")).findtext("legend")
    assert " color:#000000" in text and "background-color:#ffffff" in text


def test_illustrator_script_with_an_apostrophe_in_its_name(tmp_path):
    from pyfigures.gui.editable_export import write_jsx
    path = str(tmp_path / "fig d'aile.jsx")
    write_jsx({"width": 10, "height": 10, "items": []}, path)
    text = open(path, encoding="utf-8-sig").read()
    assert """here.fsName + '/' + "fig d'aile_assets" + '/';""" in text


def test_recipe_grid_counts_the_rotation(tmp_path):
    from pyfigures.mcp_tools.core import _visible_size
    from pyfigures.recipe import build_figure_from_recipe
    for i in range(3):
        _png(tmp_path / f"i{i}.png", seed=i)
    _png(tmp_path / "up.png", 200, 300)
    panels = {k: {"image": f"i{i}.png", "rotate": 90} for i, k in enumerate("abc")}
    (tmp_path / "r.json").write_text(json.dumps({"output": "f.pyf", "layout": "[a,b/c,d]", "letter_panels": False,
                                                 "panels": {**panels, "d": "up.png"}}), encoding="utf-8")
    build_figure_from_recipe(str(tmp_path / "r.json"))
    assert [_visible_size(e) for e in _panels(str(tmp_path / "f.pyf"))] == [(200, 300)] * 4      # nothing cut


def test_no_image_goes_into_a_label_row(tmp_path):
    p = _fig(tmp_path)
    M.add_label_row(p, [0], ["WT", "KO"])
    before = open(p, "rb").read()
    for r in (M.clone_image(p, [1], 0, [0]), M.stack_with_image(p, [1], 0, [0], 0), M.stack_with_image(p, [0], 0, [1], 0)):
        assert r.startswith("ERROR") and "label-row" in r, r
    assert open(p, "rb").read() == before


def test_a_failed_zoom_callout_changes_nothing(tmp_path, monkeypatch):
    p = _fig(tmp_path, 1)
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    before = open(p, "rb").read()
    for connectors in (0, 2):
        r = M.add_zoom_callout(p, [0], 0, 10, 10, 50, 50, 300, 200, connectors=connectors,
                               inset_filename=str(tmp_path / "notes.txt"))
        assert r.startswith("ERROR") and open(p, "rb").read() == before
    from pyfigures.mcp_tools import overlays
    monkeypatch.setattr(overlays, "connect_roi_to_inset", lambda *a, **k: "ERROR: no.")
    assert M.add_zoom_callout(p, [0], 0, 10, 10, 50, 50, 300, 200).startswith("ERROR")
    assert open(p, "rb").read() == before


def test_image_search_does_not_keep_an_old_vector(tmp_path):
    from pyfigures import image_search as S

    class Embedder:
        model_id, vision_id, fail = "fake", "", False

        def embed(self, texts):
            if self.fail:
                raise RuntimeError("offline")
            return [[float(len(x)), 1.0] for x in texts]
    e = Embedder()
    folder = str(tmp_path / "pics")
    _png(tmp_path / "pics" / "a.png", 60, 40)
    S.index_folder(folder, "off", embedder=e)
    _png(tmp_path / "pics" / "a.png", 1200, 900)
    e.fail = True
    with pytest.raises(S.ImageSearchUnavailable):
        S.index_folder(folder, "off", embedder=e)
    assert "60 x 40" in S.Index.load(folder).entries["a.png"]["text"]               # still found as before
    e.fail = False
    assert S.index_folder(folder, "off", embedder=e)["updated"] == 1
    index = S.Index.load(folder)
    v = index.vectors["a.png"]
    assert v[0] / v[1] == pytest.approx(len(index.entries["a.png"]["text"]), rel=1e-3)


@pytest.mark.parametrize("name,value", [
    ("LUTs", "['GREN']"), ("stroke", "abc"), ("placement", "somewhere"), ("dimensions", "junk"),
    ("serie_to_open", "abc"), ("projection_z_start", "x"), ("px_to_unit_conversion_factor", -3),
    ("projection", "sideways"), ("isText", "True"), ("flip_h", "maybe")])
def test_set_image_property_refuses_nonsense(tmp_path, name, value):
    p = _fig(tmp_path, 1)
    before = open(p, "rb").read()
    assert M.set_image_property(p, [0], 0, name, value).startswith("ERROR") and open(p, "rb").read() == before


@pytest.mark.parametrize("name,value,stored", [
    ("LUTs", "GREEN", "['GREEN']"), ("LUTs", "['green']", "['GREEN']"), ("LUTs", "None", "None"),
    ("projection", "mean", '""avg""'), ("projection", "max", '""max""'), ("flip_h", True, "True"),
    ("dimensions", "{'order': 'thw', 'values': [1]}", "{'order': 'thw', 'values': [1]}")])
def test_set_image_property_still_takes_good_values(tmp_path, name, value, stored):
    p = _fig(tmp_path, 1)
    assert not M.set_image_property(p, [0], 0, name, value).startswith("ERROR")
    assert _panels(p)[0].findtext(name) == stored
