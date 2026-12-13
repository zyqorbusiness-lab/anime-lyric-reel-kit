#!/usr/bin/env python3
"""Regression tests for the three gate bugs the reel court reproduced.

Run: python3 tests/test_gates.py    (exits non-zero if any test fails)

C28  vocal_align.boundaries invented phrase breaks inside silence: 3 tone bursts over
     8 s reported 7 phrases, because boundaries() only looked for envelope minima and
     never checked that the audio either side of a break carried voice.
C29  qc's black-frame check could never fire: blackdetect prints its report at info
     level, and the check ran ffmpeg at -v error, so the grep always came back empty
     and a reel with half a second of black passed the gate.
C30  check_zones treated an unknown zone name as "no zone declared" and skipped the
     shot, so one typo disabled the check on that shot.
"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))


def load(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_c28_no_phrases_invented_in_silence():
    va = load("vocal_align")
    sr = 16000
    for label, total, step in (("8 s padded", 8.0, 1.6), ("short, no tail", 3.0, 0.9)):
        a = np.zeros(int(sr * total), dtype=np.float32)
        n = int(sr * 0.5)
        t = np.arange(n) / sr
        for k in range(3):
            i = int((0.4 + k * step) * sr)
            a[i:i + n] = 0.5 * np.sin(2 * np.pi * 220 * t)
        cuts = va.boundaries(a, sr)
        phrases = len(cuts) + 1
        assert phrases <= 3, f"{label}: {phrases} phrases from 3 bursts (was 7 before the fix)"
    print("C28 ok: boundaries does not invent phrases in silence")


def test_c29_black_frame_fails_qc():
    d = tempfile.mkdtemp()
    clip = os.path.join(d, "black.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=white:s=320x180:r=30:d=2",
                    "-f", "lavfi", "-i", "color=c=black:s=320x180:r=30:d=0.5",
                    "-f", "lavfi", "-i", "color=c=white:s=320x180:r=30:d=1",
                    "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", clip], check=True)
    plan = os.path.join(d, "plan.json")
    json.dump(dict(w=1280, h=720, fps=30, audio="", shots=[]), open(plan, "w"))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "qc.py"), clip, "--plan", plan],
                       capture_output=True, text=True)
    assert "black frames" in (r.stdout + r.stderr), "qc did not report the black segment at all"
    assert r.returncode != 0, "qc passed a reel with 0.5 s of black in it"
    print("C29 ok: a black segment fails qc")


def test_c30_unknown_zone_fails():
    plan = json.load(open(os.path.join(ROOT, "examples", "example-05", "plan.json")))
    plan["shots"][2]["text_zone"] = "zz"
    d = tempfile.mkdtemp()
    p = os.path.join(d, "typo.json")
    json.dump(plan, open(p, "w"))
    lyrics = os.path.join(ROOT, "examples", "example-04", "lyrics.txt")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "check_zones.py"), p,
                        "--lyrics", lyrics], capture_output=True, text=True, cwd=ROOT)
    # check_zones reports a plan it will not load on stderr, so the report is both streams, and it names the
    # zone it rejected. The test asserts the naming, not a phrase: the wording is the tool's to choose.
    report = r.stdout + r.stderr
    assert "text_zone 'zz'" in report, "the report did not name the zone it rejected"
    assert "not one of" in report, "the report did not say what the zone vocabulary is"
    assert r.returncode != 0, "check_zones passed a plan with a misspelled zone"
    print("C30 ok: a misspelled zone fails check_zones")


if __name__ == "__main__":
    test_c28_no_phrases_invented_in_silence()
    test_c29_black_frame_fails_qc()
    test_c30_unknown_zone_fails()
    print("\nall three gate regressions hold")


def test_zone_ink_fails_a_caption_that_lands_on_a_declared_face(tmp_path, media):
    """The face branch has to be able to fail, or it is not a gate.

    Ink cannot see a face in this style - the skin is bare paper, so a smooth cheek scores clean - which is
    why the plan declares face boxes at all. This case fails if the face term is dropped from zone_ink's
    verdict, and its control passes only because the face box moved off the caption.
    """
    import importlib.util, json, os
    from kit import ROOT, run_tool, write_lyrics, write_plan
    shots = [dict(image=media.panel, dur=1.6, text_zone="tl", zoom=0.07, move="in",
                  faces=[[0.0, 0.0, 0.55, 0.45]])]
    plan = write_plan(tmp_path / "on_face.json", shots, audio=media.song_take,
                      ass=str(tmp_path / "l.ass"),
                      lyrics=dict(file=str(tmp_path / "l.txt"), audio_sha256="PENDING", title="t"),
                      fixture=True)
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.1, 1.4, "Aa bb", "cc dd")])
    from test_check_zones import _ass
    ass = _ass(tmp_path / "l.ass", [(0.1, 1.4)])
    p = run_tool("zone_ink.py", plan, "--ass", ass)
    assert p.returncode == 1, p.stdout
    assert "ON A FACE" in p.stdout, p.stdout

    # control: the same caption, the face box moved to the far corner
    shots2 = [dict(shots[0], faces=[[0.85, 0.85, 0.12, 0.12]])]
    plan2 = write_plan(tmp_path / "off_face.json", shots2, audio=media.song_take,
                       ass=str(tmp_path / "l.ass"),
                       lyrics=dict(file=str(tmp_path / "l.txt"), audio_sha256="PENDING", title="t"),
                       fixture=True)
    p2 = run_tool("zone_ink.py", plan2, "--ass", ass)
    assert "ON A FACE" not in p2.stdout, p2.stdout
