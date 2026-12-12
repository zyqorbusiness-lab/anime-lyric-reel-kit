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
    assert "unknown zone" in r.stdout, "an unknown zone was not named in the report"
    assert r.returncode != 0, "check_zones passed a plan with a misspelled zone"
    print("C30 ok: a misspelled zone fails check_zones")


if __name__ == "__main__":
    test_c28_no_phrases_invented_in_silence()
    test_c29_black_frame_fails_qc()
    test_c30_unknown_zone_fails()
    print("\nall three gate regressions hold")
