"""Shared fixtures for the kit's test suite.

Every media file is generated at test time from tests/fixtures_media.py, so the suite needs no
committed audio, no example panels and no network. The tools are exercised as the user runs them:
a real subprocess, real files, real exit codes.
"""
import json, os, sys
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fixtures_media as F  # noqa: E402
from kit import FONTS, ROOT, parse_qc, run_tool, stream_info, write_plan  # noqa: E402,F401


# ---------------------------------------------------------------- media fixtures
class Media:
    pass


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("media")
    m = Media(); m.dir = str(d)

    # 13 sung phrases with known ground truth, for vocal_align accuracy
    m.durs13 = [1.25, 1.15, 1.20, 1.10, 1.05, 1.30, 1.20, 1.10, 1.25, 1.15, 1.20, 1.10, 1.20]
    m.spans13 = F.phrase_spans(m.durs13)
    m.song13 = str(d / "song13.wav")
    F.synth_song(m.song13, m.spans13)
    m.lines13 = F.LINES13
    m.lines13_path = str(d / "lines13.txt")
    with open(m.lines13_path, "w") as f:
        f.write("\n".join(m.lines13) + "\n")

    # 10 sung phrases at 1.5 s for the small end-to-end reel: long enough for the documented
    # 15-20 s band, and a phrase length the valley detector reads cleanly (1.6 s splits in two)
    m.durs_take = [1.5] * 10
    m.spans_take = F.phrase_spans(m.durs_take, gap=0.15)
    m.song_take = str(d / "song_take.wav")
    F.synth_song(m.song_take, m.spans_take)
    m.lines_take = F.LINES_TAKE
    m.lines_take_path = str(d / "lines_take.txt")
    with open(m.lines_take_path, "w") as f:
        f.write("\n".join(m.lines_take) + "\n")

    m.click120 = str(d / "click120.wav"); F.click_track(m.click120, bpm=120.0, dur=8.0)
    m.ql = str(d / "quiet_loud.wav"); m.ql_info = F.quiet_then_loud(m.ql)

    m.panel = str(d / "panel.jpg"); F.make_panel(m.panel, ink_side="right")
    m.panel_left = str(d / "panel_left.jpg"); F.make_panel(m.panel_left, ink_side="left")
    m.flat = str(d / "flat.jpg"); F.make_flat_panel(m.flat)
    m.hatch = str(d / "hatch.jpg"); F.make_hatch_panel(m.hatch)

    m.cut_video = str(d / "cuts.mp4"); F.make_cut_video(m.cut_video, n_shots=4, dur=0.8)
    return m


@pytest.fixture(scope="session")
def plan_take(tmp_path_factory, media):
    """A 10-shot 640x360 plan whose zones are clean and whose audio has 10 sung phrases.

    Each panel is drawn with variant=i so no two shots are the same picture, and each shot
    takes its length from the fixture audio (media.durs_take) so the cuts land on the sung
    phrases the lyric file describes.
    """
    d = tmp_path_factory.mktemp("tinyplan")
    shots = []
    for i in range(10):
        img = str(d / f"p{i}.jpg")
        F.make_panel(img, w=640, h=360, ink_side="right", variant=i)
        shots.append(dict(image=img, dur=media.durs_take[i], move="push", zoom=0.07, text_zone="ml"))
    plan = str(d / "plan.json")
    write_plan(plan, shots, audio=media.song_take, ass=str(d / "lyrics.ass"),
               lyrics=dict(file=media.lines_take_path, audio_sha256="PENDING", title="fixture"),
               fixture=True)
    return plan


@pytest.fixture(scope="session")
def pipeline_take(tmp_path_factory, media, plan_take):
    """The whole documented chain on the 10-shot plan: one command, gated, rendered, qc'd."""
    d = tmp_path_factory.mktemp("pipeline_take")
    out = str(d / "reel.mp4")
    p = run_tool("make_reel.py", plan_take, "--lines", media.lines_take_path, "--out", out,
                 "--beatmap", str(d / "beatmap.json"))
    return dict(plan=plan_take, out=out, rc=p.returncode, stdout=p.stdout, stderr=p.stderr,
                qc=parse_qc(p.stdout), exists=os.path.exists(out))
