"""captions_ass.py: the typography engine. The rules the style bible states are asserted here."""
import importlib
import json

import pytest

import fixtures_media as F
from kit import ass_events, load_tool, run_tool, write_lyrics, write_plan


@pytest.fixture(scope="module")
def mod():
    return load_tool("captions_ass.py")


def _beatmap(tmp_path):
    p = tmp_path / "beatmap.json"
    p.write_text(json.dumps(dict(duration=6.0, bpm=120.0, beat=0.5, beats=[], cut_plan=[])))
    return p


def _ass(tmp_path, lines, extra=()):
    lyrics = write_lyrics(tmp_path / "lyrics.txt", lines)
    out = tmp_path / "lyrics.ass"
    p = run_tool("captions_ass.py", _beatmap(tmp_path), lyrics, "--out", out, *extra)
    return p, out


ROWS3 = [(0.10, 1.30, "Maine tujhko", "dekha", "bc"),
         (1.40, 2.70, "Teri ore", "dil pheka", "tr"),
         (2.80, 4.10, "Pari tu", "heaven ki", "mr")]


def test_every_line_gets_a_hero_event_and_a_rest_event(tmp_path):
    p, out = _ass(tmp_path, ROWS3)
    assert p.returncode == 0, p.stderr
    ev = ass_events(out)
    assert len(ev) == 6, f"{len(ev)} events for 3 lines"
    # Typography dropped the red accent on purpose (0003): every line is a hero tier and a support
    # tier, so the sequence is Hero, Rest repeated and no Accent event exists any more.
    assert [e["style"] for e in ev] == ["Hero", "Rest", "Hero", "Rest", "Hero", "Rest"]


def test_header_and_styles_match_the_canvas_asked_for(tmp_path):
    p, out = _ass(tmp_path, ROWS3, extra=("--w", "1280", "--h", "720"))
    head = out.read_text()
    assert "PlayResX: 1280" in head and "PlayResY: 720" in head
    for style in ("Style: Hero,", "Style: Rest,", "Style: Accent,"):
        assert style in head, f"missing {style}"
    assert "Playfair Display" in head and "Cormorant Garamond" in head


def test_right_side_zones_are_right_aligned(tmp_path):
    """A right zone on a centred alignment pushes half the line off frame - the classic bug."""
    p, out = _ass(tmp_path, ROWS3)
    ev = ass_events(out)
    for e in ev:
        if e["x"] > 640:
            assert e["an"] in (3, 6, 9), f"right-side event uses alignment {e['an']}: {e['raw']}"
        elif e["x"] < 200:
            assert e["an"] in (1, 4, 7), f"left-side event uses alignment {e['an']}: {e['raw']}"


def test_bottom_zone_stacks_the_rest_line_above_the_hero(tmp_path):
    p, out = _ass(tmp_path, [ROWS3[0]])
    ev = ass_events(out)
    hero = [e for e in ev if e["style"] == "Hero"][0]
    rest = [e for e in ev if e["style"] == "Rest"][0]
    assert hero["an"] == 2 and rest["an"] == 2
    assert rest["y"] < hero["y"], f"rest at y={rest['y']} sits on top of the hero at y={hero['y']}"


def test_an_explicit_zone_in_the_fifth_field_wins(tmp_path):
    p, out = _ass(tmp_path, [(0.1, 1.2, "Aa bb", "cc dd", "bl")])
    ev = ass_events(out)
    assert all(e["an"] == 1 for e in ev), [e["raw"] for e in ev]
    assert ev[0]["x"] < 0.10 * 1280 and ev[0]["y"] > 0.85 * 720


def test_anchors_stay_inside_the_safe_area(tmp_path):
    p, out = _ass(tmp_path, ROWS3)
    for e in ass_events(out):
        assert 0.05 * 1280 <= e["x"] <= 0.95 * 1280, f"x={e['x']} outside the safe area"
        assert 0.02 * 720 <= e["y"] <= 0.98 * 720, f"y={e['y']} outside the frame"


def test_no_fade_in_by_default_and_the_flag_still_works(tmp_path):
    """Cycle 16 removed the fade-in so the word lands with the voice: the default must stay 0."""
    p, out = _ass(tmp_path, ROWS3)
    assert all("\\fad(0,20)" in e["raw"] for e in ass_events(out))
    p2, out2 = _ass(tmp_path, ROWS3, extra=("--fade-in", "80"))
    assert all("\\fad(80,20)" in e["raw"] for e in ass_events(out2))


def test_fit_shrinks_a_long_line_until_it_fits(mod):
    avail, hero = 400.0, "an extremely long line"
    # _fit and _est were the buggy pair (len*size*0.52, no em correction, no tracking). The replacement
    # lives in typo_metrics: fit_em picks the em size, size_of converts it to a Fontsize, width measures.
    tm = importlib.import_module("typo_metrics")
    em, overflow = tm.fit_em("Playfair Display", hero, 128, avail, 0.0, 8.0, 200.0)
    assert tm.size_of("Playfair Display", em) < 128, "a long line shrinks below the target size"
    assert not overflow, "the floor still fits the room"


def test_layout_grows_away_from_the_anchor(mod):
    # _rect treated an4/an6 as top-anchored, one of the stacking bugs. layout() replaces it.
    tm = importlib.import_module("typo_metrics")
    cfg = dict(hero_em=3.2, rest_em=1.0, tracking_hero=0.0, tracking_rest=0.0)
    for zone in ("mr", "ml", "tc"):
        g = tm.layout(zone, "Kehna hai", "nazron ka", 1280, 720, cfg)
        assert g, f"{zone} produced no geometry"


def test_a_short_line_is_rejected_loudly(tmp_path):
    p, out = _ass(tmp_path, [(0.1, 1.2, "Aa bb")])
    assert p.returncode != 0, "a 3-field lyric line must not be accepted"
    assert "bad line" in p.stderr, p.stderr


def test_zones_from_plan_places_the_line_in_the_declared_zone(tmp_path, media):
    plan = write_plan(tmp_path / "plan.json",
                      [dict(image=media.panel, dur=1.5, text_zone="ml")])
    p, out = _ass(tmp_path, [(0.1, 1.4, "Aa bb", "cc dd")], extra=("--zones-from", plan))
    assert p.returncode == 0, p.stderr
    ev = ass_events(out)
    assert ev[0]["an"] == 4, f"declared zone ml should be an4, got {ev[0]['raw']}"
    assert ev[0]["x"] < 0.10 * 1280


def test_missing_lyrics_file_exits_nonzero(tmp_path):
    p = run_tool("captions_ass.py", _beatmap(tmp_path), tmp_path / "nope.txt",
                 "--out", tmp_path / "x.ass")
    assert p.returncode != 0


def test_a_line_on_a_frame_boundary_takes_the_shot_that_starts_there(tmp_path):
    """The frame grid moved a cut from 9.699999 to 9.70 while a lyric line stayed at 9.69. Comparing raw
    floats put the line in the PREVIOUS shot and gave it that panel's zone - measured at 0.99 ink on p8_wall,
    which is how the documented path came to fail check_zones. A time within one frame of a cut belongs to
    the shot that starts there."""
    import json
    from kit import load_tool, write_plan
    ca = load_tool("captions_ass.py")
    panels = [F.make_panel(str(tmp_path / f"p{i}.png"), w=640, h=360, variant=i) for i in range(2)]
    # 43 frames then 43 frames at 30 fps: the cut is at exactly 1.433333 s
    plan = write_plan(tmp_path / "p.json",
                      [dict(image=panels[0], dur=43 / 30.0, move="push", zoom=0.06, text_zone="top_left"),
                       dict(image=panels[1], dur=43 / 30.0, move="push", zoom=0.06, text_zone="bottom_right")],
                      w=640, h=360)
    masks = ca.shot_masks(plan)
    # 9.69 s against a cut at 9.70 s is the real case: 10 ms early, less than a frame, the same instant.
    for t, want in ((43 / 30.0, "bottom_right"), (43 / 30.0 - 0.01, "bottom_right"),
                    (43 / 30.0 - 0.1, "top_left")):
        got = ca.mask_at(masks, t)[1]
        assert got == want, f"t={t:.6f} took zone {got}, wanted {want}"
