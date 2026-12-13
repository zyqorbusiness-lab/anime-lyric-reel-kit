"""picture_gate.py: the reel's pixels against the panels and the words it claims to show.

qc.py reads the plan and the mix and never looks at the picture, so a flat colour passes it. These
tests are the ones that make a blank or wrong-art reel fail.
"""
import json

import pytest

import fixtures_media as F
from kit import load_tool, run_tool, write_plan


@pytest.fixture(scope="module")
def pg():
    return load_tool("picture_gate.py")


def test_a_real_reel_passes_and_every_shot_shows_its_panel(pipeline_take):
    p = run_tool("picture_gate.py", pipeline_take["out"], "--plan", pipeline_take["plan"])
    assert p.returncode == 0, p.stdout
    # the count follows the fixture's shot list; assert the property - every shot matches its own panel
    import re
    m = re.search(r"(\d+) of (\d+) shots show their own panel", p.stdout)
    assert m and m.group(1) == m.group(2), p.stdout
    assert "PICTURE GATE: PASS" in p.stdout
    assert "diagnostic, not gated" in p.stdout, "frame change must stay a diagnostic"


def test_a_blank_picture_fails(tmp_path, media, pipeline_take):
    blank = F.make_flat_video(str(tmp_path / "blank.mp4"), 17.4, w=640, h=360)
    p = run_tool("picture_gate.py", blank, "--plan", pipeline_take["plan"])
    assert p.returncode == 1, p.stdout
    # the count follows the fixture's shot list, so assert the property: no shot matches its panel
    assert "0 of" in p.stdout and "shots show their own panel" in p.stdout, p.stdout
    assert "blank or unrelated frame" in p.stdout, p.stdout


def test_a_plan_whose_panels_are_all_one_picture_fails(tmp_path, pipeline_take, media):
    """The reel shows 16 different panels; a plan that names one panel for all of them is a lie."""
    plan = json.loads(open(pipeline_take["plan"]).read())
    same = plan["shots"][0]["image"]
    path = write_plan(tmp_path / "one_panel.json", [dict(s, image=same) for s in plan["shots"]],
                      w=plan["w"], h=plan["h"], audio=plan["audio"], ass=plan["ass"],
                      lyrics=plan.get("lyrics"))
    p = run_tool("picture_gate.py", pipeline_take["out"], "--plan", path)
    assert p.returncode == 1, p.stdout
    assert "repeated panel" in p.stdout or "does not show its panel" in p.stdout


def test_a_reel_with_the_words_never_drawn_fails(tmp_path, media, pipeline_take):
    """Same panels, same timing, no ASS: the boxes exist but nothing is in them."""
    plan = json.loads(open(pipeline_take["plan"]).read())
    path = write_plan(tmp_path / "noass.json", plan["shots"], w=plan["w"], h=plan["h"],
                      audio=plan["audio"], ass="", lyrics=plan.get("lyrics"))
    out = tmp_path / "noass.mp4"
    assert run_tool("assemble.py", path, "--out", out).returncode == 0
    p = run_tool("picture_gate.py", out, "--plan", pipeline_take["plan"])
    assert p.returncode == 1, p.stdout
    # The gate measures the reel against the plan's own ASS mask, so a reel with nothing drawn fails as
    # "missing where the ASS mask puts them". That is the property; the wording is the gate's.
    assert "lyric lines are missing where the ASS mask" in p.stdout, p.stdout


def test_the_text_box_is_read_on_the_ass_canvas(pg):
    """captions_ass writes at 1280x720 by default; the plan may render at 640x360. Both are right."""
    x0, x1, y0, y1 = pg.text_box(102, 338, 4, "Aa bb", 1280, 720)
    assert 0.05 <= x0 < x1 <= 0.35 and 0.35 <= y0 < y1 <= 0.75


def test_a_missing_panel_is_named(tmp_path, media):
    plan = write_plan(tmp_path / "p.json", [dict(image=str(tmp_path / "gone.jpg"), dur=1.6)])
    p = run_tool("picture_gate.py", media.cut_video, "--plan", plan)
    assert p.returncode == 1 and "panel missing" in p.stdout, p.stdout
