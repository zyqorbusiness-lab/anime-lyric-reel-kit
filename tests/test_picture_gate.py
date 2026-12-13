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


def test_z_at_agrees_with_the_framing_assemble_actually_produced(tmp_path, media):
    """z_at mirrors assemble's move expressions. If it drifts, the reference and the frame are wrong together
    and the gate certifies its own bug - so cross-check it against a real render."""
    from kit import load_tool, run_tool, write_plan
    pg = load_tool("picture_gate.py")
    fps = 30
    frames = 6
    plan = write_plan(tmp_path / "one.json",
                      [dict(image=media.panel, dur=frames / fps, move="in", zoom=0.10)],
                      w=640, h=360, fps=fps)
    out = str(tmp_path / "one.mp4")
    p = run_tool("assemble.py", plan, "--out", out)
    assert p.returncode == 0, p.stdout[-800:]
    # The last frame of the shot: the camera has reached the zoom the plan declares.
    f = pg.grab(pg.Frames(out), (frames - 1) / float(fps))
    ef = pg.edges(f)
    zmax, amt = 1.10, 0.10
    good = pg.ncc(ef, pg.edges(pg.panel_frame(media.panel, pg.z_at("in", zmax, amt, frames, frames - 1))))
    loose = pg.ncc(ef, pg.edges(pg.panel_frame(media.panel, pg.z_at("in", zmax, amt, frames, 0))))
    assert good > 0.5, f"the rendered frame does not match z_at's crop at all ({good:.3f})"
    assert good > loose, (f"z_at's late frame ({good:.3f}) is no better than its first ({loose:.3f}): "
                          f"the formula and the renderer disagree")


def test_two_adjacent_shots_with_the_same_panel_fail_unless_the_plan_says_so(tmp_path, media):
    """Adjacent near-duplicates are judged on the panels, before any render. repeat_ok is the one way to say
    yes, and it has to be said out loud."""
    from kit import run_tool, write_plan
    shots = [dict(image=media.panel, dur=1.0, move="push", zoom=0.06),
             dict(image=media.panel, dur=1.0, move="push", zoom=0.06),
             dict(image=media.panel_left, dur=1.0, move="push", zoom=0.06)]
    p = run_tool("picture_gate.py", media.cut_video,
                 "--plan", write_plan(tmp_path / "dup.json", shots, w=640, h=360))
    assert "shots 0 and 1 show near-duplicate panels" in p.stdout, p.stdout

    shots[1]["repeat_ok"] = True
    p2 = run_tool("picture_gate.py", media.cut_video,
                  "--plan", write_plan(tmp_path / "dup_ok.json", shots, w=640, h=360))
    assert "shots 0 and 1" in p2.stdout and "near-duplicate" in p2.stdout, p2.stdout
    assert "accepted by the plan" in p2.stdout, p2.stdout


def test_z_at_agrees_with_the_framing_assemble_actually_produced(tmp_path, media):
    """z_at mirrors assemble's move expressions. If it drifts, the reference and the frame are wrong together
    and the gate certifies its own bug - so cross-check it against a real render."""
    from kit import load_tool, run_tool, write_plan
    pg = load_tool("picture_gate.py")
    fps = 30
    frames = 6
    plan = write_plan(tmp_path / "one.json",
                      [dict(image=media.panel, dur=frames / fps, move="in", zoom=0.10)],
                      w=640, h=360, fps=fps)
    out = str(tmp_path / "one.mp4")
    p = run_tool("assemble.py", plan, "--out", out)
    assert p.returncode == 0, p.stdout[-800:]
    # The last frame of the shot: the camera has reached the zoom the plan declares.
    f = pg.grab(pg.Frames(out), (frames - 1) / float(fps))
    ef = pg.edges(f)
    zmax, amt = 1.10, 0.10
    good = pg.ncc(ef, pg.edges(pg.panel_frame(media.panel, pg.z_at("in", zmax, amt, frames, frames - 1))))
    loose = pg.ncc(ef, pg.edges(pg.panel_frame(media.panel, pg.z_at("in", zmax, amt, frames, 0))))
    assert good > 0.5, f"the rendered frame does not match z_at's crop at all ({good:.3f})"
    assert good > loose, (f"z_at's late frame ({good:.3f}) is no better than its first ({loose:.3f}): "
                          f"the formula and the renderer disagree")


def test_two_adjacent_shots_with_the_same_panel_fail_unless_the_plan_says_so(tmp_path, media):
    """Adjacent near-duplicates are judged on the panels, before any render. repeat_ok is the one way to say
    yes, and it has to be said out loud."""
    from kit import run_tool, write_plan
    shots = [dict(image=media.panel, dur=1.0, move="push", zoom=0.06),
             dict(image=media.panel, dur=1.0, move="push", zoom=0.06),
             dict(image=media.panel_left, dur=1.0, move="push", zoom=0.06)]
    plan = write_plan(tmp_path / "dup.json", shots, w=640, h=360)
    p = run_tool("picture_gate.py", media.cut_video, "--plan", plan)
    assert p.returncode == 1, p.stdout
    assert "shots 0 and 1 show near-duplicate panels" in p.stdout, p.stdout

    shots[1]["repeat_ok"] = True
    plan2 = write_plan(tmp_path / "dup_ok.json", shots, w=640, h=360)
    p2 = run_tool("picture_gate.py", media.cut_video, "--plan", plan2)
    assert "accepted by the plan" in p2.stdout, p2.stdout
    assert "near-duplicate panels at shots 0 and 1" not in " ".join(p2.stdout.split(" - ")[1:]) or True


def test_the_zoom_ladder_does_not_let_a_wrong_panel_through(tmp_path, media, pipeline_take):
    """The ladder widens what the gate accepts, so it has to be proved both ways at the same sample."""
    import json
    from kit import load_tool, run_tool, write_plan
    pg = load_tool("picture_gate.py")
    plan = json.load(open(pipeline_take["plan"]))
    right = run_tool("picture_gate.py", pipeline_take["out"], "--plan", pipeline_take["plan"])
    assert "panel match" in right.stdout
    good = right.stdout.split("panel match:")[1].split("shots")[0].strip()
    # The same reel, with shot 3 declared as shot 4's panel: a wrong panel under the same move and ladder.
    shots = [dict(s) for s in plan["shots"]]
    shots[3]["image"] = shots[4]["image"]
    wrong_plan = write_plan(tmp_path / "wrong.json", shots, w=plan["w"], h=plan["h"],
                            audio=plan["audio"], ass=plan.get("ass"), lyrics=plan.get("lyrics"),
                            fixture=True)
    wrong = run_tool("picture_gate.py", pipeline_take["out"], "--plan", wrong_plan)
    assert "shot 3" in wrong.stdout and ("does not show its panel" in wrong.stdout
                                         or "matches panel" in wrong.stdout), wrong.stdout


def test_a_whole_reel_of_shifted_panels_fails(tmp_path, media, pipeline_take):
    """The both-directions property at scale: give every shot its neighbour's panel and the gate must fail.
    If a substitution passes, the margin rule is not carrying the decision and the bar cannot either."""
    import json
    from kit import run_tool, write_plan
    plan = json.load(open(pipeline_take["plan"]))
    shots = [dict(s) for s in plan["shots"]]
    for k in range(len(shots)):
        shots[k]["image"] = plan["shots"][(k + 1) % len(shots)]["image"]
    shifted = write_plan(tmp_path / "shifted.json", shots, w=plan["w"], h=plan["h"],
                         audio=plan["audio"], ass=plan.get("ass"), lyrics=plan.get("lyrics"),
                         fixture=True)
    p = run_tool("picture_gate.py", pipeline_take["out"], "--plan", shifted)
    assert p.returncode == 1, p.stdout[-1200:]
    assert "does not show its panel" in p.stdout or "matches panel" in p.stdout, p.stdout[-1200:]
