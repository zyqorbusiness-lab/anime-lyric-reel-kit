"""`layout: native` fills the frame from whatever panel it is given, and the plan says what that costs.

The guide used to teach native as "the panel is already tall art", which the kit's own full-bleed example
contradicts: p4_eyes is 1280x720, so a native shot cover-fits it - about a 2.7x upscale that keeps a third of
the picture. A reader can only learn that from the docs or from a soft shot in a finished reel, so
plan_vertical.py prints the scale and the share it keeps. These tests pin that print, and the geometry it
reports, against the assembler's own cover-fit.
"""
import json, os

from kit import ROOT, load_tool, run_tool, write_plan
import fixtures_media as F


def _plan(tmp_path, image, layout, w=1280, h=720):
    shot = dict(image=str(image), dur=1.0, move="drift", text_zone="tl", line=0)
    if layout:
        shot["layout"] = layout
    return write_plan(str(tmp_path / "plan.json"), [shot], w=w, h=h)


def test_a_16x9_panel_marked_native_reports_its_upscale_and_crop(tmp_path):
    img = tmp_path / "p4_eyes.png"
    F.make_panel(str(img), 1280, 720)
    p = run_tool("plan_vertical.py", _plan(tmp_path, img, "native"), "--out", str(tmp_path / "v.json"))
    log = p.stdout + p.stderr
    assert p.returncode == 0, log
    # cover-fit of 1280x720 into 1080x1920 is max(0.844, 2.667) = 2.667, which keeps 1080/2.667 = 405 px of
    # 1280, i.e. 32% of the width and all of the height.
    assert "1280x720 -> x2.67" in log, log
    assert "keeps 32% of the width and 100% of the height" in log, log
    assert "notice:" in log, "a 2.7x upscale of a landscape panel is not a silent choice:\n" + log


def test_the_reported_geometry_is_the_assemblers_cover_fit(tmp_path):
    # The number in the plan-side notice has to be the number the render will actually apply, or it is a
    # second opinion rather than a measurement.
    img = tmp_path / "panel.png"
    F.make_panel(str(img), 1280, 720)
    av = load_tool("assemble_vertical.py")
    pv = load_tool("plan_vertical.py")
    fit = pv.cover_fit(str(img), 1080, 1920)
    staged = av.stage_native(dict(image=str(img), layout="native"), str(img))
    assert staged.size == (1080, 1920), staged.size
    assert abs(fit["scale"] - max(1080 / 1280, 1920 / 720)) < 1e-9
    assert round(fit["keep_w"] * 1280) == 405


def test_art_drawn_tall_needs_no_crop_and_says_so(tmp_path):
    img = tmp_path / "tall.png"
    F.make_panel(str(img), 1080, 1920)
    p = run_tool("plan_vertical.py", _plan(tmp_path, img, "native", w=1080, h=1920),
                 "--out", str(tmp_path / "v.json"))
    log = p.stdout + p.stderr
    assert p.returncode == 0, log
    assert "1080x1920 -> x1.00" in log, log
    assert "keeps 100% of the width and 100% of the height" in log, log
    assert "notice:" not in log, "a 1:1 panel has no crop to warn about:\n" + log


def test_a_band_shot_is_not_reported_at_all(tmp_path):
    # The notice is about native shots only; a band shot keeps every pixel of its panel, and printing a fit
    # number beside it would read as a judgment the band never makes.
    img = tmp_path / "panel.png"
    F.make_panel(str(img), 1280, 720)
    p = run_tool("plan_vertical.py", _plan(tmp_path, img, ""), "--out", str(tmp_path / "v.json"))
    log = p.stdout + p.stderr
    assert p.returncode == 0, log
    assert "[layout] native" not in log, log
    assert "notice:" not in log, log
    assert json.loads(open(tmp_path / "v.json").read())["shots"][0]["layout"] == "band"
