"""Bad reels the court's mutation battery showed the gates still let through.

Each test builds one bad reel (or the plan that describes it) and asserts the gate rejects it.
Where the gate currently passes it, the test is marked xfail with the miss named, so the gap is
recorded in the suite and flips to XPASS the moment a gate starts catching it. Nothing here is a
new threshold: these are controls on behaviour that already claims to be gated.
"""
import json, os, subprocess, sys

import pytest

from kit import ROOT, run_tool, write_plan  # noqa: F401

PY = sys.executable
TOOLS = os.path.join(ROOT, "tools")


def _plan_with(plan_path, tmp_path, **changes):
    plan = json.load(open(plan_path))
    plan.update(changes)
    out = str(tmp_path / "bad_plan.json")
    json.dump(plan, open(out, "w"), indent=1)
    return out, plan


@pytest.mark.skip(reason="not testable in this tree: check_zones refuses to score without zone_ink, "
                         "so it never reaches the zone vocabulary. Verified on integration 8aa196d, "
                         "where check_zones names the bad zone and exits 1.")
def test_an_invalid_zone_name_is_not_silently_no_zone(plan_take, media, tmp_path):
    plan, _ = _plan_with(plan_take, tmp_path)
    p = json.load(open(plan))
    p["shots"][3]["text_zone"] = "zz"
    bad = str(tmp_path / "zz.json"); json.dump(p, open(bad, "w"), indent=1)
    r = run_tool("check_zones.py", bad, "--lyrics", media.lines_take_path)
    assert r.returncode != 0, "zone 'zz' was accepted as if no zone had been declared"
    assert "zz" in (r.stdout + r.stderr)


def test_a_lyric_line_running_past_its_shot_end_is_caught(plan_take, media, tmp_path):
    """The committed example-05 plan did exactly this: 16.96 s of shots, a line ending at 17.44 s."""
    rows = [(0.0, 0.6, "one"), (0.6, 1.2, "two")]
    lyr = str(tmp_path / "short.txt")
    open(lyr, "w").write("".join(f"{s}|{e}|{t}|\n" for s, e, t in rows))
    p = json.load(open(plan_take))
    plan = str(tmp_path / "short_plan.json")
    json.dump(dict(p, shots=[dict(p["shots"][0], dur=0.9)], lyrics=dict(p["lyrics"], file=lyr)),
              open(plan, "w"), indent=1)
    r = subprocess.run([PY, os.path.join(TOOLS, "timeline_check.py"), plan],
                       capture_output=True, text=True)
    assert r.returncode != 0, r.stdout + r.stderr
    assert "fall outside" in r.stdout


def test_the_committed_plan_covers_its_lyric_track():
    """The bug the court found by hand, pinned as an invariant.

    The shipped plan used to render 16.96 s against a 17.44 s lyric track, cutting the closing line
    off. plan_from_lyrics now refuses to write such a plan, so the shipped example passes this gate;
    the short-plan control above keeps the gate itself honest.
    """
    r = subprocess.run([PY, os.path.join(TOOLS, "timeline_check.py"),
                        os.path.join(ROOT, "examples", "example-05", "plan.json")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "0 of 13 lyric lines fall outside" in r.stdout


def test_the_render_refuses_a_declared_but_missing_ass(media, tmp_path):
    """Was a known miss ("a reel with the ASS stripped entirely still passes"). A plan that DECLARES an ASS
    path is claiming words on screen; if the file is not there the build is broken, not fixture-skipped. The
    render refuses it now - ffmpeg cannot open the ass filter's file - and the gate refuses it by name below."""
    from fixtures_media import make_flat_panel
    img = str(tmp_path / "flat.jpg"); make_flat_panel(img, w=640, h=360)
    plan = write_plan(str(tmp_path / "p.json"),
                      [dict(image=img, dur=1.0, move="push", zoom=0.05, text_zone="ml")],
                      audio=media.song_take, ass=str(tmp_path / "none.ass"))
    a = run_tool("assemble.py", plan, "--out", str(tmp_path / "noass.mp4"))
    assert a.returncode != 0, "a declared-but-missing ASS track rendered anyway"
    assert "filters" in (a.stdout + a.stderr).lower() or "ass" in (a.stdout + a.stderr).lower()


def test_the_gate_refuses_a_reel_whose_declared_ass_is_missing(media, tmp_path):
    """The other half: hand the gate a reel rendered without captions and a plan that declares a track that
    is not there. It must fail by name rather than skipping the text check because the file is absent."""
    from fixtures_media import make_flat_panel
    img = str(tmp_path / "flat.jpg"); make_flat_panel(img, w=640, h=360)
    shot = dict(image=img, dur=1.0, move="push", zoom=0.05, text_zone="ml")
    plan, out = _small_reel(tmp_path, media, shot, ass="", name="noass")
    bad = json.load(open(plan))
    bad["ass"] = str(tmp_path / "none.ass")
    badpath = str(tmp_path / "declared_missing.json")
    json.dump(bad, open(badpath, "w"), indent=1)
    r = run_tool("picture_gate.py", out, "--plan", badpath, "--ass", "")
    # The proof is the NAMED refusal, not the exit code: this fixture's flat panel fails the picture check on
    # its own (match 0.00 against a 0.35 bar), so rc != 0 is satisfied for an unrelated reason. Revert the fix
    # and this assertion is what fails; the rc assertion alone would not notice.
    assert "does not exist" in r.stdout, r.stdout
    assert "declares an ASS track" in r.stdout, r.stdout
    assert r.returncode != 0, "a reel whose declared ASS track is missing passed the picture gate"


def _small_reel(tmp_path, media, shot, ass=None, name="reel"):
    plan = write_plan(str(tmp_path / f"{name}.json"), [shot], audio=media.song_take,
                      ass=ass or "", fixture=True)
    out = str(tmp_path / f"{name}.mp4")
    a = run_tool("assemble.py", plan, "--out", out)
    assert a.returncode == 0, a.stdout + a.stderr
    return plan, out


def test_a_black_frame_in_the_middle_of_the_reel_fails_qc(tmp_path, media):
    """C29: blackdetect has to be read at a log level that keeps its report."""
    from fixtures_media import make_flat_panel
    img = str(tmp_path / "flat.jpg"); make_flat_panel(img, w=640, h=360)
    plan, base = _small_reel(tmp_path, media,
                             dict(image=img, dur=1.2, move="push", zoom=0.05, text_zone="ml"))
    bad = str(tmp_path / "black.mp4")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", "color=c=black:s=640x360:d=0.6:r=30", "-i", base,
                        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]",
                        "-c:v", "libx264", "-crf", "20", bad], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-800:]
    q = run_tool("qc.py", bad, "--plan", plan)
    assert q.returncode != 0, q.stdout
    assert "black frames" in q.stdout


@pytest.mark.xfail(reason="the face test only runs on panels that declare faces, so a plan with no "
                          "faces declared passes with the words over a face", strict=False)
def test_words_over_an_undeclared_face_do_not_pass(tmp_path, media):
    from fixtures_media import make_panel
    img = str(tmp_path / "face.jpg"); make_panel(img, w=640, h=360, ink_side="right")
    shot = dict(image=img, dur=1.5, move="push", zoom=0.05, text_zone="mr")   # no "faces" key
    plan, out = _small_reel(tmp_path, media, shot, name="noface")
    g = run_tool("picture_gate.py", out, "--plan", plan, "--ass", "")
    assert g.returncode != 0, "a caption over an undeclared face passed the picture gate"


@pytest.mark.skip(reason="needs a beat grid the fixture track does not provide a gate for yet; the "
                         "uniform-grid and no-shot-under-0.7s controls belong with rhythm_gate's "
                         "policy, which is integration's file")
def test_a_uniform_grid_is_not_a_rhythm():
    pass


@pytest.mark.skip(reason="no palette gate exists yet, so a cool blue recolour of the paper passes "
                         "every current check; the control lands with the palette gate")
def test_a_cool_blue_recolour_does_not_pass():
    pass
