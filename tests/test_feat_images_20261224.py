"""Same physical scale, time stamps, blot labels: measured on the exported picture.

The scale tests photograph the same pattern (a dot every 10 µm) at several pixel sizes and
measure, in the PNG the user gets, how many pixels separate the dots of each panel.
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from pyfigures import mcp_server as M  # noqa: E402

DPI = 300
PITCH = 10.0        # µm between two dots


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _dots(path, w, h, um, theta=0.0, calibrated=True):
    """A dot every 10 µm at *um* per pixel, level once the panel is turned by *theta*."""
    import tifffile
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    a = np.radians(theta)
    dx, dy = xx + .5 - w / 2, yy + .5 - h / 2
    x, y = (dx * np.cos(a) - dy * np.sin(a)) * um, (dx * np.sin(a) + dy * np.cos(a)) * um
    d2 = (x - PITCH * np.round(x / PITCH)) ** 2 + (y - PITCH * np.round(y / PITCH)) ** 2
    img = (15 + 235 * np.exp(-d2 / 2 / 1.2 ** 2)).astype(np.uint8)
    calibration = dict(imagej=True, resolution=(1 / um, 1 / um), metadata={"unit": "um"}) if calibrated else {}
    tifffile.imwrite(str(path), img, **calibration)
    return str(path)


def _figure(tmp_path, rows, name="f.pyf"):
    """rows = [[(w, h, um, theta, crop dict), ...], ...] -> .pyf; panels lettered A, B, C..."""
    pyf = str(tmp_path / name)
    M.create_figure(pyf, num_groups=len(rows))
    letter = ord("A")
    for g, row in enumerate(rows):
        for i, (w, h, um, theta, crop) in enumerate(row):
            f = _dots(tmp_path / f"{chr(letter)}.tif", w, h, um, theta)
            assert not M.add_image(pyf, [g], f, label=chr(letter)).startswith("ERROR")
            if theta or crop:
                out = M.transform_image(pyf, [g], i, rotation=theta or None,
                                        **{f"crop_{k}": v for k, v in crop.items()})
                assert not out.startswith("ERROR"), out
            letter += 1
    return pyf


def _export(pyf, tmp_path, name="out.png"):
    from PIL import Image
    png = str(tmp_path / name)
    out = M.export_figure(pyf, png, DPI)
    assert not out.startswith("ERROR"), out
    return np.asarray(Image.open(png).convert("RGB")).astype(float)


def _panel_boxes(pyf):
    """{letter: (x0, y0, x1, y1)} on the exported picture, in pixels."""
    from pyfigures.gui.pfgui import EZFIG_GUI
    EZFIG_GUI.show_tips = lambda self: None
    g = EZFIG_GUI(headless=True)
    try:
        g.reload_state(pyf, append=False)
        canvas = g.paint.EZFIG_panel
        canvas.prepare_export()
        canvas.update_size()
        bounds, k, out = canvas.updateBounds(), DPI / 72, {}

        def walk(items):
            for s in items:
                if hasattr(s, "content"):
                    walk(s.content)
                elif not s.isText:
                    letter = next((a.getPlainText().strip() for a in s.annotations or [] if getattr(a, "is_letter", 0)),
                                  os.path.basename(str(s.filename))[:1])
                    r = s.getRect(all=True)
                    out[letter] = tuple(k * v for v in (r.left() - bounds.x(), r.top() - bounds.y(),
                                                        r.right() - bounds.x(), r.bottom() - bounds.y()))
        walk(canvas.shapes_to_draw)
        return out
    finally:
        g._dirty = False
        g.hide()


def _pitch(picture, box, axis):
    """Exported pixels between two dots along *axis*, fitted over the whole panel."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    view = picture[y0 + 2:y1 - 2, x0 + 2:x1 - 2].mean(axis=2)
    profile = view.mean(axis=0 if axis == "x" else 1)
    n = len(profile)
    profile = (profile - profile.mean()) * np.hanning(n)
    pad = 1 << 18                                              # finely sampled spectrum
    power = np.abs(np.fft.rfft(profile, pad))
    lo = int(pad / 320)                                        # no pitch above 320 px here
    peak = lo + int(np.argmax(power[lo:pad // 8]))
    return pad / peak


def _um_per_mm(picture, box):
    """(along x, along y), from the exported pixels only."""
    return tuple(PITCH / (_pitch(picture, box, a) / DPI * 25.4) for a in "xy")


def _bold_free(pyf):
    return not any("font-weight:7" in (e.text or "") or "<b>" in (e.text or "")
                   for e in ET.parse(pyf).getroot().iter("text"))


ROWS = {
    # a row of three (one of them turned by 25 degrees and cropped), then a cropped panel alone
    "turned_and_cropped": [[(600, 400, 0.2, 0, {}), (500, 500, 0.5, 0, {}),
                            (640, 480, 0.35, 25, dict(left=150, right=150, top=150, bottom=150))],
                           [(800, 300, 0.4, 0, dict(left=101, top=17))]],
    "quarter_turn": [[(400, 300, 0.3, 90, {}), (420, 420, 0.31, 0, {})]],
    "off_centre_crop": [[(500, 500, 0.25, 0, dict(left=200, bottom=100)), (500, 400, 0.6, -10,
                                                                         dict(left=90, right=60, top=90, bottom=90))]],
}


# ---------------------------------------------------------------------------
# same physical scale
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("case", sorted(ROWS))
@pytest.mark.parametrize("method", ["crop", "resize"])
def test_exported_panels_have_one_scale(qapp, tmp_path, case, method):
    pyf = _figure(tmp_path, ROWS[case])
    before = _panel_boxes(pyf)
    out = M.match_physical_scale(pyf, method=method)
    assert out.startswith("Same scale"), out
    stated = float(out.split("shows ")[1].split(" µm")[0])
    picture, boxes = _export(pyf, tmp_path), _panel_boxes(pyf)
    for letter, box in boxes.items():
        for along in _um_per_mm(picture, box):
            assert along == pytest.approx(stated, rel=0.01), (letter, along, stated)
    if method == "crop":                     # every panel kept its place and size
        for letter, box in boxes.items():
            assert np.allclose(box, before[letter], atol=0.01 * picture.shape[1]), letter
    # asked again: nothing more is cut
    text = open(pyf, encoding="utf-8").read()
    assert M.match_physical_scale(pyf, method=method).startswith("Already")
    assert open(pyf, encoding="utf-8").read() == text


def test_the_crop_is_centred_and_explained(tmp_path):
    pyf = _figure(tmp_path, [[(400, 400, 0.2, 0, {}), (400, 400, 0.4, 0, dict(left=100))]])
    M.transform_image(pyf, [0], 1, crop_bottom=100)            # shows x 100-400, y 0-300
    out = M.match_physical_scale(pyf)
    assert "panel A (A.tif): not cropped" in out and "panel B (B.tif): cropped, centred, from 300 x 300 to" in out
    b = list(ET.parse(pyf).getroot().iter("Image2D"))[1]
    left, right, top, bottom = (int(b.findtext(f"crop_{s}")) for s in ("left", "right", "top", "bottom"))
    assert abs((left + 400 - right) / 2 - 250) <= 1 and abs((top + 400 - bottom) / 2 - 150) <= 1
    assert abs((400 - left - right) - 200) <= 1               # 400 px x 0.2 µm = 200 px x 0.4 µm
    assert b.findtext("px_to_unit_conversion_factor") in (None, "0", "0.4")       # never touched


def test_resize_loses_nothing_when_rows_differ(qapp, tmp_path):
    pyf = _figure(tmp_path, [[(400, 200, 0.2, 0, {})], [(400, 200, 0.5, 0, {})]])
    out = M.match_physical_scale(pyf, method="resize")
    assert out.count("not cropped") == 2, out
    boxes = _panel_boxes(pyf)
    width = {k: b[2] - b[0] for k, b in boxes.items()}
    assert width["A"] / width["B"] == pytest.approx(0.4, rel=1e-3)
    picture = _export(pyf, tmp_path)
    assert _um_per_mm(picture, boxes["A"])[0] == pytest.approx(_um_per_mm(picture, boxes["B"])[0], rel=0.01)


def test_a_scale_asked_for(qapp, tmp_path):
    pyf = _figure(tmp_path, [[(500, 500, 0.4, 0, {}), (500, 500, 0.5, 0, {})]])
    assert not M.match_physical_scale(pyf, um_per_mm=1.0).startswith("ERROR")
    picture, boxes = _export(pyf, tmp_path), _panel_boxes(pyf)
    for box in boxes.values():
        assert _um_per_mm(picture, box)[0] == pytest.approx(1.0, rel=0.01)
    text = open(pyf, encoding="utf-8").read()
    out = M.match_physical_scale(pyf, um_per_mm=50.0)          # would need more image than there is
    assert out.startswith("ERROR") and "Nothing was changed" in out and "resize" in out
    assert open(pyf, encoding="utf-8").read() == text


def test_nested_rows_and_columns_and_gaps(qapp, tmp_path):
    pyf = _figure(tmp_path, [[(400, 400, 0.8, 0, {})], [(400, 300, 0.8, 0, {}), (400, 300, 1.0, 0, {})]])
    M.set_spacing(pyf, [1], 14)
    assert not M.add_group(pyf, orientation="Y", parent_group_path=[1]).startswith("ERROR")
    for name, um in (("D", 0.4), ("E", 0.48)):
        assert not M.add_image(pyf, [1, 0], _dots(tmp_path / f"{name}.tif", 1100, 950, um), label=name).startswith("ERROR")
    assert not M.match_physical_scale(pyf).startswith("ERROR")
    picture, boxes = _export(pyf, tmp_path), _panel_boxes(pyf)
    scales = [_um_per_mm(picture, b)[0] for b in boxes.values()]
    assert len(scales) == 5 and max(scales) / min(scales) < 1.015, scales


def test_letters_beside_the_rows_are_counted(qapp, tmp_path):
    """Row letters take their room from the rows: the scale said is the one printed."""
    pyf = _figure(tmp_path, [[(500, 400, 0.2, 0, {})], [(500, 400, 0.3, 0, {}), (500, 400, 0.5, 0, {})]])
    assert not M.set_panel_letter_layout(pyf, "row").startswith("ERROR")
    out = M.match_physical_scale(pyf)
    stated = float(out.split("shows ")[1].split(" µm")[0])
    from pyfigures.same_scale import _Layout
    assert _Layout(ET.parse(pyf).getroot()).margin > 0
    picture, boxes = _export(pyf, tmp_path), _panel_boxes(pyf)
    for letter, box in boxes.items():
        assert _um_per_mm(picture, box)[0] == pytest.approx(stated, rel=0.01), letter


def test_loose_images_on_the_canvas(tmp_path):
    pyf = str(tmp_path / "c.pyf")
    M.create_figure(pyf, mode="canvas")
    for i, um in enumerate((0.2, 0.5)):
        M.add_image(pyf, [], _dots(tmp_path / f"{i}.tif", 200, 200, um))
    out = M.match_physical_scale(pyf)
    assert out.startswith("Same scale"), out
    imgs = list(ET.parse(pyf).getroot().iter("Image2D"))
    scales = [float(i.findtext("scale")) * um for i, um in zip(imgs, (0.2, 0.5))]
    assert scales[0] == pytest.approx(scales[1], rel=1e-9)


def test_uncalibrated_panels_are_refused_by_name(tmp_path):
    pyf = _figure(tmp_path, [[(300, 300, 0.2, 0, {}), (300, 300, 0.5, 0, {})]])
    M.add_image(pyf, [0], _dots(tmp_path / "plain.tif", 300, 300, 0.3, calibrated=False), label="C")
    text = open(pyf, encoding="utf-8").read()
    out = M.match_physical_scale(pyf, panels=["A", "C"])
    assert out.startswith("ERROR") and "panel C (plain.tif)" in out and "Nothing was changed" in out, out
    assert "panel A" not in out and open(pyf, encoding="utf-8").read() == text
    out = M.match_physical_scale(pyf)                          # all: it is left out, and said
    assert out.startswith("Same scale") and "Left out: panel C (plain.tif)" in out, out
    c = list(ET.parse(pyf).getroot().iter("Image2D"))[2]
    assert c.findtext("crop_left") in (None, "0", "0.0")
    for bad in (dict(panels=["Z"]), dict(panels=[]), dict(method="stretch"), dict(um_per_mm=-1)):
        assert M.match_physical_scale(pyf, **bad).startswith("ERROR"), bad


def test_a_sliver_is_refused(tmp_path):
    pyf = _figure(tmp_path, [[(400, 400, 0.02, 0, {}), (400, 400, 2.0, 0, {})]])
    text = open(pyf, encoding="utf-8").read()
    out = M.match_physical_scale(pyf)
    assert out.startswith("ERROR") and "would keep only" in out, out
    assert open(pyf, encoding="utf-8").read() == text


def test_what_leaves_the_view_is_said(tmp_path):
    pyf = _figure(tmp_path, [[(400, 400, 0.2, 0, {}), (400, 400, 0.6, 0, {})]])
    M.add_arrow(pyf, [0], 1, 20, 20, "bottom right")
    M.add_arrow(pyf, [0], 1, 200, 200, "bottom right")
    M.set_scale_bar(pyf, [0], 1, 100)
    out = M.match_physical_scale(pyf)
    assert "panel B (B.tif): 1 drawing(s)" in out and "scale bar is longer" in out, out


# ---------------------------------------------------------------------------
# time stamps
# ---------------------------------------------------------------------------
def _movie(path, n=8, interval=150.0, unit="sec", level=20, spot=60):
    import tifffile
    stack = np.stack([np.full((60, 80), level, np.uint8) for i in range(n)])
    stack[:, 20:40, 30:50] = spot
    meta = {"axes": "TYX"}
    if interval:
        meta.update(finterval=interval, tunit=unit)
    tifffile.imwrite(str(path), stack, imagej=True, metadata=meta)
    return str(path)


def _show(pyf, group, image, frame):
    out = M.set_image_property(pyf, group, image, "dimensions", str({"order": "thw", "values": [frame]}))
    assert not out.startswith("ERROR"), out


def _texts(pyf, index=0):
    img = list(ET.parse(pyf).getroot().iter("Image2D"))[index]
    from pyfigures.mcp_tools.core import _child_text, _label_plain_text
    return [(_label_plain_text(_child_text(t, "text")), str(_child_text(t, "placement")).strip('"'))
            for t in img.findall("annotations/TAText2D")]


def _time_figure(tmp_path, frames=(0, 2, 5), **movie):
    pyf = str(tmp_path / "t.pyf")
    M.create_figure(pyf, num_groups=1)
    path = _movie(tmp_path / "movie.tif", **movie)
    for i, f in enumerate(frames):
        M.add_image(pyf, [0], path)
        _show(pyf, [0], i, f)
    return pyf


def test_stamps_from_the_file_and_converted(tmp_path):
    pyf = _time_figure(tmp_path)
    out = M.add_time_stamps(pyf)
    assert "0 s" in out and "300 s" in out and "750 s" in out, out
    M.add_time_stamps(pyf, unit="min", start=-5, corner="bottom left")
    assert [_texts(pyf, i) for i in range(3)] == [[("−5.0 min", "bottom left")], [("0.0 min", "bottom left")],
                                                  [("7.5 min", "bottom left")]]      # replaced, not doubled
    assert _bold_free(pyf)


def test_an_interval_given_and_zero_frame(tmp_path):
    pyf = _time_figure(tmp_path, interval=None)
    out = M.add_time_stamps(pyf)
    assert out.startswith("ERROR") and "movie.tif" in out and "Nothing was changed" in out, out
    assert M.add_time_stamps(pyf, interval=5).startswith("ERROR")            # 5 what?
    assert M.add_time_stamps(pyf, interval=5, unit="day").startswith("ERROR")
    M.add_time_stamps(pyf, panels=["#2", [0, 2]], interval=5, unit="minutes", time_zero=2)
    assert [_texts(pyf, i) for i in range(3)] == [[], [("0 min", "top right")], [("15 min", "top right")]]


def test_long_times_keep_their_digits(tmp_path):
    pyf = _time_figure(tmp_path, frames=(41,), n=50, interval=2.5, unit="min")
    M.add_time_stamps(pyf)
    assert _texts(pyf)[0][0] == "102.5 min"


def test_what_has_no_time_is_refused(tmp_path):
    pyf = _time_figure(tmp_path, frames=(1,))
    M.add_image(pyf, [0], _dots(tmp_path / "still.tif", 60, 60, 0.2), label="S")
    assert M.add_time_stamps(pyf, panels=["S"]).startswith("ERROR: panel S (still.tif)")
    M.set_image_property(pyf, [0], 0, "projection", "max")                   # all the times at once
    out = M.add_time_stamps(pyf)
    assert out.startswith("ERROR") and "no panel shows a time-lapse" in out, out


def test_montage_stamps_are_replaced(tmp_path):
    pyf = str(tmp_path / "m.pyf")
    M.create_figure(pyf, num_groups=1)
    M.add_stack_montage(pyf, _movie(tmp_path / "movie.tif"), frames=[0, 4])
    M.add_time_stamps(pyf, unit="min", corner="bottom right")
    n = len(list(ET.parse(pyf).getroot().iter("Image2D")))
    assert [_texts(pyf, i) for i in range(n)][-2:] == [[("0 min", "bottom right")], [("10 min", "bottom right")]]


def test_auto_colour_reads_on_the_image(qapp, tmp_path):
    from pyfigures.mcp_tools.core import _child_text
    pyf = _time_figure(tmp_path, frames=(0,), level=15, spot=230)
    M.create_figure(str(tmp_path / "b.pyf"), num_groups=1)
    bright = str(tmp_path / "b.pyf")
    M.add_image(bright, [0], _movie(tmp_path / "bright.tif", level=230, spot=15))
    for figure, colour in ((pyf, "#ffffff"), (bright, "#000000")):
        M.add_time_stamps(figure)
        ta = next(ET.parse(figure).getroot().iter("TAText2D"))
        assert colour in _child_text(ta, "text").lower()


def _open(qapp, pyf):
    from pyfigures.gui.pfgui import EZFIG_GUI
    EZFIG_GUI.show_tips = lambda self: None
    import gui_e2e_harness as H
    g = EZFIG_GUI()
    H.load(qapp, g, pyf)
    return g


def _close(g):
    g._dirty = False
    g.hide()


def test_the_stamp_follows_the_frame_shown(qapp, tmp_path):
    """Another frame chosen, and every image of an exported movie."""
    from qtpy.QtGui import QImage, QPainter
    pyf = _time_figure(tmp_path, frames=(2,))
    M.add_time_stamps(pyf, unit="min", color="yellow", font_pt=11)
    g = _open(qapp, pyf)
    try:
        canvas = g.paint.EZFIG_panel
        panel = canvas.shapes_to_draw[0].content[0]
        stamp = panel.annotations[0]

        def paint():
            image = QImage(400, 400, QImage.Format.Format_ARGB32)
            painter = QPainter(image)
            panel.draw(painter)
            painter.end()
            return stamp.getPlainText()
        assert paint() == "5 min"
        canvas._show_stack_frame(panel, "thw", 6)             # what the movie export does
        assert paint() == "15 min"
        canvas._show_stack_frame(panel, "thw", 3)
        assert paint() == "7.5 min"
        html = stamp.getHtmlText().lower()
        assert "#ffff00" in html and "11pt" in html           # its look stays
        stamp.setText("drug added")                           # the user's own words are not overwritten
        canvas._show_stack_frame(panel, "thw", 1)
        assert paint() == "drug added"
    finally:
        _close(g)


# ---------------------------------------------------------------------------
# blot labels
# ---------------------------------------------------------------------------
LANES = [150 + 90 * i for i in range(5)]
BANDS = {"70": 215, "35": 380}


def _blot(path, tilt=0.0):
    """Dark bands on a light ground; *tilt*: the photograph is off by that many degrees."""
    from PIL import Image
    yy, xx = np.mgrid[0:460, 0:700]
    img = np.full((460, 700), 235.0)
    for x in LANES:
        for y in BANDS.values():
            img -= 200 * np.exp(-((xx - x) / 26.0) ** 8 - ((yy - y) / 7.0) ** 2)
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    if tilt:
        im = im.rotate(tilt, expand=True, fillcolor=235, resample=Image.Resampling.BICUBIC)
    im.save(str(path))
    return str(path)


def _red(picture):
    return (picture[..., 0] > 150) & (picture[..., 1] < 110) & (picture[..., 2] < 110)


@pytest.mark.parametrize("tilt", [0.0, 6.0])
def test_names_and_ticks_land_on_lanes_and_bands(qapp, tmp_path, tilt):
    """Measured on the export: each name is centred over its lane, each tick level with its
    band, also on a panel turned to straighten the blot, and cropped."""
    from pyfigures.panel_view import View
    pyf = str(tmp_path / "b.pyf")
    M.create_figure(pyf, num_groups=1)
    M.add_image(pyf, [0], _blot(tmp_path / "blot.png", tilt))
    crop = 50 if tilt else 10
    M.transform_image(pyf, [0], 0, rotation=tilt or None, crop_left=crop, crop_right=crop, crop_top=crop, crop_bottom=crop)
    view = View.of(next(ET.parse(pyf).getroot().iter("Image2D")))
    ox, oy = (view.full_w - 700) / 2, (view.full_h - 460) / 2       # the blot inside the turned picture
    out = M.add_blot_labels(pyf, [0], 0, ["HHHH"] * 5, first_x=LANES[0] + ox, last_x=LANES[-1] + ox, lane_y=170 + oy,
                            angle=0, markers=[[k, y + oy] for k, y in BANDS.items()], color="red", marker_title="")
    assert not out.startswith("ERROR"), out
    picture = _export(pyf, tmp_path)
    k = picture.shape[1] / (view.right - view.left)                 # exported pixels per image pixel
    red = _red(picture)

    def px(x, y):
        return (x + ox - view.left) * k, (y + oy - view.top) * k
    for x in LANES:
        cx, y1 = px(x, 170)
        y0 = px(x, 130)[1]
        half = 40 * k
        ys, xs = np.nonzero(red[int(y0):int(y1) + 2, int(cx - half):int(cx + half)])
        assert len(xs) and (xs.min() + xs.max()) / 2 == pytest.approx(half, abs=2.5 * k), x
        # level on the page: the left half of the row of H is as high as the right half
        left, right = ys[xs < half - 5], ys[xs > half + 5]
        assert abs(int(left.min()) - int(right.min())) <= 2 and abs(int(left.max()) - int(right.max())) <= 2
    for y in BANDS.values():                                        # the ticks: the longest red runs at the left
        cy = px(0, y)[1]
        rows = red[int(cy - 12 * k):int(cy + 12 * k), :int(px(LANES[0] - 40, 0)[0])]
        tick = np.nonzero(rows.sum(axis=1) > 0.9 * 5 * DPI / 72 + 3)[0]
        assert len(tick) and tick.mean() + int(cy - 12 * k) == pytest.approx(cy, abs=1.5 * k), y


def test_slanted_names_stay_slanted(qapp, tmp_path):
    """Kept by save, open, undo and export (the angle of a text was lost on opening)."""
    pyf = str(tmp_path / "s.pyf")
    M.create_figure(pyf, num_groups=1)
    M.add_image(pyf, [0], _blot(tmp_path / "blot.png"))
    out = M.add_blot_labels(pyf, [0], 0, ["Mmmmmmmm"], first_x=300, lane_y=180, color="red")
    assert not out.startswith("ERROR"), out
    M.set_spacing(pyf, [0], 5)                                      # saved again through the layout engine
    ys, xs = np.nonzero(_red(_export(pyf, tmp_path)))
    slope = np.polyfit(xs, -ys, 1)[0]
    assert 0.8 < slope < 1.25                                       # rises to the right, about 45 degrees
    k = 512 * DPI / 72 / 700
    assert xs.min() / k == pytest.approx(300, abs=12) and ys.max() / k == pytest.approx(180, abs=6)
    assert _bold_free(pyf)


def test_labelling_again_replaces_and_the_rest_stays(tmp_path):
    pyf = str(tmp_path / "r.pyf")
    M.create_figure(pyf, num_groups=1)
    M.add_image(pyf, [0], _blot(tmp_path / "blot.png"), label="A")
    M.add_arrow(pyf, [0], 0, 300, 215)
    kw = dict(first_x=LANES[0], last_x=LANES[-1])
    M.add_blot_labels(pyf, [0], 0, ["a", "b", "", "d", "e"], markers=[["70", 215], [35, 380]], **kw)
    texts = [t for t, _ in _texts(pyf)]
    assert texts == ["A", "a", "b", "d", "e", "70", "35", "kDa"], texts
    out = M.add_blot_labels(pyf, [0], 0, ["WT", "KO <5%", "x", "y", "z"], **kw)
    assert "replaced" in out
    assert [t for t, _ in _texts(pyf)] == ["A", "70", "35", "kDa", "WT", "KO <5%", "x", "y", "z"]
    lines = list(ET.parse(pyf).getroot().iter("Line2D"))
    assert len(lines) == 3 and sum(l.findtext("arrow") == "True" for l in lines) == 1


def test_labels_that_would_not_show_are_refused(tmp_path):
    pyf = str(tmp_path / "x.pyf")
    M.create_figure(pyf, num_groups=1)
    M.add_image(pyf, [0], _blot(tmp_path / "blot.png"))
    text = open(pyf, encoding="utf-8").read()
    for bad in (dict(lanes=["a long name at the very edge"], first_x=690),          # cut at the right
                dict(lanes=["WT"], first_x=100, lane_y=5),                          # cut at the top
                dict(lanes=["a", "b"], first_x=100), dict(lanes=["a", "b"], lane_x=[1]), dict(),
                dict(lanes=["a"], first_x=100, angle=120), dict(markers=[["70", 900]]),
                dict(markers=[["70"]]), dict(lanes=["a"], first_x=100, color="nocolour")):
        out = M.add_blot_labels(pyf, [0], 0, **bad)
        assert out.startswith("ERROR") and "othing was changed" in out, (bad, out)
    assert open(pyf, encoding="utf-8").read() == text
    out = M.add_blot_labels(pyf, [0], 0, ["much too long", "much too long"], lane_x=[300, 320], angle=0)
    assert "WARNING" in out and "touch" in out


# ---------------------------------------------------------------------------
# the window: dialog, undo, reopening
# ---------------------------------------------------------------------------
@pytest.fixture
def window(qapp, monkeypatch):
    from qtpy import QtWidgets
    from pyfigures.gui import image_tools
    shown, opened = [], []

    def start(pyf, fill):
        rounds = iter(fill if isinstance(fill, list) else [fill])

        def ask(_window, _title, _message, frame):
            step = next(rounds, None)
            if step is None:
                return False
            step(frame)
            return True
        monkeypatch.setattr(image_tools, "_ask", ask)
        g = _open(qapp, pyf)
        for kind in ("warning", "information"):      # (after loading: the harness puts the real ones back)
            monkeypatch.setattr(QtWidgets.QMessageBox, kind, staticmethod(lambda *a, **k: shown.append(a[-1])))
        monkeypatch.setattr(type(g), "_show_report", lambda self, title, text: shown.append(text))
        g._shown = shown
        opened.append(g)
        return g
    yield start
    for g in opened:
        _close(g)


def _crops(g):
    return [(p.crop_left, p.crop_right) for p in g.paint.EZFIG_panel.shapes_to_draw[0].content]


def test_same_scale_from_the_menu_undo_and_reopen(window, qapp, tmp_path):
    from pyfigures.gui import image_tools
    pyf = _figure(tmp_path, [[(300, 300, 0.2, 0, {}), (300, 300, 0.4, 0, {}), (300, 300, 0.8, 0, {})]])
    ticked = []
    g = window(pyf, lambda f: ticked.append(image_tools._ticked(f.findChildren(image_tools.QListWidget)[0])))
    row = g.paint.EZFIG_panel.shapes_to_draw[0].content
    g.paint.EZFIG_panel.selected_shape = [row[0], row[1]]
    image_tools.same_scale(g)
    assert ticked == [[[0, 0], [0, 1]]]                              # the two selected ones
    after = _crops(g)
    assert after[0] == (0, 0) and after[1] != (0, 0) and after[2] == (0, 0), after
    assert "cropped, centred" in g._shown[-1]
    saved = str(tmp_path / "saved.pyf")
    g._save_state_to_file(saved)
    g.undo()
    assert _crops(g) == [(0, 0)] * 3
    g.redo()
    assert _crops(g) == after
    g.reload_state(saved, append=False)
    assert _crops(g) == after


def test_time_stamps_from_the_menu(window, qapp, tmp_path):
    from pyfigures.gui import image_tools
    g = window(_time_figure(tmp_path), lambda f: f.findChildren(image_tools.QComboBox)[0].setCurrentText("min"))
    image_tools.time_stamps(g)
    panels = g.paint.EZFIG_panel.shapes_to_draw[0].content
    assert [p.annotations[0].getPlainText() for p in panels] == ["0.0 min", "5.0 min", "12.5 min"], g._shown
    g.undo()
    assert not any(p.annotations for p in g.paint.EZFIG_panel.shapes_to_draw[0].content)


def test_blot_dialog_asks_again_after_an_error(window, qapp, tmp_path):
    from qtpy.QtWidgets import QTableWidgetItem
    from pyfigures.gui import image_tools
    pyf = str(tmp_path / "w.pyf")
    M.create_figure(pyf, num_groups=1)
    M.add_image(pyf, [0], _blot(tmp_path / "blot.png"))
    seen = []

    def wrong(form):
        form.picture.regionChanged.emit(LANES[0], 150, LANES[-1] - LANES[0], 200)     # dragged on the picture
        form.names.setText("WT, KO, , rescue, si")
        form.markers.setItem(0, 0, QTableWidgetItem("70"))                            # no height yet

    def right(form):
        seen.append(form.names.text())
        form.markers.setCurrentCell(0, 0)
        form.picture.clicked.emit(20.0, 215.0)
    g = window(pyf, [wrong, right])
    g.paint.EZFIG_panel.selected_shape = g.paint.EZFIG_panel.shapes_to_draw[0].content[0]
    image_tools.blot_labels(g)
    assert any("70" in str(s) for s in g._shown) and seen == ["WT, KO, , rescue, si"]  # what was typed is kept
    annots = g.paint.EZFIG_panel.shapes_to_draw[0].content[0].annotations
    names = [a.getPlainText() for a in annots if hasattr(a, "getPlainText")]
    assert names == ["WT", "KO", "rescue", "si", "70", "kDa"], names
    assert [a.theta for a in annots if hasattr(a, "getPlainText")][:4] == [-45.0] * 4
    g.undo()
    assert not g.paint.EZFIG_panel.shapes_to_draw[0].content[0].annotations
    g.redo()
    texts = [a for a in g.paint.EZFIG_panel.shapes_to_draw[0].content[0].annotations if hasattr(a, "getPlainText")]
    assert [a.theta for a in texts][:4] == [-45.0] * 4


def test_the_chat_finds_the_tools():
    from pyfigures.assistant.categorized_mcp import category_for
    assert category_for("match_physical_scale") == "images"
    assert category_for("add_time_stamps") == category_for("add_blot_labels") == "annotations"
