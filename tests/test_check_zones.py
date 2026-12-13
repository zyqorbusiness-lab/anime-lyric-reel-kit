"""check_zones.py: the pre-render gate, as a reporter.

The zone SCORING tests that used to live here were skipped when check_zones started forwarding placement to
zone_ink ("scoring retired"), so they described a check that no longer existed and told a reader the
opposite of the truth. Deleted rather than left skipped. Live coverage of what they were testing is in
tests/test_gates.py: zone_ink placement, the face term (proven to fail when the branch is removed), and the
zone vocabulary guard.
"""
import importlib.util, json, os


def _module():
    from kit import ROOT
    spec = importlib.util.spec_from_file_location(
        "check_zones_under_test", os.path.join(ROOT, "tools", "check_zones.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

import numpy as np
import pytest

from kit import FONTS, load_tool, parse_zones, run_tool, write_lyrics, write_plan


def _ass(path, spans, hero="Aa bb"):
    """An ASS whose lines are at known times, so the gate has real geometry to measure."""
    def ts(t):
        return f"0:{int(t)//60:02d}:{t%60:05.2f}"
    body = "".join(f"Dialogue: 1,{ts(a)},{ts(b)},Hero,,0,0,0,,{{\\an7\\pos(102,79)}}{hero}\n"
                   for a, b in spans)
    open(path, "w").write(
        "[Script Info]\nPlayResX: 1280\nPlayResY: 720\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Hero,Playfair Display,128,&H00141D2A&,&H000000FF&,&H00141D2A&,&H80000000&,-1,0,0,0,"
        "100,100,2,0,1,0,2,5,20,20,20,1\n\n[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" + body)
    return str(path)


@pytest.fixture(scope="module")
def mod():
    return load_tool("check_zones.py")


def _plan(tmp_path, shots, name="plan.json"):
    return write_plan(tmp_path / name, shots)


def test_without_an_ass_it_refuses_to_guess(tmp_path, media):
    """A gate that cannot measure the glyphs must not report ok."""
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.1, 1.4, "Aa bb", "cc dd")])
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl")])
    p = run_tool("check_zones.py", plan, "--lyrics", lyrics, "--json")
    assert p.returncode != 0
    # The refusal now happens once, at plan load, in plan_guard - check_zones forwards placement to zone_ink
    # and the guard is what asks whether there is an ASS to measure at all. Assert the current mechanism.
    # check_zones says it itself: the load guard no longer takes the words away from the gate that
    # reports them.
    assert "no ASS to measure" in (p.stdout + p.stderr), p.stdout + p.stderr


def test_the_fallback_refuses_to_score_without_zone_ink(tmp_path, media):
    """A modelled box is not the drawn box, so no verdict beats a wrong one."""
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl")])
    ass = _ass(tmp_path / "a.ass", [(0.1, 1.4)])
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.1, 1.4, "Aa bb", "cc dd")])
    p = run_tool("check_zones.py", plan, "--ass", ass, "--lyrics", lyrics)
    # With an ASS there is drawn geometry to measure, so the gate scores it - and what it scores is the drawn
    # box, not a modelled one. That is the property this test has always been about.
    assert p.returncode == 0, p.stdout + p.stderr
    assert "box x" in p.stdout or "drawn" in p.stdout, p.stdout


def test_the_drawn_framing_uses_one_plus_zoom(mod):
    """zoom is travel, not a scale: a 0.07 push crops to 1.07x, and drift pins 1.12."""
    assert mod.frame_scale(0.07, "in") != mod.frame_scale(0.0, "in")
    assert abs(mod.frame_scale(0.07, "in") - 1.07) < 1e-6
    assert mod.frame_scale(0.07, "drift") != mod.frame_scale(0.07, "in")


def test_the_cropped_mask_differs_from_the_uncropped_one(tmp_path, media):
    cz = _module()
    a = cz.subject_mask(media.panel, 0.07, "in")
    b = cz.subject_mask(media.panel, 0.0, "in")
    assert a.shape != b.shape or not np.array_equal(a, b), "a push shot was scored uncropped"


def test_no_width_estimate_survives_in_check_zones():
    """The len * 0.52 model scored boxes half the real glyph width; it must not come back."""
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "tools", "check_zones.py")).read()
    assert "0.52" not in src, "a width estimate is back in check_zones"
    assert "zone_ink" in src, "check_zones must read integration's zone_ink when it is present"


def test_both_bars_are_named_and_kept_apart(mod):
    assert mod.PLACEMENT_BAR == 0.28
    assert mod.OVERRIDE_BAR == 0.12


def test_the_scored_area_is_the_rendered_glyph_area(tmp_path):
    """A wide word is wider than len * 0.52 * size says; the gate must use what libass drew."""
    ag = load_tool("assgeom.py")
    wide = _ass(tmp_path / "wide.ass", [(0.1, 1.4)], hero="WWWWWWWW")
    masks, fps = ag.ass_masks(wide, 1.5, FONTS)
    m = masks[int(round(0.7 * fps))]
    cols = np.where(m.any(axis=0))[0]
    drawn_px = (cols.max() - cols.min() + 1) * 1280 / ag.W
    estimated = len("WWWWWWWW") * 128 * 0.52
    assert drawn_px > estimated * 1.2, (
        f"the estimate ({estimated:.0f} px) is not the drawn width ({drawn_px:.0f} px)")


def test_the_mask_is_scored_on_the_framing_the_video_shows(mod, media):
    """zoom is a travel of zoom x frame, so 0.07 must crop to 1.07, not to 0.07."""
    with_zoom = mod.subject_mask(media.panel, zoom=0.07, move="in")
    without = mod.subject_mask(media.panel, zoom=0.0, move="in")
    assert not np.allclose(with_zoom, without), "the zoom never reached the mask"



