"""Known defects, pinned. Each one asserts the behaviour the docs promise, and is expected to fail.

Marked xfail (not skipped) on purpose: the suite stays green, the defect is written down with the
file and line that causes it, and the moment someone fixes it the test reports XPASS so the marker
gets removed instead of quietly hiding a fix.
"""
import json

import numpy as np
import pytest

import fixtures_media as F
from kit import load_tool, run_tool, write_lyrics, write_plan


@pytest.mark.xfail(reason="check_zones.py:25 crops by max(zoom, 1.0): zoom is a travel of zoom x "
                          "frame, so the gate scores an uncropped panel while assemble.py shows "
                          "1+zoom. Fix: max(1.0 + zoom, ...), as captions_ass.py:56 does.",
                   strict=False)
def test_check_zones_scores_the_framing_the_video_shows(media):
    cz = load_tool("check_zones.py")
    with_zoom = cz.subject_mask(media.panel, zoom=0.07, move="in")
    without = cz.subject_mask(media.panel, zoom=0.0, move="in")
    assert not np.allclose(with_zoom, without), "zoom 0.07 changed nothing in the scored mask"


@pytest.mark.xfail(reason="make_reel.py:4 advertises [--skip-study] but argparse (line 33-39) "
                          "never defines it, so the documented invocation exits 2.",
                   strict=False)
def test_make_reel_accepts_the_skip_study_flag_it_documents(tmp_path, media):
    plan = write_plan(tmp_path / "plan.json", [dict(image=media.panel, dur=1.5)], audio=media.song8)
    p = run_tool("make_reel.py", plan, "--skip-study", "--out", tmp_path / "x.mp4")
    assert p.returncode != 2, "--skip-study is documented in the usage line but rejected"


@pytest.mark.xfail(reason="vocal_align.py:196 reads a.song_title, which argparse never sets, so "
                          "--song is a dead flag and meta.title is always the file path.",
                   strict=False)
def test_vocal_align_records_the_song_title_it_was_given(tmp_path, media):
    out, meta = tmp_path / "l.txt", tmp_path / "l.json"
    p = run_tool("vocal_align.py", media.song13, media.lines13_path, "--out", out,
                 "--meta", meta, "--song", "Maine Tujhko Dekha")
    assert p.returncode == 0, p.stderr
    assert json.loads(meta.read_text())["title"] == "Maine Tujhko Dekha"


@pytest.mark.xfail(reason="plan_from_lyrics.py:11 promises a line longer than --max is 'split into "
                          "two shots'; lines 29-31 clamp it to --max instead, so a 4 s line plays "
                          "over one 2.6 s panel and the reel runs short.",
                   strict=False)
def test_a_line_longer_than_max_is_split_into_two_shots(tmp_path):
    plan = write_plan(tmp_path / "plan.json",
                      [dict(image="panels/p0.jpg", dur=1.4), dict(image="panels/p1.jpg", dur=1.4)])
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.0, 4.0, "A", "b")])
    assert run_tool("plan_from_lyrics.py", plan, "--lyrics", lyrics).returncode == 0
    shots = json.loads(open(plan).read())["shots"]
    assert len(shots) == 2 and abs(sum(s["dur"] for s in shots) - 4.0) < 0.05


@pytest.mark.xfail(reason="hook_finder.py:87 unpacks best=None when the file is shorter than "
                          "--len, so a short clip dies with a TypeError traceback instead of "
                          "saying the clip is too short for a hook window.",
                   strict=False)
def test_hook_finder_explains_audio_shorter_than_the_window(tmp_path):
    short = str(tmp_path / "short.wav")
    F.click_track(short, bpm=100.0, dur=4.0)
    p = run_tool("hook_finder.py", short)
    assert p.returncode != 0
    assert "Traceback" not in p.stderr, "a user error should not surface as a Python traceback"


@pytest.mark.xfail(reason="qc.py:46 gates duration 10-21 s while SKILL.md rule 1 and "
                          "references/qc-checklist.md both say 15-20 s, so a 12 s reel passes a "
                          "gate that claims to enforce the format's length.",
                   strict=False)
def test_qc_rejects_a_reel_shorter_than_the_documented_fifteen_seconds(tmp_path, media):
    video = F.make_flat_video(str(tmp_path / "twelve.mp4"), 12.0)
    plan = write_plan(tmp_path / "plan.json", [dict(image=media.panel, dur=1.5) for _ in range(8)],
                      w=320, h=180, ass="build/l.ass", fixture=True)
    p = run_tool("qc.py", video, "--plan", plan)
    assert p.returncode == 1, "the documented band is 15-20 s, so 12 s should fail"


@pytest.mark.xfail(reason="check_zones.py:42-52 builds the text box from the style's raw sizes and "
                          "never applies the shrink captions_ass.py:81-84 applies, so on a canvas "
                          "narrower than the line the gate scores a box wider than the glyphs "
                          "that will be drawn.",
                   strict=False)
def test_check_zones_box_matches_the_glyphs_that_get_drawn():
    cz = load_tool("check_zones.py")
    ca = load_tool("captions_ass.py")
    st = ca.STYLES["paper"]
    w, h = 320, 180
    hero, rest, zone = "Test line", "alpha beta", "tl"
    x0, x1, y0, y1 = cz.box(zone, hero, rest, w, h)
    x = cz.ZONES[zone][0] / 100.0 * w
    avail = w - x - 16
    hs = ca._fit(hero, int(st["hero_size"] * min(1.0, 10.0 / max(4, len(hero)))), avail)
    rs = ca._fit(rest, int(st["rest_size"] * min(1.0, 22.0 / max(6, len(rest)))), avail)
    drawn = max(ca._est(hero, hs), ca._est(rest, rs)) / w
    assert (x1 - x0) == pytest.approx(drawn, abs=0.03)


@pytest.mark.xfail(reason="qc.py:123 runs blackdetect under -v error, and blackdetect logs its "
                          "black_start lines at info level, so the black-frame check can never "
                          "fire - the same way the loudness gate was silently passing before "
                          "qc.py:127 added -hide_banner -nostats. Fix: drop -v error there (or "
                          "raise the log level) so the stderr it greps actually contains the lines.",
                   strict=False)
def test_qc_fails_a_reel_with_black_frames(tmp_path, media):
    video = F.make_flat_video(str(tmp_path / "black.mp4"), 12.0, black=(3.0, 4.0))
    plan = write_plan(tmp_path / "plan.json", [dict(image=media.panel, dur=1.5) for _ in range(8)],
                      w=320, h=180, ass="build/l.ass", fixture=True)
    p = run_tool("qc.py", video, "--plan", plan)
    assert p.returncode == 1, "a second of black frames must fail the ship gate"
    assert "black frames" in p.stdout
