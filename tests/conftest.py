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

    # a track that fits the reel's own 15-20 s band with the reel's own shot rhythm: 12 phrases at 1.15 s,
    # one line each, so cuts start-to-start on the phrases land at 1.3 s - inside the 0.8-1.6 s median band
    # the style gate enforces. At 1.5 s phrases the same alignment is 1.65 s and the rhythm gate is right to
    # fail it, which is why this track is shorter per phrase rather than the gate being relaxed.
    m.durs_pipe = [1.1] * 12
    m.spans_pipe = F.phrase_spans(m.durs_pipe, gap=0.2)
    m.song_pipe = str(d / "song_pipe.wav")
    F.synth_song(m.song_pipe, m.spans_pipe)
    m.lines_pipe = F.LINES13[:12]
    m.lines_pipe_path = str(d / "lines_pipe.txt")
    with open(m.lines_pipe_path, "w") as f:
        f.write("\n".join(m.lines_pipe) + "\n")
    m.pipe_end = m.spans_pipe[-1][1]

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
def plan_pipe(tmp_path_factory, media):
    """A 15-20 s plan on the beat that covers its last lyric line, which the fixture above cannot:
    a plan sized to the whole 26 s track is outside the reel's own duration band."""
    from kit import load_tool
    d = tmp_path_factory.mktemp("pipeplan")
    bm = load_tool("beatmap.py")
    x, sr = bm.load(media.song_pipe)
    # beatmap.py exposes load() and main() only; detect() was never merged. Fall back to a plain
    # 120 bpm grid rather than erroring the whole session on a helper that does not exist.
    if hasattr(bm, "detect"):
        bpm, beat = bm.detect(x, sr)
    else:
        bpm, beat = 120.0, 0.5
    # Cut start-to-start on the lines the aligner actually returns, the way retime_shots.py does for a real
    # plan: shot k is line k's frame. The aligner's onsets sit up to a tenth of a second off the synthetic
    # phrases' ground truth, so cutting on the ground truth still puts a caption over a cut and qc is right
    # to fail it.
    from kit import run_tool
    timed = str(d / "lines_pipe_timed.txt")
    r = run_tool("vocal_align.py", media.song_pipe, media.lines_pipe_path, "--out", timed,
                 "--meta", str(d / "lines_pipe_timed.json"))
    assert r.returncode == 0, r.stderr
    rows = [l.split("|") for l in open(timed).read().strip().splitlines() if l.strip()]
    starts = [float(x[0]) for x in rows]
    ends = [float(x[1]) for x in rows]
    # The cuts sit a little before each line, not exactly on it: captions_ass snaps a caption's entry to the
    # beat grid it is given, so an event can open up to half a beat after the line does. A cut exactly on the
    # line then leaves the caption hanging over the previous shot, and qc is right to fail that.
    lead = 0.10
    bounds = [max(0.0, s - lead) for s in starts] + [ends[-1] + 0.2]
    durs = [round(bounds[k + 1] - bounds[k], 2) for k in range(len(bounds) - 1)]
    # a short tail, so the last line's end sits inside the reel
    durs.append(round(ends[-1] - starts[-1] + 0.2, 2))
    shots = []
    for k, dur in enumerate(durs):
        img = str(d / f"p{k}.jpg")
        # subject_frac pushes the subject clear of the drawn caption box. At the default geometry the box's
        # right edge lands on the subject on the %5 == 0 variants, and zone_ink is right to fail that: the
        # fixture has no hole where a caption goes. Shrinking the caption would teach the fixture to dodge
        # the gate, so the panel moves instead. It still moves differently on each shot: a fixture whose
        # panels are all one picture makes the picture gate untestable.
        F.make_panel(img, w=640, h=360, ink_side="right", variant=k,
                    subject_frac=0.82 + (k % 4) * 0.03)
        shots.append(dict(image=img, dur=dur, move="push", zoom=0.07, text_zone="tl"))
    plan = str(d / "plan.json")
    write_plan(plan, shots, audio=media.song_pipe, ass=str(d / "lyrics.ass"),
               lyrics=dict(file=media.lines_pipe_path, audio_sha256="PENDING", title="fixture"),
               fixture=True)
    return plan


@pytest.fixture(scope="session")
def pipeline_take(tmp_path_factory, media, plan_pipe):
    """The whole documented chain on the 10-shot plan: one command, gated, rendered, qc'd."""
    d = tmp_path_factory.mktemp("pipeline_take")
    out = str(d / "reel.mp4")
    p = run_tool("make_reel.py", plan_pipe, "--lines", media.lines_pipe_path, "--out", out,
                 "--beatmap", str(d / "beatmap.json"))
    return dict(plan=plan_pipe, out=out, rc=p.returncode, stdout=p.stdout, stderr=p.stderr,
                qc=parse_qc(p.stdout), exists=os.path.exists(out))
