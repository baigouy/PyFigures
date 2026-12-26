"""Poster fixes of 26 December 2026 (NOTES_scan_20261226.md: 2.6, 2.7, 3.4, 3.7, 6.1, 6.2, 6.4)."""
from __future__ import annotations

import importlib.util
import json
import os
import time

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyqt6")

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def own_home(tmp_path, monkeypatch):
    """The commands run in other processes: their pictures and allowed scripts go here too."""
    home = tmp_path / "home"
    home.mkdir()
    for name in ("USERPROFILE", "HOME"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("PYFIGURES_TRUSTED_RECIPES", str(home / "trust" / "trusted_recipes.json"))


@pytest.fixture
def canvas(qapp):
    from pyfigures.poster.poster_canvas import PosterCanvas
    return PosterCanvas()


def _flat(path, w=40, h=30, colour=(255, 0, 0)):
    Image.new("RGB", (w, h), colour).save(path)
    return str(path)


def ok(answer):
    assert not answer.startswith("ERROR"), answer
    return json.loads(answer)


# ── 2.6 control characters ───────────────────────────────────────────────────
@pytest.mark.parametrize("char", ["\x08", "\x0c", "\x02", "\x0b", "\ufffe"])
def test_a_control_character_does_not_make_the_poster_unreadable(canvas, tmp_path, char):
    from pyfigures.poster.poster_canvas import PosterCanvas
    canvas.add_text(f"al{char}pha µ")
    shape = canvas.add_image(_flat(tmp_path / "a.png"))
    shape.frame, shape.caption = "polaroid", f"cap{char}tion"
    p = str(tmp_path / "p.pyfposter")
    canvas.save(p)
    again = PosterCanvas()
    again.load(p)
    text, image = again.shapes_to_draw
    assert "pha µ" in text.doc.toPlainText() and image.caption == "caption"
    canvas.undo()                                       # its snapshots are written the same way
    assert len(canvas.shapes_to_draw) == 1


def test_a_poster_already_saved_with_control_characters_opens(canvas, tmp_path):
    canvas.add_text("alpha")
    canvas.add_image(_flat(tmp_path / "a.png")).caption = "caption"
    p = tmp_path / "p.pyfposter"
    canvas.save(str(p))
    p.write_bytes(p.read_bytes().replace(b"alpha", b"al\x08pha").replace(b'"caption"', b'"cap\x02tion"'))
    canvas.load(str(p))
    assert canvas.shapes_to_draw[0].doc.toPlainText() == "alpha"
    assert canvas.shapes_to_draw[1].caption == "caption"
    p.write_bytes(p.read_bytes()[:-30])                 # any other damage is still reported
    with pytest.raises(Exception, match="line"):
        canvas.load(str(p))
    assert len(canvas.shapes_to_draw) == 2


# ── 2.7 files replaced ───────────────────────────────────────────────────────
def test_the_bundle_keeps_another_poster_of_the_same_name(tmp_path):
    from pyfigures.mcp_tools import poster as M
    photo = _flat(tmp_path / "photo.png")
    for folder in ("one", "two"):
        (tmp_path / folder).mkdir()
    mine, other = str(tmp_path / "one" / "a.pyfposter"), tmp_path / "two" / "a.pyfposter"
    for p in (mine, str(other)):
        ok(M.create_poster(p))
    ok(M.add_poster_image(mine, photo))
    before = other.read_bytes()
    first = ok(M.export_poster_source_data(mine, str(tmp_path / "two")))
    assert other.read_bytes() == before
    assert first["output_dir"] == str(tmp_path / "two" / "a_source_data")
    again = ok(M.export_poster_source_data(mine, str(tmp_path / "two")))
    assert again["output_dir"] == first["output_dir"]                     # its own bundle is renewed
    # another poster's bundle is not replaced either
    third = ok(M.export_poster_source_data(str(other), first["output_dir"]))
    assert third["output_dir"] == os.path.join(first["output_dir"], "a_source_data")


def test_an_export_never_replaces_a_file_of_the_poster(canvas, tmp_path):
    from pyfigures.mcp_tools import poster as M
    p = str(tmp_path / "p.pyfposter")
    ok(M.create_poster(p, page_width_mm=50, page_height_mm=50))
    photo, back = _flat(tmp_path / "photo.png"), _flat(tmp_path / "back.tif")
    ok(M.add_poster_image(p, photo))
    ok(M.set_poster_background(p, back))
    before = [open(f, "rb").read() for f in (photo, back)]
    for args in (["render", p, photo], ["print-current-page", p, back], ["export-web", p, photo]):
        done, message = M._run_poster_op([*args, "--dpi", "30"])          # the command line
        assert not done and "another name" in message
    canvas.add_image(_flat(tmp_path / "page_01_single.tif"))
    with pytest.raises(ValueError, match="another name"):
        canvas.export_album_print_ready(str(tmp_path), "tiff", dpi=30)
    assert [open(f, "rb").read() for f in (photo, back)] == before
    ok(M.render_poster(p, str(tmp_path / "out.png"), dpi=30))


def test_a_recipe_cannot_render_over_its_photo(tmp_path):
    from pyfigures.poster.poster_recipe import PosterRecipeError, plan_recipe
    _flat(tmp_path / "photo.png")
    recipe = {"output": "o.pyfposter", "images": ["photo.png"], "render": "photo.png"}
    with pytest.raises(PosterRecipeError, match="one of the pictures"):
        plan_recipe(recipe, str(tmp_path / "r.yaml"))
    recipe = {"output": "o.pyfposter", "page": {"width_mm": float("nan"), "height_mm": 10.0}}
    with pytest.raises(PosterRecipeError, match="finite"):
        plan_recipe(recipe, str(tmp_path / "r.yaml"))


# ── 3.4 scripts of a poster someone sent ─────────────────────────────────────
@pytest.fixture
def received(canvas, tmp_path):
    """(poster, figure, file its script writes) of a poster with a figure someone scripted."""
    from pyfigures import mcp_server as M
    ran, pyf = tmp_path / "ran.txt", str(tmp_path / "S.pyf")
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X", spacing=3)
    M.add_scripted_image(pyf, [0], f"open({str(ran)!r}, 'w').write('ran')\n"
                                   "self.img = np.zeros((50, 50, 3), dtype=np.uint8)")
    canvas.add_image(_flat(tmp_path / "flat.png", 50, 50), source_pyf=pyf)
    p = str(tmp_path / "received.pyfposter")
    canvas.save(p)
    ran.unlink()                                        # (adding the panel tried its script)
    from pyfigures.poster import poster_trust
    os.remove(poster_trust._store())                    # another computer made this figure
    return p, pyf, ran


def test_a_figure_scripted_here_needs_no_yes(tmp_path):
    """An assistant that adds a scripted panel then puts the figure on a poster: the script
    ran on this computer already."""
    from pyfigures import mcp_server as M
    from pyfigures.mcp_tools import poster as P
    pyf, p = str(tmp_path / "mine.pyf"), str(tmp_path / "mine.pyfposter")
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X", spacing=3)
    M.add_scripted_image(pyf, [0], "self.img = np.zeros((50, 50, 3), dtype=np.uint8)")
    ok(P.create_poster(p))
    assert not P.add_poster_image(p, pyf).startswith("ERROR")


def test_a_received_poster_does_not_run_its_scripts(received, tmp_path):
    from pyfigures.mcp_tools import poster as M
    p, pyf, ran = received
    for answer in (M.render_poster(p, str(tmp_path / "o.pdf")),
                   M.render_poster_album(p, str(tmp_path / "b.pdf")),
                   M.export_poster_print_ready(p, str(tmp_path / "o.tif"), dpi=1200),
                   M.export_poster_source_data(p, str(tmp_path / "bundle"))):
        warnings = ok(answer)["warnings"]
        assert "S.pyf" in warnings[0] and "allow_scripts=true" in warnings[0]
        assert not ran.exists()
    assert (tmp_path / "o.pdf").stat().st_size > 500             # the stored picture is used


def test_a_received_figure_or_recipe_is_refused(received, tmp_path):
    from pyfigures.mcp_tools import poster as M
    p, pyf, ran = received
    recipe = tmp_path / "r.yaml"
    recipe.write_text("output: built.pyfposter\nimages: [S.pyf]\n", encoding="utf-8")
    for answer in (M.add_poster_image(p, pyf), M.build_poster_from_recipe(str(recipe))):
        assert answer.startswith("ERROR") and "allow_scripts=true" in answer
    assert not ran.exists() and not (tmp_path / "built.pyfposter").exists()


def test_allowed_scripts_run_and_stay_allowed(received, tmp_path):
    from pyfigures.mcp_tools import poster as M
    p, pyf, ran = received
    assert "warnings" not in ok(M.render_poster(p, str(tmp_path / "o.pdf"), allow_scripts=True))
    assert ran.exists()
    ran.unlink()
    assert "warnings" not in ok(M.render_poster(p, str(tmp_path / "o.pdf")))      # no second yes
    assert ran.exists()


def test_a_yes_in_the_window_counts_for_the_command_line(received, tmp_path):
    from pyfigures import script_trust
    from pyfigures.mcp_tools import poster as M
    p, pyf, ran = received
    with open(pyf, encoding="utf-8") as f:
        script_trust.accept_xml(f.read())               # as the open window does
    assert "warnings" not in ok(M.render_poster(p, str(tmp_path / "o.pdf")))
    assert ran.exists()


def test_a_figure_placed_on_this_computer_needs_no_yes(received, tmp_path):
    from pyfigures.poster import poster_canvas as C, poster_trust
    p, pyf, ran = received
    picture = C._pyf_render_path(pyf)
    os.makedirs(os.path.dirname(picture), exist_ok=True)
    _flat(picture)
    later = time.time() + 5
    os.utime(picture, (later, later))
    poster_trust.check(pyf, picture)                    # made here before these checks
    os.remove(picture)
    poster_trust.check(pyf, picture)                    # and remembered


def test_a_figure_changed_since_it_was_placed_is_checked_again(received):
    from pyfigures.poster import poster_canvas as C, poster_trust
    p, pyf, ran = received
    picture = C._pyf_render_path(pyf)
    os.makedirs(os.path.dirname(picture), exist_ok=True)
    _flat(picture)
    os.utime(picture, (1, 1))
    os.utime(pyf, (0, 0))                               # an old date alone proves nothing
    with pytest.raises(PermissionError):
        poster_trust.check(pyf, picture)


# ── 6.1 / 6.2 figures edited or gone ─────────────────────────────────────────
@pytest.fixture
def two_panels(canvas, tmp_path):
    from pyfigures import mcp_server as M
    pyf = str(tmp_path / "Fig.pyf")
    M.create_figure(pyf, mode="groups", num_groups=1, orientation="X", spacing=3)
    M.add_image(pyf, [0], _flat(tmp_path / "a.png", 400, 300))
    M.add_image(pyf, [0], _flat(tmp_path / "b.png", 400, 300, (0, 0, 255)))
    canvas.add_figure(pyf, x_mm=10, y_mm=10, width_mm=150)
    return canvas, pyf


def _red_aspect(rgb):
    x = np.asarray(rgb).astype(int)
    ys, xs = np.nonzero((x[..., 0] > 200) & (x[..., 1] < 60) & (x[..., 2] < 60))
    return (xs.max() - xs.min() + 1) / (ys.max() - ys.min() + 1)


def _pdf_aspect(path):
    pdfium = pytest.importorskip("pypdfium2")
    doc = pdfium.PdfDocument(path)
    try:
        return _red_aspect(doc[0].render(scale=2).to_pil().convert("RGB"))
    finally:
        doc.close()


def test_a_figure_whose_shape_changed_is_not_stretched(two_panels, tmp_path):
    from pyfigures import mcp_server as M
    canvas, pyf = two_panels
    out = str(tmp_path / "o.pdf")
    canvas.save(out, dpi=300)
    assert _pdf_aspect(out) == pytest.approx(4 / 3, rel=0.03) and canvas.take_export_warnings() == []
    M.add_image(pyf, [0], _flat(tmp_path / "c.png", 400, 300, (0, 255, 0)))
    canvas.save(out, dpi=300)
    assert _pdf_aspect(out) == pytest.approx(4 / 3, rel=0.03)
    [warning] = canvas.take_export_warnings()
    assert "Fig.pyf" in warning and "own proportions" in warning
    svg = str(tmp_path / "o.svg")
    canvas.save(svg, dpi=300)
    assert len(canvas.take_export_warnings()) == 1
    tif = str(tmp_path / "o.tif")
    canvas.export_print_ready(tif, "tiff", "rgb", dpi=600)
    with Image.open(tif) as im:
        assert _red_aspect(im.convert("RGB")) == pytest.approx(4 / 3, rel=0.03)
    assert len(canvas.take_export_warnings()) == 1
    canvas.render_figure(pyf)                           # its picture made again elsewhere
    canvas.shapes_to_draw[0]._pixmap = None
    png = str(tmp_path / "o.png")
    canvas.save(png, dpi=150)
    with Image.open(png) as im:
        assert _red_aspect(im.convert("RGB")) == pytest.approx(4 / 3, rel=0.03)


def test_a_cropped_figure_keeps_its_box(two_panels):
    canvas, _pyf = two_panels
    shape = canvas.shapes_to_draw[0]
    shape.crop_left, shape.width_mm = 0.5, shape.width_mm / 2.0
    assert shape.reshaped() is None


def test_a_photo_may_be_stretched_on_purpose(canvas, tmp_path):
    shape = canvas.add_image(_flat(tmp_path / "a.png", 400, 300), width_mm=100, height_mm=20)
    assert shape.reshaped() is None


def test_a_missing_figure_is_said(two_panels, tmp_path):
    canvas, pyf = two_panels
    os.remove(pyf)
    canvas.save(str(tmp_path / "o.pdf"), dpi=100)
    [warning] = canvas.take_export_warnings()
    assert "Fig.pyf" in warning and "not found" in warning
    canvas.export_print_ready(str(tmp_path / "o.tif"), "tiff", "rgb", dpi=600)
    assert "not found" in canvas.take_export_warnings()[0]


# ── 6.4 smaller ──────────────────────────────────────────────────────────────
def test_a_print_file_is_what_its_name_says(tmp_path):
    from pyfigures.mcp_tools import poster as M
    p = str(tmp_path / "p.pyfposter")
    ok(M.create_poster(p, page_width_mm=50, page_height_mm=50))
    out = tmp_path / "poster.pdf"
    assert ok(M.export_poster_print_ready(p, str(out), dpi=30))["format"] == "pdf"
    assert out.read_bytes()[:4] == b"%PDF"
    assert M.export_poster_print_ready(p, str(tmp_path / "x.pdf"), format="tiff").startswith("ERROR")
    assert not (tmp_path / "x.pdf").exists()
    assert ok(M.export_poster_print_ready(p, str(tmp_path / "bare"), format="pdf"))["path"].endswith("bare.pdf")
    book = ok(M.export_poster_album_print_ready(p, str(tmp_path / "book.pdf"), dpi=30))
    assert book["mode"] == "single_file"


def test_create_poster_does_not_reopen_an_existing_one(tmp_path):
    from pyfigures.mcp_tools import poster as M
    p = tmp_path / "p.pyfposter"
    ok(M.create_poster(str(p)))
    before = p.read_bytes()
    answer = M.create_poster(str(p), page_preset="A0")
    assert answer.startswith("ERROR") and "already exists" in answer and p.read_bytes() == before


@pytest.mark.parametrize("size", ["nan", "inf", "0", "-5"])
def test_a_page_without_a_real_size_is_refused_and_the_open_one_kept(canvas, tmp_path, size):
    canvas.add_text("MY WORK")
    canvas.save(str(tmp_path / "mine.pyfposter"))
    bad = tmp_path / "bad.pyfposter"
    bad.write_text(f'<PosterDocument version="1" page_width_mm="{size}" page_height_mm="297.0" />', encoding="utf-8")
    with pytest.raises(ValueError, match="page size"):
        canvas.load(str(bad))
    assert len(canvas.shapes_to_draw) == 1 and canvas.file_path.endswith("mine.pyfposter")


# ── 3.7 publishing an earlier run ────────────────────────────────────────────
def _checker():
    spec = importlib.util.spec_from_file_location(
        "check_release_run", os.path.join(REPO, ".github", "scripts", "check_release_run.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_an_earlier_run_is_published_only_for_its_own_version():
    C = _checker()
    run = {"path": ".github/workflows/build.yml", "head_sha": "abc"}
    jobs = [{"name": "build (windows-latest)", "conclusion": "success"}, {"name": "release", "conclusion": "failure"}]
    assert C.problems(run, jobs, "v0.2.34", "abc", "0.2.34") == []
    assert "commit" in C.problems(run, jobs, "v0.2.34", "other", "0.2.34")[0]
    assert "version" in C.problems(run, jobs, "v0.2.34", "abc", "0.2.33")[0]
    assert C.problems({**run, "path": ".github/workflows/tests.yml"}, jobs, "v0.2.34", "abc", "0.2.34")
    assert "not built" in C.problems(run, [{**jobs[0], "conclusion": "failure"}], "v0.2.34", "abc", "0.2.34")[0]
    assert C.problems(run, jobs[1:], "v0.2.34", "abc", "0.2.34") == ["the run built no app"]
    assert C.bad_inputs("51763326993", "v0.2.34") == []
    assert len(C.bad_inputs("1; rm", "main")) == 2 and C.bad_inputs("1", "")
    from pyfigures.version import __VERSION__
    with open(os.path.join(REPO, "pyfigures", "version.py"), encoding="utf-8") as f:
        assert C.package_version(f.read()) == __VERSION__


def test_the_workflow_checks_before_it_downloads():
    yaml = pytest.importorskip("yaml")
    with open(os.path.join(REPO, ".github", "workflows", "build.yml"), encoding="utf-8") as f:
        release = yaml.safe_load(f)["jobs"]["release"]
    runs = [s.get("run", "") + s.get("uses", "") for s in release["steps"]]
    check = next(i for i, r in enumerate(runs) if "check_release_run.py" in r)
    assert check < next(i for i, r in enumerate(runs) if "download-artifact" in r)
    assert release["steps"][check]["if"] == "inputs.run_id"
