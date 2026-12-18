"""A recipe's Python runs only with the consent of the person building it
(review 2026-12-17): the recipe's own 'allow_scripts: true' granted it, its
'where' row filters reached pandas' query (which runs calls), and a procedure's
code steps ran too. Consent is asked once, or remembered for that exact recipe,
so building it again does not ask (user: security, but not painful)."""
from __future__ import annotations

import json
import os

import numpy as np
import pytest
import yaml

from pyfigures import recipe as R


def _script(marker):
    return ("import numpy as np\n"
            f"open({str(marker)!r}, 'w').close()\n"
            "self.img = np.zeros((20, 30), np.uint8)\n")


@pytest.fixture
def scripted(tmp_path):
    marker = tmp_path / "ran.txt"
    rec = {"output": "fig.pyf", "allow_scripts": True,
           "rows": [[{"script": _script(marker)}]]}
    path = tmp_path / "r.yaml"
    path.write_text(yaml.safe_dump(rec), encoding="utf-8")
    return str(path), marker


def test_the_recipe_cannot_allow_its_own_code(scripted):
    path, marker = scripted
    with pytest.raises(R.RecipeNeedsConsent) as e:
        R.build_figure_from_recipe(path)
    assert e.value.code and "script" in e.value.code[0]
    assert not marker.exists(), "the code ran without consent"
    assert not os.path.exists(os.path.join(os.path.dirname(path), "fig.pyf"))


def test_the_person_allows_it(scripted):
    path, _marker = scripted
    res = R.build_figure_from_recipe(path, allow_scripts=True)
    assert os.path.isfile(res["output"])


def test_always_is_remembered_for_that_exact_recipe(scripted):
    path, _marker = scripted
    R.trust_recipe(R.load_recipe(path))
    assert os.path.isfile(R.build_figure_from_recipe(path)["output"])     # not asked again
    rec = R.load_recipe(path)
    rec["rows"][0][0]["script"] += "# edited\n"
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(rec, f)
    with pytest.raises(R.RecipeNeedsConsent):                               # an edited recipe asks again
        R.build_figure_from_recipe(path)


def test_a_recipe_without_code_never_asks(tmp_path):
    from batoolset.img import Img
    Img((np.random.default_rng(1).random((20, 30)) * 255).astype(np.uint8), dimensions="hw").save(
        str(tmp_path / "a.tif"))
    path = tmp_path / "plain.yaml"
    path.write_text("output: fig.pyf\nrows:\n  - [a.tif]\n", encoding="utf-8")
    assert os.path.isfile(R.build_figure_from_recipe(str(path))["output"])


@pytest.mark.parametrize("where", ["@os.system('x') == 0", "__import__('os').getcwd() == ''",
                                   "day.__class__ == 1"])
def test_a_where_filter_cannot_hold_code(tmp_path, where):
    rec = {"output": "fig.pyf", "rows": [[{"plot": "t.csv", "kind": "box", "where": where}]]}
    with pytest.raises(R.RecipeError, match="row filter"):
        R._plan(rec, str(tmp_path / "r.yaml"))


def test_code_steps_of_a_procedure_need_consent(tmp_path):
    from pyfigures.assistant.chat_replay import Step, save_procedure
    proc = str(tmp_path / "p.json")
    save_procedure([Step(request="", turn=1, tool="add_scripted_image",
                         arguments={"script": "self.img = None"})], proc)
    rec = {"output": "fig.pyf", "procedure": "p.json", "rows": []}
    code = R.recipe_code(rec, str(tmp_path / "r.yaml"))
    assert code == ["procedure step 1: add_scripted_image"]
    with pytest.raises(R.RecipeNeedsConsent):
        R._require_consent(rec, str(tmp_path / "r.yaml"), allow_scripts=False)


def test_the_mcp_tool_says_to_ask_the_user(scripted):
    from pyfigures.mcp_tools import workflow as W
    path, marker = scripted
    out = W.build_figure_from_recipe(path)
    assert out.startswith("ERROR") and "allow_scripts=true" in out and not marker.exists()
    assert "ERROR" not in W.build_figure_from_recipe(path, allow_scripts=True)


def test_the_command_line_refuses_without_a_terminal(scripted, capsys, monkeypatch):
    import io
    path, marker = scripted
    monkeypatch.setattr("sys.stdin", io.StringIO(""))           # not a terminal: nobody to ask
    assert R.main(["build", path]) == 1
    assert "runs Python code" in capsys.readouterr().err and not marker.exists()
    assert R.main(["build", path, "--allow-scripts"]) == 0


def test_the_trust_list_is_the_test_one():
    assert "pyfigures_test_trust_" in R._trust_store()
