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
    and the gate certifies its own bug - so cross-check it against a real render, for every move whose factor
    has actually broken something: in, slam, drift and whip."""
    from kit import load_tool, run_tool, write_plan
    pg = load_tool("picture_gate.py")
    fps, frames = 30, 8
    for move, entry in (("in", None), ("slam", None), ("drift", None), ("push", "whip")):
        shot = dict(image=media.panel, dur=frames / fps, move=move, zoom=0.10)
        if entry:
            shot["entry"] = entry
        plan = write_plan(tmp_path / f"{move}{entry or ''}.json", [shot], w=640, h=360, fps=fps)
        out = str(tmp_path / f"{move}{entry or ''}.mp4")
        p = run_tool("assemble.py", plan, "--out", out)
        assert p.returncode == 0, p.stdout[-800:]
        f = pg.grab(pg.Frames(out), (frames - 1) / float(fps))
        ef = pg.edges(f)
        z = pg.z_at(move, 1.10, 0.10, frames, frames - 1)
        if move == "drift" or entry == "whip":
            z *= 1.12                      # the margin assemble needs to rotate or slide inside
        good = pg.ncc(ef, pg.edges(pg.panel_frame(media.panel, z)))
        loose = pg.ncc(ef, pg.edges(pg.panel_frame(media.panel, 1.0)))
        assert good > 0.5, f"{move}/{entry}: the frame does not match z_at's crop ({good:.3f})"
        assert good > loose, f"{move}/{entry}: z_at's crop ({good:.3f}) is no better than the uncropped panel ({loose:.3f})"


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


def test_a_single_non_adjacent_substitution_fails(tmp_path, media, pipeline_take):
    """The case the shifted-neighbour test could not catch: one shot declared as a panel from far away in the
    plan. With the comparison set taken from the panel directory the true panel is in it, scores ~1.0, and the
    substitution fails on the margin rule - which is what carries the decision the absolute bar cannot."""
    import json
    from kit import run_tool, write_plan
    plan = json.load(open(pipeline_take["plan"]))
    shots = [dict(s) for s in plan["shots"]]
    k = len(shots) // 2
    far = shots[-1]["image"] if shots[-1]["image"] != shots[k]["image"] else shots[0]["image"]
    shots[k]["image"] = far
    bad = write_plan(tmp_path / "one_bad.json", shots, w=plan["w"], h=plan["h"], audio=plan["audio"],
                     ass=plan.get("ass"), lyrics=plan.get("lyrics"), fixture=True)
    p = run_tool("picture_gate.py", pipeline_take["out"], "--plan", bad)
    assert p.returncode == 1, p.stdout[-1200:]
    assert f"shot {k}" in p.stdout and ("matches panel" in p.stdout or "does not show its panel" in p.stdout), \
        p.stdout[-1200:]


def test_the_verdict_has_four_states_and_refuses_only_a_weak_tie(pg):
    """The court's case printed PASS at 0.367 against its own 0.342: both weak, near-tied, nothing to decide.
    That is not the same claim as "wrong panel", so it gets its own verdict - and it fails."""
    v = pg.verdict_of
    assert v(0.30, 0.10, 0.35, 0.05, 0.60)[0] == "blank"
    assert v(0.80, 0.40, 0.35, 0.05, 0.60)[0] == "ok"
    assert v(0.60, 0.90, 0.35, 0.05, 0.60)[0] == "wrong"
    # a weak pair within the margin of each other -> refuse. The court's exact numbers (0.342 against 0.367)
    # sit just under min_match, so they fail as "blank" - still a fail, and the gate does not care which of
    # the two failure names it gets. The band this verdict covers is 0.35 up to 0.60.
    assert v(0.342, 0.367, 0.35, 0.05, 0.60)[0] == "blank"
    state, why = v(0.42, 0.44, 0.35, 0.05, 0.60)
    assert state == "unreadable", why
    assert "cannot be told apart" in why
    # weak, but the own panel wins by more than the margin: decided, not refused
    assert v(0.42, 0.30, 0.35, 0.05, 0.60)[0] == "ok"
    # a weak frame whose own panel still wins clearly is NOT refused: example-02 shot 9 on a whip entry
    assert v(0.49, 0.28, 0.35, 0.05, 0.60)[0] == "ok"


def test_the_sweep_runs_every_shot_against_every_other_panel_and_says_how_many(tmp_path, media):
    """A sweep that covers a subset and reports "all failed" is a coverage claim that was never run. The
    count is part of the evidence: shots x (panels - 1), printed, and every substitution judged."""
    from kit import run_tool, write_plan
    shots = [dict(image=media.panel, dur=1.0, move="push", zoom=0.06),
             dict(image=media.panel_left, dur=1.0, move="push", zoom=0.06),
             dict(image=F.make_panel(str(tmp_path / "third.png"), w=640, h=360, variant=3),
                  dur=1.0, move="push", zoom=0.06)]
    plan = write_plan(tmp_path / "sweep.json", shots, w=640, h=360)
    p = run_tool("picture_gate.py", media.cut_video, "--plan", plan, "--sweep")
    import re
    m = re.search(r"substitutions run: (\d+) = (\d+) shots x (\d+) other panels in the pool \((\d+) panels\)",
                  p.stdout)
    assert m, p.stdout
    total, nshots, nother, npool = (int(x) for x in m.groups())
    # the pool is every panel image in the panel directory, so it can be larger than the shots that use it
    assert npool >= nshots, p.stdout
    assert nshots == 3 and nother == npool - 1, p.stdout
    assert total == nshots * nother, p.stdout
    assert "PASSED (the gate did not catch them): 0" in p.stdout, p.stdout
    assert p.returncode == 0, p.stdout


def test_quantise_preserves_the_total_and_is_idempotent():
    """Rounding each shot on its own lost 70 ms on the documented path (11 fractional shots), the lyrics then
    ran past the end of the track and qc reported entry gaps of -1720 ms. Largest-remainder rounding has to
    keep the frame total exactly and change nothing the second time."""
    pg = load_tool("picture_gate.py")
    import plan_guard
    shots = [dict(dur=d) for d in (1.29, 1.42, 0.80, 1.34, 0.80, 1.35, 1.11, 1.58, 1.61, 1.61, 1.35)]
    plan = dict(fps=30, shots=[dict(x) for x in shots])
    before = round(sum(s["dur"] for s in plan["shots"]) * 30)
    plan_guard.quantise(plan)
    after = sum(int(round(s["dur"] * 30)) for s in plan["shots"])
    assert after == before, (before, after)
    assert plan_guard.fractional_shots(plan) == []
    once = [s["dur"] for s in plan["shots"]]
    plan_guard.quantise(plan)
    assert [s["dur"] for s in plan["shots"]] == once, "quantise is not idempotent"
