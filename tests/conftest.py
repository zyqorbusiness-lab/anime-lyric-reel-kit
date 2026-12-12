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

    # 8 sung phrases for the small end-to-end reel
    m.durs8 = [1.5] * 8
    m.spans8 = F.phrase_spans(m.durs8, gap=0.15)
    m.song8 = str(d / "song8.wav")
    F.synth_song(m.song8, m.spans8)
    m.lines8 = F.LINES8
    m.lines8_path = str(d / "lines8.txt")
    with open(m.lines8_path, "w") as f:
        f.write("\n".join(m.lines8) + "\n")

    m.click120 = str(d / "click120.wav"); F.click_track(m.click120, bpm=120.0, dur=8.0)
    m.ql = str(d / "quiet_loud.wav"); m.ql_info = F.quiet_then_loud(m.ql)

    m.panel = str(d / "panel.jpg"); F.make_panel(m.panel, ink_side="right")
    m.panel_left = str(d / "panel_left.jpg"); F.make_panel(m.panel_left, ink_side="left")
    m.flat = str(d / "flat.jpg"); F.make_flat_panel(m.flat)
    m.hatch = str(d / "hatch.jpg"); F.make_hatch_panel(m.hatch)

    m.cut_video = str(d / "cuts.mp4"); F.make_cut_video(m.cut_video, n_shots=4, dur=0.8)
    return m


@pytest.fixture(scope="session")
def tiny_plan(tmp_path_factory, media):
    """An 8-shot 640x360 plan whose zones are clean and whose audio has 8 sung phrases."""
    d = tmp_path_factory.mktemp("tinyplan")
    shots = []
    for i in range(8):
        img = str(d / f"p{i}.jpg")
        F.make_panel(img, w=640, h=360, ink_side="right")
        shots.append(dict(image=img, dur=1.5, move="push", zoom=0.07, text_zone="ml"))
    plan = str(d / "plan.json")
    write_plan(plan, shots, audio=media.song8, ass=str(d / "lyrics.ass"),
               lyrics=dict(file=str(d / "lyrics.txt"), audio_sha256="PENDING", title="fixture"))
    return plan


@pytest.fixture(scope="session")
def pipeline8(tmp_path_factory, media, tiny_plan):
    """The whole documented chain on the 8-shot plan: one command, gated, rendered, qc'd."""
    d = tmp_path_factory.mktemp("pipeline8")
    out = str(d / "reel.mp4")
    p = run_tool("make_reel.py", tiny_plan, "--lines", media.lines8_path, "--out", out,
                 "--beatmap", str(d / "beatmap.json"))
    return dict(plan=tiny_plan, out=out, rc=p.returncode, stdout=p.stdout, stderr=p.stderr,
                qc=parse_qc(p.stdout), exists=os.path.exists(out))
