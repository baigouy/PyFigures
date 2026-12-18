"""A procedure run (MCP run_procedure, the command line, a recipe's procedure:)
that stops at a failed step must not save the half-edited figure over its
source file (review 2026-12-17: it saved in place even after the failure).
No model is called: the steps are run by a stand-in runner.

Run with PYTEST_QT_API=pyqt6.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

from pyfigures.assistant import chat_replay as R  # noqa: E402

MARK = "<!-- untouched source -->"   # an XML comment: any re-save drops it


@pytest.fixture
def source(tmp_path):
    from pyfigures import mcp_server as M
    pyf = str(tmp_path / "fig.pyf")
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X")
    with open(pyf, "a", encoding="utf-8") as f:
        f.write(MARK)
    return pyf


@pytest.fixture
def fake_runner(monkeypatch):
    """'ok' steps succeed, 'boom' steps raise; nothing reaches a model."""
    ran = []

    def run(self, step):
        ran.append(step.tool)
        if step.tool == "boom":
            raise ValueError("ERROR: this step failed")
        return "done"
    monkeypatch.setattr(R.Runner, "run", run)
    return ran


def _steps(*tools):
    return [R.Step(request="", turn=1, tool=t) for t in tools]


def _text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_a_stopped_run_saves_nothing(qapp, source, fake_runner, monkeypatch):
    runtime_before = os.environ.get("PYFIGURES_LIVE_RUNTIME")
    result = R.run_procedure_on_file(_steps("ok", "boom", "ok"), source)
    assert fake_runner == ["ok", "boom"]                      # stopped at the failure
    assert result["saved"] is False and result["output"] is None
    assert result["failed"] and result["failed"][0][0] == 2
    assert MARK in _text(source), "the source figure was overwritten"
    assert os.environ.get("PYFIGURES_LIVE_RUNTIME") == runtime_before


def test_keep_going_runs_every_step_and_saves(qapp, source, fake_runner, tmp_path):
    out = str(tmp_path / "out.pyf")
    result = R.run_procedure_on_file(_steps("ok", "boom", "ok"), source, out, stop_on_error=False)
    assert fake_runner == ["ok", "boom", "ok"]
    assert result["saved"] is True and result["output"] == out and os.path.isfile(out)
    assert MARK in _text(source)


def test_a_successful_run_saves_in_place(qapp, source, fake_runner):
    result = R.run_procedure_on_file(_steps("ok", "ok"), source)
    assert result["saved"] is True and result["output"] == source
    assert MARK not in _text(source)                           # written again


def test_the_temporary_runtime_folder_is_removed(qapp, source, fake_runner, monkeypatch):
    import tempfile
    made = []
    real = tempfile.mkdtemp

    def mkdtemp(*a, **k):
        made.append(real(*a, **k))
        return made[-1]
    monkeypatch.setattr(tempfile, "mkdtemp", mkdtemp)
    R.run_procedure_on_file(_steps("ok"), source)
    runtime = [d for d in made if "pyfigures_procedure_" in d]
    assert runtime and not os.path.exists(runtime[0])


def test_the_mcp_tool_says_nothing_was_saved(qapp, source, fake_runner, tmp_path):
    from pyfigures.mcp_tools import workflow as W
    proc = str(tmp_path / "steps.json")
    R.save_procedure(_steps("ok", "boom"), proc)
    text = W.run_procedure(proc, source)
    assert text.startswith("ERROR") and "nothing was saved" in text and "step 2" in text
    assert MARK in _text(source)
