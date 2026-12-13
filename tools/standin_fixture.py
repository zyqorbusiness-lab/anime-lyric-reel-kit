#!/usr/bin/env python3
"""Write a stand-in hook so the pipeline can be run without the real song.

usage: standin_fixture.py out.wav [--phrases 13] [--phrase 0.90] [--gap 0.45] [--sr 22050]

Length is phrases x (phrase + gap), so 13 phrases at the defaults is 17.6 s; there is no separate length flag.

The real audio is not in the repo (it is a film song, and the kit does not ship it). Every stage of the
pipeline that touches audio - vocal_align, beatmap, qc's lyric gate - needs *a* track with *n* sung phrases
in it. This writes one: a simple formant-ish tone per phrase with vibrato, a quiet pad under it, and a
gap between phrases deep enough for the energy-valley phrase detector to find. It is a TEST SIGNAL, not
music: passing the pipeline on this proves the machinery runs, not that an edit sounds good.
"""
import argparse
import math
import wave

import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--phrases", type=int, default=13)
    ap.add_argument("--phrase", type=float, default=0.90)
    ap.add_argument("--gap", type=float, default=0.45)
    ap.add_argument("--sr", type=int, default=22050)
    a = ap.parse_args()
    sr = a.sr
    total = a.phrases * (a.phrase + a.gap) + 0.2
    n = int(total * sr)
    t = np.arange(n) / sr
    x = 0.02 * np.sin(2 * math.pi * 110 * t)                      # quiet pad under everything
    for k in range(a.phrases):
        start = 0.1 + k * (a.phrase + a.gap)
        i0, i1 = int(start * sr), int((start + a.phrase) * sr)
        tt = np.arange(i1 - i0) / sr
        f0 = 196.0 * (1.0 + 0.06 * math.sin(k))                    # a different pitch per line
        vib = 1.0 + 0.01 * np.sin(2 * math.pi * 5.5 * tt)
        env = np.minimum(1.0, np.minimum(tt / 0.05, (a.phrase - tt) / 0.08))
        env = np.clip(env, 0, 1)
        tone = (0.32 * np.sin(2 * math.pi * f0 * tt * vib)
                + 0.14 * np.sin(2 * math.pi * 2 * f0 * tt * vib)
                + 0.07 * np.sin(2 * math.pi * 3 * f0 * tt * vib))
        x[i0:i1] += tone * env
    # a beat every 0.5 s (120 bpm) so beatmap has something to lock onto
    for b in range(int(total / 0.5)):
        i = int(b * 0.5 * sr)
        L = min(n - i, int(0.06 * sr))
        if L > 0:
            x[i:i + L] += 0.10 * np.exp(-np.arange(L) / (0.012 * sr)) * np.sin(
                2 * math.pi * 90 * np.arange(L) / sr)
    x = x / (np.abs(x).max() + 1e-9) * 0.9
    with wave.open(a.out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    print(f"{a.out}: {total:.2f}s, {a.phrases} phrases of {a.phrase}s with {a.gap}s gaps, 120 bpm beat")


if __name__ == "__main__":
    main()
