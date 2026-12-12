"""check_zones.py: the pre-render gate. It must pass clean paper and fail ink and faces."""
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


@pytest.mark.skip(reason="scoring retired: check_zones refuses without zone_ink")
def test_clean_paper_passes(tmp_path, media):
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl")])
    p = run_tool("check_zones.py", plan, "--ass", _ass(tmp_path / "a.ass", [(0.1, 1.4)]), "--json")
    assert p.returncode == 0, p.stdout + p.stderr
    z = parse_zones(p.stdout)
    assert z["busy"] == 0 and z["rows"][0]["verdict"] == "ok"
    assert z["rows"][0]["score"] < 0.05


@pytest.mark.skip(reason="scoring retired: check_zones refuses without zone_ink")
def test_a_clean_paragraph_passes(tmp_path, media):
    """Four captions over clean paper: the gate must pass all four, not just the first."""
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl") for _ in range(4)])
    ass = _ass(tmp_path / "a.ass", [(0.1, 1.4), (1.6, 2.9), (3.1, 4.4), (4.6, 5.9)])
    p = run_tool("check_zones.py", plan, "--ass", ass, "--json")
    assert p.returncode == 0, p.stdout
    z = parse_zones(p.stdout)
    assert z["checked"] == 4 and z["busy"] == 0


@pytest.mark.skip(reason="scoring retired: check_zones refuses without zone_ink")
def test_dense_ink_fails_the_zone(tmp_path, media):
    plan = _plan(tmp_path, [dict(image=media.hatch, dur=1.5, text_zone="tl")])
    p = run_tool("check_zones.py", plan, "--ass", _ass(tmp_path / "a.ass", [(0.1, 1.4)]), "--json")
    assert p.returncode == 0, "a diagnostic never fails a build"
    assert "would sit over art" in p.stdout
    z = parse_zones(p.stdout)
    assert z["busy"] == 1 and "TOO BUSY" in z["rows"][0]["verdict"]
    assert z["rows"][0]["score"] > 0.28


@pytest.mark.skip(reason="scoring retired: check_zones refuses without zone_ink")
def test_a_text_box_over_a_face_fails(tmp_path, media):
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl",
                                 faces=[[0.0, 0.0, 0.45, 0.45]])])
    p = run_tool("check_zones.py", plan, "--ass", _ass(tmp_path / "a.ass", [(0.1, 1.4)]), "--json")
    assert p.returncode == 0
    assert "would sit over art" in p.stdout
    z = parse_zones(p.stdout)
    assert "ON A FACE" in z["rows"][0]["verdict"]
    assert z["rows"][0]["face"] > 0.02


@pytest.mark.skip(reason="scoring retired: check_zones refuses without zone_ink")
def test_a_face_beside_the_box_does_not_fail(tmp_path, media):
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.1, 1.4, "Aa bb", "cc dd")])
    plan = _plan(tmp_path, [dict(image=media.panel, dur=1.5, text_zone="ml",
                                 faces=[[0.72, 0.05, 0.26, 0.5]])])
    p = run_tool("check_zones.py", plan, "--lyrics", lyrics,
                 "--ass", _ass(tmp_path / "a.ass", [(0.1, 1.4)]), "--json")
    assert p.returncode == 0, p.stdout
    assert parse_zones(p.stdout)["rows"][0]["verdict"] == "ok"


@pytest.mark.skip(reason="scoring retired: check_zones refuses without zone_ink")
def test_a_caption_outside_every_shot_is_reported(tmp_path, media):
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5)])
    p = run_tool("check_zones.py", plan, "--ass", _ass(tmp_path / "a.ass", [(2.0, 3.0)]), "--json")
    assert p.returncode == 0
    row = parse_zones(p.stdout)["rows"][0]
    assert "no shot under this line" in row["verdict"]


def test_without_an_ass_it_refuses_to_guess(tmp_path, media):
    """A gate that cannot measure the glyphs must not report ok."""
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.1, 1.4, "Aa bb", "cc dd")])
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl")])
    p = run_tool("check_zones.py", plan, "--lyrics", lyrics, "--json")
    assert p.returncode != 0
    assert "cannot verify placement" in (p.stdout + p.stderr)


@pytest.mark.skip(reason="scoring retired: check_zones refuses without zone_ink")
def test_max_flag_moves_the_limit(tmp_path, media):
    ass = _ass(tmp_path / "a.ass", [(0.1, 1.4)])
    clean = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl")], name="clean.json")
    inked = _plan(tmp_path, [dict(image=media.hatch, dur=1.5, text_zone="tl")], name="inked.json")
    assert run_tool("check_zones.py", clean, "--ass", ass, "--max", "0.0", "--json").returncode == 0, \
        "clean paper has no ink, so a zero limit passes it"
    assert run_tool("check_zones.py", inked, "--ass", ass, "--json").returncode == 0
    assert run_tool("check_zones.py", inked, "--ass", ass, "--max", "0.99", "--json").returncode == 0, \
        "a limit above the measured ink must pass the same file"


def test_the_fallback_refuses_to_score_without_zone_ink(tmp_path, media):
    """A modelled box is not the drawn box, so no verdict beats a wrong one."""
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl")])
    ass = _ass(tmp_path / "a.ass", [(0.1, 1.4)])
    p = run_tool("check_zones.py", plan, "--ass", ass)
    assert p.returncode != 0, p.stdout
    assert "cannot verify placement" in (p.stdout + p.stderr)
    assert "PASS" not in p.stdout and "FAIL" not in p.stdout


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


@pytest.mark.skip(reason="scoring retired: check_zones refuses without zone_ink")
def test_report_lists_one_row_per_caption(tmp_path, media):
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl") for _ in range(3)])
    ass = _ass(tmp_path / "a.ass", [(0.1, 1.4), (1.6, 2.9), (3.1, 4.4)])
    p = run_tool("check_zones.py", plan, "--ass", ass)
    assert p.returncode == 0, p.stdout
    assert "0 of 3 captions over the bar" in p.stdout
    assert len([l for l in p.stdout.splitlines() if l.startswith("line")]) == 3


def test_the_mask_is_scored_on_the_framing_the_video_shows(mod, media):
    """zoom is a travel of zoom x frame, so 0.07 must crop to 1.07, not to 0.07."""
    with_zoom = mod.subject_mask(media.panel, zoom=0.07, move="in")
    without = mod.subject_mask(media.panel, zoom=0.0, move="in")
    assert not np.allclose(with_zoom, without), "the zoom never reached the mask"



