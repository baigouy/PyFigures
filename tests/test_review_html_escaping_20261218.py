"""The review page's comment data sits inside <script type="application/json">: a
comment holding "</script><script>…" ended the block and ran as code when the
reviewed copy was opened, and cut the block so importing the comments failed.
A damaged or foreign file raised AttributeError / TypeError, not caught by the
GUI (review 2026-12-17)."""
from __future__ import annotations

import json
import re

import numpy as np
import pytest

from pyfigures.gui.review import html_export as H

EVIL = '</script><script>alert(1)</script><!-- & \u2028 >'


@pytest.fixture
def image(tmp_path):
    from PIL import Image
    p = tmp_path / "fig.png"
    Image.fromarray(np.zeros((8, 8, 3), np.uint8)).save(p)
    return str(p)


def _data_block(html):
    return re.search(r'<script id="pyfigures-review-data" type="application/json">(.*?)</script>',
                     html, re.S).group(1)


def test_a_comment_cannot_end_the_data_block(image, tmp_path):
    comments = [{"x": 0.5, "y": 0.5, "text": EVIL, "author": "<b>rev</b>", "ts": "t"},
                {"x": None, "y": None, "text": "general " + EVIL}]
    html = H.build_review_html(image, comments=comments)
    block = _data_block(html)
    assert "<" not in block and ">" not in block and "&" not in block
    data = json.loads(block)
    assert data["comments"][0]["text"] == EVIL and data["general"] == "general " + EVIL
    out = tmp_path / "review.html"
    out.write_text(html, encoding="utf-8")
    back = H.extract_comments(str(out))
    assert [c["text"] for c in back] == ["general " + EVIL, EVIL]


def test_the_page_escapes_what_it_saves_itself():
    """The reviewer's browser writes the block again on save (JSON.stringify):
    the page must escape it too. Checked as text: no JavaScript engine here."""
    html = H.build_review_html.__globals__["TEMPLATE"]
    assert "function safeJson(obj)" in html and "dataEl.textContent = safeJson(" in html
    # as the browser reads it: a regex replace with a \\u escape (backslash kept)
    assert ".replace(/</g, '\\\\u003c')" in html
    assert "dataEl.textContent = JSON.stringify(" not in html


@pytest.mark.parametrize("block", [
    '{"comments": [1, 2]}', '{"comments": "x"}', '{"comments": [{"x": "left", "text": "a"}]}',
    '[1]', '{not json'])
def test_damaged_review_data_is_a_clear_error(tmp_path, block):
    p = tmp_path / "r.html"
    p.write_text(f'<script id="pyfigures-review-data" type="application/json">{block}</script>',
                 encoding="utf-8")
    with pytest.raises(ValueError, match="damaged"):
        H.extract_comments(str(p))
