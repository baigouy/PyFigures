"""The script review (shown before a dropped .py runs as a panel) missed renamed
imports and several risky calls, and its silence read as "safe" (review 2026-12-17).
It remains an aid, never a guard: the text now says what it cannot tell."""
from __future__ import annotations

import pytest

from pyfigures import script_safety as S


@pytest.mark.parametrize("code,what", [
    ("from os import system\nsystem('calc')", "runs a shell command"),
    ("import os as o\no.system('calc')", "runs a shell command"),
    ("from subprocess import Popen as P\nP(['x'])", "starts a program"),
    ("import os\nos.startfile('x.exe')", "opens a file or program"),
    ("import importlib\nm = importlib.import_module('os')", "imports a module by name"),
    ("import os\ngetattr(os, 'sys' + 'tem')('x')", "reaches a function by its name"),
    ("import shutil as sh\nsh.rmtree('/')", "deletes a folder"),
])
def test_renamed_and_indirect_calls_are_reported(code, what):
    found = [w for _n, w, _t in S.review(code)["risky"]]
    assert any(what in w for w in found), found


def test_risky_modules_are_named():
    found = " ".join(w for _n, w, _t in S.review("import os\nimport shutil\nimport importlib")["risky"])
    assert "imports os" in found and "imports shutil" in found and "imports importlib" in found


def test_a_plain_plot_script_has_nothing_to_report():
    code = "import numpy as np\nimport matplotlib.pyplot as plt\nfig, ax = plt.subplots()\nself.img = fig"
    info = S.review(code)
    assert info["risky"] == [] and info["sets_image"]
    text = S.warning_text("plot.py", info)
    assert "Nothing obvious found." in text and S.LIMITS in text


def test_the_warning_always_says_its_limits():
    assert S.LIMITS in S.warning_text("x.py", S.review("import os\nos.system('x')\nself.img = 1"))
