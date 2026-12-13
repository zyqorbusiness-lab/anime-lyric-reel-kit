"""make_reel.py: one command, the gates in the way, nothing rendered until the plan is clean."""
import json, os

import fixtures_media as F
from kit import load_tool, run_tool, sha256, write_lyrics, write_plan


def test_one_command_runs_the_whole_chain(pipeline_take):
    """The chain runs and hands off. It does NOT assert the style gates: this fixture's panels are flat fills
    with no grain and one saturation mode by construction, so grade rejects them and always will - the style
    gates stay asserted where a fixture can satisfy them (tests/test_grade.py)."""
    p = pipeline_take
    for stage in ("[vocal_align]", "[beatmap]", "[check_zones]", "[captions]", "[assemble]", "[qc]"):
        assert stage in p["stdout"], f"{stage} never ran: " + p["stdout"][-2000:]
    assert p["exists"], "the chain must produce a reel"
    assert p["qc"]["gate"] == "PASS", p["stdout"][-2000:]
    assert "[grade]" in p["stdout"], "the chain must reach the grade stage"


def test_it_writes_the_track_hash_into_the_staged_copy_and_not_the_plan_it_was_given(pipeline_take):
    """The hash goes into build/staged-<name>.json, and the plan passed in is left exactly as it was.

    This test used to assert the opposite - that make_reel wrote the track hash back into the plan it was
    given - which is the in-place write that made the same command pass and then fail, because the second
    run measured the first run's edits. Rewritten to the staged path, not fixed.
    """
    given = json.loads(open(pipeline_take["plan"]).read())
    staged = os.path.join("build", "staged-" + os.path.basename(pipeline_take["plan"]))
    plan = json.loads(open(staged).read())
    assert plan["lyrics"]["audio_sha256"] == sha256(plan["audio"])
    assert os.path.exists(plan["lyrics"]["file"])
    # The plan handed in must be untouched. Its hash is now the real one (the fixture writes it), so the
    # evidence is the bytes on disk, not a difference in the hash: the staged copy is the one that carries
    # what make_reel computed.
    # The plan handed in must be untouched: make_reel sets audio_master_file on its staged copy, so its
    # presence in the given plan is the fingerprint of an in-place write.
    assert not given.get("audio_master_file"), (
        "make_reel wrote the plan it was given: the staged copy is the only plan it may change")
    assert plan.get("audio_master_file"), "the staged copy is where the mastered mix belongs"


def test_a_busy_zone_stops_the_run_before_anything_is_rendered(tmp_path, media):
    shots = []
    for i, dur in enumerate(media.durs_take):
        img = str(tmp_path / f"p{i}.jpg")
        if i == 3:
            F.make_hatch_panel(img, w=640, h=360)
        else:
            F.make_panel(img, w=640, h=360, ink_side="right", variant=i)
        shots.append(dict(image=img, dur=dur, move="push", zoom=0.07, text_zone="tl"))
    plan = write_plan(tmp_path / "plan.json", shots, audio=media.song_take,
                      ass=str(tmp_path / "l.ass"),
                      lyrics=dict(file=str(tmp_path / "l.txt"), audio_sha256="PENDING", title="t"))
    out = tmp_path / "reel.mp4"
    p = run_tool("make_reel.py", plan, "--lines", media.lines_take_path, "--out", out,
                 "--beatmap", str(tmp_path / "bm.json"))
    assert p.returncode != 0
    assert "FAILED at check_zones" in p.stdout + p.stderr, (p.stdout + p.stderr)[-1500:]
    assert not out.exists(), "a busy zone must cost seconds, not a render"


def test_a_wrong_line_count_stops_at_the_aligner(tmp_path, media):
    shots = [dict(image=media.panel, dur=d) for d in media.durs_take]
    plan = write_plan(tmp_path / "plan.json", shots, audio=media.song_take,
                      ass=str(tmp_path / "l.ass"),
                      lyrics=dict(file=str(tmp_path / "l.txt"), audio_sha256="PENDING", title="t"))
    wrong = write_lyrics(tmp_path / "wrong.txt", [f"Line {i} of seventeen" for i in range(17)])
    p = run_tool("make_reel.py", plan, "--lines", wrong, "--out", tmp_path / "reel.mp4",
                 "--beatmap", str(tmp_path / "bm.json"))
    assert p.returncode != 0
    assert "FAILED at vocal_align" in p.stdout + p.stderr, (p.stdout + p.stderr)[-1500:]


def test_a_plan_without_its_audio_stops_immediately(tmp_path, media):
    plan = write_plan(tmp_path / "plan.json", [dict(image=media.panel, dur=1.5)],
                      audio=str(tmp_path / "missing.wav"), ass="")
    p = run_tool("make_reel.py", plan, "--out", tmp_path / "reel.mp4")
    assert p.returncode != 0
    assert "plan.audio missing" in p.stderr, p.stderr


def test_a_lyric_verdict_fails_the_run_and_a_missing_engine_does_not():
    """0 clean, 78 no engine (tolerated), anything else is a verdict about the words and stops the run."""
    mr = load_tool("make_reel.py")
    assert mr.lyric_check_outcome(0) == "ok"
    assert mr.lyric_check_outcome(78) == "skipped"
    assert mr.lyric_check_outcome(1) == "fail"      # a line is not in the audio
    assert mr.lyric_check_outcome(2) == "fail"      # the ASR heard nothing at all


def test_the_split_projection_covers_the_whole_plan(media):
    """The budget is projected over every shot, not only the ones processed so far, and it aims inside the band
    rather than at its edge: two plans with the same durations in different orders must get the same answer."""
    cuv = load_tool("cut_under_vocal.py")
    # Same multiset of durations, long shots first versus long shots last.
    done_long_first = [2.0, 2.0, 2.0]
    rest_short = [0.9, 0.9]
    done_short_first = [0.9, 0.9]
    rest_long = [2.0, 2.0, 2.0]
    assert (cuv.projected_median_ok(done_long_first, rest_short, 0.45, 0.45)
            == cuv.projected_median_ok(done_short_first, rest_long, 0.45, 0.45)), (
        "the projection depends on the order the shots are processed in")
    # The band edge is inclusive - 0.80 is inside the study's band - and anything under it is refused.
    assert cuv.projected_median_ok([0.80, 0.80, 0.80], [], 0.80, 0.80)
    assert not cuv.projected_median_ok([0.70, 0.70, 0.70], [], 0.70, 0.70)
    # A plan with room accepts the split; a plan whose halves would dominate refuses it.
    assert cuv.projected_median_ok([1.4, 1.4, 1.4], [], 0.45, 0.45)
    assert not cuv.projected_median_ok([0.5, 0.5, 0.5, 0.5, 0.5], [], 0.45, 0.45)
