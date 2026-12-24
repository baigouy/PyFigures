"""Found while mistral-5-nano built a figure in the chat (2026-12-24): plain RGB images were
reported without colours, and a grey GIF as red + green + blue, so "magenta instead of red
in every red/green panel" changed the wrong ones; a plot edit lost its letter's bold; the
rulers were invisible on the canvas. No model is called.

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import json
import os
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")


class _Img(np.ndarray):
    pass


def _panel(array, dims, luts=None, file_luts=None):
    img = np.asarray(array).view(_Img)
    img.metadata = {"dimensions": dims, **({"LUTs": file_luts} if file_luts else {})}
    return SimpleNamespace(img=img, LUTs=luts, channels=None)


def test_plain_rgb_images_are_red_green_blue():
    from pyfigures.assistant.session import channel_colours
    rng = np.random.default_rng(1)
    rgb = rng.integers(0, 255, (40, 50, 3), np.uint8)
    assert channel_colours(_panel(rgb, "hwc")) == ["RED", "GREEN", "BLUE"]
    assert channel_colours(_panel(rng.integers(0, 255, (5, 40, 50, 2), np.uint8), "dhwc")) == ["RED", "GREEN"]
    assert channel_colours(_panel(rgb, "hwc", luts=["MAGENTA", None, None])) == ["MAGENTA", "GREEN", "BLUE"]
    assert channel_colours(_panel(rgb[..., 0], "hw")) is None


def test_a_grey_picture_stored_as_rgb_has_no_red():
    from pyfigures.assistant.session import channel_colours
    grey = np.repeat(np.random.default_rng(2).integers(0, 255, (40, 50, 1), np.uint8), 3, axis=2)
    assert channel_colours(_panel(grey, "hwc", file_luts=["RED", "GREEN", "BLUE"])) is None
    assert channel_colours(_panel(grey, "hwc", luts=["MAGENTA", None, None]))[0] == "MAGENTA"    # one set by hand


def _figure(second_script, policy=True, second_letter="b", moved=False):
    pol = '<live_letter_policy>""{"bold": true}""</live_letter_policy>' if policy else ""

    def image(name, script, letter, extra):
        return (f'<Image2D><filename>"{name}"</filename><custom_loading_script>{script}</custom_loading_script>'
                f'<annotations><TAText2D><text>{letter}</text><is_letter>True</is_letter></TAText2D></annotations>'
                f'{extra}</Image2D>')
    a, b = image("a.tif", "None", "a", ""), image("None", second_script, second_letter, pol)
    rows = f"<Group><content>{b}{a}</content></Group><Group><content/></Group>" if moved else \
        f"<Group><content>{a}{b}</content></Group>"
    return f"<list>{rows}</list>".encode()


@pytest.mark.parametrize("after,kept", [
    (dict(second_script="plot(kind=2)"), True),                             # the plot was edited
    (dict(second_script="plot(kind=1)"), True),                             # untouched
    (dict(second_script="plot(kind=2)", second_letter="c"), False),         # another letter
    (dict(second_script="plot(kind=2)", moved=True), False),                # another layout: no guess
])
def test_an_edited_plot_keeps_its_letter_style(after, kept):
    from pyfigures.assistant.partner_gui import carry_policies
    out = carry_policies(_figure("plot(kind=1)"), _figure(policy=False, **after)).decode()
    assert ("live_letter_policy" in out) is kept
    if kept:
        assert json.loads(out.split("<live_letter_policy>")[1].split("</")[0].strip('"')) == {"bold": True}


@pytest.mark.parametrize("name", ["light", "dark", "warm"])
def test_the_rulers_read_on_the_checkerboard(qapp, monkeypatch, name):
    from batoolset.theme import contrast
    from pyfigures.gui import ezfig, theme
    monkeypatch.setattr(theme, "save_theme", lambda n: None)
    try:
        theme.apply_theme(name)
        colour = ezfig._ruler_colour().name()
        assert min(contrast(colour, c) for c in ezfig._CHECKER_GREYS) >= 3, colour
    finally:
        theme.apply_theme("light")
