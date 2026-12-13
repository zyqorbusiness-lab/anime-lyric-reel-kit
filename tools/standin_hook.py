#!/usr/bin/env python3
"""Build a stand-in hook track so the gates can run without the private song.

usage: standin_hook.py lyrics.txt --out build/hook04.wav [--dur 18.2] [--seed 7]

The reference song in examples/example-04 and example-05 is private, so a clean clone has no audio and
`make_reel.py` stops at the first stage. This makes a deterministic track with the same SHAPE as the
hook: one voiced phrase per lyric line, at the times in the lyrics file, with a music bed under it and a
dip at every phrase boundary. Every timing gate (vocal_align, the qc lyric gate) then runs exactly as it
would on the real song.

THIS IS NOT A SONG. It is a synthetic tone whose phrase structure is known, so it can only prove that
the machinery works: it says nothing about whether the words are right, how the hook sounds, or whether
the cut is musical. Never ship a reel cut to this track.
"""
import sys, json, wave, argparse
import numpy as np


def read_lines(path):
    rows = []
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        f = ln.split("|")
        rows.append((float(f[0]), float(f[1]), f[2] if len(f) > 2 else "", f[3] if len(f) > 3 else ""))
    return rows


def phrase_tone(t, dur, f0, rng, syllables):
    """A vowel-ish tone with vibrato and one amplitude swell per syllable."""
    vib = 1.0 + 0.012 * np.sin(2 * np.pi * 5.2 * t + rng.uniform(0, 6.28))
    ph = 2 * np.pi * f0 * np.cumsum(vib) / 44100.0
    # harmonics weighted like a sung vowel: strong fundamental, formant bump at ~3rd-5th
    w = np.array([1.0, 0.55, 0.42, 0.3, 0.22, 0.14, 0.09])
    y = sum(w[i] * np.sin((i + 1) * ph + rng.uniform(0, 6.28)) for i in range(len(w)))
    y = y / np.abs(w).sum()
    # syllable swells
    n = max(1, syllables)
    edge = np.minimum(1.0, np.minimum(t / 0.05, (dur - t) / 0.06))
    syl = 0.72 + 0.28 * np.cos(2 * np.pi * (n * t / max(dur, 1e-3)))
    env = np.clip(edge, 0, 1) * syl
    return y * env


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lyrics")
    ap.add_argument("--out", default="build/hook04.wav")
    ap.add_argument("--sr", type=int, default=44100)
    ap.add_argument("--dur", type=float, default=18.2, help="total length in seconds")
    ap.add_argument("--gap", type=float, default=0.24, help="seconds of bed-only gap between phrases")
    ap.add_argument("--lead-in", type=float, default=0.12, help="seconds before the first phrase")
    ap.add_argument("--tail", type=float, default=0.15, help="seconds of bed-only tail after the last phrase")
    ap.add_argument("--accent-offset", type=int, default=0,
                    help="first gap that carries an accent, so the quiet run can be moved to lines whose "
                         "art can host a held take")
    ap.add_argument("--accent-every", type=int, default=1,
                    help="put the accent in every Nth gap (1 = every gap). A track with a hit in EVERY gap "
                         "has no quiet run, so it cannot show a held take - the other half of the study's "
                         "shape")
    ap.add_argument("--accent", type=float, default=0.0,
                    help="length of a percussive hit in the middle of every gap, in seconds. 0 (default) "
                         "leaves the gaps as bed only. The rhythm fixture needs this: a fast hit is placed "
                         "on a percussive moment, so a track with no percussive gaps cannot show the "
                         "study's shape however good the planner is")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    rows = read_lines(a.lyrics)
    if not rows:
        sys.exit("no lyric lines")
    dur = a.dur or 18.2
    # The phrases go EXACTLY where the lyric file says. A stand-in is a control: if its onsets are on the
    # declared times, then a caption that lands late is a real defect and nothing else. Laying the lines on an
    # even grid instead (which this did) leaves the tone a few hundred ms off the words it is standing in for,
    # and then every sync measurement against it is measuring the stand-in.
    gap = a.gap
    if any(e - s < 0.5 for s, e, *_ in rows):
        sys.exit("a declared line is shorter than 0.5s: the phrase detector cannot see it, so this track "
                 "would not be a control for that line")
    if max(e for _s, e, *_ in rows) > dur:
        sys.exit(f"the lyrics run to {max(e for _s, e, *_ in rows):.2f}s but --dur is {dur}s")
    n = int(round(dur * a.sr))
    t = np.arange(n) / a.sr
    out = np.zeros(n, dtype=np.float64)
    for f, amp in ((110.0, 0.012), (164.81, 0.008), (220.0, 0.005)):
        out += amp * np.sin(2 * np.pi * f * t) * (0.8 + 0.2 * np.sin(2 * np.pi * 0.7 * t))
    out += 0.0015 * rng.standard_normal(n)
    spans = []
    for i, (_s, _e, hero, rest) in enumerate(rows):
        s0, e0 = float(_s), float(_e)
        spans.append((s0, e0))
        i0, i1 = int(s0 * a.sr), int(e0 * a.sr)
        f0 = 196.0 * (1.0 + 0.06 * np.sin(2 * np.pi * 0.21 * i))
        syll = max(2, len((hero + " " + rest).split()))
        out[i0:i1] += 0.80 * phrase_tone(t[i0:i1] - s0, e0 - s0, f0, rng, syll)
    for i in range(len(spans) - 1):
        m = (t >= spans[i][1]) & (t < spans[i + 1][0])
        out[m] *= 0.45
    if a.accent > 0:
        # A short low thump, decaying, centred in each gap: a beat for a fast hit to land on.
        for i in range(len(spans) - 1):
            if (i - a.accent_offset) % max(1, a.accent_every) or i < a.accent_offset:
                continue
            c = (spans[i][1] + spans[i + 1][0]) / 2.0
            j0 = int((c - 0.01) * a.sr)
            j1 = int((c + a.accent) * a.sr)
            seg = t[j0:j1] - t[j0]
            out[j0:j1] += 1.6 * np.exp(-seg / (a.accent / 2.0)) * np.sin(2 * np.pi * 82.0 * seg)
    peak = float(np.abs(out).max())
    out = out / max(peak, 1e-9) * 0.72
    pcm = (out * 32767).astype("<i2")
    import os
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with wave.open(a.out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(a.sr)
        w.writeframes(pcm.tobytes())
    print(json.dumps(dict(out=a.out, dur=round(dur, 3), phrases=len(rows), phrase_len=round(sum(e - s0 for s0, e, *_ in rows) / len(rows), 3),
                          peak=round(peak, 3), note="STAND-IN tone, not a song - gates only")))


if __name__ == "__main__":
    main()
