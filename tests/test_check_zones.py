"""check_zones.py: the pre-render gate. It must pass clean paper and fail ink and faces."""
import json

import numpy as np
import pytest

from kit import load_tool, parse_zones, run_tool, write_lyrics, write_plan


@pytest.fixture(scope="module")
def mod():
    return load_tool("check_zones.py")


def _plan(tmp_path, shots, name="plan.json"):
    return write_plan(tmp_path / name, shots)


def test_clean_paper_passes(tmp_path, media):
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl")])
    p = run_tool("check_zones.py", plan, "--json")
    assert p.returncode == 0, p.stdout + p.stderr
    z = parse_zones(p.stdout)
    assert z["busy"] == 0 and z["rows"][0]["verdict"] == "ok"
    assert z["rows"][0]["score"] < 0.05


def test_dense_ink_fails_the_zone(tmp_path, media):
    plan = _plan(tmp_path, [dict(image=media.hatch, dur=1.5, text_zone="tl")])
    p = run_tool("check_zones.py", plan, "--json")
    assert p.returncode == 1, "hatched ink under the words must fail the gate"
    z = parse_zones(p.stdout)
    assert z["busy"] == 1 and "TOO BUSY" in z["rows"][0]["verdict"]
    assert z["rows"][0]["score"] > 0.28


def test_a_text_box_over_a_face_fails(tmp_path, media):
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl",
                                 faces=[[0.0, 0.0, 0.45, 0.45]])])
    p = run_tool("check_zones.py", plan, "--json")
    assert p.returncode == 1
    z = parse_zones(p.stdout)
    assert "ON A FACE" in z["rows"][0]["verdict"]
    assert z["rows"][0]["face"] > 0.02


def test_a_face_beside_the_box_does_not_fail(tmp_path, media):
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.1, 1.4, "Aa bb", "cc dd")])
    plan = _plan(tmp_path, [dict(image=media.panel, dur=1.5, text_zone="ml",
                                 faces=[[0.72, 0.05, 0.26, 0.5]])])
    p = run_tool("check_zones.py", plan, "--lyrics", lyrics, "--json")
    assert p.returncode == 0, p.stdout
    assert parse_zones(p.stdout)["rows"][0]["verdict"] == "ok"


def test_a_shot_without_a_zone_is_reported_not_failed(tmp_path, media):
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5)])
    p = run_tool("check_zones.py", plan, "--json")
    assert p.returncode == 0
    row = parse_zones(p.stdout)["rows"][0]
    assert row["zone"] is None and row["verdict"] == "no zone declared"


def test_max_flag_moves_the_limit(tmp_path, media):
    plan = _plan(tmp_path, [dict(image=media.panel, dur=1.5, text_zone="mr")])
    loose = run_tool("check_zones.py", plan, "--json")
    tight = run_tool("check_zones.py", plan, "--json", "--max", "0.0")
    assert loose.returncode == 0, loose.stdout
    assert tight.returncode == 1, "--max 0.0 must reject any ink under the box"


def test_the_box_follows_the_words_that_will_be_drawn(mod):
    """A longer hero word must widen the scored box, or the gate is scoring the wrong rectangle."""
    small = mod.box("tl", "Aa", "bb", 1280, 720)
    big = mod.box("tl", "Extraordinarily", "bb", 1280, 720)
    assert (big[1] - big[0]) > (small[1] - small[0])
    for b in (small, big):
        assert 0.0 <= b[0] < b[1] <= 1.0 and 0.0 <= b[2] < b[3] <= 1.0


def test_report_lists_one_row_per_shot(tmp_path, media):
    plan = _plan(tmp_path, [dict(image=media.flat, dur=1.5, text_zone="tl"),
                            dict(image=media.panel, dur=1.5, text_zone="ml"),
                            dict(image=media.panel, dur=1.5, text_zone="br")])
    p = run_tool("check_zones.py", plan)
    assert p.returncode == 0
    assert "0 of 3 zones" in p.stdout
    assert len([l for l in p.stdout.splitlines() if l.startswith("shot")]) == 3


def test_the_mask_is_scored_on_the_framing_the_video_shows(mod, media):
    """zoom is a travel of zoom x frame, so 0.07 must crop to 1.07, not to 0.07."""
    with_zoom = mod.subject_mask(media.panel, zoom=0.07, move="in")
    without = mod.subject_mask(media.panel, zoom=0.0, move="in")
    assert not np.allclose(with_zoom, without), "the zoom never reached the mask"


def test_the_scored_box_is_the_box_that_gets_drawn(mod):
    """On a canvas narrower than the line, the gate must shrink like captions_ass.py does."""
    ca = load_tool("captions_ass.py")
    st = ca.STYLES["paper"]
    w, h, hero, rest, zone = 320, 180, "Test line", "alpha beta", "tl"
    x0, x1, y0, y1 = mod.box(zone, hero, rest, w, h)
    x = mod.ZONES[zone][0] / 100.0 * w
    avail = w - x - 16
    hs = ca._fit(hero, int(st["hero_size"] * min(1.0, 10.0 / max(4, len(hero)))), avail)
    rs = ca._fit(rest, int(st["rest_size"] * min(1.0, 22.0 / max(6, len(rest)))), avail)
    drawn = max(ca._est(hero, hs), ca._est(rest, rs)) / w
    assert (x1 - x0) == pytest.approx(drawn, abs=0.03)
    assert mod.box(zone, hero, rest, 1280, 720)
